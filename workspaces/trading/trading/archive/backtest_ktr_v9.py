"""
KTR 백테스트 v9 - 쌍비 고도화

변경사항 (v8 대비):
1. 조건 완화 (거래 수 증가):
   - 반등 조건: 0.3% → 0.15%
   - W패턴 범위: 0.5% → 1%
   - BB 터치: 근처 0.5% 허용
   - 세션 제한 제거 (장 전체)

2. 손익비 개선:
   - 익절 목표: BB 반대편/중심선
   - 트레일링: 50% → 30%
   - 분할 익절: L1 1:1 익절, L2+ 트레일링
   - 손절: 1 KTR → 0.5 KTR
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
    tp_1to1: float = 0  # L1용 1:1 익절가


@dataclass 
class TradeResult:
    entry_time: datetime
    exit_time: datetime
    symbol: str
    direction: str
    signal_type: str
    entries: List[EntryLevel]
    total_pnl_usd: float


class SsangbiDetectorV2:
    """쌍비 전략 v2: 조건 완화 + 장 전체"""
    
    def __init__(self, bb_period: int = 20, bb_std: float = 2.0):
        self.bb_period = bb_period
        self.bb_std = bb_std
        self.pattern_state = {}
        
        # v9 완화된 파라미터
        self.bounce_threshold = 0.0015  # 0.3% → 0.15%
        self.w_pattern_tolerance = 0.01  # 0.5% → 1%
        self.bb_touch_tolerance = 0.005  # 근처 0.5% 허용
        self.timeout_seconds = 2400  # 30분 → 40분 (더 여유있게)
    
    def reset_session(self, symbol: str):
        if symbol in self.pattern_state:
            del self.pattern_state[symbol]
    
    def check(self, symbol: str, df: pd.DataFrame, current_time: datetime, 
              session_start_minutes: int, ktr: float, debug: bool = False) -> Optional[Dict]:
        """쌍비 체크 - 세션 제한 없음, 조건 완화"""
        
        if len(df) < self.bb_period + 10:
            return None
        
        # BB 계산
        bb_basis = df['close'].rolling(self.bb_period).mean()
        bb_std_val = df['close'].rolling(self.bb_period).std()
        bb_upper = bb_basis + self.bb_std * bb_std_val
        bb_lower = bb_basis - self.bb_std * bb_std_val
        bb_middle = bb_basis
        
        curr = df.iloc[-1]
        curr_upper = bb_upper.iloc[-1]
        curr_lower = bb_lower.iloc[-1]
        curr_middle = bb_middle.iloc[-1]
        
        state = self.pattern_state.get(symbol, None)
        
        # 상태 없음 → 1차 터치 감지 (완화: 근처 0.5%)
        if state is None:
            # BB 하단 터치 또는 근처 (W패턴 시작)
            lower_touch_zone = curr_lower * (1 + self.bb_touch_tolerance)
            if curr['low'] <= lower_touch_zone:
                self.pattern_state[symbol] = {
                    'first_touch_time': current_time,
                    'first_touch_price': curr['low'],
                    'direction': 'long',
                    'bounced': False,
                    'highest_after_touch': curr['high'],
                    'bb_middle': curr_middle,
                    'bb_upper': curr_upper,
                }
                if debug:
                    print(f"  [쌍비v2] {symbol} BB하단 1차 터치 @ {curr['low']:.2f}")
            # BB 상단 터치 또는 근처 (M패턴 시작)
            upper_touch_zone = curr_upper * (1 - self.bb_touch_tolerance)
            if curr['high'] >= upper_touch_zone:
                self.pattern_state[symbol] = {
                    'first_touch_time': current_time,
                    'first_touch_price': curr['high'],
                    'direction': 'short',
                    'bounced': False,
                    'lowest_after_touch': curr['low'],
                    'bb_middle': curr_middle,
                    'bb_lower': curr_lower,
                }
                if debug:
                    print(f"  [쌍비v2] {symbol} BB상단 1차 터치 @ {curr['high']:.2f}")
            return None
        
        # 타임아웃 체크 (40분)
        if (current_time - state['first_touch_time']).total_seconds() > self.timeout_seconds:
            del self.pattern_state[symbol]
            return None
        
        if state['direction'] == 'long':
            # 반등 확인 (완화: 0.15%)
            if not state['bounced']:
                state['highest_after_touch'] = max(state['highest_after_touch'], curr['high'])
                bounce_threshold = state['first_touch_price'] * (1 + self.bounce_threshold)
                if curr['high'] >= bounce_threshold:
                    state['bounced'] = True
                    if debug:
                        print(f"  [쌍비v2] {symbol} 1차 반등 확인 @ {curr['high']:.2f}")
                return None
            
            # 2차 터치 (완화: BB 근처 0.5%)
            lower_touch_zone = curr_lower * (1 + self.bb_touch_tolerance)
            if not state.get('second_touch') and curr['low'] <= lower_touch_zone:
                second_low = curr['low']
                first_low = state['first_touch_price']
                
                # W 패턴 (완화: 1% 허용)
                if second_low >= first_low * (1 - self.w_pattern_tolerance):
                    state['second_touch'] = True
                    state['second_touch_price'] = second_low
                    state['w_support'] = min(first_low, second_low)
                    if debug:
                        print(f"  [쌍비v2] {symbol} BB하단 2차 터치 @ {second_low:.2f} (W패턴)")
                return None
            
            # 2차 터치 후 지지 확인 → 진입
            if state.get('second_touch'):
                if curr['close'] > state['second_touch_price'] * 1.001:
                    w_support = state['w_support']
                    sl_price = w_support - (ktr * 0.5)  # 타이트 SL: 0.5 KTR
                    
                    result = {
                        'direction': 'long', 
                        'sl_price': sl_price, 
                        'w_support': w_support,
                        'bb_middle': state.get('bb_middle', curr_middle),
                        'bb_opposite': state.get('bb_upper', curr_upper),
                    }
                    
                    if debug:
                        print(f"  [쌍비v2] {symbol} W패턴 진입! SL: {sl_price:.2f}")
                    
                    del self.pattern_state[symbol]
                    return result
        
        elif state['direction'] == 'short':
            # 하락 확인 (완화: 0.15%)
            if not state['bounced']:
                state['lowest_after_touch'] = min(state['lowest_after_touch'], curr['low'])
                bounce_threshold = state['first_touch_price'] * (1 - self.bounce_threshold)
                if curr['low'] <= bounce_threshold:
                    state['bounced'] = True
                    if debug:
                        print(f"  [쌍비v2] {symbol} 1차 하락 확인 @ {curr['low']:.2f}")
                return None
            
            # 2차 터치 (완화: BB 근처 0.5%)
            upper_touch_zone = curr_upper * (1 - self.bb_touch_tolerance)
            if not state.get('second_touch') and curr['high'] >= upper_touch_zone:
                second_high = curr['high']
                first_high = state['first_touch_price']
                
                # M 패턴 (완화: 1% 허용)
                if second_high <= first_high * (1 + self.w_pattern_tolerance):
                    state['second_touch'] = True
                    state['second_touch_price'] = second_high
                    state['m_resistance'] = max(first_high, second_high)
                    if debug:
                        print(f"  [쌍비v2] {symbol} BB상단 2차 터치 @ {second_high:.2f} (M패턴)")
                return None
            
            # 2차 터치 후 저항 확인 → 진입
            if state.get('second_touch'):
                if curr['close'] < state['second_touch_price'] * 0.999:
                    m_resistance = state['m_resistance']
                    sl_price = m_resistance + (ktr * 0.5)  # 타이트 SL: 0.5 KTR
                    
                    result = {
                        'direction': 'short', 
                        'sl_price': sl_price, 
                        'm_resistance': m_resistance,
                        'bb_middle': state.get('bb_middle', curr_middle),
                        'bb_opposite': state.get('bb_lower', curr_lower),
                    }
                    
                    if debug:
                        print(f"  [쌍비v2] {symbol} M패턴 진입! SL: {sl_price:.2f}")
                    
                    del self.pattern_state[symbol]
                    return result
        
        return None


class BacktesterV9:
    """v9 백테스터 - 쌍비 고도화"""
    
    TICK_VALUES = {'NAS100': 1.0, 'XAUUSD': 100.0, 'BTCUSD': 1.0}
    
    TF_MAP = {
        'M1': mt5.TIMEFRAME_M1, 'M5': mt5.TIMEFRAME_M5,
        'M15': mt5.TIMEFRAME_M15, 'H1': mt5.TIMEFRAME_H1,
        'H2': mt5.TIMEFRAME_H2, 'H4': mt5.TIMEFRAME_H4,
        'D1': mt5.TIMEFRAME_D1,
    }
    
    SYMBOL_CONFIG = {
        'NAS100': {
            'trend_tf': 'H1',
            'entry_tf': 'M5',
            'use_ssangbi': True,
        },
        'XAUUSD': {
            'trend_tf': 'H2',
            'entry_tf': 'M5',
            'use_ssangbi': False,
        },
        'BTCUSD': {
            'trend_tf': 'D1',
            'entry_tf': 'H1',
            'use_ssangbi': False,
        },
    }
    
    def __init__(
        self,
        account_balance: float = 10000,
        base_risk_percent: float = 7.0,
        ktr_sl_buffer: float = 0.5,  # v9: 타이트 SL
        trailing_lock_percent: float = 30.0,  # v9: 30% 이익 락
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
        
        self.detector = KimJikseonDetector(min_checks=min_score)
        self.ssangbi = SsangbiDetectorV2(bb_period, bb_std)  # v2 사용
        self.economic_calendar = EconomicCalendar(30, 60)
    
    def get_tick_value(self, symbol: str) -> float:
        for key, val in self.TICK_VALUES.items():
            if key in symbol.upper():
                return val
        return 1.0
    
    def get_session(self, dt: datetime) -> Tuple[str, bool, int]:
        session_name, is_obs, minutes_left, _ = get_current_session(dt)
        return session_name, is_obs, minutes_left
    
    def get_session_start_minutes(self, dt: datetime, session: str) -> int:
        session_starts_utc = {'asia': 0, 'europe': 7, 'us': 13}
        start_hour = session_starts_utc.get(session, 0)
        current_minutes = dt.hour * 60 + dt.minute
        start_minutes = start_hour * 60
        elapsed = current_minutes - start_minutes
        if elapsed < 0:
            elapsed += 24 * 60
        return elapsed
    
    def get_trend(self, df: pd.DataFrame) -> str:
        if len(df) < 50:
            return "none"
        ma20 = df['close'].rolling(20).mean().iloc[-1]
        ma50 = df['close'].rolling(50).mean().iloc[-1]
        current = df['close'].iloc[-1]
        if current > ma20 > ma50:
            return "long"
        elif current < ma20 < ma50:
            return "short"
        return "none"
    
    def find_support_resistance(self, df, current_price, direction) -> float:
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
            return max(levels) if levels else recent['low'].min()
        else:
            for i in range(2, len(recent) - 2):
                if (recent['high'].iloc[i] > recent['high'].iloc[i-1] and
                    recent['high'].iloc[i] > recent['high'].iloc[i-2] and
                    recent['high'].iloc[i] > recent['high'].iloc[i+1] and
                    recent['high'].iloc[i] > recent['high'].iloc[i+2]):
                    if recent['high'].iloc[i] > current_price:
                        levels.append(recent['high'].iloc[i])
            return min(levels) if levels else recent['high'].max()
    
    def find_nearest_barrier(self, df, current_price, direction) -> Optional[float]:
        if len(df) < 120:
            return None
        
        ma60 = df['close'].rolling(60).mean().iloc[-1]
        ma120 = df['close'].rolling(120).mean().iloc[-1]
        
        bb_basis = df['close'].rolling(self.bb_period).mean().iloc[-1]
        bb_std_val = df['close'].rolling(self.bb_period).std().iloc[-1]
        bb_upper = bb_basis + self.bb_std * bb_std_val
        bb_lower = bb_basis - self.bb_std * bb_std_val
        
        if direction == "long":
            barriers = []
            if bb_upper > current_price:
                barriers.append(bb_upper)
            for ma in [ma60, ma120]:
                if ma > current_price:
                    barriers.append(ma)
            return min(barriers) if barriers else None
        else:
            barriers = []
            if bb_lower < current_price:
                barriers.append(bb_lower)
            for ma in [ma60, ma120]:
                if ma < current_price:
                    barriers.append(ma)
            return max(barriers) if barriers else None
    
    def check_risk_reward(self, current_price, direction, sl_price, barrier, min_rr=1.2) -> Tuple[bool, float]:
        if barrier is None:
            return True, 999
        
        risk = abs(current_price - sl_price)
        if direction == "long":
            reward = barrier - current_price
        else:
            reward = current_price - barrier
        
        if risk <= 0:
            return False, 0
        
        rr_ratio = reward / risk
        return rr_ratio >= min_rr, rr_ratio
    
    def calculate_ktr(self, df: pd.DataFrame, current_idx: int, session: str) -> float:
        session_starts_utc = {'asia': 0, 'europe': 7, 'us': 13}
        target_hour = session_starts_utc.get(session, 13)
        
        for i in range(current_idx - 1, max(0, current_idx - 200), -1):
            candle_time = df.index[i]
            if abs(candle_time.hour - target_hour) <= 1:
                ktr = df.iloc[i]['high'] - df.iloc[i]['low']
                if ktr > 0:
                    return ktr
        
        recent = df.iloc[max(0, current_idx-20):current_idx]
        return (recent['high'] - recent['low']).mean() if len(recent) > 0 else 30
    
    def calculate_entries(self, direction, current_price, sr_level, ktr, sl_price,
                          tick_value, account_balance, risk_percent,
                          ssangbi_data: Optional[Dict] = None) -> List[EntryLevel]:
        total_risk = account_balance * (risk_percent / 100)
        distance_to_sr = abs(current_price - sr_level)
        max_levels = max(1, int(distance_to_sr / ktr) + 1)
        max_levels = min(max_levels, 5)
        
        entries = []
        for i in range(max_levels):
            if direction == "long":
                entry_price = current_price - (i * ktr)
                if entry_price < sr_level:
                    break
            else:
                entry_price = current_price + (i * ktr)
                if entry_price > sr_level:
                    break
            
            distance_to_sl = abs(entry_price - sl_price)
            risk_per_level = total_risk / max_levels
            
            if distance_to_sl * tick_value > 0:
                lots = risk_per_level / (distance_to_sl * tick_value)
            else:
                lots = 0.01
            
            lots = max(0.01, min(round(lots, 2), 10.0))
            
            # L1: 1:1 익절가 계산
            if direction == "long":
                tp_1to1 = entry_price + distance_to_sl
            else:
                tp_1to1 = entry_price - distance_to_sl
            
            entries.append(EntryLevel(
                level=i+1, 
                price=entry_price, 
                lots=lots,
                tp_1to1=tp_1to1
            ))
        
        return entries
    
    def simulate_trade(self, df, signal_idx, direction, entries, sl_price, tick_value,
                       ssangbi_data: Optional[Dict] = None):
        """쌍비 손익비 개선: L1 1:1 익절, L2+ 트레일링"""
        filled_entries = []
        trailing_sl = {}
        
        # 쌍비용 TP 목표
        bb_middle = ssangbi_data.get('bb_middle') if ssangbi_data else None
        bb_opposite = ssangbi_data.get('bb_opposite') if ssangbi_data else None
        
        for i in range(signal_idx, min(signal_idx + 500, len(df))):
            candle = df.iloc[i]
            
            if i < self.bb_period + 5:
                continue
            
            lookback_df = df.iloc[:i+1]
            bb_basis = lookback_df['close'].rolling(self.bb_period).mean()
            bb_std_val = lookback_df['close'].rolling(self.bb_period).std()
            bb_upper = (bb_basis + self.bb_std * bb_std_val).iloc[-1]
            bb_lower = (bb_basis - self.bb_std * bb_std_val).iloc[-1]
            bb_mid = bb_basis.iloc[-1]
            
            # 진입 체결
            for entry in entries:
                if entry.filled or entry.closed:
                    continue
                if direction == "long" and candle['low'] <= entry.price:
                    entry.filled = True
                    filled_entries.append(entry)
                    trailing_sl[entry.level] = sl_price
                elif direction == "short" and candle['high'] >= entry.price:
                    entry.filled = True
                    filled_entries.append(entry)
                    trailing_sl[entry.level] = sl_price
            
            # 청산 관리
            for entry in filled_entries:
                if entry.closed:
                    continue
                
                current_price = candle['close']
                
                # 트레일링 업데이트 (30% 락)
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
                
                # L1: 1:1 익절 (쌍비)
                if entry.level == 1 and ssangbi_data:
                    if direction == "long" and candle['high'] >= entry.tp_1to1:
                        self._close_entry(entry, entry.tp_1to1, '1:1', direction, tick_value)
                    elif direction == "short" and candle['low'] <= entry.tp_1to1:
                        self._close_entry(entry, entry.tp_1to1, '1:1', direction, tick_value)
                
                # L1: BB 익절 (일반)
                elif entry.level == 1 and not ssangbi_data:
                    if direction == "long" and candle['high'] >= bb_upper:
                        self._close_entry(entry, bb_upper, 'bb', direction, tick_value)
                    elif direction == "short" and candle['low'] <= bb_lower:
                        self._close_entry(entry, bb_lower, 'bb', direction, tick_value)
                
                # L2+: 트레일링/SL (쌍비: BB 중심선/반대편 목표)
                elif entry.level >= 2:
                    entry_sl = trailing_sl.get(entry.level, sl_price)
                    
                    # 쌍비: BB 반대편 도달시 익절
                    if ssangbi_data and bb_opposite:
                        if direction == "long" and candle['high'] >= bb_opposite:
                            self._close_entry(entry, bb_opposite, 'bb_opposite', direction, tick_value)
                        elif direction == "short" and candle['low'] <= bb_opposite:
                            self._close_entry(entry, bb_opposite, 'bb_opposite', direction, tick_value)
                    
                    # 트레일링 SL
                    if not entry.closed:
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
                return filled_entries, i
        
        # 타임아웃
        if filled_entries:
            exit_price = df.iloc[min(signal_idx + 499, len(df) - 1)]['close']
            for entry in filled_entries:
                if not entry.closed:
                    self._close_entry(entry, exit_price, 'timeout', direction, tick_value)
            return filled_entries, min(signal_idx + 499, len(df) - 1)
        
        return None, signal_idx
    
    def _close_entry(self, entry, close_price, reason, direction, tick_value):
        entry.closed = True
        entry.close_price = close_price
        entry.close_reason = reason
        if direction == "long":
            entry.pnl = (close_price - entry.price) * entry.lots * tick_value
        else:
            entry.pnl = (entry.price - close_price) * entry.lots * tick_value
    
    def run(self, symbol: str, days: int = 90) -> Optional[Dict]:
        config = self.SYMBOL_CONFIG.get(symbol, {
            'trend_tf': 'H1', 'entry_tf': 'M5', 'use_ssangbi': False
        })
        
        print(f"\n{'='*60}")
        print(f"v9 백테스트: {symbol}")
        print(f"추세: {config['trend_tf']} → 진입: {config['entry_tf']}")
        print(f"쌍비: {'ON (v2 고도화)' if config['use_ssangbi'] else 'OFF'}")
        print(f"트레일링: {self.trailing_lock}% | SL버퍼: {self.ktr_sl_buffer} KTR")
        print(f"{'='*60}")
        
        end = datetime.now()
        start = end - timedelta(days=days)
        
        entry_tf_mt5 = self.TF_MAP.get(config['entry_tf'], mt5.TIMEFRAME_M5)
        rates = mt5.copy_rates_range(symbol, entry_tf_mt5, start, end)
        
        if rates is None or len(rates) < 200:
            print("데이터 부족")
            return None
        
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.rename(columns={'tick_volume': 'volume'})
        df = df.set_index('time')
        
        trend_tf_mt5 = self.TF_MAP.get(config['trend_tf'], mt5.TIMEFRAME_H1)
        trend_rates = mt5.copy_rates_range(symbol, trend_tf_mt5, start, end)
        trend_df = None
        if trend_rates is not None:
            trend_df = pd.DataFrame(trend_rates)
            trend_df['time'] = pd.to_datetime(trend_df['time'], unit='s')
        
        tick_value = self.get_tick_value(symbol)
        
        trades = []
        normal_trades = []
        ssangbi_trades = []
        running_balance = self.account_balance
        last_trade_idx = -50
        last_session = None
        
        for i in range(200, len(df)):
            if i - last_trade_idx < 20:
                continue
            
            current_time = df.index[i]
            is_weekend = current_time.weekday() >= 5
            
            if is_weekend and 'BTC' not in symbol:
                continue
            
            if not (is_weekend and 'BTC' in symbol):
                session, is_obs, minutes_left = self.get_session(current_time)
                # v9: 세션 제한 완화 (관찰 시간만 스킵)
                if session == "closed":
                    continue
                # 관찰 시간: 5분만 스킵 (60분 → 5분)
                if is_obs and minutes_left > 55:
                    continue
            else:
                session = "weekend"
                minutes_left = 999
            
            # 세션 변경 시 쌍비 리셋
            if session != last_session:
                self.ssangbi.reset_session(symbol)
                last_session = session
            
            # 경제지표 체크
            is_avoid, _ = self.economic_calendar.is_high_impact_time(current_time)
            if is_avoid:
                continue
            
            # 추세 확인
            trend = "none"
            if trend_df is not None:
                trend_data = trend_df[trend_df['time'] <= current_time].tail(50)
                if len(trend_data) >= 20:
                    trend = self.get_trend(trend_data)
            
            direction = None
            signal_type = "normal"
            ssangbi_data = None
            
            analysis_df = df.iloc[i-199:i+1].copy().reset_index(drop=True)
            current_price = df.iloc[i]['close']
            ktr = self.calculate_ktr(df, i, session)
            
            # 1. 쌍비 체크 (장 전체, 조건 완화)
            if config['use_ssangbi']:
                session_minutes = self.get_session_start_minutes(current_time, session)
                ssangbi_df = df.iloc[max(0,i-50):i+1].copy()
                ssangbi_result = self.ssangbi.check(symbol, ssangbi_df, current_time, session_minutes, ktr, debug=True)
                
                if ssangbi_result:
                    direction = ssangbi_result['direction']
                    signal_type = "ssangbi"
                    ssangbi_data = ssangbi_result
            
            # 2. 일반 시그널
            if direction is None:
                signal = self.detector.analyze(analysis_df)
                
                if signal.signal != Signal.NONE:
                    if trend != "none" and signal.signal.value == trend:
                        direction = signal.signal.value
                        signal_type = "normal"
            
            if direction is None:
                continue
            
            # 진입 로직
            sr_level = self.find_support_resistance(analysis_df, current_price, direction)
            
            if ssangbi_data:
                sl_price = ssangbi_data['sl_price']
            else:
                if direction == "long":
                    sl_price = sr_level - (ktr * self.ktr_sl_buffer)
                else:
                    sl_price = sr_level + (ktr * self.ktr_sl_buffer)
            
            # 손익비 체크 (쌍비는 1:1 보장되므로 스킵)
            if signal_type != "ssangbi":
                barrier = self.find_nearest_barrier(analysis_df, current_price, direction)
                rr_ok, _ = self.check_risk_reward(current_price, direction, sl_price, barrier)
                if not rr_ok:
                    continue
            
            entries = self.calculate_entries(
                direction, current_price, sr_level, ktr, sl_price,
                tick_value, running_balance, self.base_risk, ssangbi_data
            )
            
            if not entries:
                continue
            
            filled_entries, exit_idx = self.simulate_trade(
                df, i, direction, entries, sl_price, tick_value, ssangbi_data
            )
            
            if filled_entries:
                total_pnl = sum(e.pnl for e in filled_entries)
                
                trade = TradeResult(
                    entry_time=df.index[i],
                    exit_time=df.index[exit_idx],
                    symbol=symbol,
                    direction=direction,
                    signal_type=signal_type,
                    entries=filled_entries,
                    total_pnl_usd=total_pnl,
                )
                
                trades.append(trade)
                if signal_type == "ssangbi":
                    ssangbi_trades.append(trade)
                else:
                    normal_trades.append(trade)
                
                running_balance += total_pnl
                
                if running_balance <= 0:
                    break
                
                last_trade_idx = exit_idx
        
        if not trades:
            print("거래 없음")
            return None
        
        return self._calc_results(trades, normal_trades, ssangbi_trades, running_balance)
    
    def _calc_results(self, trades, normal_trades, ssangbi_trades, final_balance) -> Dict:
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
        normal = calc_stats(normal_trades)
        ssangbi = calc_stats(ssangbi_trades)
        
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
        print(f"  일반: {normal['trades']}거래 | 승률 {normal['wr']:.1f}% | ${normal['pnl']:.0f}")
        print(f"  쌍비: {ssangbi['trades']}거래 | 승률 {ssangbi['wr']:.1f}% | ${ssangbi['pnl']:.0f} | PF {ssangbi['pf']:.2f}")
        print(f"  MDD: {max_dd:.1f}%")
        
        return {
            'total': total,
            'normal': normal,
            'ssangbi': ssangbi,
            'max_drawdown': max_dd,
        }


def run_v9():
    """v9 백테스트 실행"""
    
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    symbols = ["NAS100", "XAUUSD", "BTCUSD"]
    days = 90
    
    print("="*70)
    print("v9 백테스트: 쌍비 고도화")
    print("-"*70)
    print("조건 완화: 반등 0.15% | W패턴 1% | BB근처 0.5% | 장전체")
    print("손익비 개선: L1 1:1 익절 | L2+ BB반대편 | 트레일링 30%")
    print("="*70)
    
    results = {}
    
    for symbol in symbols:
        mt5.symbol_select(symbol, True)
        bt = BacktesterV9()
        r = bt.run(symbol, days)
        if r:
            results[symbol] = r
    
    # 요약
    print("\n" + "="*70)
    print("v9 요약")
    print("="*70)
    
    total_pnl = 0
    total_trades = 0
    total_ssangbi = 0
    
    for symbol, r in results.items():
        t = r['total']
        s = r['ssangbi']
        print(f"{symbol}: {t['trades']}거래 (쌍비 {s['trades']}) | 승률 {t['wr']:.1f}% | ${t['pnl']:+.0f} | MDD {r['max_drawdown']:.1f}%")
        total_pnl += t['pnl']
        total_trades += t['trades']
        total_ssangbi += s['trades']
    
    print("-"*70)
    print(f"총합: {total_trades}거래 (쌍비 {total_ssangbi}) | ${total_pnl:+.0f}")
    
    mt5.shutdown()


if __name__ == "__main__":
    run_v9()
