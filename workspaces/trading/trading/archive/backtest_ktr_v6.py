"""
KTR 백테스트 v6 - 멀티타임프레임 + 패턴 리스크 조정

v5 대비 개선:
1. 멀티타임프레임 (H1 추세 + M5 진입)
2. 추세/시그널 방향 일치 확인
3. 패턴 매칭 시 리스크 증가 (7% → 9%)
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from dataclasses import dataclass
from typing import List, Optional, Tuple, Dict
from enum import Enum
from collections import defaultdict

import sys
sys.path.append('src')
from strategy.detector import KimJikseonDetector, Signal
from data.economic_calendar import EconomicCalendar
from data.timezone_utils import get_current_session, get_session_times


class Session(Enum):
    ASIA = "asia"
    EUROPE = "europe"
    US = "us"
    CLOSED = "closed"


@dataclass
class TradeResult:
    entry_time: datetime
    exit_time: datetime
    symbol: str
    session: str
    direction: str
    signal_score: int
    trend_direction: str
    trend_tf: str
    entry_price: float
    exit_price: float
    lots: float
    pnl_usd: float
    pnl_percent: float
    exit_reason: str
    risk_boosted: bool


class PatternTracker:
    """실시간 패턴 추적 (백테스트용)"""
    
    def __init__(self, min_trades: int = 5, min_wr: float = 65, min_pf: float = 1.5):
        self.trades: List[TradeResult] = []
        self.min_trades = min_trades
        self.min_wr = min_wr
        self.min_pf = min_pf
    
    def add_trade(self, trade: TradeResult):
        self.trades.append(trade)
    
    def get_risk_boost(
        self, 
        symbol: str, 
        session: str, 
        direction: str, 
        score: int,
        trend_tf: str
    ) -> float:
        """패턴 매칭으로 리스크 증가량 반환"""
        
        # 최근 거래만 (rolling window)
        recent = self.trades[-100:] if len(self.trades) > 100 else self.trades
        
        # 조건 매칭 거래 필터
        score_bucket = "high" if score >= 6 else "low"
        
        matching = [
            t for t in recent
            if t.symbol == symbol
            and t.session == session
            and t.direction == direction
            and t.trend_tf == trend_tf
            and (("high" if t.signal_score >= 6 else "low") == score_bucket)
        ]
        
        if len(matching) < self.min_trades:
            return 0.0
        
        wins = [t for t in matching if t.pnl_usd > 0]
        losses = [t for t in matching if t.pnl_usd < 0]
        
        win_rate = len(wins) / len(matching) * 100
        gross_profit = sum(t.pnl_usd for t in wins) if wins else 0
        gross_loss = abs(sum(t.pnl_usd for t in losses)) if losses else 1
        pf = gross_profit / gross_loss if gross_loss > 0 else 0
        
        if win_rate < self.min_wr or pf < self.min_pf:
            return 0.0
        
        # 리스크 증가량
        if win_rate >= 75 and pf >= 2.0:
            return 2.0
        elif win_rate >= 70 and pf >= 1.8:
            return 1.5
        else:
            return 1.0


class BacktesterV6:
    """v6 백테스터"""
    
    TICK_VALUES = {
        'NAS100': 1.0,
        'XAUUSD': 100.0,
        'BTCUSD': 1.0,
    }
    
    def __init__(
        self,
        account_balance: float = 10000,
        base_risk_percent: float = 7.0,
        max_risk_boost: float = 2.0,
        trend_tf: str = "H1",
        entry_tf: str = "M5",
        session_observation_minutes: int = 60,
        min_score: int = 4
    ):
        self.account_balance = account_balance
        self.base_risk = base_risk_percent
        self.max_risk_boost = max_risk_boost
        self.trend_tf = trend_tf
        self.entry_tf = entry_tf
        self.session_obs = session_observation_minutes
        
        self.detector = KimJikseonDetector(min_checks=min_score)
        self.economic_calendar = EconomicCalendar(30, 60)
        self.pattern_tracker = PatternTracker()
    
    def get_tick_value(self, symbol: str) -> float:
        for key, val in self.TICK_VALUES.items():
            if key in symbol.upper():
                return val
        return 1.0
    
    def get_session(self, dt: datetime) -> Tuple[str, bool, int]:
        session_name, is_obs, minutes_left, _ = get_current_session(dt)
        return session_name, is_obs, minutes_left
    
    def get_trend(self, df: pd.DataFrame) -> str:
        """MA 기반 추세 판단"""
        if len(df) < 50:
            return "none"
        
        ma20 = df['close'].rolling(20).mean().iloc[-1]
        ma50 = df['close'].rolling(50).mean().iloc[-1]
        current = df['close'].iloc[-1]
        
        if current > ma20 > ma50:
            return "long"
        elif current < ma20 < ma50:
            return "short"
        return "none"
    
    def calculate_sl_tp(self, df, direction, current_price):
        """SL/TP 계산"""
        ktr = (df['high'] - df['low']).tail(20).mean()
        
        # BB
        bb_basis = df['close'].rolling(20).mean().iloc[-1]
        bb_std = df['close'].rolling(20).std().iloc[-1]
        bb_upper = bb_basis + 2 * bb_std
        bb_lower = bb_basis - 2 * bb_std
        
        if direction == "long":
            sl = current_price - ktr * 1.5
            tp = bb_upper
        else:
            sl = current_price + ktr * 1.5
            tp = bb_lower
        
        return sl, tp, ktr
    
    def run(self, symbol: str, days: int = 90) -> Optional[Dict]:
        """백테스트 실행"""
        
        print(f"\n{'='*60}")
        print(f"v6 백테스트: {symbol}")
        print(f"추세TF: {self.trend_tf} | 진입TF: {self.entry_tf}")
        print(f"기본 리스크: {self.base_risk}% | 최대 부스트: +{self.max_risk_boost}%")
        print(f"{'='*60}")
        
        # 데이터 로드
        tf_map = {
            'M1': mt5.TIMEFRAME_M1, 'M5': mt5.TIMEFRAME_M5,
            'M15': mt5.TIMEFRAME_M15, 'H1': mt5.TIMEFRAME_H1,
            'H2': mt5.TIMEFRAME_H2, 'H4': mt5.TIMEFRAME_H4,
            'D1': mt5.TIMEFRAME_D1,
        }
        
        end = datetime.now()
        start = end - timedelta(days=days)
        
        # 진입용 데이터
        entry_tf_mt5 = tf_map.get(self.entry_tf, mt5.TIMEFRAME_M5)
        entry_rates = mt5.copy_rates_range(symbol, entry_tf_mt5, start, end)
        
        if entry_rates is None or len(entry_rates) < 200:
            print("진입 데이터 부족")
            return None
        
        entry_df = pd.DataFrame(entry_rates)
        entry_df['time'] = pd.to_datetime(entry_df['time'], unit='s')
        entry_df = entry_df.rename(columns={'tick_volume': 'volume'})
        
        # 추세용 데이터
        trend_tf_mt5 = tf_map.get(self.trend_tf, mt5.TIMEFRAME_H1)
        trend_rates = mt5.copy_rates_range(symbol, trend_tf_mt5, start, end)
        
        if trend_rates is None or len(trend_rates) < 50:
            print("추세 데이터 부족")
            return None
        
        trend_df = pd.DataFrame(trend_rates)
        trend_df['time'] = pd.to_datetime(trend_df['time'], unit='s')
        
        tick_value = self.get_tick_value(symbol)
        
        trades = []
        running_balance = self.account_balance
        position = None
        last_trade_idx = -30
        
        boosted_trades = 0
        
        for i in range(200, len(entry_df)):
            current_time = entry_df.iloc[i]['time']
            current_price = entry_df.iloc[i]['close']
            
            # 세션 체크
            session, is_obs, minutes_left = self.get_session(current_time)
            
            if session == "closed" or is_obs:
                continue
            
            # 경제지표 체크
            is_avoid, _ = self.economic_calendar.is_high_impact_time(current_time)
            if is_avoid:
                continue
            
            # 포지션 있을 때 - 청산 체크
            if position is not None:
                high = entry_df.iloc[i]['high']
                low = entry_df.iloc[i]['low']
                
                exit_price = None
                exit_reason = None
                
                # SL/TP 체크
                if position['direction'] == 'long':
                    if low <= position['sl']:
                        exit_price = position['sl']
                        exit_reason = 'sl'
                    elif high >= position['tp']:
                        exit_price = position['tp']
                        exit_reason = 'tp'
                else:
                    if high >= position['sl']:
                        exit_price = position['sl']
                        exit_reason = 'sl'
                    elif low <= position['tp']:
                        exit_price = position['tp']
                        exit_reason = 'tp'
                
                # 세션 종료 임박
                if minutes_left <= 30:
                    exit_price = current_price
                    exit_reason = 'session_end'
                
                if exit_price:
                    if position['direction'] == 'long':
                        pnl = (exit_price - position['entry_price']) * position['lots'] * tick_value
                    else:
                        pnl = (position['entry_price'] - exit_price) * position['lots'] * tick_value
                    
                    trade = TradeResult(
                        entry_time=position['entry_time'],
                        exit_time=current_time,
                        symbol=symbol,
                        session=position['session'],
                        direction=position['direction'],
                        signal_score=position['signal_score'],
                        trend_direction=position['trend'],
                        trend_tf=self.trend_tf,
                        entry_price=position['entry_price'],
                        exit_price=exit_price,
                        lots=position['lots'],
                        pnl_usd=pnl,
                        pnl_percent=(pnl / running_balance) * 100,
                        exit_reason=exit_reason,
                        risk_boosted=position['risk_boosted']
                    )
                    
                    trades.append(trade)
                    self.pattern_tracker.add_trade(trade)
                    running_balance += pnl
                    
                    if trade.risk_boosted:
                        boosted_trades += 1
                    
                    position = None
                    last_trade_idx = i
                    
                    if running_balance <= 0:
                        print("계좌 파산!")
                        break
                
                continue
            
            # 포지션 없을 때 - 진입 체크
            if i - last_trade_idx < 30:
                continue
            
            # 추세 판단
            trend_data = trend_df[trend_df['time'] <= current_time].tail(50)
            if len(trend_data) < 20:
                continue
            
            trend = self.get_trend(trend_data)
            if trend == "none":
                continue
            
            # 진입 시그널
            analysis_df = entry_df.iloc[i-199:i+1].copy().reset_index(drop=True)
            signal = self.detector.analyze(analysis_df)
            
            if signal.signal == Signal.NONE:
                continue
            
            # 추세/시그널 방향 일치 확인
            if signal.signal.value != trend:
                continue
            
            # 패턴 매칭 리스크 부스트
            risk_boost = self.pattern_tracker.get_risk_boost(
                symbol, session, signal.signal.value, signal.score, self.trend_tf
            )
            risk_boost = min(risk_boost, self.max_risk_boost)
            
            adjusted_risk = self.base_risk + risk_boost
            is_boosted = risk_boost > 0
            
            # SL/TP 계산
            sl, tp, ktr = self.calculate_sl_tp(analysis_df, signal.signal.value, current_price)
            
            # 포지션 사이즈
            sl_distance = abs(current_price - sl)
            max_risk_usd = running_balance * (adjusted_risk / 100)
            
            if sl_distance * tick_value > 0:
                lots = max_risk_usd / (sl_distance * tick_value)
            else:
                lots = 0.01
            
            lots = max(0.01, min(round(lots, 2), 10.0))
            
            position = {
                'direction': signal.signal.value,
                'entry_price': current_price,
                'entry_time': current_time,
                'sl': sl,
                'tp': tp,
                'lots': lots,
                'session': session,
                'signal_score': signal.score,
                'trend': trend,
                'risk_boosted': is_boosted,
            }
        
        if not trades:
            print("거래 없음")
            return None
        
        return self._calculate_results(trades, running_balance, boosted_trades)
    
    def _calculate_results(self, trades, final_balance, boosted_trades) -> Dict:
        wins = [t for t in trades if t.pnl_usd > 0]
        losses = [t for t in trades if t.pnl_usd < 0]
        
        total_pnl = sum(t.pnl_usd for t in trades)
        gross_profit = sum(t.pnl_usd for t in wins) if wins else 0
        gross_loss = abs(sum(t.pnl_usd for t in losses)) if losses else 1
        
        # MDD
        equity = [self.account_balance]
        for t in trades:
            equity.append(equity[-1] + t.pnl_usd)
        
        peak = equity[0]
        max_dd = 0
        for e in equity:
            if e > peak:
                peak = e
            dd = (peak - e) / peak * 100 if peak > 0 else 0
            if dd > max_dd:
                max_dd = dd
        
        # 부스트 거래 분석
        boosted = [t for t in trades if t.risk_boosted]
        boosted_wins = [t for t in boosted if t.pnl_usd > 0] if boosted else []
        boosted_wr = len(boosted_wins) / len(boosted) * 100 if boosted else 0
        
        result = {
            'total_trades': len(trades),
            'winning': len(wins),
            'losing': len(losses),
            'win_rate': len(wins) / len(trades) * 100,
            'total_pnl_usd': total_pnl,
            'total_pnl_pct': (total_pnl / self.account_balance) * 100,
            'max_drawdown': max_dd,
            'profit_factor': gross_profit / gross_loss if gross_loss > 0 else 0,
            'final_balance': final_balance,
            'boosted_trades': boosted_trades,
            'boosted_win_rate': boosted_wr,
            'trades': trades
        }
        
        self._print_results(result)
        return result
    
    def _print_results(self, r):
        print(f"\n결과:")
        print(f"  총 거래: {r['total_trades']} (승리: {r['winning']}, 패배: {r['losing']})")
        print(f"  승률: {r['win_rate']:.1f}%")
        print(f"  총 손익: ${r['total_pnl_usd']:.2f} ({r['total_pnl_pct']:.1f}%)")
        print(f"  최대 낙폭: {r['max_drawdown']:.1f}%")
        print(f"  Profit Factor: {r['profit_factor']:.2f}")
        print(f"  부스트 거래: {r['boosted_trades']}건 (승률: {r['boosted_win_rate']:.1f}%)")


def compare_versions():
    """v5 vs v6 비교"""
    
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    symbols = ["NAS100", "XAUUSD", "BTCUSD"]
    
    print("="*70)
    print("버전 비교: v5 (단일TF) vs v6 (멀티TF + 패턴 부스트)")
    print("="*70)
    
    # v5 설정 (단일 타임프레임)
    v5_results = {}
    print("\n[v5] 단일 타임프레임 (M5)")
    v5 = BacktesterV6(
        trend_tf="M5",  # 추세도 M5 (실질적으로 단일 TF)
        entry_tf="M5",
        base_risk_percent=7.0,
        max_risk_boost=0.0,  # 부스트 없음
    )
    
    for symbol in symbols:
        mt5.symbol_select(symbol, True)
        result = v5.run(symbol, days=90)
        if result:
            v5_results[symbol] = result
    
    # v6 설정 (멀티 타임프레임 + 부스트)
    v6_results = {}
    print("\n" + "="*70)
    print("[v6] 멀티타임프레임 (H1+M5) + 패턴 부스트")
    v6 = BacktesterV6(
        trend_tf="H1",
        entry_tf="M5", 
        base_risk_percent=7.0,
        max_risk_boost=2.0,  # 최대 +2%
    )
    
    for symbol in symbols:
        mt5.symbol_select(symbol, True)
        result = v6.run(symbol, days=90)
        if result:
            v6_results[symbol] = result
    
    # 비교 출력
    print("\n" + "="*70)
    print("버전 비교 요약")
    print("="*70)
    print(f"{'심볼':<10} {'버전':<5} {'거래':<6} {'승률':<8} {'손익':<12} {'PF':<6} {'MDD':<8}")
    print("-"*70)
    
    for symbol in symbols:
        if symbol in v5_results:
            r5 = v5_results[symbol]
            print(f"{symbol:<10} {'v5':<5} {r5['total_trades']:<6} {r5['win_rate']:.1f}%   "
                  f"${r5['total_pnl_usd']:>+8.0f}   {r5['profit_factor']:.2f}   {r5['max_drawdown']:.1f}%")
        
        if symbol in v6_results:
            r6 = v6_results[symbol]
            print(f"{'':<10} {'v6':<5} {r6['total_trades']:<6} {r6['win_rate']:.1f}%   "
                  f"${r6['total_pnl_usd']:>+8.0f}   {r6['profit_factor']:.2f}   {r6['max_drawdown']:.1f}%")
        print()
    
    # 총합
    v5_total = sum(r['total_pnl_usd'] for r in v5_results.values())
    v6_total = sum(r['total_pnl_usd'] for r in v6_results.values())
    
    v5_avg_wr = np.mean([r['win_rate'] for r in v5_results.values()])
    v6_avg_wr = np.mean([r['win_rate'] for r in v6_results.values()])
    
    print("-"*70)
    print(f"{'총합':<10} {'v5':<5} {'':<6} {v5_avg_wr:.1f}%   ${v5_total:>+8.0f}")
    print(f"{'':<10} {'v6':<5} {'':<6} {v6_avg_wr:.1f}%   ${v6_total:>+8.0f}")
    
    improvement = ((v6_total - v5_total) / abs(v5_total)) * 100 if v5_total != 0 else 0
    print(f"\n개선: {improvement:+.1f}%")
    
    mt5.shutdown()


if __name__ == "__main__":
    compare_versions()
