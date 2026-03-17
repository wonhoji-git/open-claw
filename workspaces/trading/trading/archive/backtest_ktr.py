"""
KTR 기반 백테스트
- 매물대 지지/저항 진입
- 1 KTR 손절
- 투자금 10% 이하 포지션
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
from analysis.volume_profile import VolumeProfileAnalyzer


@dataclass
class KTRTrade:
    """KTR 거래"""
    entry_time: datetime
    exit_time: datetime
    direction: str
    entry_price: float
    exit_price: float
    sl_price: float
    tp_price: float
    ktr: float
    lots: float
    pnl_usd: float
    pnl_percent: float
    exit_reason: str  # 'sl', 'tp', 'timeout'


class KTRBacktester:
    """KTR 기반 백테스터"""
    
    # 상품별 틱가치 (1랏 기준)
    TICK_VALUES = {
        'NAS100': 1.0,
        'XAUUSD': 100.0,
        'BTCUSD': 1.0,
    }
    
    def __init__(
        self,
        account_balance: float = 10000,
        risk_per_trade: float = 10.0,  # 10% of account
        ktr_sl_mult: float = 1.0,      # 1 KTR 손절
        ktr_tp_mult: float = 2.0,      # 2 KTR 익절
        min_score: int = 4
    ):
        self.account_balance = account_balance
        self.risk_per_trade = risk_per_trade
        self.ktr_sl_mult = ktr_sl_mult
        self.ktr_tp_mult = ktr_tp_mult
        
        self.detector = KimJikseonDetector(min_checks=min_score)
        self.vp_analyzer = VolumeProfileAnalyzer(bins=30)
    
    def get_tick_value(self, symbol: str) -> float:
        for key, val in self.TICK_VALUES.items():
            if key in symbol.upper():
                return val
        return 1.0
    
    def calculate_ktr(self, df: pd.DataFrame, lookback: int = 20) -> float:
        """
        KTR (평균 변동폭) 계산
        ATR과 유사하지만 고가-저가 평균 사용
        """
        recent = df.tail(lookback)
        ranges = recent['high'] - recent['low']
        return ranges.mean()
    
    def find_sr_level(self, df: pd.DataFrame, current_price: float) -> Tuple[Optional[float], str]:
        """
        현재가 근처 지지/저항 레벨 찾기
        Returns: (price, type: 'support'/'resistance')
        """
        try:
            analysis = self.vp_analyzer.analyze(df)
            
            # POC (최대 거래량 가격)
            poc = analysis['poc']['price']
            
            # 50% 되돌림
            fib_50 = analysis['50_percent']
            
            # 현재가와 가까운 레벨 찾기
            tolerance = current_price * 0.005  # 0.5%
            
            if abs(current_price - poc) < tolerance:
                return poc, 'support' if current_price >= poc else 'resistance'
            
            if abs(current_price - fib_50) < tolerance:
                return fib_50, 'support' if current_price >= fib_50 else 'resistance'
            
            return None, ''
        except:
            return None, ''
    
    def calculate_position_size(
        self,
        symbol: str,
        entry_price: float,
        sl_price: float,
        account_balance: float
    ) -> float:
        """
        포지션 크기 계산
        - 최대 계좌의 10%
        - 손절시 손실이 리스크 이내
        """
        tick_value = self.get_tick_value(symbol)
        sl_distance = abs(entry_price - sl_price)
        
        # 최대 리스크 금액 (계좌의 10%)
        max_risk = account_balance * (self.risk_per_trade / 100)
        
        # 손절시 손실 = lots * sl_distance * tick_value
        # lots = max_risk / (sl_distance * tick_value)
        if sl_distance * tick_value == 0:
            return 0.01
        
        lots = max_risk / (sl_distance * tick_value)
        lots = max(0.01, min(lots, 10.0))  # 0.01 ~ 10랏
        
        return round(lots, 2)
    
    def simulate_trade(
        self,
        df: pd.DataFrame,
        entry_idx: int,
        direction: str,
        entry_price: float,
        sl_price: float,
        tp_price: float,
        lots: float,
        tick_value: float
    ) -> KTRTrade:
        """거래 시뮬레이션"""
        ktr = abs(tp_price - entry_price) / self.ktr_tp_mult
        
        # 이후 캔들에서 SL/TP 체크
        for i in range(entry_idx + 1, min(entry_idx + 200, len(df))):
            candle = df.iloc[i]
            
            if direction == "long":
                # 손절 (저가가 SL 이하)
                if candle['low'] <= sl_price:
                    pnl = (sl_price - entry_price) * lots * tick_value
                    return KTRTrade(
                        entry_time=df.index[entry_idx],
                        exit_time=df.index[i],
                        direction=direction,
                        entry_price=entry_price,
                        exit_price=sl_price,
                        sl_price=sl_price,
                        tp_price=tp_price,
                        ktr=ktr,
                        lots=lots,
                        pnl_usd=pnl,
                        pnl_percent=(pnl / self.account_balance) * 100,
                        exit_reason='sl'
                    )
                # 익절 (고가가 TP 이상)
                if candle['high'] >= tp_price:
                    pnl = (tp_price - entry_price) * lots * tick_value
                    return KTRTrade(
                        entry_time=df.index[entry_idx],
                        exit_time=df.index[i],
                        direction=direction,
                        entry_price=entry_price,
                        exit_price=tp_price,
                        sl_price=sl_price,
                        tp_price=tp_price,
                        ktr=ktr,
                        lots=lots,
                        pnl_usd=pnl,
                        pnl_percent=(pnl / self.account_balance) * 100,
                        exit_reason='tp'
                    )
            else:  # short
                # 손절 (고가가 SL 이상)
                if candle['high'] >= sl_price:
                    pnl = (entry_price - sl_price) * lots * tick_value
                    return KTRTrade(
                        entry_time=df.index[entry_idx],
                        exit_time=df.index[i],
                        direction=direction,
                        entry_price=entry_price,
                        exit_price=sl_price,
                        sl_price=sl_price,
                        tp_price=tp_price,
                        ktr=ktr,
                        lots=lots,
                        pnl_usd=pnl,
                        pnl_percent=(pnl / self.account_balance) * 100,
                        exit_reason='sl'
                    )
                # 익절 (저가가 TP 이하)
                if candle['low'] <= tp_price:
                    pnl = (entry_price - tp_price) * lots * tick_value
                    return KTRTrade(
                        entry_time=df.index[entry_idx],
                        exit_time=df.index[i],
                        direction=direction,
                        entry_price=entry_price,
                        exit_price=tp_price,
                        sl_price=sl_price,
                        tp_price=tp_price,
                        ktr=ktr,
                        lots=lots,
                        pnl_usd=pnl,
                        pnl_percent=(pnl / self.account_balance) * 100,
                        exit_reason='tp'
                    )
        
        # 타임아웃 - 현재가로 청산
        exit_price = df.iloc[min(entry_idx + 199, len(df) - 1)]['close']
        if direction == "long":
            pnl = (exit_price - entry_price) * lots * tick_value
        else:
            pnl = (entry_price - exit_price) * lots * tick_value
        
        return KTRTrade(
            entry_time=df.index[entry_idx],
            exit_time=df.index[min(entry_idx + 199, len(df) - 1)],
            direction=direction,
            entry_price=entry_price,
            exit_price=exit_price,
            sl_price=sl_price,
            tp_price=tp_price,
            ktr=ktr,
            lots=lots,
            pnl_usd=pnl,
            pnl_percent=(pnl / self.account_balance) * 100,
            exit_reason='timeout'
        )
    
    def run(
        self,
        symbol: str,
        timeframe: int,
        start: datetime,
        end: datetime,
        lookback: int = 200
    ) -> dict:
        """백테스트 실행"""
        print(f"\n{'='*50}")
        print(f"KTR 백테스트: {symbol}")
        print(f"기간: {start.date()} ~ {end.date()}")
        print(f"리스크: {self.risk_per_trade}% / 거래")
        print(f"SL: {self.ktr_sl_mult} KTR | TP: {self.ktr_tp_mult} KTR")
        print(f"{'='*50}")
        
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
        last_trade_idx = -20
        
        for i in range(lookback, len(df)):
            # 최소 60캔들 (5시간) 간격 - 과잉거래 방지
            if i - last_trade_idx < 60:
                continue
            
            # 분석 데이터
            analysis_df = df.iloc[i-lookback:i+1].copy().reset_index(drop=True)
            
            # 시그널 분석
            signal = self.detector.analyze(analysis_df)
            
            if signal.signal == Signal.NONE:
                continue
            
            # 현재 캔들
            current = df.iloc[i]
            entry_price = current['close']
            direction = signal.signal.value
            
            # KTR 계산
            ktr = self.calculate_ktr(analysis_df)
            
            # SL/TP 설정 (KTR 기반)
            if direction == "long":
                sl_price = entry_price - (ktr * self.ktr_sl_mult)
                tp_price = entry_price + (ktr * self.ktr_tp_mult)
            else:
                sl_price = entry_price + (ktr * self.ktr_sl_mult)
                tp_price = entry_price - (ktr * self.ktr_tp_mult)
            
            # 포지션 크기 (10% 리스크 기반)
            lots = self.calculate_position_size(
                symbol, entry_price, sl_price, running_balance
            )
            
            # 거래 시뮬레이션
            trade = self.simulate_trade(
                df, i, direction, entry_price,
                sl_price, tp_price, lots, tick_value
            )
            trades.append(trade)
            
            # 잔고 업데이트
            running_balance += trade.pnl_usd
            if running_balance <= 0:
                print("계좌 파산!")
                break
            
            last_trade_idx = i
        
        # 결과 계산
        if not trades:
            print("거래 없음")
            return None
        
        wins = [t for t in trades if t.pnl_usd > 0]
        losses = [t for t in trades if t.pnl_usd < 0]
        
        total_pnl = sum(t.pnl_usd for t in trades)
        win_rate = len(wins) / len(trades) * 100 if trades else 0
        
        gross_profit = sum(t.pnl_usd for t in wins) if wins else 0
        gross_loss = abs(sum(t.pnl_usd for t in losses)) if losses else 1
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else 0
        
        # 최대 낙폭
        equity = [self.account_balance]
        for t in trades:
            equity.append(equity[-1] + t.pnl_usd)
        
        peak = equity[0]
        max_dd = 0
        for e in equity:
            if e > peak:
                peak = e
            dd = (peak - e) / peak * 100
            if dd > max_dd:
                max_dd = dd
        
        # 결과 딕셔너리
        result = {
            'symbol': symbol,
            'total_trades': len(trades),
            'winning': len(wins),
            'losing': len(losses),
            'win_rate': win_rate,
            'total_pnl_usd': total_pnl,
            'total_pnl_pct': (total_pnl / self.account_balance) * 100,
            'max_drawdown': max_dd,
            'profit_factor': profit_factor,
            'final_balance': running_balance,
            'trades': trades
        }
        
        # 출력
        self.print_result(result)
        
        return result
    
    def print_result(self, result: dict):
        """결과 출력"""
        print(f"\n{'='*50}")
        print(f"결과: {result['symbol']}")
        print(f"{'='*50}")
        print(f"총 거래: {result['total_trades']}")
        print(f"승리: {result['winning']} | 패배: {result['losing']}")
        print(f"승률: {result['win_rate']:.1f}%")
        print(f"총 손익: ${result['total_pnl_usd']:.2f} ({result['total_pnl_pct']:.1f}%)")
        print(f"최대 낙폭: {result['max_drawdown']:.1f}%")
        print(f"Profit Factor: {result['profit_factor']:.2f}")
        print(f"최종 잔고: ${result['final_balance']:.2f}")
        
        # 최근 거래
        print(f"\n최근 10개 거래:")
        for t in result['trades'][-10:]:
            icon = "✅" if t.pnl_usd > 0 else "❌"
            print(f"  {icon} {t.entry_time.strftime('%m/%d %H:%M')} "
                  f"{t.direction.upper()} {t.lots}랏 "
                  f"${t.pnl_usd:+.2f} ({t.exit_reason})")


def main():
    if not mt5.initialize():
        print(f"MT5 초기화 실패")
        return
    
    print("="*60)
    print("김직선 KTR 기반 백테스트")
    print("- 매물대 지지/저항 진입")
    print("- 1 KTR 손절, 2 KTR 익절")
    print("- 포지션: 계좌의 10%")
    print("="*60)
    
    backtester = KTRBacktester(
        account_balance=10000,
        risk_per_trade=10.0,   # 최대 손실 10% (손절시 $1000)
        ktr_sl_mult=1.0,       # 1 KTR 손절
        ktr_tp_mult=3.0,       # 3 KTR 익절 (R:R = 1:3, 손익분기 25%)
        min_score=5            # 5개 체크 + 추세 필수 (더 엄격)
    )
    
    end = datetime.now()
    start = end - timedelta(days=60)
    
    symbols = ["NAS100", "XAUUSD", "BTCUSD"]
    
    all_results = []
    for symbol in symbols:
        mt5.symbol_select(symbol, True)
        result = backtester.run(
            symbol=symbol,
            timeframe=mt5.TIMEFRAME_M5,
            start=start,
            end=end
        )
        if result:
            all_results.append(result)
    
    # 종합 결과
    if all_results:
        print(f"\n{'='*60}")
        print("종합 결과")
        print(f"{'='*60}")
        total_trades = sum(r['total_trades'] for r in all_results)
        total_pnl = sum(r['total_pnl_usd'] for r in all_results)
        avg_win_rate = sum(r['win_rate'] for r in all_results) / len(all_results)
        
        print(f"총 거래: {total_trades}")
        print(f"평균 승률: {avg_win_rate:.1f}%")
        print(f"총 손익: ${total_pnl:.2f}")
    
    mt5.shutdown()


if __name__ == "__main__":
    main()
