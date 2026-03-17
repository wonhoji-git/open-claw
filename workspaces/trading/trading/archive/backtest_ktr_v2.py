"""
KTR 구간 분할 진입 백테스트 v2
- N구간 분할 진입
- 균등 손실 배분 (ktrlots.com 로직)
- 1 KTR 손절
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
    """진입 레벨"""
    level: int
    price: float
    lots: float
    filled: bool = False
    fill_time: Optional[datetime] = None


@dataclass 
class KTRTrade:
    """KTR 분할 진입 거래"""
    entry_time: datetime
    exit_time: datetime
    direction: str
    entries: List[EntryLevel]
    avg_entry: float
    exit_price: float
    sl_price: float
    tp_price: float
    ktr: float
    total_lots: float
    filled_levels: int
    pnl_usd: float
    pnl_percent: float
    exit_reason: str


class KTRBacktesterV2:
    """KTR 분할 진입 백테스터"""
    
    TICK_VALUES = {
        'NAS100': 1.0,
        'XAUUSD': 100.0,
        'BTCUSD': 1.0,
    }
    
    def __init__(
        self,
        account_balance: float = 10000,
        max_risk_percent: float = 10.0,  # 총 최대 손실 10%
        num_entries: int = 3,             # 분할 진입 수
        ktr_entry_spacing: float = 1.0,   # 진입 간격 (KTR 단위)
        ktr_sl_buffer: float = 1.0,       # 마지막 진입에서 SL까지 (KTR)
        tp_rr_ratio: float = 2.0,         # 익절 R:R 비율
        min_score: int = 5
    ):
        self.account_balance = account_balance
        self.max_risk_percent = max_risk_percent
        self.num_entries = num_entries
        self.ktr_entry_spacing = ktr_entry_spacing
        self.ktr_sl_buffer = ktr_sl_buffer
        self.tp_rr_ratio = tp_rr_ratio
        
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
    
    def calculate_entry_levels(
        self,
        direction: str,
        base_price: float,
        ktr: float,
        tick_value: float,
        account_balance: float
    ) -> tuple:
        """
        KTR 분할 진입 레벨 및 랏 계산
        
        Returns:
            (entries, sl_price, tp_price)
        """
        # 진입 가격 계산
        entry_prices = []
        for i in range(self.num_entries):
            if direction == "long":
                price = base_price - (i * ktr * self.ktr_entry_spacing)
            else:
                price = base_price + (i * ktr * self.ktr_entry_spacing)
            entry_prices.append(price)
        
        # 손절가 (마지막 진입 + 1 KTR)
        if direction == "long":
            sl_price = entry_prices[-1] - (ktr * self.ktr_sl_buffer)
        else:
            sl_price = entry_prices[-1] + (ktr * self.ktr_sl_buffer)
        
        # 총 리스크 금액
        total_risk = account_balance * (self.max_risk_percent / 100)
        risk_per_entry = total_risk / self.num_entries
        
        # 균등 손실 랏 계산
        # 각 진입에서 손절까지 거리가 다르므로 랏도 다름
        entries = []
        for i, entry_price in enumerate(entry_prices):
            distance_to_sl = abs(entry_price - sl_price)
            
            # lots = risk / (distance * tick_value)
            if distance_to_sl * tick_value > 0:
                lots = risk_per_entry / (distance_to_sl * tick_value)
            else:
                lots = 0.01
            
            lots = max(0.01, min(round(lots, 2), 10.0))
            
            entries.append(EntryLevel(
                level=i + 1,
                price=entry_price,
                lots=lots
            ))
        
        # 익절가 (평균 진입가 기준 R:R)
        avg_entry = sum(e.price for e in entries) / len(entries)
        total_sl_distance = abs(avg_entry - sl_price)
        
        if direction == "long":
            tp_price = avg_entry + (total_sl_distance * self.tp_rr_ratio)
        else:
            tp_price = avg_entry - (total_sl_distance * self.tp_rr_ratio)
        
        return entries, sl_price, tp_price
    
    def simulate_trade(
        self,
        df: pd.DataFrame,
        signal_idx: int,
        direction: str,
        entries: List[EntryLevel],
        sl_price: float,
        tp_price: float,
        ktr: float,
        tick_value: float
    ) -> Optional[KTRTrade]:
        """분할 진입 거래 시뮬레이션"""
        
        filled_entries = []
        
        # 시뮬레이션 (최대 300캔들)
        for i in range(signal_idx, min(signal_idx + 300, len(df))):
            candle = df.iloc[i]
            
            # 진입 체크 (아직 안 채워진 레벨)
            for entry in entries:
                if entry.filled:
                    continue
                
                if direction == "long":
                    if candle['low'] <= entry.price:
                        entry.filled = True
                        entry.fill_time = df.index[i]
                        filled_entries.append(entry)
                else:
                    if candle['high'] >= entry.price:
                        entry.filled = True
                        entry.fill_time = df.index[i]
                        filled_entries.append(entry)
            
            # 진입이 하나라도 있으면 SL/TP 체크
            if filled_entries:
                if direction == "long":
                    # 손절
                    if candle['low'] <= sl_price:
                        return self._create_trade(
                            df, signal_idx, i, direction, filled_entries,
                            sl_price, sl_price, tp_price, ktr, tick_value, 'sl'
                        )
                    # 익절
                    if candle['high'] >= tp_price:
                        return self._create_trade(
                            df, signal_idx, i, direction, filled_entries,
                            tp_price, sl_price, tp_price, ktr, tick_value, 'tp'
                        )
                else:
                    # 손절
                    if candle['high'] >= sl_price:
                        return self._create_trade(
                            df, signal_idx, i, direction, filled_entries,
                            sl_price, sl_price, tp_price, ktr, tick_value, 'sl'
                        )
                    # 익절
                    if candle['low'] <= tp_price:
                        return self._create_trade(
                            df, signal_idx, i, direction, filled_entries,
                            tp_price, sl_price, tp_price, ktr, tick_value, 'tp'
                        )
        
        # 타임아웃
        if filled_entries:
            exit_price = df.iloc[min(signal_idx + 299, len(df) - 1)]['close']
            return self._create_trade(
                df, signal_idx, min(signal_idx + 299, len(df) - 1),
                direction, filled_entries, exit_price, sl_price, tp_price,
                ktr, tick_value, 'timeout'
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
        tp_price: float,
        ktr: float,
        tick_value: float,
        exit_reason: str
    ) -> KTRTrade:
        """거래 결과 생성"""
        
        total_lots = sum(e.lots for e in filled_entries)
        avg_entry = sum(e.price * e.lots for e in filled_entries) / total_lots
        
        # PnL 계산
        if direction == "long":
            pnl = (exit_price - avg_entry) * total_lots * tick_value
        else:
            pnl = (avg_entry - exit_price) * total_lots * tick_value
        
        return KTRTrade(
            entry_time=df.index[entry_idx],
            exit_time=df.index[exit_idx],
            direction=direction,
            entries=filled_entries,
            avg_entry=avg_entry,
            exit_price=exit_price,
            sl_price=sl_price,
            tp_price=tp_price,
            ktr=ktr,
            total_lots=total_lots,
            filled_levels=len(filled_entries),
            pnl_usd=pnl,
            pnl_percent=(pnl / self.account_balance) * 100,
            exit_reason=exit_reason
        )
    
    def run(self, symbol: str, timeframe: int, start: datetime, end: datetime, lookback: int = 200):
        """백테스트 실행"""
        
        print(f"\n{'='*60}")
        print(f"KTR 분할 진입 백테스트: {symbol}")
        print(f"기간: {start.date()} ~ {end.date()}")
        print(f"분할 진입: {self.num_entries}구간")
        print(f"진입 간격: {self.ktr_entry_spacing} KTR")
        print(f"손절: 마지막 진입 - {self.ktr_sl_buffer} KTR")
        print(f"익절: R:R = 1:{self.tp_rr_ratio}")
        print(f"최대 리스크: {self.max_risk_percent}%")
        print(f"{'='*60}")
        
        # 데이터 로드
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
            # 최소 100캔들 (8시간) 간격
            if i - last_trade_idx < 100:
                continue
            
            # 분석 데이터
            analysis_df = df.iloc[i-lookback:i+1].copy().reset_index(drop=True)
            
            # 시그널
            signal = self.detector.analyze(analysis_df)
            
            if signal.signal == Signal.NONE:
                continue
            
            # KTR 계산
            ktr = self.calculate_ktr(analysis_df)
            
            # 진입 레벨 계산
            base_price = df.iloc[i]['close']
            direction = signal.signal.value
            
            entries, sl_price, tp_price = self.calculate_entry_levels(
                direction, base_price, ktr, tick_value, running_balance
            )
            
            # 거래 시뮬레이션
            trade = self.simulate_trade(
                df, i, direction, entries, sl_price, tp_price, ktr, tick_value
            )
            
            if trade:
                trades.append(trade)
                running_balance += trade.pnl_usd
                
                if running_balance <= 0:
                    print("계좌 파산!")
                    break
                
                last_trade_idx = i
        
        # 결과
        if not trades:
            print("거래 없음")
            return None
        
        result = self._calculate_result(trades, running_balance)
        self._print_result(result)
        
        return result
    
    def _calculate_result(self, trades: List[KTRTrade], final_balance: float) -> dict:
        """결과 계산"""
        wins = [t for t in trades if t.pnl_usd > 0]
        losses = [t for t in trades if t.pnl_usd < 0]
        
        total_pnl = sum(t.pnl_usd for t in trades)
        gross_profit = sum(t.pnl_usd for t in wins) if wins else 0
        gross_loss = abs(sum(t.pnl_usd for t in losses)) if losses else 1
        
        # 평균 채워진 레벨
        avg_filled = sum(t.filled_levels for t in trades) / len(trades)
        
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
            'total_pnl_usd': total_pnl,
            'total_pnl_pct': (total_pnl / self.account_balance) * 100,
            'max_drawdown': max_dd,
            'profit_factor': gross_profit / gross_loss if gross_loss > 0 else 0,
            'final_balance': final_balance,
            'avg_filled_levels': avg_filled,
            'trades': trades
        }
    
    def _print_result(self, result: dict):
        """결과 출력"""
        print(f"\n{'='*60}")
        print("결과")
        print(f"{'='*60}")
        print(f"총 거래: {result['total_trades']}")
        print(f"승리: {result['winning']} | 패배: {result['losing']}")
        print(f"승률: {result['win_rate']:.1f}%")
        print(f"평균 체결 레벨: {result['avg_filled_levels']:.1f}/{self.num_entries}")
        print(f"총 손익: ${result['total_pnl_usd']:.2f} ({result['total_pnl_pct']:.1f}%)")
        print(f"최대 낙폭: {result['max_drawdown']:.1f}%")
        print(f"Profit Factor: {result['profit_factor']:.2f}")
        print(f"최종 잔고: ${result['final_balance']:.2f}")
        
        print(f"\n최근 10개 거래:")
        for t in result['trades'][-10:]:
            icon = "✅" if t.pnl_usd > 0 else "❌"
            print(f"  {icon} {t.entry_time.strftime('%m/%d %H:%M')} "
                  f"{t.direction.upper()} {t.filled_levels}레벨/{self.num_entries} "
                  f"{t.total_lots:.2f}랏 ${t.pnl_usd:+.2f} ({t.exit_reason})")


def main():
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    print("="*60)
    print("김직선 KTR 분할 진입 백테스트 v2")
    print("="*60)
    
    backtester = KTRBacktesterV2(
        account_balance=10000,
        max_risk_percent=10.0,    # 총 최대 손실 10%
        num_entries=3,            # 3구간 분할 진입
        ktr_entry_spacing=1.0,    # 1 KTR 간격
        ktr_sl_buffer=1.0,        # 마지막 진입 - 1 KTR = 손절
        tp_rr_ratio=2.0,          # R:R = 1:2
        min_score=5               # 5개 체크 + 추세 필수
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
