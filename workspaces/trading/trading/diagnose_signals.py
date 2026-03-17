"""
시그널 진단 스크립트
- 특정 날짜/심볼의 시그널 조건 검증
- 왜 진입이 안 되는지 상세 분석

사용법:
    python diagnose_signals.py                    # 현재 시점
    python diagnose_signals.py --symbol BTCUSD   # 특정 심볼만
    python diagnose_signals.py --all             # 전체 상세 출력
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import argparse
import sys
import os

sys.path.append('src')
from strategies.ktr_strategy import KTRStrategy
from strategies.wm_strategy import WMPatternStrategy
from data.investing_calendar import InvestingCalendar


SYMBOLS = ['NAS100', 'BTCUSD', 'XAUUSD', 'EURUSD', 'USOUSD']


def get_ohlcv(symbol: str, tf, bars: int = 200):
    """OHLCV 데이터 로드"""
    rates = mt5.copy_rates_from_pos(symbol, tf, 0, bars)
    if rates is None or len(rates) < 50:
        return None
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df = df.set_index('time')
    return df


def check_ktr_conditions(symbol: str, tf_str: str = 'H1'):
    """KTR 전략 조건 상세 체크 - 완성된 캔들 기준"""
    tf_map = {
        'M5': mt5.TIMEFRAME_M5, 'M15': mt5.TIMEFRAME_M15,
        'M30': mt5.TIMEFRAME_M30, 'H1': mt5.TIMEFRAME_H1,
        'H2': mt5.TIMEFRAME_H2, 'H4': mt5.TIMEFRAME_H4,
    }
    
    tf = tf_map.get(tf_str, mt5.TIMEFRAME_H1)
    df = get_ohlcv(symbol, tf, 200)
    
    if df is None:
        return {'error': 'No data'}
    
    # 완성된 캔들 (마지막 -2번째)
    completed = df.iloc[-2]
    current = df.iloc[-1]  # 현재 형성 중 (가격 참조용)
    
    result = {
        'tf': tf_str,
        'current_price': current['close'],
        'completed_price': completed['close'],
        'completed_time': df.index[-2],
        'current_time': df.index[-1],
    }
    
    # ===== 더: BB 터치 (완성된 캔들 기준) =====
    bb1_basis = df['close'].rolling(20).mean()
    bb1_std = df['close'].rolling(20).std()
    bb1_upper = bb1_basis + 2 * bb1_std
    bb1_lower = bb1_basis - 2 * bb1_std
    
    bb2_basis = df['open'].rolling(4).mean()
    bb2_std = df['open'].rolling(4).std()
    bb2_upper = bb2_basis + 4 * bb2_std
    bb2_lower = bb2_basis - 4 * bb2_std
    
    # 완성된 캔들 시점의 BB 값
    bb1_u, bb1_l = bb1_upper.iloc[-2], bb1_lower.iloc[-2]
    bb2_u, bb2_l = bb2_upper.iloc[-2], bb2_lower.iloc[-2]
    
    touch_lower = completed['low'] <= bb1_l or completed['low'] <= bb2_l
    touch_upper = completed['high'] >= bb1_u or completed['high'] >= bb2_u
    
    bb_ok = touch_lower or touch_upper
    bb_dir = "long" if touch_lower else ("short" if touch_upper else "none")
    
    result['bb'] = {
        'ok': bb_ok,
        'direction': bb_dir,
        'bb1_upper': round(bb1_u, 2),
        'bb1_lower': round(bb1_l, 2),
        'bb2_upper': round(bb2_u, 2),
        'bb2_lower': round(bb2_l, 2),
        'low': round(completed['low'], 2),
        'high': round(completed['high'], 2),
        'touch_lower': touch_lower,
        'touch_upper': touch_upper,
    }
    
    # ===== 지: 지지/저항 (완성된 캔들 기준) =====
    recent = df.iloc[-31:-1]  # 완성된 캔들 포함 30개
    support_levels = []
    resistance_levels = []
    
    for i in range(2, len(recent) - 2):
        if (recent['low'].iloc[i] < recent['low'].iloc[i-1] and
            recent['low'].iloc[i] < recent['low'].iloc[i-2] and
            recent['low'].iloc[i] < recent['low'].iloc[i+1] and
            recent['low'].iloc[i] < recent['low'].iloc[i+2]):
            support_levels.append(recent['low'].iloc[i])
        
        if (recent['high'].iloc[i] > recent['high'].iloc[i-1] and
            recent['high'].iloc[i] > recent['high'].iloc[i-2] and
            recent['high'].iloc[i] > recent['high'].iloc[i+1] and
            recent['high'].iloc[i] > recent['high'].iloc[i+2]):
            resistance_levels.append(recent['high'].iloc[i])
    
    tolerance = completed['close'] * 0.005
    sr_ok = False
    sr_dir = "none"
    sr_level = 0
    
    for support in support_levels:
        if abs(completed['low'] - support) < tolerance:
            sr_ok = True
            sr_dir = "long"
            sr_level = support
            break
    
    if not sr_ok:
        for resistance in resistance_levels:
            if abs(completed['high'] - resistance) < tolerance:
                sr_ok = True
                sr_dir = "short"
                sr_level = resistance
                break
    
    result['sr'] = {
        'ok': sr_ok,
        'direction': sr_dir,
        'level': round(sr_level, 2) if sr_level else None,
        'support_count': len(support_levels),
        'resistance_count': len(resistance_levels),
        'tolerance': round(tolerance, 2),
    }
    
    # ===== 추: 추세 (완성된 캔들 기준) =====
    ma20 = df['close'].rolling(20).mean()
    current_ma = ma20.iloc[-2]  # 완성된 캔들 시점
    prev_ma = ma20.iloc[-11] if len(ma20) > 11 else ma20.iloc[0]
    price_at_close = completed['close']
    
    trend_ok = False
    trend_dir = "none"
    
    if current_ma > prev_ma and price_at_close > current_ma:
        trend_ok = True
        trend_dir = "long"
    elif current_ma < prev_ma and price_at_close < current_ma:
        trend_ok = True
        trend_dir = "short"
    
    result['trend'] = {
        'ok': trend_ok,
        'direction': trend_dir,
        'ma20': round(current_ma, 2),
        'ma20_prev': round(prev_ma, 2),
        'ma_rising': current_ma > prev_ma,
        'price_above_ma': price_at_close > current_ma,
    }
    
    # ===== 종합 =====
    all_same = bb_dir == sr_dir == trend_dir and bb_dir != "none"
    signal = bb_dir if (bb_ok and sr_ok and trend_ok and all_same) else "none"
    
    result['signal'] = {
        'final': signal,
        'all_ok': bb_ok and sr_ok and trend_ok,
        'all_same_direction': all_same,
        'bb_ok': bb_ok,
        'sr_ok': sr_ok,
        'trend_ok': trend_ok,
    }
    
    # KTR 계산
    ranges = df['high'].tail(20) - df['low'].tail(20)
    ktr = ranges.mean()
    result['ktr'] = round(ktr, 2)
    
    return result


def check_wm_conditions(symbol: str):
    """W/M 패턴 조건 상세 체크"""
    df = get_ohlcv(symbol, mt5.TIMEFRAME_M5, 100)
    
    if df is None:
        return {'error': 'No data'}
    
    current = df.iloc[-1]
    result = {
        'tf': 'M5',
        'current_price': current['close'],
        'time': df.index[-1],
    }
    
    # BB 계산
    bb_basis = df['close'].rolling(20).mean()
    bb_std = df['close'].rolling(20).std()
    bb_lower1 = bb_basis - 2 * bb_std
    
    bb_basis2 = df['open'].rolling(4).mean()
    bb_std2 = df['open'].rolling(4).std()
    bb_lower2 = bb_basis2 - 4 * bb_std2
    
    # Step 1: BB 터치
    bb_touch = current['low'] <= bb_lower1.iloc[-1] or current['low'] <= bb_lower2.iloc[-1]
    result['bb_touch'] = {
        'ok': bb_touch,
        'low': round(current['low'], 2),
        'bb1_lower': round(bb_lower1.iloc[-1], 2),
        'bb2_lower': round(bb_lower2.iloc[-1], 2),
    }
    
    # Step 2: 캔들 패턴 (망치형/도지형)
    open_price = current['open']
    high = current['high']
    low = current['low']
    close = current['close']
    
    body = abs(close - open_price)
    upper_wick = high - max(close, open_price)
    lower_wick = min(close, open_price) - low
    total_range = high - low
    
    is_doji = (body / total_range < 0.15) if total_range > 0 else False
    is_hammer = (lower_wick >= body * 2) and (upper_wick < lower_wick * 0.5) if body > 0 else False
    is_dragonfly = is_doji and (lower_wick > upper_wick * 2) if upper_wick > 0 else False
    
    candle_ok = is_hammer or is_dragonfly or is_doji
    result['candle'] = {
        'ok': candle_ok,
        'is_doji': is_doji,
        'is_hammer': is_hammer,
        'body_ratio': round(body / total_range, 3) if total_range > 0 else 0,
        'lower_wick': round(lower_wick, 2),
        'upper_wick': round(upper_wick, 2),
    }
    
    # Step 3: W패턴 검증
    lows = df['low'].values
    highs = df['high'].values
    current_low = current['low']
    
    # 최근 반등 고점 찾기
    recent_high_idx = None
    recent_high = 0
    for i in range(len(df) - 3, max(len(df) - 15, 5), -1):
        if highs[i] > recent_high:
            recent_high = highs[i]
            recent_high_idx = i
    
    w_pattern_ok = False
    first_low = None
    
    if recent_high_idx is not None:
        # 반등 고점이 현재 저점보다 높은지
        bounce_ok = (recent_high - current_low) / current_low >= 0.005 if current_low > 0 else False
        
        # 첫 번째 저점 찾기
        first_low = float('inf')
        for i in range(recent_high_idx - 2, max(0, recent_high_idx - 15), -1):
            if lows[i] < first_low:
                first_low = lows[i]
        
        if first_low < float('inf'):
            tolerance = first_low * 0.005
            level_match = abs(current_low - first_low) <= tolerance
            w_pattern_ok = bounce_ok and level_match
    
    result['w_pattern'] = {
        'ok': w_pattern_ok,
        'recent_high': round(recent_high, 2) if recent_high else None,
        'first_low': round(first_low, 2) if first_low and first_low < float('inf') else None,
        'current_low': round(current_low, 2),
    }
    
    # 종합
    result['signal'] = {
        'final': 'long' if (bb_touch and candle_ok and w_pattern_ok) else 'none',
        'bb_touch': bb_touch,
        'candle_ok': candle_ok,
        'w_pattern_ok': w_pattern_ok,
    }
    
    return result


def check_economic_events():
    """경제지표 체크"""
    try:
        calendar = InvestingCalendar(avoid_minutes_before=30, avoid_minutes_after=60)
        is_avoid, event_name = calendar.is_high_impact_time()
        return {
            'blocking': is_avoid,
            'event': event_name if is_avoid else None,
        }
    except Exception as e:
        return {'error': str(e)}


def check_session(current_time: datetime):
    """세션 정보"""
    hour = current_time.hour
    
    # UTC 기준
    if 0 <= hour < 7:
        session = 'asia'
    elif 7 <= hour < 13:
        session = 'europe'
    else:
        session = 'us'
    
    # 장초반 체크 (W/M 전략용)
    session_starts = {'asia': 0, 'europe': 7, 'us': 13}
    minutes_since_start = ((hour - session_starts[session]) % 24) * 60 + current_time.minute
    is_early = minutes_since_start < 120
    
    return {
        'session': session,
        'utc_hour': hour,
        'minutes_since_session_start': minutes_since_start,
        'is_session_early': is_early,
    }


def print_ktr_result(symbol: str, result: dict, verbose: bool = False):
    """KTR 결과 출력"""
    if 'error' in result:
        print(f"  ❌ Error: {result['error']}")
        return
    
    sig = result['signal']
    bb = result['bb']
    sr = result['sr']
    tr = result['trend']
    
    # 간단 요약
    bb_icon = "✅" if bb['ok'] else "❌"
    sr_icon = "✅" if sr['ok'] else "❌"
    tr_icon = "✅" if tr['ok'] else "❌"
    
    completed_time = result.get('completed_time', '')
    time_str = completed_time.strftime('%H:%M') if hasattr(completed_time, 'strftime') else str(completed_time)[-8:-3]
    print(f"  [{result['tf']}] 완성봉: {result.get('completed_price', result['current_price']):.2f} ({time_str}) | KTR: {result['ktr']}")
    print(f"    더(BB): {bb_icon} {bb['direction']:5} | 지(SR): {sr_icon} {sr['direction']:5} | 추(Trend): {tr_icon} {tr['direction']:5}")
    
    if sig['final'] != 'none':
        print(f"    ✅ 시그널: {sig['final'].upper()}")
    else:
        # 실패 이유
        reasons = []
        if not bb['ok']:
            reasons.append(f"BB 터치X (low={bb['low']} vs bb1_l={bb['bb1_lower']}, bb2_l={bb['bb2_lower']})")
        if not sr['ok']:
            reasons.append(f"지지/저항 근처X (tolerance={sr['tolerance']})")
        if not tr['ok']:
            reasons.append(f"추세 불일치 (MA20={tr['ma20']}, rising={tr['ma_rising']}, above={tr['price_above_ma']})")
        if bb['ok'] and sr['ok'] and tr['ok'] and not sig['all_same_direction']:
            reasons.append(f"방향 불일치 (BB={bb['direction']}, SR={sr['direction']}, Trend={tr['direction']})")
        
        if reasons:
            print(f"    ❌ 실패: {reasons[0]}")
            if verbose:
                for r in reasons[1:]:
                    print(f"             {r}")


def print_wm_result(symbol: str, result: dict, verbose: bool = False):
    """W/M 결과 출력"""
    if 'error' in result:
        print(f"  ❌ Error: {result['error']}")
        return
    
    sig = result['signal']
    bb = result['bb_touch']
    candle = result['candle']
    wp = result['w_pattern']
    
    bb_icon = "✅" if bb['ok'] else "❌"
    candle_icon = "✅" if candle['ok'] else "❌"
    wp_icon = "✅" if wp['ok'] else "❌"
    
    print(f"  [M5] 가격: {result['current_price']:.2f}")
    print(f"    BB터치: {bb_icon} | 캔들패턴: {candle_icon} | W패턴: {wp_icon}")
    
    if sig['final'] != 'none':
        print(f"    ✅ 시그널: {sig['final'].upper()}")
    else:
        reasons = []
        if not bb['ok']:
            reasons.append(f"BB 터치X (low={bb['low']} vs bb1={bb['bb1_lower']}, bb2={bb['bb2_lower']})")
        if not candle['ok']:
            reasons.append(f"캔들패턴X (body_ratio={candle['body_ratio']}, hammer={candle['is_hammer']})")
        if not wp['ok']:
            reasons.append(f"W패턴X (first_low={wp['first_low']}, current_low={wp['current_low']})")
        
        if reasons:
            print(f"    ❌ 실패: {reasons[0]}")
            if verbose:
                for r in reasons[1:]:
                    print(f"             {r}")


def check_historical_signals(symbol: str, tf_str: str, lookback: int = 20):
    """과거 N개 봉에서 시그널 조건 체크"""
    tf_map = {
        'M5': mt5.TIMEFRAME_M5, 'M15': mt5.TIMEFRAME_M15,
        'M30': mt5.TIMEFRAME_M30, 'H1': mt5.TIMEFRAME_H1,
        'H2': mt5.TIMEFRAME_H2, 'H4': mt5.TIMEFRAME_H4,
    }
    
    tf = tf_map.get(tf_str, mt5.TIMEFRAME_H1)
    df = get_ohlcv(symbol, tf, 200)
    
    if df is None or len(df) < lookback + 30:
        return []
    
    results = []
    
    # 과거 봉들 순회 (최근 lookback개)
    for offset in range(lookback, 1, -1):  # -20 ~ -2
        idx = -offset
        
        # 해당 시점까지의 데이터로 체크 (미래 데이터 제외)
        data_until = df.iloc[:idx+1]  # 해당 봉까지만
        
        if len(data_until) < 31:
            continue
        
        candle = data_until.iloc[-1]  # 체크 대상 봉
        candle_time = df.index[idx]
        
        # BB 계산 (해당 시점 기준)
        bb1_basis = data_until['close'].rolling(20).mean()
        bb1_std = data_until['close'].rolling(20).std()
        bb1_upper = bb1_basis + 2 * bb1_std
        bb1_lower = bb1_basis - 2 * bb1_std
        
        bb2_basis = data_until['open'].rolling(4).mean()
        bb2_std = data_until['open'].rolling(4).std()
        bb2_upper = bb2_basis + 4 * bb2_std
        bb2_lower = bb2_basis - 4 * bb2_std
        
        bb1_l = bb1_lower.iloc[-1]
        bb1_u = bb1_upper.iloc[-1]
        bb2_l = bb2_lower.iloc[-1]
        bb2_u = bb2_upper.iloc[-1]
        
        # BB 터치 체크
        touch_lower = candle['low'] <= bb1_l or candle['low'] <= bb2_l
        touch_upper = candle['high'] >= bb1_u or candle['high'] >= bb2_u
        bb_ok = touch_lower or touch_upper
        bb_dir = "long" if touch_lower else ("short" if touch_upper else "none")
        
        # SR 체크 (해당 시점 기준)
        recent = data_until.iloc[-31:-1]
        support_levels = []
        resistance_levels = []
        
        for i in range(2, len(recent) - 2):
            if (recent['low'].iloc[i] < recent['low'].iloc[i-1] and
                recent['low'].iloc[i] < recent['low'].iloc[i-2] and
                recent['low'].iloc[i] < recent['low'].iloc[i+1] and
                recent['low'].iloc[i] < recent['low'].iloc[i+2]):
                support_levels.append(recent['low'].iloc[i])
            
            if (recent['high'].iloc[i] > recent['high'].iloc[i-1] and
                recent['high'].iloc[i] > recent['high'].iloc[i-2] and
                recent['high'].iloc[i] > recent['high'].iloc[i+1] and
                recent['high'].iloc[i] > recent['high'].iloc[i+2]):
                resistance_levels.append(recent['high'].iloc[i])
        
        tolerance = candle['close'] * 0.005
        sr_ok = False
        sr_dir = "none"
        
        for support in support_levels:
            if abs(candle['low'] - support) < tolerance:
                sr_ok = True
                sr_dir = "long"
                break
        
        if not sr_ok:
            for resistance in resistance_levels:
                if abs(candle['high'] - resistance) < tolerance:
                    sr_ok = True
                    sr_dir = "short"
                    break
        
        # Trend 체크 (해당 시점 기준)
        ma20 = data_until['close'].rolling(20).mean()
        current_ma = ma20.iloc[-1]
        prev_ma = ma20.iloc[-10] if len(ma20) >= 10 else ma20.iloc[0]
        
        trend_ok = False
        trend_dir = "none"
        
        if current_ma > prev_ma and candle['close'] > current_ma:
            trend_ok = True
            trend_dir = "long"
        elif current_ma < prev_ma and candle['close'] < current_ma:
            trend_ok = True
            trend_dir = "short"
        
        # 시그널 판정
        all_same = bb_dir == sr_dir == trend_dir and bb_dir != "none"
        signal = bb_dir if (bb_ok and sr_ok and trend_ok and all_same) else "none"
        
        results.append({
            'time': candle_time,
            'close': round(candle['close'], 2),
            'bb': bb_dir if bb_ok else '-',
            'sr': sr_dir if sr_ok else '-',
            'trend': trend_dir if trend_ok else '-',
            'signal': signal,
        })
    
    return results


def main():
    parser = argparse.ArgumentParser(description='시그널 진단')
    parser.add_argument('--symbol', '-s', help='특정 심볼만 체크')
    parser.add_argument('--all', '-a', action='store_true', help='전체 상세 출력')
    parser.add_argument('--tf', default='H1', help='KTR 체크할 TF (기본: H1)')
    parser.add_argument('--history', '-H', type=int, default=0, help='과거 N봉 검증 (기본: 0=끔)')
    args = parser.parse_args()
    
    # MT5 초기화
    if not mt5.initialize():
        print("❌ MT5 초기화 실패")
        return
    
    symbols = [args.symbol] if args.symbol else SYMBOLS
    current_time = datetime.utcnow()
    local_time = datetime.now()
    
    print("=" * 60)
    print(f"시그널 진단 리포트")
    print(f"현지 시간: {local_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"UTC 시간:  {current_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)
    
    # 세션 정보
    session = check_session(current_time)
    print(f"\n📍 세션: {session['session'].upper()} (UTC {session['utc_hour']}시)")
    print(f"   장시작 후: {session['minutes_since_session_start']}분")
    print(f"   장초반(WM용): {'✅ Yes' if session['is_session_early'] else '❌ No (2시간 경과)'}")
    
    # 경제지표
    econ = check_economic_events()
    if econ.get('blocking'):
        print(f"\n⚠️  경제지표 회피 중: {econ['event']}")
    elif 'error' in econ:
        print(f"\n⚠️  경제지표 체크 실패: {econ['error']}")
    else:
        print(f"\n✅ 경제지표 없음")
    
    # 심볼별 진단
    print("\n" + "=" * 60)
    print("KTR 전략 (더+지+추)")
    print("=" * 60)
    
    # TF 오버라이드 로드
    tf_override = {
        'NAS100': ['M15', 'H1', 'H2', 'H4'],
        'XAUUSD': ['M5', 'M15', 'H1', 'H2', 'H4'],
        'BTCUSD': ['M15', 'H1'],
        'USOUSD': ['H1', 'M15', 'H4', 'H2'],
        'EURUSD': ['M5', 'H2', 'M15', 'H4', 'H1'],
    }
    
    for symbol in symbols:
        print(f"\n📊 {symbol}")
        tfs = tf_override.get(symbol, ['H1'])
        
        signal_found = False
        for tf in tfs:  # 모든 TF 체크
            result = check_ktr_conditions(symbol, tf)
            print_ktr_result(symbol, result, args.all)
            if result.get('signal', {}).get('final', 'none') != 'none':
                signal_found = True
        
        if not signal_found:
            print(f"    → {symbol}: 모든 TF에서 시그널 없음")
    
    print("\n" + "=" * 60)
    print("W/M 패턴 전략 (5분봉)")
    print("=" * 60)
    
    if not session['is_session_early']:
        print("\n⚠️  장초반 2시간 아님 - W/M 전략 비활성")
    else:
        for symbol in symbols:
            print(f"\n📊 {symbol}")
            result = check_wm_conditions(symbol)
            print_wm_result(symbol, result, args.all)
    
    # 과거 봉 검증
    if args.history > 0:
        print("\n" + "=" * 60)
        print(f"📜 과거 {args.history}봉 시그널 검증")
        print("=" * 60)
        
        for symbol in symbols:
            tfs = tf_override.get(symbol, ['H1'])
            for tf in tfs:
                print(f"\n{symbol} [{tf}]")
                print(f"{'시간':<20} {'종가':<12} {'BB':<6} {'SR':<6} {'추세':<6} {'시그널':<8}")
                print("-" * 60)
                
                history = check_historical_signals(symbol, tf, args.history)
                signal_count = 0
                
                for h in history:
                    time_str = h['time'].strftime('%m-%d %H:%M') if hasattr(h['time'], 'strftime') else str(h['time'])[-14:-3]
                    sig_mark = f"✅ {h['signal'].upper()}" if h['signal'] != 'none' else '-'
                    
                    # 시그널 있는 봉 강조
                    if h['signal'] != 'none':
                        signal_count += 1
                        print(f"{time_str:<20} {h['close']:<12} {h['bb']:<6} {h['sr']:<6} {h['trend']:<6} {sig_mark:<8} ⬅️")
                    else:
                        print(f"{time_str:<20} {h['close']:<12} {h['bb']:<6} {h['sr']:<6} {h['trend']:<6} {sig_mark:<8}")
                
                if signal_count > 0:
                    print(f"\n🎯 {symbol} {tf}: 과거 {args.history}봉 중 {signal_count}개 시그널 발견!")
                else:
                    print(f"\n   {symbol} {tf}: 시그널 없음")
    
    # 요약 테이블
    print("\n" + "=" * 60)
    print("📋 요약 (심볼 × TF)")
    print("=" * 60)
    print(f"{'심볼':<10} {'TF':<6} {'더(BB)':<8} {'지(SR)':<8} {'추(Trend)':<10} {'시그널':<8}")
    print("-" * 60)
    
    for symbol in symbols:
        tfs = tf_override.get(symbol, ['H1'])
        for tf in tfs:
            result = check_ktr_conditions(symbol, tf)
            if 'error' in result:
                continue
            
            bb = "✅" + result['bb']['direction'][:1] if result['bb']['ok'] else "❌"
            sr = "✅" + result['sr']['direction'][:1] if result['sr']['ok'] else "❌"
            tr = "✅" + result['trend']['direction'][:1] if result['trend']['ok'] else "❌"
            sig = result['signal']['final'].upper() if result['signal']['final'] != 'none' else "-"
            
            print(f"{symbol:<10} {tf:<6} {bb:<8} {sr:<8} {tr:<10} {sig:<8}")
    
    print("\n" + "=" * 60)
    mt5.shutdown()


if __name__ == "__main__":
    main()
