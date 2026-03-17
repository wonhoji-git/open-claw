"""
KTR 백테스트 v7 - 완전 통합 버전

v5 핵심 로직:
✓ KTR 분할 진입 (3-5단계)
✓ 균등 손실 배분
✓ 부분 익절 (L1→BB, L2→MA120, L3→트레일링)
✓ 트레일링 스탑 (50% 이익 락)
✓ 전날 미장 시가/종가 지지/저항
✓ 세션 기반 (장초반 관찰, 세션 내 청산)
✓ 경제지표 회피

v6 새 기능:
✓ 멀티타임프레임 (H1 추세 + M5 진입)
✓ 추세/시그널 방향 일치 필터
✓ 패턴 매칭 리스크 부스트 (+1~2%)
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from dataclasses import dataclass
from typing import List, Optional, Tuple, Dict
from enum import Enum
from collections import defaultdict

import sys
sys.path.append('src')
from strategy.detector import KimJikseonDetector, Signal
from data.economic_calendar import EconomicCalendar
from data.timezone_utils import get_current_session


class Session(Enum):
    ASIA = "asia"
    EUROPE = "europe"
    US = "us"
    CLOSED = "closed"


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
    session: str
    direction: str
    signal_score: int
    trend_direction: str
    entries: List[EntryLevel]
    total_pnl_usd: float
    total_pnl_percent: float
    risk_boosted: bool
    boost_amount: float


class PatternTracker:
    """패턴 추적기"""
    
    def __init__(self, min_trades: int = 5, min_wr: float = 65, min_pf: float = 1.5):
        self.trades: List[TradeResult] = []
        self.min_trades = min_trades
        self.min_wr = min_wr
        self.min_pf = min_pf
    
    def add_trade(self, trade: TradeResult):
        self.trades.append(trade)
    
    def get_risk_boost(self, symbol, session, direction, score) -> float:
        recent = self.trades[-100:] if len(self.trades) > 100 else self.trades
        score_bucket = "high" if score >= 6 else "low"
        
        matching = [
            t for t in recent
            if t.symbol == symbol and t.session == session and t.direction == direction
            and (("high" if t.signal_score >= 6 else "low") == score_bucket)
        ]
        
        if len(matching) < self.min_trades:
            return 0.0
        
        wins = [t for t in matching if t.total_pnl_usd > 0]
        losses = [t for t in matching if t.total_pnl_usd < 0]
        
        win_rate = len(wins) / len(matching) * 100
        gross_profit = sum(t.total_pnl_usd for t in wins) if wins else 0
        gross_loss = abs(sum(t.total_pnl_usd for t in losses)) if losses else 1
        pf = gross_profit / gross_loss if gross_loss > 0 else 0
        
        if win_rate < self.min_wr or pf < self.min_pf:
            return 0.0
        
        if win_rate >= 75 and pf >= 2.0:
            return 2.0
        elif win_rate >= 70 and pf >= 1.8:
            return 1.5
        return 1.0


class BacktesterV7:
    """v7 완전 통합 백테스터"""
    
    TICK_VALUES = {
        'NAS100': 1.0,
        'XAUUSD': 100.0,
        'BTCUSD': 1.0,
    }
    
    TF_MAP = {
        'M1': mt5.TIMEFRAME_M1, 'M5': mt5.TIMEFRAME_M5,
        'M15': mt5.TIMEFRAME_M15, 'H1': mt5.TIMEFRAME_H1,
        'H2': mt5.TIMEFRAME_H2, 'H4': mt5.TIMEFRAME_H4,
        'D1': mt5.TIMEFRAME_D1,
    }
    
    def __init__(
        self,
        account_balance: float = 10000,
        base_risk_percent: float = 7.0,
        max_risk_boost: float = 2.0,
        ktr_sl_buffer: float = 1.0,
        trailing_lock_percent: float = 50.0,
        trend_tf: str = "H1",
        entry_tf: str = "M5",
        ma_long: int = 120,
        bb_period: int = 20,
        bb_std: float = 2.0,
        session_observation_minutes: int = 60,
        min_score: int = 4,
        use_multi_tf: bool = True,
        use_pattern_boost: bool = True,
    ):
        self.account_balance = account_balance
        self.base_risk = base_risk_percent
        self.max_risk_boost = max_risk_boost
        self.ktr_sl_buffer = ktr_sl_buffer
        self.trailing_lock = trailing_lock_percent
        self.trend_tf = trend_tf
        self.entry_tf = entry_tf
        self.ma_long = ma_long
        self.bb_period = bb_period
        self.bb_std = bb_std
        self.session_obs = session_observation_minutes
        self.use_multi_tf = use_multi_tf
        self.use_pattern_boost = use_pattern_boost
        
        self.detector = KimJikseonDetector(min_checks=min_score)
        self.economic_calendar = EconomicCalendar(30, 60)
        self.pattern_tracker = PatternTracker()
    
    def get_tick_value(self, symbol: str) -> float:
        for key, val in self.TICK_VALUES.items():
            if key in symbol.upper():
                return val
        return 1.0
    
    def get_session(self, dt: datetime) -> Tuple[str, bool, int]:
        session_name, is_obs, minutes_left, _ = get_current_session(dt)
        return session_name, is_obs, minutes_left
    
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
    
    def calculate_ktr(self, df: pd.DataFrame, current_idx: int, session: str) -> float:
        """
        세션 첫 봉 기준 KTR (김직선 원본)
        - 매매 TF = KTR 기준 TF (진입 TF df 사용)
        """
        # 세션 시작 시간 (UTC)
        session_starts_utc = {
            'asia': 0,
            'europe': 7,
            'us': 13,
        }
        target_hour = session_starts_utc.get(session, 13)
        
        # 진입 TF 데이터에서 해당 세션 첫 봉 찾기
        for i in range(current_idx - 1, max(0, current_idx - 200), -1):
            candle_time = df.index[i]
            if abs(candle_time.hour - target_hour) <= 1:
                ktr = df.iloc[i]['high'] - df.iloc[i]['low']
                if ktr > 0:
                    return ktr
        
        # fallback: 평균 변동폭
        recent = df.iloc[max(0, current_idx-20):current_idx]
        return (recent['high'] - recent['low']).mean() if len(recent) > 0 else 30
    
    def get_us_prev_session(self, df: pd.DataFrame, current_idx: int) -> Tuple[float, float]:
        current_time = df.index[current_idx]
        lookback_start = max(0, current_idx - 576)
        
        us_candles = []
        for i in range(lookback_start, current_idx):
            candle_time = df.index[i]
            if 13 <= candle_time.hour < 22:
                if candle_time.date() < current_time.date():
                    us_candles.append(df.iloc[i])
        
        if not us_candles:
            return 0, 0
        return us_candles[0]['open'], us_candles[-1]['close']
    
    def find_support_resistance(self, df, current_price, direction, us_open, us_close) -> float:
        lookback = 50
        recent = df.tail(lookback)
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
        롱: 위에 있는 장벽 중 가장 가까운 것
        숏: 아래에 있는 장벽 중 가장 가까운 것
        """
        if len(df) < 120:
            return None
        
        # MA
        ma60 = df['close'].rolling(60).mean().iloc[-1]
        ma120 = df['close'].rolling(120).mean().iloc[-1]
        
        # BB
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
    
    def check_risk_reward(self, current_price, direction, sl_price, ma_barrier, min_rr=1.2) -> Tuple[bool, float]:
        """
        손익비 체크
        Returns: (진입 가능 여부, 손익비)
        """
        if ma_barrier is None:
            return True, 999
        
        risk = abs(current_price - sl_price)
        
        if direction == "long":
            reward = ma_barrier - current_price
        else:
            reward = current_price - ma_barrier
        
        if risk <= 0:
            return False, 0
        
        rr_ratio = reward / risk
        return rr_ratio >= min_rr, rr_ratio
    
    def calculate_entries(self, direction, current_price, sr_level, ktr, sl_price, 
                          tick_value, account_balance, risk_percent) -> List[EntryLevel]:
        total_risk = account_balance * (risk_percent / 100)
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
    
    def simulate_trade(self, df, signal_idx, direction, entries, sl_price, 
                       tick_value, session) -> Optional[Tuple[List[EntryLevel], int]]:
        filled_entries = []
        trailing_sl = {}
        
        for i in range(signal_idx, min(signal_idx + 500, len(df))):
            candle = df.iloc[i]
            current_time = df.index[i]
            
            curr_session, is_obs, minutes_left = self.get_session(current_time)
            
            # 지표 계산
            if i > self.ma_long:
                lookback_df = df.iloc[:i+1]
                ma_long = lookback_df['close'].rolling(self.ma_long).mean().iloc[-1]
                bb_basis = lookback_df['close'].rolling(self.bb_period).mean()
                bb_std_val = lookback_df['close'].rolling(self.bb_period).std()
                bb_upper = (bb_basis + self.bb_std * bb_std_val).iloc[-1]
                bb_lower = (bb_basis - self.bb_std * bb_std_val).iloc[-1]
            else:
                continue
            
            # 진입 체크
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
            
            # 세션 종료 시 청산 X (포지션 유지)
            
            # 각 레벨별 익절/손절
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
                    lock_move = (current_price - entry.price) * (self.trailing_lock / 100)
                    if direction == "long":
                        new_sl = entry.price + lock_move
                        if new_sl > trailing_sl.get(entry.level, sl_price):
                            trailing_sl[entry.level] = new_sl
                    else:
                        new_sl = entry.price - abs(lock_move)
                        if new_sl < trailing_sl.get(entry.level, sl_price):
                            trailing_sl[entry.level] = new_sl
                
                # 레벨별 익절 전략
                if entry.level == 1:
                    if direction == "long" and candle['high'] >= bb_upper:
                        self._close_entry(entry, bb_upper, 'bb', direction, tick_value)
                    elif direction == "short" and candle['low'] <= bb_lower:
                        self._close_entry(entry, bb_lower, 'bb', direction, tick_value)
                
                elif entry.level == 2:
                    if direction == "long":
                        if candle['high'] >= ma_long and ma_long > entry.price:
                            self._close_entry(entry, ma_long, 'ma120', direction, tick_value)
                        elif candle['high'] >= bb_upper:
                            self._close_entry(entry, bb_upper, 'bb', direction, tick_value)
                    else:
                        if candle['low'] <= ma_long and ma_long < entry.price:
                            self._close_entry(entry, ma_long, 'ma120', direction, tick_value)
                        elif candle['low'] <= bb_lower:
                            self._close_entry(entry, bb_lower, 'bb', direction, tick_value)
                
                else:
                    entry_sl = trailing_sl.get(entry.level, sl_price)
                    if direction == "long" and candle['low'] <= entry_sl:
                        reason = 'trailing' if entry_sl > sl_price else 'sl'
                        self._close_entry(entry, entry_sl, reason, direction, tick_value)
                    elif direction == "short" and candle['high'] >= entry_sl:
                        reason = 'trailing' if entry_sl < sl_price else 'sl'
                        self._close_entry(entry, entry_sl, reason, direction, tick_value)
                
                # 원본 손절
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
        print(f"\n{'='*60}")
        print(f"v7 백테스트: {symbol}")
        print(f"멀티TF: {self.use_multi_tf} ({self.trend_tf}+{self.entry_tf})")
        print(f"패턴부스트: {self.use_pattern_boost} (최대 +{self.max_risk_boost}%)")
        print(f"기본리스크: {self.base_risk}%")
        print(f"{'='*60}")
        
        end = datetime.now()
        start = end - timedelta(days=days)
        
        # 진입 데이터
        entry_tf_mt5 = self.TF_MAP.get(self.entry_tf, mt5.TIMEFRAME_M5)
        rates = mt5.copy_rates_range(symbol, entry_tf_mt5, start, end)
        
        if rates is None or len(rates) < 200:
            print("데이터 부족")
            return None
        
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.rename(columns={'tick_volume': 'volume'})
        df = df.set_index('time')
        
        # 추세 데이터
        trend_df = None
        if self.use_multi_tf:
            trend_tf_mt5 = self.TF_MAP.get(self.trend_tf, mt5.TIMEFRAME_H1)
            trend_rates = mt5.copy_rates_range(symbol, trend_tf_mt5, start, end)
            if trend_rates is not None:
                trend_df = pd.DataFrame(trend_rates)
                trend_df['time'] = pd.to_datetime(trend_df['time'], unit='s')
        
        # KTR은 진입 TF (df) 기준으로 계산
        
        tick_value = self.get_tick_value(symbol)
        
        trades = []
        running_balance = self.account_balance
        last_trade_idx = -50
        boosted_count = 0
        
        for i in range(200, len(df)):
            if i - last_trade_idx < 50:
                continue
            
            current_time = df.index[i]
            is_weekend = current_time.weekday() >= 5
            
            # 주말 BTC만
            if is_weekend and 'BTC' not in symbol:
                continue
            
            # 세션 체크 (주말 BTC 제외)
            if not (is_weekend and 'BTC' in symbol):
                session, is_obs, minutes_left = self.get_session(current_time)
                if session == "closed" or is_obs or minutes_left < 60:  # 세션 종료 1시간 전 진입 X
                    continue
            else:
                session = "weekend"
                minutes_left = 999
            
            # 경제지표 체크
            is_avoid, _ = self.economic_calendar.is_high_impact_time(current_time)
            if is_avoid:
                continue
            
            # 추세 확인
            trend = "none"
            if self.use_multi_tf and trend_df is not None:
                trend_data = trend_df[trend_df['time'] <= current_time].tail(50)
                if len(trend_data) >= 20:
                    trend = self.get_trend(trend_data)
            
            # 시그널 분석
            analysis_df = df.iloc[i-199:i+1].copy().reset_index(drop=True)
            signal = self.detector.analyze(analysis_df)
            
            if signal.signal == Signal.NONE:
                continue
            
            # 추세/시그널 일치 (멀티TF 사용시)
            if self.use_multi_tf and trend != "none" and signal.signal.value != trend:
                continue
            
            direction = signal.signal.value
            current_price = df.iloc[i]['close']
            ktr = self.calculate_ktr(df, i, session)
            
            # 지지/저항
            us_open, us_close = self.get_us_prev_session(df, i)
            sr_level = self.find_support_resistance(
                analysis_df, current_price, direction, us_open, us_close
            )
            
            # 손절가
            if direction == "long":
                sl_price = sr_level - (ktr * self.ktr_sl_buffer)
            else:
                sl_price = sr_level + (ktr * self.ktr_sl_buffer)
            
            # 장벽 손익비 체크 (BB, MA60, MA120)
            barrier = self.find_nearest_barrier(analysis_df, current_price, direction)
            rr_ok, rr_ratio = self.check_risk_reward(current_price, direction, sl_price, barrier)
            if not rr_ok:
                continue  # 손익비 불량 스킵
            
            # 패턴 매칭 리스크 부스트
            risk_boost = 0.0
            if self.use_pattern_boost:
                risk_boost = self.pattern_tracker.get_risk_boost(
                    symbol, session, direction, signal.score
                )
                risk_boost = min(risk_boost, self.max_risk_boost)
            
            adjusted_risk = self.base_risk + risk_boost
            is_boosted = risk_boost > 0
            
            # 분할 진입 계산
            entries = self.calculate_entries(
                direction, current_price, sr_level, ktr, sl_price,
                tick_value, running_balance, adjusted_risk
            )
            
            if not entries:
                continue
            
            # 거래 시뮬레이션
            filled_entries, exit_idx = self.simulate_trade(
                df, i, direction, entries, sl_price, tick_value, session
            )
            
            if filled_entries:
                total_pnl = sum(e.pnl for e in filled_entries)
                
                trade = TradeResult(
                    entry_time=df.index[i],
                    exit_time=df.index[exit_idx],
                    symbol=symbol,
                    session=session,
                    direction=direction,
                    signal_score=signal.score,
                    trend_direction=trend,
                    entries=filled_entries,
                    total_pnl_usd=total_pnl,
                    total_pnl_percent=(total_pnl / running_balance) * 100,
                    risk_boosted=is_boosted,
                    boost_amount=risk_boost
                )
                
                trades.append(trade)
                self.pattern_tracker.add_trade(trade)
                running_balance += total_pnl
                
                if is_boosted:
                    boosted_count += 1
                
                if running_balance <= 0:
                    print("파산!")
                    break
                
                last_trade_idx = exit_idx
        
        if not trades:
            print("거래 없음")
            return None
        
        return self._calc_results(trades, running_balance, boosted_count)
    
    def _calc_results(self, trades, final_balance, boosted_count) -> Dict:
        wins = [t for t in trades if t.total_pnl_usd > 0]
        losses = [t for t in trades if t.total_pnl_usd < 0]
        
        total_pnl = sum(t.total_pnl_usd for t in trades)
        gross_profit = sum(t.total_pnl_usd for t in wins) if wins else 0
        gross_loss = abs(sum(t.total_pnl_usd for t in losses)) if losses else 1
        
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
        
        # 부스트 거래 분석
        boosted = [t for t in trades if t.risk_boosted]
        boosted_wins = [t for t in boosted if t.total_pnl_usd > 0]
        boosted_wr = len(boosted_wins) / len(boosted) * 100 if boosted else 0
        boosted_pnl = sum(t.total_pnl_usd for t in boosted) if boosted else 0
        
        result = {
            'total_trades': len(trades),
            'winning': len(wins),
            'losing': len(losses),
            'win_rate': len(wins) / len(trades) * 100,
            'total_pnl_usd': total_pnl,
            'total_pnl_pct': (total_pnl / self.account_balance) * 100,
            'max_drawdown': max_dd,
            'profit_factor': gross_profit / gross_loss if gross_loss > 0 else 0,
            'final_balance': final_balance,
            'boosted_trades': boosted_count,
            'boosted_win_rate': boosted_wr,
            'boosted_pnl': boosted_pnl,
        }
        
        print(f"\n결과:")
        print(f"  거래: {result['total_trades']} | 승률: {result['win_rate']:.1f}%")
        print(f"  손익: ${result['total_pnl_usd']:.2f} ({result['total_pnl_pct']:.1f}%)")
        print(f"  MDD: {result['max_drawdown']:.1f}% | PF: {result['profit_factor']:.2f}")
        print(f"  부스트: {boosted_count}건, 승률 {boosted_wr:.1f}%, 손익 ${boosted_pnl:.2f}")
        
        return result


def compare_all():
    """v5 vs v6 vs v7 비교"""
    
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    symbols = ["NAS100", "XAUUSD", "BTCUSD"]
    days = 90
    
    print("="*70)
    print("버전 비교: v5 vs v6 vs v7")
    print("="*70)
    
    results = {'v5': {}, 'v6': {}, 'v7': {}}
    
    # v5: 기본 (멀티TF X, 패턴부스트 X)
    print("\n[v5] 기본 (단일TF, 부스트X)")
    bt_v5 = BacktesterV7(use_multi_tf=False, use_pattern_boost=False, max_risk_boost=0)
    for symbol in symbols:
        mt5.symbol_select(symbol, True)
        r = bt_v5.run(symbol, days)
        if r:
            results['v5'][symbol] = r
    
    # v6: 멀티TF만
    print("\n[v6] 멀티TF만 (부스트X)")
    bt_v6 = BacktesterV7(use_multi_tf=True, use_pattern_boost=False, max_risk_boost=0)
    for symbol in symbols:
        mt5.symbol_select(symbol, True)
        r = bt_v6.run(symbol, days)
        if r:
            results['v6'][symbol] = r
    
    # v7: 멀티TF + 패턴부스트
    print("\n[v7] 멀티TF + 패턴부스트")
    bt_v7 = BacktesterV7(use_multi_tf=True, use_pattern_boost=True, max_risk_boost=2.0)
    for symbol in symbols:
        mt5.symbol_select(symbol, True)
        r = bt_v7.run(symbol, days)
        if r:
            results['v7'][symbol] = r
    
    # 요약
    print("\n" + "="*70)
    print("버전 비교 요약")
    print("="*70)
    print(f"{'심볼':<10} {'버전':<5} {'거래':<6} {'승률':<8} {'손익':<12} {'PF':<6} {'MDD':<8}")
    print("-"*70)
    
    for symbol in symbols:
        for ver in ['v5', 'v6', 'v7']:
            if symbol in results[ver]:
                r = results[ver][symbol]
                print(f"{symbol if ver=='v5' else '':<10} {ver:<5} {r['total_trades']:<6} "
                      f"{r['win_rate']:.1f}%   ${r['total_pnl_usd']:>+8.0f}   "
                      f"{r['profit_factor']:.2f}   {r['max_drawdown']:.1f}%")
        print()
    
    # 총합
    print("-"*70)
    for ver in ['v5', 'v6', 'v7']:
        total = sum(r['total_pnl_usd'] for r in results[ver].values())
        avg_wr = np.mean([r['win_rate'] for r in results[ver].values()])
        avg_pf = np.mean([r['profit_factor'] for r in results[ver].values()])
        print(f"{'총합':<10} {ver:<5} {'':<6} {avg_wr:.1f}%   ${total:>+8.0f}   {avg_pf:.2f}")
    
    mt5.shutdown()


if __name__ == "__main__":
    compare_all()
