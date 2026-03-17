"""W패턴 감지 디버그"""
import MetaTrader5 as mt5
import pandas as pd
from datetime import datetime, timedelta
from backtest_ktr_v13 import BacktesterV13

mt5.initialize()

bt = BacktesterV13()
symbol = "BTCUSD"

# 최근 60일 데이터
end = datetime.now()
start = end - timedelta(days=60)

# M5 데이터 로드
m5_df = bt.load_data(symbol, 'M5', start, end)
print(f"M5 데이터: {len(m5_df)}봉")

# W패턴 감지 테스트
count = 0
w_found = 0

for i in range(100, len(m5_df), 100):  # 100봉마다 체크
    current_time = m5_df.index[i]
    result = bt.detect_w_pattern(m5_df, current_time)
    pattern, neckline, is_1b, pattern_low, pattern_high = result
    
    if pattern != "none":
        count += 1
        if is_1b:
            w_found += 1
            print(f"\n{current_time}: {pattern}")
            print(f"  넥라인: {neckline:.2f}")
            print(f"  is_1b: {is_1b}")
            print(f"  pattern_low: {pattern_low:.2f}")
            print(f"  pattern_high: {pattern_high:.2f}")
            
    if w_found >= 5:
        break

print(f"\n총 패턴 감지: {count}, 1B 포함: {w_found}")

mt5.shutdown()
