"""
김직선 더캔이지추격깨 전략 감지기

7가지 체크 항목:
- 더: 더블비 볼린저 터치
- 캔: 캔들 패턴 (망치형/역망치형)
- 이: 이동평균선 터치
- 지: 지지/저항 근처
- 추: 추세 존재
- 격: 이격도 3% 이상
- 깨: 고점/저점 돌파
"""

import numpy as np
import pandas as pd
from dataclasses import dataclass
from typing import List, Dict, Optional, Tuple
from enum import Enum

import sys
sys.path.append('..')
from analysis.volume_profile import VolumeProfileAnalyzer


class Signal(Enum):
    NONE = "none"
    LONG = "long"
    SHORT = "short"


@dataclass
class CheckResult:
    """체크 결과"""
    name: str
    passed: bool
    direction: Optional[str] = None  # 'long', 'short', or None
    value: Optional[float] = None
    description: str = ""


@dataclass
class StrategySignal:
    """전략 시그널"""
    signal: Signal
    checks: List[CheckResult]
    score: int  # 통과한 체크 수
    timestamp: pd.Timestamp
    price: float
    
    def __str__(self):
        checks_str = " ".join([
            f"▲{c.name}" if c.passed else f"▽{c.name}"
            for c in self.checks
        ])
        return f"{checks_str} ({self.score}/7) → {self.signal.value.upper()}"


class KimJikseonDetector:
    """
    김직선 더캔이지추격깨 전략 감지기
    """
    
    def __init__(
        self,
        bb1_period: int = 20,
        bb1_std: float = 2.0,
        bb2_period: int = 4,
        bb2_std: float = 4.0,
        ma_short: int = 20,
        ma_long: int = 120,
        sr_lookback: int = 50,
        disparity_threshold: float = 3.0,
        ma_tolerance: float = 0.003,  # 0.3%
        min_checks: int = 4
    ):
        """
        Args:
            bb1_period: BB1 기간 (종가)
            bb1_std: BB1 표준편차 배수
            bb2_period: BB2 기간 (시가, WB)
            bb2_std: BB2 표준편차 배수
            ma_short: 단기 이평선
            ma_long: 장기 이평선
            sr_lookback: 지지/저항 탐색 기간
            disparity_threshold: 이격도 임계값 (%)
            ma_tolerance: 이평선 터치 허용 오차
            min_checks: 시그널 발생 최소 체크 수
        """
        self.bb1_period = bb1_period
        self.bb1_std = bb1_std
        self.bb2_period = bb2_period
        self.bb2_std = bb2_std
        self.ma_short = ma_short
        self.ma_long = ma_long
        self.sr_lookback = sr_lookback
        self.disparity_threshold = disparity_threshold
        self.ma_tolerance = ma_tolerance
        self.min_checks = min_checks
        
        self.vp_analyzer = VolumeProfileAnalyzer(bins=30)
    
    def _calculate_bollinger(
        self, 
        series: pd.Series, 
        period: int, 
        std_mult: float
    ) -> Tuple[pd.Series, pd.Series, pd.Series]:
        """볼린저 밴드 계산"""
        basis = series.rolling(period).mean()
        std = series.rolling(period).std()
        upper = basis + std_mult * std
        lower = basis - std_mult * std
        return basis, upper, lower
    
    def check_double_bollinger(self, df: pd.DataFrame) -> CheckResult:
        """
        더: 더블비 볼린저 터치
        BB1 (20-2, 종가) + BB2 (4-4, 시가) 동시 터치
        """
        # BB1: 종가 기준
        _, bb1_upper, bb1_lower = self._calculate_bollinger(
            df['close'], self.bb1_period, self.bb1_std
        )
        
        # BB2: 시가 기준 (WB)
        _, bb2_upper, bb2_lower = self._calculate_bollinger(
            df['open'], self.bb2_period, self.bb2_std
        )
        
        last = df.iloc[-1]
        bb1_u, bb1_l = bb1_upper.iloc[-1], bb1_lower.iloc[-1]
        bb2_u, bb2_l = bb2_upper.iloc[-1], bb2_lower.iloc[-1]
        
        # 하단 터치 (롱 신호)
        touch_lower = last['low'] <= bb1_l and last['low'] <= bb2_l
        # 상단 터치 (숏 신호)
        touch_upper = last['high'] >= bb1_u and last['high'] >= bb2_u
        
        if touch_lower:
            return CheckResult("더", True, "long", bb1_l, "더블비 하단 터치")
        elif touch_upper:
            return CheckResult("더", True, "short", bb1_u, "더블비 상단 터치")
        else:
            return CheckResult("더", False, description="더블비 터치 없음")
    
    def check_candle_pattern(self, df: pd.DataFrame) -> CheckResult:
        """
        캔: 캔들 패턴 (망치형/역망치형)
        """
        last = df.iloc[-1]
        body = abs(last['close'] - last['open'])
        upper_wick = last['high'] - max(last['open'], last['close'])
        lower_wick = min(last['open'], last['close']) - last['low']
        
        # 망치형: 아래꼬리 > 2 * 몸통, 위꼬리 < 몸통
        is_hammer = lower_wick > 2 * body and upper_wick < body and body > 0
        
        # 역망치형: 위꼬리 > 2 * 몸통, 아래꼬리 < 몸통
        is_inv_hammer = upper_wick > 2 * body and lower_wick < body and body > 0
        
        if is_hammer:
            return CheckResult("캔", True, "long", lower_wick/body if body > 0 else 0, "망치형")
        elif is_inv_hammer:
            return CheckResult("캔", True, "short", upper_wick/body if body > 0 else 0, "역망치형")
        else:
            return CheckResult("캔", False, description="패턴 없음")
    
    def check_ma_touch(self, df: pd.DataFrame) -> CheckResult:
        """
        이: 이동평균선 터치
        """
        ma_short = df['close'].rolling(self.ma_short).mean()
        ma_long = df['close'].rolling(self.ma_long).mean()
        
        last_close = df['close'].iloc[-1]
        ma_s = ma_short.iloc[-1]
        ma_l = ma_long.iloc[-1]
        
        # 이평선 근처 체크
        near_short = abs(last_close - ma_s) / ma_s < self.ma_tolerance
        near_long = abs(last_close - ma_l) / ma_l < self.ma_tolerance
        
        if near_short or near_long:
            # 이평선 위에서 터치 = 지지 = 롱, 아래서 터치 = 저항 = 숏
            direction = "long" if last_close >= (ma_s if near_short else ma_l) else "short"
            touched_ma = self.ma_short if near_short else self.ma_long
            return CheckResult("이", True, direction, touched_ma, f"MA{touched_ma} 터치")
        else:
            return CheckResult("이", False, description="이평선 터치 없음")
    
    def check_support_resistance(self, df: pd.DataFrame) -> CheckResult:
        """
        지: 지지/저항 근처 (볼륨 프로파일 + 50% 되돌림)
        """
        try:
            analysis = self.vp_analyzer.analyze(df)
            
            current = df['close'].iloc[-1]
            fib_50 = analysis['50_percent']
            poc = analysis['poc']['price']
            
            tolerance = current * self.ma_tolerance
            
            # 50% 되돌림 근처
            near_fib = abs(current - fib_50) < tolerance
            # POC (최대 볼륨) 근처
            near_poc = abs(current - poc) < tolerance
            
            # 가까운 지지/저항
            nearby = analysis.get('nearby_levels', [])
            near_sr = len(nearby) > 0
            
            if near_fib or near_poc or near_sr:
                # 지지 근처면 롱, 저항 근처면 숏
                if nearby:
                    direction = "long" if nearby[0]['type'] == 'support' else "short"
                else:
                    direction = "long" if current <= fib_50 else "short"
                
                return CheckResult("지", True, direction, fib_50, "지지/저항 근처")
            else:
                return CheckResult("지", False, description="지지/저항 없음")
        except Exception as e:
            return CheckResult("지", False, description=f"분석 실패: {e}")
    
    def check_trend(self, df: pd.DataFrame) -> CheckResult:
        """
        추: 추세 존재
        """
        ma = df['close'].rolling(self.ma_short).mean()
        
        current_ma = ma.iloc[-1]
        prev_ma = ma.iloc[-10] if len(ma) > 10 else ma.iloc[0]
        current_price = df['close'].iloc[-1]
        
        # 상승 추세: MA 상승 + 가격 > MA
        trend_up = current_ma > prev_ma and current_price > current_ma
        # 하락 추세: MA 하락 + 가격 < MA
        trend_down = current_ma < prev_ma and current_price < current_ma
        
        if trend_up:
            return CheckResult("추", True, "long", current_ma, "상승 추세")
        elif trend_down:
            return CheckResult("추", True, "short", current_ma, "하락 추세")
        else:
            return CheckResult("추", False, description="추세 없음")
    
    def check_disparity(self, df: pd.DataFrame) -> CheckResult:
        """
        격: 이격도 3% 이상
        """
        ma = df['close'].rolling(self.ma_short).mean()
        current = df['close'].iloc[-1]
        current_ma = ma.iloc[-1]
        
        disparity = ((current - current_ma) / current_ma) * 100
        
        if abs(disparity) >= self.disparity_threshold:
            # 과매수(+) = 숏, 과매도(-) = 롱
            direction = "short" if disparity > 0 else "long"
            return CheckResult("격", True, direction, disparity, f"이격도 {disparity:.1f}%")
        else:
            return CheckResult("격", False, value=disparity, description=f"이격도 {disparity:.1f}%")
    
    def check_breakout(self, df: pd.DataFrame) -> CheckResult:
        """
        깨: 고점/저점 돌파
        """
        lookback = 20
        
        recent = df.tail(lookback + 1)
        current = df.iloc[-1]
        
        highest = recent['high'].iloc[:-1].max()
        lowest = recent['low'].iloc[:-1].min()
        
        break_high = current['high'] >= highest
        break_low = current['low'] <= lowest
        
        if break_high:
            return CheckResult("깨", True, "long", highest, "고점 돌파")
        elif break_low:
            return CheckResult("깨", True, "short", lowest, "저점 돌파")
        else:
            return CheckResult("깨", False, description="돌파 없음")
    
    def analyze(self, df: pd.DataFrame) -> StrategySignal:
        """
        전체 분석 실행
        
        Args:
            df: OHLCV 데이터프레임
            
        Returns:
            StrategySignal
        """
        checks = [
            self.check_double_bollinger(df),
            self.check_candle_pattern(df),
            self.check_ma_touch(df),
            self.check_support_resistance(df),
            self.check_trend(df),
            self.check_disparity(df),
            self.check_breakout(df),
        ]
        
        # 점수 계산
        score = sum(1 for c in checks if c.passed)
        
        # 방향 결정
        long_votes = sum(1 for c in checks if c.passed and c.direction == "long")
        short_votes = sum(1 for c in checks if c.passed and c.direction == "short")
        
        # 시그널 결정
        signal = Signal.NONE
        if score >= self.min_checks:
            # 추세 체크 결과에 따라 방향 결정
            trend_check = next((c for c in checks if c.name == "추"), None)
            if trend_check and trend_check.passed:
                if trend_check.direction == "long" and long_votes >= short_votes:
                    signal = Signal.LONG
                elif trend_check.direction == "short" and short_votes >= long_votes:
                    signal = Signal.SHORT
        
        return StrategySignal(
            signal=signal,
            checks=checks,
            score=score,
            timestamp=df.index[-1] if isinstance(df.index, pd.DatetimeIndex) else pd.Timestamp.now(),
            price=df['close'].iloc[-1]
        )
    
    def get_check_summary(self, signal: StrategySignal) -> str:
        """체크 요약 문자열"""
        lines = [str(signal), ""]
        
        for check in signal.checks:
            status = "✓" if check.passed else "✗"
            direction = f" ({check.direction})" if check.direction else ""
            lines.append(f"  {status} {check.name}: {check.description}{direction}")
        
        return "\n".join(lines)


def test():
    """테스트"""
    print("=== 김직선 더캔이지추격깨 감지기 테스트 ===\n")
    
    # 샘플 데이터 생성
    np.random.seed(42)
    n = 200
    
    # 상승 추세 데이터
    trend = np.linspace(0, 20, n)
    noise = np.random.randn(n) * 2
    prices = 100 + trend + noise
    
    df = pd.DataFrame({
        'open': prices + np.random.randn(n) * 0.5,
        'high': prices + np.abs(np.random.randn(n) * 1.5),
        'low': prices - np.abs(np.random.randn(n) * 1.5),
        'close': prices + np.random.randn(n) * 0.5,
        'volume': np.random.randint(1000, 10000, n)
    }, index=pd.date_range('2024-01-01', periods=n, freq='5min'))
    
    # 감지기 생성
    detector = KimJikseonDetector(min_checks=3)
    
    # 분석
    signal = detector.analyze(df)
    
    print(detector.get_check_summary(signal))
    print(f"\n현재가: {signal.price:.2f}")
    print(f"시그널: {signal.signal.value.upper()}")


if __name__ == "__main__":
    test()
