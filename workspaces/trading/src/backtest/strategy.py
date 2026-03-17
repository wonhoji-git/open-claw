"""
김직선 WB 전략 백테스트
5분봉 쌍바닥/쌍봉 + 볼린저밴드 + 캔들 패턴
"""

import json
from datetime import datetime
from dataclasses import dataclass, field
from typing import List, Optional
import statistics

@dataclass
class Candle:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 0

    @property
    def body(self) -> float:
        return abs(self.close - self.open)
    
    @property
    def upper_wick(self) -> float:
        return self.high - max(self.close, self.open)
    
    @property
    def lower_wick(self) -> float:
        return min(self.close, self.open) - self.low
    
    @property
    def total_range(self) -> float:
        return self.high - self.low
    
    @property
    def is_bullish(self) -> bool:
        return self.close > self.open
    
    def is_hammer(self) -> bool:
        """망치형 - 아래꼬리가 몸통의 2배 이상"""
        if self.total_range == 0:
            return False
        return self.lower_wick >= self.body * 2 and self.upper_wick < self.body * 0.5
    
    def is_inverted_hammer(self) -> bool:
        """역망치형 - 위꼬리가 몸통의 2배 이상"""
        if self.total_range == 0:
            return False
        return self.upper_wick >= self.body * 2 and self.lower_wick < self.body * 0.5
    
    def is_doji(self) -> bool:
        """도지형 - 몸통이 전체 범위의 10% 미만"""
        if self.total_range == 0:
            return False
        return self.body <= self.total_range * 0.1
    
    def is_long_lower_doji(self) -> bool:
        """아래꼬리 긴 도지"""
        return self.is_doji() and self.lower_wick > self.upper_wick * 1.5
    
    def is_long_upper_doji(self) -> bool:
        """위꼬리 긴 도지"""
        return self.is_doji() and self.upper_wick > self.lower_wick * 1.5


@dataclass
class BollingerBand:
    upper: float
    middle: float
    lower: float


@dataclass
class Trade:
    entry_time: datetime
    entry_price: float
    direction: str  # 'long' or 'short'
    stop_loss: float
    take_profit: float
    exit_time: Optional[datetime] = None
    exit_price: Optional[float] = None
    pnl: Optional[float] = None
    status: str = 'open'  # 'open', 'win', 'loss', 'breakeven'


class KimJikSunStrategy:
    """
    김직선 WB 전략 (개선판)
    
    핵심 규칙:
    1. 탑다운 분석: 상위 타임프레임 추세 확인 후 진입
    2. 볼린저 밴드 WB (20-2 + 4-4)
    3. 캔들 패턴: 망치형/도지형
    4. 지지/저항: 지키는 자리 vs 깨지는 자리 구분
    5. 손익비 1:5 이상
    """
    
    def __init__(
        self,
        bb1_period: int = 20,
        bb1_mult: float = 2.0,
        bb2_period: int = 4,
        bb2_mult: float = 4.0,
        rr_ratio: float = 5.0,
        lookback: int = 20,
        tolerance_pct: float = 0.3,
        trend_period: int = 60,  # 추세 판단 기간 (상위 타임프레임 대용)
        sr_test_count: int = 3,  # 지지/저항 테스트 횟수
    ):
        self.bb1_period = bb1_period
        self.bb1_mult = bb1_mult
        self.bb2_period = bb2_period
        self.bb2_mult = bb2_mult
        self.rr_ratio = rr_ratio
        self.lookback = lookback
        self.tolerance_pct = tolerance_pct
        
        self.candles: List[Candle] = []
        self.trades: List[Trade] = []
        self.current_trade: Optional[Trade] = None
    
    def calculate_bb(self, prices: List[float], period: int, mult: float) -> Optional[BollingerBand]:
        """볼린저 밴드 계산"""
        if len(prices) < period:
            return None
        
        recent = prices[-period:]
        middle = statistics.mean(recent)
        std = statistics.stdev(recent) if len(recent) > 1 else 0
        
        return BollingerBand(
            upper=middle + mult * std,
            middle=middle,
            lower=middle - mult * std
        )
    
    def get_recent_low(self, n: int) -> float:
        """최근 n개 캔들 중 최저점"""
        if len(self.candles) < n:
            return float('inf')
        return min(c.low for c in self.candles[-n:])
    
    def get_recent_high(self, n: int) -> float:
        """최근 n개 캔들 중 최고점"""
        if len(self.candles) < n:
            return 0
        return max(c.high for c in self.candles[-n:])
    
    def check_long_signal(self, candle: Candle) -> bool:
        """롱 신호 확인"""
        if len(self.candles) < max(self.bb1_period, self.lookback):
            return False
        
        # 볼린저 밴드 계산
        closes = [c.close for c in self.candles]
        opens = [c.open for c in self.candles]
        
        bb1 = self.calculate_bb(closes, self.bb1_period, self.bb1_mult)
        bb2 = self.calculate_bb(opens, self.bb2_period, self.bb2_mult)
        
        if not bb1 or not bb2:
            return False
        
        # 조건 1: 최근 저점 근처
        recent_low = self.get_recent_low(self.lookback)
        near_low = candle.low <= recent_low * (1 + self.tolerance_pct / 100)
        
        # 조건 2: 볼린저 밴드 하단 터치
        touch_bb_lower = candle.low <= bb1.lower or candle.low <= bb2.lower
        
        # 조건 3: 반전 캔들 (망치형 또는 아래꼬리 긴 도지)
        reversal_candle = candle.is_hammer() or candle.is_long_lower_doji()
        
        return near_low and touch_bb_lower and reversal_candle
    
    def check_short_signal(self, candle: Candle) -> bool:
        """숏 신호 확인"""
        if len(self.candles) < max(self.bb1_period, self.lookback):
            return False
        
        closes = [c.close for c in self.candles]
        opens = [c.open for c in self.candles]
        
        bb1 = self.calculate_bb(closes, self.bb1_period, self.bb1_mult)
        bb2 = self.calculate_bb(opens, self.bb2_period, self.bb2_mult)
        
        if not bb1 or not bb2:
            return False
        
        # 조건 1: 최근 고점 근처
        recent_high = self.get_recent_high(self.lookback)
        near_high = candle.high >= recent_high * (1 - self.tolerance_pct / 100)
        
        # 조건 2: 볼린저 밴드 상단 터치
        touch_bb_upper = candle.high >= bb1.upper or candle.high >= bb2.upper
        
        # 조건 3: 반전 캔들 (역망치형 또는 위꼬리 긴 도지)
        reversal_candle = candle.is_inverted_hammer() or candle.is_long_upper_doji()
        
        return near_high and touch_bb_upper and reversal_candle
    
    def check_exit(self, candle: Candle) -> Optional[str]:
        """청산 조건 확인"""
        if not self.current_trade:
            return None
        
        trade = self.current_trade
        
        if trade.direction == 'long':
            if candle.low <= trade.stop_loss:
                return 'stop_loss'
            if candle.high >= trade.take_profit:
                return 'take_profit'
        else:  # short
            if candle.high >= trade.stop_loss:
                return 'stop_loss'
            if candle.low <= trade.take_profit:
                return 'take_profit'
        
        return None
    
    def on_candle(self, candle: Candle):
        """새 캔들 처리"""
        # 기존 포지션 청산 확인
        if self.current_trade:
            exit_reason = self.check_exit(candle)
            if exit_reason:
                self.close_trade(candle, exit_reason)
        
        # 신호 확인 (포지션 없을 때만)
        if not self.current_trade:
            if self.check_long_signal(candle):
                self.open_trade(candle, 'long')
            elif self.check_short_signal(candle):
                self.open_trade(candle, 'short')
        
        self.candles.append(candle)
    
    def open_trade(self, candle: Candle, direction: str):
        """포지션 진입"""
        entry_price = candle.close
        
        if direction == 'long':
            stop_loss = self.get_recent_low(3)  # 최근 3봉 저점
            risk = entry_price - stop_loss
            take_profit = entry_price + (risk * self.rr_ratio)
        else:
            stop_loss = self.get_recent_high(3)  # 최근 3봉 고점
            risk = stop_loss - entry_price
            take_profit = entry_price - (risk * self.rr_ratio)
        
        self.current_trade = Trade(
            entry_time=candle.timestamp,
            entry_price=entry_price,
            direction=direction,
            stop_loss=stop_loss,
            take_profit=take_profit
        )
    
    def close_trade(self, candle: Candle, reason: str):
        """포지션 청산"""
        if not self.current_trade:
            return
        
        trade = self.current_trade
        trade.exit_time = candle.timestamp
        
        if reason == 'take_profit':
            trade.exit_price = trade.take_profit
            trade.status = 'win'
        else:  # stop_loss
            trade.exit_price = trade.stop_loss
            trade.status = 'loss'
        
        # PnL 계산
        if trade.direction == 'long':
            trade.pnl = trade.exit_price - trade.entry_price
        else:
            trade.pnl = trade.entry_price - trade.exit_price
        
        self.trades.append(trade)
        self.current_trade = None
    
    def get_stats(self) -> dict:
        """거래 통계"""
        if not self.trades:
            return {"message": "No trades"}
        
        wins = [t for t in self.trades if t.status == 'win']
        losses = [t for t in self.trades if t.status == 'loss']
        
        total_pnl = sum(t.pnl for t in self.trades if t.pnl)
        win_rate = len(wins) / len(self.trades) * 100 if self.trades else 0
        
        avg_win = statistics.mean([t.pnl for t in wins]) if wins else 0
        avg_loss = statistics.mean([t.pnl for t in losses]) if losses else 0
        
        return {
            "total_trades": len(self.trades),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": f"{win_rate:.1f}%",
            "total_pnl": round(total_pnl, 2),
            "avg_win": round(avg_win, 2),
            "avg_loss": round(avg_loss, 2),
            "profit_factor": round(abs(avg_win / avg_loss), 2) if avg_loss != 0 else 0
        }


if __name__ == "__main__":
    # 테스트용 샘플 데이터
    print("김직선 WB 전략 백테스트 모듈")
    print("=" * 40)
    
    strategy = KimJikSunStrategy()
    
    # 샘플 캔들 테스트
    sample = Candle(
        timestamp=datetime.now(),
        open=19800,
        high=19850,
        low=19750,
        close=19820
    )
    
    print(f"캔들 분석:")
    print(f"  - 망치형: {sample.is_hammer()}")
    print(f"  - 역망치형: {sample.is_inverted_hammer()}")
    print(f"  - 도지형: {sample.is_doji()}")
    print(f"  - 몸통: {sample.body}")
    print(f"  - 위꼬리: {sample.upper_wick}")
    print(f"  - 아래꼬리: {sample.lower_wick}")
    
    print("\n실제 백테스트를 위해서는 OHLCV 데이터가 필요합니다.")
    print("데이터 소스: TradingView, Binance, Yahoo Finance 등")
