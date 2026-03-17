"""
볼륨 프로파일 분석 모듈
- 매물대 자동 감지
- 지지/저항 레벨 계산
- 50% 되돌림 레벨
"""

import numpy as np
import pandas as pd
from typing import List, Dict, Tuple
from dataclasses import dataclass


@dataclass
class SupportResistance:
    """지지/저항 레벨"""
    price: float
    volume: float
    touches: int
    type: str  # 'support' or 'resistance'
    strength: float  # 0-1


class VolumeProfileAnalyzer:
    """볼륨 프로파일 분석기"""
    
    def __init__(self, bins: int = 50, touch_tolerance: float = 0.003):
        """
        Args:
            bins: 가격 구간 수
            touch_tolerance: 터치 판정 허용 오차 (0.3%)
        """
        self.bins = bins
        self.touch_tolerance = touch_tolerance
    
    def calculate_volume_profile(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        볼륨 프로파일 계산
        
        Args:
            df: OHLCV 데이터프레임 (columns: open, high, low, close, volume)
        
        Returns:
            가격대별 볼륨 프로파일
        """
        price_min = df['low'].min()
        price_max = df['high'].max()
        price_range = np.linspace(price_min, price_max, self.bins + 1)
        
        profile = []
        for i in range(len(price_range) - 1):
            low_price = price_range[i]
            high_price = price_range[i + 1]
            mid_price = (low_price + high_price) / 2
            
            # 해당 가격대를 지나간 캔들의 볼륨 합계
            mask = (df['low'] <= high_price) & (df['high'] >= low_price)
            total_volume = df.loc[mask, 'volume'].sum()
            candle_count = mask.sum()
            
            profile.append({
                'price_low': low_price,
                'price_high': high_price,
                'price_mid': mid_price,
                'volume': total_volume,
                'candle_count': candle_count
            })
        
        return pd.DataFrame(profile)
    
    def find_high_volume_nodes(self, profile: pd.DataFrame, top_n: int = 5) -> List[Dict]:
        """
        고볼륨 노드 (HVN) 찾기 - 매물대
        
        Args:
            profile: 볼륨 프로파일
            top_n: 상위 N개
        
        Returns:
            고볼륨 가격대 리스트
        """
        sorted_profile = profile.sort_values('volume', ascending=False)
        hvn = sorted_profile.head(top_n)
        
        return hvn.to_dict('records')
    
    def find_low_volume_nodes(self, profile: pd.DataFrame, bottom_n: int = 5) -> List[Dict]:
        """
        저볼륨 노드 (LVN) 찾기 - 빠르게 돌파되는 구간
        
        Args:
            profile: 볼륨 프로파일
            bottom_n: 하위 N개
        
        Returns:
            저볼륨 가격대 리스트
        """
        # 볼륨이 0인 구간 제외
        non_zero = profile[profile['volume'] > 0]
        sorted_profile = non_zero.sort_values('volume', ascending=True)
        lvn = sorted_profile.head(bottom_n)
        
        return lvn.to_dict('records')
    
    def find_poc(self, profile: pd.DataFrame) -> Dict:
        """
        POC (Point of Control) - 최대 볼륨 가격대
        
        Returns:
            POC 정보
        """
        poc_idx = profile['volume'].idxmax()
        poc = profile.loc[poc_idx]
        
        return {
            'price': poc['price_mid'],
            'volume': poc['volume'],
            'price_low': poc['price_low'],
            'price_high': poc['price_high']
        }
    
    def find_value_area(self, profile: pd.DataFrame, percentage: float = 0.7) -> Dict:
        """
        Value Area (VA) - 전체 볼륨의 70%가 집중된 가격대
        
        Args:
            percentage: 볼륨 비율 (기본 70%)
        
        Returns:
            VAH, VAL, POC
        """
        total_volume = profile['volume'].sum()
        target_volume = total_volume * percentage
        
        # POC에서 시작해서 위아래로 확장
        poc_idx = profile['volume'].idxmax()
        included = {poc_idx}
        current_volume = profile.loc[poc_idx, 'volume']
        
        while current_volume < target_volume:
            # 위아래 후보 확인
            candidates = []
            
            min_idx = min(included)
            max_idx = max(included)
            
            if min_idx > 0:
                candidates.append((min_idx - 1, profile.loc[min_idx - 1, 'volume']))
            if max_idx < len(profile) - 1:
                candidates.append((max_idx + 1, profile.loc[max_idx + 1, 'volume']))
            
            if not candidates:
                break
            
            # 볼륨이 큰 쪽 추가
            best = max(candidates, key=lambda x: x[1])
            included.add(best[0])
            current_volume += best[1]
        
        included_rows = profile.loc[list(included)]
        
        return {
            'vah': included_rows['price_high'].max(),  # Value Area High
            'val': included_rows['price_low'].min(),   # Value Area Low
            'poc': profile.loc[poc_idx, 'price_mid'],
            'volume_percentage': current_volume / total_volume
        }
    
    def count_touches(self, df: pd.DataFrame, price: float) -> int:
        """
        특정 가격대 터치 횟수 계산
        
        Args:
            df: OHLCV 데이터
            price: 확인할 가격
        
        Returns:
            터치 횟수
        """
        tolerance = price * self.touch_tolerance
        touches = ((df['low'] <= price + tolerance) & (df['high'] >= price - tolerance)).sum()
        return int(touches)
    
    def find_support_resistance(self, df: pd.DataFrame, min_touches: int = 3) -> List[SupportResistance]:
        """
        지지/저항 레벨 찾기
        
        Args:
            df: OHLCV 데이터
            min_touches: 최소 터치 횟수
        
        Returns:
            지지/저항 레벨 리스트
        """
        # 볼륨 프로파일 계산
        profile = self.calculate_volume_profile(df)
        
        # 고볼륨 노드 찾기
        hvn = self.find_high_volume_nodes(profile, top_n=10)
        
        levels = []
        current_price = df['close'].iloc[-1]
        
        for node in hvn:
            price = node['price_mid']
            touches = self.count_touches(df, price)
            
            if touches >= min_touches:
                # 현재가 기준 지지/저항 구분
                level_type = 'support' if price < current_price else 'resistance'
                
                # 강도 계산 (볼륨 + 터치 횟수)
                max_volume = profile['volume'].max()
                strength = (node['volume'] / max_volume) * 0.5 + min(touches / 10, 0.5)
                
                levels.append(SupportResistance(
                    price=price,
                    volume=node['volume'],
                    touches=touches,
                    type=level_type,
                    strength=strength
                ))
        
        # 강도순 정렬
        levels.sort(key=lambda x: x.strength, reverse=True)
        
        return levels
    
    def calculate_fib_levels(self, df: pd.DataFrame, lookback: int = 100) -> Dict[str, float]:
        """
        피보나치 되돌림 레벨 계산
        
        Args:
            df: OHLCV 데이터
            lookback: 탐색 기간
        
        Returns:
            피보나치 레벨들
        """
        recent = df.tail(lookback)
        high = recent['high'].max()
        low = recent['low'].min()
        diff = high - low
        
        return {
            '0%': high,
            '23.6%': high - diff * 0.236,
            '38.2%': high - diff * 0.382,
            '50%': high - diff * 0.5,
            '61.8%': high - diff * 0.618,
            '78.6%': high - diff * 0.786,
            '100%': low
        }
    
    def analyze(self, df: pd.DataFrame) -> Dict:
        """
        종합 분석
        
        Args:
            df: OHLCV 데이터
        
        Returns:
            분석 결과
        """
        profile = self.calculate_volume_profile(df)
        poc = self.find_poc(profile)
        value_area = self.find_value_area(profile)
        hvn = self.find_high_volume_nodes(profile, top_n=5)
        lvn = self.find_low_volume_nodes(profile, bottom_n=3)
        sr_levels = self.find_support_resistance(df)
        fib_levels = self.calculate_fib_levels(df)
        
        current_price = df['close'].iloc[-1]
        
        # 현재가 근처 주요 레벨
        nearby_levels = []
        for level in sr_levels:
            distance = abs(level.price - current_price) / current_price
            if distance < 0.02:  # 2% 이내
                nearby_levels.append({
                    'price': level.price,
                    'type': level.type,
                    'strength': level.strength,
                    'distance': distance
                })
        
        return {
            'current_price': current_price,
            'poc': poc,
            'value_area': value_area,
            'hvn': hvn,
            'lvn': lvn,
            'support_resistance': [
                {'price': l.price, 'type': l.type, 'touches': l.touches, 'strength': l.strength}
                for l in sr_levels[:10]
            ],
            'fib_levels': fib_levels,
            'nearby_levels': nearby_levels,
            '50_percent': fib_levels['50%']
        }


def test():
    """테스트"""
    # 샘플 데이터 생성
    np.random.seed(42)
    n = 500
    
    prices = 100 + np.cumsum(np.random.randn(n) * 0.5)
    
    df = pd.DataFrame({
        'open': prices + np.random.randn(n) * 0.2,
        'high': prices + np.abs(np.random.randn(n) * 0.5),
        'low': prices - np.abs(np.random.randn(n) * 0.5),
        'close': prices + np.random.randn(n) * 0.2,
        'volume': np.random.randint(1000, 10000, n)
    })
    
    analyzer = VolumeProfileAnalyzer(bins=30)
    result = analyzer.analyze(df)
    
    print("=== 볼륨 프로파일 분석 결과 ===")
    print(f"현재가: {result['current_price']:.2f}")
    print(f"POC: {result['poc']['price']:.2f}")
    print(f"Value Area: {result['value_area']['val']:.2f} ~ {result['value_area']['vah']:.2f}")
    print(f"50% 레벨: {result['50_percent']:.2f}")
    
    print("\n주요 지지/저항:")
    for sr in result['support_resistance'][:5]:
        print(f"  {sr['type']}: {sr['price']:.2f} (터치 {sr['touches']}회, 강도 {sr['strength']:.2f})")
    
    print("\n피보나치 레벨:")
    for name, price in result['fib_levels'].items():
        print(f"  {name}: {price:.2f}")


if __name__ == "__main__":
    test()
