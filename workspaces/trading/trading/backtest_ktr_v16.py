"""
KTR 백테스트 v16 - 단순화 (큰TF 시그널만)

전략:
- 큰 TF: 더(BB) + 지(지지/저항) + 추(추세) → 진입
- 손절: 5.5 * KTR
- 5개 분할 진입 (KTR 간격)
- 분할 익절: L1=MA60, L2=MA120, L3=BB, L4=피봇, L5=트레일링
"""

import sys
import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict

# TF 목록 (단일 TF로 테스트)
TF_LIST = ['W1', 'D1', 'H4', 'H2', 'H1', 'M30', 'M15', 'M5']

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
    entries: List[EntryLevel]
    total_pnl_usd: float


class BacktesterV16:
    """v16 백테스터 - 큰TF 시그널만 (단순화)"""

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
        risk_percent: float = 7.0,
        num_levels: int = 6,  # 6구간으로 변경
        debug: bool = False,
        include_ma: bool = True,  # "지" 조건에 MA 포함 여부
    ):
        self.account_balance = account_balance
        self.risk_percent = risk_percent
        self.num_levels = num_levels
        self.debug = debug
        self.include_ma = include_ma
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

    def check_bb_touch(self, df: pd.DataFrame) -> Tuple[bool, str]:
        """더: BB1(20,2,close) or BB2(4,4,open) 터치 체크"""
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

        # 터치 체크
        touch_lower = last['low'] <= bb1_l or last['low'] <= bb2_l
        touch_upper = last['high'] >= bb1_u or last['high'] >= bb2_u

        if touch_lower:
            return True, "long"
        elif touch_upper:
            return True, "short"

        return False, "none"

    def check_sr(self, df: pd.DataFrame, include_ma: bool = True) -> Tuple[bool, str, float]:
        """지: 지지/저항 레벨 근처 체크 (피봇 + MA)"""
        if len(df) < 130:  # MA120 계산을 위해 최소 130봉 필요
            return False, "none", 0

        last = df.iloc[-1]
        recent = df.tail(30)

        support_levels = []
        resistance_levels = []

        # 1. 피봇 포인트로 지지/저항 찾기
        for i in range(2, len(recent) - 2):
            # 지지선 (저점)
            if (recent['low'].iloc[i] < recent['low'].iloc[i-1] and
                recent['low'].iloc[i] < recent['low'].iloc[i-2] and
                recent['low'].iloc[i] < recent['low'].iloc[i+1] and
                recent['low'].iloc[i] < recent['low'].iloc[i+2]):
                support_levels.append(('pivot', recent['low'].iloc[i]))

            # 저항선 (고점)
            if (recent['high'].iloc[i] > recent['high'].iloc[i-1] and
                recent['high'].iloc[i] > recent['high'].iloc[i-2] and
                recent['high'].iloc[i] > recent['high'].iloc[i+1] and
                recent['high'].iloc[i] > recent['high'].iloc[i+2]):
                resistance_levels.append(('pivot', recent['high'].iloc[i]))

        # 2. MA20, MA60, MA120도 지지/저항으로 추가
        if include_ma:
            ma20 = df['close'].rolling(20).mean().iloc[-1]
            ma60 = df['close'].rolling(60).mean().iloc[-1]
            ma120 = df['close'].rolling(120).mean().iloc[-1]
            
            # MA는 양방향 지지/저항 역할
            support_levels.append(('ma20', ma20))
            support_levels.append(('ma60', ma60))
            support_levels.append(('ma120', ma120))
            resistance_levels.append(('ma20', ma20))
            resistance_levels.append(('ma60', ma60))
            resistance_levels.append(('ma120', ma120))

        tolerance = last['close'] * 0.005  # 0.5% 허용 오차

        # 지지선 근처 (Long 시그널)
        for sr_type, support in support_levels:
            if abs(last['low'] - support) < tolerance:
                return True, "long", support

        # 저항선 근처 (Short 시그널)
        for sr_type, resistance in resistance_levels:
            if abs(last['high'] - resistance) < tolerance:
                return True, "short", resistance

        return False, "none", 0

    def check_trend(self, df: pd.DataFrame) -> Tuple[bool, str]:
        """추: 추세 체크 (MA20 방향만)"""
        if len(df) < 25:
            return False, "none"

        ma20 = df['close'].rolling(20).mean()

        current_ma = ma20.iloc[-1]
        prev_ma = ma20.iloc[-10] if len(ma20) > 10 else ma20.iloc[0]

        # 상승 추세: MA 상승
        if current_ma > prev_ma:
            return True, "long"
        # 하락 추세: MA 하락
        elif current_ma < prev_ma:
            return True, "short"

        return False, "none"

    def check_signal(self, df: pd.DataFrame) -> Tuple[str, str]:
        """
        시그널 체크: 더 + 지 + 추 모두 같은 방향
        Returns: (direction, reason)
        """
        bb_ok, bb_dir = self.check_bb_touch(df)
        sr_ok, sr_dir, sr_level = self.check_sr(df, include_ma=self.include_ma)
        trend_ok, trend_dir = self.check_trend(df)

        # 디버그
        if self.debug:
            print(f"  BB: {bb_ok}({bb_dir}) | SR: {sr_ok}({sr_dir}) | Trend: {trend_ok}({trend_dir})")

        # 3개 모두 같은 방향이어야 함
        if bb_ok and sr_ok and trend_ok:
            if bb_dir == sr_dir == trend_dir:
                reason = f"더+지+추"
                return bb_dir, reason

        return "none", ""

    def calculate_ktr(self, df: pd.DataFrame) -> Tuple[float, float]:
        """KTR 계산 (20봉 평균 레인지) + 장기평균 (50봉)
        Returns: (ktr, ktr_long)
        """
        if len(df) < 20:
            ktr = (df['high'] - df['low']).mean() if len(df) > 0 else 30
            return ktr, ktr

        ranges = df['high'].tail(20) - df['low'].tail(20)
        ktr = ranges.mean()

        # 장기평균 (50봉)
        if len(df) >= 50:
            ranges_long = df['high'].tail(50) - df['low'].tail(50)
            ktr_long = ranges_long.mean()
        else:
            ktr_long = ktr

        return ktr, ktr_long

    def calculate_entries(self, direction: str, current_price: float,
                          ktr: float, ktr_long: float, tick_value: float) -> List[EntryLevel]:
        """6개 분할 진입 계산 (KTR 간격 지정가)
        변동폭 클 때 (ktr > ktr_long): L1,L2 스킵, L3~L6만 생성
        """
        # 변동폭 체크
        high_volatility = ktr > ktr_long
        start_level = 3 if high_volatility else 1  # 변동폭 클 때 L3부터

        actual_levels = self.num_levels - start_level + 1
        total_risk = self.account_balance * (self.risk_percent / 100)
        risk_per_level = total_risk / actual_levels

        entries = []
        for i in range(start_level - 1, self.num_levels):
            level_num = i + 1
            level_offset = i - (start_level - 1)

            # 진입가: KTR 간격
            # L1: 현재가, L2: 현재가-1*KTR, ... L6: 현재가-5*KTR
            if direction == "long":
                entry_price = current_price - (level_offset * ktr)
            else:
                entry_price = current_price + (level_offset * ktr)

            # 손절 거리: (6 - i + 0.5) * KTR
            # L1: 6.5*KTR, L2: 5.5*KTR, ... L6: 1.5*KTR
            sl_distance = (self.num_levels - i + 0.5) * ktr

            # 동일손실 기준 랏수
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

        # 손절가 (6.5 * KTR) - 6구간 기준
        current_price = entries[0].price
        sl_distance = 6.5 * ktr
        if direction == "long":
            sl_price = current_price - sl_distance
        else:
            sl_price = current_price + sl_distance

        future_data = df[df.index > signal_time]
        if len(future_data) == 0:
            return None, signal_time

        max_bars = len(future_data)  # 손절/익절까지 무한 대기

        for i in range(max_bars):
            candle = future_data.iloc[i]
            candle_time = future_data.index[i]

            # 진입 체결 (KTR 간격 지정가)
            for entry in entries:
                if entry.filled:
                    continue
                
                if direction == "long":
                    # 지정가 도달 시 체결
                    if candle['low'] <= entry.price:
                        entry.filled = True
                        filled_entries.append(entry)
                        trailing_sl[entry.level] = sl_price
                else:  # short
                    if candle['high'] >= entry.price:
                        entry.filled = True
                        filled_entries.append(entry)
                        trailing_sl[entry.level] = sl_price
            
            # L5까지 체결 확인 (L6 제외, 5개 체결 시 breakeven 모드)
            filled_levels = [e.level for e in filled_entries]
            l5_filled = 5 in filled_levels
            
            # L5 체결 후 약익절 체크 (L1~L5만 청산, L6은 트레일링 유지)
            if l5_filled and not all(e.closed for e in filled_entries if e.level <= 5):
                # L1~L5만 대상
                l1_to_l5 = [e for e in filled_entries if e.level <= 5 and not e.closed]
                if l1_to_l5:
                    total_lots = sum(e.lots for e in l1_to_l5)
                    avg_price = sum(e.price * e.lots for e in l1_to_l5) / total_lots
                    # 약익절 타겟: 평균가 + 0.2%
                    if direction == "long":
                        breakeven_target = avg_price * 1.002
                        if candle['high'] >= breakeven_target:
                            for entry in l1_to_l5:
                                self._close_entry(entry, breakeven_target, 'breakeven', direction, tick_value)
                    else:  # short
                        breakeven_target = avg_price * 0.998
                        if candle['low'] <= breakeven_target:
                            for entry in l1_to_l5:
                                self._close_entry(entry, breakeven_target, 'breakeven', direction, tick_value)

            # 청산 체크
            for entry in filled_entries:
                if entry.closed:
                    continue

                # MA 계산
                data_until = df[df.index <= candle_time]
                ma60 = data_until['close'].tail(60).mean() if len(data_until) >= 60 else data_until['close'].mean()
                ma120 = data_until['close'].tail(120).mean() if len(data_until) >= 120 else ma60

                # BB 계산
                bb_data = data_until.tail(25)
                bb_basis = bb_data['close'].rolling(20).mean().iloc[-1] if len(bb_data) >= 20 else bb_data['close'].mean()
                bb_std = bb_data['close'].rolling(20).std().iloc[-1] if len(bb_data) >= 20 else bb_data['close'].std()
                bb_upper = bb_basis + 2 * bb_std
                bb_lower = bb_basis - 2 * bb_std

                # 피봇 계산
                pivot_data = data_until.tail(20)
                pivot = (pivot_data['high'].max() + pivot_data['low'].min() + pivot_data['close'].iloc[-1]) / 3
                r2 = pivot + (pivot_data['high'].max() - pivot_data['low'].min())
                s2 = pivot - (pivot_data['high'].max() - pivot_data['low'].min())

                # 전고/전저 계산 (L5용)
                recent_high = data_until['high'].tail(50).max()
                recent_low = data_until['low'].tail(50).min()

                # 익절 체크 (레벨별) - 진입가보다 수익 방향일 때만
                if direction == "long":
                    # L1: MA60
                    if entry.level == 1 and ma60 > entry.price and candle['high'] >= ma60:
                        self._close_entry(entry, ma60, 'ma60_tp', direction, tick_value)
                    # L2: MA120
                    elif entry.level == 2 and ma120 > entry.price and candle['high'] >= ma120:
                        self._close_entry(entry, ma120, 'ma120_tp', direction, tick_value)
                    # L3: BB 상단
                    elif entry.level == 3 and bb_upper > entry.price and candle['high'] >= bb_upper:
                        self._close_entry(entry, bb_upper, 'bb_tp', direction, tick_value)
                    # L4: 피봇 R2
                    elif entry.level == 4 and r2 > entry.price and candle['high'] >= r2:
                        self._close_entry(entry, r2, 'pivot_tp', direction, tick_value)
                    # L5: 전고점
                    elif entry.level == 5 and recent_high > entry.price and candle['high'] >= recent_high:
                        self._close_entry(entry, recent_high, 'high_tp', direction, tick_value)
                    # L6: 트레일링 (50% 락인)
                    elif entry.level == 6:
                        pnl_pct = ((candle['close'] - entry.price) / entry.price) * 100
                        if pnl_pct > 1.0:
                            new_sl = entry.price + (candle['close'] - entry.price) * 0.5
                            if new_sl > trailing_sl.get(entry.level, sl_price):
                                trailing_sl[entry.level] = new_sl
                else:  # short
                    # L1: MA60
                    if entry.level == 1 and ma60 < entry.price and candle['low'] <= ma60:
                        self._close_entry(entry, ma60, 'ma60_tp', direction, tick_value)
                    # L2: MA120
                    elif entry.level == 2 and ma120 < entry.price and candle['low'] <= ma120:
                        self._close_entry(entry, ma120, 'ma120_tp', direction, tick_value)
                    # L3: BB 하단
                    elif entry.level == 3 and bb_lower < entry.price and candle['low'] <= bb_lower:
                        self._close_entry(entry, bb_lower, 'bb_tp', direction, tick_value)
                    # L4: 피봇 S2
                    elif entry.level == 4 and s2 < entry.price and candle['low'] <= s2:
                        self._close_entry(entry, s2, 'pivot_tp', direction, tick_value)
                    # L5: 전저점
                    elif entry.level == 5 and recent_low < entry.price and candle['low'] <= recent_low:
                        self._close_entry(entry, recent_low, 'low_tp', direction, tick_value)
                    # L6: 트레일링 (50% 락인)
                    elif entry.level == 6:
                        pnl_pct = ((entry.price - candle['close']) / entry.price) * 100
                        if pnl_pct > 1.0:
                            new_sl = entry.price - (entry.price - candle['close']) * 0.5
                            if new_sl < trailing_sl.get(entry.level, sl_price):
                                trailing_sl[entry.level] = new_sl

                # 트레일링 스탑 체크 (L6) - 수익 락인된 경우만 'trailing'
                if entry.level == 6 and not entry.closed:
                    entry_sl = trailing_sl.get(entry.level, sl_price)
                    # 트레일링이 진입가보다 수익 방향으로 이동했을 때만 'trailing'
                    if direction == "long":
                        if candle['low'] <= entry_sl:
                            reason = 'trailing' if entry_sl > entry.price else 'sl'
                            self._close_entry(entry, entry_sl, reason, direction, tick_value)
                    elif direction == "short":
                        if candle['high'] >= entry_sl:
                            reason = 'trailing' if entry_sl < entry.price else 'sl'
                            self._close_entry(entry, entry_sl, reason, direction, tick_value)

                # 손절 체크
                if not entry.closed:
                    if direction == "long" and candle['low'] <= sl_price:
                        self._close_entry(entry, sl_price, 'sl', direction, tick_value)
                    elif direction == "short" and candle['high'] >= sl_price:
                        self._close_entry(entry, sl_price, 'sl', direction, tick_value)

            # 모두 청산되면 종료
            if filled_entries and all(e.closed for e in filled_entries):
                return filled_entries, candle_time

        # 데이터 끝까지 청산 안 되면 마지막 가격으로 (드물어야 함)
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
        """단일 TF 백테스트"""
        print(f"\n{'='*50}")
        print(f"v16 백테스트: {symbol} [{tf}]")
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

        timestamps = df.index.tolist()

        for idx in range(50, len(timestamps) - 10):
            current_time = timestamps[idx]

            # 쿨다운 (봉 3개)
            if idx > 0 and (current_time - last_trade_time).total_seconds() < 3 * self._get_tf_seconds(tf):
                continue

            # 주말 체크
            if current_time.weekday() >= 5 and 'BTC' not in symbol:
                continue

            # 시그널 체크 (MA120 계산 위해 150봉 필요)
            data_until = df[df.index <= current_time].tail(150)
            direction, reason = self.check_signal(data_until)

            if direction == "none":
                continue

            current_price = data_until['close'].iloc[-1]
            ktr, ktr_long = self.calculate_ktr(data_until)

            if ktr <= 0:
                continue

            # 진입 계산 (변동폭 클 때 L1,L2 스킵)
            entries = self.calculate_entries(direction, current_price, ktr, ktr_long, tick_value)

            if not entries:
                continue

            if self.debug:
                print(f"\n진입: {current_time} {direction.upper()} | KTR: {ktr:.2f}")
                for e in entries:
                    print(f"  L{e.level}: {e.price:.2f} ({e.lots:.2f}랏)")

            # 시뮬레이션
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
                    entries=filled_entries,
                    total_pnl_usd=total_pnl,
                )
                trades.append(trade)

                running_balance += total_pnl
                last_trade_time = exit_time

                if self.debug:
                    print(f"  → 청산: {exit_time} | PnL: ${total_pnl:.2f}")

                if running_balance <= 0:
                    break

        if not trades:
            print("거래 없음")
            return None

        return self._calc_results(trades, running_balance)

    def _get_tf_seconds(self, tf: str) -> int:
        tf_seconds = {
            'M1': 60, 'M5': 300, 'M15': 900, 'M30': 1800,
            'H1': 3600, 'H2': 7200, 'H4': 14400,
            'D1': 86400, 'W1': 604800
        }
        return tf_seconds.get(tf, 3600)

    def _calc_results(self, trades, final_balance) -> Dict:
        wins = [t for t in trades if t.total_pnl_usd > 0]
        losses = [t for t in trades if t.total_pnl_usd < 0]

        gross_profit = sum(t.total_pnl_usd for t in wins) if wins else 0
        gross_loss = abs(sum(t.total_pnl_usd for t in losses)) if losses else 1

        total_pnl = sum(t.total_pnl_usd for t in trades)
        win_rate = len(wins) / len(trades) * 100 if trades else 0
        pf = gross_profit / gross_loss if gross_loss > 0 else 0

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

        print(f"\n{len(trades)}거래 | 승률 {win_rate:.1f}% | ${total_pnl:+.0f} | PF {pf:.2f} | MDD {max_dd:.1f}%")

        # 청산 사유 통계
        reason_stats = {}
        for t in trades:
            for e in t.entries:
                r = e.close_reason
                if r not in reason_stats:
                    reason_stats[r] = {'count': 0, 'pnl': 0}
                reason_stats[r]['count'] += 1
                reason_stats[r]['pnl'] += e.pnl

        print("\n청산 사유:")
        for r, s in sorted(reason_stats.items(), key=lambda x: x[1]['pnl'], reverse=True):
            print(f"  {r}: {s['count']}건 | ${s['pnl']:+.0f}")

        return {
            'trades': len(trades),
            'wins': len(wins),
            'win_rate': win_rate,
            'pnl': total_pnl,
            'pf': pf,
            'mdd': max_dd,
            'trade_list': trades,
        }


def run_v16():
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return

    symbols = ["NAS100", "XAUUSD", "BTCUSD", "USOUSD", "EURUSD"]
    tfs = ['H4', 'H2', 'H1', 'M15', 'M5']  # M30 제외
    days = 90

    debug_mode = "--debug" in sys.argv
    include_ma = "--no-ma" not in sys.argv  # --no-ma 옵션으로 MA 제외

    print("="*60)
    print("v16 백테스트 (6구간)")
    if include_ma:
        print("조건: 더(BB) + 지(피봇SR + MA20/60/120) + 추(추세)")
    else:
        print("조건: 더(BB) + 지(피봇SR만) + 추(추세)")
    print("손절: 6.5 * KTR | 6개 분할 (변동폭 클 때 L3~L6)")
    print("익절: MA60→MA120→BB→피봇→전고/저→트레일링")
    print("="*60)

    all_results = {}

    for symbol in symbols:
        mt5.symbol_select(symbol, True)
        symbol_results = {}

        for tf in tfs:
            bt = BacktesterV16(debug=debug_mode, include_ma=include_ma)
            r = bt.run(symbol, tf, days)
            if r:
                symbol_results[tf] = r

        if symbol_results:
            all_results[symbol] = symbol_results

    # 요약
    print("\n" + "="*70)
    print("전체 요약")
    print("="*70)

    for symbol, tfs_result in all_results.items():
        print(f"\n[{symbol}]")
        for tf, r in sorted(tfs_result.items(), key=lambda x: x[1]['pnl'], reverse=True):
            pnl_sign = "+" if r['pnl'] >= 0 else ""
            print(f"  {tf}: {r['trades']}거래 | 승률 {r['win_rate']:.0f}% | ${pnl_sign}{r['pnl']:.0f} | PF {r['pf']:.2f}")

    mt5.shutdown()


if __name__ == "__main__":
    run_v16()
