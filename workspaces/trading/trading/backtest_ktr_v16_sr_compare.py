"""
KTR 백테스트 v16 - SR 비교 테스트
- 기존: 5봉 피봇만
- 신규: 5봉 피봇 + D1 전일 고저
"""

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


class BacktesterSRCompare:
    """SR 비교 백테스터"""

    TICK_VALUES = {
        'NAS100': 1.0,
        'BTCUSD': 1.0,
        'XAUUSD': 100.0,
    }

    TF_MAP = {
        'M5': mt5.TIMEFRAME_M5,
        'M15': mt5.TIMEFRAME_M15,
        'M30': mt5.TIMEFRAME_M30,
        'H1': mt5.TIMEFRAME_H1,
        'H2': mt5.TIMEFRAME_H2,
        'H4': mt5.TIMEFRAME_H4,
        'D1': mt5.TIMEFRAME_D1,
    }

    def __init__(self, account_balance: float = 10000, risk_percent: float = 7.0):
        self.account_balance = account_balance
        self.risk_percent = risk_percent
        self.num_levels = 6
        self.data_cache: Dict[str, pd.DataFrame] = {}
        self.d1_cache: Dict[str, pd.DataFrame] = {}
        self.w1_cache: Dict[str, pd.DataFrame] = {}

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
        df = df.set_index('time')

        self.data_cache[cache_key] = df
        return df

    def load_d1_data(self, symbol: str, start: datetime, end: datetime) -> Optional[pd.DataFrame]:
        """D1 데이터 로드"""
        cache_key = f"{symbol}_D1"
        if cache_key in self.d1_cache:
            return self.d1_cache[cache_key]

        rates = mt5.copy_rates_range(symbol, mt5.TIMEFRAME_D1, start - timedelta(days=10), end)
        if rates is None or len(rates) < 2:
            return None

        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.set_index('time')

        self.d1_cache[cache_key] = df
        return df

    def load_w1_data(self, symbol: str, start: datetime, end: datetime) -> Optional[pd.DataFrame]:
        """W1 데이터 로드"""
        cache_key = f"{symbol}_W1"
        if cache_key in self.w1_cache:
            return self.w1_cache[cache_key]

        rates = mt5.copy_rates_range(symbol, mt5.TIMEFRAME_W1, start - timedelta(days=30), end)
        if rates is None or len(rates) < 2:
            return None

        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.set_index('time')

        self.w1_cache[cache_key] = df
        return df

    def get_d1_levels(self, d1_df: pd.DataFrame, current_time: datetime) -> Optional[Dict]:
        """현재 시점 기준 전일 D1 레벨"""
        if d1_df is None or len(d1_df) < 2:
            return None

        prev_d1 = d1_df[d1_df.index < current_time]
        if len(prev_d1) < 1:
            return None

        prev = prev_d1.iloc[-1]
        return {
            'prev_high': prev['high'],
            'prev_low': prev['low'],
            'prev_open': prev['open'],
            'prev_close': prev['close'],
        }

    def get_w1_levels(self, w1_df: pd.DataFrame, current_time: datetime) -> Optional[Dict]:
        """현재 시점 기준 전주 W1 레벨"""
        if w1_df is None or len(w1_df) < 2:
            return None

        prev_w1 = w1_df[w1_df.index < current_time]
        if len(prev_w1) < 1:
            return None

        prev = prev_w1.iloc[-1]
        return {
            'prev_high': prev['high'],
            'prev_low': prev['low'],
            'prev_open': prev['open'],
            'prev_close': prev['close'],
        }

    def check_bb_touch(self, df: pd.DataFrame) -> Tuple[bool, str]:
        """BB 터치 체크"""
        if len(df) < 20:
            return False, "none"

        last = df.iloc[-1]

        # BB1 (20, 2, close)
        bb1_basis = df['close'].rolling(20).mean()
        bb1_std = df['close'].rolling(20).std()
        bb1_upper = bb1_basis + 2 * bb1_std
        bb1_lower = bb1_basis - 2 * bb1_std

        # BB2 (4, 4, open)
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

    def check_sr_original(self, df: pd.DataFrame) -> Tuple[bool, str, float]:
        """기존 SR: 5봉 피봇만"""
        if len(df) < 30:
            return False, "none", 0

        last = df.iloc[-1]
        recent = df.tail(30)

        support_levels = []
        resistance_levels = []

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

        tolerance = last['close'] * 0.005

        for support in support_levels:
            if abs(last['low'] - support) < tolerance:
                return True, "long", support

        for resistance in resistance_levels:
            if abs(last['high'] - resistance) < tolerance:
                return True, "short", resistance

        return False, "none", 0

    def check_sr_with_d1(self, df: pd.DataFrame, d1_levels: Optional[Dict]) -> Tuple[bool, str, float]:
        """D1만 추가: 5봉 피봇 + D1 전일"""
        if len(df) < 30:
            return False, "none", 0

        last = df.iloc[-1]
        recent = df.tail(30)

        support_levels = []
        resistance_levels = []

        # 1. 기존 5봉 피봇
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

        # 2. D1 전일 레벨만 추가
        if d1_levels:
            support_levels.append(d1_levels['prev_low'])
            support_levels.append(d1_levels['prev_close'])
            resistance_levels.append(d1_levels['prev_high'])
            resistance_levels.append(d1_levels['prev_open'])

        tolerance = last['close'] * 0.005

        for support in support_levels:
            if abs(last['low'] - support) < tolerance:
                return True, "long", support

        for resistance in resistance_levels:
            if abs(last['high'] - resistance) < tolerance:
                return True, "short", resistance

        return False, "none", 0

    def check_sr_with_d1_w1(self, df: pd.DataFrame, d1_levels: Optional[Dict], w1_levels: Optional[Dict]) -> Tuple[bool, str, float]:
        """신규 SR: 5봉 피봇 + D1 전일 + W1 전주"""
        if len(df) < 30:
            return False, "none", 0

        last = df.iloc[-1]
        recent = df.tail(30)

        support_levels = []
        resistance_levels = []

        # 1. 기존 5봉 피봇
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

        # 2. D1 전일 레벨 추가
        if d1_levels:
            support_levels.append(d1_levels['prev_low'])
            support_levels.append(d1_levels['prev_close'])
            resistance_levels.append(d1_levels['prev_high'])
            resistance_levels.append(d1_levels['prev_open'])

        # 3. W1 전주 레벨 추가
        if w1_levels:
            support_levels.append(w1_levels['prev_low'])
            support_levels.append(w1_levels['prev_close'])
            resistance_levels.append(w1_levels['prev_high'])
            resistance_levels.append(w1_levels['prev_open'])

        tolerance = last['close'] * 0.005

        for support in support_levels:
            if abs(last['low'] - support) < tolerance:
                return True, "long", support

        for resistance in resistance_levels:
            if abs(last['high'] - resistance) < tolerance:
                return True, "short", resistance

        return False, "none", 0

    def check_trend(self, df: pd.DataFrame) -> Tuple[bool, str]:
        """추세 체크"""
        if len(df) < 25:
            return False, "none"

        last = df.iloc[-1]
        ma20 = df['close'].rolling(20).mean()

        current_ma = ma20.iloc[-1]
        prev_ma = ma20.iloc[-10] if len(ma20) > 10 else ma20.iloc[0]
        current_price = last['close']

        if current_ma > prev_ma and current_price > current_ma:
            return True, "long"
        elif current_ma < prev_ma and current_price < current_ma:
            return True, "short"

        return False, "none"

    def check_signal(self, df: pd.DataFrame, mode: str, d1_levels: Optional[Dict] = None, w1_levels: Optional[Dict] = None) -> Tuple[str, str]:
        """시그널 체크
        mode: 'original' | 'with_d1' | 'with_d1_w1'
        """
        bb_ok, bb_dir = self.check_bb_touch(df)
        
        if mode == 'with_d1_w1':
            sr_ok, sr_dir, _ = self.check_sr_with_d1_w1(df, d1_levels, w1_levels)
        elif mode == 'with_d1':
            sr_ok, sr_dir, _ = self.check_sr_with_d1(df, d1_levels)
        else:
            sr_ok, sr_dir, _ = self.check_sr_original(df)
        
        trend_ok, trend_dir = self.check_trend(df)

        if bb_ok and sr_ok and trend_ok:
            if bb_dir == sr_dir == trend_dir:
                return bb_dir, "더+지+추"

        return "none", ""

    def calculate_ktr(self, df: pd.DataFrame) -> Tuple[float, float]:
        """KTR 계산"""
        if len(df) < 20:
            return 30, 30

        ranges = df['high'].tail(20) - df['low'].tail(20)
        ktr = ranges.mean()

        if len(df) >= 50:
            ranges_long = df['high'].tail(50) - df['low'].tail(50)
            ktr_long = ranges_long.mean()
        else:
            ktr_long = ktr

        return ktr, ktr_long

    def simulate_trade(self, df: pd.DataFrame, signal_time: datetime,
                       direction: str, entry_price: float,
                       ktr: float, tick_value: float) -> Tuple[float, str]:
        """간단 시뮬레이션 (전체 PnL만)"""
        sl_distance = 6.5 * ktr
        if direction == "long":
            sl_price = entry_price - sl_distance
            tp_price = entry_price + 3 * ktr  # 간단 TP
        else:
            sl_price = entry_price + sl_distance
            tp_price = entry_price - 3 * ktr

        future_data = df[df.index > signal_time]
        if len(future_data) == 0:
            return 0, "no_data"

        for i in range(min(100, len(future_data))):
            candle = future_data.iloc[i]

            if direction == "long":
                if candle['low'] <= sl_price:
                    return -sl_distance * tick_value, "sl"
                if candle['high'] >= tp_price:
                    return 3 * ktr * tick_value, "tp"
            else:
                if candle['high'] >= sl_price:
                    return -sl_distance * tick_value, "sl"
                if candle['low'] <= tp_price:
                    return 3 * ktr * tick_value, "tp"

        return 0, "timeout"

    def run_comparison(self, symbol: str, tf: str, days: int = 90):
        """비교 백테스트 실행"""
        print(f"\n{'='*60}")
        print(f"SR 비교 백테스트: {symbol} [{tf}] ({days}일)")
        print(f"{'='*60}")

        end = datetime.now()
        start = end - timedelta(days=days)

        self.data_cache.clear()
        self.d1_cache.clear()
        self.w1_cache.clear()

        df = self.load_data(symbol, tf, start, end)
        d1_df = self.load_d1_data(symbol, start, end)
        w1_df = self.load_w1_data(symbol, start, end)

        if df is None or len(df) < 100:
            print("데이터 부족")
            return

        tick_value = self.get_tick_value(symbol)
        timestamps = df.index.tolist()

        # 결과 저장
        results = {
            'original': {'trades': 0, 'wins': 0, 'pnl': 0, 'signals': []},
            'with_d1': {'trades': 0, 'wins': 0, 'pnl': 0, 'signals': []},
            'with_d1_w1': {'trades': 0, 'wins': 0, 'pnl': 0, 'signals': []},
        }

        tf_seconds = {'M5': 300, 'M15': 900, 'M30': 1800, 'H1': 3600, 'H2': 7200, 'H4': 14400}
        cooldown = tf_seconds.get(tf, 3600) * 3

        last_trade_original = start
        last_trade_d1 = start
        last_trade_d1_w1 = start

        for idx in range(50, len(timestamps) - 10):
            current_time = timestamps[idx]
            data_until = df[df.index <= current_time]

            # D1/W1 레벨 가져오기
            d1_levels = self.get_d1_levels(d1_df, current_time) if d1_df is not None else None
            w1_levels = self.get_w1_levels(w1_df, current_time) if w1_df is not None else None

            ktr, ktr_long = self.calculate_ktr(data_until)
            entry_price = data_until['close'].iloc[-1]

            # 1. 기존 SR 테스트
            if (current_time - last_trade_original).total_seconds() >= cooldown:
                direction, reason = self.check_signal(data_until, mode='original')
                if direction != "none":
                    pnl, exit_reason = self.simulate_trade(df, current_time, direction, entry_price, ktr, tick_value)
                    results['original']['trades'] += 1
                    results['original']['pnl'] += pnl
                    if pnl > 0:
                        results['original']['wins'] += 1
                    results['original']['signals'].append({
                        'time': current_time, 'dir': direction, 'pnl': pnl
                    })
                    last_trade_original = current_time

            # 2. D1만 추가 테스트
            if (current_time - last_trade_d1).total_seconds() >= cooldown:
                direction, reason = self.check_signal(data_until, mode='with_d1', d1_levels=d1_levels)
                if direction != "none":
                    pnl, exit_reason = self.simulate_trade(df, current_time, direction, entry_price, ktr, tick_value)
                    results['with_d1']['trades'] += 1
                    results['with_d1']['pnl'] += pnl
                    if pnl > 0:
                        results['with_d1']['wins'] += 1
                    results['with_d1']['signals'].append({
                        'time': current_time, 'dir': direction, 'pnl': pnl
                    })
                    last_trade_d1 = current_time

            # 3. D1+W1 포함 SR 테스트
            if (current_time - last_trade_d1_w1).total_seconds() >= cooldown:
                direction, reason = self.check_signal(data_until, mode='with_d1_w1', d1_levels=d1_levels, w1_levels=w1_levels)
                if direction != "none":
                    pnl, exit_reason = self.simulate_trade(df, current_time, direction, entry_price, ktr, tick_value)
                    results['with_d1_w1']['trades'] += 1
                    results['with_d1_w1']['pnl'] += pnl
                    if pnl > 0:
                        results['with_d1_w1']['wins'] += 1
                    results['with_d1_w1']['signals'].append({
                        'time': current_time, 'dir': direction, 'pnl': pnl
                    })
                    last_trade_d1_w1 = current_time

        # 결과 출력
        print(f"\n{'─'*60}")
        print(f"{'기준':<20} {'거래수':>8} {'승률':>10} {'총PnL':>12}")
        print(f"{'─'*60}")

        for name, data in results.items():
            trades = data['trades']
            wins = data['wins']
            pnl = data['pnl']
            winrate = (wins / trades * 100) if trades > 0 else 0
            if name == 'original':
                label = "기존 (5봉피봇)"
            elif name == 'with_d1':
                label = "+D1만"
            else:
                label = "+D1+W1"
            print(f"{label:<20} {trades:>8} {winrate:>9.1f}% ${pnl:>10.0f}")

        print(f"{'─'*60}")

        # 차이 분석
        diff_d1 = results['with_d1']['pnl'] - results['original']['pnl']
        diff_d1_w1 = results['with_d1_w1']['pnl'] - results['original']['pnl']
        
        print(f"\nvs 기존:")
        print(f"  +D1만:    ${diff_d1:+.0f}")
        print(f"  +D1+W1:   ${diff_d1_w1:+.0f}")

        return results


def main():
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return

    tester = BacktesterSRCompare()

    symbols = ['NAS100', 'BTCUSD', 'XAUUSD']
    tfs = ['H1', 'H4']

    all_results = {}

    for symbol in symbols:
        for tf in tfs:
            key = f"{symbol}_{tf}"
            result = tester.run_comparison(symbol, tf, days=90)
            if result:
                all_results[key] = result

    # 종합
    print(f"\n{'='*60}")
    print("종합 결과")
    print(f"{'='*60}")

    total_original = {'trades': 0, 'wins': 0, 'pnl': 0}
    total_d1 = {'trades': 0, 'wins': 0, 'pnl': 0}
    total_d1_w1 = {'trades': 0, 'wins': 0, 'pnl': 0}

    for key, result in all_results.items():
        total_original['trades'] += result['original']['trades']
        total_original['wins'] += result['original']['wins']
        total_original['pnl'] += result['original']['pnl']

        total_d1['trades'] += result['with_d1']['trades']
        total_d1['wins'] += result['with_d1']['wins']
        total_d1['pnl'] += result['with_d1']['pnl']

        total_d1_w1['trades'] += result['with_d1_w1']['trades']
        total_d1_w1['wins'] += result['with_d1_w1']['wins']
        total_d1_w1['pnl'] += result['with_d1_w1']['pnl']

    print(f"\n기존 (5봉피봇):  {total_original['trades']}건, "
          f"승률 {total_original['wins']/max(1,total_original['trades'])*100:.1f}%, "
          f"PnL ${total_original['pnl']:.0f}")
    print(f"+D1만:           {total_d1['trades']}건, "
          f"승률 {total_d1['wins']/max(1,total_d1['trades'])*100:.1f}%, "
          f"PnL ${total_d1['pnl']:.0f}")
    print(f"+D1+W1:          {total_d1_w1['trades']}건, "
          f"승률 {total_d1_w1['wins']/max(1,total_d1_w1['trades'])*100:.1f}%, "
          f"PnL ${total_d1_w1['pnl']:.0f}")

    diff_d1 = total_d1['pnl'] - total_original['pnl']
    diff_d1_w1 = total_d1_w1['pnl'] - total_original['pnl']
    
    print(f"\nvs 기존:")
    print(f"  +D1만:    ${diff_d1:+.0f}")
    print(f"  +D1+W1:   ${diff_d1_w1:+.0f}")
    
    # 최선 선택
    best = max([('기존', total_original['pnl']), ('+D1만', total_d1['pnl']), ('+D1+W1', total_d1_w1['pnl'])], key=lambda x: x[1])
    print(f"\n✅ 최선: {best[0]} (${best[1]:.0f})")

    mt5.shutdown()


if __name__ == "__main__":
    main()
