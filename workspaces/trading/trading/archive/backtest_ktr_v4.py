"""
KTR 구간 매매 v4 - 부분 익절 + 트레일링 스탑

진입: 지지/저항 기반 N구간 분할 진입
익절:
  - 1구간: BB 터치시 익절 (빠른 수익)
  - 2구간: MA120 터치시 익절 (중간)
  - 3구간+: 트레일링 - 50% 이익 지점을 SL로 올리며 홀딩

손절: 지지/저항 - 1 KTR 이탈
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from typing import List, Optional

import sys
sys.path.append('src')
from strategy.detector import KimJikseonDetector, Signal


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
class KTRTrade:
    entry_time: datetime
    exit_time: datetime
    direction: str
    sr_level: float
    entries: List[EntryLevel]
    ktr: float
    total_pnl_usd: float
    total_pnl_percent: float
    partial_exits: List[str]  # 각 구간 익절 이유


class KTRBacktesterV4:
    """부분 익절 + 트레일링 스탑"""
    
    TICK_VALUES = {
        'NAS100': 1.0,
        'XAUUSD': 100.0,
        'BTCUSD': 1.0,
    }
    
    def __init__(
        self,
        account_balance: float = 10000,
        max_risk_percent: float = 7.0,
        ktr_sl_buffer: float = 1.0,
        ma_long: int = 120,
        bb_period: int = 20,
        bb_std: float = 2.0,
        trailing_lock_percent: float = 50.0,  # 50% 이익시 SL 이동
        min_score: int = 4
    ):
        self.account_balance = account_balance
        self.max_risk_percent = max_risk_percent
        self.ktr_sl_buffer = ktr_sl_buffer
        self.ma_long = ma_long
        self.bb_period = bb_period
        self.bb_std = bb_std
        self.trailing_lock_percent = trailing_lock_percent
        
        self.detector = KimJikseonDetector(min_checks=min_score)
    
    def get_tick_value(self, symbol: str) -> float:
        for key, val in self.TICK_VALUES.items():
            if key in symbol.upper():
                return val
        return 1.0
    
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
    
    def calculate_entries(self, direction, current_price, sr_level, ktr, tick_value, account_balance):
        if direction == "long":
            sl_price = sr_level - (ktr * self.ktr_sl_buffer)
        else:
            sl_price = sr_level + (ktr * self.ktr_sl_buffer)
        
        total_risk = account_balance * (self.max_risk_percent / 100)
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
            
            entries.append(EntryLevel(
                level=i + 1,
                price=entry_price,
                lots=lots
            ))
        
        return entries, sl_price, len(entries)
    
    def simulate_trade(self, df, signal_idx, direction, entries, sl_price, sr_level, ktr, tick_value):
        """부분 익절 + 트레일링 시뮬레이션"""
        
        filled_entries = []
        trailing_sl = {}  # 구간별 트레일링 SL
        
        for i in range(signal_idx, min(signal_idx + 500, len(df))):
            candle = df.iloc[i]
            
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
            
            # 각 구간별 익절/손절 체크
            for entry in filled_entries:
                if entry.closed:
                    continue
                
                current_price = candle['close']
                
                # 현재 수익률 계산
                if direction == "long":
                    current_pnl_pct = ((current_price - entry.price) / entry.price) * 100
                else:
                    current_pnl_pct = ((entry.price - current_price) / entry.price) * 100
                
                # 트레일링 SL 업데이트 (50% 이익 지점)
                if current_pnl_pct > 0:
                    lock_price_move = (current_price - entry.price) * (self.trailing_lock_percent / 100)
                    if direction == "long":
                        new_trailing_sl = entry.price + lock_price_move
                        if new_trailing_sl > trailing_sl.get(entry.level, sl_price):
                            trailing_sl[entry.level] = new_trailing_sl
                    else:
                        new_trailing_sl = entry.price - abs(lock_price_move)
                        if new_trailing_sl < trailing_sl.get(entry.level, sl_price):
                            trailing_sl[entry.level] = new_trailing_sl
                
                # 구간별 익절 전략
                if entry.level == 1:
                    # 1구간: BB 터치시 익절
                    if direction == "long" and candle['high'] >= bb_upper:
                        self._close_entry(entry, bb_upper, 'bb', direction, tick_value)
                    elif direction == "short" and candle['low'] <= bb_lower:
                        self._close_entry(entry, bb_lower, 'bb', direction, tick_value)
                
                elif entry.level == 2:
                    # 2구간: MA120 터치시 익절 (없으면 BB)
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
                    # 3구간+: 트레일링 스탑으로 홀딩 (추세 따라감)
                    entry_trailing_sl = trailing_sl.get(entry.level, sl_price)
                    
                    if direction == "long":
                        if candle['low'] <= entry_trailing_sl:
                            close_price = max(entry_trailing_sl, candle['low'])
                            reason = 'trailing' if entry_trailing_sl > sl_price else 'sl'
                            self._close_entry(entry, close_price, reason, direction, tick_value)
                    else:
                        if candle['high'] >= entry_trailing_sl:
                            close_price = min(entry_trailing_sl, candle['high'])
                            reason = 'trailing' if entry_trailing_sl < sl_price else 'sl'
                            self._close_entry(entry, close_price, reason, direction, tick_value)
                
                # 모든 구간 공통: 원래 손절
                if not entry.closed:
                    if direction == "long" and candle['low'] <= sl_price:
                        self._close_entry(entry, sl_price, 'sl', direction, tick_value)
                    elif direction == "short" and candle['high'] >= sl_price:
                        self._close_entry(entry, sl_price, 'sl', direction, tick_value)
            
            # 모든 포지션 청산 완료 체크
            if filled_entries and all(e.closed for e in filled_entries):
                return self._create_trade(df, signal_idx, i, direction, filled_entries, sr_level, ktr)
        
        # 타임아웃 - 남은 포지션 청산
        if filled_entries:
            exit_price = df.iloc[min(signal_idx + 499, len(df) - 1)]['close']
            for entry in filled_entries:
                if not entry.closed:
                    self._close_entry(entry, exit_price, 'timeout', direction, tick_value)
            
            return self._create_trade(
                df, signal_idx, min(signal_idx + 499, len(df) - 1),
                direction, filled_entries, sr_level, ktr
            )
        
        return None
    
    def _close_entry(self, entry, close_price, reason, direction, tick_value):
        entry.closed = True
        entry.close_price = close_price
        entry.close_reason = reason
        
        if direction == "long":
            entry.pnl = (close_price - entry.price) * entry.lots * tick_value
        else:
            entry.pnl = (entry.price - close_price) * entry.lots * tick_value
    
    def _create_trade(self, df, entry_idx, exit_idx, direction, entries, sr_level, ktr):
        total_pnl = sum(e.pnl for e in entries)
        partial_exits = [f"L{e.level}:{e.close_reason}" for e in entries]
        
        return KTRTrade(
            entry_time=df.index[entry_idx],
            exit_time=df.index[exit_idx],
            direction=direction,
            sr_level=sr_level,
            entries=entries,
            ktr=ktr,
            total_pnl_usd=total_pnl,
            total_pnl_percent=(total_pnl / self.account_balance) * 100,
            partial_exits=partial_exits
        )
    
    def run(self, symbol, timeframe, start, end, lookback=200):
        print(f"\n{'='*60}")
        print(f"김직선 KTR v4 (부분익절+트레일링): {symbol}")
        print(f"기간: {start.date()} ~ {end.date()}")
        print(f"익절 전략:")
        print(f"  1구간: BB 터치")
        print(f"  2구간: MA{self.ma_long} 터치")
        print(f"  3구간+: 트레일링 ({self.trailing_lock_percent}% 이익 잠금)")
        print(f"{'='*60}")
        
        rates = mt5.copy_rates_range(symbol, timeframe, start, end)
        if rates is None or len(rates) < lookback:
            print("데이터 부족")
            return None
        
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.rename(columns={'tick_volume': 'volume'})
        df = df.set_index('time')
        
        tick_value = self.get_tick_value(symbol)
        
        trades = []
        running_balance = self.account_balance
        last_trade_idx = -100
        
        for i in range(lookback, len(df)):
            if i - last_trade_idx < 100:
                continue
            
            analysis_df = df.iloc[i-lookback:i+1].copy().reset_index(drop=True)
            signal = self.detector.analyze(analysis_df)
            
            if signal.signal == Signal.NONE:
                continue
            
            current_price = df.iloc[i]['close']
            direction = signal.signal.value
            ktr = self.calculate_ktr(analysis_df)
            sr_level = self.find_support_resistance(analysis_df, current_price, direction)
            
            entries, sl_price, num_levels = self.calculate_entries(
                direction, current_price, sr_level, ktr, tick_value, running_balance
            )
            
            if not entries:
                continue
            
            trade = self.simulate_trade(
                df, i, direction, entries, sl_price, sr_level, ktr, tick_value
            )
            
            if trade:
                trades.append(trade)
                running_balance += trade.total_pnl_usd
                
                if running_balance <= 0:
                    print("계좌 파산!")
                    break
                
                last_trade_idx = i
        
        if not trades:
            print("거래 없음")
            return None
        
        result = self._calculate_result(trades, running_balance)
        self._print_result(result)
        
        return result
    
    def _calculate_result(self, trades, final_balance):
        wins = [t for t in trades if t.total_pnl_usd > 0]
        losses = [t for t in trades if t.total_pnl_usd < 0]
        
        total_pnl = sum(t.total_pnl_usd for t in trades)
        gross_profit = sum(t.total_pnl_usd for t in wins) if wins else 0
        gross_loss = abs(sum(t.total_pnl_usd for t in losses)) if losses else 1
        
        # 익절 타입별 카운트
        exit_counts = {'bb': 0, 'ma120': 0, 'trailing': 0, 'sl': 0, 'timeout': 0}
        for t in trades:
            for exit_info in t.partial_exits:
                reason = exit_info.split(':')[1]
                if reason in exit_counts:
                    exit_counts[reason] += 1
        
        # 최대 낙폭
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
        
        return {
            'total_trades': len(trades),
            'winning': len(wins),
            'losing': len(losses),
            'win_rate': len(wins) / len(trades) * 100,
            'exit_counts': exit_counts,
            'total_pnl_usd': total_pnl,
            'total_pnl_pct': (total_pnl / self.account_balance) * 100,
            'max_drawdown': max_dd,
            'profit_factor': gross_profit / gross_loss if gross_loss > 0 else 0,
            'final_balance': final_balance,
            'trades': trades
        }
    
    def _print_result(self, result):
        print(f"\n{'='*60}")
        print("결과")
        print(f"{'='*60}")
        print(f"총 거래: {result['total_trades']}")
        print(f"승리: {result['winning']} | 패배: {result['losing']}")
        print(f"승률: {result['win_rate']:.1f}%")
        
        ec = result['exit_counts']
        print(f"익절 분포: BB {ec['bb']} | MA {ec['ma120']} | Trailing {ec['trailing']} | SL {ec['sl']}")
        
        print(f"총 손익: ${result['total_pnl_usd']:.2f} ({result['total_pnl_pct']:.1f}%)")
        print(f"최대 낙폭: {result['max_drawdown']:.1f}%")
        print(f"Profit Factor: {result['profit_factor']:.2f}")
        print(f"최종 잔고: ${result['final_balance']:.2f}")
        
        print(f"\n최근 10개 거래:")
        for t in result['trades'][-10:]:
            icon = "✅" if t.total_pnl_usd > 0 else "❌"
            exits = " ".join(t.partial_exits)
            print(f"  {icon} {t.entry_time.strftime('%m/%d %H:%M')} "
                  f"{t.direction.upper()} ${t.total_pnl_usd:+.2f} [{exits}]")


def main():
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    print("="*60)
    print("김직선 KTR v4 - 부분 익절 + 트레일링")
    print("="*60)
    
    backtester = KTRBacktesterV4(
        account_balance=10000,
        max_risk_percent=7.0,
        ktr_sl_buffer=1.0,
        ma_long=120,
        bb_period=20,
        bb_std=2.0,
        trailing_lock_percent=50.0,  # 50% 이익시 SL 이동
        min_score=4
    )
    
    end = datetime.now()
    start = end - timedelta(days=60)
    
    symbols = ["NAS100", "XAUUSD", "BTCUSD"]
    
    all_results = []
    for symbol in symbols:
        mt5.symbol_select(symbol, True)
        result = backtester.run(symbol, mt5.TIMEFRAME_M5, start, end)
        if result:
            all_results.append(result)
    
    if all_results:
        print(f"\n{'='*60}")
        print("종합")
        print(f"{'='*60}")
        total_pnl = sum(r['total_pnl_usd'] for r in all_results)
        avg_wr = sum(r['win_rate'] for r in all_results) / len(all_results)
        print(f"총 손익: ${total_pnl:.2f}")
        print(f"평균 승률: {avg_wr:.1f}%")
    
    mt5.shutdown()


if __name__ == "__main__":
    main()
