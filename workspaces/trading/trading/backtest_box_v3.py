"""
박스권 매매 전략 백테스트 v3

전략:
- 1단계: 큰 TF (H1) 횡보 확인 (ADX < 20, MA 기울기 ±0.3%)
- 2단계: M5 BB 상하단 매매
  - BB1(20,2,close) 또는 BB2(4,4,open) 터치
  - 반전 캔들 확인
- 분할 진입: 4구간
- 손절: BB 밴드 이탈
- 익절: 반대쪽 BB 경계 또는 MA20
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

# 설정
SYMBOLS = ['NAS100', 'XAUUSD', 'BTCUSD', 'USOUSD']
INITIAL_BALANCE = 10000
RISK_PERCENT = 5.0
BACKTEST_DAYS = 60
BIG_TF = 'H1'
SMALL_TF = 'M5'

TF_MAP = {
    'M1': mt5.TIMEFRAME_M1,
    'M5': mt5.TIMEFRAME_M5,
    'M15': mt5.TIMEFRAME_M15,
    'M30': mt5.TIMEFRAME_M30,
    'H1': mt5.TIMEFRAME_H1,
    'H4': mt5.TIMEFRAME_H4,
    'D1': mt5.TIMEFRAME_D1,
}

TICK_VALUES = {
    'NAS100': 1.0,
    'BTCUSD': 1.0,
    'XAUUSD': 100.0,
    'EURUSD': 100000.0,
    'USOUSD': 10.0,
}


def load_data(symbol: str, tf: str, days: int = BACKTEST_DAYS) -> pd.DataFrame:
    """MT5에서 데이터 로드"""
    tf_const = TF_MAP.get(tf, mt5.TIMEFRAME_M5)
    end = datetime.now()
    start = end - timedelta(days=days)
    
    rates = mt5.copy_rates_range(symbol, tf_const, start, end)
    
    if rates is None or len(rates) == 0:
        return pd.DataFrame()
    
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df = df.set_index('time')
    return df


def calculate_adx(df: pd.DataFrame, period: int = 14) -> float:
    """ADX 계산"""
    if len(df) < period * 2:
        return 50
    
    high = df['high']
    low = df['low']
    close = df['close']
    
    plus_dm = high.diff()
    minus_dm = -low.diff()
    
    plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0)
    minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0)
    
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    
    atr = tr.rolling(period).mean()
    plus_di = 100 * (plus_dm.rolling(period).mean() / atr)
    minus_di = 100 * (minus_dm.rolling(period).mean() / atr)
    
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di + 0.0001)
    adx = dx.rolling(period).mean()
    
    return adx.iloc[-1] if not pd.isna(adx.iloc[-1]) else 50


def is_sideways(df: pd.DataFrame) -> tuple:
    """횡보 여부 확인"""
    if len(df) < 30:
        return False, "데이터 부족"
    
    adx = calculate_adx(df, 14)
    if adx > 20:
        return False, f"ADX={adx:.1f} (>20)"
    
    ma20 = df['close'].rolling(20).mean()
    if len(ma20) < 15:
        return False, "MA 데이터 부족"
    
    slope = (ma20.iloc[-1] - ma20.iloc[-10]) / ma20.iloc[-10] * 100
    if abs(slope) > 0.3:
        return False, f"MA기울기={slope:.2f}% (>0.3%)"
    
    return True, f"ADX={adx:.1f}, MA기울기={slope:.2f}%"


def calculate_bb(df: pd.DataFrame) -> dict:
    """BB1(20,2,close) + BB2(4,4,open) 계산"""
    if len(df) < 21:
        return None
    
    # BB1 (20, 2, close)
    bb1_basis = df['close'].rolling(20).mean()
    bb1_std = df['close'].rolling(20).std()
    bb1_upper = bb1_basis + 2 * bb1_std
    bb1_lower = bb1_basis - 2 * bb1_std
    
    # BB2 (4, 4, open) - 김직선 핵심
    bb2_basis = df['open'].rolling(4).mean()
    bb2_std = df['open'].rolling(4).std()
    bb2_upper = bb2_basis + 4 * bb2_std
    bb2_lower = bb2_basis - 4 * bb2_std
    
    return {
        'bb1_upper': bb1_upper.iloc[-2],
        'bb1_lower': bb1_lower.iloc[-2],
        'bb1_basis': bb1_basis.iloc[-2],
        'bb2_upper': bb2_upper.iloc[-2],
        'bb2_lower': bb2_lower.iloc[-2],
        'bb2_basis': bb2_basis.iloc[-2],
    }


def check_reversal_candle(df: pd.DataFrame, direction: str) -> bool:
    """반전 캔들 체크 (도지/망치만)"""
    if len(df) < 3:
        return False
    
    completed = df.iloc[-2]
    
    body = abs(completed['close'] - completed['open'])
    total_range = completed['high'] - completed['low']
    
    if total_range == 0:
        return False
    
    body_ratio = body / total_range
    upper_wick = completed['high'] - max(completed['open'], completed['close'])
    lower_wick = min(completed['open'], completed['close']) - completed['low']
    
    is_doji = body_ratio < 0.15
    
    if direction == "long":
        is_hammer = (lower_wick > body * 2) and (upper_wick < body * 0.3)
        return is_doji or is_hammer
    else:
        is_inverted = (upper_wick > body * 2) and (lower_wick < body * 0.3)
        return is_doji or is_inverted


def check_signal(df: pd.DataFrame) -> tuple:
    """BB 터치 시그널 체크
    
    Returns:
        (direction, bb_info) or ("none", None)
    """
    bb = calculate_bb(df)
    if bb is None:
        return "none", None
    
    completed = df.iloc[-2]
    
    # BB1 또는 BB2 하단 터치 → Long
    touch_lower = (
        completed['low'] <= bb['bb1_lower'] or 
        completed['low'] <= bb['bb2_lower']
    )
    
    # BB1 또는 BB2 상단 터치 → Short
    touch_upper = (
        completed['high'] >= bb['bb1_upper'] or 
        completed['high'] >= bb['bb2_upper']
    )
    
    if touch_lower:
        if check_reversal_candle(df, "long"):
            return "long", bb
    
    if touch_upper:
        if check_reversal_candle(df, "short"):
            return "short", bb
    
    return "none", None


def calculate_entries(direction: str, current_price: float, bb: dict,
                      balance: float, risk_pct: float, tick_value: float) -> list:
    """4구간 분할 진입 (BB 기반)"""
    
    # BB1 기준으로 간격 계산
    bb_height = bb['bb1_upper'] - bb['bb1_lower']
    level_gap = bb_height * 0.05  # BB 높이의 5% 간격
    
    num_levels = 4
    
    # 손절: BB 이탈 (BB 높이의 10% 추가)
    if direction == "long":
        sl_price = min(bb['bb1_lower'], bb['bb2_lower']) - bb_height * 0.1
        tp_price = bb['bb1_basis']  # MA20 (BB 중심)
        sl_distance = current_price - sl_price
    else:
        sl_price = max(bb['bb1_upper'], bb['bb2_upper']) + bb_height * 0.1
        tp_price = bb['bb1_basis']  # MA20 (BB 중심)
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


def run_backtest(symbol: str, df_big: pd.DataFrame, df_small: pd.DataFrame) -> dict:
    """단일 심볼 백테스트"""
    if len(df_small) < 100 or len(df_big) < 30:
        return {'symbol': symbol, 'trades': [], 'pnl': 0, 'trade_count': 0,
                'win_count': 0, 'loss_count': 0, 'sideways_checks': 0, 'sideways_pass': 0}
    
    tick_value = TICK_VALUES.get(symbol, 1.0)
    balance = INITIAL_BALANCE
    trades = []
    position = None
    
    sideways_checks = 0
    sideways_pass = 0
    
    for i in range(60, len(df_small)):
        current_time = df_small.index[i]
        current_price = df_small['close'].iloc[i]
        current_high = df_small['high'].iloc[i]
        current_low = df_small['low'].iloc[i]
        
        data_small = df_small.iloc[:i+1]
        
        # 포지션 관리
        if position:
            if position['direction'] == "long":
                if current_low <= position['sl_price']:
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
            
            else:
                if current_high >= position['sl_price']:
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
            
            # 분할 진입 체결
            for entry in position['entries']:
                if entry.get('filled'):
                    continue
                
                if position['direction'] == "long":
                    if current_low <= entry['price']:
                        entry['filled'] = True
                else:
                    if current_high >= entry['price']:
                        entry['filled'] = True
            
            continue
        
        # 신규 진입 체크
        data_big = df_big[df_big.index <= current_time]
        if len(data_big) < 30:
            continue
        
        sideways_checks += 1
        is_side, reason = is_sideways(data_big)
        
        if not is_side:
            continue
        
        sideways_pass += 1
        
        # BB 시그널 체크
        direction, bb = check_signal(data_small)
        
        if direction == "none":
            continue
        
        entries = calculate_entries(
            direction, current_price, bb,
            balance, RISK_PERCENT, tick_value
        )
        
        if not entries:
            continue
        
        entries[0]['filled'] = True
        
        # 손절/익절
        bb_height = bb['bb1_upper'] - bb['bb1_lower']
        if direction == "long":
            sl_price = min(bb['bb1_lower'], bb['bb2_lower']) - bb_height * 0.1
            tp_price = bb['bb1_basis']
        else:
            sl_price = max(bb['bb1_upper'], bb['bb2_upper']) + bb_height * 0.1
            tp_price = bb['bb1_basis']
        
        position = {
            'direction': direction,
            'entry_time': current_time,
            'entries': entries,
            'sl_price': sl_price,
            'tp_price': tp_price,
            'bb': bb,
        }
    
    # 미청산 포지션 정리
    if position:
        current_price = df_small['close'].iloc[-1]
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
            'exit_time': df_small.index[-1],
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
        'sideways_checks': sideways_checks,
        'sideways_pass': sideways_pass,
    }


def main():
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    print("=" * 60)
    print("박스권 매매 백테스트 v3 (H1 횡보 + M5 BB 상하단)")
    print(f"기간: 최근 {BACKTEST_DAYS}일")
    print(f"큰TF: {BIG_TF} (횡보 필터: ADX<20, MA기울기<0.3%)")
    print(f"작은TF: {SMALL_TF} (BB1(20,2) + BB2(4,4) 터치)")
    print("=" * 60)
    
    total_pnl = 0
    total_trades = 0
    total_wins = 0
    
    results = []
    
    for symbol in SYMBOLS:
        print(f"\n[{symbol}] 로딩...")
        
        df_big = load_data(symbol, BIG_TF, BACKTEST_DAYS)
        df_small = load_data(symbol, SMALL_TF, BACKTEST_DAYS)
        
        if df_big.empty or df_small.empty:
            print(f"  데이터 없음, 스킵")
            continue
        
        print(f"  {BIG_TF}: {len(df_big)}봉 | {SMALL_TF}: {len(df_small)}봉")
        
        result = run_backtest(symbol, df_big, df_small)
        results.append(result)
        
        win_rate = result['win_count'] / result['trade_count'] * 100 if result['trade_count'] > 0 else 0
        sideways_rate = result['sideways_pass'] / result['sideways_checks'] * 100 if result['sideways_checks'] > 0 else 0
        
        print(f"  횡보 통과: {result['sideways_pass']}/{result['sideways_checks']} ({sideways_rate:.1f}%)")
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
