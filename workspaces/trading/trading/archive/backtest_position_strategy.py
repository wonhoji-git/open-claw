"""
포지션 전략 비교 백테스트

A: 심볼당 1개 (현재)
C: 강력 시그널 시 추가 진입
D: 강력 시그널 시 기존 청산 후 재진입
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple

# MT5 초기화
if not mt5.initialize():
    print("MT5 초기화 실패")
    exit()


@dataclass
class Position:
    """포지션"""
    entry_time: datetime
    entry_price: float
    direction: str
    lots: float
    sl_price: float
    tp_price: float
    is_strong: bool
    ktr: float


@dataclass
class TradeResult:
    """거래 결과"""
    entry_time: datetime
    exit_time: datetime
    direction: str
    entry_price: float
    exit_price: float
    pnl: float
    exit_reason: str


class PositionStrategyBacktest:
    """포지션 전략 백테스트"""
    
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
    
    def __init__(self, strategy: str = 'A'):
        """
        strategy: 'A' = 1개만, 'C' = 강력시그널 추가, 'D' = 강력시그널 교체
        """
        self.strategy = strategy
        self.positions: Dict[str, List[Position]] = {}  # 심볼별 포지션
        self.trades: List[TradeResult] = []
        self.bb_period = 20
        self.bb_std = 2.0
        self.bb2_period = 4
        self.bb2_std = 4.0
        self.data_cache = {}
    
    def load_data(self, symbol: str, tf: str, start: datetime, end: datetime) -> Optional[pd.DataFrame]:
        """데이터 로드"""
        cache_key = f"{symbol}_{tf}"
        if cache_key in self.data_cache:
            return self.data_cache[cache_key]
        
        tf_mt5 = self.TF_MAP.get(tf, mt5.TIMEFRAME_M5)
        rates = mt5.copy_rates_range(symbol, tf_mt5, start, end)
        if rates is None or len(rates) < 100:
            return None
        
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.set_index('time')
        
        self.data_cache[cache_key] = df
        return df
    
    def check_signal(self, df: pd.DataFrame, current_time: datetime) -> Optional[Dict]:
        """시그널 체크 (간단 버전: BB 터치)"""
        data = df[df.index <= current_time].tail(50)
        if len(data) < 30:
            return None
        
        close = data['close']
        high = data['high']
        low = data['low']
        open_price = data['open']
        
        # BB1 (20,2,close)
        bb1_basis = close.rolling(self.bb_period).mean()
        bb1_std = close.rolling(self.bb_period).std()
        bb1_upper = bb1_basis + self.bb_std * bb1_std
        bb1_lower = bb1_basis - self.bb_std * bb1_std
        
        # BB2 (4,4,open)
        bb2_basis = open_price.rolling(self.bb2_period).mean()
        bb2_std = open_price.rolling(self.bb2_period).std()
        bb2_upper = bb2_basis + self.bb2_std * bb2_std
        bb2_lower = bb2_basis - self.bb2_std * bb2_std
        
        # 추세
        ma20 = close.rolling(20).mean().iloc[-1]
        ma50 = close.rolling(50).mean().iloc[-1]
        current = close.iloc[-1]
        last = data.iloc[-1]
        
        trend = "none"
        if ma20 > ma50 and current > ma20:
            trend = "long"
        elif ma20 < ma50 and current < ma20:
            trend = "short"
        
        if trend == "none":
            return None
        
        # BB 터치 체크
        direction = None
        is_strong = False
        touch_level = 0
        
        if trend == "long":
            bb1_touch = last['low'] <= bb1_lower.iloc[-1] * 1.002
            bb2_touch = last['open'] <= bb2_lower.iloc[-1] * 1.002
            
            if bb1_touch and bb2_touch:
                direction = "long"
                is_strong = True
                touch_level = bb1_lower.iloc[-1]
            elif bb1_touch:
                direction = "long"
                is_strong = False
                touch_level = bb1_lower.iloc[-1]
        
        elif trend == "short":
            bb1_touch = last['high'] >= bb1_upper.iloc[-1] * 0.998
            bb2_touch = last['open'] >= bb2_upper.iloc[-1] * 0.998
            
            if bb1_touch and bb2_touch:
                direction = "short"
                is_strong = True
                touch_level = bb1_upper.iloc[-1]
            elif bb1_touch:
                direction = "short"
                is_strong = False
                touch_level = bb1_upper.iloc[-1]
        
        if direction is None:
            return None
        
        # KTR 계산
        ranges = data['high'] - data['low']
        ktr = ranges.tail(20).mean()
        
        # TP/SL
        if direction == "long":
            sl_price = touch_level - ktr
            tp_price = bb1_upper.iloc[-1]
        else:
            sl_price = touch_level + ktr
            tp_price = bb1_lower.iloc[-1]
        
        return {
            'direction': direction,
            'is_strong': is_strong,
            'entry_price': current,
            'sl_price': sl_price,
            'tp_price': tp_price,
            'ktr': ktr,
        }
    
    def should_enter(self, symbol: str, signal: Dict) -> Tuple[bool, str]:
        """진입 여부 판단"""
        existing = self.positions.get(symbol, [])
        
        if not existing:
            return True, "new"
        
        # 이미 포지션 있음
        if self.strategy == 'A':
            return False, "skip"
        
        elif self.strategy == 'C':
            # C: 강력 시그널만 추가
            if signal['is_strong']:
                # 같은 방향일 때만 추가
                if existing[-1].direction == signal['direction']:
                    return True, "add"
            return False, "skip"
        
        elif self.strategy == 'D':
            # D: 강력 시그널 시 기존 청산 후 재진입
            if signal['is_strong']:
                return True, "replace"
            return False, "skip"
        
        return False, "skip"
    
    def close_all_positions(self, symbol: str, exit_price: float, exit_time: datetime, reason: str):
        """해당 심볼의 모든 포지션 청산"""
        positions = self.positions.get(symbol, [])
        tick_value = self.TICK_VALUES.get(symbol, 1.0)
        
        for pos in positions:
            if pos.direction == "long":
                pnl = (exit_price - pos.entry_price) * pos.lots * tick_value
            else:
                pnl = (pos.entry_price - exit_price) * pos.lots * tick_value
            
            self.trades.append(TradeResult(
                entry_time=pos.entry_time,
                exit_time=exit_time,
                direction=pos.direction,
                entry_price=pos.entry_price,
                exit_price=exit_price,
                pnl=pnl,
                exit_reason=reason
            ))
        
        self.positions[symbol] = []
    
    def check_positions(self, symbol: str, df: pd.DataFrame, current_time: datetime):
        """포지션 체크 (TP/SL)"""
        positions = self.positions.get(symbol, [])
        if not positions:
            return
        
        data = df[df.index <= current_time].tail(1)
        if len(data) == 0:
            return
        
        current_high = data['high'].iloc[-1]
        current_low = data['low'].iloc[-1]
        current_close = data['close'].iloc[-1]
        
        tick_value = self.TICK_VALUES.get(symbol, 1.0)
        remaining = []
        
        for pos in positions:
            closed = False
            
            if pos.direction == "long":
                if current_low <= pos.sl_price:
                    # 손절
                    pnl = (pos.sl_price - pos.entry_price) * pos.lots * tick_value
                    self.trades.append(TradeResult(
                        entry_time=pos.entry_time, exit_time=current_time,
                        direction=pos.direction, entry_price=pos.entry_price,
                        exit_price=pos.sl_price, pnl=pnl, exit_reason="sl"
                    ))
                    closed = True
                elif current_high >= pos.tp_price:
                    # 익절
                    pnl = (pos.tp_price - pos.entry_price) * pos.lots * tick_value
                    self.trades.append(TradeResult(
                        entry_time=pos.entry_time, exit_time=current_time,
                        direction=pos.direction, entry_price=pos.entry_price,
                        exit_price=pos.tp_price, pnl=pnl, exit_reason="tp"
                    ))
                    closed = True
            else:  # short
                if current_high >= pos.sl_price:
                    pnl = (pos.entry_price - pos.sl_price) * pos.lots * tick_value
                    self.trades.append(TradeResult(
                        entry_time=pos.entry_time, exit_time=current_time,
                        direction=pos.direction, entry_price=pos.entry_price,
                        exit_price=pos.sl_price, pnl=pnl, exit_reason="sl"
                    ))
                    closed = True
                elif current_low <= pos.tp_price:
                    pnl = (pos.entry_price - pos.tp_price) * pos.lots * tick_value
                    self.trades.append(TradeResult(
                        entry_time=pos.entry_time, exit_time=current_time,
                        direction=pos.direction, entry_price=pos.entry_price,
                        exit_price=pos.tp_price, pnl=pnl, exit_reason="tp"
                    ))
                    closed = True
            
            if not closed:
                remaining.append(pos)
        
        self.positions[symbol] = remaining
    
    def run(self, symbols: List[str], days: int = 60):
        """백테스트 실행"""
        end = datetime.now()
        start = end - timedelta(days=days)
        
        all_trades = []
        
        for symbol in symbols:
            self.positions = {}
            self.trades = []
            self.data_cache = {}
            
            # M15 데이터 로드
            df = self.load_data(symbol, 'M15', start, end)
            if df is None:
                continue
            
            tick_value = self.TICK_VALUES.get(symbol, 1.0)
            
            # 시간 순회
            times = df.index[100:]
            
            for current_time in times:
                # 포지션 체크
                self.check_positions(symbol, df, current_time)
                
                # 시그널 체크
                signal = self.check_signal(df, current_time)
                if signal is None:
                    continue
                
                # 진입 여부 판단
                should_enter, action = self.should_enter(symbol, signal)
                
                if not should_enter:
                    continue
                
                # D 전략: 기존 청산
                if action == "replace":
                    self.close_all_positions(symbol, signal['entry_price'], current_time, "replace")
                
                # 진입
                lots = 0.1  # 고정 랏
                pos = Position(
                    entry_time=current_time,
                    entry_price=signal['entry_price'],
                    direction=signal['direction'],
                    lots=lots,
                    sl_price=signal['sl_price'],
                    tp_price=signal['tp_price'],
                    is_strong=signal['is_strong'],
                    ktr=signal['ktr']
                )
                
                if symbol not in self.positions:
                    self.positions[symbol] = []
                self.positions[symbol].append(pos)
            
            # 남은 포지션 청산
            if symbol in self.positions and self.positions[symbol]:
                last_price = df['close'].iloc[-1]
                self.close_all_positions(symbol, last_price, df.index[-1], "end")
            
            all_trades.extend(self.trades)
        
        return all_trades


def main():
    symbols = ['NAS100', 'BTCUSD', 'XAUUSD', 'EURUSD']
    days = 60
    
    print("=" * 70)
    print("포지션 전략 비교 백테스트")
    print("=" * 70)
    
    results = {}
    
    for strategy in ['A', 'C', 'D']:
        bt = PositionStrategyBacktest(strategy=strategy)
        trades = bt.run(symbols, days)
        
        if not trades:
            continue
        
        total_pnl = sum(t.pnl for t in trades)
        wins = [t for t in trades if t.pnl > 0]
        losses = [t for t in trades if t.pnl <= 0]
        win_rate = len(wins) / len(trades) * 100 if trades else 0
        
        results[strategy] = {
            'trades': len(trades),
            'wins': len(wins),
            'losses': len(losses),
            'win_rate': win_rate,
            'total_pnl': total_pnl,
        }
        
        strategy_names = {'A': '1개만', 'C': '강력추가', 'D': '강력교체'}
        print(f"\n전략 {strategy} ({strategy_names[strategy]}):")
        print(f"  거래: {len(trades)}건 | 승률: {win_rate:.1f}% | PnL: ${total_pnl:.0f}")
        
        # 청산 사유별
        by_reason = {}
        for t in trades:
            if t.exit_reason not in by_reason:
                by_reason[t.exit_reason] = {'count': 0, 'pnl': 0}
            by_reason[t.exit_reason]['count'] += 1
            by_reason[t.exit_reason]['pnl'] += t.pnl
        
        for reason, data in by_reason.items():
            print(f"    {reason}: {data['count']}건 | ${data['pnl']:.0f}")
    
    print("\n" + "=" * 70)
    print("비교 요약")
    print("=" * 70)
    print(f"{'전략':<15} {'거래':<10} {'승률':<10} {'PnL':<15}")
    print("-" * 50)
    
    strategy_names = {'A': '1개만 (현재)', 'C': '강력추가', 'D': '강력교체'}
    for strategy, data in results.items():
        print(f"{strategy_names[strategy]:<15} {data['trades']:<10} {data['win_rate']:.1f}%{'':<5} ${data['total_pnl']:.0f}")
    
    # 최고 전략
    if results:
        best = max(results.items(), key=lambda x: x[1]['total_pnl'])
        print(f"\n🏆 최고 전략: {strategy_names[best[0]]} (${best[1]['total_pnl']:.0f})")


if __name__ == "__main__":
    main()
