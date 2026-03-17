"""
KTR 백테스트 v9 하이브리드

최적 조합:
- NAS100: H4→M15 (v7)
- XAUUSD: H2→M5 (v8)
- BTCUSD: H4→M15 (v7)
- 쌍비: OFF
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


@dataclass 
class TradeResult:
    entry_time: datetime
    exit_time: datetime
    symbol: str
    direction: str
    entries: List[EntryLevel]
    total_pnl_usd: float


class BacktesterV9:
    """v9 백테스터 - 하이브리드"""
    
    TICK_VALUES = {'NAS100': 1.0, 'XAUUSD': 100.0, 'BTCUSD': 1.0}
    
    TF_MAP = {
        'M1': mt5.TIMEFRAME_M1, 'M5': mt5.TIMEFRAME_M5,
        'M15': mt5.TIMEFRAME_M15, 'H1': mt5.TIMEFRAME_H1,
        'H2': mt5.TIMEFRAME_H2, 'H4': mt5.TIMEFRAME_H4,
        'D1': mt5.TIMEFRAME_D1,
    }
    
    # 심볼별 최적 설정
    SYMBOL_CONFIG = {
        'NAS100': {'trend_tf': 'H4', 'entry_tf': 'M15'},  # v7
        'XAUUSD': {'trend_tf': 'H2', 'entry_tf': 'M5'},   # v8
        'BTCUSD': {'trend_tf': 'H4', 'entry_tf': 'M15'},  # v7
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
    
    def simulate_trade(self, df, signal_idx, direction, entries, sl_price, tick_value):
        filled_entries = []
        trailing_sl = {}
        
        for i in range(signal_idx, min(signal_idx + 500, len(df))):
            candle = df.iloc[i]
            
            if i < self.bb_period + 5:
                continue
            
            lookback_df = df.iloc[:i+1]
            bb_basis = lookback_df['close'].rolling(self.bb_period).mean()
            bb_std_val = lookback_df['close'].rolling(self.bb_period).std()
            bb_upper = (bb_basis + self.bb_std * bb_std_val).iloc[-1]
            bb_lower = (bb_basis - self.bb_std * bb_std_val).iloc[-1]
            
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
            
            for entry in filled_entries:
                if entry.closed:
                    continue
                
                current_price = candle['close']
                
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
                
                if entry.level == 1:
                    if direction == "long" and candle['high'] >= bb_upper:
                        self._close_entry(entry, bb_upper, 'bb', direction, tick_value)
                    elif direction == "short" and candle['low'] <= bb_lower:
                        self._close_entry(entry, bb_lower, 'bb', direction, tick_value)
                else:
                    entry_sl = trailing_sl.get(entry.level, sl_price)
                    if direction == "long" and candle['low'] <= entry_sl:
                        self._close_entry(entry, entry_sl, 'trailing', direction, tick_value)
                    elif direction == "short" and candle['high'] >= entry_sl:
                        self._close_entry(entry, entry_sl, 'trailing', direction, tick_value)
                
                if not entry.closed:
                    if direction == "long" and candle['low'] <= sl_price:
                        self._close_entry(entry, sl_price, 'sl', direction, tick_value)
                    elif direction == "short" and candle['high'] >= sl_price:
                        self._close_entry(entry, sl_price, 'sl', direction, tick_value)
            
            if filled_entries and all(e.closed for e in filled_entries):
                return filled_entries, i
        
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
        config = self.SYMBOL_CONFIG.get(symbol, {'trend_tf': 'H4', 'entry_tf': 'M15'})
        
        print(f"\n{'='*60}")
        print(f"v9 하이브리드: {symbol}")
        print(f"추세: {config['trend_tf']} → 진입: {config['entry_tf']}")
        print(f"{'='*60}")
        
        end = datetime.now()
        start = end - timedelta(days=days)
        
        entry_tf_mt5 = self.TF_MAP.get(config['entry_tf'], mt5.TIMEFRAME_M15)
        rates = mt5.copy_rates_range(symbol, entry_tf_mt5, start, end)
        
        if rates is None or len(rates) < 200:
            print("데이터 부족")
            return None
        
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.rename(columns={'tick_volume': 'volume'})
        df = df.set_index('time')
        
        trend_tf_mt5 = self.TF_MAP.get(config['trend_tf'], mt5.TIMEFRAME_H4)
        trend_rates = mt5.copy_rates_range(symbol, trend_tf_mt5, start, end)
        trend_df = None
        if trend_rates is not None:
            trend_df = pd.DataFrame(trend_rates)
            trend_df['time'] = pd.to_datetime(trend_df['time'], unit='s')
        
        tick_value = self.get_tick_value(symbol)
        
        trades = []
        running_balance = self.account_balance
        last_trade_idx = -50
        
        for i in range(200, len(df)):
            if i - last_trade_idx < 20:
                continue
            
            current_time = df.index[i]
            is_weekend = current_time.weekday() >= 5
            
            if is_weekend and 'BTC' not in symbol:
                continue
            
            if not (is_weekend and 'BTC' in symbol):
                session, is_obs, minutes_left = self.get_session(current_time)
                if session == "closed" or is_obs or minutes_left < 60:
                    continue
            else:
                session = "weekend"
                minutes_left = 999
            
            is_avoid, _ = self.economic_calendar.is_high_impact_time(current_time)
            if is_avoid:
                continue
            
            trend = "none"
            if trend_df is not None:
                trend_data = trend_df[trend_df['time'] <= current_time].tail(50)
                if len(trend_data) >= 20:
                    trend = self.get_trend(trend_data)
            
            analysis_df = df.iloc[i-199:i+1].copy().reset_index(drop=True)
            signal = self.detector.analyze(analysis_df)
            
            if signal.signal == Signal.NONE:
                continue
            
            if trend != "none" and signal.signal.value != trend:
                continue
            
            direction = signal.signal.value
            current_price = df.iloc[i]['close']
            ktr = self.calculate_ktr(df, i, session)
            sr_level = self.find_support_resistance(analysis_df, current_price, direction)
            
            if direction == "long":
                sl_price = sr_level - (ktr * self.ktr_sl_buffer)
            else:
                sl_price = sr_level + (ktr * self.ktr_sl_buffer)
            
            barrier = self.find_nearest_barrier(analysis_df, current_price, direction)
            rr_ok, _ = self.check_risk_reward(current_price, direction, sl_price, barrier)
            if not rr_ok:
                continue
            
            entries = self.calculate_entries(
                direction, current_price, sr_level, ktr, sl_price,
                tick_value, running_balance, self.base_risk
            )
            
            if not entries:
                continue
            
            filled_entries, exit_idx = self.simulate_trade(
                df, i, direction, entries, sl_price, tick_value
            )
            
            if filled_entries:
                total_pnl = sum(e.pnl for e in filled_entries)
                
                trade = TradeResult(
                    entry_time=df.index[i],
                    exit_time=df.index[exit_idx],
                    symbol=symbol,
                    direction=direction,
                    entries=filled_entries,
                    total_pnl_usd=total_pnl,
                )
                
                trades.append(trade)
                running_balance += total_pnl
                
                if running_balance <= 0:
                    break
                
                last_trade_idx = exit_idx
        
        if not trades:
            print("거래 없음")
            return None
        
        return self._calc_results(trades, running_balance)
    
    def _calc_results(self, trades, final_balance) -> Dict:
        wins = [t for t in trades if t.total_pnl_usd > 0]
        losses = [t for t in trades if t.total_pnl_usd < 0]
        
        total_pnl = sum(t.total_pnl_usd for t in trades)
        gross_profit = sum(t.total_pnl_usd for t in wins) if wins else 0
        gross_loss = abs(sum(t.total_pnl_usd for t in losses)) if losses else 1
        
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
        
        result = {
            'trades': len(trades),
            'wins': len(wins),
            'wr': len(wins) / len(trades) * 100,
            'pnl': total_pnl,
            'pf': gross_profit / gross_loss if gross_loss > 0 else 0,
            'max_drawdown': max_dd,
        }
        
        print(f"\n결과:")
        print(f"  {result['trades']}거래 | 승률 {result['wr']:.1f}% | ${result['pnl']:.0f} | PF {result['pf']:.2f} | MDD {result['max_drawdown']:.1f}%")
        
        return result


def run_v9():
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    symbols = ["NAS100", "XAUUSD", "BTCUSD"]
    days = 90
    
    print("="*70)
    print("v9 하이브리드 백테스트")
    print("- NAS100: H4→M15 (v7)")
    print("- XAUUSD: H2→M5 (v8)")
    print("- BTCUSD: H4→M15 (v7)")
    print("="*70)
    
    results = {}
    
    for symbol in symbols:
        mt5.symbol_select(symbol, True)
        bt = BacktesterV9()
        r = bt.run(symbol, days)
        if r:
            results[symbol] = r
    
    print("\n" + "="*70)
    print("v9 요약")
    print("="*70)
    
    total_pnl = 0
    total_trades = 0
    
    for symbol, r in results.items():
        print(f"{symbol}: {r['trades']}거래 | 승률 {r['wr']:.1f}% | ${r['pnl']:+.0f} | PF {r['pf']:.2f} | MDD {r['max_drawdown']:.1f}%")
        total_pnl += r['pnl']
        total_trades += r['trades']
    
    print("-"*70)
    print(f"총합: {total_trades}거래 | ${total_pnl:+.0f}")
    
    mt5.shutdown()


if __name__ == "__main__":
    run_v9()
