import MetaTrader5 as mt5
import pandas as pd

mt5.initialize()
acc = mt5.account_info()
print(f"계정: {acc.login}, 잔고: {acc.balance}")

rates = mt5.copy_rates_from_pos("NAS100", mt5.TIMEFRAME_M5, 0, 100)
df = pd.DataFrame(rates)
df['time'] = pd.to_datetime(df['time'], unit='s')
df['ema20'] = df['close'].ewm(span=20).mean()
df['ema60'] = df['close'].ewm(span=60).mean()

print(f"NAS100 현재가: {df.iloc[-1]['close']}")
print(f"추세: {'UP' if df['ema20'].iloc[-1] > df['ema60'].iloc[-1] else 'DOWN'}")
mt5.shutdown()