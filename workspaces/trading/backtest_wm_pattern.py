"""
W/M 패턴 백테스트 v2 - 김직선 방식
- 두 번째 저점/고점에서 바로 진입 (넥라인 돌파 전)
- 캔들 패턴 확인 (망치형/도지형) 필수
- 볼린저밴드 더블비 터치
- 손익비 1:5
- 장초반 2시간 이내만 진입
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Optional, Dict, List, Tuple
import MetaTrader5 as mt5

# ============================================================
# 설정
# ============================================================

SYMBOLS = ['NAS100', 'BTCUSD', 'XAUUSD', 'EURUSD']  # USOUSD 제외
TIMEFRAME = mt5.TIMEFRAME_M5
LOOKBACK_DAYS = 180  # 6개월
RR_RATIO = 5.0  # 손익비 1:5 (MA 익절 사용 시 무시됨)
USE_MA_EXIT = True  # True: MA60 익절
USE_TRAILING = False
TRAILING_LOCK = 0.5
USE_SPLIT_EXIT = False

# 리스크 관리
ACCOUNT_BALANCE = 10000  # 시드
RISK_PERCENT = 0.03  # 3%
SL_BUFFER = 0.003  # 0.3%
ENTRY_WINDOW_HOURS = 2  # 장초반 2시간

# 세션 시작 시간 (KST)
SESSION_STARTS = {
    'asia': 9,    # 09:00 KST
    'europe': 17, # 17:00 KST (썸머타임 시 16:00)
    'us': 23,     # 23:00 KST (썸머타임 시 22:00)
}

# ============================================================
# 유틸리티 함수
# ============================================================

def is_dst(date: datetime) -> Dict[str, bool]:
    """썸머타임 여부 확인"""
    year = date.year
    
    # 미국: 3월 둘째 일요일 ~ 11월 첫째 일요일
    mar_second_sun = datetime(year, 3, 8 + (6 - datetime(year, 3, 1).weekday()) % 7)
    nov_first_sun = datetime(year, 11, 1 + (6 - datetime(year, 11, 1).weekday()) % 7)
    us_dst = mar_second_sun <= date < nov_first_sun
    
    # 유럽: 3월 마지막 일요일 ~ 10월 마지막 일요일
    mar_last_sun = datetime(year, 3, 31 - (datetime(year, 3, 31).weekday() + 1) % 7)
    oct_last_sun = datetime(year, 10, 31 - (datetime(year, 10, 31).weekday() + 1) % 7)
    eu_dst = mar_last_sun <= date < oct_last_sun
    
    return {'us': us_dst, 'eu': eu_dst}


def get_session_starts(date: datetime) -> Dict[str, int]:
    """세션 시작 시간 (썸머타임 반영)"""
    dst = is_dst(date)
    return {
        'asia': 9,
        'europe': 16 if dst['eu'] else 17,
        'us': 22 if dst['us'] else 23,
    }


def is_within_entry_window(dt: datetime) -> bool:
    """장초반 2시간 이내인지 확인"""
    hour = dt.hour
    sessions = get_session_starts(dt)
    
    for session, start_hour in sessions.items():
        end_hour = (start_hour + ENTRY_WINDOW_HOURS) % 24
        
        if start_hour < end_hour:
            if start_hour <= hour < end_hour:
                return True
        else:  # 자정을 넘는 경우
            if hour >= start_hour or hour < end_hour:
                return True
    
    return False


# ============================================================
# 캔들 패턴 확인
# ============================================================

def is_reversal_candle(candle, direction: str) -> bool:
    """
    추세 전환 캔들 확인 (망치형/도지형)
    
    Args:
        candle: OHLC 데이터 (Series or dict)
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
        is_hammer = (lower_wick >= body * 2) and (upper_wick < lower_wick * 0.5) if body > 0 else False
        
        # 도지형 중 아래꼬리가 긴 것 (잠자리 도지)
        is_dragonfly_doji = is_doji and (lower_wick > upper_wick * 2) if upper_wick > 0 else is_doji and lower_wick > 0
        
        return is_hammer or is_dragonfly_doji
    
    else:  # short
        # 매도: 위꼬리가 긴 캔들 (유성형)
        is_shooting_star = (upper_wick >= body * 2) and (lower_wick < upper_wick * 0.5) if body > 0 else False
        
        # 도지형 중 위꼬리가 긴 것 (비석 도지)
        is_gravestone_doji = is_doji and (upper_wick > lower_wick * 2) if lower_wick > 0 else is_doji and upper_wick > 0
        
        return is_shooting_star or is_gravestone_doji


# ============================================================
# 볼린저 밴드 계산
# ============================================================

def calculate_bb(df: pd.DataFrame, period: int = 20, std: float = 2.0, price: str = 'close'):
    """볼린저 밴드 계산"""
    source = df[price]
    ma = source.rolling(period).mean()
    std_dev = source.rolling(period).std()
    
    upper = ma + std * std_dev
    lower = ma - std * std_dev
    
    return ma, upper, lower


def check_bb_touch(candle, bb_lower1, bb_lower2, bb_upper1, bb_upper2, direction: str) -> bool:
    """볼린저 밴드 터치 확인 (더블비 - 하나라도 터치)"""
    low = candle['low']
    high = candle['high']
    
    if direction == "long":
        # 하단 터치: BB1 또는 BB2 하단
        touch_bb1 = low <= bb_lower1
        touch_bb2 = low <= bb_lower2
        return touch_bb1 or touch_bb2
    else:
        # 상단 터치: BB1 또는 BB2 상단
        touch_bb1 = high >= bb_upper1
        touch_bb2 = high >= bb_upper2
        return touch_bb1 or touch_bb2


# ============================================================
# W/M 패턴 감지
# ============================================================

def detect_w_pattern(df: pd.DataFrame, current_idx: int, lookback: int = 30) -> Tuple[bool, Optional[float], Optional[float], Optional[Dict]]:
    """
    W패턴 감지 (김직선 방식)
    - 하락 → 첫저점 → V자반등 → 재하락 → 두번째저점 (진입!)
    - 캔들 패턴 확인 필수
    - BB 터치 확인
    """
    if current_idx < lookback + 5:
        return False, None, None, None
    
    data = df.iloc[current_idx - lookback:current_idx + 1].copy()
    current = data.iloc[-1]
    current_low = current['low']
    
    # BB 계산
    _, _, bb_lower1 = calculate_bb(df.iloc[:current_idx + 1], 20, 2, 'close')
    _, _, bb_lower2 = calculate_bb(df.iloc[:current_idx + 1], 4, 4, 'open')
    
    # ============================================
    # Step 1: 현재 캔들이 BB 하단 터치 확인
    # ============================================
    bb_touch = check_bb_touch(
        current,
        bb_lower1.iloc[-1] if not pd.isna(bb_lower1.iloc[-1]) else 0,
        bb_lower2.iloc[-1] if not pd.isna(bb_lower2.iloc[-1]) else 0,
        0, 0, "long"
    )
    if not bb_touch:
        return False, None, None, None
    
    # ============================================
    # Step 2: 캔들 패턴 확인 (망치형/도지형)
    # ============================================
    if not is_reversal_candle(current, "long"):
        return False, None, None, None
    
    # ============================================
    # Step 3: V자 반등 패턴 찾기 (역순으로)
    # ============================================
    # 현재부터 역순으로 탐색: 반등고점 → 첫저점 찾기
    
    lows = data['low'].values
    highs = data['high'].values
    
    # 최근 5~15봉 내에서 반등 고점 찾기
    recent_high_idx = None
    recent_high = 0
    for i in range(len(data) - 3, max(len(data) - 15, 5), -1):
        if highs[i] > recent_high:
            recent_high = highs[i]
            recent_high_idx = i
    
    if recent_high_idx is None:
        return False, None, None, None
    
    # 반등 고점이 현재 저점보다 충분히 높은지 (최소 0.5%)
    if (recent_high - current_low) / current_low < 0.005:
        return False, None, None, None
    
    # 반등 고점 이전에 첫 번째 저점 찾기
    first_low_idx = None
    first_low = float('inf')
    for i in range(recent_high_idx - 2, max(0, recent_high_idx - 15), -1):
        if lows[i] < first_low:
            first_low = lows[i]
            first_low_idx = i
    
    if first_low_idx is None:
        return False, None, None, None
    
    # ============================================
    # Step 4: W패턴 형태 검증
    # ============================================
    # 1. 첫 저점과 두 번째 저점이 비슷한 레벨 (0.5% 이내)
    tolerance = first_low * 0.005
    if abs(current_low - first_low) > tolerance:
        return False, None, None, None
    
    # 2. 첫 저점 → 반등고점: 상승 확인 (최소 0.5%)
    if (recent_high - first_low) / first_low < 0.005:
        return False, None, None, None
    
    # 3. 반등고점 → 현재: 하락 후 지지 확인
    # (이미 BB터치 + 망치형으로 확인됨)
    
    # 4. 첫 저점 이전에 하락 추세가 있었는지 확인
    if first_low_idx >= 3:
        pre_high = max(highs[:first_low_idx])
        if (pre_high - first_low) / first_low < 0.003:
            return False, None, None, None
    
    # ============================================
    # 진입 조건 충족!
    # ============================================
    entry_price = current['close']
    sl_price = min(first_low, current_low) * (1 - SL_BUFFER)
    
    pattern_info = {
        'type': 'W_BOTTOM',
        'first_low': first_low,
        'second_low': current_low,
        'neckline': recent_high,
    }
    
    return True, entry_price, sl_price, pattern_info


def detect_m_pattern(df: pd.DataFrame, current_idx: int, lookback: int = 30) -> Tuple[bool, Optional[float], Optional[float], Optional[Dict]]:
    """
    M패턴 감지 (김직선 방식)
    - 두 번째 고점에서 바로 진입
    - 캔들 패턴 확인 필수
    """
    if current_idx < lookback + 5:
        return False, None, None, None
    
    data = df.iloc[current_idx - lookback:current_idx + 1].copy()
    current = data.iloc[-1]
    
    # BB 계산
    _, bb_upper1, _ = calculate_bb(df.iloc[:current_idx + 1], 20, 2, 'close')
    _, bb_upper2, _ = calculate_bb(df.iloc[:current_idx + 1], 4, 4, 'open')
    
    # 최근 고점 찾기 (첫 번째 고점)
    highs = data['high'].values[:-5]
    if len(highs) < 10:
        return False, None, None, None
    
    max_idx = highs.argmax()
    first_high = highs[max_idx]
    
    # 현재 캔들이 두 번째 고점인지 확인
    current_high = current['high']
    tolerance = first_high * 0.005  # 0.5% 허용
    
    if abs(current_high - first_high) > tolerance:
        return False, None, None, None
    
    # 중간에 하락이 있었는지 확인 (넥라인 형성)
    middle_start = max_idx + 3
    middle_end = len(data) - 3
    if middle_end <= middle_start:
        return False, None, None, None
    
    middle_data = data.iloc[middle_start:middle_end]
    if len(middle_data) < 3:
        return False, None, None, None
    
    neckline = middle_data['low'].min()
    
    # 넥라인이 고점보다 충분히 낮은지 (최소 0.3%)
    if (first_high - neckline) / first_high < 0.003:
        return False, None, None, None
    
    # 캔들 패턴 확인 (역망치형/유성형)
    if not is_reversal_candle(current, "short"):
        return False, None, None, None
    
    # BB 터치 확인
    bb_touch = check_bb_touch(
        current,
        0, 0,
        bb_upper1.iloc[-1] if not pd.isna(bb_upper1.iloc[-1]) else float('inf'),
        bb_upper2.iloc[-1] if not pd.isna(bb_upper2.iloc[-1]) else float('inf'),
        "short"
    )
    
    if not bb_touch:
        return False, None, None, None
    
    # 진입가, 손절가 계산
    entry_price = current['close']
    sl_price = max(first_high, current_high) * (1 + SL_BUFFER)
    
    pattern_info = {
        'type': 'M_TOP',
        'first_high': first_high,
        'second_high': current_high,
        'neckline': neckline,
    }
    
    return True, entry_price, sl_price, pattern_info


# ============================================================
# 백테스트 메인
# ============================================================

class WMPatternBacktest:
    def __init__(self):
        self.trades = []
        self.results = {}
    
    def load_data(self, symbol: str, days: int = LOOKBACK_DAYS) -> Optional[pd.DataFrame]:
        """MT5에서 데이터 로드"""
        end_time = datetime.now()
        start_time = end_time - timedelta(days=days)
        
        rates = mt5.copy_rates_range(symbol, TIMEFRAME, start_time, end_time)
        if rates is None or len(rates) == 0:
            return None
        
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        return df
    
    def run_backtest(self, symbol: str, enable_m_pattern: bool = False):
        """백테스트 실행"""
        df = self.load_data(symbol)
        if df is None:
            print(f"{symbol}: 데이터 없음")
            return
        
        trades = []
        position = None
        
        for i in range(50, len(df) - 1):
            current = df.iloc[i]
            next_candle = df.iloc[i + 1]
            current_time = current['time']
            
            # 포지션 관리
            if position:
                entry = position['entry']
                total_lots = position['lots']
                half_lots = total_lots / 2
                
                # MA 계산
                ma60 = df['close'].iloc[max(0,i-59):i+1].mean() if i >= 60 else None
                
                # 트레일링 스탑 업데이트
                if USE_TRAILING:
                    if position['direction'] == 'long':
                        if next_candle['high'] > position.get('highest', entry):
                            position['highest'] = next_candle['high']
                            profit = position['highest'] - entry
                            if profit > 0:
                                new_trailing = entry + profit * TRAILING_LOCK
                                if new_trailing > position.get('trailing_sl', position['sl']):
                                    position['trailing_sl'] = new_trailing
                    else:
                        if next_candle['low'] < position.get('lowest', entry):
                            position['lowest'] = next_candle['low']
                            profit = entry - position['lowest']
                            if profit > 0:
                                new_trailing = entry - profit * TRAILING_LOCK
                                if new_trailing < position.get('trailing_sl', position['sl']):
                                    position['trailing_sl'] = new_trailing
                
                current_sl = position.get('trailing_sl', position['sl'])
                
                # Long 포지션
                if position['direction'] == 'long':
                    # 손절 체크
                    if next_candle['low'] <= current_sl:
                        remaining_lots = half_lots if position.get('ma_closed') else total_lots
                        pnl = (current_sl - entry) * remaining_lots
                        pnl += position.get('ma_pnl', 0)
                        result = 'trailing' if current_sl > position['sl'] else 'sl'
                        trades.append({
                            **position,
                            'exit_time': next_candle['time'],
                            'exit_price': current_sl,
                            'pnl': pnl,
                            'result': result
                        })
                        position = None
                        continue
                    
                    # MA60 익절 (전체)
                    if USE_MA_EXIT and ma60 and next_candle['high'] >= ma60:
                        pnl = (ma60 - entry) * total_lots
                        trades.append({
                            **position,
                            'exit_time': next_candle['time'],
                            'exit_price': ma60,
                            'pnl': pnl,
                            'result': 'ma60'
                        })
                        position = None
                        continue
                    
                    # 분할 익절: MA60 도달 시 50% 익절
                    if USE_SPLIT_EXIT and ma60 and not position.get('ma_closed'):
                        if next_candle['high'] >= ma60:
                            ma_pnl = (ma60 - entry) * half_lots
                            position['ma_closed'] = True
                            position['ma_pnl'] = ma_pnl
                            continue
                    
                    # 트레일링 익절 (MA 익절 후 나머지)
                    if position.get('ma_closed') and current_sl > position['sl']:
                        if next_candle['low'] <= current_sl:
                            trailing_pnl = (current_sl - entry) * half_lots
                            total_pnl = position.get('ma_pnl', 0) + trailing_pnl
                            trades.append({
                                **position,
                                'exit_time': next_candle['time'],
                                'exit_price': current_sl,
                                'pnl': total_pnl,
                                'result': 'split'
                            })
                            position = None
                            continue
                
                # Short 포지션
                else:
                    # 손절 체크
                    if next_candle['high'] >= current_sl:
                        remaining_lots = half_lots if position.get('ma_closed') else total_lots
                        pnl = (entry - current_sl) * remaining_lots
                        pnl += position.get('ma_pnl', 0)
                        result = 'trailing' if current_sl < position['sl'] else 'sl'
                        trades.append({
                            **position,
                            'exit_time': next_candle['time'],
                            'exit_price': current_sl,
                            'pnl': pnl,
                            'result': result
                        })
                        position = None
                        continue
                    
                    # MA60 익절 (전체)
                    if USE_MA_EXIT and ma60 and next_candle['low'] <= ma60:
                        pnl = (entry - ma60) * total_lots
                        trades.append({
                            **position,
                            'exit_time': next_candle['time'],
                            'exit_price': ma60,
                            'pnl': pnl,
                            'result': 'ma60'
                        })
                        position = None
                        continue
                    
                    if USE_SPLIT_EXIT and ma60 and not position.get('ma_closed'):
                        if next_candle['low'] <= ma60:
                            ma_pnl = (entry - ma60) * half_lots
                            position['ma_closed'] = True
                            position['ma_pnl'] = ma_pnl
                            continue
                    
                    if position.get('ma_closed') and current_sl < position['sl']:
                        if next_candle['high'] >= current_sl:
                            trailing_pnl = (entry - current_sl) * half_lots
                            total_pnl = position.get('ma_pnl', 0) + trailing_pnl
                            trades.append({
                                **position,
                                'exit_time': next_candle['time'],
                                'exit_price': current_sl,
                                'pnl': total_pnl,
                                'result': 'split'
                            })
                            position = None
                            continue
                continue
            
            # 진입 시간 체크 (장초반 2시간)
            if not is_within_entry_window(current_time):
                continue
            
            # W패턴 감지 (매수)
            is_w, _, sl, w_info = detect_w_pattern(df, i)
            if is_w:
                # 봉 마감 후 다음 봉 시가에 진입
                entry = next_candle['open']
                sl_distance = entry - sl
                if sl_distance <= 0:
                    continue
                tp = entry + sl_distance * RR_RATIO
                
                # 랏수 계산 (고정 리스크 $300 - 평소 3배)
                risk_amount = ACCOUNT_BALANCE * RISK_PERCENT
                if symbol == 'XAUUSD':
                    lots = risk_amount / (sl_distance * 100)
                elif symbol in ['NAS100', 'BTCUSD']:
                    lots = risk_amount / (sl_distance * 1)
                else:
                    lots = risk_amount / (sl_distance * 100000)
                
                position = {
                    'symbol': symbol,
                    'direction': 'long',
                    'pattern': 'W_BOTTOM',
                    'entry_time': current_time,
                    'entry': entry,
                    'sl': sl,
                    'tp': tp,
                    'lots': round(lots, 2),
                }
                continue
            
            # M패턴 감지 (매도) - 옵션
            if enable_m_pattern:
                is_m, _, sl, m_info = detect_m_pattern(df, i)
                if is_m:
                    # 봉 마감 후 다음 봉 시가에 진입
                    entry = next_candle['open']
                    sl_distance = sl - entry
                    if sl_distance <= 0:
                        continue
                    tp = entry - sl_distance * RR_RATIO
                    
                    risk_amount = ACCOUNT_BALANCE * RISK_PERCENT  # 시드의 1%
                    if symbol == 'XAUUSD':
                        lots = risk_amount / (sl_distance * 100)
                    elif symbol in ['NAS100', 'BTCUSD']:
                        lots = risk_amount / (sl_distance * 1)
                    else:
                        lots = risk_amount / (sl_distance * 100000)
                    
                    position = {
                        'symbol': symbol,
                        'direction': 'short',
                        'pattern': 'M_TOP',
                        'entry_time': current_time,
                        'entry': entry,
                        'sl': sl,
                        'tp': tp,
                        'lots': round(lots, 2),
                    }
        
        self.trades.extend(trades)
        self.results[symbol] = trades
        
        # 결과 출력
        if trades:
            wins = len([t for t in trades if t['pnl'] > 0])
            total_pnl = sum(t['pnl'] for t in trades)
            win_rate = wins / len(trades) * 100
            print(f"{symbol}: {len(trades)}거래 | 승률 {win_rate:.1f}% | ${total_pnl:.0f}")
        else:
            print(f"{symbol}: 거래 없음")
    
    def print_summary(self):
        """전체 요약 출력"""
        print("\n" + "=" * 70)
        print("W/M 패턴 백테스트 요약")
        print("=" * 70)
        
        all_trades = self.trades
        if not all_trades:
            print("거래 없음")
            return
        
        w_trades = [t for t in all_trades if t['pattern'] == 'W_BOTTOM']
        m_trades = [t for t in all_trades if t['pattern'] == 'M_TOP']
        
        total_pnl = sum(t['pnl'] for t in all_trades)
        wins = len([t for t in all_trades if t['pnl'] > 0])
        win_rate = wins / len(all_trades) * 100
        
        print(f"총 거래: {len(all_trades)} | 승률: {win_rate:.1f}% | PnL: ${total_pnl:.0f}")
        print(f"W바텀: {len(w_trades)}거래 | ${sum(t['pnl'] for t in w_trades):.0f}")
        print(f"M탑: {len(m_trades)}거래 | ${sum(t['pnl'] for t in m_trades):.0f}")
        
        # 청산 사유별
        print("\n청산 사유별:")
        tp_trades = [t for t in all_trades if t['result'] == 'tp']
        ma60_trades = [t for t in all_trades if t['result'] == 'ma60']
        trailing_trades = [t for t in all_trades if t['result'] == 'trailing']
        split_trades = [t for t in all_trades if t['result'] == 'split']
        sl_trades = [t for t in all_trades if t['result'] == 'sl']
        
        if tp_trades:
            print(f"  익절(1:5): {len(tp_trades)}건 | ${sum(t['pnl'] for t in tp_trades):.0f}")
        if ma60_trades:
            print(f"  MA60: {len(ma60_trades)}건 | ${sum(t['pnl'] for t in ma60_trades):.0f}")
        if trailing_trades:
            print(f"  트레일링: {len(trailing_trades)}건 | ${sum(t['pnl'] for t in trailing_trades):.0f}")
        if split_trades:
            print(f"  분할(MA+트레일): {len(split_trades)}건 | ${sum(t['pnl'] for t in split_trades):.0f}")
        print(f"  손절: {len(sl_trades)}건 | ${sum(t['pnl'] for t in sl_trades):.0f}")


def main():
    print("=" * 70)
    print("5분봉 W/M 패턴 백테스트 v2 - 김직선 방식")
    print("=" * 70)
    if USE_SPLIT_EXIT:
        print("익절: 분할 (50% MA60 + 50% 트레일링)")
    elif USE_MA_EXIT:
        print("익절: MA60 도달 시")
    elif USE_TRAILING:
        print(f"익절: 트레일링 스탑 ({int(TRAILING_LOCK*100)}% 수익 보호)")
    else:
        print(f"손익비: 1:{RR_RATIO:.0f}")
    print(f"리스크: 시드 {int(RISK_PERCENT*100)}% (${ACCOUNT_BALANCE * RISK_PERCENT:.0f})")
    print(f"장초반: {ENTRY_WINDOW_HOURS}시간 이내")
    print(f"캔들 패턴: 망치형/도지형 필수")
    print("=" * 70)
    
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    bt = WMPatternBacktest()
    
    for symbol in SYMBOLS:
        bt.run_backtest(symbol, enable_m_pattern=False)  # W바텀만
    
    bt.print_summary()
    
    mt5.shutdown()


if __name__ == "__main__":
    main()
