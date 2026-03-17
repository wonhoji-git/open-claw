"""
KTR 구간 매매 v5 - 김직선 실전 규칙

1. 세션 기반 트레이딩
   - 아시아장 (09:00-16:00 KST)
   - 유럽장 (16:00-01:00 KST)  
   - 미국장 (22:00-07:00 KST)
   - 장 초반 1시간: 추세 확인만 (진입 X)
   - 포지션은 해당 장에서 정리

2. 추가 지지/저항
   - 전날 미장 시가/종가

3. 경제 지표 필터 (백테스트에서는 주요 시간대 회피)
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta, time
from dataclasses import dataclass
from typing import List, Optional, Tuple
from enum import Enum

import sys
sys.path.append('src')
from strategy.detector import KimJikseonDetector, Signal
from data.economic_calendar import EconomicCalendar


class Session(Enum):
    ASIA = "asia"      # 09:00-16:00 KST
    EUROPE = "europe"  # 16:00-01:00 KST
    US = "us"          # 22:00-07:00 KST
    CLOSED = "closed"


@dataclass
class EntryLevel:
    level: int
    price: float
    lots: float
    filled: bool = False
    closed: bool = False
    close_price: float = 0
    close_reason: str = ""
    pnl: float = 0


@dataclass
class KTRTrade:
    entry_time: datetime
    exit_time: datetime
    session: str
    direction: str
    sr_level: float
    us_prev_open: float
    us_prev_close: float
    entries: List[EntryLevel]
    ktr: float
    total_pnl_usd: float
    total_pnl_percent: float
    partial_exits: List[str]


class KTRBacktesterV5:
    """김직선 실전 규칙 백테스터"""
    
    TICK_VALUES = {
        'NAS100': 1.0,
        'XAUUSD': 100.0,
        'BTCUSD': 1.0,
    }
    
    # 세션 시간 (KST 기준, UTC+9)
    # 데이터는 UTC로 저장되므로 변환 필요
    SESSION_TIMES = {
        Session.ASIA: (0, 7),      # 00:00-07:00 UTC = 09:00-16:00 KST
        Session.EUROPE: (7, 16),   # 07:00-16:00 UTC = 16:00-01:00 KST
        Session.US: (13, 22),      # 13:00-22:00 UTC = 22:00-07:00 KST
    }
    
    def __init__(
        self,
        account_balance: float = 10000,
        max_risk_percent: float = 7.0,
        ktr_sl_buffer: float = 1.0,
        ma_long: int = 120,
        bb_period: int = 20,
        bb_std: float = 2.0,
        trailing_lock_percent: float = 50.0,
        session_observation_minutes: int = 60,  # 장 초반 관찰 시간
        min_score: int = 4
    ):
        self.account_balance = account_balance
        self.max_risk_percent = max_risk_percent
        self.ktr_sl_buffer = ktr_sl_buffer
        self.ma_long = ma_long
        self.bb_period = bb_period
        self.bb_std = bb_std
        self.trailing_lock_percent = trailing_lock_percent
        self.session_observation_minutes = session_observation_minutes
        
        self.detector = KimJikseonDetector(min_checks=min_score)
        self.economic_calendar = EconomicCalendar(
            avoid_minutes_before=30,
            avoid_minutes_after=60
        )
    
    def get_tick_value(self, symbol: str) -> float:
        for key, val in self.TICK_VALUES.items():
            if key in symbol.upper():
                return val
        return 1.0
    
    def get_session(self, dt: datetime) -> Tuple[Session, bool, int]:
        """
        현재 세션과 관찰 시간 여부 반환
        Returns: (session, is_observation_period, minutes_until_session_end)
        """
        hour = dt.hour
        minute = dt.minute
        
        # 세션 판단 (UTC 기준)
        session = Session.CLOSED
        session_end_hour = 0
        
        for sess, (start, end) in self.SESSION_TIMES.items():
            if start <= hour < end:
                session = sess
                session_end_hour = end
                break
        
        if session == Session.CLOSED:
            return Session.CLOSED, False, 0
        
        # 장 초반 관찰 시간 체크
        session_start = self.SESSION_TIMES[session][0]
        minutes_since_open = (hour - session_start) * 60 + minute
        is_observation = minutes_since_open < self.session_observation_minutes
        
        # 세션 종료까지 남은 시간
        minutes_until_end = (session_end_hour - hour) * 60 - minute
        
        return session, is_observation, minutes_until_end
    
    def is_avoid_time(self, dt: datetime) -> Tuple[bool, str]:
        """경제 지표 발표 시간대 회피 (별3개 지표)"""
        return self.economic_calendar.is_high_impact_time(dt)
    
    def get_us_prev_session(self, df: pd.DataFrame, current_idx: int) -> Tuple[float, float]:
        """전날 미장 시가/종가 구하기"""
        current_time = df.index[current_idx]
        
        # 최근 24-48시간 데이터에서 미장 시간대 찾기
        lookback_start = max(0, current_idx - 576)  # 48시간 (5분봉 기준)
        
        us_candles = []
        for i in range(lookback_start, current_idx):
            candle_time = df.index[i]
            hour = candle_time.hour
            
            # 미장 시간 (13:00-22:00 UTC)
            if 13 <= hour < 22:
                # 전날 것만
                if candle_time.date() < current_time.date():
                    us_candles.append(df.iloc[i])
        
        if not us_candles:
            return 0, 0
        
        us_open = us_candles[0]['open']
        us_close = us_candles[-1]['close']
        
        return us_open, us_close
    
    def calculate_ktr(self, df: pd.DataFrame, lookback: int = 20) -> float:
        recent = df.tail(lookback)
        ranges = recent['high'] - recent['low']
        return ranges.mean()
    
    def find_support_resistance(
        self, 
        df: pd.DataFrame, 
        current_price: float, 
        direction: str,
        us_prev_open: float,
        us_prev_close: float
    ) -> float:
        """
        지지/저항 찾기 (전날 미장 시가/종가 포함)
        """
        lookback = 50
        recent = df.tail(lookback)
        
        # 피봇 포인트 찾기
        levels = []
        
        if direction == "long":
            # 피봇 로우
            for i in range(2, len(recent) - 2):
                if (recent['low'].iloc[i] < recent['low'].iloc[i-1] and
                    recent['low'].iloc[i] < recent['low'].iloc[i-2] and
                    recent['low'].iloc[i] < recent['low'].iloc[i+1] and
                    recent['low'].iloc[i] < recent['low'].iloc[i+2]):
                    if recent['low'].iloc[i] < current_price:
                        levels.append(recent['low'].iloc[i])
            
            # 전날 미장 시가/종가 추가
            if us_prev_open > 0 and us_prev_open < current_price:
                levels.append(us_prev_open)
            if us_prev_close > 0 and us_prev_close < current_price:
                levels.append(us_prev_close)
            
            return max(levels) if levels else recent['low'].min()
        
        else:  # short
            for i in range(2, len(recent) - 2):
                if (recent['high'].iloc[i] > recent['high'].iloc[i-1] and
                    recent['high'].iloc[i] > recent['high'].iloc[i-2] and
                    recent['high'].iloc[i] > recent['high'].iloc[i+1] and
                    recent['high'].iloc[i] > recent['high'].iloc[i+2]):
                    if recent['high'].iloc[i] > current_price:
                        levels.append(recent['high'].iloc[i])
            
            if us_prev_open > 0 and us_prev_open > current_price:
                levels.append(us_prev_open)
            if us_prev_close > 0 and us_prev_close > current_price:
                levels.append(us_prev_close)
            
            return min(levels) if levels else recent['high'].max()
    
    def calculate_entries(self, direction, current_price, sr_level, ktr, tick_value, account_balance):
        if direction == "long":
            sl_price = sr_level - (ktr * self.ktr_sl_buffer)
        else:
            sl_price = sr_level + (ktr * self.ktr_sl_buffer)
        
        total_risk = account_balance * (self.max_risk_percent / 100)
        entry_spacing = ktr
        distance_to_sr = abs(current_price - sr_level)
        max_levels = max(1, int(distance_to_sr / entry_spacing) + 1)
        max_levels = min(max_levels, 5)
        
        entries = []
        for i in range(max_levels):
            if direction == "long":
                entry_price = current_price - (i * entry_spacing)
                if entry_price < sr_level:
                    break
            else:
                entry_price = current_price + (i * entry_spacing)
                if entry_price > sr_level:
                    break
            
            distance_to_sl = abs(entry_price - sl_price)
            risk_per_level = total_risk / max_levels
            
            if distance_to_sl * tick_value > 0:
                lots = risk_per_level / (distance_to_sl * tick_value)
            else:
                lots = 0.01
            
            lots = max(0.01, min(round(lots, 2), 10.0))
            
            entries.append(EntryLevel(
                level=i + 1,
                price=entry_price,
                lots=lots
            ))
        
        return entries, sl_price, len(entries)
    
    def simulate_trade(
        self,
        df: pd.DataFrame,
        signal_idx: int,
        direction: str,
        entries: List[EntryLevel],
        sl_price: float,
        sr_level: float,
        ktr: float,
        tick_value: float,
        entry_session: Session,
        us_prev_open: float,
        us_prev_close: float
    ) -> Optional[KTRTrade]:
        """세션 기반 부분 익절 + 트레일링 시뮬레이션"""
        
        filled_entries = []
        trailing_sl = {}
        
        for i in range(signal_idx, min(signal_idx + 500, len(df))):
            candle = df.iloc[i]
            current_time = df.index[i]
            
            # 현재 세션 체크
            current_session, is_obs, minutes_left = self.get_session(current_time)
            
            # 지표 계산
            if i > self.ma_long:
                lookback_df = df.iloc[:i+1]
                ma_long = lookback_df['close'].rolling(self.ma_long).mean().iloc[-1]
                bb_basis = lookback_df['close'].rolling(self.bb_period).mean()
                bb_std_val = lookback_df['close'].rolling(self.bb_period).std()
                bb_upper = (bb_basis + self.bb_std * bb_std_val).iloc[-1]
                bb_lower = (bb_basis - self.bb_std * bb_std_val).iloc[-1]
            else:
                continue
            
            # 진입 체크
            for entry in entries:
                if entry.filled or entry.closed:
                    continue
                
                if direction == "long":
                    if candle['low'] <= entry.price:
                        entry.filled = True
                        filled_entries.append(entry)
                        trailing_sl[entry.level] = sl_price
                else:
                    if candle['high'] >= entry.price:
                        entry.filled = True
                        filled_entries.append(entry)
                        trailing_sl[entry.level] = sl_price
            
            # 세션 종료 임박 - 모든 포지션 정리 (30분 전)
            if filled_entries and minutes_left <= 30 and minutes_left > 0:
                exit_price = candle['close']
                for entry in filled_entries:
                    if not entry.closed:
                        self._close_entry(entry, exit_price, 'session_end', direction, tick_value)
                
                if all(e.closed for e in filled_entries):
                    return self._create_trade(
                        df, signal_idx, i, entry_session.value, direction,
                        filled_entries, sr_level, ktr, us_prev_open, us_prev_close
                    )
            
            # 각 구간별 익절/손절 체크
            for entry in filled_entries:
                if entry.closed:
                    continue
                
                current_price = candle['close']
                
                # 트레일링 SL 업데이트
                if direction == "long":
                    current_pnl_pct = ((current_price - entry.price) / entry.price) * 100
                else:
                    current_pnl_pct = ((entry.price - current_price) / entry.price) * 100
                
                if current_pnl_pct > 0:
                    lock_price_move = (current_price - entry.price) * (self.trailing_lock_percent / 100)
                    if direction == "long":
                        new_trailing_sl = entry.price + lock_price_move
                        if new_trailing_sl > trailing_sl.get(entry.level, sl_price):
                            trailing_sl[entry.level] = new_trailing_sl
                    else:
                        new_trailing_sl = entry.price - abs(lock_price_move)
                        if new_trailing_sl < trailing_sl.get(entry.level, sl_price):
                            trailing_sl[entry.level] = new_trailing_sl
                
                # 구간별 익절 전략
                if entry.level == 1:
                    if direction == "long" and candle['high'] >= bb_upper:
                        self._close_entry(entry, bb_upper, 'bb', direction, tick_value)
                    elif direction == "short" and candle['low'] <= bb_lower:
                        self._close_entry(entry, bb_lower, 'bb', direction, tick_value)
                
                elif entry.level == 2:
                    if direction == "long":
                        if candle['high'] >= ma_long and ma_long > entry.price:
                            self._close_entry(entry, ma_long, 'ma120', direction, tick_value)
                        elif candle['high'] >= bb_upper:
                            self._close_entry(entry, bb_upper, 'bb', direction, tick_value)
                    else:
                        if candle['low'] <= ma_long and ma_long < entry.price:
                            self._close_entry(entry, ma_long, 'ma120', direction, tick_value)
                        elif candle['low'] <= bb_lower:
                            self._close_entry(entry, bb_lower, 'bb', direction, tick_value)
                
                else:
                    entry_trailing_sl = trailing_sl.get(entry.level, sl_price)
                    
                    if direction == "long":
                        if candle['low'] <= entry_trailing_sl:
                            close_price = max(entry_trailing_sl, candle['low'])
                            reason = 'trailing' if entry_trailing_sl > sl_price else 'sl'
                            self._close_entry(entry, close_price, reason, direction, tick_value)
                    else:
                        if candle['high'] >= entry_trailing_sl:
                            close_price = min(entry_trailing_sl, candle['high'])
                            reason = 'trailing' if entry_trailing_sl < sl_price else 'sl'
                            self._close_entry(entry, close_price, reason, direction, tick_value)
                
                # 원래 손절
                if not entry.closed:
                    if direction == "long" and candle['low'] <= sl_price:
                        self._close_entry(entry, sl_price, 'sl', direction, tick_value)
                    elif direction == "short" and candle['high'] >= sl_price:
                        self._close_entry(entry, sl_price, 'sl', direction, tick_value)
            
            if filled_entries and all(e.closed for e in filled_entries):
                return self._create_trade(
                    df, signal_idx, i, entry_session.value, direction,
                    filled_entries, sr_level, ktr, us_prev_open, us_prev_close
                )
        
        # 타임아웃
        if filled_entries:
            exit_price = df.iloc[min(signal_idx + 499, len(df) - 1)]['close']
            for entry in filled_entries:
                if not entry.closed:
                    self._close_entry(entry, exit_price, 'timeout', direction, tick_value)
            
            return self._create_trade(
                df, signal_idx, min(signal_idx + 499, len(df) - 1),
                entry_session.value, direction, filled_entries, sr_level, ktr,
                us_prev_open, us_prev_close
            )
        
        return None
    
    def _close_entry(self, entry, close_price, reason, direction, tick_value):
        entry.closed = True
        entry.close_price = close_price
        entry.close_reason = reason
        
        if direction == "long":
            entry.pnl = (close_price - entry.price) * entry.lots * tick_value
        else:
            entry.pnl = (entry.price - close_price) * entry.lots * tick_value
    
    def _create_trade(self, df, entry_idx, exit_idx, session, direction, entries, sr_level, ktr, us_open, us_close):
        total_pnl = sum(e.pnl for e in entries)
        partial_exits = [f"L{e.level}:{e.close_reason}" for e in entries]
        
        return KTRTrade(
            entry_time=df.index[entry_idx],
            exit_time=df.index[exit_idx],
            session=session,
            direction=direction,
            sr_level=sr_level,
            us_prev_open=us_open,
            us_prev_close=us_close,
            entries=entries,
            ktr=ktr,
            total_pnl_usd=total_pnl,
            total_pnl_percent=(total_pnl / self.account_balance) * 100,
            partial_exits=partial_exits
        )
    
    def run(self, symbol, timeframe, start, end, lookback=200):
        print(f"\n{'='*60}")
        print(f"김직선 KTR v5 (세션 기반): {symbol}")
        print(f"기간: {start.date()} ~ {end.date()}")
        print(f"규칙:")
        print(f"  - 장 초반 {self.session_observation_minutes}분: 관찰만")
        print(f"  - 포지션은 해당 장에서 정리")
        print(f"  - 전날 미장 시가/종가 = 지지/저항")
        print(f"  - 경제지표 시간대 회피")
        print(f"{'='*60}")
        
        rates = mt5.copy_rates_range(symbol, timeframe, start, end)
        if rates is None or len(rates) < lookback:
            print("데이터 부족")
            return None
        
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.rename(columns={'tick_volume': 'volume'})
        df = df.set_index('time')
        
        tick_value = self.get_tick_value(symbol)
        
        trades = []
        running_balance = self.account_balance
        last_trade_idx = -50
        
        session_stats = {Session.ASIA.value: 0, Session.EUROPE.value: 0, Session.US.value: 0}
        
        for i in range(lookback, len(df)):
            if i - last_trade_idx < 50:
                continue
            
            current_time = df.index[i]
            
            # 세션 체크
            session, is_observation, minutes_left = self.get_session(current_time)
            
            # 관찰 시간이거나 세션 종료 임박이면 스킵
            if session == Session.CLOSED or is_observation or minutes_left < 60:
                continue
            
            # 경제 지표 시간 회피 (별3개)
            is_avoid, indicator = self.is_avoid_time(current_time)
            if is_avoid:
                continue
            
            analysis_df = df.iloc[i-lookback:i+1].copy().reset_index(drop=True)
            signal = self.detector.analyze(analysis_df)
            
            if signal.signal == Signal.NONE:
                continue
            
            current_price = df.iloc[i]['close']
            direction = signal.signal.value
            ktr = self.calculate_ktr(analysis_df)
            
            # 전날 미장 시가/종가
            us_prev_open, us_prev_close = self.get_us_prev_session(df, i)
            
            # 지지/저항
            sr_level = self.find_support_resistance(
                analysis_df, current_price, direction, us_prev_open, us_prev_close
            )
            
            entries, sl_price, num_levels = self.calculate_entries(
                direction, current_price, sr_level, ktr, tick_value, running_balance
            )
            
            if not entries:
                continue
            
            trade = self.simulate_trade(
                df, i, direction, entries, sl_price, sr_level, ktr, tick_value,
                session, us_prev_open, us_prev_close
            )
            
            if trade:
                trades.append(trade)
                running_balance += trade.total_pnl_usd
                session_stats[trade.session] = session_stats.get(trade.session, 0) + 1
                
                if running_balance <= 0:
                    print("계좌 파산!")
                    break
                
                last_trade_idx = i
        
        if not trades:
            print("거래 없음")
            return None
        
        result = self._calculate_result(trades, running_balance, session_stats)
        self._print_result(result)
        
        return result
    
    def _calculate_result(self, trades, final_balance, session_stats):
        wins = [t for t in trades if t.total_pnl_usd > 0]
        losses = [t for t in trades if t.total_pnl_usd < 0]
        
        total_pnl = sum(t.total_pnl_usd for t in trades)
        gross_profit = sum(t.total_pnl_usd for t in wins) if wins else 0
        gross_loss = abs(sum(t.total_pnl_usd for t in losses)) if losses else 1
        
        exit_counts = {'bb': 0, 'ma120': 0, 'trailing': 0, 'sl': 0, 'session_end': 0}
        for t in trades:
            for exit_info in t.partial_exits:
                reason = exit_info.split(':')[1]
                if reason in exit_counts:
                    exit_counts[reason] += 1
        
        equity = [self.account_balance]
        for t in trades:
            equity.append(equity[-1] + t.total_pnl_usd)
        
        peak = equity[0]
        max_dd = 0
        for e in equity:
            if e > peak:
                peak = e
            dd = (peak - e) / peak * 100 if peak > 0 else 0
            if dd > max_dd:
                max_dd = dd
        
        return {
            'total_trades': len(trades),
            'winning': len(wins),
            'losing': len(losses),
            'win_rate': len(wins) / len(trades) * 100,
            'session_stats': session_stats,
            'exit_counts': exit_counts,
            'total_pnl_usd': total_pnl,
            'total_pnl_pct': (total_pnl / self.account_balance) * 100,
            'max_drawdown': max_dd,
            'profit_factor': gross_profit / gross_loss if gross_loss > 0 else 0,
            'final_balance': final_balance,
            'trades': trades
        }
    
    def _print_result(self, result):
        print(f"\n{'='*60}")
        print("결과")
        print(f"{'='*60}")
        print(f"총 거래: {result['total_trades']}")
        print(f"승리: {result['winning']} | 패배: {result['losing']}")
        print(f"승률: {result['win_rate']:.1f}%")
        
        ss = result['session_stats']
        print(f"세션별: 아시아 {ss.get('asia',0)} | 유럽 {ss.get('europe',0)} | 미국 {ss.get('us',0)}")
        
        ec = result['exit_counts']
        print(f"익절: BB {ec['bb']} | MA {ec['ma120']} | Trail {ec['trailing']} | SL {ec['sl']} | 세션종료 {ec['session_end']}")
        
        print(f"총 손익: ${result['total_pnl_usd']:.2f} ({result['total_pnl_pct']:.1f}%)")
        print(f"최대 낙폭: {result['max_drawdown']:.1f}%")
        print(f"Profit Factor: {result['profit_factor']:.2f}")
        print(f"최종 잔고: ${result['final_balance']:.2f}")
        
        print(f"\n최근 10개 거래:")
        for t in result['trades'][-10:]:
            icon = "✅" if t.total_pnl_usd > 0 else "❌"
            exits = " ".join(t.partial_exits)
            print(f"  {icon} {t.entry_time.strftime('%m/%d %H:%M')} [{t.session}] "
                  f"{t.direction.upper()} ${t.total_pnl_usd:+.2f}")


def main():
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    print("="*60)
    print("김직선 KTR v5 - 세션 기반 트레이딩")
    print("="*60)
    
    backtester = KTRBacktesterV5(
        account_balance=10000,
        max_risk_percent=7.0,
        ktr_sl_buffer=1.0,
        ma_long=120,
        bb_period=20,
        bb_std=2.0,
        trailing_lock_percent=50.0,
        session_observation_minutes=60,  # 장 초반 1시간 관찰
        min_score=4
    )
    
    end = datetime.now()
    start = end - timedelta(days=90)  # 90일 백테스트
    
    symbols = ["NAS100", "XAUUSD", "BTCUSD"]
    
    all_results = []
    for symbol in symbols:
        mt5.symbol_select(symbol, True)
        result = backtester.run(symbol, mt5.TIMEFRAME_M5, start, end)
        if result:
            all_results.append(result)
    
    if all_results:
        print(f"\n{'='*60}")
        print("종합")
        print(f"{'='*60}")
        total_pnl = sum(r['total_pnl_usd'] for r in all_results)
        avg_wr = sum(r['win_rate'] for r in all_results) / len(all_results)
        print(f"총 손익: ${total_pnl:.2f}")
        print(f"평균 승률: {avg_wr:.1f}%")
    
    mt5.shutdown()


if __name__ == "__main__":
    main()
