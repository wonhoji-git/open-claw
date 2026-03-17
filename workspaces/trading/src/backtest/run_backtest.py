"""
김직선 전략 백테스트 실행
"""

import json
import sys
from pathlib import Path
from datetime import datetime

# 상위 경로 추가
sys.path.insert(0, str(Path(__file__).parent))
from strategy import KimJikSunStrategy, Candle

DATA_DIR = Path(__file__).parent.parent.parent / "data"


def load_ohlcv(filepath: str) -> list:
    """JSON 파일에서 OHLCV 로드"""
    with open(filepath, 'r') as f:
        content = json.load(f)
    return content.get("data", [])


def run_backtest(symbol: str, data_file: str = None):
    """백테스트 실행"""
    
    # 데이터 파일 찾기
    if data_file:
        filepath = Path(data_file)
    else:
        files = list(DATA_DIR.glob(f"{symbol}_5m_*.json"))
        if not files:
            print(f"데이터 없음: {symbol}")
            return None
        filepath = sorted(files)[-1]  # 최신 파일
    
    print(f"\n{'='*60}")
    print(f"백테스트: {symbol}")
    print(f"데이터: {filepath.name}")
    print(f"{'='*60}")
    
    # 데이터 로드
    ohlcv = load_ohlcv(filepath)
    print(f"캔들 수: {len(ohlcv)}")
    
    if not ohlcv:
        print("데이터 없음")
        return None
    
    # 전략 초기화
    strategy = KimJikSunStrategy(
        bb1_period=20,
        bb1_mult=2.0,
        bb2_period=4,
        bb2_mult=4.0,
        rr_ratio=5.0,
        lookback=20,
        tolerance_pct=0.3
    )
    
    # 백테스트 실행
    for candle_data in ohlcv:
        candle = Candle(
            timestamp=datetime.fromisoformat(candle_data["timestamp"].replace("Z", "+00:00")),
            open=candle_data["open"],
            high=candle_data["high"],
            low=candle_data["low"],
            close=candle_data["close"],
            volume=candle_data.get("volume", 0)
        )
        strategy.on_candle(candle)
    
    # 결과 출력
    stats = strategy.get_stats()
    
    print(f"\n{'='*40}")
    print("결과")
    print(f"{'='*40}")
    
    for key, value in stats.items():
        print(f"  {key}: {value}")
    
    # 거래 내역
    if strategy.trades:
        print(f"\n최근 거래 (최대 10개):")
        print("-" * 60)
        for trade in strategy.trades[-10:]:
            arrow = "↑" if trade.direction == "long" else "↓"
            result = "✓" if trade.status == "win" else "✗"
            print(f"  {result} {arrow} {trade.entry_time.strftime('%m/%d %H:%M')} "
                  f"@ {trade.entry_price:.2f} → {trade.exit_price:.2f} "
                  f"({'+' if trade.pnl > 0 else ''}{trade.pnl:.2f})")
    
    return stats


def main():
    """메인 함수"""
    print("\n" + "=" * 60)
    print("김직선 WB 전략 백테스트")
    print("=" * 60)
    
    results = {}
    
    for symbol in ["NAS100", "GOLD", "BTC"]:
        stats = run_backtest(symbol)
        if stats:
            results[symbol] = stats
    
    # 종합 결과
    if results:
        print("\n" + "=" * 60)
        print("종합 결과")
        print("=" * 60)
        
        total_trades = sum(r.get("total_trades", 0) for r in results.values())
        total_wins = sum(r.get("wins", 0) for r in results.values())
        
        print(f"\n총 거래: {total_trades}")
        print(f"총 승리: {total_wins}")
        if total_trades > 0:
            print(f"종합 승률: {total_wins/total_trades*100:.1f}%")
        
        print("\n심볼별 요약:")
        for symbol, stats in results.items():
            print(f"  {symbol}: {stats.get('total_trades', 0)} trades, "
                  f"WR {stats.get('win_rate', 'N/A')}, "
                  f"PnL {stats.get('total_pnl', 0)}")


if __name__ == "__main__":
    main()
