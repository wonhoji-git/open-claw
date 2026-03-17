"""현재 포지션 및 진입 근거 확인"""
import MetaTrader5 as mt5
from datetime import datetime

if not mt5.initialize():
    print("MT5 초기화 실패")
    exit()

print("=" * 70)
print("현재 포지션 확인")
print("=" * 70)

positions = mt5.positions_get()

if not positions:
    print("열린 포지션 없음")
else:
    for pos in positions:
        symbol = pos.symbol
        direction = "LONG" if pos.type == 0 else "SHORT"
        entry_price = pos.price_open
        current_price = pos.price_current
        sl = pos.sl
        tp = pos.tp
        profit = pos.profit
        volume = pos.volume
        comment = pos.comment
        open_time = datetime.fromtimestamp(pos.time)
        
        # 수익률
        if direction == "LONG":
            pnl_pct = (current_price - entry_price) / entry_price * 100
        else:
            pnl_pct = (entry_price - current_price) / entry_price * 100
        
        print(f"\n{symbol} | {direction}")
        print("-" * 50)
        print(f"  진입: {entry_price:.2f} @ {open_time}")
        print(f"  현재: {current_price:.2f} ({pnl_pct:+.2f}%)")
        print(f"  손절: {sl:.2f}")
        print(f"  익절: {tp:.2f}")
        print(f"  수량: {volume} 랏")
        print(f"  손익: ${profit:.2f}")
        print(f"  코멘트: {comment}")

print("\n" + "=" * 70)
print("미체결 주문")
print("=" * 70)

orders = mt5.orders_get()

if not orders:
    print("미체결 주문 없음")
else:
    for order in orders:
        symbol = order.symbol
        order_type = "BUY_LIMIT" if order.type == 2 else "SELL_LIMIT" if order.type == 3 else str(order.type)
        price = order.price_open
        volume = order.volume_current
        comment = order.comment
        
        print(f"\n{symbol} | {order_type}")
        print(f"  가격: {price:.2f}")
        print(f"  수량: {volume} 랏")
        print(f"  코멘트: {comment}")

mt5.shutdown()
