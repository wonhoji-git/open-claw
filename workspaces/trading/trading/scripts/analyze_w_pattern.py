"""W패턴 거래 심층 분석"""
import sys
from io import StringIO
import MetaTrader5 as mt5
from backtest_ktr_v13 import BacktesterV13

mt5.initialize()

print("=" * 70)
print("W패턴/M탑 거래 심층 분석")
print("=" * 70)
print("백테스트 실행 중... (출력 숨김)")

symbols = ["NAS100", "BTCUSD", "XAUUSD", "EURUSD", "USOUSD"]
w_bottom_trades = []
m_top_trades = []

for symbol in symbols:
    mt5.symbol_select(symbol, True)
    bt = BacktesterV13()
    
    # 백테스트 출력 숨기기
    old_stdout = sys.stdout
    sys.stdout = StringIO()
    result = bt.run(symbol, 30)  # 빠른 테스트용 (60일은 주석 해제)
    sys.stdout = old_stdout
    
    print(f"  {symbol} 완료")
    
    if result and 'trades' in result:
        for trade in result['trades']:
            if trade.entry_reason == 'W바텀':
                w_bottom_trades.append(trade)
            elif trade.entry_reason == 'M탑':
                m_top_trades.append(trade)

def analyze_trades(trades, name):
    if not trades:
        print(f"\n{name}: 거래 없음")
        return
    
    wins = [t for t in trades if t.pnl > 0]
    losses = [t for t in trades if t.pnl <= 0]
    
    total_win = sum(t.pnl for t in wins)
    total_loss = sum(t.pnl for t in losses)
    avg_win = total_win / len(wins) if wins else 0
    avg_loss = total_loss / len(losses) if losses else 0
    
    print(f"\n{'='*70}")
    print(f"{name} 분석 ({len(trades)}거래)")
    print(f"{'='*70}")
    print(f"승: {len(wins)} | 패: {len(losses)} | 승률: {len(wins)/len(trades)*100:.1f}%")
    print(f"총 이익: ${total_win:+.0f} | 총 손실: ${total_loss:+.0f}")
    print(f"평균 이익: ${avg_win:+.0f} | 평균 손실: ${avg_loss:+.0f}")
    print(f"손익비 (평균이익/평균손실): {abs(avg_win/avg_loss):.2f}" if avg_loss != 0 else "")
    
    # 청산 사유별 분석
    print(f"\n--- 청산 사유별 ---")
    exit_reasons = {}
    for t in trades:
        r = t.exit_reason
        if r not in exit_reasons:
            exit_reasons[r] = {'count': 0, 'pnl': 0, 'wins': 0}
        exit_reasons[r]['count'] += 1
        exit_reasons[r]['pnl'] += t.pnl
        if t.pnl > 0:
            exit_reasons[r]['wins'] += 1
    
    for reason, stats in sorted(exit_reasons.items(), key=lambda x: x[1]['count'], reverse=True):
        wr = stats['wins'] / stats['count'] * 100 if stats['count'] > 0 else 0
        print(f"  {reason}: {stats['count']}건 | 승률 {wr:.0f}% | ${stats['pnl']:+.0f}")
    
    # 이익 vs 손실 거래 상세
    print(f"\n--- 이익 거래 상세 (상위 5개) ---")
    for t in sorted(wins, key=lambda x: x.pnl, reverse=True)[:5]:
        print(f"  {t.symbol} | ${t.pnl:+.0f} | {t.exit_reason} | 진입:{t.entry_time.strftime('%m/%d %H:%M')}")
    
    print(f"\n--- 손실 거래 상세 (상위 5개) ---")
    for t in sorted(losses, key=lambda x: x.pnl)[:5]:
        print(f"  {t.symbol} | ${t.pnl:+.0f} | {t.exit_reason} | 진입:{t.entry_time.strftime('%m/%d %H:%M')}")
    
    # 심볼별 분석
    print(f"\n--- 심볼별 ---")
    by_symbol = {}
    for t in trades:
        if t.symbol not in by_symbol:
            by_symbol[t.symbol] = {'count': 0, 'pnl': 0, 'wins': 0}
        by_symbol[t.symbol]['count'] += 1
        by_symbol[t.symbol]['pnl'] += t.pnl
        if t.pnl > 0:
            by_symbol[t.symbol]['wins'] += 1
    
    for symbol, stats in sorted(by_symbol.items(), key=lambda x: x[1]['pnl'], reverse=True):
        wr = stats['wins'] / stats['count'] * 100 if stats['count'] > 0 else 0
        print(f"  {symbol}: {stats['count']}건 | 승률 {wr:.0f}% | ${stats['pnl']:+.0f}")

analyze_trades(w_bottom_trades, "W바텀 (1차+추가)")
analyze_trades(m_top_trades, "M탑 (1차+추가)")

mt5.shutdown()
