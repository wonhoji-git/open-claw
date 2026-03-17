"""미체결 지정가 주문 전체 취소"""
import MetaTrader5 as mt5

mt5.initialize()

MAGIC = 20250209

orders = mt5.orders_get()
if orders:
    print(f"미체결 주문 {len(orders)}개 발견")
    for order in orders:
        if order.magic == MAGIC:
            request = {
                "action": mt5.TRADE_ACTION_REMOVE,
                "order": order.ticket,
            }
            result = mt5.order_send(request)
            if result.retcode == mt5.TRADE_RETCODE_DONE:
                print(f"✅ 취소: {order.symbol} #{order.ticket} {order.type_description} @ {order.price_open}")
            else:
                print(f"❌ 실패: {order.symbol} #{order.ticket} - {result.comment}")
else:
    print("미체결 주문 없음")

mt5.shutdown()
