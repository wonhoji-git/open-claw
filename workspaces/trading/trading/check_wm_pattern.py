"""
W/M 패턴 현재 상태 체크
- 각 심볼별 W바텀/M탑 패턴 감지 여부
- 완성도, 넥라인, 목표가 표시
"""

import MetaTrader5 as mt5
import pandas as pd
from datetime import datetime, timedelta
import sys
sys.path.append('src')

from strategies.wm_strategy import WMPatternStrategy

SYMBOLS = ['NAS100', 'XAUUSD', 'BTCUSD', 'USOUSD', 'EURUSD']


def main():
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    print("=" * 70)
    print("W/M 패턴 현재 상태 체크")
    print(f"시간: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)
    
    strategy = WMPatternStrategy(enabled=True)
    current_time = datetime.utcnow()
    
    for symbol in SYMBOLS:
        print(f"\n[{symbol}]")
        
        # 시그널 스캔
        signal = strategy.scan(symbol, current_time)
        
        if signal:
            print(f"  ✅ 시그널 발생!")
            print(f"     방향: {signal.direction.upper()}")
            print(f"     TF: {signal.tf}")
            print(f"     진입: {signal.entry_price:.2f}")
            print(f"     손절: {signal.sl_price:.2f}")
            print(f"     익절: {signal.tp_price:.2f}")
            print(f"     근거: {signal.reason}")
            if signal.extra:
                print(f"     상세: {signal.extra}")
        else:
            # M5 데이터로 패턴 체크
            df = strategy.get_m5_data(symbol, 100)
            if df is None or len(df) < 50:
                print(f"  ❌ 데이터 부족")
                continue
            
            # 패턴 감지
            direction, entry_price, pattern_info = strategy.detect_pattern(df)
            
            if direction != "none" and pattern_info:
                pattern_type = pattern_info.get('pattern', 'unknown')
                if pattern_type == 'w_bottom':
                    print(f"  📊 W바텀 형성 중 [M5]")
                elif pattern_type == 'm_top':
                    print(f"  📊 M탑 형성 중 [M5]")
                else:
                    print(f"  📊 패턴 감지: {pattern_type}")
                
                print(f"     방향: {direction.upper()}")
                print(f"     진입가: {entry_price:.2f}")
                
                if 'low1' in pattern_info:
                    print(f"     저점1: {pattern_info['low1']:.2f}")
                if 'low2' in pattern_info:
                    print(f"     저점2: {pattern_info['low2']:.2f}")
                if 'high1' in pattern_info:
                    print(f"     고점1: {pattern_info['high1']:.2f}")
                if 'high2' in pattern_info:
                    print(f"     고점2: {pattern_info['high2']:.2f}")
                if 'neckline' in pattern_info:
                    print(f"     넥라인: {pattern_info['neckline']:.2f}")
                if 'target' in pattern_info:
                    print(f"     목표가: {pattern_info['target']:.2f}")
            else:
                print(f"  ❌ 패턴 없음")
    
    print("\n" + "=" * 70)
    
    # 전략 상태 확인
    print("\n[전략 상태]")
    print(f"  활성화: {'✅' if strategy.enabled else '❌'}")
    print(f"  활성 거래: {strategy.active_trades}")
    print(f"  쿨다운 심볼: {list(strategy.cooldown.keys())}")
    
    mt5.shutdown()


if __name__ == "__main__":
    main()
