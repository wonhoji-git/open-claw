"""
김직선 더캔이지추격깨 전략 백테스트
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from dataclasses import dataclass
from typing import List

import sys
sys.path.append('src')
from strategy.detector import KimJikseonDetector, Signal


@dataclass
class BacktestTrade:
    """백테스트 거래"""
    entry_time: datetime
    exit_time: datetime
    direction: str
    entry_price: float
    exit_price: float
    pnl_percent: float
    score: int


@dataclass
class BacktestResult:
    """백테스트 결과"""
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    total_pnl: float
    max_drawdown: float
    profit_factor: float
    trades: List[BacktestTrade]


class Backtester:
    """백테스터"""
    
    def __init__(
        self,
        sl_percent: float = 1.0,
        tp_ratio: float = 2.0,
        min_score: int = 4
    ):
        self.sl_percent = sl_percent
        self.tp_ratio = tp_ratio
        self.detector = KimJikseonDetector(min_checks=min_score)
    
    def get_historical_data(
        self, 
        symbol: str, 
        timeframe: int,
        start: datetime,
        end: datetime
    ) -> pd.DataFrame:
        """히스토리 데이터 가져오기"""
        rates = mt5.copy_rates_range(symbol, timeframe, start, end)
        if rates is None:
            return None
        
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.rename(columns={'tick_volume': 'volume'})
        df = df.set_index('time')
        return df
    
    def simulate_trade(
        self,
        df: pd.DataFrame,
        entry_idx: int,
        direction: str,
        entry_price: float
    ) -> BacktestTrade:
        """거래 시뮬레이션"""
        sl_distance = entry_price * (self.sl_percent / 100)
        
        if direction == "long":
            sl = entry_price - sl_distance
            tp = entry_price + (sl_distance * self.tp_ratio)
        else:
            sl = entry_price + sl_distance
            tp = entry_price - (sl_distance * self.tp_ratio)
        
        # 이후 캔들에서 SL/TP 체크
        for i in range(entry_idx + 1, min(entry_idx + 100, len(df))):
            candle = df.iloc[i]
            
            if direction == "long":
                # 손절 먼저 체크
                if candle['low'] <= sl:
                    return BacktestTrade(
                        entry_time=df.index[entry_idx],
                        exit_time=df.index[i],
                        direction=direction,
                        entry_price=entry_price,
                        exit_price=sl,
                        pnl_percent=-self.sl_percent,
                        score=0
                    )
                # 익절 체크
                if candle['high'] >= tp:
                    return BacktestTrade(
                        entry_time=df.index[entry_idx],
                        exit_time=df.index[i],
                        direction=direction,
                        entry_price=entry_price,
                        exit_price=tp,
                        pnl_percent=self.sl_percent * self.tp_ratio,
                        score=0
                    )
            else:
                # 숏
                if candle['high'] >= sl:
                    return BacktestTrade(
                        entry_time=df.index[entry_idx],
                        exit_time=df.index[i],
                        direction=direction,
                        entry_price=entry_price,
                        exit_price=sl,
                        pnl_percent=-self.sl_percent,
                        score=0
                    )
                if candle['low'] <= tp:
                    return BacktestTrade(
                        entry_time=df.index[entry_idx],
                        exit_time=df.index[i],
                        direction=direction,
                        entry_price=entry_price,
                        exit_price=tp,
                        pnl_percent=self.sl_percent * self.tp_ratio,
                        score=0
                    )
        
        # 타임아웃 - 현재가로 청산
        return BacktestTrade(
            entry_time=df.index[entry_idx],
            exit_time=df.index[min(entry_idx + 99, len(df) - 1)],
            direction=direction,
            entry_price=entry_price,
            exit_price=df.iloc[-1]['close'],
            pnl_percent=0,
            score=0
        )
    
    def run(
        self,
        symbol: str,
        timeframe: int,
        start: datetime,
        end: datetime,
        lookback: int = 200
    ) -> BacktestResult:
        """백테스트 실행"""
        print(f"\n백테스트: {symbol}")
        print(f"기간: {start.date()} ~ {end.date()}")
        print("-" * 40)
        
        # 데이터 로드
        df = self.get_historical_data(symbol, timeframe, start, end)
        if df is None or len(df) < lookback:
            print("데이터 부족")
            return None
        
        trades = []
        last_trade_idx = -10
        
        # 캔들별 분석
        for i in range(lookback, len(df)):
            # 최소 12캔들 (1시간) 간격
            if i - last_trade_idx < 12:
                continue
            
            # 분석용 데이터 슬라이스
            analysis_df = df.iloc[i-lookback:i+1].copy()
            analysis_df = analysis_df.reset_index(drop=True)
            
            # 시그널 분석
            signal = self.detector.analyze(analysis_df)
            
            if signal.signal != Signal.NONE:
                entry_price = df.iloc[i]['close']
                direction = signal.signal.value
                
                # 거래 시뮬레이션
                trade = self.simulate_trade(df, i, direction, entry_price)
                trade.score = signal.score
                trades.append(trade)
                last_trade_idx = i
        
        # 결과 계산
        if not trades:
            print("거래 없음")
            return BacktestResult(0, 0, 0, 0, 0, 0, 0, [])
        
        wins = [t for t in trades if t.pnl_percent > 0]
        losses = [t for t in trades if t.pnl_percent < 0]
        
        total_pnl = sum(t.pnl_percent for t in trades)
        gross_profit = sum(t.pnl_percent for t in wins) if wins else 0
        gross_loss = abs(sum(t.pnl_percent for t in losses)) if losses else 1
        
        # 최대 낙폭
        equity_curve = []
        running = 0
        for t in trades:
            running += t.pnl_percent
            equity_curve.append(running)
        
        peak = 0
        max_dd = 0
        for eq in equity_curve:
            if eq > peak:
                peak = eq
            dd = peak - eq
            if dd > max_dd:
                max_dd = dd
        
        result = BacktestResult(
            total_trades=len(trades),
            winning_trades=len(wins),
            losing_trades=len(losses),
            win_rate=len(wins) / len(trades) * 100 if trades else 0,
            total_pnl=total_pnl,
            max_drawdown=max_dd,
            profit_factor=gross_profit / gross_loss if gross_loss > 0 else 0,
            trades=trades
        )
        
        return result
    
    def print_result(self, result: BacktestResult):
        """결과 출력"""
        if result is None:
            return
        
        print(f"\n{'='*40}")
        print("백테스트 결과")
        print(f"{'='*40}")
        print(f"총 거래: {result.total_trades}")
        print(f"승리: {result.winning_trades} | 패배: {result.losing_trades}")
        print(f"승률: {result.win_rate:.1f}%")
        print(f"총 수익: {result.total_pnl:.2f}%")
        print(f"최대 낙폭: {result.max_drawdown:.2f}%")
        print(f"Profit Factor: {result.profit_factor:.2f}")
        
        print(f"\n최근 10개 거래:")
        for trade in result.trades[-10:]:
            icon = "✅" if trade.pnl_percent > 0 else "❌"
            print(f"  {icon} {trade.entry_time.strftime('%m/%d %H:%M')} {trade.direction.upper()} {trade.pnl_percent:+.2f}%")


def main():
    if not mt5.initialize():
        print(f"MT5 초기화 실패: {mt5.last_error()}")
        return
    
    print("="*50)
    print("김직선 더캔이지추격깨 백테스트")
    print("="*50)
    
    backtester = Backtester(
        sl_percent=0.5,   # 손절 0.5%
        tp_ratio=2.0,     # 익절 1% (R:R = 1:2)
        min_score=4       # 4개 이상 체크 + 추세 필수
    )
    
    # 최근 60일 백테스트
    end = datetime.now()
    start = end - timedelta(days=60)
    
    symbols = ["NAS100", "XAUUSD", "BTCUSD"]
    
    for symbol in symbols:
        mt5.symbol_select(symbol, True)
        result = backtester.run(
            symbol=symbol,
            timeframe=mt5.TIMEFRAME_M5,
            start=start,
            end=end
        )
        backtester.print_result(result)
    
    mt5.shutdown()


if __name__ == "__main__":
    main()
