"""W패턴/박스 거래 손익 분석"""
import MetaTrader5 as mt5
from backtest_ktr_v13 import BacktesterV13

mt5.initialize()

print("=" * 70)
print("W패턴/박스 거래 분석")
print("=" * 70)

symbols = ["NAS100", "BTCUSD", "XAUUSD", "EURUSD", "USOUSD"]
all_trades = []

for symbol in symbols:
    mt5.symbol_select(symbol, True)
    bt = BacktesterV13()
    result = bt.run(symbol, 60)  # 60일
    
    if result and 'trades' in result:
        for trade in result['trades']:
            all_trades.append(trade)

# W패턴/박스 분석
w_pattern_trades = [t for t in all_trades if 'W바텀' in t.reason or 'M탑' in t.reason]
box_trades = [t for t in all_trades if '박스' in t.reason.lower()]

print(f"\n=== W패턴 거래 ({len(w_pattern_trades)}건) ===")
if w_pattern_trades:
    wins = [t for t in w_pattern_trades if t.pnl > 0]
    losses = [t for t in w_pattern_trades if t.pnl <= 0]
    total_pnl = sum(t.pnl for t in w_pattern_trades)
    avg_win = sum(t.pnl for t in wins) / len(wins) if wins else 0
    avg_loss = sum(t.pnl for t in losses) / len(losses) if losses else 0
    
    print(f"  승: {len(wins)} / 패: {len(losses)}")
    print(f"  승률: {len(wins)/len(w_pattern_trades)*100:.1f}%")
    print(f"  총 손익: ${total_pnl:+.0f}")
    print(f"  평균 이익: ${avg_win:+.0f}")
    print(f"  평균 손실: ${avg_loss:+.0f}")
    
    print("\n  상세:")
    for t in w_pattern_trades[:10]:
        print(f"    {t.symbol} {t.direction} {t.reason} | ${t.pnl:+.0f} | {t.exit_reason}")

print(f"\n=== 박스 거래 ({len(box_trades)}건) ===")
if box_trades:
    wins = [t for t in box_trades if t.pnl > 0]
    losses = [t for t in box_trades if t.pnl <= 0]
    total_pnl = sum(t.pnl for t in box_trades)
    avg_win = sum(t.pnl for t in wins) / len(wins) if wins else 0
    avg_loss = sum(t.pnl for t in losses) / len(losses) if losses else 0
    
    print(f"  승: {len(wins)} / 패: {len(losses)}")
    print(f"  승률: {len(wins)/len(box_trades)*100:.1f}%")
    print(f"  총 손익: ${total_pnl:+.0f}")
    print(f"  평균 이익: ${avg_win:+.0f}")
    print(f"  평균 손실: ${avg_loss:+.0f}")
    
    print("\n  상세:")
    for t in box_trades[:10]:
        print(f"    {t.symbol} {t.direction} {t.reason} | ${t.pnl:+.0f} | {t.exit_reason}")

# 트레일링 분석
print(f"\n=== 청산 사유 분석 ===")
exit_reasons = {}
for t in all_trades:
    reason = t.exit_reason
    if reason not in exit_reasons:
        exit_reasons[reason] = {'count': 0, 'pnl': 0}
    exit_reasons[reason]['count'] += 1
    exit_reasons[reason]['pnl'] += t.pnl

for reason, stats in sorted(exit_reasons.items(), key=lambda x: x[1]['count'], reverse=True):
    print(f"  {reason}: {stats['count']}건 | ${stats['pnl']:+.0f}")

mt5.shutdown()
