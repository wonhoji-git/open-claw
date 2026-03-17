"""
W/M 패턴 전략 (5분봉) - Live 버전 v2
백테스트 검증 로직 반영:
- V자 반등 검증
- 망치형/도지형 캔들 필수
- BB1 OR BB2 터치
- 다음 봉 시가 진입
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime
from typing import Optional, Dict, List, Tuple
from .base import BaseStrategy, TradeSignal


TICK_VALUES = {
    'NAS100': 1.0,
    'BTCUSD': 1.0,
    'XAUUSD': 100.0,
    'EURUSD': 100000.0,
    'USOUSD': 100.0,
}


class WMPatternStrategy(BaseStrategy):
    """W/M 패턴 전략 (5분봉) - v2 봉마감 체크"""
    
    def __init__(self, enabled: bool = False):
        super().__init__("WM_Pattern", enabled)
        self.session_early_minutes = 120  # 장초반 2시간
        self.sl_buffer = 0.003  # 0.3% 손절 버퍼
        self.trailing_pct = 0.3  # 트레일링 30%
        self._last_checked: Dict[str, datetime] = {}  # 중복 체크 방지
    
    def is_m5_close(self, current_time: datetime) -> bool:
        """M5 봉마감 시점인지 체크"""
        return current_time.minute % 5 == 0
    
    def should_check(self, symbol: str, current_time: datetime) -> bool:
        """체크해야 하는지 (중복 방지)"""
        if not self.is_m5_close(current_time):
            return False
        
        key = symbol
        if key in self._last_checked:
            last = self._last_checked[key]
            if (current_time - last).total_seconds() < 5 * 60:
                return False
        
        self._last_checked[key] = current_time
        return True
    
    def is_dst(self, dt: datetime, region: str) -> bool:
        """썸머타임 여부 체크"""
        year = dt.year
        if region == 'us':
            mar_second_sun = 14 - (datetime(year, 3, 1).weekday() + 1) % 7
            if mar_second_sun < 8:
                mar_second_sun += 7
            nov_first_sun = 7 - datetime(year, 11, 1).weekday()
            if nov_first_sun == 0:
                nov_first_sun = 7
            dst_start = datetime(year, 3, mar_second_sun, 2)
            dst_end = datetime(year, 11, nov_first_sun, 2)
            return dst_start <= dt < dst_end
        elif region == 'eu':
            mar_last_sun = 31 - (datetime(year, 3, 31).weekday() + 1) % 7
            oct_last_sun = 31 - (datetime(year, 10, 31).weekday() + 1) % 7
            dst_start = datetime(year, 3, mar_last_sun, 1)
            dst_end = datetime(year, 10, oct_last_sun, 1)
            return dst_start <= dt < dst_end
        return False
    
    def get_session_start(self, dt: datetime, session: str) -> int:
        """썸머타임 적용된 세션 시작 시간"""
        if session == 'asia':
            return 0
        elif session == 'europe':
            return 6 if self.is_dst(dt, 'eu') else 7
        else:  # us
            return 12 if self.is_dst(dt, 'us') else 13
    
    def get_session(self, dt: datetime) -> str:
        """세션 판단"""
        hour = dt.hour
        eu_start = 6 if self.is_dst(dt, 'eu') else 7
        us_start = 12 if self.is_dst(dt, 'us') else 13
        
        if 0 <= hour < eu_start:
            return 'asia'
        elif eu_start <= hour < us_start:
            return 'europe'
        else:
            return 'us'
    
    def is_session_early(self, dt: datetime) -> bool:
        """장초반 2시간 체크"""
        session = self.get_session(dt)
        session_start = self.get_session_start(dt, session)
        minutes_since_start = ((dt.hour - session_start) % 24) * 60 + dt.minute
        return minutes_since_start < self.session_early_minutes
    
    def get_m5_data(self, symbol: str, bars: int = 100) -> Optional[pd.DataFrame]:
        """5분봉 데이터"""
        rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_M5, 0, bars)
        if rates is None or len(rates) < 50:
            return None
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        return df
    
    def calculate_ktr(self, df: pd.DataFrame) -> float:
        """5분봉 KTR 계산"""
        if len(df) < 20:
            return 0
        ranges = df['high'].tail(20) - df['low'].tail(20)
        return ranges.mean()
    
    def is_reversal_candle(self, candle, direction: str) -> bool:
        """
        추세 전환 캔들 확인 (망치형/도지형)
        """
        open_price = candle['open']
        high = candle['high']
        low = candle['low']
        close = candle['close']
        
        body = abs(close - open_price)
        upper_wick = high - max(close, open_price)
        lower_wick = min(close, open_price) - low
        total_range = high - low
        
        if total_range == 0:
            return False
        
        body_ratio = body / total_range
        
        # 도지형: 몸통이 전체의 15% 미만
        is_doji = body_ratio < 0.15
        
        if direction == "long":
            # 망치형: 아래꼬리가 길고 위꼬리가 짧음
            is_hammer = (lower_wick >= body * 2) and (upper_wick < lower_wick * 0.5) if body > 0 else False
            is_dragonfly_doji = is_doji and (lower_wick > upper_wick * 2) if upper_wick > 0 else (is_doji and lower_wick > 0)
            return is_hammer or is_dragonfly_doji
        else:
            # 유성형: 위꼬리가 길고 아래꼬리가 짧음
            is_shooting_star = (upper_wick >= body * 2) and (lower_wick < upper_wick * 0.5) if body > 0 else False
            is_gravestone_doji = is_doji and (upper_wick > lower_wick * 2) if lower_wick > 0 else (is_doji and upper_wick > 0)
            return is_shooting_star or is_gravestone_doji
    
    def check_bb_touch(self, candle, bb_lower1, bb_lower2, direction: str) -> bool:
        """BB 터치 확인 (OR 조건)"""
        if direction == "long":
            return candle['low'] <= bb_lower1 or candle['low'] <= bb_lower2
        else:
            return candle['high'] >= bb_lower1 or candle['high'] >= bb_lower2  # bb_upper
    
    def detect_pattern(self, df: pd.DataFrame) -> Tuple[str, float, Dict]:
        """
        W바텀 패턴 감지 (V자 반등 검증) - 완성된 캔들 기준
        """
        if len(df) < 61:  # 완성 캔들 체크 위해 +1
            return ("none", 0, {})
        
        # 완성된 캔들 (마지막 -2번째)
        completed = df.iloc[-2]
        completed_low = completed['low']
        
        # BB 계산
        bb_basis = df['close'].rolling(20).mean()
        bb_std = df['close'].rolling(20).std()
        bb_upper = bb_basis + 2 * bb_std
        bb_lower1 = bb_basis - 2 * bb_std
        
        # BB2 (4,4,open)
        bb_basis2 = df['open'].rolling(4).mean()
        bb_std2 = df['open'].rolling(4).std()
        bb_lower2 = bb_basis2 - 4 * bb_std2
        
        # MA 계산
        ma60 = df['close'].rolling(60).mean()
        ma120 = df['close'].rolling(min(120, len(df))).mean()
        
        if pd.isna(bb_lower1.iloc[-2]):
            return ("none", 0, {})
        
        # ============================================
        # Step 1: BB 터치 확인 (OR) - 완성된 캔들 기준
        # ============================================
        bb_touch = self.check_bb_touch(
            completed,
            bb_lower1.iloc[-2] if not pd.isna(bb_lower1.iloc[-2]) else 0,
            bb_lower2.iloc[-2] if not pd.isna(bb_lower2.iloc[-2]) else 0,
            "long"
        )
        if not bb_touch:
            return ("none", 0, {})
        
        # ============================================
        # Step 2: 캔들 패턴 확인 (망치형/도지형) - 완성된 캔들 기준
        # ============================================
        if not self.is_reversal_candle(completed, "long"):
            return ("none", 0, {})
        
        # ============================================
        # Step 3: V자 반등 패턴 검증 - 완성된 캔들 기준
        # ============================================
        lows = df['low'].values[:-1]  # 완성된 캔들까지만
        highs = df['high'].values[:-1]
        
        # 최근 5~15봉 내에서 반등 고점 찾기
        recent_high_idx = None
        recent_high = 0
        for i in range(len(lows) - 2, max(len(lows) - 14, 5), -1):
            if highs[i] > recent_high:
                recent_high = highs[i]
                recent_high_idx = i
        
        if recent_high_idx is None:
            return ("none", 0, {})
        
        # 반등 고점이 완성된 캔들 저점보다 충분히 높은지 (최소 0.5%)
        if (recent_high - completed_low) / completed_low < 0.005:
            return ("none", 0, {})
        
        # 반등 고점 이전에 첫 번째 저점 찾기
        first_low_idx = None
        first_low = float('inf')
        for i in range(recent_high_idx - 2, max(0, recent_high_idx - 15), -1):
            if lows[i] < first_low:
                first_low = lows[i]
                first_low_idx = i
        
        if first_low_idx is None:
            return ("none", 0, {})
        
        # W패턴 형태 검증
        # 1. 첫 저점과 두 번째 저점이 비슷한 레벨 (0.5% 이내)
        tolerance = first_low * 0.005
        if abs(completed_low - first_low) > tolerance:
            return ("none", 0, {})
        
        # 2. 첫 저점 → 반등고점: 상승 확인 (최소 0.5%)
        if (recent_high - first_low) / first_low < 0.005:
            return ("none", 0, {})
        
        # ============================================
        # 패턴 감지 성공!
        # ============================================
        tp_levels = {
            'ma60': ma60.iloc[-2],  # 완성 캔들 시점
            'ma120': ma120.iloc[-2],
            'bb_upper': bb_upper.iloc[-2]
        }
        
        # 손절: 전저점 - 0.3% 버퍼
        sl_price = min(first_low, completed_low) * (1 - self.sl_buffer)
        
        return ("w_bottom", sl_price, tp_levels)
    
    def scan(self, symbol: str, current_time: datetime) -> Optional[TradeSignal]:
        """시그널 스캔 - M5 봉마감 시점에만 체크"""
        if not self.enabled:
            return None
        
        # M5 봉마감 시점 체크
        if not self.should_check(symbol, current_time):
            return None
        
        # 장초반 체크
        if not self.is_session_early(current_time):
            return None
        
        if not self.can_trade(symbol, current_time):
            return None
        
        # 5분봉 데이터
        df = self.get_m5_data(symbol, 101)  # 완성 캔들 체크 위해 +1
        if df is None:
            return None
        
        # 패턴 감지
        pattern, sl_price, tp_levels = self.detect_pattern(df)
        
        if pattern == "none":
            return None
        
        direction = "long"  # W바텀만 사용
        
        # 현재가
        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            return None
        
        current_price = tick.ask
        
        # 손익비 체크 (최소 0.8)
        tp_price = tp_levels.get('ma60', 0)
        if tp_price <= current_price:
            return None
        
        reward = tp_price - current_price
        risk = current_price - sl_price
        
        if risk <= 0 or reward / risk < 0.8:
            return None
        
        # KTR 계산
        ktr = self.calculate_ktr(df)
        if ktr <= 0:
            return None
        
        self.record_signal(symbol, current_time)
        
        session = self.get_session(current_time)
        
        return TradeSignal(
            symbol=symbol,
            direction=direction,
            entry_price=current_price,
            sl_price=sl_price,
            tp_price=tp_price,
            strategy=self.name,
            reason=pattern,
            tf="M5",
            is_strong=True,
            extra={
                'tp_levels': tp_levels,
                'ktr': ktr,
                # 분석 로그용
                'big_tf': 'M5',
                'small_tf': 'M5',
                'big_tf_analysis': {
                    'pattern': pattern,
                    'session': session,
                    'session_early': True,
                    'signals': 'W패턴',
                    'signal_count': 1,
                    'is_strong': True,
                },
                'small_tf_entry': {
                    'reason': pattern,
                    'touch_level': sl_price,
                    'is_strong': True,
                }
            }
        )
    
    def get_entries(self, signal: TradeSignal, balance: float, risk_pct: float, symbol_weight: float = 100.0) -> List[Dict]:
        """단일 진입 (분할 X)"""
        tick_value = TICK_VALUES.get(signal.symbol, 1.0)
        
        sl_distance = abs(signal.entry_price - signal.sl_price)
        if sl_distance <= 0:
            return []
        
        # 리스크 계산 (시드의 3%)
        total_risk = balance * (risk_pct / 100) * (symbol_weight / 100)
        
        # 랏수 계산
        lots = total_risk / (sl_distance * tick_value)
        lots = max(0.01, round(lots, 2))
        
        return [{
            'level': 1,
            'price': signal.entry_price,
            'lots': lots,
            'tp': signal.extra.get('tp_levels', {}).get('ma60', signal.tp_price),
            'trailing': False,
        }]
