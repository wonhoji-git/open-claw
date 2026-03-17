"""
박스권 매매 전략 백테스트 v1

전략:
- 박스권 식별: BB 수축 (밴드폭 < 평균의 70%, 밴드폭 < 3%)
- 진입: BB 하단/상단 터치 + 반전 캔들
- 분할 진입: 4구간 (박스 높이의 10% 간격)
- 손절: 박스 이탈 (박스 높이의 20% 추가)
- 익절: 반대쪽 BB 경계
- TF: M5
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import os

# 설정
SYMBOLS = ['NAS100', 'XAUUSD', 'BTCUSD', 'USOUSD', 'EURUSD']
INITIAL_BALANCE = 10000
RISK_PERCENT = 5.0  # 박스권은 보수적으로
BACKTEST_DAYS = 60

TF_MAP = {
    'M1': mt5.TIMEFRAME_M1,
    'M5': mt5.TIMEFRAME_M5,
    'M15': mt5.TIMEFRAME_M15,
    'M30': mt5.TIMEFRAME_M30,
    'H1': mt5.TIMEFRAME_H1,
    'H4': mt5.TIMEFRAME_H4,
    'D1': mt5.TIMEFRAME_D1,
}

# 심볼별 틱 밸류
TICK_VALUES = {
    'NAS100': 1.0,
    'BTCUSD': 1.0,
    'XAUUSD': 100.0,
    'EURUSD': 100000.0,
    'USOUSD': 10.0,
}


def load_data(symbol: str, tf: str = 'M5', days: int = BACKTEST_DAYS) -> pd.DataFrame:
    """MT5에서 데이터 로드"""
    tf_const = TF_MAP.get(tf, mt5.TIMEFRAME_M5)
    end = datetime.now()
    start = end - timedelta(days=days)
    
    rates = mt5.copy_rates_range(symbol, tf_const, start, end)
    
    if rates is None or len(rates) == 0:
        print(f"[!] 데이터 없음: {symbol} {tf}")
        return pd.DataFrame()
    
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df = df.set_index('time')
    return df


def calculate_bb(df: pd.DataFrame, period: int = 20, std: float = 2.0) -> dict:
    """볼린저 밴드 계산"""
    close = df['close']
    basis = close.rolling(period).mean()
    std_dev = close.rolling(period).std()
    upper = basis + std * std_dev
    lower = basis - std * std_dev
    
    return {
        'upper': upper,
        'lower': lower,
        'basis': basis,
        'std': std_dev,
    }


def identify_box(df: pd.DataFrame, lookback: int = 30) -> dict:
    """박스권 식별 (BB 수축 기반)
    
    Returns:
        {'is_box': bool, 'top': float, 'bottom': float, 'bb_width': float}
    """
    if len(df) < lookback + 20:
        return {'is_box': False, 'top': 0, 'bottom': 0, 'bb_width': 0}
    
    bb = calculate_bb(df, 20, 2.0)
    
    # 현재 BB 값
    bb_upper = bb['upper'].iloc[-2]  # 완성된 캔들 기준
    bb_lower = bb['lower'].iloc[-2]
    bb_basis = bb['basis'].iloc[-2]
    
    # BB 밴드폭 (%)
    bb_width = (bb_upper - bb_lower) / bb_basis * 100
    
    # 최근 BB 밴드폭 평균
    bb_width_series = (bb['upper'] - bb['lower']) / bb['basis'] * 100
    bb_width_avg = bb_width_series.tail(50).mean()
    
    # 박스 경계 (BB 상단/하단)
    box_top = bb_upper
    box_bottom = bb_lower
    
    # 박스권 조건
    # 1. BB 수축 (현재 밴드폭 < 평균의 70%)
    # 2. 밴드폭 < 3%
    is_box = (
        bb_width < bb_width_avg * 0.7 and
        bb_width < 3.0
    )
    
    return {
        'is_box': is_box,
        'top': box_top,
        'bottom': box_bottom,
        'bb_width': bb_width,
        'bb_width_avg': bb_width_avg,
        'bb_basis': bb_basis,
    }


def check_reversal_candle(df: pd.DataFrame, direction: str) -> bool:
    """반전 캔들 체크 (완성된 캔들 기준)"""
    if len(df) < 3:
        return False
    
    completed = df.iloc[-2]  # 완성된 캔들
    
    body = abs(completed['close'] - completed['open'])
    total_range = completed['high'] - completed['low']
    
    if total_range == 0:
        return False
    
    body_ratio = body / total_range
    upper_wick = completed['high'] - max(completed['open'], completed['close'])
    lower_wick = min(completed['open'], completed['close']) - completed['low']
    
    # 도지
    is_doji = body_ratio < 0.15
    
    if direction == "long":
        # 망치형: 아래꼬리 길고 위꼬리 짧음
        is_hammer = (lower_wick > body * 1.5) and (upper_wick < body * 0.5)
        # 양봉 반전
        is_bullish = completed['close'] > completed['open']
        return is_doji or is_hammer or is_bullish
    else:
        # 역망치형: 위꼬리 길고 아래꼬리 짧음
        is_inverted = (upper_wick > body * 1.5) and (lower_wick < body * 0.5)
        # 음봉 반전
        is_bearish = completed['close'] < completed['open']
        return is_doji or is_inverted or is_bearish


def check_signal(df: pd.DataFrame) -> tuple:
    """시그널 체크
    
    Returns:
        (direction, box_info) or ("none", None)
    """
    box = identify_box(df)
    
    if not box['is_box']:
        return "none", None
    
    completed = df.iloc[-2]  # 완성된 캔들
    box_height = box['top'] - box['bottom']
    tolerance = box_height * 0.1  # 박스 높이의 10% 허용
    
    # 박스 하단 터치 (Long)
    if completed['low'] <= box['bottom'] + tolerance:
        if check_reversal_candle(df, "long"):
            return "long", box
    
    # 박스 상단 터치 (Short)
    if completed['high'] >= box['top'] - tolerance:
        if check_reversal_candle(df, "short"):
            return "short", box
    
    return "none", None


def calculate_entries(direction: str, current_price: float, box: dict, 
                      balance: float, risk_pct: float, tick_value: float) -> list:
    """4구간 분할 진입 계산 (BB 기반)"""
    box_height = box['top'] - box['bottom']
    level_gap = box_height * 0.1  # 박스 높이의 10% 간격
    num_levels = 4
    
    # 손절 거리 (박스 이탈)
    if direction == "long":
        sl_price = box['bottom'] - box_height * 0.2
        sl_distance = current_price - sl_price
    else:
        sl_price = box['top'] + box_height * 0.2
        sl_distance = sl_price - current_price
    
    if sl_distance <= 0:
        return []
    
    total_risk = balance * (risk_pct / 100)
    risk_per_level = total_risk / num_levels
    
    entries = []
    for i in range(num_levels):
        level_num = i + 1
        
        if direction == "long":
            entry_price = current_price - (i * level_gap)
        else:
            entry_price = current_price + (i * level_gap)
        
        # 레벨별 손절 거리
        level_sl_distance = sl_distance + (i * level_gap)
        
        if level_sl_distance * tick_value > 0:
            lots = risk_per_level / (level_sl_distance * tick_value)
        else:
            lots = 0.01
        
        lots = max(0.01, min(round(lots, 2), 10.0))
        
        entries.append({
            'level': level_num,
            'price': round(entry_price, 5),
            'lots': lots,
        })
    
    return entries


def run_backtest(symbol: str, df: pd.DataFrame) -> dict:
    """단일 심볼 백테스트"""
    if len(df) < 100:
        return {'symbol': symbol, 'trades': [], 'pnl': 0}
    
    tick_value = TICK_VALUES.get(symbol, 1.0)
    balance = INITIAL_BALANCE
    trades = []
    position = None
    
    # 최소 50봉 이후부터 시작
    for i in range(60, len(df)):
        current_time = df.index[i]
        current_price = df['close'].iloc[i]
        current_high = df['high'].iloc[i]
        current_low = df['low'].iloc[i]
        
        data_until = df.iloc[:i+1]
        
        # 포지션 있을 때: 청산 체크
        if position:
            # 손절 체크
            if position['direction'] == "long":
                if current_low <= position['sl_price']:
                    # 손절
                    pnl = 0
                    for entry in position['entries']:
                        if entry.get('filled'):
                            entry_pnl = (position['sl_price'] - entry['price']) * entry['lots'] * tick_value
                            pnl += entry_pnl
                    
                    balance += pnl
                    trades.append({
                        'symbol': symbol,
                        'direction': 'long',
                        'entry_time': position['entry_time'],
                        'exit_time': current_time,
                        'exit_reason': 'sl',
                        'pnl': pnl,
                    })
                    position = None
                    continue
                
                # 익절 체크 (박스 상단)
                if current_high >= position['tp_price']:
                    pnl = 0
                    for entry in position['entries']:
                        if entry.get('filled'):
                            entry_pnl = (position['tp_price'] - entry['price']) * entry['lots'] * tick_value
                            pnl += entry_pnl
                    
                    balance += pnl
                    trades.append({
                        'symbol': symbol,
                        'direction': 'long',
                        'entry_time': position['entry_time'],
                        'exit_time': current_time,
                        'exit_reason': 'tp',
                        'pnl': pnl,
                    })
                    position = None
                    continue
            
            else:  # short
                if current_high >= position['sl_price']:
                    # 손절
                    pnl = 0
                    for entry in position['entries']:
                        if entry.get('filled'):
                            entry_pnl = (entry['price'] - position['sl_price']) * entry['lots'] * tick_value
                            pnl += entry_pnl
                    
                    balance += pnl
                    trades.append({
                        'symbol': symbol,
                        'direction': 'short',
                        'entry_time': position['entry_time'],
                        'exit_time': current_time,
                        'exit_reason': 'sl',
                        'pnl': pnl,
                    })
                    position = None
                    continue
                
                # 익절 체크 (박스 하단)
                if current_low <= position['tp_price']:
                    pnl = 0
                    for entry in position['entries']:
                        if entry.get('filled'):
                            entry_pnl = (entry['price'] - position['tp_price']) * entry['lots'] * tick_value
                            pnl += entry_pnl
                    
                    balance += pnl
                    trades.append({
                        'symbol': symbol,
                        'direction': 'short',
                        'entry_time': position['entry_time'],
                        'exit_time': current_time,
                        'exit_reason': 'tp',
                        'pnl': pnl,
                    })
                    position = None
                    continue
            
            # 분할 진입 체결 체크
            for entry in position['entries']:
                if entry.get('filled'):
                    continue
                
                if position['direction'] == "long":
                    if current_low <= entry['price']:
                        entry['filled'] = True
                        entry['fill_time'] = current_time
                else:
                    if current_high >= entry['price']:
                        entry['filled'] = True
                        entry['fill_time'] = current_time
            
            continue  # 포지션 있으면 신규 진입 안 함
        
        # 포지션 없을 때: 시그널 체크
        direction, box = check_signal(data_until)
        
        if direction == "none":
            continue
        
        # 진입 레벨 계산
        entries = calculate_entries(
            direction, current_price, box,
            balance, RISK_PERCENT, tick_value
        )
        
        if not entries:
            continue
        
        # L1 즉시 체결
        entries[0]['filled'] = True
        entries[0]['fill_time'] = current_time
        
        # 손절/익절 가격 (BB 기반)
        box_height = box['top'] - box['bottom']
        if direction == "long":
            sl_price = box['bottom'] - box_height * 0.2
            tp_price = box['top']
        else:
            sl_price = box['top'] + box_height * 0.2
            tp_price = box['bottom']
        
        position = {
            'direction': direction,
            'entry_time': current_time,
            'entries': entries,
            'sl_price': sl_price,
            'tp_price': tp_price,
            'box': box,
        }
    
    # 미청산 포지션 정리
    if position:
        current_price = df['close'].iloc[-1]
        pnl = 0
        for entry in position['entries']:
            if entry.get('filled'):
                if position['direction'] == "long":
                    entry_pnl = (current_price - entry['price']) * entry['lots'] * tick_value
                else:
                    entry_pnl = (entry['price'] - current_price) * entry['lots'] * tick_value
                pnl += entry_pnl
        
        balance += pnl
        trades.append({
            'symbol': symbol,
            'direction': position['direction'],
            'entry_time': position['entry_time'],
            'exit_time': df.index[-1],
            'exit_reason': 'eod',
            'pnl': pnl,
        })
    
    total_pnl = balance - INITIAL_BALANCE
    
    return {
        'symbol': symbol,
        'trades': trades,
        'pnl': total_pnl,
        'trade_count': len(trades),
        'win_count': len([t for t in trades if t['pnl'] > 0]),
        'loss_count': len([t for t in trades if t['pnl'] <= 0]),
    }


def main():
    # MT5 초기화
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    print("=" * 60)
    print("박스권 매매 백테스트 v1 (BB 수축 기반, M5, 4구간 분할)")
    print(f"기간: 최근 {BACKTEST_DAYS}일")
    print("=" * 60)
    
    total_pnl = 0
    total_trades = 0
    total_wins = 0
    
    results = []
    
    for symbol in SYMBOLS:
        print(f"\n[{symbol}] 로딩...")
        df = load_data(symbol, 'M5')
        
        if df.empty:
            print(f"  데이터 없음, 스킵")
            continue
        
        print(f"  데이터: {len(df)}봉 ({df.index[0]} ~ {df.index[-1]})")
        
        result = run_backtest(symbol, df)
        results.append(result)
        
        win_rate = result['win_count'] / result['trade_count'] * 100 if result['trade_count'] > 0 else 0
        
        print(f"  거래: {result['trade_count']}건 | 승: {result['win_count']} | 패: {result['loss_count']} | 승률: {win_rate:.1f}%")
        print(f"  손익: ${result['pnl']:,.2f}")
        
        total_pnl += result['pnl']
        total_trades += result['trade_count']
        total_wins += result['win_count']
    
    print("\n" + "=" * 60)
    print("전체 결과")
    print("=" * 60)
    
    total_win_rate = total_wins / total_trades * 100 if total_trades > 0 else 0
    
    print(f"총 거래: {total_trades}건")
    print(f"총 승률: {total_win_rate:.1f}%")
    print(f"총 손익: ${total_pnl:,.2f}")
    
    print("\n심볼별 요약:")
    for r in results:
        print(f"  {r['symbol']}: ${r['pnl']:+,.2f} ({r['trade_count']}건)")
    
    mt5.shutdown()


if __name__ == "__main__":
    main()
