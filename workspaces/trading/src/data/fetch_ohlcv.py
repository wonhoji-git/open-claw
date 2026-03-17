"""
OHLCV 데이터 수집
Yahoo Finance (yfinance) 사용 - 무료, API 키 불필요
"""

import json
import os
from datetime import datetime, timedelta
from pathlib import Path

# yfinance 설치 필요: pip install yfinance
try:
    import yfinance as yf
    HAS_YFINANCE = True
except ImportError:
    HAS_YFINANCE = False
    print("yfinance 미설치. 설치: pip install yfinance")


# 심볼 매핑
SYMBOLS = {
    "NAS100": "NQ=F",      # 나스닥 선물
    "GOLD": "GC=F",        # 골드 선물
    "BTC": "BTC-USD",      # 비트코인
    "SPX": "ES=F",         # S&P 선물
    "OIL": "CL=F",         # 원유 선물
}

DATA_DIR = Path(__file__).parent.parent.parent / "data"


def fetch_data(symbol: str, interval: str = "5m", days: int = 7) -> list:
    """
    OHLCV 데이터 수집
    
    Args:
        symbol: 심볼 (NAS100, GOLD, BTC 등)
        interval: 봉 간격 (1m, 5m, 15m, 1h, 1d)
        days: 수집 기간 (일)
    
    Returns:
        OHLCV 리스트
    """
    if not HAS_YFINANCE:
        return []
    
    yf_symbol = SYMBOLS.get(symbol, symbol)
    
    try:
        ticker = yf.Ticker(yf_symbol)
        df = ticker.history(period=f"{days}d", interval=interval)
        
        if df.empty:
            print(f"데이터 없음: {symbol}")
            return []
        
        data = []
        for idx, row in df.iterrows():
            data.append({
                "timestamp": idx.isoformat(),
                "open": round(row["Open"], 2),
                "high": round(row["High"], 2),
                "low": round(row["Low"], 2),
                "close": round(row["Close"], 2),
                "volume": int(row["Volume"])
            })
        
        print(f"수집 완료: {symbol} ({len(data)} 캔들)")
        return data
        
    except Exception as e:
        print(f"수집 실패 {symbol}: {e}")
        return []


def save_data(symbol: str, data: list, interval: str = "5m"):
    """데이터 저장"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    
    filename = DATA_DIR / f"{symbol}_{interval}_{datetime.now().strftime('%Y%m%d')}.json"
    
    with open(filename, 'w') as f:
        json.dump({
            "symbol": symbol,
            "interval": interval,
            "fetched_at": datetime.now().isoformat(),
            "count": len(data),
            "data": data
        }, f, indent=2)
    
    print(f"저장 완료: {filename}")
    return filename


def load_data(filepath: str) -> list:
    """저장된 데이터 로드"""
    with open(filepath, 'r') as f:
        content = json.load(f)
    return content.get("data", [])


if __name__ == "__main__":
    print("=" * 50)
    print("OHLCV 데이터 수집기")
    print("=" * 50)
    
    if not HAS_YFINANCE:
        print("\n설치 명령어:")
        print("  pip install yfinance")
        exit(1)
    
    # 나스닥, 골드, 비트코인 데이터 수집
    for symbol in ["NAS100", "GOLD", "BTC"]:
        print(f"\n[{symbol}] 수집 중...")
        data = fetch_data(symbol, interval="5m", days=5)
        if data:
            save_data(symbol, data, "5m")
