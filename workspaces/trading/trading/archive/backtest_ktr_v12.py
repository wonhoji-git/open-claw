"""
KTR 백테스트 v12 - 큰TF 판단 + 작은TF 진입

전략:
- 큰 TF: 추세 + BB위치 + 시그널 (방향 결정)
- 작은 TF: BB/지지선 터치 대기 (진입 타이밍)
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict

import sys
sys.path.append('src')
from strategy.detector import KimJikseonDetector, Signal
from data.economic_calendar import EconomicCalendar
from data.timezone_utils import get_current_session


# TF 조합 (큰TF → 작은TF) - 확장 + M15 추세
TF_COMBINATIONS = [
    # D1 추세
    ('D1', 'H4'),
    ('D1', 'H2'),
    ('D1', 'H1'),
    # H4 추세
    ('H4', 'H1'),
    ('H4', 'M30'),
    ('H4', 'M15'),
    ('H4', 'M5'),
    ('H4', 'M1'),
    # H2 추세
    ('H2', 'M15'),
    ('H2', 'M5'),
    ('H2', 'M1'),
    # H1 추세
    ('H1', 'M15'),
    ('H1', 'M5'),
    ('H1', 'M1'),
    # M15 추세 (빠른 거래)
    ('M15', 'M5'),
    ('M15', 'M1'),
]

# 심볼별 TF 오버라이드 (확장 + M15 추세)
SYMBOL_TF_OVERRIDE = {
    'XAUUSD': [
        ('H4', 'M15'), ('H4', 'M5'), 
        ('H2', 'M5'), ('H2', 'M1'), 
        ('H1', 'M5'), ('H1', 'M1'),
        ('M15', 'M5'), ('M15', 'M1'),
    ],
}


@dataclass
class EntryLevel:
    level: int
    price: float
    lots: float
    filled: bool = False
    closed: bool = False
    close_price: float = 0
    close_reason: str = ""
    pnl: float = 0


@dataclass 
class TradeResult:
    entry_time: datetime
    exit_time: datetime
    symbol: str
    direction: str
    trend_tf: str
    entry_tf: str
    entry_reason: str  # BB하단, BB상단, 지지선, 저항선
    entries: List[EntryLevel]
    total_pnl_usd: float


@dataclass
@dataclass
class BigTFAnalysis:
    """큰 TF 분석 결과"""
    trend: str  # long, short, none
    bb_position: str  # upper, middle, lower
    signal_score: int
    signal_direction: str  # long, short, none
    can_long: bool
    can_short: bool
    is_strong: bool = False  # 더블비 강력 시그널


class BacktesterV12:
    """v12 백테스터 - 큰TF 판단 + 작은TF 진입"""
    
    TICK_VALUES = {'NAS100': 1.0, 'XAUUSD': 100.0, 'BTCUSD': 1.0}
    
    TF_MAP = {
        'M1': mt5.TIMEFRAME_M1, 'M5': mt5.TIMEFRAME_M5,
        'M15': mt5.TIMEFRAME_M15, 'M30': mt5.TIMEFRAME_M30,
        'H1': mt5.TIMEFRAME_H1, 'H2': mt5.TIMEFRAME_H2, 
        'H4': mt5.TIMEFRAME_H4, 'D1': mt5.TIMEFRAME_D1,
    }
    
    def __init__(
        self,
        account_balance: float = 10000,
        base_risk_percent: float = 7.0,
        ktr_sl_buffer: float = 1.0,
        trailing_lock_percent: float = 50.0,
        bb_period: int = 20,
        bb_std: float = 2.0,
        min_score: int = 4,
    ):
        self.account_balance = account_balance
        self.base_risk = base_risk_percent
        self.ktr_sl_buffer = ktr_sl_buffer
        self.trailing_lock = trailing_lock_percent
        self.bb_period = bb_period
        self.bb_std = bb_std
        self.min_score = min_score
        
        self.detector = KimJikseonDetector(min_checks=min_score)
        self.economic_calendar = EconomicCalendar(30, 60)
        self.data_cache: Dict[str, pd.DataFrame] = {}
    
    def get_tick_value(self, symbol: str) -> float:
        for key, val in self.TICK_VALUES.items():
            if key in symbol.upper():
                return val
        return 1.0
    
    def load_data(self, symbol: str, tf_str: str, start: datetime, end: datetime) -> Optional[pd.DataFrame]:
        cache_key = f"{symbol}_{tf_str}"
        if cache_key in self.data_cache:
            return self.data_cache[cache_key]
        
        tf = self.TF_MAP.get(tf_str, mt5.TIMEFRAME_M5)
        rates = mt5.copy_rates_range(symbol, tf, start, end)
        
        if rates is None or len(rates) < 50:
            return None
        
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.rename(columns={'tick_volume': 'volume'})
        df = df.set_index('time')
        
        self.data_cache[cache_key] = df
        return df
    
    def analyze_big_tf(self, df: pd.DataFrame, current_time: datetime) -> Optional[BigTFAnalysis]:
        """큰 TF 분석: 추세 + BB위치 + 시그널"""
        data = df[df.index <= current_time].tail(100)
        if len(data) < 50:
            return None
        
        # 추세 (MA20 > MA50)
        ma20 = data['close'].rolling(20).mean().iloc[-1]
        ma50 = data['close'].rolling(50).mean().iloc[-1]
        current = data['close'].iloc[-1]
        
        if current > ma20 > ma50:
            trend = "long"
        elif current < ma20 < ma50:
            trend = "short"
        else:
            trend = "none"
        
        # BB 위치
        bb_basis = data['close'].rolling(self.bb_period).mean().iloc[-1]
        bb_std_val = data['close'].rolling(self.bb_period).std().iloc[-1]
        bb_upper = bb_basis + self.bb_std * bb_std_val
        bb_lower = bb_basis - self.bb_std * bb_std_val
        
        if current >= bb_upper * 0.995:
            bb_position = "upper"
        elif current <= bb_lower * 1.005:
            bb_position = "lower"
        else:
            bb_position = "middle"
        
        # 시그널 (7가지 조건)
        analysis_df = data.tail(200).reset_index(drop=True)
        signal = self.detector.analyze(analysis_df)
        signal_score = signal.score
        signal_direction = signal.signal.value if signal.signal != Signal.NONE else "none"
        
        # 진입 가능 여부 판단
        # 롱 가능: 추세 long + BB 상단 아님 + 시그널 long
        can_long = (
            trend == "long" and 
            bb_position != "upper" and
            signal_direction == "long" and
            signal_score >= self.min_score
        )
        
        # 숏 가능: 추세 short + BB 하단 아님 + 시그널 short
        can_short = (
            trend == "short" and 
            bb_position != "lower" and
            signal_direction == "short" and
            signal_score >= self.min_score
        )
        
        return BigTFAnalysis(
            trend=trend,
            bb_position=bb_position,
            signal_score=signal_score,
            signal_direction=signal_direction,
            can_long=can_long,
            can_short=can_short,
            is_strong=getattr(signal, 'is_strong', False)
        )
    
    def check_small_tf_entry(self, df: pd.DataFrame, current_time: datetime, 
                             direction: str) -> Optional[Tuple[str, float]]:
        """작은 TF에서 진입 타이밍 체크 (BB1/BB2/지지선 터치)"""
        data = df[df.index <= current_time].tail(50)
        if len(data) < self.bb_period + 5:
            return None
        
        current = data.iloc[-1]
        current_price = current['close']
        
        # BB1 계산 (20, 2, close) - 표준 볼린저
        bb1_basis = data['close'].rolling(self.bb_period).mean().iloc[-1]
        bb1_std_val = data['close'].rolling(self.bb_period).std().iloc[-1]
        bb1_upper = bb1_basis + self.bb_std * bb1_std_val
        bb1_lower = bb1_basis - self.bb_std * bb1_std_val
        
        # BB2 계산 (4, 4, open) - 김직선 더블비 핵심 설정
        bb2_basis = data['open'].rolling(4).mean().iloc[-1]
        bb2_std_val = data['open'].rolling(4).std().iloc[-1]
        bb2_upper = bb2_basis + 4.0 * bb2_std_val
        bb2_lower = bb2_basis - 4.0 * bb2_std_val
        
        # 지지/저항 레벨 찾기
        recent = data.tail(30)
        support_levels = []
        resistance_levels = []
        
        for i in range(2, len(recent) - 2):
            # 지지선 (저점)
            if (recent['low'].iloc[i] < recent['low'].iloc[i-1] and
                recent['low'].iloc[i] < recent['low'].iloc[i-2] and
                recent['low'].iloc[i] < recent['low'].iloc[i+1] and
                recent['low'].iloc[i] < recent['low'].iloc[i+2]):
                support_levels.append(recent['low'].iloc[i])
            
            # 저항선 (고점)
            if (recent['high'].iloc[i] > recent['high'].iloc[i-1] and
                recent['high'].iloc[i] > recent['high'].iloc[i-2] and
                recent['high'].iloc[i] > recent['high'].iloc[i+1] and
                recent['high'].iloc[i] > recent['high'].iloc[i+2]):
                resistance_levels.append(recent['high'].iloc[i])
        
        # 디버그: BB 위치 비교
        # print(f"  BB1: {bb1_lower:.2f}~{bb1_upper:.2f} | BB2: {bb2_lower:.2f}~{bb2_upper:.2f} | low:{current['low']:.2f} high:{current['high']:.2f}")
        
        if direction == "long":
            bb1_touch = current['low'] <= bb1_lower * 1.002    # BB1: close 기준 → low로 터치
            bb2_touch = current['open'] <= bb2_lower * 1.002   # BB2: open 기준 → open으로 터치
            
            if bb1_touch and bb2_touch:
                return ("BB더블", bb2_lower, True)  # 강력 시그널
            elif bb1_touch:
                return ("BB1하단", bb1_lower, False)
            elif bb2_touch:
                return ("BB2하단", bb2_lower, False)
            
            # 지지선 터치
            for support in sorted(support_levels, reverse=True):
                if support < current_price and current['low'] <= support * 1.003:
                    return ("지지선", support, False)
        
        elif direction == "short":
            bb1_touch = current['high'] >= bb1_upper * 0.998   # BB1: close 기준 → high로 터치
            bb2_touch = current['open'] >= bb2_upper * 0.998   # BB2: open 기준 → open으로 터치
            
            if bb1_touch and bb2_touch:
                return ("BB더블", bb2_upper, True)  # 강력 시그널
            elif bb1_touch:
                return ("BB1상단", bb1_upper, False)
            elif bb2_touch:
                return ("BB2상단", bb2_upper, False)
            
            # 저항선 터치
            for resistance in sorted(resistance_levels):
                if resistance > current_price and current['high'] >= resistance * 0.997:
                    return ("저항선", resistance, False)
        
        return None
    
    def calculate_ktr(self, df: pd.DataFrame, current_time: datetime, session: str = None) -> float:
        """세션별 TF별 KTR 산출"""
        data = df[df.index <= current_time]
        if len(data) < 5:
            return (data['high'] - data['low']).mean() if len(data) > 0 else 30
        
        # 세션별 시작 시간 (UTC)
        session_starts_utc = {'asia': 0, 'europe': 7, 'us': 13}
        
        if session:
            target_hour = session_starts_utc.get(session, 13)
            
            # 세션 첫 봉의 KTR 찾기
            for idx in range(len(data) - 1, max(0, len(data) - 100), -1):
                candle_time = data.index[idx]
                candle_hour = candle_time.hour
                if abs(candle_hour - target_hour) <= 1:
                    ktr = data.iloc[idx]['high'] - data.iloc[idx]['low']
                    if ktr > 0:
                        return ktr
        
        # fallback: 최근 20봉 평균
        return (data['high'] - data['low']).tail(20).mean()
    
    def get_session(self, current_time: datetime) -> str:
        """현재 시간의 세션 반환"""
        hour = current_time.hour
        if 0 <= hour < 7:
            return 'asia'
        elif 7 <= hour < 13:
            return 'europe'
        else:
            return 'us'
    
    def find_sl_level(self, df: pd.DataFrame, current_time: datetime, 
                      direction: str, entry_reason: str, touch_level: float,
                      session: str = None) -> Tuple[float, float]:
        """손절 레벨 계산, KTR 반환"""
        data = df[df.index <= current_time].tail(20)
        ktr = self.calculate_ktr(df, current_time, session)
        
        if direction == "long":
            # BB하단/지지선 아래로 SL
            recent_low = data['low'].min()
            sl = min(touch_level, recent_low) - ktr * self.ktr_sl_buffer
        else:
            # BB상단/저항선 위로 SL
            recent_high = data['high'].max()
            sl = max(touch_level, recent_high) + ktr * self.ktr_sl_buffer
        
        return sl, ktr
    
    def calculate_entries(self, direction, current_price, sl_price,
                          tick_value, account_balance, risk_percent, ktr: float = None,
                          is_strong: bool = False) -> List[EntryLevel]:
        """v12: 손절가까지 KTR 균등분할 (강력=5레벨, 일반=3레벨)"""
        total_risk = account_balance * (risk_percent / 100)
        distance_to_sl = abs(current_price - sl_price)
        
        if distance_to_sl * tick_value <= 0:
            return []
        
        # KTR이 있으면 분할, 없으면 단일
        if ktr and ktr > 0:
            max_levels = max(1, int(distance_to_sl / ktr))
            # 강력 시그널(더블비) = 최대 5레벨, 일반 = 최대 3레벨
            level_limit = 5 if is_strong else 3
            max_levels = min(max_levels, level_limit)
        else:
            max_levels = 1
        
        entries = []
        for i in range(max_levels):
            if direction == "long":
                entry_price = current_price - (i * ktr) if ktr else current_price
                if entry_price <= sl_price:
                    break
            else:
                entry_price = current_price + (i * ktr) if ktr else current_price
                if entry_price >= sl_price:
                    break
            
            level_sl_distance = abs(entry_price - sl_price)
            risk_per_level = total_risk / max_levels
            
            if level_sl_distance * tick_value > 0:
                lots = risk_per_level / (level_sl_distance * tick_value)
            else:
                lots = 0.01
            
            lots = max(0.01, min(round(lots, 2), 10.0))
            entries.append(EntryLevel(level=i+1, price=entry_price, lots=lots))
        
        return entries
    
    def simulate_trade(self, entry_df: pd.DataFrame, big_df: pd.DataFrame,
                       signal_time: datetime, direction: str, 
                       entries: List[EntryLevel], sl_price: float, 
                       tick_value: float) -> Tuple[Optional[List[EntryLevel]], datetime]:
        """거래 시뮬레이션"""
        filled_entries = []
        trailing_sl = {}
        
        future_data = entry_df[entry_df.index > signal_time]
        if len(future_data) == 0:
            return None, signal_time
        
        max_bars = min(500, len(future_data))
        
        for i in range(max_bars):
            candle = future_data.iloc[i]
            candle_time = future_data.index[i]
            
            # BB 계산 (큰TF 기준)
            big_data = big_df[big_df.index <= candle_time].tail(self.bb_period + 5)
            if len(big_data) < self.bb_period:
                continue
            
            bb_basis = big_data['close'].rolling(self.bb_period).mean().iloc[-1]
            bb_std_val = big_data['close'].rolling(self.bb_period).std().iloc[-1]
            bb_upper = bb_basis + self.bb_std * bb_std_val
            bb_lower = bb_basis - self.bb_std * bb_std_val
            
            # 진입 체결 (첫 봉에서)
            if i == 0:
                for entry in entries:
                    entry.filled = True
                    filled_entries.append(entry)
                    trailing_sl[entry.level] = sl_price
            
            # 청산 관리
            for entry in filled_entries:
                if entry.closed:
                    continue
                
                current_price = candle['close']
                
                # 트레일링 업데이트
                if direction == "long":
                    pnl_pct = ((current_price - entry.price) / entry.price) * 100
                else:
                    pnl_pct = ((entry.price - current_price) / entry.price) * 100
                
                if pnl_pct > 0:
                    lock_move = abs(current_price - entry.price) * (self.trailing_lock / 100)
                    if direction == "long":
                        new_sl = entry.price + lock_move
                        if new_sl > trailing_sl.get(entry.level, sl_price):
                            trailing_sl[entry.level] = new_sl
                    else:
                        new_sl = entry.price - lock_move
                        if new_sl < trailing_sl.get(entry.level, sl_price):
                            trailing_sl[entry.level] = new_sl
                
                # L1: BB 익절
                if entry.level == 1:
                    if direction == "long" and candle['high'] >= bb_upper:
                        self._close_entry(entry, bb_upper, 'bb_tp', direction, tick_value)
                    elif direction == "short" and candle['low'] <= bb_lower:
                        self._close_entry(entry, bb_lower, 'bb_tp', direction, tick_value)
                
                # L2: MA120 익절
                if entry.level == 2 and not entry.closed:
                    entry_data = entry_df[entry_df.index <= candle_time].tail(130)
                    if len(entry_data) >= 120:
                        ma120 = entry_data['close'].rolling(120).mean().iloc[-1]
                        if direction == "long" and candle['high'] >= ma120:
                            self._close_entry(entry, ma120, 'ma120_tp', direction, tick_value)
                        elif direction == "short" and candle['low'] <= ma120:
                            self._close_entry(entry, ma120, 'ma120_tp', direction, tick_value)
                
                # L3+: 트레일링 SL
                if not entry.closed:
                    entry_sl = trailing_sl.get(entry.level, sl_price)
                    if direction == "long" and candle['low'] <= entry_sl:
                        self._close_entry(entry, entry_sl, 'trailing', direction, tick_value)
                    elif direction == "short" and candle['high'] >= entry_sl:
                        self._close_entry(entry, entry_sl, 'trailing', direction, tick_value)
                
                # 원본 SL
                if not entry.closed:
                    if direction == "long" and candle['low'] <= sl_price:
                        self._close_entry(entry, sl_price, 'sl', direction, tick_value)
                    elif direction == "short" and candle['high'] >= sl_price:
                        self._close_entry(entry, sl_price, 'sl', direction, tick_value)
            
            if filled_entries and all(e.closed for e in filled_entries):
                return filled_entries, candle_time
        
        # 타임아웃
        if filled_entries:
            exit_time = future_data.index[min(max_bars - 1, len(future_data) - 1)]
            exit_price = future_data.iloc[min(max_bars - 1, len(future_data) - 1)]['close']
            for entry in filled_entries:
                if not entry.closed:
                    self._close_entry(entry, exit_price, 'timeout', direction, tick_value)
            return filled_entries, exit_time
        
        return None, signal_time
    
    def _close_entry(self, entry, close_price, reason, direction, tick_value):
        entry.closed = True
        entry.close_price = close_price
        entry.close_reason = reason
        if direction == "long":
            entry.pnl = (close_price - entry.price) * entry.lots * tick_value
        else:
            entry.pnl = (entry.price - close_price) * entry.lots * tick_value
    
    def run(self, symbol: str, days: int = 90) -> Optional[Dict]:
        tf_combos = SYMBOL_TF_OVERRIDE.get(symbol, TF_COMBINATIONS)
        
        print(f"\n{'='*60}")
        print(f"v12 백테스트: {symbol}")
        print(f"전략: 큰TF 판단 + 작은TF 진입")
        print(f"TF 조합: {len(tf_combos)}개")
        for t, e in tf_combos:
            print(f"  {t} → {e}")
        print(f"{'='*60}")
        
        end = datetime.now()
        start = end - timedelta(days=days)
        
        # 데이터 로드
        self.data_cache.clear()
        for trend_tf, entry_tf in tf_combos:
            self.load_data(symbol, trend_tf, start, end)
            self.load_data(symbol, entry_tf, start, end)
        
        # 기준 TF (M5로 순회)
        base_tf = 'M5'
        base_df = self.load_data(symbol, base_tf, start, end)
        if base_df is None or len(base_df) < 200:
            print("데이터 부족")
            return None
        
        tick_value = self.get_tick_value(symbol)
        
        trades = []
        tf_stats = {f"{t}+{e}": [] for t, e in tf_combos}
        entry_reason_stats = {
            'BB더블': [],  # 강력 시그널
            'BB1하단': [], 'BB1상단': [], 
            'BB2하단': [], 'BB2상단': [], 
            '지지선': [], '저항선': []
        }
        running_balance = self.account_balance
        last_trade_time = start
        
        timestamps = base_df.index.tolist()
        
        for current_time in timestamps[200:]:
            # 쿨다운 (20분)
            if (current_time - last_trade_time).total_seconds() < 1200:
                continue
            
            is_weekend = current_time.weekday() >= 5
            if is_weekend and 'BTC' not in symbol:
                continue
            
            # 경제지표 체크
            is_avoid, _ = self.economic_calendar.is_high_impact_time(current_time)
            if is_avoid:
                continue
            
            # 각 TF 조합 체크
            for trend_tf, entry_tf in tf_combos:
                big_df = self.load_data(symbol, trend_tf, start, end)
                small_df = self.load_data(symbol, entry_tf, start, end)
                
                if big_df is None or small_df is None:
                    continue
                
                # 1. 큰 TF 분석
                big_analysis = self.analyze_big_tf(big_df, current_time)
                if big_analysis is None:
                    continue
                
                # 방향 결정
                if big_analysis.can_long:
                    direction = "long"
                elif big_analysis.can_short:
                    direction = "short"
                else:
                    continue
                
                # 2. 작은 TF 진입 타이밍
                entry_check = self.check_small_tf_entry(small_df, current_time, direction)
                if entry_check is None:
                    continue
                
                entry_reason, touch_level, entry_is_strong = entry_check
                
                # 진입가
                small_data = small_df[small_df.index <= current_time]
                current_price = small_data['close'].iloc[-1]
                
                # 세션 판단
                session = self.get_session(current_time)
                
                # v12: 큰TF 기준 KTR로 손절 계산
                sl_price, ktr = self.find_sl_level(
                    big_df, current_time, direction, entry_reason, touch_level, session
                )
                
                # 강력 시그널: 큰TF 더블비 OR 작은TF BB더블
                is_strong = (big_analysis.is_strong if big_analysis else False) or entry_is_strong
                
                # 손익비 체크 (큰TF BB까지)
                big_data = big_df[big_df.index <= current_time].tail(30)
                bb_basis = big_data['close'].rolling(self.bb_period).mean().iloc[-1]
                bb_std_val = big_data['close'].rolling(self.bb_period).std().iloc[-1]
                
                if direction == "long":
                    tp_target = bb_basis + self.bb_std * bb_std_val
                    reward = tp_target - current_price
                else:
                    tp_target = bb_basis - self.bb_std * bb_std_val
                    reward = current_price - tp_target
                
                risk = abs(current_price - sl_price)
                if risk <= 0 or reward / risk < 1.0:  # 1.5→1.0 완화 (W패턴에서만 1.5 적용 예정)
                    continue
                
                # 진입 (손절가까지 KTR 균등분할, 강력=5레벨, 일반=3레벨)
                # is_strong은 위에서 계산됨 (큰TF 더블비 OR 작은TF BB더블)
                entries = self.calculate_entries(
                    direction, current_price, sl_price,
                    tick_value, running_balance, self.base_risk, ktr, is_strong
                )
                
                if not entries:
                    continue
                
                # 시뮬레이션
                filled_entries, exit_time = self.simulate_trade(
                    small_df, big_df, current_time, direction, entries, sl_price, tick_value
                )
                
                if filled_entries:
                    total_pnl = sum(e.pnl for e in filled_entries)
                    
                    trade = TradeResult(
                        entry_time=current_time,
                        exit_time=exit_time,
                        symbol=symbol,
                        direction=direction,
                        trend_tf=trend_tf,
                        entry_tf=entry_tf,
                        entry_reason=entry_reason,
                        entries=filled_entries,
                        total_pnl_usd=total_pnl,
                    )
                    
                    trades.append(trade)
                    tf_stats[f"{trend_tf}+{entry_tf}"].append(trade)
                    entry_reason_stats[entry_reason].append(trade)
                    
                    running_balance += total_pnl
                    last_trade_time = exit_time
                    
                    if running_balance <= 0:
                        break
                
                break  # 한 TF 조합에서 진입하면 다음 시간으로
        
        if not trades:
            print("거래 없음")
            return None
        
        return self._calc_results(trades, tf_stats, entry_reason_stats, running_balance)
    
    def _calc_results(self, trades, tf_stats, entry_reason_stats, final_balance) -> Dict:
        def calc_stats(trade_list):
            if not trade_list:
                return {'trades': 0, 'wins': 0, 'wr': 0, 'pnl': 0, 'pf': 0}
            wins = [t for t in trade_list if t.total_pnl_usd > 0]
            losses = [t for t in trade_list if t.total_pnl_usd < 0]
            gross_profit = sum(t.total_pnl_usd for t in wins) if wins else 0
            gross_loss = abs(sum(t.total_pnl_usd for t in losses)) if losses else 1
            return {
                'trades': len(trade_list),
                'wins': len(wins),
                'wr': len(wins) / len(trade_list) * 100 if trade_list else 0,
                'pnl': sum(t.total_pnl_usd for t in trade_list),
                'pf': gross_profit / gross_loss if gross_loss > 0 else 0
            }
        
        total = calc_stats(trades)
        
        # MDD
        equity = [self.account_balance]
        for t in trades:
            equity.append(equity[-1] + t.total_pnl_usd)
        peak = equity[0]
        max_dd = 0
        for e in equity:
            if e > peak:
                peak = e
            dd = (peak - e) / peak * 100 if peak > 0 else 0
            if dd > max_dd:
                max_dd = dd
        
        print(f"\n결과:")
        print(f"  전체: {total['trades']}거래 | 승률 {total['wr']:.1f}% | ${total['pnl']:.0f} | PF {total['pf']:.2f}")
        print(f"  MDD: {max_dd:.1f}%")
        
        print(f"\nTF 조합별:")
        tf_results = {}
        for tf_key, tf_trades in tf_stats.items():
            stats = calc_stats(tf_trades)
            tf_results[tf_key] = stats
            if stats['trades'] > 0:
                print(f"  {tf_key}: {stats['trades']}거래 | 승률 {stats['wr']:.1f}% | ${stats['pnl']:.0f}")
        
        print(f"\n진입 사유별:")
        reason_results = {}
        for reason, reason_trades in entry_reason_stats.items():
            stats = calc_stats(reason_trades)
            reason_results[reason] = stats
            if stats['trades'] > 0:
                print(f"  {reason}: {stats['trades']}거래 | 승률 {stats['wr']:.1f}% | ${stats['pnl']:.0f}")
        
        return {
            'total': total,
            'tf_stats': tf_results,
            'entry_reason_stats': reason_results,
            'max_drawdown': max_dd,
        }


def run_v12():
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    symbols = ["NAS100", "XAUUSD", "BTCUSD"]
    days = 90
    
    print("="*70)
    print("v12 백테스트: 큰TF 판단 + 작은TF 진입")
    print("-"*70)
    print("큰TF: 추세 + BB위치 + 시그널 (방향 결정)")
    print("작은TF: BB/지지선 터치 (진입 타이밍)")
    print("="*70)
    
    results = {}
    
    for symbol in symbols:
        mt5.symbol_select(symbol, True)
        bt = BacktesterV12()
        r = bt.run(symbol, days)
        if r:
            results[symbol] = r
    
    print("\n" + "="*70)
    print("v12 요약")
    print("="*70)
    
    total_pnl = 0
    total_trades = 0
    
    for symbol, r in results.items():
        t = r['total']
        print(f"{symbol}: {t['trades']}거래 | 승률 {t['wr']:.1f}% | ${t['pnl']:+.0f} | PF {t['pf']:.2f} | MDD {r['max_drawdown']:.1f}%")
        total_pnl += t['pnl']
        total_trades += t['trades']
    
    print("-"*70)
    print(f"총합: {total_trades}거래 | ${total_pnl:+.0f}")
    
    mt5.shutdown()


if __name__ == "__main__":
    run_v12()
