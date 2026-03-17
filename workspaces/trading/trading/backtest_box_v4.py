"""
박스권 매매 v4 - W/M 패턴 + BB 변곡

전략:
1. H1 횡보 확인 (ADX<20, BB 수축)
2. M5 W/M 패턴 감지 (첫 저점/고점 후 같은 구간 재터치)
3. BB(20,2) or BB(4,4,시가) 터치
4. 반전 캔들 확인 (망치형/도지형)
5. 손익비 1:5
6. 장 초반 2시간 이내

영상 기반: 김직선 W/M 패턴 + BB 변곡 매매
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import MetaTrader5 as mt5

# MT5 초기화
if not mt5.initialize():
    print("MT5 초기화 실패")
    exit()

# 설정
SYMBOLS = ['NAS100', 'XAUUSD', 'BTCUSD']  # EURUSD 제외
DAYS = 90
RR_RATIO = 5  # 손익비 1:5
LOT_MULTIPLIER = 3  # 비중 3배

# 세션 시간 (UTC 기준)
SESSIONS = {
    'asia': (0, 2),    # 00:00~02:00 UTC (09:00~11:00 KST)
    'europe': (7, 9),  # 07:00~09:00 UTC (16:00~18:00 KST)  
    'us': (13, 15),    # 13:00~15:00 UTC (22:00~00:00 KST)
}


def get_data(symbol: str, tf, days: int) -> pd.DataFrame:
    """MT5에서 데이터 가져오기"""
    rates = mt5.copy_rates_from_pos(symbol, tf, 0, days * 24 * 12)  # M5 기준
    if rates is None:
        return pd.DataFrame()
    
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time', inplace=True)
    return df


def calc_bb(df: pd.DataFrame, period: int, std: float, price: str = 'close') -> pd.DataFrame:
    """볼린저 밴드 계산"""
    basis = df[price].rolling(period).mean()
    std_dev = df[price].rolling(period).std()
    df[f'bb_upper_{period}'] = basis + std * std_dev
    df[f'bb_lower_{period}'] = basis - std * std_dev
    df[f'bb_basis_{period}'] = basis
    return df


def calc_adx(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    """ADX 계산"""
    high = df['high']
    low = df['low']
    close = df['close']
    
    plus_dm = high.diff()
    minus_dm = low.diff().abs()
    
    plus_dm[plus_dm < 0] = 0
    minus_dm[minus_dm < 0] = 0
    
    tr1 = high - low
    tr2 = (high - close.shift()).abs()
    tr3 = (low - close.shift()).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    
    atr = tr.rolling(period).mean()
    plus_di = 100 * (plus_dm.rolling(period).mean() / atr)
    minus_di = 100 * (minus_dm.rolling(period).mean() / atr)
    
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di)
    df['adx'] = dx.rolling(period).mean()
    
    return df


def is_session_start(time: datetime) -> bool:
    """장 초반 2시간 이내인지 확인"""
    hour = time.hour
    for session, (start, end) in SESSIONS.items():
        if start <= hour < end:
            return True
    return False


def is_hammer(row: pd.Series, direction: str) -> bool:
    """망치형/역망치형 캔들 확인"""
    body = abs(row['close'] - row['open'])
    total = row['high'] - row['low']
    
    if total == 0:
        return False
    
    upper_wick = row['high'] - max(row['open'], row['close'])
    lower_wick = min(row['open'], row['close']) - row['low']
    
    if direction == 'long':
        # 망치형: 아래꼬리 > 몸통*2
        return lower_wick > body * 2 and upper_wick < body
    else:
        # 역망치형: 위꼬리 > 몸통*2
        return upper_wick > body * 2 and lower_wick < body


def is_doji(row: pd.Series, direction: str) -> bool:
    """도지형 캔들 확인"""
    body = abs(row['close'] - row['open'])
    total = row['high'] - row['low']
    
    if total == 0:
        return False
    
    # 도지: 몸통 < 전체의 30%
    if body > total * 0.3:
        return False
    
    upper_wick = row['high'] - max(row['open'], row['close'])
    lower_wick = min(row['open'], row['close']) - row['low']
    
    if direction == 'long':
        # 아래꼬리 긴 도지
        return lower_wick > upper_wick
    else:
        # 위꼬리 긴 도지
        return upper_wick > lower_wick


def is_reversal_candle(row: pd.Series, direction: str) -> bool:
    """반전 캔들 확인 (망치형 or 도지형)"""
    return is_hammer(row, direction) or is_doji(row, direction)


def check_h1_sideways(h1_data: pd.DataFrame) -> bool:
    """H1 횡보 확인 (ADX<20, BB 수축)"""
    if len(h1_data) < 20:
        return False
    
    recent = h1_data.tail(10)
    
    # ADX < 20
    if recent['adx'].iloc[-1] > 20:
        return False
    
    # BB 수축 (밴드폭이 평균보다 좁음)
    bb_width = recent['bb_upper_20'] - recent['bb_lower_20']
    avg_width = bb_width.mean()
    current_width = bb_width.iloc[-1]
    
    if current_width > avg_width * 1.2:  # 평균의 120% 이상이면 수축 아님
        return False
    
    return True


def find_wm_pattern(m5_data: pd.DataFrame, lookback: int = 60) -> dict:
    """
    W/M 패턴 찾기
    
    W패턴 (Long):
    1. 첫 저점 (V자 반등) 찾기
    2. 되돌림 후 같은 구간 재터치
    3. BB 하단 터치
    4. 반전 캔들
    
    M패턴 (Short):
    1. 첫 고점 (역V자 하락) 찾기
    2. 되돌림 후 같은 구간 재터치
    3. BB 상단 터치
    4. 반전 캔들
    """
    if len(m5_data) < lookback:
        return None
    
    recent = m5_data.tail(lookback).copy()
    current = recent.iloc[-1]
    current_idx = recent.index[-1]
    
    # BB 터치 확인
    touch_bb20_lower = current['low'] <= current['bb_lower_20']
    touch_bb20_upper = current['high'] >= current['bb_upper_20']
    touch_bb4_lower = current['low'] <= current['bb_lower_4']
    touch_bb4_upper = current['high'] >= current['bb_upper_4']
    
    # W패턴 (Long) 체크
    if touch_bb20_lower or touch_bb4_lower:
        # 이전 저점 찾기 (최근 30봉 내)
        search_range = recent.iloc[-30:-1]
        if len(search_range) > 5:
            # 피봇 저점 찾기
            for i in range(2, len(search_range) - 2):
                idx = search_range.index[i]
                low_val = search_range.loc[idx, 'low']
                
                # 양쪽 2봉보다 낮으면 피봇 저점
                left_ok = all(search_range.iloc[i-2:i]['low'] > low_val)
                right_ok = all(search_range.iloc[i+1:i+3]['low'] > low_val)
                
                if left_ok and right_ok:
                    # 현재 저점과 비교 (±0.5% 이내)
                    tolerance = low_val * 0.005
                    if abs(current['low'] - low_val) <= tolerance:
                        # 반전 캔들 확인
                        if is_reversal_candle(current, 'long'):
                            return {
                                'direction': 'long',
                                'entry': current['close'],
                                'sl': min(current['low'], low_val) - (current['close'] * 0.001),
                                'first_low': low_val,
                                'second_low': current['low'],
                                'time': current_idx,
                                'candle_type': 'hammer' if is_hammer(current, 'long') else 'doji'
                            }
    
    # M패턴 (Short) 체크
    if touch_bb20_upper or touch_bb4_upper:
        # 이전 고점 찾기 (최근 30봉 내)
        search_range = recent.iloc[-30:-1]
        if len(search_range) > 5:
            # 피봇 고점 찾기
            for i in range(2, len(search_range) - 2):
                idx = search_range.index[i]
                high_val = search_range.loc[idx, 'high']
                
                # 양쪽 2봉보다 높으면 피봇 고점
                left_ok = all(search_range.iloc[i-2:i]['high'] < high_val)
                right_ok = all(search_range.iloc[i+1:i+3]['high'] < high_val)
                
                if left_ok and right_ok:
                    # 현재 고점과 비교 (±0.5% 이내)
                    tolerance = high_val * 0.005
                    if abs(current['high'] - high_val) <= tolerance:
                        # 반전 캔들 확인
                        if is_reversal_candle(current, 'short'):
                            return {
                                'direction': 'short',
                                'entry': current['close'],
                                'sl': max(current['high'], high_val) + (current['close'] * 0.001),
                                'first_high': high_val,
                                'second_high': current['high'],
                                'time': current_idx,
                                'candle_type': 'inv_hammer' if is_hammer(current, 'short') else 'doji'
                            }
    
    return None


def backtest_symbol(symbol: str) -> dict:
    """심볼별 백테스트"""
    print(f"\n{'='*50}")
    print(f"[{symbol}] 백테스트 시작")
    print(f"{'='*50}")
    
    # 데이터 로드
    m5_data = get_data(symbol, mt5.TIMEFRAME_M5, DAYS)
    h1_data = get_data(symbol, mt5.TIMEFRAME_H1, DAYS)
    
    if m5_data.empty or h1_data.empty:
        print(f"[{symbol}] 데이터 없음")
        return {'trades': [], 'pnl': 0}
    
    # 지표 계산
    m5_data = calc_bb(m5_data, 20, 2, 'close')  # BB(20,2,종가)
    m5_data = calc_bb(m5_data, 4, 4, 'open')    # BB(4,4,시가) - 김직선 핵심
    
    h1_data = calc_bb(h1_data, 20, 2, 'close')
    h1_data = calc_adx(h1_data)
    
    trades = []
    position = None
    
    # 봉별 순회
    for i in range(100, len(m5_data)):
        current_time = m5_data.index[i]
        
        # 포지션 있으면 청산 체크
        if position:
            current_price = m5_data.iloc[i]['close']
            high = m5_data.iloc[i]['high']
            low = m5_data.iloc[i]['low']
            
            if position['direction'] == 'long':
                # 손절
                if low <= position['sl']:
                    pnl = position['sl'] - position['entry']
                    trades.append({
                        'symbol': symbol,
                        'direction': 'long',
                        'entry_time': position['entry_time'],
                        'exit_time': current_time,
                        'entry': position['entry'],
                        'exit': position['sl'],
                        'pnl': pnl,
                        'result': 'sl',
                        'candle_type': position.get('candle_type', '')
                    })
                    position = None
                # 익절
                elif high >= position['tp']:
                    pnl = position['tp'] - position['entry']
                    trades.append({
                        'symbol': symbol,
                        'direction': 'long',
                        'entry_time': position['entry_time'],
                        'exit_time': current_time,
                        'entry': position['entry'],
                        'exit': position['tp'],
                        'pnl': pnl,
                        'result': 'tp',
                        'candle_type': position.get('candle_type', '')
                    })
                    position = None
            else:  # short
                # 손절
                if high >= position['sl']:
                    pnl = position['entry'] - position['sl']
                    trades.append({
                        'symbol': symbol,
                        'direction': 'short',
                        'entry_time': position['entry_time'],
                        'exit_time': current_time,
                        'entry': position['entry'],
                        'exit': position['sl'],
                        'pnl': pnl,
                        'result': 'sl',
                        'candle_type': position.get('candle_type', '')
                    })
                    position = None
                # 익절
                elif low <= position['tp']:
                    pnl = position['entry'] - position['tp']
                    trades.append({
                        'symbol': symbol,
                        'direction': 'short',
                        'entry_time': position['entry_time'],
                        'exit_time': current_time,
                        'entry': position['entry'],
                        'exit': position['tp'],
                        'pnl': pnl,
                        'result': 'tp',
                        'candle_type': position.get('candle_type', '')
                    })
                    position = None
            continue
        
        # 장 초반 시간 체크
        if not is_session_start(current_time):
            continue
        
        # H1 횡보 체크
        h1_until = h1_data[h1_data.index <= current_time]
        if not check_h1_sideways(h1_until):
            continue
        
        # W/M 패턴 찾기
        m5_until = m5_data.iloc[:i+1]
        pattern = find_wm_pattern(m5_until)
        
        if pattern:
            entry = pattern['entry']
            sl = pattern['sl']
            sl_dist = abs(entry - sl)
            
            if pattern['direction'] == 'long':
                tp = entry + sl_dist * RR_RATIO
            else:
                tp = entry - sl_dist * RR_RATIO
            
            position = {
                'direction': pattern['direction'],
                'entry': entry,
                'sl': sl,
                'tp': tp,
                'entry_time': current_time,
                'candle_type': pattern.get('candle_type', '')
            }
            
            print(f"  [{current_time}] {pattern['direction'].upper()} @ {entry:.2f} | SL: {sl:.2f} | TP: {tp:.2f} | {pattern.get('candle_type', '')}")
    
    # 결과 계산
    if not trades:
        print(f"[{symbol}] 거래 없음")
        return {'trades': [], 'pnl': 0, 'wins': 0, 'losses': 0}
    
    wins = len([t for t in trades if t['result'] == 'tp'])
    losses = len([t for t in trades if t['result'] == 'sl'])
    
    # PnL 계산 (심볼별 포인트 가치)
    point_values = {
        'NAS100': 1.0,
        'XAUUSD': 1.0,
        'BTCUSD': 1.0,
    }
    pv = point_values.get(symbol, 1.0)
    total_pnl = sum(t['pnl'] * pv for t in trades)
    
    win_rate = wins / len(trades) * 100 if trades else 0
    
    print(f"\n[{symbol}] 결과:")
    print(f"  거래: {len(trades)}건 | 승: {wins} | 패: {losses}")
    print(f"  승률: {win_rate:.1f}%")
    print(f"  PnL: ${total_pnl:.2f}")
    
    return {
        'trades': trades,
        'pnl': total_pnl,
        'wins': wins,
        'losses': losses,
        'win_rate': win_rate
    }


def main():
    print("=" * 60)
    print("박스권 매매 v4 - W/M 패턴 + BB 변곡 백테스트")
    print(f"기간: {DAYS}일 | 손익비: 1:{RR_RATIO} | 비중: x{LOT_MULTIPLIER}")
    print("=" * 60)
    
    results = {}
    total_pnl = 0
    total_trades = 0
    total_wins = 0
    
    for symbol in SYMBOLS:
        result = backtest_symbol(symbol)
        results[symbol] = result
        total_pnl += result['pnl']
        total_trades += len(result['trades'])
        total_wins += result.get('wins', 0)
    
    # 최종 결과
    print("\n" + "=" * 60)
    print("최종 결과")
    print("=" * 60)
    
    print(f"\n{'심볼':<10} {'거래':<8} {'승률':<10} {'PnL':<12}")
    print("-" * 40)
    for symbol, result in results.items():
        trades_count = len(result['trades'])
        win_rate = result.get('win_rate', 0)
        pnl = result['pnl']
        print(f"{symbol:<10} {trades_count:<8} {win_rate:<10.1f}% ${pnl:<12.2f}")
    
    print("-" * 40)
    total_win_rate = (total_wins / total_trades * 100) if total_trades > 0 else 0
    print(f"{'총합':<10} {total_trades:<8} {total_win_rate:<10.1f}% ${total_pnl:<12.2f}")
    
    # 비중 3배 적용 시
    print(f"\n비중 x{LOT_MULTIPLIER} 적용 시: ${total_pnl * LOT_MULTIPLIER:.2f}")
    
    mt5.shutdown()


if __name__ == "__main__":
    main()
