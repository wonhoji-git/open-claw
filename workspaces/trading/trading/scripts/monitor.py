"""
김직선 전략 실시간 모니터링
5분마다 자동 분석 + 텔레그램 알림
"""

import MetaTrader5 as mt5
import pandas as pd
import time
import requests
from datetime import datetime

import sys
sys.path.append('src')
from strategy.detector import KimJikseonDetector, Signal


# 텔레그램 설정 (나중에 config에서 읽어올 수 있음)
TELEGRAM_BOT_TOKEN = ""  # 봇 토큰
TELEGRAM_CHAT_ID = ""    # 채팅 ID


def send_telegram(message: str):
    """텔레그램 메시지 전송"""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return False
    
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    data = {"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "HTML"}
    
    try:
        requests.post(url, data=data, timeout=10)
        return True
    except:
        return False


def get_ohlcv(symbol: str, timeframe: int, bars: int = 200) -> pd.DataFrame:
    """MT5에서 OHLCV 데이터 가져오기"""
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, bars)
    if rates is None:
        return None
    
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df = df.rename(columns={'tick_volume': 'volume'})
    return df


def format_signal(symbol: str, signal, price_info: dict) -> str:
    """시그널 메시지 포맷"""
    checks_str = " ".join([
        f"✓{c.name}" if c.passed else f"✗{c.name}"
        for c in signal.checks
    ])
    
    msg = f"""
<b>🚨 {signal.signal.value.upper()} 시그널: {symbol}</b>

{checks_str} ({signal.score}/7)

현재가: {signal.price:.2f}
스프레드: {price_info.get('spread', 0):.1f}
시간: {datetime.now().strftime('%H:%M:%S')}

<b>체크 상세:</b>
"""
    for c in signal.checks:
        status = "✅" if c.passed else "⬜"
        msg += f"{status} {c.name}: {c.description}\n"
    
    return msg


def monitor_loop(symbols: list, interval_seconds: int = 300):
    """실시간 모니터링 루프"""
    
    print("=" * 50)
    print("김직선 더캔이지추격깨 실시간 모니터")
    print(f"심볼: {', '.join(symbols)}")
    print(f"간격: {interval_seconds}초")
    print("=" * 50)
    print("Ctrl+C로 종료\n")
    
    # MT5 초기화
    if not mt5.initialize():
        print(f"MT5 초기화 실패: {mt5.last_error()}")
        return
    
    acc = mt5.account_info()
    print(f"계정: {acc.login} | 잔고: {acc.balance}\n")
    
    detector = KimJikseonDetector(min_checks=4)
    timeframe = mt5.TIMEFRAME_M5
    
    # 심볼 활성화
    for symbol in symbols:
        mt5.symbol_select(symbol, True)
    
    last_signals = {}  # 중복 알림 방지
    
    try:
        while True:
            now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            print(f"\n[{now}] 스캔 중...")
            
            for symbol in symbols:
                df = get_ohlcv(symbol, timeframe)
                if df is None:
                    continue
                
                signal = detector.analyze(df)
                
                # 가격 정보
                tick = mt5.symbol_info_tick(symbol)
                price_info = {
                    'bid': tick.bid if tick else 0,
                    'ask': tick.ask if tick else 0,
                    'spread': (tick.ask - tick.bid) if tick else 0
                }
                
                # 결과 출력
                status = "🔴" if signal.signal == Signal.SHORT else "🟢" if signal.signal == Signal.LONG else "⚪"
                print(f"  {status} {symbol}: {signal.score}/7 → {signal.signal.value.upper()}")
                
                # 시그널 발생시 알림
                if signal.signal != Signal.NONE:
                    signal_key = f"{symbol}_{signal.signal.value}"
                    
                    # 같은 시그널 중복 방지 (10분 내)
                    if signal_key not in last_signals or \
                       (datetime.now() - last_signals[signal_key]).seconds > 600:
                        
                        print(f"\n{'='*40}")
                        print(f"*** {signal.signal.value.upper()} 시그널: {symbol} ***")
                        print(detector.get_summary(signal))
                        print(f"{'='*40}\n")
                        
                        # 텔레그램 전송
                        msg = format_signal(symbol, signal, price_info)
                        if send_telegram(msg):
                            print("  → 텔레그램 전송 완료")
                        
                        last_signals[signal_key] = datetime.now()
            
            # 대기
            print(f"\n다음 스캔: {interval_seconds}초 후...")
            time.sleep(interval_seconds)
            
    except KeyboardInterrupt:
        print("\n\n모니터링 종료")
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    symbols = ["NAS100", "XAUUSD", "BTCUSD"]
    monitor_loop(symbols, interval_seconds=300)  # 5분
