import MetaTrader5 as mt5
import pandas as pd
from datetime import datetime

mt5.initialize()

symbol = "EURUSD"
tf = mt5.TIMEFRAME_H1

rates = mt5.copy_rates_from_pos(symbol, tf, 0, 50)
df = pd.DataFrame(rates)
df['time'] = pd.to_datetime(df['time'], unit='s')
df['range'] = df['high'] - df['low']
df['range_pips'] = df['range'] * 10000

print(f"=== EURUSD H1 최근 캔들 range ===")
print(f"현재 시간 (UTC): {datetime.utcnow().strftime('%H:%M')}")
print()

# 최근 10봉
print("최근 10봉:")
for i in range(-10, 0):
    row = df.iloc[i]
    hour = row['time'].hour
    session = "asia" if 0 <= hour < 7 else ("europe" if 7 <= hour < 13 else "us")
    print(f"  {row['time'].strftime('%m/%d %H:%M')} UTC | {row['range_pips']:.1f} pips | {session}")

print()
print(f"20봉 평균: {df['range_pips'].tail(20).mean():.1f} pips")

# 세션 시작 캔들
print()
print("=== 세션 시작 캔들 (13:00 UTC = US) ===")
us_candles = df[df['time'].dt.hour == 13].tail(3)
for _, row in us_candles.iterrows():
    print(f"  {row['time'].strftime('%m/%d %H:%M')} UTC | {row['range_pips']:.1f} pips")

mt5.shutdown()
