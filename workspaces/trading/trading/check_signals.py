"""
v16 시그널 모니터링 - 라이브 모듈 직접 호출
ktr_strategy.py의 KTRStrategy 클래스 사용
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import MetaTrader5 as mt5
from datetime import datetime
from src.strategies.ktr_strategy import KTRStrategy, load_tf_override


def main():
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    # 라이브와 동일한 KTRStrategy 인스턴스
    strategy = KTRStrategy(enabled=True)
    tf_override = load_tf_override()
    
    print("=" * 80)
    print(f"v16 시그널 모니터링 (라이브 모듈) - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 80)
    
    for symbol, tfs in tf_override.items():
        mt5.symbol_select(symbol, True)
        print(f"\n[{symbol}]")
        print("-" * 60)
        
        for tf in tfs:
            df = strategy.get_ohlcv(symbol, tf, 200)
            if df is None or len(df) < 50:
                print(f"  {tf}: 데이터 없음")
                continue
            
            # 각 조건 체크 (라이브와 동일한 메서드)
            bb_ok, bb_dir = strategy.check_bb_touch(df)
            sr_ok, sr_dir, sr_level = strategy.check_sr(df)
            trend_ok, trend_dir = strategy.check_trend(df)
            
            # KTR 계산 (라이브와 동일한 메서드)
            ktr, ktr_long = strategy.calculate_ktr(df)
            volatility = "높음(L3~L6)" if ktr > ktr_long else "정상(L1~L6)"
            
            # 시그널 판정 (라이브와 동일한 메서드)
            signal_dir, signal_reason = strategy.check_signal(df)
            
            # 아이콘
            bb_icon = "✅" if bb_ok else "❌"
            sr_icon = "✅" if sr_ok else "❌"
            trend_icon = "✅" if trend_ok else "❌"
            
            # 방향 표시
            bb_text = f"({bb_dir})" if bb_ok else ""
            sr_text = f"({sr_dir})" if sr_ok else ""
            trend_text = f"({trend_dir})" if trend_ok else ""
            
            signal_text = ""
            if signal_dir != "none":
                signal_text = f" ⭐ {signal_dir.upper()} 시그널!"
            
            print(f"  {tf}: 더{bb_icon}{bb_text} 지{sr_icon}{sr_text} 추{trend_icon}{trend_text}{signal_text}")
            
            # 상세 정보
            price = df['close'].iloc[-1]
            last = df.iloc[-1]
            
            # BB 상세
            bb1_basis = df['close'].rolling(20).mean().iloc[-1]
            bb1_std = df['close'].rolling(20).std().iloc[-1]
            bb1_upper = bb1_basis + 2 * bb1_std
            bb1_lower = bb1_basis - 2 * bb1_std
            
            bb2_basis = df['open'].rolling(4).mean().iloc[-1]
            bb2_std = df['open'].rolling(4).std().iloc[-1]
            bb2_upper = bb2_basis + 4 * bb2_std
            bb2_lower = bb2_basis - 4 * bb2_std
            
            dist_bb1_lower = (last['low'] - bb1_lower) / bb1_lower * 100
            dist_bb2_lower = (last['low'] - bb2_lower) / bb2_lower * 100
            dist_bb1_upper = (bb1_upper - last['high']) / bb1_upper * 100
            dist_bb2_upper = (bb2_upper - last['high']) / bb2_upper * 100
            
            print(f"       더: BB1 하{dist_bb1_lower:+.2f}% 상{dist_bb1_upper:+.2f}% | BB2 하{dist_bb2_lower:+.2f}% 상{dist_bb2_upper:+.2f}%")
            
            # SR 상세
            if sr_ok:
                print(f"       지: {sr_dir} 레벨 {sr_level:.2f}")
            else:
                print(f"       지: 근처에 S/R 없음")
            
            # 추세 상세
            ma20 = df['close'].rolling(20).mean()
            current_ma = ma20.iloc[-1]
            prev_ma = ma20.iloc[-10] if len(ma20) > 10 else ma20.iloc[0]
            ma_diff = (current_ma - prev_ma) / prev_ma * 100
            price_vs_ma = (price - current_ma) / current_ma * 100
            
            print(f"       추: MA20 {ma_diff:+.2f}%, 가격 MA대비 {price_vs_ma:+.2f}%")
            
            # 심볼별 소수점 자릿수
            if 'EUR' in symbol or 'GBP' in symbol or 'AUD' in symbol:
                ktr_fmt = f"{ktr:.5f}"
            elif 'JPY' in symbol:
                ktr_fmt = f"{ktr:.3f}"
            elif 'XAU' in symbol:
                ktr_fmt = f"{ktr:.2f}"
            elif 'BTC' in symbol:
                ktr_fmt = f"{ktr:.1f}"
            else:
                ktr_fmt = f"{ktr:.2f}"
            
            print(f"       KTR: {ktr_fmt} ({volatility})")
            print()
    
    mt5.shutdown()
    print("=" * 80)
    print("✓ 라이브(ktr_strategy.py)와 동일한 로직으로 체크됨")


if __name__ == "__main__":
    main()
