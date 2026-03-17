"""W패턴 거래 필터링 디버그"""
import sys
from io import StringIO
import MetaTrader5 as mt5
from datetime import datetime, timedelta
from backtest_ktr_v13 import BacktesterV13

mt5.initialize()

# 백테스트 클래스 상속해서 디버그 추가
class DebugBacktester(BacktesterV13):
    def __init__(self):
        super().__init__()
        self.w_debug = []
    
    def run_debug(self, symbol, days=60):
        """W패턴 디버그용 실행"""
        end = datetime.now()
        start = end - timedelta(days=days)
        
        # 데이터 로드
        m5_df = self.load_data(symbol, 'M5', start, end)
        h1_df = self.load_data(symbol, 'H1', start, end)
        
        if m5_df is None or h1_df is None:
            print(f"{symbol}: 데이터 없음")
            return
        
        session_starts_utc = {'asia': 0, 'europe': 7, 'us': 13}
        
        # H1 캔들마다 체크
        for i in range(50, len(h1_df)):
            current_time = h1_df.index[i]
            session = self.get_session(current_time)
            session_start_hour = session_starts_utc.get(session, 13)
            current_hour = current_time.hour
            
            # 장초반 체크
            is_session_early = (current_hour == session_start_hour) or \
                              (current_hour == (session_start_hour + 1) % 24 and current_time.minute < 1)
            
            if not is_session_early:
                continue
            
            # W패턴 감지
            result = self.detect_w_pattern(m5_df, current_time)
            pattern, neckline, is_1b, pattern_low, pattern_high = result
            
            if pattern != "none" and is_1b:
                # MA22 방향
                big_analysis = self.analyze_big_tf(h1_df, current_time)
                ma22_dir = big_analysis.ma22_direction if big_analysis else "flat"
                
                # 필터 체크
                if pattern == "double_bottom":
                    direction = "long"
                    sl_price = pattern_low
                    passes_ma22 = ma22_dir != "down"
                else:
                    direction = "short"
                    sl_price = pattern_high
                    passes_ma22 = ma22_dir != "up"
                
                current_price = m5_df[m5_df.index <= current_time]['close'].iloc[-1]
                ktr = abs(current_price - sl_price)
                
                # BB 목표
                big_data = h1_df[h1_df.index <= current_time].tail(30)
                bb_basis = big_data['close'].rolling(20).mean().iloc[-1]
                bb_std = big_data['close'].rolling(20).std().iloc[-1]
                
                if direction == "long":
                    tp = bb_basis + 2 * bb_std
                    reward = tp - current_price
                    risk = current_price - sl_price
                else:
                    tp = bb_basis - 2 * bb_std
                    reward = current_price - tp
                    risk = sl_price - current_price
                
                rr = reward / risk if risk > 0 else 0
                
                self.w_debug.append({
                    'time': current_time,
                    'pattern': pattern,
                    'direction': direction,
                    'price': current_price,
                    'sl': sl_price,
                    'tp': tp,
                    'ktr': ktr,
                    'rr': rr,
                    'ma22': ma22_dir,
                    'passes_ma22': passes_ma22,
                    'passes_rr': rr >= 0.5,
                })
        
        return self.w_debug

bt = DebugBacktester()
debug_data = bt.run_debug("BTCUSD", 60)

print("=" * 80)
print("W패턴 거래 필터링 디버그")
print("=" * 80)

if debug_data:
    print(f"\n총 {len(debug_data)}개 W패턴 감지 (장초반 + is_1b)")
    print("\n상세:")
    for d in debug_data[:10]:
        status = "✅" if d['passes_ma22'] and d['passes_rr'] else "❌"
        print(f"\n{d['time']} | {d['pattern']} | {d['direction']}")
        print(f"  가격: {d['price']:.2f} | SL: {d['sl']:.2f} | TP: {d['tp']:.2f}")
        print(f"  손익비: {d['rr']:.2f} {'✅' if d['passes_rr'] else '❌ (<0.5)'}")
        print(f"  MA22: {d['ma22']} {'✅' if d['passes_ma22'] else '❌'}")
        print(f"  결과: {status}")
else:
    print("W패턴 없음")

mt5.shutdown()
