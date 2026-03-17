"""
KTR 백테스트 v17 - 김직선 캔들 분석 적용

김직선 분석 요소 (점수제):
1. 갭 체크: 시가 > 전일종가 → 롱 +1점
2. 깔끔한 봉: 시가=저가 양봉 → 롱 +1점 (마켓메이커 단독 의도)
3. 장대봉: 평균 변동성 1.5배 이상 → 방향 +1점 (달러 주머니 캔들)
4. 꼬리 반전: 50% 이상 되돌린 캔들 → 방향 +1점
5. 매집 돌파: 횡보 후 장대봉 → 방향 +2점

기존 KTR:
- 더(BB) + 지(SR) + 추(추세) = 3점 기본

총점 = KTR(3점) + 김직선(최대 6점) = 최대 9점
최소 진입: 4점 이상
비중: 4점=100%, 5점=120%, 6점=140%, 7점=160%, 8점=180%, 9점=200%
"""

import sys
import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict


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
    tf: str
    entry_reason: str
    score: int
    entries: List[EntryLevel]
    total_pnl_usd: float


class BacktesterV17Kimjikson:
    """v17 백테스터 - 김직선 캔들 분석 통합"""

    TICK_VALUES = {
        'NAS100': 1.0,
        'XAUUSD': 100.0,
        'BTCUSD': 1.0,
        'USOUSD': 10.0,
        'EURUSD': 100000.0,
    }

    TF_MAP = {
        'M1': mt5.TIMEFRAME_M1,
        'M5': mt5.TIMEFRAME_M5,
        'M15': mt5.TIMEFRAME_M15,
        'M30': mt5.TIMEFRAME_M30,
        'H1': mt5.TIMEFRAME_H1,
        'H2': mt5.TIMEFRAME_H2,
        'H4': mt5.TIMEFRAME_H4,
        'D1': mt5.TIMEFRAME_D1,
        'W1': mt5.TIMEFRAME_W1,
    }

    def __init__(
        self,
        account_balance: float = 10000,
        base_risk_percent: float = 7.0,
        num_levels: int = 6,
        min_score: int = 4,  # 최소 진입 점수
        debug: bool = False,
    ):
        self.account_balance = account_balance
        self.base_risk_percent = base_risk_percent
        self.num_levels = num_levels
        self.min_score = min_score
        self.debug = debug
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

        tf = self.TF_MAP.get(tf_str, mt5.TIMEFRAME_H1)
        rates = mt5.copy_rates_range(symbol, tf, start, end)

        if rates is None or len(rates) < 50:
            return None

        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.rename(columns={'tick_volume': 'volume'})
        df = df.set_index('time')

        self.data_cache[cache_key] = df
        return df

    # ==================== 기존 KTR 조건 ====================
    
    def check_bb_touch(self, df: pd.DataFrame) -> Tuple[bool, str]:
        """더: BB1(20,2,close) or BB2(4,4,open) 터치"""
        if len(df) < 20:
            return False, "none"

        last = df.iloc[-1]

        # BB1 (20, 2, close)
        bb1_basis = df['close'].rolling(20).mean()
        bb1_std = df['close'].rolling(20).std()
        bb1_upper = bb1_basis + 2 * bb1_std
        bb1_lower = bb1_basis - 2 * bb1_std

        # BB2 (4, 4, open) - 김직선 핵심
        bb2_basis = df['open'].rolling(4).mean()
        bb2_std = df['open'].rolling(4).std()
        bb2_upper = bb2_basis + 4 * bb2_std
        bb2_lower = bb2_basis - 4 * bb2_std

        bb1_u, bb1_l = bb1_upper.iloc[-1], bb1_lower.iloc[-1]
        bb2_u, bb2_l = bb2_upper.iloc[-1], bb2_lower.iloc[-1]

        touch_lower = last['low'] <= bb1_l or last['low'] <= bb2_l
        touch_upper = last['high'] >= bb1_u or last['high'] >= bb2_u

        if touch_lower:
            return True, "long"
        elif touch_upper:
            return True, "short"

        return False, "none"

    def check_sr(self, df: pd.DataFrame) -> Tuple[bool, str, float]:
        """지: 지지/저항 레벨 근처 체크"""
        if len(df) < 130:
            return False, "none", 0

        last = df.iloc[-1]
        recent = df.tail(30)

        support_levels = []
        resistance_levels = []

        # 피봇 포인트
        for i in range(2, len(recent) - 2):
            if (recent['low'].iloc[i] < recent['low'].iloc[i-1] and
                recent['low'].iloc[i] < recent['low'].iloc[i-2] and
                recent['low'].iloc[i] < recent['low'].iloc[i+1] and
                recent['low'].iloc[i] < recent['low'].iloc[i+2]):
                support_levels.append(recent['low'].iloc[i])

            if (recent['high'].iloc[i] > recent['high'].iloc[i-1] and
                recent['high'].iloc[i] > recent['high'].iloc[i-2] and
                recent['high'].iloc[i] > recent['high'].iloc[i+1] and
                recent['high'].iloc[i] > recent['high'].iloc[i+2]):
                resistance_levels.append(recent['high'].iloc[i])

        # MA도 지지/저항으로
        ma20 = df['close'].rolling(20).mean().iloc[-1]
        ma60 = df['close'].rolling(60).mean().iloc[-1]
        ma120 = df['close'].rolling(120).mean().iloc[-1]
        support_levels.extend([ma20, ma60, ma120])
        resistance_levels.extend([ma20, ma60, ma120])

        tolerance = last['close'] * 0.005

        for support in support_levels:
            if abs(last['low'] - support) < tolerance:
                return True, "long", support

        for resistance in resistance_levels:
            if abs(last['high'] - resistance) < tolerance:
                return True, "short", resistance

        return False, "none", 0

    def check_trend(self, df: pd.DataFrame) -> Tuple[bool, str]:
        """추: MA20 방향만 체크"""
        if len(df) < 25:
            return False, "none"

        ma20 = df['close'].rolling(20).mean()
        current_ma = ma20.iloc[-1]
        prev_ma = ma20.iloc[-10] if len(ma20) > 10 else ma20.iloc[0]

        if current_ma > prev_ma:
            return True, "long"
        elif current_ma < prev_ma:
            return True, "short"

        return False, "none"

    # ==================== 김직선 조건 ====================
    
    def check_gap(self, df: pd.DataFrame) -> Tuple[int, str]:
        """
        갭 체크: 금일 시가 vs 전일 종가
        - 갭상 (시가 > 전일종가): 롱 +1
        - 갭하 (시가 < 전일종가): 숏 +1
        """
        if len(df) < 2:
            return 0, "none"
        
        today = df.iloc[-1]
        yesterday = df.iloc[-2]
        
        gap_size = today['open'] - yesterday['close']
        gap_pct = abs(gap_size / yesterday['close']) * 100
        
        # 0.1% 이상 갭만 인정
        if gap_pct < 0.1:
            return 0, "none"
        
        if gap_size > 0:
            return 1, "long"
        else:
            return 1, "short"

    def check_clean_candle(self, df: pd.DataFrame) -> Tuple[int, str]:
        """
        깔끔한 봉 체크: 시가=저가(양봉) 또는 시가=고가(음봉)
        - 마켓메이커 단독 의도 = 반대 의견 없음
        """
        if len(df) < 1:
            return 0, "none"
        
        last = df.iloc[-1]
        candle_range = last['high'] - last['low']
        
        if candle_range == 0:
            return 0, "none"
        
        # 양봉이면서 시가 ≈ 저가 (아래꼬리 없음)
        is_bullish = last['close'] > last['open']
        lower_wick = last['open'] - last['low'] if is_bullish else last['close'] - last['low']
        upper_wick = last['high'] - last['close'] if is_bullish else last['high'] - last['open']
        
        lower_wick_pct = lower_wick / candle_range
        upper_wick_pct = upper_wick / candle_range
        
        # 아래꼬리 5% 미만 + 양봉 = 강력 롱
        if is_bullish and lower_wick_pct < 0.05:
            return 1, "long"
        
        # 위꼬리 5% 미만 + 음봉 = 강력 숏
        if not is_bullish and upper_wick_pct < 0.05:
            return 1, "short"
        
        return 0, "none"

    def check_big_candle(self, df: pd.DataFrame) -> Tuple[int, str]:
        """
        장대봉 체크: 평균 변동성의 1.5배 이상 = 달러 주머니 캔들
        - 마켓메이커가 만든 강력한 방향성
        """
        if len(df) < 20:
            return 0, "none"
        
        last = df.iloc[-1]
        candle_range = last['high'] - last['low']
        avg_range = (df['high'].tail(20) - df['low'].tail(20)).mean()
        
        if candle_range < avg_range * 1.5:
            return 0, "none"
        
        # 장대양봉
        if last['close'] > last['open']:
            return 1, "long"
        # 장대음봉
        elif last['close'] < last['open']:
            return 1, "short"
        
        return 0, "none"

    def check_tail_reversal(self, df: pd.DataFrame) -> Tuple[int, str]:
        """
        꼬리 반전 체크: 50% 이상 되돌린 캔들 (망치형/역망치형)
        - 5한막 캔들 패턴
        """
        if len(df) < 1:
            return 0, "none"
        
        last = df.iloc[-1]
        candle_range = last['high'] - last['low']
        
        if candle_range == 0:
            return 0, "none"
        
        body = abs(last['close'] - last['open'])
        lower_wick = min(last['open'], last['close']) - last['low']
        upper_wick = last['high'] - max(last['open'], last['close'])
        
        # 긴 아래꼬리 (전체의 50% 이상) = 롱 신호
        if lower_wick >= candle_range * 0.5 and lower_wick > body:
            return 1, "long"
        
        # 긴 윗꼬리 (전체의 50% 이상) = 숏 신호
        if upper_wick >= candle_range * 0.5 and upper_wick > body:
            return 1, "short"
        
        return 0, "none"

    def check_consolidation_breakout(self, df: pd.DataFrame) -> Tuple[int, str]:
        """
        매집 돌파 체크: 횡보 후 장대봉
        - 작은 봉 5개 이상 후 평균의 2배 이상 장대봉
        """
        if len(df) < 10:
            return 0, "none"
        
        last = df.iloc[-1]
        prev_5 = df.iloc[-6:-1]  # 직전 5봉
        
        # 직전 5봉의 평균 레인지
        prev_ranges = prev_5['high'] - prev_5['low']
        avg_prev_range = prev_ranges.mean()
        
        # 현재 봉 레인지
        current_range = last['high'] - last['low']
        
        # 직전 봉들이 "작은 봉"인지 (전체 평균의 0.7배 이하)
        full_avg = (df['high'].tail(20) - df['low'].tail(20)).mean()
        is_consolidation = avg_prev_range < full_avg * 0.7
        
        # 현재 봉이 장대봉인지 (평균의 2배 이상)
        is_breakout = current_range >= avg_prev_range * 2
        
        if is_consolidation and is_breakout:
            if last['close'] > last['open']:
                return 2, "long"  # 매집 돌파는 2점
            else:
                return 2, "short"
        
        return 0, "none"

    # ==================== 통합 시그널 ====================
    
    def check_signal(self, df: pd.DataFrame) -> Tuple[str, str, int]:
        """
        통합 시그널 체크
        Returns: (direction, reason, score)
        """
        score = 0
        reasons = []
        direction_votes = {"long": 0, "short": 0}
        
        # 1. 기존 KTR: 더 + 지 + 추 (각 1점)
        bb_ok, bb_dir = self.check_bb_touch(df)
        sr_ok, sr_dir, _ = self.check_sr(df)
        trend_ok, trend_dir = self.check_trend(df)
        
        if bb_ok:
            score += 1
            direction_votes[bb_dir] += 1
            reasons.append("더")
        
        if sr_ok:
            score += 1
            direction_votes[sr_dir] += 1
            reasons.append("지")
        
        if trend_ok:
            score += 1
            direction_votes[trend_dir] += 1
            reasons.append("추")
        
        # 2. 김직선 요소
        gap_score, gap_dir = self.check_gap(df)
        if gap_score > 0:
            score += gap_score
            direction_votes[gap_dir] += gap_score
            reasons.append("갭")
        
        clean_score, clean_dir = self.check_clean_candle(df)
        if clean_score > 0:
            score += clean_score
            direction_votes[clean_dir] += clean_score
            reasons.append("깔끔")
        
        big_score, big_dir = self.check_big_candle(df)
        if big_score > 0:
            score += big_score
            direction_votes[big_dir] += big_score
            reasons.append("장대")
        
        tail_score, tail_dir = self.check_tail_reversal(df)
        if tail_score > 0:
            score += tail_score
            direction_votes[tail_dir] += tail_score
            reasons.append("꼬리")
        
        breakout_score, breakout_dir = self.check_consolidation_breakout(df)
        if breakout_score > 0:
            score += breakout_score
            direction_votes[breakout_dir] += breakout_score
            reasons.append("돌파")
        
        # 방향 결정 (더 많은 쪽)
        if direction_votes["long"] > direction_votes["short"]:
            direction = "long"
        elif direction_votes["short"] > direction_votes["long"]:
            direction = "short"
        else:
            direction = "none"
        
        # 최소 점수 체크
        if score < self.min_score:
            return "none", "", 0
        
        # 기본 3요소 방향 일치 체크 (최소 2개 이상)
        ktr_dirs = [d for d in [bb_dir, sr_dir, trend_dir] if d != "none"]
        if len(ktr_dirs) >= 2:
            if ktr_dirs.count(direction) < 2:
                return "none", "", 0
        
        if self.debug:
            print(f"  점수: {score} | 방향: {direction} | {'+'.join(reasons)}")
        
        return direction, "+".join(reasons), score

    def get_risk_multiplier(self, score: int) -> float:
        """점수별 비중 조절"""
        multipliers = {
            4: 1.0,
            5: 1.2,
            6: 1.4,
            7: 1.6,
            8: 1.8,
            9: 2.0,
        }
        return multipliers.get(min(score, 9), 1.0)

    def calculate_ktr(self, df: pd.DataFrame) -> Tuple[float, float]:
        """KTR 계산"""
        if len(df) < 20:
            ktr = (df['high'] - df['low']).mean() if len(df) > 0 else 30
            return ktr, ktr

        ranges = df['high'].tail(20) - df['low'].tail(20)
        ktr = ranges.mean()

        if len(df) >= 50:
            ranges_long = df['high'].tail(50) - df['low'].tail(50)
            ktr_long = ranges_long.mean()
        else:
            ktr_long = ktr

        return ktr, ktr_long

    def calculate_entries(self, direction: str, current_price: float,
                          ktr: float, ktr_long: float, tick_value: float,
                          risk_multiplier: float) -> List[EntryLevel]:
        """분할 진입 계산"""
        high_volatility = ktr > ktr_long
        start_level = 3 if high_volatility else 1

        actual_levels = self.num_levels - start_level + 1
        adjusted_risk = self.base_risk_percent * risk_multiplier
        total_risk = self.account_balance * (adjusted_risk / 100)
        risk_per_level = total_risk / actual_levels

        entries = []
        for i in range(start_level - 1, self.num_levels):
            level_num = i + 1
            level_offset = i - (start_level - 1)

            if direction == "long":
                entry_price = current_price - (level_offset * ktr)
            else:
                entry_price = current_price + (level_offset * ktr)

            sl_distance = (self.num_levels - i + 0.5) * ktr

            if sl_distance * tick_value > 0:
                lots = risk_per_level / (sl_distance * tick_value)
            else:
                lots = 0.01

            lots = max(0.01, min(round(lots, 2), 10.0))
            entries.append(EntryLevel(level=level_num, price=entry_price, lots=lots))

        return entries

    def simulate_trade(self, df: pd.DataFrame, signal_time: datetime,
                       direction: str, entries: List[EntryLevel],
                       ktr: float, tick_value: float) -> Tuple[Optional[List[EntryLevel]], datetime]:
        """거래 시뮬레이션"""
        filled_entries = []
        trailing_sl = {}

        current_price = entries[0].price
        sl_distance = 6.5 * ktr
        if direction == "long":
            sl_price = current_price - sl_distance
        else:
            sl_price = current_price + sl_distance

        future_data = df[df.index > signal_time]
        if len(future_data) == 0:
            return None, signal_time

        max_bars = len(future_data)

        for i in range(max_bars):
            candle = future_data.iloc[i]
            candle_time = future_data.index[i]

            # 진입 체결
            for entry in entries:
                if entry.filled:
                    continue
                
                if direction == "long":
                    if candle['low'] <= entry.price:
                        entry.filled = True
                        filled_entries.append(entry)
                        trailing_sl[entry.level] = sl_price
                else:
                    if candle['high'] >= entry.price:
                        entry.filled = True
                        filled_entries.append(entry)
                        trailing_sl[entry.level] = sl_price
            
            # L5 breakeven 체크
            filled_levels = [e.level for e in filled_entries]
            l5_filled = 5 in filled_levels
            
            if l5_filled and not all(e.closed for e in filled_entries if e.level <= 5):
                l1_to_l5 = [e for e in filled_entries if e.level <= 5 and not e.closed]
                if l1_to_l5:
                    total_lots = sum(e.lots for e in l1_to_l5)
                    avg_price = sum(e.price * e.lots for e in l1_to_l5) / total_lots
                    if direction == "long":
                        breakeven_target = avg_price * 1.002
                        if candle['high'] >= breakeven_target:
                            for entry in l1_to_l5:
                                self._close_entry(entry, breakeven_target, 'breakeven', direction, tick_value)
                    else:
                        breakeven_target = avg_price * 0.998
                        if candle['low'] <= breakeven_target:
                            for entry in l1_to_l5:
                                self._close_entry(entry, breakeven_target, 'breakeven', direction, tick_value)

            # 청산 체크
            for entry in filled_entries:
                if entry.closed:
                    continue

                data_until = df[df.index <= candle_time]
                ma60 = data_until['close'].tail(60).mean() if len(data_until) >= 60 else data_until['close'].mean()
                ma120 = data_until['close'].tail(120).mean() if len(data_until) >= 120 else ma60

                bb_data = data_until.tail(25)
                bb_basis = bb_data['close'].rolling(20).mean().iloc[-1] if len(bb_data) >= 20 else bb_data['close'].mean()
                bb_std = bb_data['close'].rolling(20).std().iloc[-1] if len(bb_data) >= 20 else bb_data['close'].std()
                bb_upper = bb_basis + 2 * bb_std
                bb_lower = bb_basis - 2 * bb_std

                pivot_data = data_until.tail(20)
                pivot = (pivot_data['high'].max() + pivot_data['low'].min() + pivot_data['close'].iloc[-1]) / 3
                r2 = pivot + (pivot_data['high'].max() - pivot_data['low'].min())
                s2 = pivot - (pivot_data['high'].max() - pivot_data['low'].min())

                recent_high = data_until['high'].tail(50).max()
                recent_low = data_until['low'].tail(50).min()

                if direction == "long":
                    if entry.level == 1 and ma60 > entry.price and candle['high'] >= ma60:
                        self._close_entry(entry, ma60, 'ma60_tp', direction, tick_value)
                    elif entry.level == 2 and ma120 > entry.price and candle['high'] >= ma120:
                        self._close_entry(entry, ma120, 'ma120_tp', direction, tick_value)
                    elif entry.level == 3 and bb_upper > entry.price and candle['high'] >= bb_upper:
                        self._close_entry(entry, bb_upper, 'bb_tp', direction, tick_value)
                    elif entry.level == 4 and r2 > entry.price and candle['high'] >= r2:
                        self._close_entry(entry, r2, 'pivot_tp', direction, tick_value)
                    elif entry.level == 5 and recent_high > entry.price and candle['high'] >= recent_high:
                        self._close_entry(entry, recent_high, 'high_tp', direction, tick_value)
                    elif entry.level == 6:
                        pnl_pct = ((candle['close'] - entry.price) / entry.price) * 100
                        if pnl_pct > 1.0:
                            new_sl = entry.price + (candle['close'] - entry.price) * 0.5
                            if new_sl > trailing_sl.get(entry.level, sl_price):
                                trailing_sl[entry.level] = new_sl
                else:
                    if entry.level == 1 and ma60 < entry.price and candle['low'] <= ma60:
                        self._close_entry(entry, ma60, 'ma60_tp', direction, tick_value)
                    elif entry.level == 2 and ma120 < entry.price and candle['low'] <= ma120:
                        self._close_entry(entry, ma120, 'ma120_tp', direction, tick_value)
                    elif entry.level == 3 and bb_lower < entry.price and candle['low'] <= bb_lower:
                        self._close_entry(entry, bb_lower, 'bb_tp', direction, tick_value)
                    elif entry.level == 4 and s2 < entry.price and candle['low'] <= s2:
                        self._close_entry(entry, s2, 'pivot_tp', direction, tick_value)
                    elif entry.level == 5 and recent_low < entry.price and candle['low'] <= recent_low:
                        self._close_entry(entry, recent_low, 'low_tp', direction, tick_value)
                    elif entry.level == 6:
                        pnl_pct = ((entry.price - candle['close']) / entry.price) * 100
                        if pnl_pct > 1.0:
                            new_sl = entry.price - (entry.price - candle['close']) * 0.5
                            if new_sl < trailing_sl.get(entry.level, sl_price):
                                trailing_sl[entry.level] = new_sl

                # L6 트레일링
                if entry.level == 6 and not entry.closed:
                    entry_sl = trailing_sl.get(entry.level, sl_price)
                    if direction == "long":
                        if candle['low'] <= entry_sl:
                            reason = 'trailing' if entry_sl > entry.price else 'sl'
                            self._close_entry(entry, entry_sl, reason, direction, tick_value)
                    elif direction == "short":
                        if candle['high'] >= entry_sl:
                            reason = 'trailing' if entry_sl < entry.price else 'sl'
                            self._close_entry(entry, entry_sl, reason, direction, tick_value)

                # 손절
                if not entry.closed:
                    if direction == "long" and candle['low'] <= sl_price:
                        self._close_entry(entry, sl_price, 'sl', direction, tick_value)
                    elif direction == "short" and candle['high'] >= sl_price:
                        self._close_entry(entry, sl_price, 'sl', direction, tick_value)

            if filled_entries and all(e.closed for e in filled_entries):
                return filled_entries, candle_time

        if filled_entries:
            unclosed = [e for e in filled_entries if not e.closed]
            if unclosed:
                exit_time = future_data.index[-1]
                exit_price = future_data.iloc[-1]['close']
                for entry in unclosed:
                    self._close_entry(entry, exit_price, 'data_end', direction, tick_value)
            return filled_entries, future_data.index[-1]

        return None, signal_time

    def _close_entry(self, entry, close_price, reason, direction, tick_value):
        entry.closed = True
        entry.close_price = close_price
        entry.close_reason = reason
        if direction == "long":
            entry.pnl = (close_price - entry.price) * entry.lots * tick_value
        else:
            entry.pnl = (entry.price - close_price) * entry.lots * tick_value

    def run(self, symbol: str, tf: str, days: int = 90) -> Optional[Dict]:
        """백테스트 실행"""
        print(f"\n{'='*50}")
        print(f"v17 김직선 백테스트: {symbol} [{tf}]")
        print(f"{'='*50}")

        end = datetime.now()
        start = end - timedelta(days=days)

        self.data_cache.clear()
        df = self.load_data(symbol, tf, start, end)

        if df is None or len(df) < 100:
            print("데이터 부족")
            return None

        tick_value = self.get_tick_value(symbol)
        trades = []
        running_balance = self.account_balance
        last_trade_time = start
        score_stats = {}

        timestamps = df.index.tolist()

        for idx in range(50, len(timestamps) - 10):
            current_time = timestamps[idx]

            if idx > 0 and (current_time - last_trade_time).total_seconds() < 3 * self._get_tf_seconds(tf):
                continue

            if current_time.weekday() >= 5 and 'BTC' not in symbol:
                continue

            data_until = df[df.index <= current_time].tail(150)
            direction, reason, score = self.check_signal(data_until)

            if direction == "none":
                continue

            current_price = data_until['close'].iloc[-1]
            ktr, ktr_long = self.calculate_ktr(data_until)

            if ktr <= 0:
                continue

            risk_multiplier = self.get_risk_multiplier(score)
            entries = self.calculate_entries(direction, current_price, ktr, ktr_long, tick_value, risk_multiplier)

            if not entries:
                continue

            if self.debug:
                print(f"\n진입: {current_time} {direction.upper()} | 점수: {score} | {reason}")

            filled_entries, exit_time = self.simulate_trade(
                df, current_time, direction, entries, ktr, tick_value
            )

            if filled_entries:
                total_pnl = sum(e.pnl for e in filled_entries)

                trade = TradeResult(
                    entry_time=current_time,
                    exit_time=exit_time,
                    symbol=symbol,
                    direction=direction,
                    tf=tf,
                    entry_reason=reason,
                    score=score,
                    entries=filled_entries,
                    total_pnl_usd=total_pnl,
                )
                trades.append(trade)

                # 점수별 통계
                if score not in score_stats:
                    score_stats[score] = {'count': 0, 'pnl': 0, 'wins': 0}
                score_stats[score]['count'] += 1
                score_stats[score]['pnl'] += total_pnl
                if total_pnl > 0:
                    score_stats[score]['wins'] += 1

                running_balance += total_pnl
                last_trade_time = exit_time

                if running_balance <= 0:
                    break

        if not trades:
            print("거래 없음")
            return None

        return self._calc_results(trades, running_balance, score_stats)

    def _get_tf_seconds(self, tf: str) -> int:
        tf_seconds = {
            'M1': 60, 'M5': 300, 'M15': 900, 'M30': 1800,
            'H1': 3600, 'H2': 7200, 'H4': 14400,
            'D1': 86400, 'W1': 604800
        }
        return tf_seconds.get(tf, 3600)

    def _calc_results(self, trades, final_balance, score_stats) -> Dict:
        wins = [t for t in trades if t.total_pnl_usd > 0]
        losses = [t for t in trades if t.total_pnl_usd < 0]

        gross_profit = sum(t.total_pnl_usd for t in wins) if wins else 0
        gross_loss = abs(sum(t.total_pnl_usd for t in losses)) if losses else 1

        total_pnl = sum(t.total_pnl_usd for t in trades)
        win_rate = len(wins) / len(trades) * 100 if trades else 0
        pf = gross_profit / gross_loss if gross_loss > 0 else 0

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

        print(f"\n{len(trades)}거래 | 승률 {win_rate:.1f}% | ${total_pnl:+.0f} | PF {pf:.2f} | MDD {max_dd:.1f}%")

        # 점수별 통계
        print("\n점수별 성과:")
        for score in sorted(score_stats.keys()):
            s = score_stats[score]
            wr = (s['wins'] / s['count'] * 100) if s['count'] > 0 else 0
            print(f"  {score}점: {s['count']}건 | 승률 {wr:.0f}% | ${s['pnl']:+.0f}")

        return {
            'trades': len(trades),
            'wins': len(wins),
            'win_rate': win_rate,
            'pnl': total_pnl,
            'pf': pf,
            'mdd': max_dd,
            'score_stats': score_stats,
            'trade_list': trades,
        }


def run_v17():
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return

    symbols = ["NAS100", "XAUUSD", "BTCUSD"]
    tfs = ['H4', 'H1', 'M15']
    days = 90

    debug_mode = "--debug" in sys.argv
    min_score = 4
    if "--min-score" in sys.argv:
        idx = sys.argv.index("--min-score")
        if idx + 1 < len(sys.argv):
            min_score = int(sys.argv[idx + 1])

    print("="*60)
    print("v17 김직선 백테스트")
    print("="*60)
    print("KTR 조건: 더(BB) + 지(SR) + 추(추세)")
    print("김직선 조건: 갭 + 깔끔봉 + 장대봉 + 꼬리반전 + 매집돌파")
    print(f"최소 점수: {min_score}점 | 비중: 4점=100%, 5점=120% ...")
    print("="*60)

    all_results = {}

    for symbol in symbols:
        mt5.symbol_select(symbol, True)
        symbol_results = {}

        for tf in tfs:
            bt = BacktesterV17Kimjikson(debug=debug_mode, min_score=min_score)
            r = bt.run(symbol, tf, days)
            if r:
                symbol_results[tf] = r

        if symbol_results:
            all_results[symbol] = symbol_results

    # 요약
    print("\n" + "="*70)
    print("전체 요약")
    print("="*70)

    total_pnl = 0
    total_trades = 0

    for symbol, tfs_result in all_results.items():
        print(f"\n[{symbol}]")
        for tf, r in sorted(tfs_result.items(), key=lambda x: x[1]['pnl'], reverse=True):
            pnl_sign = "+" if r['pnl'] >= 0 else ""
            print(f"  {tf}: {r['trades']}거래 | 승률 {r['win_rate']:.0f}% | ${pnl_sign}{r['pnl']:.0f} | PF {r['pf']:.2f}")
            total_pnl += r['pnl']
            total_trades += r['trades']

    print(f"\n총합: {total_trades}거래 | ${total_pnl:+.0f}")

    mt5.shutdown()


if __name__ == "__main__":
    run_v17()
