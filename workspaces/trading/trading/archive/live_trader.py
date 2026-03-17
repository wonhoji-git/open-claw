"""
김직선 KTR 실거래 봇 v1.0

기능:
- 세션 기반 트레이딩 (아시아/유럽/미국)
- KTR 분할 진입
- 부분 익절 + 트레일링 스탑
- 경제지표 회피
- SL 안전장치
- HTML 매매일지
- 텔레그램 알림
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import time
import requests
import os
import logging
from datetime import datetime, timedelta, time as dtime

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
from dataclasses import dataclass
from typing import List, Optional, Dict, Tuple
from enum import Enum

import sys
sys.path.append('src')
from strategy.detector import KimJikseonDetector, Signal
from trading.position_manager import PositionManager, KTRCalculator
from data.economic_calendar import EconomicCalendar
from data.timezone_utils import get_current_session, get_session_times
from report.trade_journal import TradeJournal, TradeRecord
from analysis.pattern_analyzer import PatternAnalyzer, TradeLog


class Session(Enum):
    ASIA = "asia"
    EUROPE = "europe"
    US = "us"
    CLOSED = "closed"


@dataclass
class SymbolConfig:
    """심볼별 설정"""
    symbol: str
    weight: float  # 비중 (%)
    enabled: bool = True


@dataclass
class LiveConfig:
    """실거래 설정"""
    # 계좌
    account_balance: float = 10000
    
    # 리스크
    max_risk_percent: float = 7.0
    daily_loss_limit: float = 10.0  # 일일 손실 한도 %
    
    # 심볼별 비중
    symbols: List[SymbolConfig] = None
    
    # KTR 설정
    ktr_sl_buffer: float = 1.0
    trailing_lock_percent: float = 50.0
    
    # 세션
    session_observation_minutes: int = 60
    
    # 지표
    ma_long: int = 120
    bb_period: int = 20
    bb_std: float = 2.0
    
    # 타임프레임 설정
    # 추세 판단용 (higher timeframe)
    trend_timeframe: str = "H1"  # D1, H2, H1
    # 진입용 (lower timeframe)
    entry_timeframe: str = "M5"  # M5, M1
    
    # 스캔 간격 (초)
    scan_interval: int = 60
    
    # 안전장치 체크 간격 (초)
    safety_check_interval: int = 30
    
    # 텔레그램
    telegram_token: str = ""
    telegram_chat_id: str = ""
    
    # 디버그
    dry_run: bool = True  # True면 실제 주문 안함
    
    def __post_init__(self):
        if self.symbols is None:
            self.symbols = [
                SymbolConfig("NAS100", 40.0),
                SymbolConfig("BTCUSD", 35.0),
                SymbolConfig("XAUUSD", 25.0),
            ]


class LiveTrader:
    """실거래 봇"""
    
    TICK_VALUES = {
        'NAS100': 1.0,
        'XAUUSD': 100.0,
        'BTCUSD': 1.0,
    }
    
    def __init__(self, config: LiveConfig):
        self.config = config
        self.detector = KimJikseonDetector(min_checks=4)
        self.position_manager = PositionManager(magic_number=778899)
        self.economic_calendar = EconomicCalendar(30, 60)
        self.journal = TradeJournal("reports")
        self.pattern_analyzer = PatternAnalyzer()
        
        self.daily_pnl = 0
        self.active_positions: Dict[str, dict] = {}
        self.last_signals: Dict[str, datetime] = {}
        self.running = False
    
    def send_telegram(self, message: str):
        """텔레그램 알림"""
        if not self.config.telegram_token:
            print(f"[TG] {message}")
            return
        
        try:
            url = f"https://api.telegram.org/bot{self.config.telegram_token}/sendMessage"
            requests.post(url, data={
                "chat_id": self.config.telegram_chat_id,
                "text": message,
                "parse_mode": "HTML"
            }, timeout=10)
        except Exception as e:
            print(f"텔레그램 전송 실패: {e}")
    
    def get_tick_value(self, symbol: str) -> float:
        for key, val in self.TICK_VALUES.items():
            if key in symbol.upper():
                return val
        return 1.0
    
    def get_mt5_timeframe(self, tf_str: str) -> int:
        """타임프레임 문자열 → MT5 상수"""
        tf_map = {
            'M1': mt5.TIMEFRAME_M1,
            'M5': mt5.TIMEFRAME_M5,
            'M15': mt5.TIMEFRAME_M15,
            'M30': mt5.TIMEFRAME_M30,
            'H1': mt5.TIMEFRAME_H1,
            'H2': mt5.TIMEFRAME_H2,
            'H4': mt5.TIMEFRAME_H4,
            'D1': mt5.TIMEFRAME_D1,
        }
        return tf_map.get(tf_str, mt5.TIMEFRAME_M5)
    
    def get_session(self, dt: datetime) -> Tuple[Session, bool, int]:
        """써머타임 적용된 세션 판단"""
        session_name, is_obs, minutes_left, times = get_current_session(dt)
        
        session_map = {
            'asia': Session.ASIA,
            'europe': Session.EUROPE,
            'us': Session.US,
            'closed': Session.CLOSED,
        }
        
        session = session_map.get(session_name, Session.CLOSED)
        
        # 관찰 시간은 설정값 사용
        if session != Session.CLOSED:
            hour = dt.hour
            minute = dt.minute
            session_start = times.get(session_name, (0, 0))[0]
            minutes_since_open = (hour - session_start) * 60 + minute
            is_obs = minutes_since_open < self.config.session_observation_minutes
        
        return session, is_obs, minutes_left
    
    def get_ohlcv(self, symbol: str, timeframe: int = None, bars: int = 200) -> Optional[pd.DataFrame]:
        if timeframe is None:
            timeframe = self.get_mt5_timeframe(self.config.entry_timeframe)
        
        rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, bars)
        if rates is None:
            return None
        
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.rename(columns={'tick_volume': 'volume'})
        return df
    
    def get_trend_direction(self, symbol: str) -> str:
        """상위 타임프레임에서 추세 판단"""
        tf = self.get_mt5_timeframe(self.config.trend_timeframe)
        df = self.get_ohlcv(symbol, tf, 50)
        
        if df is None or len(df) < 20:
            return "none"
        
        # MA 기반 추세 판단
        ma20 = df['close'].rolling(20).mean().iloc[-1]
        ma50 = df['close'].rolling(50).mean().iloc[-1] if len(df) >= 50 else ma20
        current = df['close'].iloc[-1]
        
        if current > ma20 > ma50:
            return "long"
        elif current < ma20 < ma50:
            return "short"
        else:
            return "none"
    
    def calculate_ktr(self, df: pd.DataFrame, lookback: int = 20) -> float:
        recent = df.tail(lookback)
        ranges = recent['high'] - recent['low']
        return ranges.mean()
    
    def find_support_resistance(self, df: pd.DataFrame, current_price: float, direction: str) -> float:
        lookback = 50
        recent = df.tail(lookback)
        
        if direction == "long":
            lows = []
            for i in range(2, len(recent) - 2):
                if (recent['low'].iloc[i] < recent['low'].iloc[i-1] and
                    recent['low'].iloc[i] < recent['low'].iloc[i-2] and
                    recent['low'].iloc[i] < recent['low'].iloc[i+1] and
                    recent['low'].iloc[i] < recent['low'].iloc[i+2]):
                    lows.append(recent['low'].iloc[i])
            
            supports = [l for l in lows if l < current_price]
            return max(supports) if supports else recent['low'].min()
        else:
            highs = []
            for i in range(2, len(recent) - 2):
                if (recent['high'].iloc[i] > recent['high'].iloc[i-1] and
                    recent['high'].iloc[i] > recent['high'].iloc[i-2] and
                    recent['high'].iloc[i] > recent['high'].iloc[i+1] and
                    recent['high'].iloc[i] > recent['high'].iloc[i+2]):
                    highs.append(recent['high'].iloc[i])
            
            resistances = [h for h in highs if h > current_price]
            return min(resistances) if resistances else recent['high'].max()
    
    def calculate_position_size(
        self,
        symbol: str,
        entry_price: float,
        sl_price: float,
        weight: float,
        risk_percent: float = None
    ) -> float:
        """비중 적용 포지션 사이즈"""
        tick_value = self.get_tick_value(symbol)
        sl_distance = abs(entry_price - sl_price)
        
        # 리스크 (패턴 매칭 시 조정된 값 사용)
        base_risk = risk_percent if risk_percent else self.config.max_risk_percent
        weighted_risk_pct = base_risk * (weight / 100)
        max_risk = self.config.account_balance * (weighted_risk_pct / 100)
        
        if sl_distance * tick_value == 0:
            return 0.01
        
        lots = max_risk / (sl_distance * tick_value)
        return max(0.01, min(round(lots, 2), 10.0))
    
    def check_entry_conditions(self, symbol: str) -> bool:
        """진입 조건 체크"""
        now = datetime.utcnow()
        is_weekend = now.weekday() >= 5
        
        # 1. 세션 체크 (주말 BTC는 스킵)
        if not (is_weekend and 'BTC' in symbol):
            session, is_observation, minutes_left = self.get_session(now)
            if session == Session.CLOSED:
                return False
            if is_observation:
                return False
            if minutes_left < 60:
                return False
        
        # 2. 경제지표 체크
        is_avoid, indicator = self.economic_calendar.is_high_impact_time(now)
        if is_avoid:
            print(f"  ⏸️ {indicator} 발표 전후 - 대기")
            return False
        
        # 3. 일일 손실 한도 체크
        if self.daily_pnl <= -(self.config.daily_loss_limit):
            print(f"  ⚠️ 일일 손실 한도 도달")
            return False
        
        # 4. 이미 해당 심볼 포지션 있는지
        if symbol in self.active_positions:
            return False
        
        # 5. 최근 시그널 중복 방지 (30분)
        if symbol in self.last_signals:
            if (now - self.last_signals[symbol]).seconds < 1800:
                return False
        
        return True
    
    def execute_entry(self, symbol: str, signal, weight: float, session_name: str = ""):
        """진입 실행"""
        df = self.get_ohlcv(symbol)
        if df is None:
            return
        
        current_price = df['close'].iloc[-1]
        direction = signal.signal.value
        ktr = self.calculate_ktr(df)
        
        # 패턴 매칭으로 리스크 조정
        risk_boost, matched_pattern = self.pattern_analyzer.get_risk_adjustment(
            symbol=symbol,
            session=session_name,
            direction=direction,
            signal_score=signal.score,
            trend_tf=self.config.trend_timeframe
        )
        
        adjusted_risk = self.config.max_risk_percent + risk_boost
        
        if risk_boost > 0:
            print(f"  📈 패턴 매칭! 리스크 {self.config.max_risk_percent}% → {adjusted_risk}%")
            print(f"     (승률 {matched_pattern.win_rate:.0f}%, PF {matched_pattern.profit_factor:.1f})")
        
        # 지지/저항
        sr_level = self.find_support_resistance(df, current_price, direction)
        
        # 손절가
        if direction == "long":
            sl_price = sr_level - (ktr * self.config.ktr_sl_buffer)
        else:
            sl_price = sr_level + (ktr * self.config.ktr_sl_buffer)
        
        # 포지션 사이즈 (패턴 매칭 시 조정된 리스크 적용)
        lots = self.calculate_position_size(symbol, current_price, sl_price, weight, adjusted_risk)
        
        # 익절가 (BB 기준)
        bb_basis = df['close'].rolling(self.config.bb_period).mean()
        bb_std = df['close'].rolling(self.config.bb_period).std()
        
        if direction == "long":
            tp_price = (bb_basis + self.config.bb_std * bb_std).iloc[-1]
        else:
            tp_price = (bb_basis - self.config.bb_std * bb_std).iloc[-1]
        
        print(f"\n{'='*40}")
        print(f"🚀 진입 시도: {symbol} {direction.upper()}")
        print(f"   현재가: {current_price:.2f}")
        print(f"   지지/저항: {sr_level:.2f}")
        print(f"   손절: {sl_price:.2f}")
        print(f"   익절: {tp_price:.2f}")
        print(f"   랏: {lots}")
        print(f"{'='*40}")
        
        if self.config.dry_run:
            print("   [DRY RUN] 실제 주문 없음")
            self.send_telegram(f"🔔 [DRY RUN] {symbol} {direction.upper()} 시그널\n가격: {current_price:.2f}")
            return
        
        # 실제 주문
        order_type = 'buy' if direction == 'long' else 'sell'
        ticket = self.position_manager.place_order(
            symbol=symbol,
            order_type=order_type,
            lots=lots,
            price=0,  # 시장가
            sl=sl_price,
            tp=tp_price,
            comment=f"KTR_{direction}",
            require_sl=True
        )
        
        if ticket:
            print(f"   ✅ 주문 체결: #{ticket}")
            logger.info(f"주문 체결: {symbol} {direction} #{ticket} @ {current_price} lots={lots}")
            
            self.active_positions[symbol] = {
                'ticket': ticket,
                'direction': direction,
                'entry_price': current_price,
                'sl': sl_price,
                'tp': tp_price,
                'lots': lots,
                'entry_time': datetime.utcnow(),
                'session': session_name,
                'signal_score': signal.score,
                'trend_tf': self.config.trend_timeframe,
                'entry_tf': self.config.entry_timeframe,
            }
            
            self.last_signals[symbol] = datetime.utcnow()
            
            # 텔레그램 알림
            self.send_telegram(f"""
🚀 <b>진입: {symbol}</b>

방향: {direction.upper()}
가격: {current_price:.2f}
손절: {sl_price:.2f}
익절: {tp_price:.2f}
랏: {lots}
""")
        else:
            print(f"   ❌ 주문 실패")
            logger.warning(f"주문 실패: {symbol} {direction}")
    
    def check_exits(self):
        """청산 조건 체크"""
        now = datetime.utcnow()
        session, _, minutes_left = self.get_session(now)
        
        positions = self.position_manager.get_positions()
        
        for pos in positions:
            symbol = pos.symbol
            
            # 세션 종료 임박 (30분 전)
            if minutes_left <= 30 and minutes_left > 0:
                print(f"⏰ 세션 종료 임박 - {symbol} 청산")
                
                if not self.config.dry_run:
                    self.position_manager.close_position(pos.ticket)
                    self.send_telegram(f"⏰ 세션 종료 청산: {symbol}")
                    logger.info(f"세션 종료 청산: {symbol} #{pos.ticket}")
                
                # 거래 기록 저장
                if symbol in self.active_positions:
                    pos_info = self.active_positions[symbol]
                    exit_price = pos.price_current
                    
                    if pos_info['direction'] == 'long':
                        pnl_pct = (exit_price - pos_info['entry_price']) / pos_info['entry_price'] * 100
                    else:
                        pnl_pct = (pos_info['entry_price'] - exit_price) / pos_info['entry_price'] * 100
                    
                    trade_log = TradeLog(
                        timestamp=datetime.utcnow().isoformat(),
                        symbol=symbol,
                        session=pos_info.get('session', ''),
                        direction=pos_info['direction'],
                        signal_score=pos_info.get('signal_score', 4),
                        trend_tf=pos_info.get('trend_tf', 'H1'),
                        entry_tf=pos_info.get('entry_tf', 'M5'),
                        entry_price=pos_info['entry_price'],
                        exit_price=exit_price,
                        pnl_usd=pos.profit,
                        pnl_percent=pnl_pct,
                        exit_reason='session_end'
                    )
                    self.pattern_analyzer.add_trade(trade_log)
                    
                    del self.active_positions[symbol]
    
    def safety_check(self):
        """안전장치 체크"""
        # SL 없는 포지션 확인
        no_sl = self.position_manager.verify_all_sl()
        
        if no_sl:
            print(f"🚨 SL 미설정 포지션 {len(no_sl)}개 발견!")
            self.send_telegram(f"🚨 경고: SL 미설정 포지션 {len(no_sl)}개!")
            
            if not self.config.dry_run:
                closed = self.position_manager.emergency_close_no_sl()
                print(f"   긴급 청산: {closed}개")
    
    def update_daily_pnl(self):
        """일일 손익 업데이트"""
        # MT5에서 오늘 거래 내역 조회
        today_start = datetime.combine(datetime.utcnow().date(), dtime.min)
        
        deals = mt5.history_deals_get(today_start, datetime.utcnow())
        if deals:
            self.daily_pnl = sum(d.profit for d in deals)
    
    def generate_reports(self):
        """일간 리포트 생성"""
        today = datetime.utcnow()
        
        # 일간 리포트
        daily_file = self.journal.generate_daily_report(today)
        if daily_file:
            print(f"📊 일간 리포트: {daily_file}")
        
        # 일요일이면 주간 리포트
        if today.weekday() == 6:
            week_start = today - timedelta(days=7)
            weekly_file = self.journal.generate_weekly_report(week_start)
            if weekly_file:
                print(f"📈 주간 리포트: {weekly_file}")
                self.send_telegram(f"📈 주간 결산 리포트 생성됨")
        
        # 월말이면 월간 리포트
        tomorrow = today + timedelta(days=1)
        if tomorrow.month != today.month:
            monthly_file = self.journal.generate_monthly_report(today.year, today.month)
            if monthly_file:
                print(f"📊 월간 리포트: {monthly_file}")
                self.send_telegram(f"📊 월간 결산 리포트 생성됨")
    
    def run(self):
        """메인 루프"""
        print("="*60)
        print("김직선 KTR 실거래 봇 v1.0")
        print("="*60)
        print(f"모드: {'DRY RUN (테스트)' if self.config.dry_run else '실거래 ⚠️'}")
        print(f"리스크: {self.config.max_risk_percent}%")
        print(f"심볼: {[s.symbol for s in self.config.symbols]}")
        print("="*60)
        
        # MT5 초기화
        if not mt5.initialize():
            print(f"MT5 초기화 실패: {mt5.last_error()}")
            return
        
        acc = mt5.account_info()
        print(f"계정: {acc.login}")
        print(f"잔고: ${acc.balance:.2f}")
        self.config.account_balance = acc.balance
        
        # 심볼 활성화
        for sym_config in self.config.symbols:
            mt5.symbol_select(sym_config.symbol, True)
        
        self.running = True
        last_safety_check = datetime.utcnow()
        last_report = datetime.utcnow().date()
        
        self.send_telegram("🟢 김직선 봇 시작")
        logger.info("봇 시작")
        
        try:
            while self.running:
                now = datetime.utcnow()
                
                # 스캔
                session, is_obs, minutes_left = self.get_session(now)
                status = f"[{now.strftime('%H:%M:%S')}] {session.value}"
                if is_obs:
                    status += " (관찰)"
                print(f"\n{status}")
                
                # 주말 체크 (토/일 = 5,6)
                is_weekend = now.weekday() >= 5
                
                # 각 심볼 분석
                for sym_config in self.config.symbols:
                    # 주말엔 BTC만
                    if is_weekend and 'BTC' not in sym_config.symbol:
                        continue
                    
                    if not sym_config.enabled:
                        continue
                    
                    symbol = sym_config.symbol
                    
                    # 주말 BTC는 세션 체크 스킵
                    if is_weekend and 'BTC' in symbol:
                        pass  # 바로 분석으로
                    elif not self.check_entry_conditions(symbol):
                        continue
                    
                    # 데이터 가져오기
                    df = self.get_ohlcv(symbol)
                    if df is None:
                        continue
                    
                    # 시그널 분석
                    signal = self.detector.analyze(df)
                    
                    # 상위 타임프레임 추세 확인
                    trend = self.get_trend_direction(symbol)
                    
                    print(f"  {symbol}: {signal.score}/7 → {signal.signal.value} (추세: {trend})")
                    
                    if signal.signal != Signal.NONE:
                        # 추세와 시그널 방향 일치 확인
                        if trend != "none" and signal.signal.value != trend:
                            print(f"    ⚠️ 추세 불일치 - 스킵 ({self.config.trend_timeframe} {trend} vs {signal.signal.value})")
                            continue
                        
                        logger.info(f"시그널: {symbol} {signal.signal.value} ({signal.score}/7) 추세:{trend}")
                        self.execute_entry(symbol, signal, sym_config.weight, session.value)
                
                # 청산 체크
                self.check_exits()
                
                # 안전장치 체크
                if (now - last_safety_check).seconds >= self.config.safety_check_interval:
                    self.safety_check()
                    last_safety_check = now
                
                # 일일 손익 업데이트
                self.update_daily_pnl()
                
                # 일간 리포트 (자정 지나면)
                if now.date() != last_report:
                    self.generate_reports()
                    last_report = now.date()
                    self.daily_pnl = 0  # 리셋
                
                # 대기
                print(f"  다음 스캔: {self.config.scan_interval}초 후")
                time.sleep(self.config.scan_interval)
                
        except KeyboardInterrupt:
            print("\n\n봇 종료 요청")
        finally:
            self.send_telegram("🔴 김직선 봇 종료")
            mt5.shutdown()
            print("봇 종료")


def load_optimal_config() -> dict:
    """optimal_config.json에서 최적 설정 로드"""
    import json
    config_path = "optimal_config.json"
    
    if not os.path.exists(config_path):
        return {}
    
    try:
        with open(config_path, 'r') as f:
            return json.load(f)
    except:
        return {}


def main():
    # 최적 설정 로드 시도
    optimal = load_optimal_config()
    
    if optimal:
        print("✓ 최적 설정 로드됨 (optimal_config.json)")
        
        # 심볼 및 비중
        symbols = [
            SymbolConfig(cfg['symbol'], cfg['weight'])
            for cfg in optimal.values()
        ]
        
        # 타임프레임 (가장 점수 높은 것)
        best = max(optimal.values(), key=lambda x: x.get('score', 0))
        trend_tf = best.get('trend_tf', 'H1')
        entry_tf = best.get('entry_tf', 'M5')
        
        print(f"  심볼: {[s.symbol for s in symbols]}")
        print(f"  비중: {[s.weight for s in symbols]}")
        print(f"  타임프레임: {trend_tf}/{entry_tf}")
    else:
        print("⚠️ 기본 설정 사용")
        symbols = [
            SymbolConfig("NAS100", 40.0),
            SymbolConfig("BTCUSD", 35.0),
            SymbolConfig("XAUUSD", 25.0),
        ]
        trend_tf = "H1"
        entry_tf = "M5"
    
    config = LiveConfig(
        max_risk_percent=7.0,
        daily_loss_limit=10.0,
        symbols=symbols,
        trend_timeframe=trend_tf,
        entry_timeframe=entry_tf,
        scan_interval=60,
        dry_run=False,  # 실거래 모드
        # telegram_token="YOUR_BOT_TOKEN",
        # telegram_chat_id="YOUR_CHAT_ID",
    )
    
    bot = LiveTrader(config)
    bot.run()


if __name__ == "__main__":
    main()
