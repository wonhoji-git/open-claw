"""
KTR 구간 매매 백테스트 v3 - 김직선 원본 로직

진입 로직:
1. 이전 지지/저항 찾기
2. 손절가 = 지지/저항 - 1 KTR
3. 현재가 → 손절가 거리로 몇 구간 들어갈지 계산
4. 최대 손실 7% 이내로 포지션 사이징

익절 로직:
- 장기 이평선 (120) 터치
- 또는 볼린저밴드 상단/하단 터치
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from dataclasses import dataclass
from typing import List, Optional, Tuple

import sys
sys.path.append('src')
from strategy.detector import KimJikseonDetector, Signal


@dataclass
class EntryLevel:
    level: int
    price: float
    lots: float
    filled: bool = False


@dataclass
class KTRTrade:
    entry_time: datetime
    exit_time: datetime
    direction: str
    sr_level: float          # 기준 지지/저항
    entries: List[EntryLevel]
    avg_entry: float
    exit_price: float
    sl_price: float
    tp_target: str           # 'ma120', 'bb_upper', 'bb_lower'
    ktr: float
    total_lots: float
    num_levels: int
    filled_levels: int
    pnl_usd: float
    pnl_percent: float
    exit_reason: str


class KTRBacktesterV3:
    """김직선 KTR 구간 매매 백테스터"""
    
    TICK_VALUES = {
        'NAS100': 1.0,
        'XAUUSD': 100.0,
        'BTCUSD': 1.0,
    }
    
    def __init__(
        self,
        account_balance: float = 10000,
        max_risk_percent: float = 7.0,   # 최대 손실 7%
        ktr_sl_buffer: float = 1.0,      # 지지/저항에서 1 KTR 벗어나면 손절
        ma_long: int = 120,              # 익절용 장기 이평
        bb_period: int = 20,
        bb_std: float = 2.0,
        min_score: int = 4
    ):
        self.account_balance = account_balance
        self.max_risk_percent = max_risk_percent
        self.ktr_sl_buffer = ktr_sl_buffer
        self.ma_long = ma_long
        self.bb_period = bb_period
        self.bb_std = bb_std
        
        self.detector = KimJikseonDetector(min_checks=min_score)
    
    def get_tick_value(self, symbol: str) -> float:
        for key, val in self.TICK_VALUES.items():
            if key in symbol.upper():
                return val
        return 1.0
    
    def calculate_ktr(self, df: pd.DataFrame, lookback: int = 20) -> float:
        """KTR (평균 변동폭) 계산"""
        recent = df.tail(lookback)
        ranges = recent['high'] - recent['low']
        return ranges.mean()
    
    def find_support_resistance(self, df: pd.DataFrame, current_price: float, direction: str) -> float:
        """
        이전 지지/저항 찾기
        - 롱: 최근 저점들 중 현재가 아래 가장 가까운 지지
        - 숏: 최근 고점들 중 현재가 위 가장 가까운 저항
        """
        lookback = 50
        recent = df.tail(lookback)
        
        if direction == "long":
            # 최근 저점들 찾기 (피봇 로우)
            lows = []
            for i in range(2, len(recent) - 2):
                if (recent['low'].iloc[i] < recent['low'].iloc[i-1] and
                    recent['low'].iloc[i] < recent['low'].iloc[i-2] and
                    recent['low'].iloc[i] < recent['low'].iloc[i+1] and
                    recent['low'].iloc[i] < recent['low'].iloc[i+2]):
                    lows.append(recent['low'].iloc[i])
            
            # 현재가 아래 가장 가까운 지지
            supports = [l for l in lows if l < current_price]
            if supports:
                return max(supports)
            else:
                return recent['low'].min()
        
        else:  # short
            # 최근 고점들 찾기 (피봇 하이)
            highs = []
            for i in range(2, len(recent) - 2):
                if (recent['high'].iloc[i] > recent['high'].iloc[i-1] and
                    recent['high'].iloc[i] > recent['high'].iloc[i-2] and
                    recent['high'].iloc[i] > recent['high'].iloc[i+1] and
                    recent['high'].iloc[i] > recent['high'].iloc[i+2]):
                    highs.append(recent['high'].iloc[i])
            
            # 현재가 위 가장 가까운 저항
            resistances = [h for h in highs if h > current_price]
            if resistances:
                return min(resistances)
            else:
                return recent['high'].max()
    
    def calculate_entries(
        self,
        direction: str,
        current_price: float,
        sr_level: float,
        ktr: float,
        tick_value: float,
        account_balance: float
    ) -> Tuple[List[EntryLevel], float, int]:
        """
        진입 구간 계산
        
        1. 손절가 = 지지/저항 - 1 KTR
        2. 현재가 → 손절가 거리 계산
        3. 총 리스크 7% 이내로 몇 구간 가능한지 역산
        
        Returns:
            (entries, sl_price, num_levels)
        """
        # 손절가 계산
        if direction == "long":
            sl_price = sr_level - (ktr * self.ktr_sl_buffer)
        else:
            sl_price = sr_level + (ktr * self.ktr_sl_buffer)
        
        # 총 리스크 금액
        total_risk = account_balance * (self.max_risk_percent / 100)
        
        # 현재가 → 손절가 거리
        total_distance = abs(current_price - sl_price)
        
        if total_distance <= 0:
            return [], sl_price, 0
        
        # 구간당 거리 = 1 KTR
        entry_spacing = ktr
        
        # 가능한 구간 수 (현재가 → 지지/저항까지)
        distance_to_sr = abs(current_price - sr_level)
        max_levels = max(1, int(distance_to_sr / entry_spacing) + 1)
        max_levels = min(max_levels, 5)  # 최대 5구간
        
        # 각 구간 진입가 계산
        entries = []
        for i in range(max_levels):
            if direction == "long":
                entry_price = current_price - (i * entry_spacing)
                # 지지 아래로 내려가면 안됨
                if entry_price < sr_level:
                    break
            else:
                entry_price = current_price + (i * entry_spacing)
                if entry_price > sr_level:
                    break
            
            # 이 레벨에서 손절까지 거리
            distance_to_sl = abs(entry_price - sl_price)
            
            # 리스크 균등 배분으로 랏 계산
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
    
    def calculate_tp_levels(self, df: pd.DataFrame) -> dict:
        """익절 타겟 레벨 계산"""
        # 장기 이평선
        ma_long = df['close'].rolling(self.ma_long).mean().iloc[-1]
        
        # 볼린저 밴드
        bb_basis = df['close'].rolling(self.bb_period).mean()
        bb_std = df['close'].rolling(self.bb_period).std()
        bb_upper = (bb_basis + self.bb_std * bb_std).iloc[-1]
        bb_lower = (bb_basis - self.bb_std * bb_std).iloc[-1]
        
        return {
            'ma_long': ma_long,
            'bb_upper': bb_upper,
            'bb_lower': bb_lower
        }
    
    def simulate_trade(
        self,
        df: pd.DataFrame,
        signal_idx: int,
        direction: str,
        entries: List[EntryLevel],
        sl_price: float,
        sr_level: float,
        ktr: float,
        tick_value: float
    ) -> Optional[KTRTrade]:
        """거래 시뮬레이션"""
        
        filled_entries = []
        
        for i in range(signal_idx, min(signal_idx + 500, len(df))):
            candle = df.iloc[i]
            
            # 익절 타겟 실시간 계산
            if i > self.ma_long:
                lookback_df = df.iloc[:i+1]
                tp_levels = self.calculate_tp_levels(lookback_df)
            else:
                continue
            
            # 진입 체크
            for entry in entries:
                if entry.filled:
                    continue
                
                if direction == "long":
                    if candle['low'] <= entry.price:
                        entry.filled = True
                        filled_entries.append(entry)
                else:
                    if candle['high'] >= entry.price:
                        entry.filled = True
                        filled_entries.append(entry)
            
            # 포지션 있으면 SL/TP 체크
            if filled_entries:
                if direction == "long":
                    # 손절: 지지 - 1 KTR 이탈
                    if candle['low'] <= sl_price:
                        return self._create_trade(
                            df, signal_idx, i, direction, filled_entries,
                            sl_price, sl_price, sr_level, ktr, tick_value,
                            len(entries), 'sl'
                        )
                    
                    # 익절 1: 장기 이평선 터치
                    if candle['high'] >= tp_levels['ma_long'] and tp_levels['ma_long'] > filled_entries[0].price:
                        return self._create_trade(
                            df, signal_idx, i, direction, filled_entries,
                            tp_levels['ma_long'], sl_price, sr_level, ktr, tick_value,
                            len(entries), 'ma120'
                        )
                    
                    # 익절 2: 볼린저 상단 터치
                    if candle['high'] >= tp_levels['bb_upper']:
                        return self._create_trade(
                            df, signal_idx, i, direction, filled_entries,
                            tp_levels['bb_upper'], sl_price, sr_level, ktr, tick_value,
                            len(entries), 'bb_upper'
                        )
                
                else:  # short
                    # 손절: 저항 + 1 KTR 이탈
                    if candle['high'] >= sl_price:
                        return self._create_trade(
                            df, signal_idx, i, direction, filled_entries,
                            sl_price, sl_price, sr_level, ktr, tick_value,
                            len(entries), 'sl'
                        )
                    
                    # 익절 1: 장기 이평선 터치
                    if candle['low'] <= tp_levels['ma_long'] and tp_levels['ma_long'] < filled_entries[0].price:
                        return self._create_trade(
                            df, signal_idx, i, direction, filled_entries,
                            tp_levels['ma_long'], sl_price, sr_level, ktr, tick_value,
                            len(entries), 'ma120'
                        )
                    
                    # 익절 2: 볼린저 하단 터치
                    if candle['low'] <= tp_levels['bb_lower']:
                        return self._create_trade(
                            df, signal_idx, i, direction, filled_entries,
                            tp_levels['bb_lower'], sl_price, sr_level, ktr, tick_value,
                            len(entries), 'bb_lower'
                        )
        
        # 타임아웃
        if filled_entries:
            exit_price = df.iloc[min(signal_idx + 499, len(df) - 1)]['close']
            return self._create_trade(
                df, signal_idx, min(signal_idx + 499, len(df) - 1),
                direction, filled_entries, exit_price, sl_price, sr_level,
                ktr, tick_value, len(entries), 'timeout'
            )
        
        return None
    
    def _create_trade(
        self,
        df: pd.DataFrame,
        entry_idx: int,
        exit_idx: int,
        direction: str,
        filled_entries: List[EntryLevel],
        exit_price: float,
        sl_price: float,
        sr_level: float,
        ktr: float,
        tick_value: float,
        num_levels: int,
        exit_reason: str
    ) -> KTRTrade:
        
        total_lots = sum(e.lots for e in filled_entries)
        avg_entry = sum(e.price * e.lots for e in filled_entries) / total_lots
        
        if direction == "long":
            pnl = (exit_price - avg_entry) * total_lots * tick_value
        else:
            pnl = (avg_entry - exit_price) * total_lots * tick_value
        
        return KTRTrade(
            entry_time=df.index[entry_idx],
            exit_time=df.index[exit_idx],
            direction=direction,
            sr_level=sr_level,
            entries=filled_entries,
            avg_entry=avg_entry,
            exit_price=exit_price,
            sl_price=sl_price,
            tp_target=exit_reason if exit_reason != 'sl' else '',
            ktr=ktr,
            total_lots=total_lots,
            num_levels=num_levels,
            filled_levels=len(filled_entries),
            pnl_usd=pnl,
            pnl_percent=(pnl / self.account_balance) * 100,
            exit_reason=exit_reason
        )
    
    def run(self, symbol: str, timeframe: int, start: datetime, end: datetime, lookback: int = 200):
        print(f"\n{'='*60}")
        print(f"김직선 KTR 구간 매매: {symbol}")
        print(f"기간: {start.date()} ~ {end.date()}")
        print(f"손절: 지지/저항 - {self.ktr_sl_buffer} KTR 이탈")
        print(f"익절: MA{self.ma_long} 또는 BB({self.bb_period},{self.bb_std}) 터치")
        print(f"최대 리스크: {self.max_risk_percent}%")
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
            
            # 지지/저항 찾기
            sr_level = self.find_support_resistance(analysis_df, current_price, direction)
            
            # 진입 레벨 계산
            entries, sl_price, num_levels = self.calculate_entries(
                direction, current_price, sr_level, ktr, tick_value, running_balance
            )
            
            if not entries:
                continue
            
            # 거래 시뮬레이션
            trade = self.simulate_trade(
                df, i, direction, entries, sl_price, sr_level, ktr, tick_value
            )
            
            if trade:
                trades.append(trade)
                running_balance += trade.pnl_usd
                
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
        wins = [t for t in trades if t.pnl_usd > 0]
        losses = [t for t in trades if t.pnl_usd < 0]
        
        total_pnl = sum(t.pnl_usd for t in trades)
        gross_profit = sum(t.pnl_usd for t in wins) if wins else 0
        gross_loss = abs(sum(t.pnl_usd for t in losses)) if losses else 1
        
        # 익절 타입별 통계
        tp_by_ma = len([t for t in wins if 'ma' in t.exit_reason])
        tp_by_bb = len([t for t in wins if 'bb' in t.exit_reason])
        
        # 최대 낙폭
        equity = [self.account_balance]
        for t in trades:
            equity.append(equity[-1] + t.pnl_usd)
        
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
            'tp_by_ma': tp_by_ma,
            'tp_by_bb': tp_by_bb,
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
        print(f"익절: MA{self.ma_long} {result['tp_by_ma']}회 | BB {result['tp_by_bb']}회")
        print(f"총 손익: ${result['total_pnl_usd']:.2f} ({result['total_pnl_pct']:.1f}%)")
        print(f"최대 낙폭: {result['max_drawdown']:.1f}%")
        print(f"Profit Factor: {result['profit_factor']:.2f}")
        print(f"최종 잔고: ${result['final_balance']:.2f}")
        
        print(f"\n최근 10개 거래:")
        for t in result['trades'][-10:]:
            icon = "✅" if t.pnl_usd > 0 else "❌"
            print(f"  {icon} {t.entry_time.strftime('%m/%d %H:%M')} "
                  f"{t.direction.upper()} {t.filled_levels}/{t.num_levels}레벨 "
                  f"${t.pnl_usd:+.2f} ({t.exit_reason})")


def main():
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    print("="*60)
    print("김직선 KTR 구간 매매 v3")
    print("- 지지/저항 기반 손절")
    print("- MA120 / BB 터치 익절")
    print("="*60)
    
    backtester = KTRBacktesterV3(
        account_balance=10000,
        max_risk_percent=7.0,    # 최대 손실 7%
        ktr_sl_buffer=1.0,       # 지지/저항 - 1 KTR = 손절
        ma_long=120,             # 익절: MA120
        bb_period=20,
        bb_std=2.0,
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
