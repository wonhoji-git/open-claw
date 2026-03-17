"""
김직선 KTR 실거래 봇 v2.0 - 완전 통합

v5 핵심 로직:
✓ KTR 분할 진입 (3-5단계)
✓ 균등 손실 배분
✓ 부분 익절 (L1→BB, L2→MA120, L3→트레일링)
✓ 트레일링 스탑 (50% 이익 락)
✓ 전날 미장 시가/종가 지지/저항
✓ 세션 기반 (장초반 관찰, 세션 내 청산)
✓ 경제지표 회피
✓ SL 안전장치

v6+ 새 기능:
✓ 멀티타임프레임 (H1 추세 + M5 진입)
✓ 추세/시그널 방향 일치 필터
✓ 패턴 매칭 리스크 부스트 (+1~2%)
✓ HTML 매매일지
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import time
import requests
import os
import json
import logging
from datetime import datetime, timedelta, time as dtime
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Tuple
from enum import Enum

# 로그 설정
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler('bot.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

import sys
sys.path.append('src')
from strategy.detector import KimJikseonDetector, Signal
from data.economic_calendar import EconomicCalendar
from data.timezone_utils import get_current_session
from report.trade_journal import TradeJournal, TradeRecord
from report.detailed_journal import DetailedJournal, TradeEntry
from analysis.pattern_analyzer import PatternAnalyzer, TradeLog


class Session(Enum):
    ASIA = "asia"
    EUROPE = "europe"
    US = "us"
    CLOSED = "closed"


@dataclass
class SymbolConfig:
    symbol: str
    weight: float
    enabled: bool = True
    trend_tf: str = "H1"   # 심볼별 추세 타임프레임
    entry_tf: str = "M5"   # 심볼별 진입 타임프레임


@dataclass
class EntryLevel:
    """분할 진입 레벨"""
    level: int
    price: float
    lots: float
    ticket: int = 0
    filled: bool = False
    closed: bool = False
    close_price: float = 0
    close_reason: str = ""
    pnl: float = 0


@dataclass
class ActiveTrade:
    """활성 거래"""
    symbol: str
    direction: str
    entries: List[EntryLevel]
    sl_price: float
    sr_level: float
    ktr: float
    entry_time: datetime
    session: str
    signal_score: int
    trend: str
    risk_boosted: bool
    boost_amount: float
    trailing_sl: Dict[int, float] = field(default_factory=dict)


@dataclass
class LiveConfig:
    account_balance: float = 10000
    max_risk_percent: float = 7.0
    max_risk_boost: float = 2.0
    daily_loss_limit: float = 10.0
    symbols: List[SymbolConfig] = None
    ktr_sl_buffer: float = 1.0
    trailing_lock_percent: float = 50.0
    session_observation_minutes: int = 60
    ma_long: int = 120
    bb_period: int = 20
    bb_std: float = 2.0
    trend_timeframe: str = "H1"
    entry_timeframe: str = "M5"
    scan_interval: int = 60
    safety_check_interval: int = 30
    position_check_interval: int = 10
    telegram_token: str = ""
    telegram_chat_id: str = ""
    dry_run: bool = False
    
    def __post_init__(self):
        if self.symbols is None:
            self.symbols = [
                SymbolConfig("NAS100", 40.0),
                SymbolConfig("BTCUSD", 35.0),
                SymbolConfig("XAUUSD", 25.0),
            ]


class LiveTraderV2:
    """v2 실거래 봇"""
    
    TICK_VALUES = {'NAS100': 1.0, 'XAUUSD': 100.0, 'BTCUSD': 1.0}
    TF_MAP = {
        'M1': mt5.TIMEFRAME_M1, 'M5': mt5.TIMEFRAME_M5,
        'M15': mt5.TIMEFRAME_M15, 'H1': mt5.TIMEFRAME_H1,
        'H2': mt5.TIMEFRAME_H2, 'H4': mt5.TIMEFRAME_H4,
        'D1': mt5.TIMEFRAME_D1,
    }
    
    def __init__(self, config: LiveConfig):
        self.config = config
        self.detector = KimJikseonDetector(min_checks=4)
        self.economic_calendar = EconomicCalendar(30, 60)
        self.journal = TradeJournal("reports")
        self.detailed_journal = DetailedJournal("reports")
        self.pattern_analyzer = PatternAnalyzer()
        
        self.active_trades: Dict[str, ActiveTrade] = {}
        self.last_signals: Dict[str, datetime] = {}
        self.daily_pnl = 0
        self.running = False
        self.magic = 778899
        self.optimal_config_path = "optimal_config.json"
        self.optimal_config_mtime = 0
        self.last_optimization_date = None
        self.optimization_hour = 6  # 매일 06시 최적화
        
        # optimal_config 로드
        self.load_optimal_config()
    
    def generate_reports(self):
        """매매일지/주간/월간 보고서 생성 (매일 06시)"""
        now = datetime.now()
        
        # 매매일지 (어제 기준)
        yesterday = now - timedelta(days=1)
        daily_path = self.detailed_journal.generate_daily_journal(yesterday)
        if daily_path:
            logger.info(f"매매일지 생성: {daily_path}")
        
        # 주간 보고서 (월요일에)
        if now.weekday() == 0:  # 월요일
            week_start = now - timedelta(days=7)
            weekly_path = self.detailed_journal.generate_weekly_report(week_start)
            if weekly_path:
                logger.info(f"주간 보고서 생성: {weekly_path}")
        
        # 월간 보고서 (1일에)
        if now.day == 1:
            last_month = now - timedelta(days=1)
            monthly_path = self.detailed_journal.generate_monthly_report(last_month.year, last_month.month)
            if monthly_path:
                logger.info(f"월간 보고서 생성: {monthly_path}")
    
    def run_daily_optimization(self):
        """매일 06시 자동 최적화 실행"""
        now = datetime.now()
        today = now.date()
        
        # 오늘 이미 실행했으면 스킵
        if self.last_optimization_date == today:
            return
        
        # 06시가 아니면 스킵
        if now.hour != self.optimization_hour:
            return
        
        logger.info("일일 자동 최적화 시작...")
        
        try:
            import subprocess
            result = subprocess.run(
                ['python', 'auto_optimizer.py'],
                capture_output=True,
                text=True,
                timeout=600  # 10분 타임아웃
            )
            
            if result.returncode == 0:
                logger.info("자동 최적화 완료")
                self.load_optimal_config()  # 새 설정 로드
            else:
                logger.warning(f"최적화 실패: {result.stderr[:200]}")
            
            self.last_optimization_date = today
            
            # 보고서 생성
            self.generate_reports()
            
        except Exception as e:
            logger.warning(f"최적화 실행 오류: {e}")
            self.last_optimization_date = today
    
    def load_optimal_config(self):
        """optimal_config.json 로드 및 심볼별 설정 적용"""
        try:
            if not os.path.exists(self.optimal_config_path):
                logger.info("optimal_config.json 없음 - 기본 설정 사용")
                return
            
            mtime = os.path.getmtime(self.optimal_config_path)
            if mtime == self.optimal_config_mtime:
                return  # 변경 없음
            
            with open(self.optimal_config_path, 'r') as f:
                optimal = json.load(f)
            
            for sym_config in self.config.symbols:
                if sym_config.symbol in optimal:
                    opt = optimal[sym_config.symbol]
                    sym_config.trend_tf = opt.get('trend_tf', 'H1')
                    sym_config.entry_tf = opt.get('entry_tf', 'M5')
                    sym_config.weight = opt.get('weight', sym_config.weight)
                    logger.info(f"[{sym_config.symbol}] 최적 설정 로드: {sym_config.trend_tf}+{sym_config.entry_tf}")
            
            self.optimal_config_mtime = mtime
            logger.info("optimal_config.json 로드 완료")
            
        except Exception as e:
            logger.warning(f"optimal_config 로드 실패: {e}")
    
    def send_telegram(self, message: str):
        if not self.config.telegram_token:
            print(f"[TG] {message}")
            return
        try:
            url = f"https://api.telegram.org/bot{self.config.telegram_token}/sendMessage"
            requests.post(url, data={
                "chat_id": self.config.telegram_chat_id,
                "text": message, "parse_mode": "HTML"
            }, timeout=10)
        except:
            pass
    
    def get_tick_value(self, symbol: str) -> float:
        for key, val in self.TICK_VALUES.items():
            if key in symbol.upper():
                return val
        return 1.0
    
    def get_session(self, dt: datetime) -> Tuple[str, bool, int]:
        session_name, is_obs, minutes_left, _ = get_current_session(dt)
        return session_name, is_obs, minutes_left
    
    def get_symbol_config(self, symbol: str) -> Optional[SymbolConfig]:
        """심볼별 설정 가져오기"""
        for sym in self.config.symbols:
            if sym.symbol == symbol:
                return sym
        return None
    
    def get_ohlcv(self, symbol: str, tf_str: str = None, bars: int = 200) -> Optional[pd.DataFrame]:
        if tf_str is None:
            sym_config = self.get_symbol_config(symbol)
            tf_str = sym_config.entry_tf if sym_config else self.config.entry_timeframe
        tf = self.TF_MAP.get(tf_str, mt5.TIMEFRAME_M5)
        
        rates = mt5.copy_rates_from_pos(symbol, tf, 0, bars)
        if rates is None:
            return None
        
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.rename(columns={'tick_volume': 'volume'})
        return df
    
    def get_trend(self, symbol: str) -> str:
        sym_config = self.get_symbol_config(symbol)
        trend_tf = sym_config.trend_tf if sym_config else self.config.trend_timeframe
        df = self.get_ohlcv(symbol, trend_tf, 50)
        if df is None or len(df) < 50:
            return "none"
        
        ma20 = df['close'].rolling(20).mean().iloc[-1]
        ma50 = df['close'].rolling(50).mean().iloc[-1]
        current = df['close'].iloc[-1]
        
        if current > ma20 > ma50:
            return "long"
        elif current < ma20 < ma50:
            return "short"
        return "none"
    
    def calculate_ktr(self, symbol: str, session: str) -> float:
        """
        세션 첫 봉 기준 KTR (김직선 원본)
        - 매매 TF = KTR 기준 TF
        - 진입 TF 첫 봉의 고가-저가
        """
        sym_config = self.get_symbol_config(symbol)
        entry_tf = sym_config.entry_tf if sym_config else self.config.entry_timeframe
        
        # 타임프레임별 봉 수 (2일치)
        tf_bars = {'M1': 2880, 'M5': 576, 'M15': 192, 'H1': 48, 'H2': 24, 'H4': 12}
        bars = tf_bars.get(entry_tf, 576)
        
        df = self.get_ohlcv(symbol, entry_tf, bars)
        if df is None or len(df) < 10:
            return self._calculate_ktr_fallback(symbol)
        
        # 세션 시작 시간 (UTC)
        # 썸머타임 자동 적용됨 (timezone_utils에서)
        session_starts_utc = {
            'asia': 0,      # 00:00 UTC = 09:00 KST
            'europe': 7,    # 07:00 UTC = 16:00 KST  
            'us': 13,       # 13:30 UTC = 22:30 KST (썸머타임: 12:30)
        }
        
        target_hour = session_starts_utc.get(session, 13)
        
        # 오늘 또는 가장 최근 해당 세션 첫 봉 찾기
        session_candles = []
        for idx, row in df.iterrows():
            candle_hour = row['time'].hour
            # 세션 시작 시간 근처 (±1시간)
            if abs(candle_hour - target_hour) <= 1:
                session_candles.append(row)
        
        if session_candles:
            # 가장 최근 세션 첫 봉
            first_candle = session_candles[-1]
            ktr = first_candle['high'] - first_candle['low']
            if ktr > 0:
                return ktr
        
        # fallback: 평균 변동폭
        return self._calculate_ktr_fallback(symbol)
    
    def _calculate_ktr_fallback(self, symbol: str) -> float:
        """KTR fallback: 최근 20봉 평균"""
        df = self.get_ohlcv(symbol)
        if df is None:
            return 0
        return (df['high'] - df['low']).tail(20).mean()
    
    def get_us_prev_session(self, symbol: str) -> Tuple[float, float]:
        """전날 미장 시가/종가"""
        df = self.get_ohlcv(symbol, 'H1', 48)
        if df is None:
            return 0, 0
        
        now = datetime.utcnow()
        us_candles = []
        
        for _, row in df.iterrows():
            hour = row['time'].hour
            if 13 <= hour < 22 and row['time'].date() < now.date():
                us_candles.append(row)
        
        if not us_candles:
            return 0, 0
        
        return us_candles[0]['open'], us_candles[-1]['close']
    
    def find_support_resistance(self, df, current_price, direction, us_open, us_close) -> float:
        recent = df.tail(50)
        levels = []
        
        if direction == "long":
            for i in range(2, len(recent) - 2):
                if (recent['low'].iloc[i] < recent['low'].iloc[i-1] and
                    recent['low'].iloc[i] < recent['low'].iloc[i-2] and
                    recent['low'].iloc[i] < recent['low'].iloc[i+1] and
                    recent['low'].iloc[i] < recent['low'].iloc[i+2]):
                    if recent['low'].iloc[i] < current_price:
                        levels.append(recent['low'].iloc[i])
            
            if us_open > 0 and us_open < current_price:
                levels.append(us_open)
            if us_close > 0 and us_close < current_price:
                levels.append(us_close)
            
            return max(levels) if levels else recent['low'].min()
        else:
            for i in range(2, len(recent) - 2):
                if (recent['high'].iloc[i] > recent['high'].iloc[i-1] and
                    recent['high'].iloc[i] > recent['high'].iloc[i-2] and
                    recent['high'].iloc[i] > recent['high'].iloc[i+1] and
                    recent['high'].iloc[i] > recent['high'].iloc[i+2]):
                    if recent['high'].iloc[i] > current_price:
                        levels.append(recent['high'].iloc[i])
            
            if us_open > 0 and us_open > current_price:
                levels.append(us_open)
            if us_close > 0 and us_close > current_price:
                levels.append(us_close)
            
            return min(levels) if levels else recent['high'].max()
    
    def find_nearest_barrier(self, df, current_price, direction) -> Optional[float]:
        """
        가장 가까운 장벽 찾기 (MA60, MA120, BB)
        롱: 위에 있는 장벽 중 가장 가까운 것 (저항/익절목표)
        숏: 아래에 있는 장벽 중 가장 가까운 것 (지지/익절목표)
        """
        if len(df) < 120:
            return None
        
        # MA
        ma60 = df['close'].rolling(60).mean().iloc[-1]
        ma120 = df['close'].rolling(120).mean().iloc[-1]
        
        # BB
        bb_basis = df['close'].rolling(self.config.bb_period).mean().iloc[-1]
        bb_std = df['close'].rolling(self.config.bb_period).std().iloc[-1]
        bb_upper = bb_basis + self.config.bb_std * bb_std
        bb_lower = bb_basis - self.config.bb_std * bb_std
        
        if direction == "long":
            # 위에 있는 장벽 (저항) - BB상단, MA60, MA120
            barriers = []
            if bb_upper > current_price:
                barriers.append(bb_upper)
            for ma in [ma60, ma120]:
                if ma > current_price:
                    barriers.append(ma)
            return min(barriers) if barriers else None
        else:
            # 아래에 있는 장벽 (지지) - BB하단, MA60, MA120
            barriers = []
            if bb_lower < current_price:
                barriers.append(bb_lower)
            for ma in [ma60, ma120]:
                if ma < current_price:
                    barriers.append(ma)
            return max(barriers) if barriers else None
    
    def check_risk_reward(self, current_price, direction, sl_price, ma_barrier, min_rr=1.2) -> Tuple[bool, float]:
        """
        손익비 체크
        
        Args:
            current_price: 현재가
            direction: 방향
            sl_price: 손절가
            ma_barrier: MA 저항/지지 (TP 기준)
            min_rr: 최소 손익비 (기본 1.5)
        
        Returns:
            (진입 가능 여부, 손익비)
        """
        if ma_barrier is None:
            return True, 999  # MA 장벽 없으면 통과
        
        risk = abs(current_price - sl_price)
        
        if direction == "long":
            reward = ma_barrier - current_price
        else:
            reward = current_price - ma_barrier
        
        if risk <= 0:
            return False, 0
        
        rr_ratio = reward / risk
        
        return rr_ratio >= min_rr, rr_ratio
    
    def calculate_entries(self, symbol, direction, current_price, sr_level, ktr, 
                          sl_price, risk_percent, weight) -> List[EntryLevel]:
        """분할 진입 레벨 계산"""
        tick_value = self.get_tick_value(symbol)
        total_risk = self.config.account_balance * (risk_percent / 100) * (weight / 100)
        
        entry_spacing = ktr
        distance_to_sr = abs(current_price - sr_level)
        max_levels = max(1, int(distance_to_sr / entry_spacing) + 1)
        max_levels = min(max_levels, 5)
        
        entries = []
        for i in range(max_levels):
            if direction == "long":
                entry_price = current_price - (i * entry_spacing)
                if entry_price < sr_level:
                    break
            else:
                entry_price = current_price + (i * entry_spacing)
                if entry_price > sr_level:
                    break
            
            distance_to_sl = abs(entry_price - sl_price)
            risk_per_level = total_risk / max_levels
            
            if distance_to_sl * tick_value > 0:
                lots = risk_per_level / (distance_to_sl * tick_value)
            else:
                lots = 0.01
            
            lots = max(0.01, min(round(lots, 2), 10.0))
            entries.append(EntryLevel(level=i+1, price=entry_price, lots=lots))
        
        return entries
    
    def place_entry_orders(self, symbol: str, direction: str, entries: List[EntryLevel], 
                           sl_price: float, tp_price: float) -> List[EntryLevel]:
        """분할 진입 주문 실행"""
        filled = []
        
        for entry in entries:
            if entry.level == 1:
                # 첫 진입은 시장가
                order_type = mt5.ORDER_TYPE_BUY if direction == "long" else mt5.ORDER_TYPE_SELL
                tick = mt5.symbol_info_tick(symbol)
                price = tick.ask if direction == "long" else tick.bid
            else:
                # 나머지는 지정가
                order_type = mt5.ORDER_TYPE_BUY_LIMIT if direction == "long" else mt5.ORDER_TYPE_SELL_LIMIT
                price = entry.price
            
            # 최소 스탑 거리 확인
            symbol_info = mt5.symbol_info(symbol)
            stops_level = symbol_info.trade_stops_level * symbol_info.point
            
            sl = sl_price
            current = tick.ask if direction == "long" else tick.bid
            if abs(current - sl) < stops_level:
                if direction == "long":
                    sl = current - stops_level - symbol_info.point
                else:
                    sl = current + stops_level + symbol_info.point
            
            request = {
                "action": mt5.TRADE_ACTION_DEAL if entry.level == 1 else mt5.TRADE_ACTION_PENDING,
                "symbol": symbol,
                "volume": entry.lots,
                "type": order_type,
                "price": price,
                "sl": sl,
                # TP 없음 - 수동 관리
                "magic": self.magic,
                "comment": f"KTR_L{entry.level}",
                "type_filling": mt5.ORDER_FILLING_IOC,
            }
            
            if self.config.dry_run:
                print(f"    [DRY] L{entry.level}: {entry.lots}랏 @ {price:.2f}")
                entry.filled = entry.level == 1
                entry.ticket = 0
                filled.append(entry)
            else:
                result = mt5.order_send(request)
                if result is None:
                    print(f"    ✗ L{entry.level} 주문 실패: {mt5.last_error()}")
                    continue
                if result.retcode == mt5.TRADE_RETCODE_DONE:
                    entry.ticket = result.order
                    entry.filled = entry.level == 1
                    filled.append(entry)
                    print(f"    ✓ L{entry.level}: {entry.lots}랏 @ {price:.2f} #{result.order}")
                else:
                    print(f"    ✗ L{entry.level} 실패: {result.comment}")
        
        return filled
    
    def check_and_manage_positions(self):
        """포지션 관리 (익절/손절/트레일링)"""
        now = datetime.utcnow()
        session, is_obs, minutes_left = self.get_session(now)
        
        for symbol, trade in list(self.active_trades.items()):
            df = self.get_ohlcv(symbol)
            if df is None:
                continue
            
            current_price = df['close'].iloc[-1]
            tick_value = self.get_tick_value(symbol)
            
            # 지표 계산
            ma_long = df['close'].rolling(self.config.ma_long).mean().iloc[-1]
            bb_basis = df['close'].rolling(self.config.bb_period).mean().iloc[-1]
            bb_std = df['close'].rolling(self.config.bb_period).std().iloc[-1]
            bb_upper = bb_basis + self.config.bb_std * bb_std
            bb_lower = bb_basis - self.config.bb_std * bb_std
            
            # 세션 종료 시 청산 X (포지션 유지, 세션 종료 2시간 전 진입만 금지)
            
            # 각 레벨별 관리
            for entry in trade.entries:
                if not entry.filled or entry.closed:
                    continue
                
                # 트레일링 SL 업데이트
                if trade.direction == "long":
                    pnl_pct = ((current_price - entry.price) / entry.price) * 100
                else:
                    pnl_pct = ((entry.price - current_price) / entry.price) * 100
                
                if pnl_pct > 0:
                    lock_move = (current_price - entry.price) * (self.config.trailing_lock_percent / 100)
                    if trade.direction == "long":
                        new_sl = entry.price + lock_move
                        if new_sl > trade.trailing_sl.get(entry.level, trade.sl_price):
                            trade.trailing_sl[entry.level] = new_sl
                    else:
                        new_sl = entry.price - abs(lock_move)
                        if new_sl < trade.trailing_sl.get(entry.level, trade.sl_price):
                            trade.trailing_sl[entry.level] = new_sl
                
                # 레벨별 익절 전략
                close_price = None
                close_reason = None
                
                if entry.level == 1:
                    # L1: BB 터치
                    if trade.direction == "long" and current_price >= bb_upper:
                        close_price = bb_upper
                        close_reason = 'bb'
                    elif trade.direction == "short" and current_price <= bb_lower:
                        close_price = bb_lower
                        close_reason = 'bb'
                
                elif entry.level == 2:
                    # L2: MA120 또는 BB
                    if trade.direction == "long":
                        if current_price >= ma_long and ma_long > entry.price:
                            close_price = ma_long
                            close_reason = 'ma120'
                        elif current_price >= bb_upper:
                            close_price = bb_upper
                            close_reason = 'bb'
                    else:
                        if current_price <= ma_long and ma_long < entry.price:
                            close_price = ma_long
                            close_reason = 'ma120'
                        elif current_price <= bb_lower:
                            close_price = bb_lower
                            close_reason = 'bb'
                
                else:
                    # L3+: 트레일링
                    entry_sl = trade.trailing_sl.get(entry.level, trade.sl_price)
                    if trade.direction == "long" and current_price <= entry_sl:
                        close_price = entry_sl
                        close_reason = 'trailing' if entry_sl > trade.sl_price else 'sl'
                    elif trade.direction == "short" and current_price >= entry_sl:
                        close_price = entry_sl
                        close_reason = 'trailing' if entry_sl < trade.sl_price else 'sl'
                
                # 원본 손절
                if close_price is None:
                    if trade.direction == "long" and current_price <= trade.sl_price:
                        close_price = trade.sl_price
                        close_reason = 'sl'
                    elif trade.direction == "short" and current_price >= trade.sl_price:
                        close_price = trade.sl_price
                        close_reason = 'sl'
                
                # 청산 실행
                if close_price is not None:
                    self._close_entry(trade, entry, close_price, close_reason, tick_value)
            
            # 모든 레벨 청산 완료?
            if all(e.closed for e in trade.entries if e.filled):
                self._finalize_trade(trade)
    
    def _close_entry(self, trade: ActiveTrade, entry: EntryLevel, 
                     close_price: float, reason: str, tick_value: float):
        """단일 레벨 청산"""
        if self.config.dry_run:
            entry.closed = True
            entry.close_price = close_price
            entry.close_reason = reason
            if trade.direction == "long":
                entry.pnl = (close_price - entry.price) * entry.lots * tick_value
            else:
                entry.pnl = (entry.price - close_price) * entry.lots * tick_value
            print(f"  [DRY] L{entry.level} 청산: {reason} @ {close_price:.2f} PnL: ${entry.pnl:.2f}")
        else:
            # 실제 청산
            position = mt5.positions_get(ticket=entry.ticket)
            if position:
                pos = position[0]
                order_type = mt5.ORDER_TYPE_SELL if trade.direction == "long" else mt5.ORDER_TYPE_BUY
                tick = mt5.symbol_info_tick(trade.symbol)
                price = tick.bid if trade.direction == "long" else tick.ask
                
                request = {
                    "action": mt5.TRADE_ACTION_DEAL,
                    "symbol": trade.symbol,
                    "volume": entry.lots,
                    "type": order_type,
                    "position": entry.ticket,
                    "price": price,
                    "magic": self.magic,
                    "comment": f"Close_{reason}",
                    "type_filling": mt5.ORDER_FILLING_IOC,
                }
                
                result = mt5.order_send(request)
                if result.retcode == mt5.TRADE_RETCODE_DONE:
                    entry.closed = True
                    entry.close_price = price
                    entry.close_reason = reason
                    entry.pnl = pos.profit
                    print(f"  ✓ L{entry.level} 청산: {reason} @ {price:.2f} PnL: ${entry.pnl:.2f}")
                    logger.info(f"청산: {trade.symbol} L{entry.level} {reason} PnL: ${entry.pnl:.2f}")
    
    def _close_all_entries(self, trade: ActiveTrade, current_price: float, 
                           reason: str, tick_value: float):
        """모든 레벨 청산"""
        for entry in trade.entries:
            if entry.filled and not entry.closed:
                self._close_entry(trade, entry, current_price, reason, tick_value)
        self._finalize_trade(trade)
    
    def _finalize_trade(self, trade: ActiveTrade):
        """거래 완료 처리"""
        total_pnl = sum(e.pnl for e in trade.entries if e.closed)
        
        # 패턴 분석용 기록
        trade_log = TradeLog(
            timestamp=datetime.utcnow().isoformat(),
            symbol=trade.symbol,
            session=trade.session,
            direction=trade.direction,
            signal_score=trade.signal_score,
            trend_tf=self.config.trend_timeframe,
            entry_tf=self.config.entry_timeframe,
            entry_price=trade.entries[0].price if trade.entries else 0,
            exit_price=trade.entries[0].close_price if trade.entries else 0,
            pnl_usd=total_pnl,
            pnl_percent=(total_pnl / self.config.account_balance) * 100,
            exit_reason=trade.entries[0].close_reason if trade.entries else ''
        )
        self.pattern_analyzer.add_trade(trade_log)
        
        # 알림
        exits = [f"L{e.level}:{e.close_reason}" for e in trade.entries if e.closed]
        icon = "✅" if total_pnl > 0 else "❌"
        msg = f"{icon} {trade.symbol} 청산\nPnL: ${total_pnl:+.2f}\n{' '.join(exits)}"
        if trade.risk_boosted:
            msg += f"\n(부스트 +{trade.boost_amount}%)"
        
        self.send_telegram(msg)
        logger.info(f"거래 완료: {trade.symbol} ${total_pnl:+.2f}")
        
        # 상세 매매일지 기록
        filled_entries = [e for e in trade.entries if e.filled]
        sym_config = self.get_symbol_config(trade.symbol)
        
        detailed_entry = TradeEntry(
            timestamp=trade.entry_time.isoformat(),
            symbol=trade.symbol,
            direction=trade.direction,
            session=trade.session,
            entry_price=trade.entries[0].price if trade.entries else 0,
            lots=sum(e.lots for e in filled_entries),
            levels_filled=len(filled_entries),
            levels_total=len(trade.entries),
            sl_price=trade.sl_price,
            signal_score=trade.signal_score,
            trend=trade.trend,
            trend_tf=sym_config.trend_tf if sym_config else "H1",
            entry_tf=sym_config.entry_tf if sym_config else "M5",
            checks_passed=[],  # TODO: 시그널에서 가져오기
            exit_timestamp=datetime.utcnow().isoformat(),
            exit_price=trade.entries[0].close_price if trade.entries else 0,
            exit_reason=trade.entries[0].close_reason if trade.entries else '',
            pnl_usd=total_pnl,
            pnl_percent=(total_pnl / self.config.account_balance) * 100,
            risk_boosted=trade.risk_boosted,
            boost_amount=trade.boost_amount
        )
        self.detailed_journal.add_trade(detailed_entry)
        
        # 제거
        if trade.symbol in self.active_trades:
            del self.active_trades[trade.symbol]
        
        self.daily_pnl += total_pnl
    
    def execute_entry(self, symbol: str, signal, weight: float, session: str, trend: str):
        """진입 실행"""
        df = self.get_ohlcv(symbol)
        if df is None:
            return
        
        current_price = df['close'].iloc[-1]
        direction = signal.signal.value
        ktr = self.calculate_ktr(symbol, session)
        
        # 전날 미장 지지/저항
        us_open, us_close = self.get_us_prev_session(symbol)
        sr_level = self.find_support_resistance(df, current_price, direction, us_open, us_close)
        
        # 손절가
        if direction == "long":
            sl_price = sr_level - (ktr * self.config.ktr_sl_buffer)
        else:
            sl_price = sr_level + (ktr * self.config.ktr_sl_buffer)
        
        # 장벽 체크 (BB, MA60, MA120 손익비)
        barrier = self.find_nearest_barrier(df, current_price, direction)
        rr_ok, rr_ratio = self.check_risk_reward(current_price, direction, sl_price, barrier)
        
        if not rr_ok:
            print(f"  ⚠️ 손익비 불량: {rr_ratio:.2f} (최소 1.2 필요)")
            barrier_str = f"{barrier:.2f}" if barrier else "없음"
            print(f"     장벽(BB/MA): {barrier_str}")
            logger.info(f"스킵: {symbol} {direction} - 손익비 {rr_ratio:.2f}")
            return
        
        # 패턴 매칭 리스크 부스트
        risk_boost, pattern = self.pattern_analyzer.get_risk_adjustment(
            symbol, session, direction, signal.score, self.config.trend_timeframe
        )
        risk_boost = min(risk_boost, self.config.max_risk_boost)
        adjusted_risk = self.config.max_risk_percent + risk_boost
        is_boosted = risk_boost > 0
        
        if is_boosted:
            print(f"  📈 패턴 매칭! 리스크 {self.config.max_risk_percent}% → {adjusted_risk}%")
        
        # 분할 진입 계산
        entries = self.calculate_entries(
            symbol, direction, current_price, sr_level, ktr, sl_price, adjusted_risk, weight
        )
        
        if not entries:
            print("  진입 레벨 없음")
            return
        
        # BB 익절가 (참고용)
        bb_basis = df['close'].rolling(self.config.bb_period).mean().iloc[-1]
        bb_std = df['close'].rolling(self.config.bb_period).std().iloc[-1]
        if direction == "long":
            tp_price = bb_basis + self.config.bb_std * bb_std
        else:
            tp_price = bb_basis - self.config.bb_std * bb_std
        
        print(f"\n{'='*40}")
        print(f"🚀 진입: {symbol} {direction.upper()}")
        print(f"   현재가: {current_price:.2f}")
        print(f"   지지/저항: {sr_level:.2f}")
        print(f"   손절: {sl_price:.2f}")
        print(f"   분할 진입: {len(entries)}레벨")
        for e in entries:
            print(f"     L{e.level}: {e.lots}랏 @ {e.price:.2f}")
        print(f"{'='*40}")
        
        # 주문 실행
        filled_entries = self.place_entry_orders(symbol, direction, entries, sl_price, tp_price)
        
        if filled_entries:
            self.active_trades[symbol] = ActiveTrade(
                symbol=symbol,
                direction=direction,
                entries=filled_entries,
                sl_price=sl_price,
                sr_level=sr_level,
                ktr=ktr,
                entry_time=datetime.utcnow(),
                session=session,
                signal_score=signal.score,
                trend=trend,
                risk_boosted=is_boosted,
                boost_amount=risk_boost,
                trailing_sl={e.level: sl_price for e in filled_entries}
            )
            
            self.last_signals[symbol] = datetime.utcnow()
            
            self.send_telegram(f"""
🚀 <b>진입: {symbol}</b>

방향: {direction.upper()}
추세: {trend}
점수: {signal.score}/7
레벨: {len(filled_entries)}개
리스크: {adjusted_risk}%{' (부스트!)' if is_boosted else ''}
""")
            
            logger.info(f"진입: {symbol} {direction} {len(filled_entries)}레벨 리스크:{adjusted_risk}%")
    
    def check_entry_conditions(self, symbol: str) -> bool:
        now = datetime.utcnow()
        is_weekend = now.weekday() >= 5
        
        # 주말 BTC는 세션 체크 스킵
        if not (is_weekend and 'BTC' in symbol):
            session, is_obs, minutes_left = self.get_session(now)
            if session == "closed" or is_obs or minutes_left < 60:  # 세션 종료 1시간 전 진입 X
                return False
        
        # 경제지표 체크
        is_avoid, _ = self.economic_calendar.is_high_impact_time(now)
        if is_avoid:
            return False
        
        # 일일 손실 한도
        if self.daily_pnl <= -(self.config.account_balance * self.config.daily_loss_limit / 100):
            return False
        
        # 이미 포지션 있음
        if symbol in self.active_trades:
            return False
        
        # 최근 시그널 (30분 쿨다운)
        if symbol in self.last_signals:
            if (now - self.last_signals[symbol]).seconds < 1800:
                return False
        
        return True
    
    def restore_existing_positions(self):
        """재시작 시 기존 MT5 포지션 복원"""
        positions = mt5.positions_get()
        if not positions:
            return
        
        for pos in positions:
            if pos.magic != self.magic:
                continue  # 다른 봇의 포지션
            
            if pos.symbol in self.active_trades:
                continue  # 이미 복원됨
            
            direction = "short" if pos.type == 1 else "long"
            
            # 기본 정보로 복원 (정확한 진입 정보는 없음)
            entry = EntryLevel(
                level=1,
                price=pos.price_open,
                lots=pos.volume,
                ticket=pos.ticket,
                filled=True
            )
            
            trade = ActiveTrade(
                symbol=pos.symbol,
                direction=direction,
                entries=[entry],
                sl_price=pos.sl if pos.sl > 0 else pos.price_open,
                sr_level=pos.price_open,
                ktr=0,
                entry_time=datetime.utcnow(),
                session="restored",
                signal_score=0,
                trend="none",
                risk_boosted=False,
                boost_amount=0,
                trailing_sl={1: pos.sl if pos.sl > 0 else pos.price_open}
            )
            
            self.active_trades[pos.symbol] = trade
            logger.info(f"포지션 복원: {pos.symbol} {direction} {pos.volume}랏 #{pos.ticket}")
        
        if self.active_trades:
            print(f"복원된 포지션: {list(self.active_trades.keys())}")
    
    def safety_check(self):
        """SL 안전장치"""
        positions = mt5.positions_get()
        if not positions:
            return
        
        for pos in positions:
            if pos.sl == 0:
                print(f"⚠️ SL 미설정: {pos.symbol} #{pos.ticket}")
                # 긴급 청산 또는 SL 설정
    
    def run(self):
        """메인 루프"""
        print("="*60)
        print("김직선 KTR 실거래 봇 v2.0")
        print("="*60)
        print(f"모드: {'DRY RUN' if self.config.dry_run else '실거래 ⚠️'}")
        print(f"리스크: {self.config.max_risk_percent}% (부스트 최대 +{self.config.max_risk_boost}%)")
        print(f"심볼별 타임프레임:")
        for sym in self.config.symbols:
            print(f"  {sym.symbol}: {sym.trend_tf} + {sym.entry_tf}")
        print("="*60)
        
        if not mt5.initialize():
            print(f"MT5 초기화 실패: {mt5.last_error()}")
            return
        
        acc = mt5.account_info()
        print(f"계정: {acc.login}")
        print(f"잔고: ${acc.balance:.2f}")
        self.config.account_balance = acc.balance
        
        for sym in self.config.symbols:
            mt5.symbol_select(sym.symbol, True)
        
        self.running = True
        last_safety = datetime.utcnow()
        last_position_check = datetime.utcnow()
        
        self.send_telegram("🟢 김직선 봇 v2.0 시작")
        logger.info("봇 시작")
        
        # 기존 포지션 복원
        self.restore_existing_positions()
        
        try:
            while self.running:
                # 매일 06시 자동 최적화
                self.run_daily_optimization()
                
                # optimal_config 리로드 체크 (파일 변경 시)
                self.load_optimal_config()
                
                now = datetime.utcnow()
                now_kst = now + timedelta(hours=9)  # 한국시간
                is_weekend = now.weekday() >= 5
                
                session, is_obs, minutes_left = self.get_session(now)
                status = f"[{now_kst.strftime('%H:%M:%S')} KST] {session}"
                if is_obs:
                    status += " (관찰)"
                print(f"\n{status}")
                
                # 포지션 관리 (더 자주)
                if (now - last_position_check).seconds >= self.config.position_check_interval:
                    self.check_and_manage_positions()
                    last_position_check = now
                
                # 신규 진입 스캔
                for sym_config in self.config.symbols:
                    if is_weekend and 'BTC' not in sym_config.symbol:
                        continue
                    
                    if not sym_config.enabled:
                        continue
                    
                    symbol = sym_config.symbol
                    
                    # 항상 시그널 분석 및 출력
                    df = self.get_ohlcv(symbol)
                    if df is None:
                        print(f"  {symbol}: 데이터 없음")
                        continue
                    
                    trend = self.get_trend(symbol)
                    signal = self.detector.analyze(df)
                    
                    # 진입 조건 체크
                    can_enter = self.check_entry_conditions(symbol)
                    status = "" if can_enter else " [대기]"
                    print(f"  {symbol}: {signal.score}/7 → {signal.signal.value} (추세: {trend}){status}")
                    
                    if not can_enter:
                        continue
                    
                    if signal.signal != Signal.NONE:
                        # 추세/시그널 일치
                        if trend != "none" and signal.signal.value != trend:
                            print(f"    ⚠️ 추세 불일치 - 스킵")
                            continue
                        
                        logger.info(f"시그널: {symbol} {signal.signal.value} ({signal.score}/7)")
                        self.execute_entry(symbol, signal, sym_config.weight, session, trend)
                
                # 안전장치
                if (now - last_safety).seconds >= self.config.safety_check_interval:
                    self.safety_check()
                    last_safety = now
                
                print(f"  활성 거래: {list(self.active_trades.keys())}")
                print(f"  다음 스캔: {self.config.scan_interval}초 후")
                time.sleep(self.config.scan_interval)
                
        except KeyboardInterrupt:
            print("\n봇 종료 요청")
        finally:
            self.send_telegram("🔴 김직선 봇 v2.0 종료")
            mt5.shutdown()


def load_optimal_config() -> dict:
    if not os.path.exists("optimal_config.json"):
        return {}
    with open("optimal_config.json", 'r') as f:
        return json.load(f)


def main():
    optimal = load_optimal_config()
    
    if optimal:
        print("✓ 최적 설정 로드됨")
        symbols = [SymbolConfig(c['symbol'], c['weight']) for c in optimal.values()]
        best = max(optimal.values(), key=lambda x: x.get('score', 0))
        trend_tf = best.get('trend_tf', 'H1')
        entry_tf = best.get('entry_tf', 'M5')
    else:
        symbols = [
            SymbolConfig("NAS100", 40.0),
            SymbolConfig("BTCUSD", 35.0),
            SymbolConfig("XAUUSD", 25.0),
        ]
        trend_tf = "H1"
        entry_tf = "M5"
    
    config = LiveConfig(
        max_risk_percent=7.0,
        max_risk_boost=2.0,
        daily_loss_limit=10.0,
        symbols=symbols,
        trend_timeframe=trend_tf,
        entry_timeframe=entry_tf,
        scan_interval=60,
        position_check_interval=10,
        dry_run=False,
    )
    
    bot = LiveTraderV2(config)
    bot.run()


if __name__ == "__main__":
    main()
