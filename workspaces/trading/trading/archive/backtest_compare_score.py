"""
시그널 점수 비교 백테스트
min_score: 3 vs 4
"""

import MetaTrader5 as mt5
import numpy as np
from backtest_ktr_v7 import BacktesterV7

def compare_min_scores():
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    symbols = ["NAS100", "XAUUSD", "BTCUSD"]
    days = 90
    
    print("="*70)
    print("시그널 점수 비교: 3/7 vs 4/7")
    print("="*70)
    
    results = {'score3': {}, 'score4': {}}
    
    # min_score = 3
    print("\n[min_score=3] 3개 이상 충족 시 진입")
    for symbol in symbols:
        mt5.symbol_select(symbol, True)
        bt = BacktesterV7(min_score=3)
        r = bt.run(symbol, days)
        if r:
            results['score3'][symbol] = r
    
    # min_score = 4 (기본값)
    print("\n[min_score=4] 4개 이상 충족 시 진입 (기본)")
    for symbol in symbols:
        mt5.symbol_select(symbol, True)
        bt = BacktesterV7(min_score=4)
        r = bt.run(symbol, days)
        if r:
            results['score4'][symbol] = r
    
    # 비교
    print("\n" + "="*70)
    print("비교 요약")
    print("="*70)
    print(f"{'심볼':<10} {'점수':<8} {'거래':<6} {'승률':<8} {'손익':<12} {'PF':<6} {'MDD':<8}")
    print("-"*70)
    
    for symbol in symbols:
        for score_key, label in [('score3', '3/7'), ('score4', '4/7')]:
            if symbol in results[score_key]:
                r = results[score_key][symbol]
                print(f"{symbol if score_key=='score3' else '':<10} {label:<8} "
                      f"{r['total_trades']:<6} {r['win_rate']:.1f}%   "
                      f"${r['total_pnl_usd']:>+8.0f}   {r['profit_factor']:.2f}   "
                      f"{r['max_drawdown']:.1f}%")
        print()
    
    # 총합
    print("-"*70)
    for score_key, label in [('score3', '3/7'), ('score4', '4/7')]:
        total_pnl = sum(r['total_pnl_usd'] for r in results[score_key].values())
        total_trades = sum(r['total_trades'] for r in results[score_key].values())
        avg_wr = np.mean([r['win_rate'] for r in results[score_key].values()])
        avg_pf = np.mean([r['profit_factor'] for r in results[score_key].values()])
        print(f"{'총합':<10} {label:<8} {total_trades:<6} {avg_wr:.1f}%   "
              f"${total_pnl:>+8.0f}   {avg_pf:.2f}")
    
    mt5.shutdown()


if __name__ == "__main__":
    compare_min_scores()
