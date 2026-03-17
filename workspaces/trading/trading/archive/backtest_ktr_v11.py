"""
KTR 백테스트 v11 - 멀티 TF 조합

5개 TF 조합 동시 체크:
- D1+H1, D1+H2, H1+M15, H1+M5, H1+M1
- 어느 조합에서든 시그널 발생하면 진입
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


# 멀티 TF 조합 (H1+M1 제거 - 노이즈 심함)
TF_COMBINATIONS = [
    ('D1', 'H1'),
    ('D1', 'H2'),
    ('H1', 'M15'),
    ('H1', 'M5'),
    # ('H1', 'M1'),  # 제거
]

# 심볼별 TF 조합 (특수 설정)
SYMBOL_TF_OVERRIDE = {
    'XAUUSD': [('H1', 'M5')],  # 골드는 H1+M5만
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
    entries: List[EntryLevel]
    total_pnl_usd: float


class BacktesterV11:
    """v11 백테스터 - 멀티 TF"""
    
    TICK_VALUES = {'NAS100': 1.0, 'XAUUSD': 100.0, 'BTCUSD': 1.0}
    
    TF_MAP = {
        'M1': mt5.TIMEFRAME_M1, 'M5': mt5.TIMEFRAME_M5,
        'M15': mt5.TIMEFRAME_M15, 'H1': mt5.TIMEFRAME_H1,
        'H2': mt5.TIMEFRAME_H2, 'H4': mt5.TIMEFRAME_H4,
        'D1': mt5.TIMEFRAME_D1,
    }
    
    TF_MINUTES = {
        'M1': 1, 'M5': 5, 'M15': 15, 'H1': 60, 'H2': 120, 'H4': 240, 'D1': 1440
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
        
        self.detector = KimJikseonDetector(min_checks=min_score)
        self.economic_calendar = EconomicCalendar(30, 60)
        
        # 데이터 캐시
        self.data_cache: Dict[str, pd.DataFrame] = {}
    
    def get_tick_value(self, symbol: str) -> float:
        for key, val in self.TICK_VALUES.items():
            if key in symbol.upper():
                return val
        return 1.0
    
    def load_data(self, symbol: str, tf_str: str, start: datetime, end: datetime) -> Optional[pd.DataFrame]:
        """데이터 로드 및 캐시"""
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
    
    def get_trend(self, df: pd.DataFrame, current_time: datetime) -> str:
        """추세 확인"""
        data = df[df.index <= current_time].tail(60)
        if len(data) < 50:
            return "none"
        
        ma20 = data['close'].rolling(20).mean().iloc[-1]
        ma50 = data['close'].rolling(50).mean().iloc[-1]
        current = data['close'].iloc[-1]
        
        if current > ma20 > ma50:
            return "long"
        elif current < ma20 < ma50:
            return "short"
        return "none"
    
    def check_signal(self, df: pd.DataFrame, current_time: datetime) -> Tuple[Optional[object], int]:
        """시그널 체크"""
        data = df[df.index <= current_time].tail(200)
        if len(data) < 100:
            return None, 0
        
        # 인덱스 리셋해서 detector에 전달
        analysis_df = data.reset_index(drop=True)
        signal = self.detector.analyze(analysis_df)
        return signal, signal.score
    
    def scan_tf_combinations(self, symbol: str, current_time: datetime, 
                             start: datetime, end: datetime) -> Optional[Tuple[str, str, object, str]]:
        """모든 TF 조합 스캔"""
        # 심볼별 TF 조합
        tf_combos = SYMBOL_TF_OVERRIDE.get(symbol, TF_COMBINATIONS)
        
        for trend_tf, entry_tf in tf_combos:
            # 추세 데이터
            trend_df = self.load_data(symbol, trend_tf, start, end)
            if trend_df is None:
                continue
            
            trend = self.get_trend(trend_df, current_time)
            if trend == "none":
                continue
            
            # 진입 데이터
            entry_df = self.load_data(symbol, entry_tf, start, end)
            if entry_df is None:
                continue
            
            signal, score = self.check_signal(entry_df, current_time)
            if signal is None or signal.signal == Signal.NONE:
                continue
            
            # 추세/시그널 방향 일치
            if signal.signal.value != trend:
                continue
            
            return (trend_tf, entry_tf, signal, trend)
        
        return None
    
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
            barriers = [b for b in [bb_upper, ma60, ma120] if b > current_price]
            return min(barriers) if barriers else None
        else:
            barriers = [b for b in [bb_lower, ma60, ma120] if b < current_price]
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
    
    def calculate_ktr(self, df: pd.DataFrame, current_time: datetime) -> float:
        """평균 변동폭"""
        data = df[df.index <= current_time].tail(20)
        if len(data) < 5:
            return 30
        return (data['high'] - data['low']).mean()
    
    def calculate_entries(self, direction, current_price, sr_level, ktr, sl_price,
                          tick_value, account_balance, risk_percent) -> List[EntryLevel]:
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
            entries.append(EntryLevel(level=i+1, price=entry_price, lots=lots))
        
        return entries
    
    def simulate_trade(self, entry_df: pd.DataFrame, signal_time: datetime, 
                       direction: str, entries: List[EntryLevel], 
                       sl_price: float, tick_value: float) -> Tuple[Optional[List[EntryLevel]], datetime]:
        """거래 시뮬레이션"""
        filled_entries = []
        trailing_sl = {}
        
        # signal_time 이후 데이터
        future_data = entry_df[entry_df.index > signal_time]
        if len(future_data) == 0:
            return None, signal_time
        
        max_bars = min(500, len(future_data))
        
        for i in range(max_bars):
            candle = future_data.iloc[i]
            candle_time = future_data.index[i]
            
            # BB 계산
            lookback = entry_df[entry_df.index <= candle_time].tail(self.bb_period + 5)
            if len(lookback) < self.bb_period:
                continue
            
            bb_basis = lookback['close'].rolling(self.bb_period).mean().iloc[-1]
            bb_std_val = lookback['close'].rolling(self.bb_period).std().iloc[-1]
            bb_upper = bb_basis + self.bb_std * bb_std_val
            bb_lower = bb_basis - self.bb_std * bb_std_val
            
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
                        self._close_entry(entry, bb_upper, 'bb', direction, tick_value)
                    elif direction == "short" and candle['low'] <= bb_lower:
                        self._close_entry(entry, bb_lower, 'bb', direction, tick_value)
                
                # 트레일링 SL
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
        print(f"\n{'='*60}")
        print(f"v11 백테스트: {symbol}")
        print(f"TF 조합: {len(TF_COMBINATIONS)}개")
        for t, e in TF_COMBINATIONS:
            print(f"  {t} → {e}")
        print(f"{'='*60}")
        
        end = datetime.now()
        start = end - timedelta(days=days)
        
        # 모든 TF 데이터 로드
        self.data_cache.clear()
        for trend_tf, entry_tf in TF_COMBINATIONS:
            self.load_data(symbol, trend_tf, start, end)
            self.load_data(symbol, entry_tf, start, end)
        
        # 기준 TF (가장 작은 단위로 순회)
        base_tf = 'M5'
        base_df = self.load_data(symbol, base_tf, start, end)
        if base_df is None or len(base_df) < 200:
            print("데이터 부족")
            return None
        
        tick_value = self.get_tick_value(symbol)
        
        trades = []
        tf_stats = {f"{t}+{e}": [] for t, e in TF_COMBINATIONS}
        running_balance = self.account_balance
        last_trade_time = start
        
        # 5분봉 기준으로 순회
        timestamps = base_df.index.tolist()
        
        for i, current_time in enumerate(timestamps[200:], start=200):
            # 쿨다운
            if (current_time - last_trade_time).total_seconds() < 1200:  # 20분
                continue
            
            is_weekend = current_time.weekday() >= 5
            if is_weekend and 'BTC' not in symbol:
                continue
            
            # 경제지표 체크
            is_avoid, _ = self.economic_calendar.is_high_impact_time(current_time)
            if is_avoid:
                continue
            
            # 모든 TF 조합 스캔
            result = self.scan_tf_combinations(symbol, current_time, start, end)
            
            if result is None:
                continue
            
            trend_tf, entry_tf, signal, trend = result
            direction = signal.signal.value
            
            # 진입 데이터
            entry_df = self.load_data(symbol, entry_tf, start, end)
            if entry_df is None:
                continue
            
            entry_data = entry_df[entry_df.index <= current_time].tail(200)
            if len(entry_data) < 50:
                continue
            
            current_price = entry_data['close'].iloc[-1]
            ktr = self.calculate_ktr(entry_df, current_time)
            
            sr_level = self.find_support_resistance(entry_data.reset_index(drop=True), current_price, direction)
            
            if direction == "long":
                sl_price = sr_level - (ktr * self.ktr_sl_buffer)
            else:
                sl_price = sr_level + (ktr * self.ktr_sl_buffer)
            
            # 손익비 체크
            barrier = self.find_nearest_barrier(entry_data.reset_index(drop=True), current_price, direction)
            rr_ok, _ = self.check_risk_reward(current_price, direction, sl_price, barrier)
            if not rr_ok:
                continue
            
            entries = self.calculate_entries(
                direction, current_price, sr_level, ktr, sl_price,
                tick_value, running_balance, self.base_risk
            )
            
            if not entries:
                continue
            
            # 시뮬레이션
            filled_entries, exit_time = self.simulate_trade(
                entry_df, current_time, direction, entries, sl_price, tick_value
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
                    entries=filled_entries,
                    total_pnl_usd=total_pnl,
                )
                
                trades.append(trade)
                tf_stats[f"{trend_tf}+{entry_tf}"].append(trade)
                
                running_balance += total_pnl
                last_trade_time = exit_time
                
                if running_balance <= 0:
                    break
        
        if not trades:
            print("거래 없음")
            return None
        
        return self._calc_results(trades, tf_stats, running_balance)
    
    def _calc_results(self, trades, tf_stats, final_balance) -> Dict:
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
        
        return {
            'total': total,
            'tf_stats': tf_results,
            'max_drawdown': max_dd,
        }


def run_v11():
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    symbols = ["NAS100", "XAUUSD", "BTCUSD"]
    days = 90
    
    print("="*70)
    print("v11 백테스트: 멀티 TF 조합")
    print("-"*70)
    print("TF 조합: D1+H1, D1+H2, H1+M15, H1+M5, H1+M1")
    print("="*70)
    
    results = {}
    
    for symbol in symbols:
        mt5.symbol_select(symbol, True)
        bt = BacktesterV11()
        r = bt.run(symbol, days)
        if r:
            results[symbol] = r
    
    print("\n" + "="*70)
    print("v11 요약")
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
    
    # TF 조합별 종합
    print("\n" + "="*70)
    print("TF 조합별 종합")
    print("="*70)
    
    tf_totals = {}
    for tf_key in [f"{t}+{e}" for t, e in TF_COMBINATIONS]:
        tf_totals[tf_key] = {'trades': 0, 'pnl': 0, 'wins': 0}
    
    for symbol, r in results.items():
        for tf_key, stats in r['tf_stats'].items():
            tf_totals[tf_key]['trades'] += stats['trades']
            tf_totals[tf_key]['pnl'] += stats['pnl']
            tf_totals[tf_key]['wins'] += stats['wins']
    
    for tf_key, stats in tf_totals.items():
        if stats['trades'] > 0:
            wr = stats['wins'] / stats['trades'] * 100
            print(f"  {tf_key}: {stats['trades']}거래 | 승률 {wr:.1f}% | ${stats['pnl']:+.0f}")
    
    mt5.shutdown()


if __name__ == "__main__":
    run_v11()
