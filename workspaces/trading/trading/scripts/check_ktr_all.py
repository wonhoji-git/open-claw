import MetaTrader5 as mt5
import pandas as pd

mt5.initialize()

symbols = ["NAS100", "BTCUSD", "XAUUSD", "EURUSD", "USOUSD"]
tf_map = {
    "NAS100": (mt5.TIMEFRAME_H4, "H4"),
    "BTCUSD": (mt5.TIMEFRAME_H1, "H1"),
    "XAUUSD": (mt5.TIMEFRAME_H1, "H1"),
    "EURUSD": (mt5.TIMEFRAME_H1, "H1"),
    "USOUSD": (mt5.TIMEFRAME_H1, "H1"),
}

print("=" * 60)
print("심볼별 KTR 비교 (큰TF 기준)")
print("=" * 60)
print(f"{'심볼':<10} {'TF':<5} {'세션첫봉':<15} {'20봉평균':<15} {'차이':<10}")
print("-" * 60)

for symbol in symbols:
    mt5.symbol_select(symbol, True)
    tf, tf_name = tf_map[symbol]
    
    rates = mt5.copy_rates_from_pos(symbol, tf, 0, 50)
    if rates is None:
        print(f"{symbol}: 데이터 없음")
        continue
    
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df['range'] = df['high'] - df['low']
    
    # 20봉 평균
    avg_20 = df['range'].tail(20).mean()
    
    # 세션 첫 봉 (US = 13:00 UTC)
    session_ktr = None
    for idx in range(len(df) - 1, -1, -1):
        hour = df.iloc[idx]['time'].hour
        if abs(hour - 13) <= 1:  # US 세션
            session_ktr = df.iloc[idx]['range']
            break
    
    if session_ktr is None:
        session_ktr = avg_20
    
    diff_pct = (avg_20 - session_ktr) / session_ktr * 100 if session_ktr > 0 else 0
    
    # 포맷팅
    if symbol == "EURUSD":
        print(f"{symbol:<10} {tf_name:<5} {session_ktr*10000:.1f} pips      {avg_20*10000:.1f} pips      {diff_pct:+.0f}%")
    elif symbol in ["XAUUSD", "USOUSD"]:
        print(f"{symbol:<10} {tf_name:<5} ${session_ktr:.2f}         ${avg_20:.2f}         {diff_pct:+.0f}%")
    else:
        print(f"{symbol:<10} {tf_name:<5} {session_ktr:.1f}          {avg_20:.1f}          {diff_pct:+.0f}%")

print("=" * 60)
print("※ 20봉 평균이 더 안정적 (단일 캔들 의존 제거)")

mt5.shutdown()
