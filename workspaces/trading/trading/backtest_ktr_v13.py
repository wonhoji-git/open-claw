"""
KTR 백테스트 v13 - 기존 김직선 전략 (큰TF + 작은TF)

전략:
- 큰 TF: 4시그널 (더,캔,격,깨) + BB위치 (방향 결정)
- 작은 TF: BB/지지선 터치 대기 (진입 타이밍)
- KTR 분할 진입: 5레벨 고정
- 분할 익절: L1=BB, L2=MA120, L3+=트레일링

주의:
- W/M 패턴, 박스 매매는 별도 파일로 분리됨 (backtest_wm_pattern.py)
"""
import sys
import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict
from enum import Enum

# Signal enum (detector.py 대체)
class Signal(Enum):
    NONE = "none"
    LONG = "long"
    SHORT = "short"

sys.path.append('src')
from data.economic_calendar import EconomicCalendar
from data.timezone_utils import get_current_session


# TF 조합 (큰TF → 작은TF)
# 큰TF: W1, D1, H4, H2, H1 (추세 판단)
# 작은TF: H1 이하 (진입 타이밍)
TF_COMBINATIONS = [
    # W1 추세 (주봉)
    ('W1', 'H1'), ('W1', 'M30'), ('W1', 'M15'), ('W1', 'M5'),
    # D1 추세 (일봉)
    ('D1', 'H1'), ('D1', 'M30'), ('D1', 'M15'), ('D1', 'M5'),
    # H4 추세
    ('H4', 'H1'), ('H4', 'M30'), ('H4', 'M15'), ('H4', 'M5'),
    # H2 추세
    ('H2', 'H1'), ('H2', 'M30'), ('H2', 'M15'), ('H2', 'M5'),
    # H1 추세
    ('H1', 'M30'), ('H1', 'M15'), ('H1', 'M5'), ('H1', 'M1'),
]

# 심볼별 TF 오버라이드 (흑자 조합만)
# tf_override.json에서 자동 로드 (weekly_tf_analysis.py로 업데이트)
def load_tf_override():
    import os
    import json
    
    override_file = os.path.join(os.path.dirname(__file__), 'tf_override.json')
    
    # 기본값 (파일 없을 때)
    default = {
        'NAS100': [('H4', 'M15')],
        'XAUUSD': [('H4', 'H1')],
        'BTCUSD': [('D1', 'M5'), ('H1', 'M15')],
        'USOUSD': [('H4', 'M30'), ('D1', 'M15')],
        'EURUSD': [('H1', 'M15')],
    }
    
    if not os.path.exists(override_file):
        return default
    
    try:
        with open(override_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        result = {}
        for symbol, tfs in data.get('override', {}).items():
            result[symbol] = [tuple(tf) for tf in tfs]
        
        print(f"[TF Override] {override_file} 로드됨 (업데이트: {data.get('updated', 'N/A')[:10]})")
        return result if result else default
    except Exception as e:
        print(f"[TF Override] 로드 실패: {e}, 기본값 사용")
        return default

SYMBOL_TF_OVERRIDE = load_tf_override()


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
class TradeResult:
    entry_time: datetime
    exit_time: datetime
    symbol: str
    direction: str
    trend_tf: str
    entry_tf: str
    entry_reason: str  # BB하단, BB상단, 지지선, 저항선
    entries: List[EntryLevel]
    total_pnl_usd: float
    # 분석 로그용
    analysis: Dict = field(default_factory=dict)


@dataclass
class BigTFAnalysis:
    """큰 TF 분석 결과"""
    trend: str  # long, short, none
    bb_position: str  # upper, middle, lower
    signal_score: int
    signal_direction: str  # long, short, none
    can_long: bool
    can_short: bool
    is_strong: bool = False  # 더블비 강력 시그널
    # v13 추가
    is_box: bool = False  # 박스(횡보) 구간
    box_upper: float = 0  # 박스 상단
    box_lower: float = 0  # 박스 하단
    ma22_direction: str = "none"  # MA22 방향 (up, down, none)
    is_counter_trend: bool = False  # 역매매 여부
    # v14 추가 (시그널 품질 필터)
    adx: float = 0  # ADX 값
    adx_strong: bool = False  # ADX >= 25
    has_divergence: bool = False  # RSI 다이버전스
    # v15 추가 (비중 조절)
    optional_count: int = 0  # 선택 조건 충족 개수
    risk_multiplier: float = 1.0  # 비중 배율 (1.0~2.0)
    # W패턴은 M5에서 별도 감지 (성능 최적화)


class BacktesterV13:
    """v13 백테스터 - 큰TF 판단 + 작은TF 진입"""
    
    TICK_VALUES = {
        'NAS100': 1.0,
        'XAUUSD': 100.0,
        'BTCUSD': 1.0,
        'USOUSD': 10.0,   # 원유
        'EURUSD': 100000.0,  # FX (1랏 = 10만$)
    }
    
    TF_MAP = {
        'M1': mt5.TIMEFRAME_M1,
        'M5': mt5.TIMEFRAME_M5,
        'M15': mt5.TIMEFRAME_M15,
        'M30': mt5.TIMEFRAME_M30,
        'H1': mt5.TIMEFRAME_H1,
        'H2': mt5.TIMEFRAME_H2,
        'H4': mt5.TIMEFRAME_H4,
        'D1': mt5.TIMEFRAME_D1,
        'W1': mt5.TIMEFRAME_W1,
    }
    
    # 진입 조건 옵션 (True/False로 ON/OFF)
    DEFAULT_ENTRY_OPTIONS = {
        'use_trend': True,           # 추세 정배열 (MA20 > MA50)
        'use_bb_position': False,    # BB 위치 체크 (비활성화)
        'use_signal_score': True,    # 시그널 점수 체크
        'use_signal_direction': False,  # 시그널 방향 체크 (추세로 대체)
    }
    
    # 7시그널 옵션 (True/False로 ON/OFF)
    DEFAULT_SIGNAL_OPTIONS = {
        'check_double_bb': True,     # 더: 더블비 볼린저
        'check_candle': True,        # 캔: 캔들 패턴
        'check_disparity': True,     # 격: 이격도
        'check_breakout': True,      # 깨: 돌파
        'check_ma_touch': True,      # 이: MA 터치
        'check_sr': True,            # 지: 지지/저항
        'check_trend': True,         # 추: 추세
    }
    
    def __init__(
        self,
        account_balance: float = 10000,
        base_risk_percent: float = 7.0,
        ktr_sl_buffer: float = 1.0,
        trailing_lock_percent: float = 50.0,
        bb_period: int = 20,
        bb_std: float = 2.0,
        min_score: int = 3,
        debug: bool = False,
        entry_options: dict = None,
        signal_options: dict = None,
    ):
        self.account_balance = account_balance
        self.base_risk = base_risk_percent
        self.ktr_sl_buffer = ktr_sl_buffer
        self.trailing_lock = trailing_lock_percent
        self.bb_period = bb_period
        self.bb_std = bb_std
        self.min_score = min_score
        self.debug = debug
        
        # 옵션 설정 (기본값 + 오버라이드)
        self.entry_options = {**self.DEFAULT_ENTRY_OPTIONS, **(entry_options or {})}
        self.signal_options = {**self.DEFAULT_SIGNAL_OPTIONS, **(signal_options or {})}
        
        self.economic_calendar = EconomicCalendar(30, 60)
        self.data_cache: Dict[str, pd.DataFrame] = {}
        self.analysis_cache: Dict[str, any] = {}  # 성능: 분석 결과 캐시
    
    def get_tick_value(self, symbol: str) -> float:
        for key, val in self.TICK_VALUES.items():
            if key in symbol.upper():
                return val
        return 1.0
    
    def load_data(self, symbol: str, tf_str: str, start: datetime, end: datetime) -> Optional[pd.DataFrame]:
        cache_key = f"{symbol}_{tf_str}"
        if cache_key in self.data_cache:
            return self.data_cache[cache_key]
        
        tf = self.TF_MAP.get(tf_str, mt5.TIMEFRAME_M5)
        rates = mt5.copy_rates_range(symbol, tf, start, end)
        
        if rates is None or len(rates) < 50:
            return None
        
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.rename(columns={'tick_volume': 'volume'})
        df = df.set_index('time')
        
        self.data_cache[cache_key] = df
        return df
    
    def calculate_adx(self, df: pd.DataFrame, period: int = 14) -> Tuple[float, float, float]:
        """ADX 계산 (추세 강도)
        Returns: (adx, plus_di, minus_di)
        """
        high = df['high']
        low = df['low']
        close = df['close']
        
        # True Range
        tr1 = high - low
        tr2 = abs(high - close.shift(1))
        tr3 = abs(low - close.shift(1))
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.rolling(period).mean()
        
        # +DM, -DM
        plus_dm = high.diff()
        minus_dm = -low.diff()
        plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0)
        minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0)
        
        # +DI, -DI
        plus_di = 100 * (plus_dm.rolling(period).mean() / atr)
        minus_di = 100 * (minus_dm.rolling(period).mean() / atr)
        
        # DX, ADX
        dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
        adx = dx.rolling(period).mean()
        
        return (adx.iloc[-1], plus_di.iloc[-1], minus_di.iloc[-1])
    
    def calculate_rsi(self, df: pd.DataFrame, period: int = 14) -> pd.Series:
        """RSI 계산"""
        delta = df['close'].diff()
        gain = delta.where(delta > 0, 0).rolling(period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(period).mean()
        rs = gain / loss
        return 100 - (100 / (1 + rs))
    
    def check_divergence(self, df: pd.DataFrame, direction: str) -> bool:
        """RSI 다이버전스 체크
        - 롱: 가격 저점 갱신 + RSI 저점 상승 = 강세 다이버전스
        - 숏: 가격 고점 갱신 + RSI 고점 하락 = 약세 다이버전스
        """
        if len(df) < 20:
            return False
        
        rsi = self.calculate_rsi(df)
        price = df['close']
        
        # 최근 20봉에서 피봇 포인트 찾기
        recent = 20
        
        if direction == "long":
            # 가격 저점 2개 찾기
            price_lows = []
            rsi_lows = []
            for i in range(2, recent - 2):
                idx = len(df) - recent + i
                if (df['low'].iloc[idx] < df['low'].iloc[idx-1] and 
                    df['low'].iloc[idx] < df['low'].iloc[idx+1]):
                    price_lows.append((idx, df['low'].iloc[idx]))
                    rsi_lows.append((idx, rsi.iloc[idx]))
            
            if len(price_lows) >= 2:
                # 가격 저점 하락 + RSI 저점 상승 = 강세 다이버전스
                if (price_lows[-1][1] < price_lows[-2][1] and 
                    rsi_lows[-1][1] > rsi_lows[-2][1]):
                    return True
        
        elif direction == "short":
            # 가격 고점 2개 찾기
            price_highs = []
            rsi_highs = []
            for i in range(2, recent - 2):
                idx = len(df) - recent + i
                if (df['high'].iloc[idx] > df['high'].iloc[idx-1] and 
                    df['high'].iloc[idx] > df['high'].iloc[idx+1]):
                    price_highs.append((idx, df['high'].iloc[idx]))
                    rsi_highs.append((idx, rsi.iloc[idx]))
            
            if len(price_highs) >= 2:
                # 가격 고점 상승 + RSI 고점 하락 = 약세 다이버전스
                if (price_highs[-1][1] > price_highs[-2][1] and 
                    rsi_highs[-1][1] < rsi_highs[-2][1]):
                    return True
        
        return False
    
    def analyze_signals(self, df: pd.DataFrame) -> Tuple[str, int, bool, dict]:
        """
        시그널 분석 (옵션에 따라 ON/OFF)
        Returns: (direction, score, is_strong, extra_filters)
        extra_filters: {adx, adx_strong, ma_slope_strong, divergence}
        """
        last = df.iloc[-1]
        opts = self.signal_options
        
        checks = []  # (passed, direction)
        is_strong = False
        
        # 추가 필터 결과
        extra_filters = {
            'adx': 0,
            'adx_strong': False,
            'ma_slope_strong': False,
            'divergence': False,
        }
        
        # 1. 더블비 (더) - BB1(20,2,close) + BB2(4,4,open)
        if opts.get('check_double_bb', True):
            bb1_basis = df['close'].rolling(20).mean()
            bb1_std = df['close'].rolling(20).std()
            bb1_upper = bb1_basis + 2 * bb1_std
            bb1_lower = bb1_basis - 2 * bb1_std
            
            bb2_basis = df['open'].rolling(4).mean()
            bb2_std = df['open'].rolling(4).std()
            bb2_upper = bb2_basis + 4 * bb2_std
            bb2_lower = bb2_basis - 4 * bb2_std
            
            bb1_u, bb1_l = bb1_upper.iloc[-1], bb1_lower.iloc[-1]
            bb2_u, bb2_l = bb2_upper.iloc[-1], bb2_lower.iloc[-1]
            
            bb1_touch_lower = last['low'] <= bb1_l
            bb1_touch_upper = last['high'] >= bb1_u
            bb2_touch_lower = last['low'] <= bb2_l
            bb2_touch_upper = last['high'] >= bb2_u
            
            double_lower = bb1_touch_lower and bb2_touch_lower
            double_upper = bb1_touch_upper and bb2_touch_upper
            single_lower = bb1_touch_lower or bb2_touch_lower
            single_upper = bb1_touch_upper or bb2_touch_upper
            
            if double_lower:
                checks.append((True, "long"))
                is_strong = True
            elif double_upper:
                checks.append((True, "short"))
                is_strong = True
            elif single_lower:
                checks.append((True, "long"))
            elif single_upper:
                checks.append((True, "short"))
            else:
                checks.append((False, None))
        
        # 2. 캔들 패턴 (캔) - 망치형/역망치형
        if opts.get('check_candle', True):
            body = abs(last['close'] - last['open'])
            upper_wick = last['high'] - max(last['open'], last['close'])
            lower_wick = min(last['open'], last['close']) - last['low']
            
            is_hammer = lower_wick > 2 * body and upper_wick < body and body > 0
            is_inv_hammer = upper_wick > 2 * body and lower_wick < body and body > 0
            
            if is_hammer:
                checks.append((True, "long"))
            elif is_inv_hammer:
                checks.append((True, "short"))
            else:
                checks.append((False, None))
        
        # 3. 이격도 (격) - MA20 대비 3% 이상 이탈
        if opts.get('check_disparity', True):
            ma20 = df['close'].rolling(20).mean().iloc[-1]
            current = last['close']
            disparity = ((current - ma20) / ma20) * 100
            
            if abs(disparity) >= 3.0:
                direction = "short" if disparity > 0 else "long"
                checks.append((True, direction))
            else:
                checks.append((False, None))
        
        # 4. 돌파 (깨) - 최근 20봉 고점/저점 돌파
        if opts.get('check_breakout', True):
            recent = df.tail(21)
            highest = recent['high'].iloc[:-1].max()
            lowest = recent['low'].iloc[:-1].min()
            
            if last['high'] >= highest:
                checks.append((True, "long"))
            elif last['low'] <= lowest:
                checks.append((True, "short"))
            else:
                checks.append((False, None))
        
        # 5. MA 터치 (이) - 옵션
        if opts.get('check_ma_touch', False):
            ma20 = df['close'].rolling(20).mean().iloc[-1]
            ma120 = df['close'].rolling(120).mean().iloc[-1] if len(df) >= 120 else ma20
            tolerance = last['close'] * 0.003
            
            near_ma20 = abs(last['close'] - ma20) < tolerance
            near_ma120 = abs(last['close'] - ma120) < tolerance
            
            if near_ma20 or near_ma120:
                direction = "long" if last['close'] >= ma20 else "short"
                checks.append((True, direction))
            else:
                checks.append((False, None))
        
        # 6. 지지/저항 (지)
        if opts.get('check_sr', True):
            # 피봇 포인트로 지지/저항 찾기
            recent = df.tail(30)
            support_levels = []
            resistance_levels = []
            
            for i in range(2, len(recent) - 2):
                if (recent['low'].iloc[i] < recent['low'].iloc[i-1] and
                    recent['low'].iloc[i] < recent['low'].iloc[i-2] and
                    recent['low'].iloc[i] < recent['low'].iloc[i+1] and
                    recent['low'].iloc[i] < recent['low'].iloc[i+2]):
                    support_levels.append(recent['low'].iloc[i])
                if (recent['high'].iloc[i] > recent['high'].iloc[i-1] and
                    recent['high'].iloc[i] > recent['high'].iloc[i-2] and
                    recent['high'].iloc[i] > recent['high'].iloc[i+1] and
                    recent['high'].iloc[i] > recent['high'].iloc[i+2]):
                    resistance_levels.append(recent['high'].iloc[i])
            
            tolerance = last['close'] * 0.003
            near_support = any(abs(last['low'] - s) < tolerance for s in support_levels)
            near_resistance = any(abs(last['high'] - r) < tolerance for r in resistance_levels)
            
            if near_support:
                checks.append((True, "long"))
            elif near_resistance:
                checks.append((True, "short"))
            else:
                checks.append((False, None))
        
        # 7. 추세 (추)
        if opts.get('check_trend', True):
            ma20 = df['close'].rolling(20).mean()
            current_ma = ma20.iloc[-1]
            prev_ma = ma20.iloc[-10] if len(ma20) > 10 else ma20.iloc[0]
            current_price = last['close']
            
            if current_ma > prev_ma and current_price > current_ma:
                checks.append((True, "long"))
            elif current_ma < prev_ma and current_price < current_ma:
                checks.append((True, "short"))
            else:
                checks.append((False, None))
        
        # 집계: 더(0) + 지(5) + 추(6) 필수, 나머지는 비중 가산
        # checks 순서: 더(0), 캔(1), 격(2), 깨(3), 이(4), 지(5), 추(6)
        
        # 필수: 더(BB터치) + 지(지지/저항) + 추(추세)
        bb_check = checks[0] if len(checks) > 0 else (False, None)  # 더
        sr_check = checks[5] if len(checks) > 5 else (False, None)  # 지
        trend_check = checks[6] if len(checks) > 6 else (False, None)  # 추
        required_passed = bb_check[0] and sr_check[0] and trend_check[0]
        
        # 선택(비중 가산): 캔(1), 격(2), 깨(3), 이(4)
        optional_checks = [checks[i] for i in [1, 2, 3, 4] if i < len(checks)]
        optional_count = sum(1 for c in optional_checks if c[0])
        optional_passed = True  # 필수 아님, 비중만 조절
        
        # 전체 점수
        score = sum(1 for c in checks if c[0])
        long_votes = sum(1 for c in checks if c[0] and c[1] == "long")
        short_votes = sum(1 for c in checks if c[0] and c[1] == "short")
        
        # 방향 결정 (임시)
        if long_votes > short_votes:
            direction = "long"
        elif short_votes > long_votes:
            direction = "short"
        else:
            direction = "none"
        
        # ============================================
        # 추가 필터 (시그널 품질 강화)
        # ============================================
        
        # 1. ADX 추세 강도 (25 이상 = 강한 추세)
        try:
            adx, plus_di, minus_di = self.calculate_adx(df)
            extra_filters['adx'] = adx
            extra_filters['adx_strong'] = adx >= 25
            
            # ADX 방향 확인 (롱: +DI > -DI, 숏: -DI > +DI)
            if direction == "long" and plus_di <= minus_di:
                extra_filters['adx_direction_match'] = False
            elif direction == "short" and minus_di <= plus_di:
                extra_filters['adx_direction_match'] = False
            else:
                extra_filters['adx_direction_match'] = True
        except:
            extra_filters['adx'] = 0
            extra_filters['adx_strong'] = False
            extra_filters['adx_direction_match'] = True
        
        # 2. MA 기울기 강도 (MA20 기울기)
        ma20 = df['close'].rolling(20).mean()
        if len(ma20) >= 10:
            ma_slope = (ma20.iloc[-1] - ma20.iloc[-10]) / ma20.iloc[-10] * 100
            extra_filters['ma_slope'] = ma_slope
            extra_filters['ma_slope_strong'] = abs(ma_slope) >= 0.5  # 0.5% 이상
        
        # 3. RSI 다이버전스
        if direction != "none":
            extra_filters['divergence'] = self.check_divergence(df, direction)
        
        # 필수 충족해야 시그널 (선택은 비중 가산)
        if required_passed:
            pass  # direction 유지
        else:
            direction = "none"
            score = 0  # 필수 미충족 시 점수 0
        
        # 비중 배율: 기본 1.0 + 선택 조건당 0.25 (최대 2.0)
        # 0개: 1.0x, 1개: 1.25x, 2개: 1.5x, 3개: 1.75x, 4개: 2.0x
        extra_filters['optional_count'] = optional_count
        extra_filters['risk_multiplier'] = min(1.0 + (optional_count * 0.25), 2.0)
        
        return (direction, score, is_strong, extra_filters)
    
    def detect_w_pattern(self, df: pd.DataFrame, current_time: datetime) -> Tuple[str, float, bool, float, dict]:
        """
        W/M 패턴 감지 (BB1 터치 + 피봇 저점 2차 + 지지/저항 확인)
        
        Returns: (pattern_type, touch_price, is_valid, sl_price, tp_levels)
        
        로직:
        1. BB1 하단/상단 터치
        2. 피봇 저점/고점 두번째 확인
        3. 다음 5분봉에서 지지/저항 확인
        4. 익절: MA60, MA120, BB 상/하단
        """
        data = df[df.index <= current_time].tail(50)
        if len(data) < 30:
            return ("none", 0, False, 0, {})
        
        # BB1 계산 (20,2,close)
        bb_basis = data['close'].rolling(20).mean()
        bb_std = data['close'].rolling(20).std()
        bb_upper = bb_basis + 2 * bb_std
        bb_lower = bb_basis - 2 * bb_std
        
        # MA 계산
        ma60 = data['close'].rolling(60).mean() if len(data) >= 60 else data['close'].rolling(20).mean()
        ma120 = data['close'].rolling(120).mean() if len(data) >= 120 else ma60
        
        if bb_lower.iloc[-1] != bb_lower.iloc[-1]:  # NaN 체크
            return ("none", 0, False, 0, {})
        
        # 피봇 저점/고점 찾기
        highs = data['high'].values
        lows = data['low'].values
        pivot_lows = []
        pivot_highs = []
        
        for i in range(2, len(data) - 2):
            if lows[i] < lows[i-1] and lows[i] < lows[i-2] and lows[i] < lows[i+1] and lows[i] < lows[i+2]:
                pivot_lows.append((i, lows[i]))
            if highs[i] > highs[i-1] and highs[i] > highs[i-2] and highs[i] > highs[i+1] and highs[i] > highs[i+2]:
                pivot_highs.append((i, highs[i]))
        
        # 현재/이전 캔들 정보
        current = data.iloc[-1]
        prev = data.iloc[-2] if len(data) > 1 else current
        
        pattern = "none"
        is_valid = False
        sl_price = 0
        tp_levels = {}
        touch_price = 0
        
        # W바텀 (롱): BB1 하단 터치 + 피봇 저점 2차 + 지지 확인
        if len(pivot_lows) >= 2:
            last_pivot_idx, last_pivot_low = pivot_lows[-1]
            
            # 마지막 피봇 저점이 최근 5봉 이내
            if last_pivot_idx >= len(data) - 6:
                # BB1 하단 터치 확인
                if lows[last_pivot_idx] <= bb_lower.iloc[last_pivot_idx] * 1.002:
                    # 현재 봉에서 지지 확인 (저점 갱신X + 양봉)
                    if current['low'] >= last_pivot_low and current['close'] > current['open']:
                        pattern = "w_bottom"
                        is_valid = True
                        sl_price = last_pivot_low  # 터치봉 저점 = 손절
                        touch_price = last_pivot_low
                        
                        # 익절 레벨: MA60, MA120, BB 상단
                        tp_levels = {
                            'ma60': ma60.iloc[-1],
                            'ma120': ma120.iloc[-1],
                            'bb_upper': bb_upper.iloc[-1]
                        }
        
        # M탑 (숏): BB1 상단 터치 + 피봇 고점 2차 + 저항 확인
        if pattern == "none" and len(pivot_highs) >= 2:
            last_pivot_idx, last_pivot_high = pivot_highs[-1]
            
            # 마지막 피봇 고점이 최근 5봉 이내
            if last_pivot_idx >= len(data) - 6:
                # BB1 상단 터치 확인
                if highs[last_pivot_idx] >= bb_upper.iloc[last_pivot_idx] * 0.998:
                    # 현재 봉에서 저항 확인 (고점 갱신X + 음봉)
                    if current['high'] <= last_pivot_high and current['close'] < current['open']:
                        pattern = "m_top"
                        is_valid = True
                        sl_price = last_pivot_high  # 터치봉 고점 = 손절
                        touch_price = last_pivot_high
                        
                        # 익절 레벨: MA60, MA120, BB 하단
                        tp_levels = {
                            'ma60': ma60.iloc[-1],
                            'ma120': ma120.iloc[-1],
                            'bb_lower': bb_lower.iloc[-1]
                        }
        
        return (pattern, touch_price, is_valid, sl_price, tp_levels)
    
    def analyze_big_tf(self, df: pd.DataFrame, current_time: datetime, cache_key: str = None) -> Optional[BigTFAnalysis]:
        """큰 TF 분석: 추세 + BB위치 + 시그널 + 박스 + MA22"""
        # 성능: 캐시 체크 (같은 시간/TF는 같은 결과)
        if cache_key and cache_key in self.analysis_cache:
            return self.analysis_cache[cache_key]
        
        data = df[df.index <= current_time].tail(100)
        if len(data) < 50:
            return None
        
        # 추세 (MA20 > MA120)
        ma20 = data['close'].rolling(20).mean().iloc[-1]
        ma120 = data['close'].rolling(120).mean().iloc[-1] if len(data) >= 120 else data['close'].rolling(50).mean().iloc[-1]
        current = data['close'].iloc[-1]
        
        if ma20 > ma120:
            trend = "long"
        elif ma20 < ma120:
            trend = "short"
        else:
            trend = "none"
        
        # v13: MA22 방향 (김직선 22이평)
        ma22 = data['close'].rolling(22).mean()
        ma22_current = ma22.iloc[-1]
        ma22_prev = ma22.iloc[-5] if len(ma22) > 5 else ma22.iloc[0]
        
        if ma22_current > ma22_prev * 1.001:
            ma22_direction = "up"
        elif ma22_current < ma22_prev * 0.999:
            ma22_direction = "down"
        else:
            ma22_direction = "flat"
        
        # v13: 박스(횡보) 감지 - 최근 20봉의 범위
        recent_20 = data.tail(20)
        box_upper = recent_20['high'].max()
        box_lower = recent_20['low'].min()
        box_range = box_upper - box_lower
        box_mid = (box_upper + box_lower) / 2
        
        # 박스 판정: BB 폭 대비 가격 범위가 좁으면 박스
        bb_width = (bb_basis + self.bb_std * bb_std_val) - (bb_basis - self.bb_std * bb_std_val) if 'bb_basis' in dir() else box_range
        is_box = trend == "none" or box_range < bb_width * 0.8
        
        # BB 위치
        bb_basis = data['close'].rolling(self.bb_period).mean().iloc[-1]
        bb_std_val = data['close'].rolling(self.bb_period).std().iloc[-1]
        bb_upper = bb_basis + self.bb_std * bb_std_val
        bb_lower = bb_basis - self.bb_std * bb_std_val
        
        if current >= bb_upper * 0.995:
            bb_position = "upper"
        elif current <= bb_lower * 1.005:
            bb_position = "lower"
        else:
            bb_position = "middle"
        
        # 시그널 분석 (옵션에 따라 ON/OFF)
        analysis_df = data.tail(50).reset_index(drop=True)
        signal_direction, signal_score, signal_is_strong, extra_filters = self.analyze_signals(analysis_df)
        
        # v13: 역매매 판정 (MA22 방향과 시그널 반대)
        is_counter_trend = False
        if ma22_direction == "up" and signal_direction == "short":
            is_counter_trend = True
        elif ma22_direction == "down" and signal_direction == "long":
            is_counter_trend = True
        
        # 진입 가능 여부 판단 (옵션 기반)
        opts = self.entry_options
        
        # ============================================
        # 시그널 품질 필터 (4가지 추가)
        # ============================================
        
        # 1. 조건 강화: 이미 analyze_signals에서 3/6으로 변경됨
        
        # 2. 추세 강도 (ADX >= 25)
        adx_ok = extra_filters.get('adx_strong', False)
        
        # 3. 역추세 진입 금지 (MA22 방향 체크)
        counter_trend_ok = not is_counter_trend
        
        # 4. 다이버전스 확인 (있으면 가산점, 필수 아님)
        has_divergence = extra_filters.get('divergence', False)
        
        # ADX 방향 일치 체크
        adx_direction_ok = extra_filters.get('adx_direction_match', True)
        
        # 롱 조건 조합
        long_conditions = []
        if opts.get('use_trend', True):
            long_conditions.append(trend == "long")
        if opts.get('use_bb_position', True):
            long_conditions.append(bb_position != "upper")
        if opts.get('use_signal_score', True):
            long_conditions.append(signal_score >= self.min_score)
        if opts.get('use_signal_direction', False):
            long_conditions.append(signal_direction == "long")
        
        # 추가 필터 적용
        long_conditions.append(adx_ok)  # ADX 강도
        long_conditions.append(counter_trend_ok)  # 역추세 금지
        long_conditions.append(adx_direction_ok)  # ADX 방향 일치
        
        can_long = all(long_conditions) if long_conditions else False
        
        # 숏 조건 조합
        short_conditions = []
        if opts.get('use_trend', True):
            short_conditions.append(trend == "short")
        if opts.get('use_bb_position', True):
            short_conditions.append(bb_position != "lower")
        if opts.get('use_signal_score', True):
            short_conditions.append(signal_score >= self.min_score)
        if opts.get('use_signal_direction', False):
            short_conditions.append(signal_direction == "short")
        
        # 추가 필터 적용
        short_conditions.append(adx_ok)  # ADX 강도
        short_conditions.append(counter_trend_ok)  # 역추세 금지
        short_conditions.append(adx_direction_ok)  # ADX 방향 일치
        
        can_short = all(short_conditions) if short_conditions else False
        
        result = BigTFAnalysis(
            trend=trend,
            bb_position=bb_position,
            signal_score=signal_score,
            signal_direction=signal_direction,
            can_long=can_long,
            can_short=can_short,
            is_strong=signal_is_strong,
            # v13 추가
            is_box=is_box,
            box_upper=box_upper,
            box_lower=box_lower,
            ma22_direction=ma22_direction,
            is_counter_trend=is_counter_trend,
            # v14 추가 (시그널 품질 필터)
            adx=extra_filters.get('adx', 0),
            adx_strong=extra_filters.get('adx_strong', False),
            has_divergence=has_divergence,
            # v15 추가 (비중 조절)
            optional_count=extra_filters.get('optional_count', 0),
            risk_multiplier=extra_filters.get('risk_multiplier', 1.0)
        )
        
        # 성능: 캐시 저장
        if cache_key:
            self.analysis_cache[cache_key] = result
        
        return result
    
    def check_small_tf_entry(self, df: pd.DataFrame, current_time: datetime, direction: str) -> Optional[Tuple[str, float]]:
        """작은 TF에서 진입 타이밍 체크 (BB1/BB2/지지선 터치)"""
        data = df[df.index <= current_time].tail(50)
        if len(data) < self.bb_period + 5:
            return None
        
        current = data.iloc[-1]
        current_price = current['close']
        
        # BB1 계산 (20, 2, close) - 표준 볼린저
        bb1_basis = data['close'].rolling(self.bb_period).mean().iloc[-1]
        bb1_std_val = data['close'].rolling(self.bb_period).std().iloc[-1]
        bb1_upper = bb1_basis + self.bb_std * bb1_std_val
        bb1_lower = bb1_basis - self.bb_std * bb1_std_val
        
        # BB2 계산 (4, 4, open) - 김직선 더블비 핵심 설정
        bb2_basis = data['open'].rolling(4).mean().iloc[-1]
        bb2_std_val = data['open'].rolling(4).std().iloc[-1]
        bb2_upper = bb2_basis + 4.0 * bb2_std_val
        bb2_lower = bb2_basis - 4.0 * bb2_std_val
        
        # 지지/저항 레벨 찾기 (피봇 포인트 + 볼륨 프로파일)
        recent = data.tail(30)
        support_levels = []
        resistance_levels = []
        
        # 1. 피봇 포인트 방식
        for i in range(2, len(recent) - 2):
            # 지지선 (저점)
            if (recent['low'].iloc[i] < recent['low'].iloc[i-1] and
                recent['low'].iloc[i] < recent['low'].iloc[i-2] and
                recent['low'].iloc[i] < recent['low'].iloc[i+1] and
                recent['low'].iloc[i] < recent['low'].iloc[i+2]):
                support_levels.append(recent['low'].iloc[i])
            
            # 저항선 (고점)
            if (recent['high'].iloc[i] > recent['high'].iloc[i-1] and
                recent['high'].iloc[i] > recent['high'].iloc[i-2] and
                recent['high'].iloc[i] > recent['high'].iloc[i+1] and
                recent['high'].iloc[i] > recent['high'].iloc[i+2]):
                resistance_levels.append(recent['high'].iloc[i])
        
        # 2. 볼륨 프로파일 HVN (High Volume Node) 추가
        if 'volume' in data.columns and len(data) >= 20:
            vp_data = data.tail(50)
            price_min = vp_data['low'].min()
            price_max = vp_data['high'].max()
            price_range = price_max - price_min
            
            if price_range > 0:
                num_bins = 20
                bin_size = price_range / num_bins
                volume_profile = {}
                
                # 각 캔들의 거래량을 가격대에 분배
                for idx in range(len(vp_data)):
                    candle = vp_data.iloc[idx]
                    vol = candle.get('volume', 0)
                    if vol > 0:
                        # 캔들의 중간 가격
                        mid_price = (candle['high'] + candle['low']) / 2
                        bin_idx = int((mid_price - price_min) / bin_size)
                        bin_idx = min(bin_idx, num_bins - 1)
                        bin_price = price_min + (bin_idx + 0.5) * bin_size
                        volume_profile[bin_price] = volume_profile.get(bin_price, 0) + vol
                
                if volume_profile:
                    # 평균 거래량 계산
                    avg_vol = sum(volume_profile.values()) / len(volume_profile)
                    
                    # HVN = 평균의 1.5배 이상인 가격대
                    for price, vol in volume_profile.items():
                        if vol > avg_vol * 1.5:
                            if price < current_price:
                                support_levels.append(price)  # 아래 = 지지
                            else:
                                resistance_levels.append(price)  # 위 = 저항
        
        # 디버그: BB 위치 비교
        # print(f"  BB1: {bb1_lower:.2f}~{bb1_upper:.2f} | BB2: {bb2_lower:.2f}~{bb2_upper:.2f} | low:{current['low']:.2f} high:{current['high']:.2f}")
        
        if direction == "long":
            bb1_touch = current['low'] <= bb1_lower * 1.002  # BB1: close 기준 → low로 터치
            bb2_touch = current['open'] <= bb2_lower * 1.002  # BB2: open 기준 → open으로 터치
            
            if bb1_touch and bb2_touch:
                return ("BB더블하단", bb2_lower, True)  # 강력 시그널
            elif bb1_touch:
                return ("BB1하단", bb1_lower, False)
            elif bb2_touch:
                return ("BB2하단", bb2_lower, False)
            
            # 지지선 터치
            for support in sorted(support_levels, reverse=True):
                if support < current_price and current['low'] <= support * 1.003:
                    return ("지지선", support, False)
        
        elif direction == "short":
            bb1_touch = current['high'] >= bb1_upper * 0.998  # BB1: close 기준 → high로 터치
            bb2_touch = current['open'] >= bb2_upper * 0.998  # BB2: open 기준 → open으로 터치
            
            if bb1_touch and bb2_touch:
                return ("BB더블상단", bb2_upper, True)  # 강력 시그널
            elif bb1_touch:
                return ("BB1상단", bb1_upper, False)
            elif bb2_touch:
                return ("BB2상단", bb2_upper, False)
            
            # 저항선 터치
            for resistance in sorted(resistance_levels):
                if resistance > current_price and current['high'] >= resistance * 0.997:
                    return ("저항선", resistance, False)
        
        return None
    
    def calculate_ktr(self, df: pd.DataFrame, current_time: datetime, session: str = None, symbol: str = None) -> Tuple[float, float]:
        """큰TF 기준 KTR (세션첫봉 vs 20봉평균 중 큰 값) + 장기평균
        
        Returns: (ktr, ktr_long): 현재 KTR, 50봉 장기평균
        """
        data = df[df.index <= current_time]
        if len(data) < 5:
            ktr = (data['high'] - data['low']).mean() if len(data) > 0 else 30
            return ktr, ktr
        
        # 1. 20봉 평균
        ranges = data['high'].tail(20) - data['low'].tail(20)
        ktr_avg = ranges.mean()
        
        # 2. 50봉 장기 평균 (레벨 수 결정용)
        ranges_long = data['high'].tail(50) - data['low'].tail(50)
        ktr_long = ranges_long.mean()
        
        # 3. 세션 첫 봉
        session_starts_utc = {'asia': 0, 'europe': 7, 'us': 13}
        ktr_session = 0
        
        if session:
            target_hour = session_starts_utc.get(session, 13)
            for idx in range(len(data) - 1, max(0, len(data) - 100), -1):
                candle_time = data.index[idx]
                candle_hour = candle_time.hour
                if abs(candle_hour - target_hour) <= 1:
                    ktr_session = data.iloc[idx]['high'] - data.iloc[idx]['low']
                    break
        
        # 둘 중 큰 값 (보수적)
        ktr = max(ktr_avg, ktr_session)
        
        return (ktr if ktr > 0 else 30, ktr_long if ktr_long > 0 else 30)
    
    def is_candle_close(self, candle_time: datetime, tf: str) -> bool:
        """v13: 큰TF 캔들 마감 시점 체크 (트레일링 업데이트용)"""
        minute = candle_time.minute
        hour = candle_time.hour
        
        tf_checks = {
            'M1': True,
            'M5': minute % 5 == 0,
            'M15': minute % 15 == 0,
            'M30': minute % 30 == 0,
            'H1': minute == 0,
            'H2': minute == 0 and hour % 2 == 0,
            'H4': minute == 0 and hour % 4 == 0,
            'D1': minute == 0 and hour == 0,
        }
        
        return tf_checks.get(tf, False)
    
    def find_sr_levels_for_exit(self, df: pd.DataFrame, current_time: datetime, direction: str, entry_price: float) -> dict:
        """v13: 익절용 지지/저항 레벨 찾기 (피봇 + 볼륨프로파일 HVN)"""
        data = df[df.index <= current_time].tail(50)
        if len(data) < 30:
            return None
        
        current_price = data['close'].iloc[-1]
        support_levels = []
        resistance_levels = []
        
        # 1. 피봇 포인트 방식
        for i in range(2, len(data) - 2):
            if (data['low'].iloc[i] < data['low'].iloc[i-1] and
                data['low'].iloc[i] < data['low'].iloc[i-2] and
                data['low'].iloc[i] < data['low'].iloc[i+1] and
                data['low'].iloc[i] < data['low'].iloc[i+2]):
                support_levels.append(data['low'].iloc[i])
            
            if (data['high'].iloc[i] > data['high'].iloc[i-1] and
                data['high'].iloc[i] > data['high'].iloc[i-2] and
                data['high'].iloc[i] > data['high'].iloc[i+1] and
                data['high'].iloc[i] > data['high'].iloc[i+2]):
                resistance_levels.append(data['high'].iloc[i])
        
        # 2. 볼륨 프로파일 HVN (큰TF 기준)
        if 'volume' in data.columns and len(data) >= 20:
            price_min = data['low'].min()
            price_max = data['high'].max()
            price_range = price_max - price_min
            
            if price_range > 0:
                num_bins = 20
                bin_size = price_range / num_bins
                volume_profile = {}
                
                for idx in range(len(data)):
                    candle = data.iloc[idx]
                    vol = candle.get('volume', 0)
                    if vol > 0:
                        mid_price = (candle['high'] + candle['low']) / 2
                        bin_idx = int((mid_price - price_min) / bin_size)
                        bin_idx = min(bin_idx, num_bins - 1)
                        bin_price = price_min + (bin_idx + 0.5) * bin_size
                        volume_profile[bin_price] = volume_profile.get(bin_price, 0) + vol
                
                if volume_profile:
                    avg_vol = sum(volume_profile.values()) / len(volume_profile)
                    for price, vol in volume_profile.items():
                        if vol > avg_vol * 2.0:  # HVN = 평균의 2배 이상
                            if price < current_price:
                                support_levels.append(price)
                            else:
                                resistance_levels.append(price)
        
        # 최소 거리 조건 (0.2%)
        min_distance = entry_price * 0.002
        
        if direction == "long":
            resistance_levels = [r for r in resistance_levels if r > entry_price + min_distance]
            resistance_levels = sorted(resistance_levels)[:3]
        else:
            support_levels = [s for s in support_levels if s < entry_price - min_distance]
            support_levels = sorted(support_levels, reverse=True)[:3]
        
        return {'support': support_levels, 'resistance': resistance_levels}
    
    def get_session(self, current_time: datetime) -> str:
        """현재 시간의 세션 반환"""
        hour = current_time.hour
        if 0 <= hour < 7:
            return 'asia'
        elif 7 <= hour < 13:
            return 'europe'
        else:
            return 'us'
    
    def is_dst(self, dt: datetime, region: str) -> bool:
        """썸머타임 여부 체크"""
        year = dt.year
        month = dt.month
        
        if region == 'us':
            # 미국: 3월 둘째 일요일 ~ 11월 첫째 일요일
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
            # 유럽: 3월 마지막 일요일 ~ 10월 마지막 일요일
            mar_last_sun = 31 - (datetime(year, 3, 31).weekday() + 1) % 7
            oct_last_sun = 31 - (datetime(year, 10, 31).weekday() + 1) % 7
            
            dst_start = datetime(year, 3, mar_last_sun, 1)
            dst_end = datetime(year, 10, oct_last_sun, 1)
            return dst_start <= dt < dst_end
        
        return False
    
    def get_session_starts(self, dt: datetime) -> list:
        """썸머타임 적용된 세션 시작 시간 (UTC)"""
        asia = 0
        europe = 6 if self.is_dst(dt, 'eu') else 7
        us = 12 if self.is_dst(dt, 'us') else 13
        return [asia, europe, us]
    
    def is_session_opening(self, current_time: datetime) -> bool:
        """장초반 60분 체크 (세션 시작 후 60분 = 관찰 시간)"""
        hour = current_time.hour
        minute = current_time.minute
        minutes_from_midnight = hour * 60 + minute
        
        # 세션 시작 시간 (UTC, 썸머타임 적용)
        session_starts = self.get_session_starts(current_time)
        
        for start_hour in session_starts:
            start_min = start_hour * 60
            end_min = start_min + 60  # 60분 관찰
            if start_min <= minutes_from_midnight < end_min:
                return True
        
        return False
    
    def find_sl_level(self, df: pd.DataFrame, current_time: datetime, direction: str,
                      entry_reason: str, touch_level: float, session: str = None, symbol: str = None) -> Tuple[float, float, int]:
        """손절 레벨 계산 (KTR 기준)
        
        - 3구간: SL = 현재가 +/- 3.5*KTR
        - 5구간: SL = 현재가 +/- 5.5*KTR
        
        Returns: (sl_price, ktr, num_levels): 손절가, KTR, 분할 레벨 수
        """
        data = df[df.index <= current_time].tail(100)
        ktr, ktr_long = self.calculate_ktr(df, current_time, session, symbol)
        
        # 레벨 수 결정: KTR > 장기평균 → 5레벨, 아니면 3레벨
        num_levels = 5 if ktr > ktr_long else 3
        
        current_price = data['close'].iloc[-1]
        
        # 손절: (레벨수 + 0.5) * KTR
        sl_distance = (num_levels + 0.5) * ktr
        
        if direction == "long":
            sl = current_price - sl_distance
        else:
            sl = current_price + sl_distance
        
        return sl, ktr, num_levels
    
    def calculate_entries(self, direction, current_price, sl_price, tick_value, account_balance, risk_percent,
                          ktr: float = None, num_levels: int = 5, entry_start_level: int = 1) -> List[EntryLevel]:
        """KTR 기준 분할 (동일손실 방식)
        
        - 진입가: 현재가에서 KTR 간격으로 배치
        - 손절: 5.5 * KTR (5구간 고정)
        - 동일손실: 각 레벨 같은 금액 손실하도록 랏수 조정
        - entry_start_level: 변동폭 클 때 3 (L3부터), 일반 1 (L1부터)
        """
        if not ktr or ktr <= 0:
            return []
        
        # 실제 진입할 레벨 수
        actual_levels = num_levels - entry_start_level + 1
        
        total_risk = account_balance * (risk_percent / 100)
        risk_per_level = total_risk / actual_levels
        
        # 현재가에서 KTR 간격으로 진입 레벨 배치
        # entry_start_level=3이면 L3=현재가, L4=현재가-KTR, L5=현재가-2*KTR
        entries = []
        for i in range(entry_start_level - 1, num_levels):
            level_num = i + 1  # L1, L2, ... L5
            level_offset = i - (entry_start_level - 1)  # 0, 1, 2, ...
            
            if direction == "long":
                entry_price = current_price - (level_offset * ktr)
            else:
                entry_price = current_price + (level_offset * ktr)
            
            # 동일손실: SL 거리 = (num_levels - i + 0.5) * ktr
            # L3: 3.5*KTR, L4: 2.5*KTR, L5: 1.5*KTR
            level_sl_distance = (num_levels - i + 0.5) * ktr
            
            if level_sl_distance * tick_value > 0:
                lots = risk_per_level / (level_sl_distance * tick_value)
            else:
                lots = 0.01
            
            lots = max(0.01, min(round(lots, 2), 10.0))
            entries.append(EntryLevel(level=i+1, price=entry_price, lots=lots))
        
        return entries
    
    def simulate_trade(self, entry_df: pd.DataFrame, big_df: pd.DataFrame, signal_time: datetime,
                       direction: str, entries: List[EntryLevel], sl_price: float,
                       tick_value: float, trend_tf: str = 'H1', fixed_tp: float = None,
                       ktr: float = 0) -> Tuple[Optional[List[EntryLevel]], datetime]:
        """거래 시뮬레이션 (KTR 기준 익절)"""
        filled_entries = []
        trailing_sl = {}
        
        future_data = entry_df[entry_df.index > signal_time]
        if len(future_data) == 0:
            return None, signal_time
        
        max_bars = min(300, len(future_data))  # 성능: 500→300 축소
        
        for i in range(max_bars):
            candle = future_data.iloc[i]
            candle_time = future_data.index[i]
            
            # BB 계산 (큰TF 기준)
            big_data = big_df[big_df.index <= candle_time].tail(self.bb_period + 5)
            if len(big_data) < self.bb_period:
                continue
            
            bb_basis = big_data['close'].rolling(self.bb_period).mean().iloc[-1]
            bb_std_val = big_data['close'].rolling(self.bb_period).std().iloc[-1]
            bb_upper = bb_basis + self.bb_std * bb_std_val
            bb_lower = bb_basis - self.bb_std * bb_std_val
            
            # 진입 체결 (v13: L1 시장가, L2+ 지정가 시뮬레이션)
            for entry in entries:
                if entry.filled:
                    continue
                
                # L1: 첫 봉에 즉시 체결
                if entry.level == 1 and i == 0:
                    entry.filled = True
                    entry.price = candle['open']  # 시장가
                    filled_entries.append(entry)
                    trailing_sl[entry.level] = sl_price
                
                # L2+: 지정가 도달 시 체결
                elif entry.level > 1:
                    if direction == "long" and candle['low'] <= entry.price:
                        entry.filled = True
                        filled_entries.append(entry)
                        trailing_sl[entry.level] = sl_price
                    elif direction == "short" and candle['high'] >= entry.price:
                        entry.filled = True
                        filled_entries.append(entry)
                        trailing_sl[entry.level] = sl_price
            
            # 청산 관리
            for entry in filled_entries:
                if entry.closed:
                    continue
                
                current_price = candle['close']
                
                # 트레일링 업데이트 (L3+, 큰TF 봉마감 시점에만)
                if entry.level >= 3 and self.is_candle_close(candle_time, trend_tf):
                    if direction == "long":
                        pnl_pct = ((current_price - entry.price) / entry.price) * 100
                    else:
                        pnl_pct = ((entry.price - current_price) / entry.price) * 100
                    
                    if pnl_pct > 0:
                        lock_move = abs(current_price - entry.price) * (self.trailing_lock / 100)
                        if direction == "long":
                            new_sl = entry.price + lock_move
                            if new_sl > trailing_sl.get(entry.level, sl_price):
                                trailing_sl[entry.level] = new_sl
                        else:
                            new_sl = entry.price - lock_move
                            if new_sl < trailing_sl.get(entry.level, sl_price):
                                trailing_sl[entry.level] = new_sl
                
                # 익절: 작은TF 기준 (entry_df 사용)
                # L1: MA60 익절
                if entry.level == 1 and not entry.closed:
                    small_data_ma = entry_df[entry_df.index <= candle_time].tail(70)
                    if len(small_data_ma) >= 60:
                        ma60 = small_data_ma['close'].rolling(60).mean().iloc[-1]
                        if direction == "long" and candle['high'] >= ma60:
                            self._close_entry(entry, ma60, 'ma60_tp', direction, tick_value)
                        elif direction == "short" and candle['low'] <= ma60:
                            self._close_entry(entry, ma60, 'ma60_tp', direction, tick_value)
                
                # L2: MA120 익절 (작은TF 기준)
                if entry.level == 2 and not entry.closed:
                    small_data_ma = entry_df[entry_df.index <= candle_time].tail(130)
                    if len(small_data_ma) >= 120:
                        ma120 = small_data_ma['close'].rolling(120).mean().iloc[-1]
                        if direction == "long" and candle['high'] >= ma120:
                            self._close_entry(entry, ma120, 'ma120_tp', direction, tick_value)
                        elif direction == "short" and candle['low'] <= ma120:
                            self._close_entry(entry, ma120, 'ma120_tp', direction, tick_value)
                
                # L3: BB 상/하단 익절 + 트레일링
                if entry.level == 3 and not entry.closed:
                    if direction == "long" and candle['high'] >= bb_upper:
                        self._close_entry(entry, bb_upper, 'bb_tp', direction, tick_value)
                    elif direction == "short" and candle['low'] <= bb_lower:
                        self._close_entry(entry, bb_lower, 'bb_tp', direction, tick_value)
                
                # L4: 피봇 R2/S2 익절 (작은TF 기준) + 트레일링
                if entry.level == 4 and not entry.closed:
                    small_data_pivot = entry_df[entry_df.index <= candle_time].tail(50)
                    if len(small_data_pivot) >= 20:
                        pivot = (small_data_pivot['high'].max() + small_data_pivot['low'].min() + small_data_pivot['close'].iloc[-1]) / 3
                        r2 = pivot + (small_data_pivot['high'].max() - small_data_pivot['low'].min())
                        s2 = pivot - (small_data_pivot['high'].max() - small_data_pivot['low'].min())
                        
                        if direction == "long" and candle['high'] >= r2:
                            self._close_entry(entry, r2, 'pivot_r2_tp', direction, tick_value)
                        elif direction == "short" and candle['low'] <= s2:
                            self._close_entry(entry, s2, 'pivot_s2_tp', direction, tick_value)
                
                # L3+: 트레일링 스탑
                if entry.level >= 3 and not entry.closed:
                    entry_sl = trailing_sl.get(entry.level, sl_price)
                    if direction == "long" and candle['low'] <= entry_sl:
                        self._close_entry(entry, entry_sl, 'trailing', direction, tick_value)
                    elif direction == "short" and candle['high'] >= entry_sl:
                        self._close_entry(entry, entry_sl, 'trailing', direction, tick_value)
                
                # 원본 SL
                if not entry.closed:
                    if direction == "long" and candle['low'] <= sl_price:
                        self._close_entry(entry, sl_price, 'sl', direction, tick_value)
                    elif direction == "short" and candle['high'] >= sl_price:
                        self._close_entry(entry, sl_price, 'sl', direction, tick_value)
            
            if filled_entries and all(e.closed for e in filled_entries):
                return filled_entries, candle_time
        
        # 타임아웃
        if filled_entries:
            exit_time = future_data.index[min(max_bars - 1, len(future_data) - 1)]
            exit_price = future_data.iloc[min(max_bars - 1, len(future_data) - 1)]['close']
            for entry in filled_entries:
                if not entry.closed:
                    self._close_entry(entry, exit_price, 'timeout', direction, tick_value)
            return filled_entries, exit_time
        
        return None, signal_time
    
    def _close_entry(self, entry, close_price, reason, direction, tick_value):
        entry.closed = True
        entry.close_price = close_price
        entry.close_reason = reason
        if direction == "long":
            entry.pnl = (close_price - entry.price) * entry.lots * tick_value
        else:
            entry.pnl = (entry.price - close_price) * entry.lots * tick_value
    
    def run(self, symbol: str, days: int = 90, use_all_tf: bool = False) -> Optional[Dict]:
        # use_all_tf=True: 전체 TF (weekly_tf_analysis용)
        # use_all_tf=False: 흑자 TF만 (기본, 없으면 스킵)
        if use_all_tf:
            tf_combos = TF_COMBINATIONS
        else:
            tf_combos = SYMBOL_TF_OVERRIDE.get(symbol, [])
            if not tf_combos:
                print(f"  흑자 TF 없음 → 스킵")
                return None
        
        print(f"\n{'='*40}")
        print(f"v13 백테스트: {symbol}")
        print(f"{'='*40}")
        
        end = datetime.now()
        start = end - timedelta(days=days)
        
        # 데이터 로드 + 캐시 초기화
        self.data_cache.clear()
        self.analysis_cache.clear()  # 성능: 분석 캐시도 초기화
        
        for trend_tf, entry_tf in tf_combos:
            self.load_data(symbol, trend_tf, start, end)
            self.load_data(symbol, entry_tf, start, end)
        
        # H1 데이터 미리 로드 (KTR 계산용 - H1 고정)
        self.load_data(symbol, 'H1', start, end)
        
        # 기준 TF (M15로 순회 - 성능 최적화)
        base_tf = 'M15'
        base_df = self.load_data(symbol, base_tf, start, end)
        if base_df is None or len(base_df) < 200:
            print("데이터 부족")
            return None
        
        # M5 데이터 미리 로드 (W패턴용)
        self.load_data(symbol, 'M5', start, end)
        
        tick_value = self.get_tick_value(symbol)
        trades = []
        tf_stats = {f"{t}+{e}": [] for t, e in tf_combos}
        entry_reason_stats = {
            'BB더블하단': [], 'BB더블상단': [],  # 강력 시그널
            'BB1하단': [], 'BB1상단': [],
            'BB2하단': [], 'BB2상단': [],
            '지지선': [], '저항선': [],
        }
        
        # 통계: 큰TF 시그널 건수
        big_tf_signal_count = 0
        small_tf_entry_count = 0
        
        running_balance = self.account_balance
        last_trade_time = start
        
        timestamps = base_df.index.tolist()
        
        for current_time in timestamps[200:]:
            # 쿨다운 (20분)
            if (current_time - last_trade_time).total_seconds() < 1200:
                continue
            
            is_weekend = current_time.weekday() >= 5
            if is_weekend and 'BTC' not in symbol:
                continue
            
            # 경제지표 체크
            is_avoid, _ = self.economic_calendar.is_high_impact_time(current_time)
            if is_avoid:
                continue
            
            # 장초반 60분 관찰 (진입 금지)
            if self.is_session_opening(current_time):
                continue
            
            # 세션 판단
            session = self.get_session(current_time)
            
            # 각 TF 조합 체크
            for trend_tf, entry_tf in tf_combos:
                big_df = self.load_data(symbol, trend_tf, start, end)
                small_df = self.load_data(symbol, entry_tf, start, end)
                
                if big_df is None or small_df is None:
                    continue
                
                # 1. 큰 TF 분석 (방향성만) - 캐시 사용
                cache_key = f"{trend_tf}_{current_time.strftime('%Y%m%d%H%M')}"
                big_analysis = self.analyze_big_tf(big_df, current_time, cache_key)
                if big_analysis is None:
                    continue
                
                # 방향 결정 (기존 김직선 전략만)
                if big_analysis.can_long:
                    direction = "long"
                    big_tf_signal_count += 1
                elif big_analysis.can_short:
                    direction = "short"
                    big_tf_signal_count += 1
                else:
                    continue
                
                # 2. 작은 TF 진입 타이밍
                small_data = small_df[small_df.index <= current_time]
                current_price = small_data['close'].iloc[-1]
                
                # 작은TF 진입 타이밍 체크
                entry_check = self.check_small_tf_entry(small_df, current_time, direction)
                if entry_check is None:
                    continue
                
                entry_reason, touch_level, entry_is_strong = entry_check
                small_tf_entry_count += 1
                
                # 세션 판단
                session = self.get_session(current_time)
                
                # 작은TF 기준 KTR 계산
                ktr, ktr_long = self.calculate_ktr(small_df, current_time, session, symbol)
                if ktr <= 0:
                    continue
                
                # 항상 5구간 고정
                num_levels = 5
                
                # 변동폭 클 때 (ktr > ktr_long) → L1,L2 스킵, L3~L5만 진입
                if ktr > ktr_long:
                    entry_start_level = 3
                else:
                    entry_start_level = 1
                
                # 손절: 5.5 * KTR (5구간 고정)
                sl_distance = 5.5 * ktr
                if direction == "long":
                    sl_price = current_price - sl_distance
                else:
                    sl_price = current_price + sl_distance
                
                # 손익비 체크 제거됨 - KTR 기준 익절 사용
                
                # v15: 비중 배율 적용 (선택 조건 개수에 따라)
                # 기본 1.0x + 선택 조건당 0.25x (최대 10%)
                risk_multiplier = big_analysis.risk_multiplier
                adjusted_risk = min(self.base_risk * risk_multiplier, 10.0)  # 최대 10%
                
                # 진입 (5구간 고정, 변동폭 클 때 L3부터)
                entries = self.calculate_entries(
                    direction, current_price, sl_price,
                    tick_value, running_balance, adjusted_risk, ktr, num_levels,
                    entry_start_level
                )
                
                if not entries:
                    continue
                
                # 디버그: 진입 상세 로그
                if self.debug:
                    print(f"  {'='*50}")
                    print(f"진입: {symbol} {direction.upper()} TF:{trend_tf}+{entry_tf}")
                    print(f"    현재가: {current_price:.5f}")
                    print(f"    손절: {sl_price:.5f}")
                    print(f"    KTR: {ktr:.5f}")
                    print(f"    비중: {risk_multiplier:.2f}x (선택{big_analysis.optional_count}개)")
                    print(f"    레벨: {len(entries)}개")
                    for e in entries:
                        print(f"      L{e.level}: {e.price:.5f} ({e.lots:.2f}랏)")
                    print(f"{'='*50}")
                
                # 시뮬레이션 (KTR 기준 익절)
                filled_entries, exit_time = self.simulate_trade(
                    small_df, big_df, current_time, direction, entries, sl_price, tick_value, trend_tf,
                    ktr=ktr
                )
                
                if filled_entries:
                    total_pnl = sum(e.pnl for e in filled_entries)
                    
                    # 분석 로그 생성
                    analysis = {
                        'big_tf': trend_tf,
                        'small_tf': entry_tf,
                        'big_tf_analysis': {
                            'trend': big_analysis.trend,
                            'bb_position': big_analysis.bb_position,
                            'signal_score': big_analysis.signal_score,
                            'signal_direction': big_analysis.signal_direction,
                            'is_strong': big_analysis.is_strong,
                            'ma22_direction': big_analysis.ma22_direction,
                            'is_counter_trend': big_analysis.is_counter_trend,
                            'is_box': big_analysis.is_box,
                        },
                        'small_tf_entry': {
                            'reason': entry_reason,
                            'touch_level': touch_level,
                            'is_strong': entry_is_strong,
                        },
                        'ktr': ktr,
                        'ktr_long': ktr_long,
                        'num_levels': num_levels,
                        'entry_start_level': entry_start_level,  # 변동폭 클 때 3
                        'high_volatility': ktr > ktr_long,
                        'sl_price': sl_price,
                        'tp_method': '작은TF 기준 (MA60, MA120, BB, 피봇)',
                    }
                    
                    trade = TradeResult(
                        entry_time=current_time,
                        exit_time=exit_time,
                        symbol=symbol,
                        direction=direction,
                        trend_tf=trend_tf,
                        entry_tf=entry_tf,
                        entry_reason=entry_reason,
                        entries=filled_entries,
                        total_pnl_usd=total_pnl,
                        analysis=analysis,
                    )
                    trades.append(trade)
                    tf_stats[f"{trend_tf}+{entry_tf}"].append(trade)
                    entry_reason_stats[entry_reason].append(trade)
                    
                    running_balance += total_pnl
                    last_trade_time = exit_time
                    
                    if running_balance <= 0:
                        break
                    
                    break  # 한 TF 조합에서 진입하면 다음 시간으로
        
        # 시그널 통계 (간소화)
        print(f"  시그널: {big_tf_signal_count} → 진입: {small_tf_entry_count} → 거래: {len(trades)}")
        
        if not trades:
            print("거래 없음")
            return None
        
        return self._calc_results(trades, tf_stats, entry_reason_stats, running_balance)
    
    def _calc_results(self, trades, tf_stats, entry_reason_stats, final_balance) -> Dict:
        def calc_stats(trade_list):
            if not trade_list:
                return {'trades': 0, 'wins': 0, 'wr': 0, 'pnl': 0, 'pf': 0}
            
            wins = [t for t in trade_list if t.total_pnl_usd > 0]
            losses = [t for t in trade_list if t.total_pnl_usd < 0]
            gross_profit = sum(t.total_pnl_usd for t in wins) if wins else 0
            gross_loss = abs(sum(t.total_pnl_usd for t in losses)) if losses else 1
            
            return {
                'trades': len(trade_list),
                'wins': len(wins),
                'wr': len(wins) / len(trade_list) * 100 if trade_list else 0,
                'pnl': sum(t.total_pnl_usd for t in trade_list),
                'pf': gross_profit / gross_loss if gross_loss > 0 else 0
            }
        
        total = calc_stats(trades)
        
        # MDD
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
        
        print(f"  {total['trades']}거래 | 승률 {total['wr']:.1f}% | ${total['pnl']:.0f} | PF {total['pf']:.2f} | MDD {max_dd:.1f}%")
        
        tf_results = {}
        for tf_key, tf_trades in tf_stats.items():
            tf_results[tf_key] = calc_stats(tf_trades)
        
        reason_results = {}
        for reason, reason_trades in entry_reason_stats.items():
            reason_results[reason] = calc_stats(reason_trades)
        
        return {
            'total': total,
            'tf_stats': tf_results,
            'entry_reason_stats': reason_results,
            'max_drawdown': max_dd,
            'trades': trades,  # 상세 분석용
        }
    
    def save_trades_json(self, trades: List[TradeResult], symbol: str, output_dir: str = "backtest_trades"):
        """백테스트 거래 로그를 JSON으로 저장"""
        import os
        import json
        
        os.makedirs(output_dir, exist_ok=True)
        today = datetime.now().strftime("%Y-%m-%d")
        filepath = os.path.join(output_dir, f"backtest_{symbol}_{today}.json")
        
        trades_data = []
        for i, trade in enumerate(trades):
            # 엔트리 정보
            entries_data = []
            for e in trade.entries:
                entries_data.append({
                    'level': e.level,
                    'price': e.price,
                    'lots': e.lots,
                    'filled': e.filled,
                    'close_price': e.close_price,
                    'close_reason': e.close_reason,
                    'pnl': e.pnl,
                })
            
            trade_data = {
                'id': i + 1,
                'symbol': trade.symbol,
                'direction': trade.direction,
                'entry_time': trade.entry_time.isoformat(),
                'exit_time': trade.exit_time.isoformat(),
                'tf': f"{trade.trend_tf}+{trade.entry_tf}",
                'reason': trade.entry_reason,
                'entries': entries_data,
                'total_pnl': trade.total_pnl_usd,
                'analysis': trade.analysis,
            }
            trades_data.append(trade_data)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(trades_data, f, ensure_ascii=False, indent=2)
        
        print(f" 거래 로그 저장: {filepath} ({len(trades_data)}건)")
        return filepath


def run_v13():
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    symbols = [
        "NAS100",
        "XAUUSD",
        "BTCUSD",
        # 기존
        "USOUSD",   # 원유
        "EURUSD",   # FX
    ]
    
    days = 90
    
    # --all 옵션 확인
    use_all_tf_flag = "--all" in sys.argv
    
    print("="*50)
    print("v15 백테스트 (비중 동적 조절)")
    print(f"진입: {'전체 TF 조합' if use_all_tf_flag else '흑자TF만 (tf_override.json)'}")
    print("필수: 더(BB) + 지(지지/저항) + 추(추세)")
    print("비중: 7% + 선택조건당 +1.75% (최대 10%)")
    print("필터: ADX>=25 + 역추세금지")
    print("익절: MA60 → MA120 → BB → 피봇 → 트레일링")
    print("="*50)
    
    results = {}
    
    # debug=True로 상세 로그 출력
    # --save로 거래 로그 JSON 저장
    debug_mode = "--debug" in sys.argv
    save_mode = "--save" in sys.argv
    
    # --all 옵션: 전체 TF 조합 테스트
    use_all_tf = "--all" in sys.argv
    
    for symbol in symbols:
        mt5.symbol_select(symbol, True)
        bt = BacktesterV13(debug=debug_mode)
        r = bt.run(symbol, days, use_all_tf=use_all_tf)
        if r:
            results[symbol] = r
            
            # 거래 로그 저장
            if save_mode and r.get('trades'):
                bt.save_trades_json(r['trades'], symbol)
    
    print("\n" + "="*70)
    print("v13 요약")
    print("="*70)
    
    total_pnl = 0
    total_trades = 0
    for symbol, r in results.items():
        t = r['total']
        print(f"{symbol}: {t['trades']}거래 | 승률 {t['wr']:.1f}% | ${t['pnl']:+.0f} | PF {t['pf']:.2f} | MDD {r['max_drawdown']:.1f}%")
        total_pnl += t['pnl']
    
    # TF 조합별 결과 (심볼별)
    print("\n" + "="*70)
    print("TF 조합별 성과 (거래 1건 이상)")
    print("="*70)
    
    for symbol, r in results.items():
        tf_stats = r.get('tf_stats', {})
        # 거래 있는 TF만 필터링 + PnL 순 정렬
        active_tfs = [(tf, s) for tf, s in tf_stats.items() if s['trades'] > 0]
        if not active_tfs:
            continue
        
        active_tfs.sort(key=lambda x: x[1]['pnl'], reverse=True)
        
        print(f"\n[{symbol}]")
        for tf, s in active_tfs:
            pnl_sign = "+" if s['pnl'] >= 0 else ""
            print(f"  {tf}: {s['trades']}거래 | 승률 {s['wr']:.0f}% | ${pnl_sign}{s['pnl']:.0f} | PF {s['pf']:.2f}")
        total_trades += t['trades']
    
    print("-"*70)
    print(f"총합: {total_trades}거래 | ${total_pnl:+.0f}")
    
    mt5.shutdown()


if __name__ == "__main__":
    run_v13()
