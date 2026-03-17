"""
MT5 연동 모듈
인피녹스 MT5 데모 계정 연결 및 거래 실행

주의: Windows 환경에서만 실행 가능
Mac에서는 Wine/VPS 필요
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any

# MT5 패키지는 Windows에서만 작동
try:
    import MetaTrader5 as mt5
    HAS_MT5 = True
except ImportError:
    HAS_MT5 = False
    print("⚠️ MetaTrader5 패키지 없음 (Windows 전용)")


CONFIG_PATH = Path(__file__).parent.parent.parent / "config" / ".mt5_credentials.json"


def load_credentials() -> Dict[str, Any]:
    """자격 증명 로드"""
    with open(CONFIG_PATH, 'r') as f:
        return json.load(f)


def connect() -> bool:
    """MT5 터미널 연결"""
    if not HAS_MT5:
        print("❌ MT5 패키지가 설치되지 않음")
        return False
    
    creds = load_credentials()
    
    # MT5 초기화
    if not mt5.initialize():
        print(f"❌ MT5 초기화 실패: {mt5.last_error()}")
        return False
    
    # 로그인
    authorized = mt5.login(
        login=creds["login"],
        password=creds["password"],
        server=creds["server"]
    )
    
    if authorized:
        account_info = mt5.account_info()
        print(f"✅ 연결 성공")
        print(f"   계정: {account_info.login}")
        print(f"   서버: {account_info.server}")
        print(f"   잔고: ${account_info.balance:.2f}")
        return True
    else:
        print(f"❌ 로그인 실패: {mt5.last_error()}")
        return False


def disconnect():
    """MT5 연결 해제"""
    if HAS_MT5:
        mt5.shutdown()
        print("✅ MT5 연결 해제")


def get_account_info() -> Optional[Dict]:
    """계정 정보 조회"""
    if not HAS_MT5:
        return None
    
    info = mt5.account_info()
    if info is None:
        return None
    
    return {
        "login": info.login,
        "server": info.server,
        "balance": info.balance,
        "equity": info.equity,
        "margin": info.margin,
        "free_margin": info.margin_free,
        "leverage": info.leverage,
        "currency": info.currency
    }


def get_symbol_info(symbol: str) -> Optional[Dict]:
    """심볼 정보 조회"""
    if not HAS_MT5:
        return None
    
    info = mt5.symbol_info(symbol)
    if info is None:
        return None
    
    return {
        "symbol": info.name,
        "bid": info.bid,
        "ask": info.ask,
        "spread": info.spread,
        "digits": info.digits,
        "volume_min": info.volume_min,
        "volume_max": info.volume_max,
        "volume_step": info.volume_step
    }


def place_order(
    symbol: str,
    order_type: str,  # 'buy' or 'sell'
    volume: float,
    stop_loss: float = None,
    take_profit: float = None,
    comment: str = "kimjiksun"
) -> Optional[Dict]:
    """
    주문 실행
    
    Args:
        symbol: 심볼 (예: "NAS100", "XAUUSD")
        order_type: 'buy' 또는 'sell'
        volume: 거래량 (lots)
        stop_loss: 손절가
        take_profit: 익절가
        comment: 주문 코멘트
    
    Returns:
        주문 결과 dict 또는 None
    """
    if not HAS_MT5:
        return None
    
    # 심볼 정보
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        print(f"❌ 심볼 {symbol} 없음")
        return None
    
    if not symbol_info.visible:
        if not mt5.symbol_select(symbol, True):
            print(f"❌ 심볼 {symbol} 활성화 실패")
            return None
    
    # 주문 타입
    if order_type.lower() == 'buy':
        trade_type = mt5.ORDER_TYPE_BUY
        price = mt5.symbol_info_tick(symbol).ask
    else:
        trade_type = mt5.ORDER_TYPE_SELL
        price = mt5.symbol_info_tick(symbol).bid
    
    # 주문 요청
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": volume,
        "type": trade_type,
        "price": price,
        "deviation": 20,
        "magic": 202602,
        "comment": comment,
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_IOC,
    }
    
    if stop_loss:
        request["sl"] = stop_loss
    if take_profit:
        request["tp"] = take_profit
    
    # 주문 실행
    result = mt5.order_send(request)
    
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"❌ 주문 실패: {result.comment}")
        return None
    
    return {
        "order_id": result.order,
        "deal": result.deal,
        "volume": result.volume,
        "price": result.price,
        "comment": result.comment
    }


def close_position(ticket: int) -> bool:
    """포지션 청산"""
    if not HAS_MT5:
        return False
    
    position = mt5.positions_get(ticket=ticket)
    if not position:
        print(f"❌ 포지션 {ticket} 없음")
        return False
    
    position = position[0]
    
    # 반대 방향 주문
    if position.type == mt5.ORDER_TYPE_BUY:
        trade_type = mt5.ORDER_TYPE_SELL
        price = mt5.symbol_info_tick(position.symbol).bid
    else:
        trade_type = mt5.ORDER_TYPE_BUY
        price = mt5.symbol_info_tick(position.symbol).ask
    
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": position.symbol,
        "volume": position.volume,
        "type": trade_type,
        "position": ticket,
        "price": price,
        "deviation": 20,
        "magic": 202602,
        "comment": "close",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_IOC,
    }
    
    result = mt5.order_send(request)
    return result.retcode == mt5.TRADE_RETCODE_DONE


def get_positions() -> list:
    """오픈 포지션 조회"""
    if not HAS_MT5:
        return []
    
    positions = mt5.positions_get()
    if positions is None:
        return []
    
    return [{
        "ticket": p.ticket,
        "symbol": p.symbol,
        "type": "buy" if p.type == 0 else "sell",
        "volume": p.volume,
        "price_open": p.price_open,
        "price_current": p.price_current,
        "sl": p.sl,
        "tp": p.tp,
        "profit": p.profit,
        "time": datetime.fromtimestamp(p.time).isoformat()
    } for p in positions]


# 심볼 매핑 (인피녹스)
SYMBOL_MAP = {
    "NAS100": "USTEC",      # 나스닥
    "NASDAQ": "USTEC",
    "GOLD": "XAUUSD",       # 골드
    "XAUUSD": "XAUUSD",
    "BTC": "BTCUSD",        # 비트코인
    "BTCUSD": "BTCUSD",
}


def normalize_symbol(symbol: str) -> str:
    """심볼명 정규화"""
    return SYMBOL_MAP.get(symbol.upper(), symbol)


if __name__ == "__main__":
    print("=" * 50)
    print("MT5 연동 테스트")
    print("=" * 50)
    
    if not HAS_MT5:
        print("\n⚠️ Windows 환경이 아닙니다.")
        print("MT5 연동을 위해 다음 옵션 중 하나를 선택하세요:")
        print("  1. Windows VPS 사용")
        print("  2. Parallels/UTM으로 Windows 가상화")
        print("  3. Wine으로 MT5 실행 시도")
    else:
        if connect():
            print("\n계정 정보:")
            info = get_account_info()
            for k, v in info.items():
                print(f"  {k}: {v}")
            
            print("\n심볼 확인:")
            for symbol in ["USTEC", "XAUUSD", "BTCUSD"]:
                sym_info = get_symbol_info(symbol)
                if sym_info:
                    print(f"  {symbol}: bid={sym_info['bid']}, ask={sym_info['ask']}")
            
            disconnect()
