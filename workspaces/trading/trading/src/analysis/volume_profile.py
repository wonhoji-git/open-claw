"""
볼륨 프로파일 분석 모듈
"""

import numpy as np
import pandas as pd
from typing import List, Dict
from dataclasses import dataclass


@dataclass
class SupportResistance:
    price: float
    volume: float
    touches: int
    type: str
    strength: float


class VolumeProfileAnalyzer:
    def __init__(self, bins: int = 50, touch_tolerance: float = 0.003):
        self.bins = bins
        self.touch_tolerance = touch_tolerance
    
    def calculate_volume_profile(self, df: pd.DataFrame) -> pd.DataFrame:
        price_min = df['low'].min()
        price_max = df['high'].max()
        price_range = np.linspace(price_min, price_max, self.bins + 1)
        
        profile = []
        for i in range(len(price_range) - 1):
            low_price = price_range[i]
            high_price = price_range[i + 1]
            mid_price = (low_price + high_price) / 2
            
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
    
    def find_poc(self, profile: pd.DataFrame) -> Dict:
        poc_idx = profile['volume'].idxmax()
        poc = profile.loc[poc_idx]
        return {
            'price': poc['price_mid'],
            'volume': poc['volume'],
            'price_low': poc['price_low'],
            'price_high': poc['price_high']
        }
    
    def calculate_fib_levels(self, df: pd.DataFrame, lookback: int = 100) -> Dict[str, float]:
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
            '100%': low
        }
    
    def count_touches(self, df: pd.DataFrame, price: float) -> int:
        tolerance = price * self.touch_tolerance
        touches = ((df['low'] <= price + tolerance) & (df['high'] >= price - tolerance)).sum()
        return int(touches)
    
    def analyze(self, df: pd.DataFrame) -> Dict:
        profile = self.calculate_volume_profile(df)
        poc = self.find_poc(profile)
        fib_levels = self.calculate_fib_levels(df)
        current_price = df['close'].iloc[-1]
        
        return {
            'current_price': current_price,
            'poc': poc,
            'fib_levels': fib_levels,
            '50_percent': fib_levels['50%'],
            'nearby_levels': []
        }
