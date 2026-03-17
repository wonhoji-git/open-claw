"""
랏수 배분 방식 비교 백테스트

A: 동일손실 + 손익비 포함 (현재)
B: 동일손실 + 손익비 제거
C: 차등손실 + 손익비 포함 (이전)
D: 차등손실 + 손익비 제거
"""

import sys
sys.path.append('src')

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict

from strategy.detector import KimJikseonDetector
from data.economic_calendar import EconomicCalendar


@dataclass
class EntryLevel:
    level: int
    price: float
    lots: float
    filled: bool = False
    closed: bool = False
    pnl: float = 0
    exit_price: float = 0
    exit_reason: str = ""


@dataclass
class Trade:
    symbol: str
    direction: str
    entry_time: datetime
    exit_time: datetime
    entries: List[EntryLevel]
    sl_price: float
    pnl: float
    exit_reason: str
    tf_combo: str
    entry_reason: str


class CompareBacktest:
    """비교 백테스트"""
    
    TF_MAP = {
        'M1': mt5.TIMEFRAME_M1, 'M5': mt5.TIMEFRAME_M5,
        'M15': mt5.TIMEFRAME_M15, 'M30': mt5.TIMEFRAME_M30,
        'H1': mt5.TIMEFRAME_H1, 'H2': mt5.TIMEFRAME_H2,
        'H4': mt5.TIMEFRAME_H4, 'D1': mt5.TIMEFRAME_D1,
    }
    
    TICK_VALUES = {
        'NAS100': 1.0, 'BTCUSD': 1.0, 'XAUUSD': 100.0,
        'EURUSD': 100000.0, 'USOUSD': 100.0,
    }
    
    TF_COMBINATIONS = [
        ('H4', 'M15'), ('H4', 'M5'),
        ('H2', 'M15'), ('H2', 'M5'),
        ('H1', 'M15'), ('H1', 'M5'),
        ('M15', 'M5'),
    ]
    
    def __init__(self, 
                 lots_mode: str = 'equal_loss',  # 'equal_loss' or 'equal_lots'
                 use_rr_filter: bool = True,
                 account_balance: float = 10000,
                 risk_percent: float = 7.0):
        """
        lots_mode: 'equal_loss' = 동일손실, 'equal_lots' = 차등손실(균등랏)
        use_rr_filter: True = 손익비 체크, False = 손익비 제거
        """
        self.lots_mode = lots_mode
        self.use_rr_filter = use_rr_filter
        self.account_balance = account_balance
        self.risk_percent = risk_percent
        
        self.detector = KimJikseonDetector(min_checks=4)
        self.data_cache = {}
        self.bb_period = 20
        self.bb_std = 2.0
    
    def load_data(self, symbol: str, tf: str, start: datetime, end: datetime) -> Optional[pd.DataFrame]:
        cache_key = f"{symbol}_{tf}"
        if cache_key in self.data_cache:
            df = self.data_cache[cache_key]
            return df[(df.index >= start) & (df.index <= end)]
        
        tf_mt5 = self.TF_MAP.get(tf, mt5.TIMEFRAME_M5)
        rates = mt5.copy_rates_range(symbol, tf_mt5, start, end)
        if rates is None or len(rates) < 100:
            return None
        
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.set_index('time')
        self.data_cache[cache_key] = df
        return df
    
    def calculate_ktr(self, df: pd.DataFrame, current_time: datetime) -> Tuple[float, float]:
        """KTR 계산 (현재, 장기평균)"""
        data = df[df.index <= current_time]
        if len(data) < 20:
            ktr = (data['high'] - data['low']).mean() if len(data) > 0 else 30
            return ktr, ktr
        
        ranges = data['high'] - data['low']
        ktr_20 = ranges.tail(20).mean()
        ktr_50 = ranges.tail(50).mean() if len(data) >= 50 else ktr_20
        
        return ktr_20, ktr_50
    
    def check_entry(self, df: pd.DataFrame, current_time: datetime, direction: str) -> Optional[Tuple]:
        """진입 체크 (BB 터치)"""
        data = df[df.index <= current_time].tail(30)
        if len(data) < 25:
            return None
        
        close = data['close']
        current = data.iloc[-1]
        
        # BB1 (20,2,close)
        bb_basis = close.rolling(self.bb_period).mean()
        bb_std = close.rolling(self.bb_period).std()
        bb_upper = bb_basis + self.bb_std * bb_std
        bb_lower = bb_basis - self.bb_std * bb_std
        
        # BB2 (4,4,open)
        bb2_basis = data['open'].rolling(4).mean()
        bb2_std = data['open'].rolling(4).std()
        bb2_upper = bb2_basis + 4 * bb2_std
        bb2_lower = bb2_basis - 4 * bb2_std
        
        if direction == "long":
            bb1_touch = current['low'] <= bb_lower.iloc[-1] * 1.002
            bb2_touch = current['open'] <= bb2_lower.iloc[-1] * 1.002
            
            if bb1_touch and bb2_touch:
                return ("BB더블", bb2_lower.iloc[-1], True)
            elif bb1_touch:
                return ("BB1하단", bb_lower.iloc[-1], False)
        else:
            bb1_touch = current['high'] >= bb_upper.iloc[-1] * 0.998
            bb2_touch = current['open'] >= bb2_upper.iloc[-1] * 0.998
            
            if bb1_touch and bb2_touch:
                return ("BB더블", bb2_upper.iloc[-1], True)
            elif bb1_touch:
                return ("BB1상단", bb_upper.iloc[-1], False)
        
        return None
    
    def calculate_entries(self, direction: str, current_price: float, 
                         ktr: float, num_levels: int, tick_value: float) -> List[EntryLevel]:
        """분할 진입 계산"""
        total_risk = self.account_balance * (self.risk_percent / 100)
        
        entries = []
        
        if self.lots_mode == 'equal_loss':
            # 동일손실: 각 레벨 같은 금액 손실
            risk_per_level = total_risk / num_levels
            
            for i in range(num_levels):
                if direction == "long":
                    entry_price = current_price - (i * ktr)
                else:
                    entry_price = current_price + (i * ktr)
                
                # SL 거리 = (num_levels - i) * KTR
                level_sl_distance = (num_levels - i) * ktr
                
                if level_sl_distance * tick_value > 0:
                    lots = risk_per_level / (level_sl_distance * tick_value)
                else:
                    lots = 0.01
                
                lots = max(0.01, min(round(lots, 2), 10.0))
                entries.append(EntryLevel(level=i+1, price=entry_price, lots=lots))
        
        else:  # equal_lots (차등손실)
            # 균등랏: 모든 레벨 같은 랏수
            sl_distance = num_levels * ktr
            total_lots = total_risk / (sl_distance * tick_value)
            lots_per_level = max(0.01, round(total_lots / num_levels, 2))
            
            for i in range(num_levels):
                if direction == "long":
                    entry_price = current_price - (i * ktr)
                else:
                    entry_price = current_price + (i * ktr)
                
                entries.append(EntryLevel(level=i+1, price=entry_price, lots=lots_per_level))
        
        return entries
    
    def simulate_trade(self, df: pd.DataFrame, signal_time: datetime, 
                      direction: str, entries: List[EntryLevel], 
                      sl_price: float, tick_value: float) -> Tuple[List[EntryLevel], datetime, str]:
        """거래 시뮬레이션"""
        future_data = df[df.index > signal_time].head(500)
        
        filled = []
        trailing_sl = sl_price
        
        # L1 즉시 체결
        entries[0].filled = True
        filled.append(entries[0])
        
        for idx, candle in future_data.iterrows():
            # L2+ 체결 체크
            for entry in entries[1:]:
                if not entry.filled:
                    if direction == "long" and candle['low'] <= entry.price:
                        entry.filled = True
                        filled.append(entry)
                    elif direction == "short" and candle['high'] >= entry.price:
                        entry.filled = True
                        filled.append(entry)
            
            # BB 계산
            data = df[df.index <= idx].tail(30)
            close = data['close']
            bb_basis = close.rolling(self.bb_period).mean().iloc[-1]
            bb_std_val = close.rolling(self.bb_period).std().iloc[-1]
            bb_upper = bb_basis + self.bb_std * bb_std_val
            bb_lower = bb_basis - self.bb_std * bb_std_val
            
            # 익절/손절 체크
            for entry in filled:
                if entry.closed:
                    continue
                
                # L1: BB 익절
                if entry.level == 1:
                    if direction == "long" and candle['high'] >= bb_upper:
                        entry.closed = True
                        entry.exit_price = bb_upper
                        entry.exit_reason = 'bb_tp'
                        entry.pnl = (bb_upper - entry.price) * entry.lots * tick_value
                    elif direction == "short" and candle['low'] <= bb_lower:
                        entry.closed = True
                        entry.exit_price = bb_lower
                        entry.exit_reason = 'bb_tp'
                        entry.pnl = (entry.price - bb_lower) * entry.lots * tick_value
                
                # 손절
                if not entry.closed:
                    if direction == "long" and candle['low'] <= sl_price:
                        entry.closed = True
                        entry.exit_price = sl_price
                        entry.exit_reason = 'sl'
                        entry.pnl = (sl_price - entry.price) * entry.lots * tick_value
                    elif direction == "short" and candle['high'] >= sl_price:
                        entry.closed = True
                        entry.exit_price = sl_price
                        entry.exit_reason = 'sl'
                        entry.pnl = (entry.price - sl_price) * entry.lots * tick_value
            
            # 모든 체결된 포지션 청산됨
            if filled and all(e.closed for e in filled):
                return filled, idx, 'closed'
        
        # 타임아웃
        if filled:
            last_price = future_data['close'].iloc[-1] if len(future_data) > 0 else entries[0].price
            for entry in filled:
                if not entry.closed:
                    entry.closed = True
                    entry.exit_price = last_price
                    entry.exit_reason = 'timeout'
                    if direction == "long":
                        entry.pnl = (last_price - entry.price) * entry.lots * tick_value
                    else:
                        entry.pnl = (entry.price - last_price) * entry.lots * tick_value
        
        return filled, future_data.index[-1] if len(future_data) > 0 else signal_time, 'timeout'
    
    def run(self, symbols: List[str], days: int = 60) -> Dict:
        """백테스트 실행"""
        end = datetime.now()
        start = end - timedelta(days=days)
        
        all_trades = []
        
        for symbol in symbols:
            tick_value = self.TICK_VALUES.get(symbol, 1.0)
            
            for big_tf, small_tf in self.TF_COMBINATIONS:
                big_df = self.load_data(symbol, big_tf, start - timedelta(days=30), end)
                small_df = self.load_data(symbol, small_tf, start - timedelta(days=30), end)
                
                if big_df is None or small_df is None:
                    continue
                
                # 시그널 스캔
                for current_time in big_df.index[100:]:
                    if current_time < start:
                        continue
                    
                    # 큰TF 추세 체크
                    big_data = big_df[big_df.index <= current_time].tail(50)
                    if len(big_data) < 30:
                        continue
                    
                    close = big_data['close']
                    ma20 = close.rolling(20).mean().iloc[-1]
                    ma50 = close.rolling(50).mean().iloc[-1]
                    current_price = close.iloc[-1]
                    
                    direction = None
                    if ma20 > ma50 and current_price > ma20:
                        direction = "long"
                    elif ma20 < ma50 and current_price < ma20:
                        direction = "short"
                    
                    if direction is None:
                        continue
                    
                    # 작은TF 진입 체크
                    entry_check = self.check_entry(small_df, current_time, direction)
                    if entry_check is None:
                        continue
                    
                    entry_reason, touch_level, is_strong = entry_check
                    
                    # KTR 계산
                    ktr, ktr_long = self.calculate_ktr(big_df, current_time)
                    
                    # 레벨 수 결정
                    num_levels = 5 if ktr > ktr_long else 3
                    
                    # SL/TP 계산
                    if direction == "long":
                        sl_price = touch_level - ktr
                        tp_price = big_data['close'].rolling(20).mean().iloc[-1] + 2 * big_data['close'].rolling(20).std().iloc[-1]
                    else:
                        sl_price = touch_level + ktr
                        tp_price = big_data['close'].rolling(20).mean().iloc[-1] - 2 * big_data['close'].rolling(20).std().iloc[-1]
                    
                    # 손익비 체크
                    if self.use_rr_filter:
                        risk = abs(current_price - sl_price)
                        reward = abs(tp_price - current_price)
                        if risk <= 0 or reward / risk < 0.5:
                            continue
                    
                    # 진입
                    entries = self.calculate_entries(direction, current_price, ktr, num_levels, tick_value)
                    if not entries:
                        continue
                    
                    # 시뮬레이션
                    filled, exit_time, exit_reason = self.simulate_trade(
                        small_df, current_time, direction, entries, sl_price, tick_value
                    )
                    
                    if filled:
                        total_pnl = sum(e.pnl for e in filled)
                        all_trades.append(Trade(
                            symbol=symbol,
                            direction=direction,
                            entry_time=current_time,
                            exit_time=exit_time,
                            entries=filled,
                            sl_price=sl_price,
                            pnl=total_pnl,
                            exit_reason=exit_reason,
                            tf_combo=f"{big_tf}+{small_tf}",
                            entry_reason=entry_reason
                        ))
        
        # 결과 계산
        total_pnl = sum(t.pnl for t in all_trades)
        wins = [t for t in all_trades if t.pnl > 0]
        win_rate = len(wins) / len(all_trades) * 100 if all_trades else 0
        
        return {
            'trades': len(all_trades),
            'wins': len(wins),
            'win_rate': win_rate,
            'total_pnl': total_pnl,
            'mode': self.lots_mode,
            'rr_filter': self.use_rr_filter,
        }


def main():
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    symbols = ['NAS100', 'BTCUSD', 'XAUUSD', 'EURUSD']
    days = 60
    
    print("=" * 70)
    print("랏수 배분 + 손익비 비교 백테스트")
    print("=" * 70)
    
    configs = [
        ('A', 'equal_loss', True,  '동일손실 + 손익비O'),
        ('B', 'equal_loss', False, '동일손실 + 손익비X'),
        ('C', 'equal_lots', True,  '차등손실 + 손익비O'),
        ('D', 'equal_lots', False, '차등손실 + 손익비X'),
    ]
    
    results = []
    
    for code, lots_mode, use_rr, name in configs:
        print(f"\n{code}: {name}...")
        bt = CompareBacktest(lots_mode=lots_mode, use_rr_filter=use_rr)
        result = bt.run(symbols, days)
        result['code'] = code
        result['name'] = name
        results.append(result)
        print(f"   {result['trades']}거래 | {result['win_rate']:.1f}% | ${result['total_pnl']:.0f}")
    
    print("\n" + "=" * 70)
    print("비교 결과")
    print("=" * 70)
    print(f"{'코드':<5} {'방식':<20} {'거래':<8} {'승률':<8} {'PnL':<12}")
    print("-" * 60)
    
    for r in results:
        print(f"{r['code']:<5} {r['name']:<20} {r['trades']:<8} {r['win_rate']:.1f}%{'':<3} ${r['total_pnl']:.0f}")
    
    # 최고 전략
    best = max(results, key=lambda x: x['total_pnl'])
    print(f"\n🏆 최고: {best['code']} {best['name']} (${best['total_pnl']:.0f})")
    
    mt5.shutdown()


if __name__ == "__main__":
    main()
