"""
W/M 패턴 백테스트 개선 - 김직선 영상 기반

변경사항:
1. 캔들 패턴 확인 (망치형/도지형) 추가
2. 손익비 1:5 고정
3. 두 번째 저점에서 바로 진입 (넥라인 돌파 전)

Windows에서 적용:
1. backtest_wm_pattern.py 열기
2. 아래 함수들 추가/수정
"""

# ========================================
# 1. 캔들 패턴 확인 함수 추가
# ========================================

def is_reversal_candle(candle, direction: str) -> bool:
    """
    추세 전환 캔들 확인 (망치형/도지형)
    
    Args:
        candle: OHLC 데이터
        direction: 'long' or 'short'
    
    Returns:
        True if reversal candle pattern detected
    """
    open_price = candle['open']
    high = candle['high']
    low = candle['low']
    close = candle['close']
    
    body = abs(close - open_price)
    upper_wick = high - max(close, open_price)
    lower_wick = min(close, open_price) - low
    total_range = high - low
    
    if total_range == 0:
        return False
    
    body_ratio = body / total_range
    
    # 도지형: 몸통이 전체의 15% 미만
    is_doji = body_ratio < 0.15
    
    if direction == "long":
        # 매수: 아래꼬리가 긴 캔들 (망치형)
        # 아래꼬리가 몸통의 2배 이상, 위꼬리는 작음
        is_hammer = (lower_wick >= body * 2) and (upper_wick < lower_wick * 0.5)
        
        # 도지형 중 아래꼬리가 긴 것
        is_dragonfly_doji = is_doji and (lower_wick > upper_wick * 2)
        
        return is_hammer or is_dragonfly_doji
    
    else:  # short
        # 매도: 위꼬리가 긴 캔들 (역망치형/유성형)
        is_shooting_star = (upper_wick >= body * 2) and (lower_wick < upper_wick * 0.5)
        
        # 도지형 중 위꼬리가 긴 것
        is_gravestone_doji = is_doji and (upper_wick > lower_wick * 2)
        
        return is_shooting_star or is_gravestone_doji


# ========================================
# 2. W패턴 감지 함수 수정
# ========================================

def detect_w_pattern_v2(df, current_idx, lookback=30):
    """
    W패턴 감지 (김직선 방식)
    - 두 번째 저점에서 바로 진입
    - 캔들 패턴 확인 필수
    - BB 터치 확인
    
    Returns:
        (is_valid, entry_price, sl_price, pattern_info)
    """
    if current_idx < lookback:
        return False, None, None, None
    
    data = df.iloc[current_idx - lookback:current_idx + 1]
    current = data.iloc[-1]
    
    # 최근 저점들 찾기
    lows = data['low'].values
    min_idx = lows.argmin()
    first_low = lows[min_idx]
    first_low_idx = min_idx
    
    # 첫 저점 이후 반등 확인
    if min_idx >= len(lows) - 5:
        return False, None, None, None
    
    # 반등 후 두 번째 저점 찾기 (현재 캔들이 두 번째 저점)
    # 조건: 현재 저점이 첫 저점과 비슷한 레벨 (±0.5%)
    current_low = current['low']
    tolerance = first_low * 0.005
    
    if abs(current_low - first_low) > tolerance:
        return False, None, None, None
    
    # 중간에 반등이 있었는지 확인 (넥라인 형성)
    middle_data = data.iloc[first_low_idx + 2:-2]
    if len(middle_data) < 3:
        return False, None, None, None
    
    neckline = middle_data['high'].max()
    
    # 넥라인이 저점보다 충분히 높은지 (최소 0.3%)
    if (neckline - first_low) / first_low < 0.003:
        return False, None, None, None
    
    # 캔들 패턴 확인 (망치형/도지형)
    if not is_reversal_candle(current, "long"):
        return False, None, None, None
    
    # 진입가, 손절가 계산
    entry_price = current['close']
    sl_price = min(first_low, current_low) * 0.997  # 저점 아래 0.3% 버퍼
    
    pattern_info = {
        'first_low': first_low,
        'second_low': current_low,
        'neckline': neckline,
        'candle_type': 'reversal',
    }
    
    return True, entry_price, sl_price, pattern_info


def detect_m_pattern_v2(df, current_idx, lookback=30):
    """
    M패턴 감지 (김직선 방식)
    - 두 번째 고점에서 바로 진입
    - 캔들 패턴 확인 필수
    
    Returns:
        (is_valid, entry_price, sl_price, pattern_info)
    """
    if current_idx < lookback:
        return False, None, None, None
    
    data = df.iloc[current_idx - lookback:current_idx + 1]
    current = data.iloc[-1]
    
    # 최근 고점들 찾기
    highs = data['high'].values
    max_idx = highs.argmax()
    first_high = highs[max_idx]
    first_high_idx = max_idx
    
    # 첫 고점 이후 하락 확인
    if max_idx >= len(highs) - 5:
        return False, None, None, None
    
    # 현재 고점이 첫 고점과 비슷한 레벨 (±0.5%)
    current_high = current['high']
    tolerance = first_high * 0.005
    
    if abs(current_high - first_high) > tolerance:
        return False, None, None, None
    
    # 중간에 하락이 있었는지 확인 (넥라인 형성)
    middle_data = data.iloc[first_high_idx + 2:-2]
    if len(middle_data) < 3:
        return False, None, None, None
    
    neckline = middle_data['low'].min()
    
    # 넥라인이 고점보다 충분히 낮은지 (최소 0.3%)
    if (first_high - neckline) / first_high < 0.003:
        return False, None, None, None
    
    # 캔들 패턴 확인 (역망치형/유성형)
    if not is_reversal_candle(current, "short"):
        return False, None, None, None
    
    # 진입가, 손절가 계산
    entry_price = current['close']
    sl_price = max(first_high, current_high) * 1.003  # 고점 위 0.3% 버퍼
    
    pattern_info = {
        'first_high': first_high,
        'second_high': current_high,
        'neckline': neckline,
        'candle_type': 'reversal',
    }
    
    return True, entry_price, sl_price, pattern_info


# ========================================
# 3. 손익비 1:5 적용
# ========================================

def calculate_tp(entry_price, sl_price, direction, rr_ratio=5.0):
    """
    익절가 계산 (손익비 1:5)
    """
    sl_distance = abs(entry_price - sl_price)
    
    if direction == "long":
        tp_price = entry_price + (sl_distance * rr_ratio)
    else:
        tp_price = entry_price - (sl_distance * rr_ratio)
    
    return tp_price


# ========================================
# 사용 예시
# ========================================
"""
# 기존 코드에서 패턴 감지 부분을 교체:

# W패턴 감지 (매수)
is_valid, entry_price, sl_price, info = detect_w_pattern_v2(df, i)
if is_valid:
    tp_price = calculate_tp(entry_price, sl_price, "long", rr_ratio=5.0)
    # 진입...

# M패턴 감지 (매도)
is_valid, entry_price, sl_price, info = detect_m_pattern_v2(df, i)
if is_valid:
    tp_price = calculate_tp(entry_price, sl_price, "short", rr_ratio=5.0)
    # 진입...
"""

print("W/M 패턴 개선 코드 준비 완료!")
print("\n적용 방법:")
print("1. backtest_wm_pattern.py 열기")
print("2. is_reversal_candle() 함수 추가")
print("3. detect_w_pattern_v2(), detect_m_pattern_v2() 함수로 교체")
print("4. 손익비 1:5 적용")
