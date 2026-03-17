"""
MT5 테스트 주문
"""
import MetaTrader5 as mt5

def main():
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    symbol = 'XAUUSD'
    
    # 심볼 정보
    info = mt5.symbol_info(symbol)
    if info is None:
        print(f"심볼 {symbol} 없음")
        mt5.shutdown()
        return
    
    print(f"심볼: {info.name}")
    print(f"거래모드: {info.trade_mode}")
    print(f"최소랏: {info.volume_min}")
    print(f"자릿수: {info.digits}")
    
    # 현재가
    tick = mt5.symbol_info_tick(symbol)
    if tick is None:
        print("틱 데이터 없음")
        mt5.shutdown()
        return
    
    print(f"bid: {tick.bid}, ask: {tick.ask}")
    
    # 테스트 주문 (최소 랏)
    request = {
        'action': mt5.TRADE_ACTION_DEAL,
        'symbol': symbol,
        'volume': info.volume_min,
        'type': mt5.ORDER_TYPE_BUY,
        'price': tick.ask,
        'sl': round(tick.ask - 50, info.digits),
        'deviation': 20,
        'magic': 123456,
        'comment': 'test_order',
        'type_time': mt5.ORDER_TIME_GTC,
        'type_filling': mt5.ORDER_FILLING_IOC,
    }
    
    print(f"\n주문 요청: {request}")
    
    result = mt5.order_send(request)
    
    print(f"\n결과: {result}")
    
    if result is None:
        print("ERROR: result is None!")
        print(f"마지막 에러: {mt5.last_error()}")
    elif result.retcode == mt5.TRADE_RETCODE_DONE:
        print("SUCCESS: 주문 체결!")
        print(f"티켓: {result.order}")
    else:
        print(f"FAILED: {result.comment}")
        print(f"retcode: {result.retcode}")
    
    mt5.shutdown()

if __name__ == "__main__":
    main()
