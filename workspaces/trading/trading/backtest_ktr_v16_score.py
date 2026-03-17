"""
KTR 백테스트 v16 - 7점 스코어 시스템

필수: 더+지+추 (3점)
추가: 캔+이+격+깨 (4점)

비중 조절:
- 3점 (필수만): 기본 비중 (100%)
- 4점: 120%
- 5점: 140%
- 6점: 160%
- 7점: 180%
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict


@dataclass
class ScoreResult:
    """스코어 결과"""
    total: int  # 총점 (0-7)
    details: Dict[str, bool]  # 각 항목별 충족 여부
    direction: str  # long/short/none
    signals: str  # 충족 항목 문자열 (예: "더,지,추,캔")


class BacktesterScore:
    """7점 스코어 백테스터"""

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

    # ========================================
    # 7점 스코어 체크 함수들
    # ========================================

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

        # BB2 (4, 4, open)
        bb2_basis = df['open'].rolling(4).mean()
        bb2_std = df['open'].rolling(4).std()
        bb2_upper = bb2_basis + 4 * bb2_std
        bb2_lower = bb2_basis - 4 * bb2_std

        bb1_u, bb1_l = bb1_upper.iloc[-1], bb1_lower.iloc[-1]
        bb2_u, bb2_l = bb2_upper.iloc[-1], bb2_lower.iloc[-1]

        if last['low'] <= bb1_l or last['low'] <= bb2_l:
            return True, "long"
        elif last['high'] >= bb1_u or last['high'] >= bb2_u:
            return True, "short"

        return False, "none"

    def check_candle_pattern(self, df: pd.DataFrame) -> Tuple[bool, str]:
        """캔: 캔들 패턴 (망치형/도지형)"""
        if len(df) < 5:
            return False, "none"

        last = df.iloc[-1]
        body = abs(last['close'] - last['open'])
        total_range = last['high'] - last['low']

        if total_range == 0:
            return False, "none"

        body_ratio = body / total_range
        upper_wick = last['high'] - max(last['open'], last['close'])
        lower_wick = min(last['open'], last['close']) - last['low']

        # 도지형: 몸통이 전체의 10% 이하
        is_doji = body_ratio < 0.1

        # 망치형 (상승): 아래꼬리가 몸통의 2배 이상, 위꼬리 작음
        is_hammer = (lower_wick > body * 2) and (upper_wick < body * 0.5)

        # 역망치형 (하락): 위꼬리가 몸통의 2배 이상, 아래꼬리 작음
        is_inverted_hammer = (upper_wick > body * 2) and (lower_wick < body * 0.5)

        if is_doji:
            # 도지 위치에 따라 방향 결정
            if last['close'] < df['close'].tail(5).mean():
                return True, "long"
            else:
                return True, "short"
        elif is_hammer:
            return True, "long"
        elif is_inverted_hammer:
            return True, "short"

        return False, "none"

    def check_ma_alignment(self, df: pd.DataFrame) -> Tuple[bool, str]:
        """이: 이평선 배열 (MA5 > MA20 > MA60 정배열/역배열)"""
        if len(df) < 60:
            return False, "none"

        ma5 = df['close'].rolling(5).mean().iloc[-1]
        ma20 = df['close'].rolling(20).mean().iloc[-1]
        ma60 = df['close'].rolling(60).mean().iloc[-1]

        # 정배열: MA5 > MA20 > MA60
        if ma5 > ma20 > ma60:
            return True, "long"
        # 역배열: MA5 < MA20 < MA60
        elif ma5 < ma20 < ma60:
            return True, "short"

        return False, "none"

    def check_sr(self, df: pd.DataFrame) -> Tuple[bool, str, float]:
        """지: 지지/저항 (5봉 피봇)"""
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

    def check_trend(self, df: pd.DataFrame) -> Tuple[bool, str]:
        """추: 추세 (MA20 방향 + 가격 위치)"""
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

    def check_divergence(self, df: pd.DataFrame) -> Tuple[bool, str]:
        """격: 이격도 (가격과 MA20 이격률)"""
        if len(df) < 25:
            return False, "none"

        last = df.iloc[-1]
        ma20 = df['close'].rolling(20).mean().iloc[-1]

        if ma20 == 0:
            return False, "none"

        divergence = (last['close'] - ma20) / ma20 * 100

        # 이격도 -3% 이하: 과매도 (롱)
        if divergence <= -3:
            return True, "long"
        # 이격도 +3% 이상: 과매수 (숏)
        elif divergence >= 3:
            return True, "short"

        return False, "none"

    def check_breakout(self, df: pd.DataFrame) -> Tuple[bool, str]:
        """깨: 돌파 확인 (이전 고점/저점 돌파)"""
        if len(df) < 20:
            return False, "none"

        last = df.iloc[-1]
        recent = df.tail(20).iloc[:-1]  # 마지막 캔들 제외한 최근 19봉

        recent_high = recent['high'].max()
        recent_low = recent['low'].min()

        # 고점 돌파 (롱)
        if last['close'] > recent_high:
            return True, "long"
        # 저점 돌파 (숏)
        elif last['close'] < recent_low:
            return True, "short"

        return False, "none"

    def calculate_score(self, df: pd.DataFrame) -> ScoreResult:
        """7점 스코어 계산"""
        results = {
            '더': self.check_bb_touch(df),
            '캔': self.check_candle_pattern(df),
            '이': self.check_ma_alignment(df),
            '지': self.check_sr(df)[:2],  # (ok, direction)만
            '추': self.check_trend(df),
            '격': self.check_divergence(df),
            '깨': self.check_breakout(df),
        }

        # 필수 조건 체크 (더+지+추)
        bb_ok, bb_dir = results['더']
        sr_ok, sr_dir = results['지']
        trend_ok, trend_dir = results['추']

        if not (bb_ok and sr_ok and trend_ok):
            return ScoreResult(0, {}, "none", "")

        # 방향 일치 체크
        if not (bb_dir == sr_dir == trend_dir):
            return ScoreResult(0, {}, "none", "")

        direction = bb_dir

        # 스코어 계산
        details = {
            '더': True,  # 필수 통과
            '지': True,
            '추': True,
        }
        signals = ['더', '지', '추']
        score = 3

        # 추가 점수 (같은 방향일 때만)
        for key in ['캔', '이', '격', '깨']:
            ok, d = results[key]
            if ok and d == direction:
                details[key] = True
                signals.append(key)
                score += 1
            else:
                details[key] = False

        return ScoreResult(
            total=score,
            details=details,
            direction=direction,
            signals=','.join(signals)
        )

    def get_weight_multiplier(self, score: int) -> float:
        """스코어에 따른 비중 배수"""
        # 3점: 100%, 4점: 120%, 5점: 140%, 6점: 160%, 7점: 180%
        if score <= 3:
            return 1.0
        elif score == 4:
            return 1.2
        elif score == 5:
            return 1.4
        elif score == 6:
            return 1.6
        else:  # 7
            return 1.8

    def calculate_ktr(self, df: pd.DataFrame) -> float:
        if len(df) < 20:
            return 30
        ranges = df['high'].tail(20) - df['low'].tail(20)
        return ranges.mean()

    def simulate_trade(self, df: pd.DataFrame, signal_time: datetime,
                       direction: str, entry_price: float,
                       ktr: float, tick_value: float,
                       weight_mult: float) -> Tuple[float, str]:
        """거래 시뮬레이션 (비중 반영)"""
        sl_distance = 6.5 * ktr
        if direction == "long":
            sl_price = entry_price - sl_distance
            tp_price = entry_price + 3 * ktr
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
                    return -sl_distance * tick_value * weight_mult, "sl"
                if candle['high'] >= tp_price:
                    return 3 * ktr * tick_value * weight_mult, "tp"
            else:
                if candle['high'] >= sl_price:
                    return -sl_distance * tick_value * weight_mult, "sl"
                if candle['low'] <= tp_price:
                    return 3 * ktr * tick_value * weight_mult, "tp"

        return 0, "timeout"

    def run_comparison(self, symbol: str, tf: str, days: int = 90):
        """비교 백테스트: 기본 vs 스코어 비중"""
        print(f"\n{'='*60}")
        print(f"스코어 비중 백테스트: {symbol} [{tf}] ({days}일)")
        print(f"{'='*60}")

        end = datetime.now()
        start = end - timedelta(days=days)

        self.data_cache.clear()
        df = self.load_data(symbol, tf, start, end)

        if df is None or len(df) < 100:
            print("데이터 부족")
            return

        tick_value = self.get_tick_value(symbol)
        timestamps = df.index.tolist()

        # 결과 저장
        results = {
            'fixed': {'trades': 0, 'wins': 0, 'pnl': 0, 'by_score': {}},
            'weighted': {'trades': 0, 'wins': 0, 'pnl': 0, 'by_score': {}},
        }

        tf_seconds = {'M5': 300, 'M15': 900, 'M30': 1800, 'H1': 3600, 'H2': 7200, 'H4': 14400}
        cooldown = tf_seconds.get(tf, 3600) * 3

        last_trade = start

        for idx in range(60, len(timestamps) - 10):
            current_time = timestamps[idx]

            if (current_time - last_trade).total_seconds() < cooldown:
                continue

            data_until = df[df.index <= current_time]
            score_result = self.calculate_score(data_until)

            if score_result.total < 3:
                continue

            ktr = self.calculate_ktr(data_until)
            entry_price = data_until['close'].iloc[-1]
            direction = score_result.direction
            score = score_result.total
            weight_mult = self.get_weight_multiplier(score)

            # 1. 고정 비중 (100%)
            pnl_fixed, exit_reason = self.simulate_trade(
                df, current_time, direction, entry_price, ktr, tick_value, 1.0
            )
            results['fixed']['trades'] += 1
            results['fixed']['pnl'] += pnl_fixed
            if pnl_fixed > 0:
                results['fixed']['wins'] += 1

            # 스코어별 집계
            if score not in results['fixed']['by_score']:
                results['fixed']['by_score'][score] = {'trades': 0, 'pnl': 0}
            results['fixed']['by_score'][score]['trades'] += 1
            results['fixed']['by_score'][score]['pnl'] += pnl_fixed

            # 2. 스코어 비중 (가변)
            pnl_weighted, _ = self.simulate_trade(
                df, current_time, direction, entry_price, ktr, tick_value, weight_mult
            )
            results['weighted']['trades'] += 1
            results['weighted']['pnl'] += pnl_weighted
            if pnl_weighted > 0:
                results['weighted']['wins'] += 1

            if score not in results['weighted']['by_score']:
                results['weighted']['by_score'][score] = {'trades': 0, 'pnl': 0}
            results['weighted']['by_score'][score]['trades'] += 1
            results['weighted']['by_score'][score]['pnl'] += pnl_weighted

            last_trade = current_time

        # 결과 출력
        print(f"\n{'─'*60}")
        print(f"{'전략':<15} {'거래수':>8} {'승률':>10} {'총PnL':>12}")
        print(f"{'─'*60}")

        for name, data in results.items():
            trades = data['trades']
            wins = data['wins']
            pnl = data['pnl']
            winrate = (wins / trades * 100) if trades > 0 else 0
            label = "고정비중" if name == 'fixed' else "스코어비중"
            print(f"{label:<15} {trades:>8} {winrate:>9.1f}% ${pnl:>10.0f}")

        print(f"{'─'*60}")

        # 스코어별 상세
        print(f"\n[스코어별 거래 상세]")
        print(f"{'점수':<6} {'거래':>6} {'고정PnL':>12} {'비중PnL':>12} {'배수':>8}")
        print(f"{'─'*50}")

        for score in sorted(results['fixed']['by_score'].keys()):
            fixed_data = results['fixed']['by_score'].get(score, {'trades': 0, 'pnl': 0})
            weighted_data = results['weighted']['by_score'].get(score, {'trades': 0, 'pnl': 0})
            mult = self.get_weight_multiplier(score)
            print(f"{score}점    {fixed_data['trades']:>6} ${fixed_data['pnl']:>10.0f} ${weighted_data['pnl']:>10.0f} x{mult:.1f}")

        # 차이
        diff = results['weighted']['pnl'] - results['fixed']['pnl']
        print(f"\n차이: ${diff:+.0f}")

        if diff > 0:
            print("→ 스코어 비중 전략이 더 좋음")
        elif diff < 0:
            print("→ 고정 비중이 더 좋음")

        return results


def main():
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return

    tester = BacktesterScore()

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

    total_fixed = {'trades': 0, 'wins': 0, 'pnl': 0}
    total_weighted = {'trades': 0, 'wins': 0, 'pnl': 0}

    for key, result in all_results.items():
        total_fixed['trades'] += result['fixed']['trades']
        total_fixed['wins'] += result['fixed']['wins']
        total_fixed['pnl'] += result['fixed']['pnl']

        total_weighted['trades'] += result['weighted']['trades']
        total_weighted['wins'] += result['weighted']['wins']
        total_weighted['pnl'] += result['weighted']['pnl']

    print(f"\n고정비중:   {total_fixed['trades']}건, "
          f"승률 {total_fixed['wins']/max(1,total_fixed['trades'])*100:.1f}%, "
          f"PnL ${total_fixed['pnl']:.0f}")
    print(f"스코어비중: {total_weighted['trades']}건, "
          f"승률 {total_weighted['wins']/max(1,total_weighted['trades'])*100:.1f}%, "
          f"PnL ${total_weighted['pnl']:.0f}")

    diff = total_weighted['pnl'] - total_fixed['pnl']
    print(f"\n총 차이: ${diff:+.0f}")

    if diff > 0:
        print("✅ 스코어 비중 전략 권장")
    elif diff < 0:
        print("❌ 고정 비중 유지")
    else:
        print("➖ 차이 없음")

    mt5.shutdown()


if __name__ == "__main__":
    main()
