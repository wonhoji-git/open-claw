"""
김직선 더캔이지추격깨 전략 감지기

7가지 체크:
- 더: 더블비 볼린저 터치
- 캔: 캔들 패턴
- 이: 이동평균선 터치
- 지: 지지/저항 근처
- 추: 추세 존재
- 격: 이격도 3% 이상
- 깨: 고점/저점 돌파
"""

import numpy as np
import pandas as pd
from dataclasses import dataclass
from typing import List, Optional, Tuple
from enum import Enum

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from analysis.volume_profile import VolumeProfileAnalyzer


class Signal(Enum):
    NONE = "none"
    LONG = "long"
    SHORT = "short"


@dataclass
class CheckResult:
    name: str
    passed: bool
    direction: Optional[str] = None
    value: Optional[float] = None
    description: str = ""
    strength: str = "normal"  # "strong" = 강력, "normal" = 일반


@dataclass
class StrategySignal:
    signal: Signal
    checks: List[CheckResult]
    score: int
    timestamp: pd.Timestamp
    price: float
    is_strong: bool = False  # 더블비 강력 시그널 여부
    
    def __str__(self):
        checks_str = " ".join([
            f"▲{c.name}" if c.passed else f"▽{c.name}"
            for c in self.checks
        ])
        strength = "★" if self.is_strong else ""
        return f"{checks_str} ({self.score}/7) → {self.signal.value.upper()}{strength}"


class KimJikseonDetector:
    def __init__(
        self,
        bb1_period: int = 20,
        bb1_std: float = 2.0,
        bb2_period: int = 4,   # 김직선 핵심 설정
        bb2_std: float = 4.0,
        ma_short: int = 20,
        ma_long: int = 120,
        disparity_threshold: float = 3.0,
        ma_tolerance: float = 0.003,
        min_checks: int = 3
    ):
        self.bb1_period = bb1_period
        self.bb1_std = bb1_std
        self.bb2_period = bb2_period
        self.bb2_std = bb2_std
        self.ma_short = ma_short
        self.ma_long = ma_long
        self.disparity_threshold = disparity_threshold
        self.ma_tolerance = ma_tolerance
        self.min_checks = min_checks
        self.vp_analyzer = VolumeProfileAnalyzer(bins=30)
    
    def _calculate_bollinger(self, series: pd.Series, period: int, std_mult: float) -> Tuple[pd.Series, pd.Series, pd.Series]:
        basis = series.rolling(period).mean()
        std = series.rolling(period).std()
        upper = basis + std_mult * std
        lower = basis - std_mult * std
        return basis, upper, lower
    
    def check_double_bollinger(self, df: pd.DataFrame) -> CheckResult:
        """
        김직선 더블비 전략:
        - BB1: period=20, std=2 (close 기준) - 표준 볼린저
        - BB2: period=4, std=4 (open 기준) - 더블비
        - 둘 다 터치 = 강력한 시그널
        - 하나만 터치 = 일반 시그널
        """
        _, bb1_upper, bb1_lower = self._calculate_bollinger(df['close'], self.bb1_period, self.bb1_std)
        _, bb2_upper, bb2_lower = self._calculate_bollinger(df['open'], self.bb2_period, self.bb2_std)
        
        last = df.iloc[-1]
        bb1_u, bb1_l = bb1_upper.iloc[-1], bb1_lower.iloc[-1]
        bb2_u, bb2_l = bb2_upper.iloc[-1], bb2_lower.iloc[-1]
        
        # 각 BB 터치 여부
        bb1_touch_lower = last['low'] <= bb1_l
        bb1_touch_upper = last['high'] >= bb1_u
        bb2_touch_lower = last['low'] <= bb2_l
        bb2_touch_upper = last['high'] >= bb2_u
        
        # 더블비 (둘 다 터치) = 강력
        double_lower = bb1_touch_lower and bb2_touch_lower
        double_upper = bb1_touch_upper and bb2_touch_upper
        
        # 단일 터치 = 일반
        single_lower = bb1_touch_lower or bb2_touch_lower
        single_upper = bb1_touch_upper or bb2_touch_upper
        
        if double_lower:
            return CheckResult("더", True, "long", bb1_l, "더블비 하단 (강력)", strength="strong")
        elif double_upper:
            return CheckResult("더", True, "short", bb1_u, "더블비 상단 (강력)", strength="strong")
        elif single_lower:
            return CheckResult("더", True, "long", bb1_l, "BB 하단 터치", strength="normal")
        elif single_upper:
            return CheckResult("더", True, "short", bb1_u, "BB 상단 터치", strength="normal")
        return CheckResult("더", False, description="BB 터치 없음")
    
    def check_candle_pattern(self, df: pd.DataFrame) -> CheckResult:
        last = df.iloc[-1]
        body = abs(last['close'] - last['open'])
        upper_wick = last['high'] - max(last['open'], last['close'])
        lower_wick = min(last['open'], last['close']) - last['low']
        
        is_hammer = lower_wick > 2 * body and upper_wick < body and body > 0
        is_inv_hammer = upper_wick > 2 * body and lower_wick < body and body > 0
        
        if is_hammer:
            return CheckResult("캔", True, "long", lower_wick/body if body > 0 else 0, "망치형")
        elif is_inv_hammer:
            return CheckResult("캔", True, "short", upper_wick/body if body > 0 else 0, "역망치형")
        return CheckResult("캔", False, description="패턴 없음")
    
    def check_ma_touch(self, df: pd.DataFrame) -> CheckResult:
        ma_short = df['close'].rolling(self.ma_short).mean()
        ma_long = df['close'].rolling(self.ma_long).mean()
        
        last_close = df['close'].iloc[-1]
        ma_s = ma_short.iloc[-1]
        ma_l = ma_long.iloc[-1]
        
        near_short = abs(last_close - ma_s) / ma_s < self.ma_tolerance
        near_long = abs(last_close - ma_l) / ma_l < self.ma_tolerance
        
        if near_short or near_long:
            direction = "long" if last_close >= (ma_s if near_short else ma_l) else "short"
            touched_ma = self.ma_short if near_short else self.ma_long
            return CheckResult("이", True, direction, touched_ma, f"MA{touched_ma} 터치")
        return CheckResult("이", False, description="이평선 터치 없음")
    
    def check_support_resistance(self, df: pd.DataFrame) -> CheckResult:
        try:
            analysis = self.vp_analyzer.analyze(df)
            current = df['close'].iloc[-1]
            fib_50 = analysis['50_percent']
            poc = analysis['poc']['price']
            tolerance = current * self.ma_tolerance
            
            near_fib = abs(current - fib_50) < tolerance
            near_poc = abs(current - poc) < tolerance
            
            if near_fib or near_poc:
                direction = "long" if current <= fib_50 else "short"
                return CheckResult("지", True, direction, fib_50, "지지/저항 근처")
            return CheckResult("지", False, description="지지/저항 없음")
        except:
            return CheckResult("지", False, description="분석 실패")
    
    def check_trend(self, df: pd.DataFrame) -> CheckResult:
        ma = df['close'].rolling(self.ma_short).mean()
        current_ma = ma.iloc[-1]
        prev_ma = ma.iloc[-10] if len(ma) > 10 else ma.iloc[0]
        current_price = df['close'].iloc[-1]
        
        trend_up = current_ma > prev_ma and current_price > current_ma
        trend_down = current_ma < prev_ma and current_price < current_ma
        
        if trend_up:
            return CheckResult("추", True, "long", current_ma, "상승 추세")
        elif trend_down:
            return CheckResult("추", True, "short", current_ma, "하락 추세")
        return CheckResult("추", False, description="추세 없음")
    
    def check_disparity(self, df: pd.DataFrame) -> CheckResult:
        ma = df['close'].rolling(self.ma_short).mean()
        current = df['close'].iloc[-1]
        current_ma = ma.iloc[-1]
        disparity = ((current - current_ma) / current_ma) * 100
        
        if abs(disparity) >= self.disparity_threshold:
            direction = "short" if disparity > 0 else "long"
            return CheckResult("격", True, direction, disparity, f"이격도 {disparity:.1f}%")
        return CheckResult("격", False, value=disparity, description=f"이격도 {disparity:.1f}%")
    
    def check_breakout(self, df: pd.DataFrame) -> CheckResult:
        lookback = 20
        recent = df.tail(lookback + 1)
        current = df.iloc[-1]
        
        highest = recent['high'].iloc[:-1].max()
        lowest = recent['low'].iloc[:-1].min()
        
        if current['high'] >= highest:
            return CheckResult("깨", True, "long", highest, "고점 돌파")
        elif current['low'] <= lowest:
            return CheckResult("깨", True, "short", lowest, "저점 돌파")
        return CheckResult("깨", False, description="돌파 없음")
    
    def analyze(self, df: pd.DataFrame) -> StrategySignal:
        # 사용할 체크: 더(1), 캔(2), 격(6), 깨(7)
        # 제외: 이(3), 지(4), 추(5)
        checks = [
            self.check_double_bollinger(df),  # 더 (1)
            self.check_candle_pattern(df),     # 캔 (2)
            self.check_disparity(df),          # 격 (6)
            self.check_breakout(df),           # 깨 (7)
        ]
        
        score = sum(1 for c in checks if c.passed)
        long_votes = sum(1 for c in checks if c.passed and c.direction == "long")
        short_votes = sum(1 for c in checks if c.passed and c.direction == "short")
        
        signal = Signal.NONE
        
        # 3개 이상 + 방향 일치 (추세 필수 제거)
        if score >= self.min_checks:
            if long_votes > short_votes:
                signal = Signal.LONG
            elif short_votes > long_votes:
                signal = Signal.SHORT
        
        # 더블비 강력 시그널 체크
        double_bb_check = next((c for c in checks if c.name == "더"), None)
        is_strong = double_bb_check and double_bb_check.strength == "strong"
        
        return StrategySignal(
            signal=signal,
            checks=checks,
            score=score,
            timestamp=pd.Timestamp.now(),
            price=df['close'].iloc[-1],
            is_strong=is_strong
        )
    
    def get_summary(self, signal: StrategySignal) -> str:
        lines = [str(signal), ""]
        for check in signal.checks:
            status = "✓" if check.passed else "✗"
            direction = f" ({check.direction})" if check.direction else ""
            lines.append(f"  {status} {check.name}: {check.description}{direction}")
        return "\n".join(lines)
