"""
김직선 더캔이지추격깨 전략 - MT5 실시간 분석
"""

import MetaTrader5 as mt5
import pandas as pd
import time
from datetime import datetime

import sys
sys.path.append('src')
from strategy.detector import KimJikseonDetector, Signal


def get_ohlcv(symbol: str, timeframe: int, bars: int = 200) -> pd.DataFrame:
    """MT5에서 OHLCV 데이터 가져오기"""
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, bars)
    if rates is None:
        return None
    
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df = df.rename(columns={'tick_volume': 'volume'})
    return df


def analyze_symbol(detector: KimJikseonDetector, symbol: str, timeframe: int):
    """심볼 분석"""
    df = get_ohlcv(symbol, timeframe)
    if df is None:
        print(f"[ERROR] {symbol} 데이터 가져오기 실패")
        return None
    
    signal = detector.analyze(df)
    return signal


def main():
    print("=" * 50)
    print("김직선 더캔이지추격깨 전략 분석기")
    print("=" * 50)
    
    # MT5 초기화
    if not mt5.initialize():
        print(f"MT5 초기화 실패: {mt5.last_error()}")
        return
    
    acc = mt5.account_info()
    print(f"계정: {acc.login} | 잔고: {acc.balance}")
    print("-" * 50)
    
    # 감지기 생성
    detector = KimJikseonDetector(min_checks=4)
    
    # 분석할 심볼
    symbols = ["NAS100", "XAUUSD", "BTCUSD"]
    timeframe = mt5.TIMEFRAME_M5
    
    for symbol in symbols:
        print(f"\n[{symbol}] 분석 중...")
        
        # 심볼 활성화
        if not mt5.symbol_select(symbol, True):
            print(f"  심볼 선택 실패: {symbol}")
            continue
        
        signal = analyze_symbol(detector, symbol, timeframe)
        if signal:
            print(f"\n{detector.get_summary(signal)}")
            print(f"\n현재가: {signal.price:.2f}")
            
            if signal.signal != Signal.NONE:
                print(f"\n*** {signal.signal.value.upper()} 시그널! ***")
    
    mt5.shutdown()
    print("\n" + "=" * 50)
    print("분석 완료")


if __name__ == "__main__":
    main()
