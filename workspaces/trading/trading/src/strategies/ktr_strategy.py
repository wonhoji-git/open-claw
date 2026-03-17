"""
김직선 KTR 전략 v17 (단일 TF, 6구간)

버전 히스토리:
- v16: 기본 KTR (더+지+추, 7점 스코어)
- v17: 김직선 캔들 분석 통합 (옵션)

전략:
- 시그널: 더(BB) + 지(지지/저항) + 추(추세) 동시 충족
- [옵션] 김직선 조건: 갭, 깔끔봉, 장대봉, 꼬리반전, 매집돌파
- 6구간 분할 진입 (KTR 간격)
- L5 체결 시 breakeven (약익절)
- L6 트레일링 (50% 락인)
- tf_override.json에서 심볼별 TF 로드
"""
import os
import json
import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime
from typing import Optional, Dict, List, Tuple
from dataclasses import dataclass

from .base import BaseStrategy, TradeSignal


TF_MAP = {
    'M1': mt5.TIMEFRAME_M1, 'M5': mt5.TIMEFRAME_M5, 'M15': mt5.TIMEFRAME_M15,
    'M30': mt5.TIMEFRAME_M30, 'H1': mt5.TIMEFRAME_H1, 'H2': mt5.TIMEFRAME_H2,
    'H4': mt5.TIMEFRAME_H4, 'D1': mt5.TIMEFRAME_D1, 'W1': mt5.TIMEFRAME_W1,
}

TICK_VALUES = {
    'NAS100': 1.0, 'BTCUSD': 1.0, 'XAUUSD': 100.0,
    'EURUSD': 100000.0, 'USOUSD': 10.0,
}


def load_tf_override() -> Dict[str, List[str]]:
    """tf_override.json에서 심볼별 TF 로드"""
    override_file = os.path.join(os.path.dirname(__file__), '..', '..', 'tf_override.json')
    
    # 기본값
    default = {
        'NAS100': ['M15', 'H1', 'H2', 'H4'],
        'XAUUSD': ['M5', 'M15', 'H1', 'H2', 'H4'],
        'BTCUSD': ['M15', 'H1'],
        'USOUSD': ['H1', 'M15', 'H4', 'H2'],
        'EURUSD': ['M5', 'H2', 'M15', 'H4', 'H1'],
    }
    
    if not os.path.exists(override_file):
        return default
    
    try:
        with open(override_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data.get('override', default)
    except Exception as e:
        print(f"[KTR] tf_override.json 로드 실패: {e}")
        return default


def load_ktr_config() -> Dict:
    """ktr_config.json 로드 (김직선 옵션 포함)"""
    config_file = os.path.join(os.path.dirname(__file__), '..', '..', 'ktr_config.json')
    
    # 기본값 (김직선 OFF = 안전한 기본값)
    default = {
        'use_kimjikson': False,  # 김직선 조건 사용 여부
        'kimjikson_min_score': 4,  # 김직선 적용 시 최소 점수
        'version': 'v16',  # 현재 버전
    }
    
    if not os.path.exists(config_file):
        return default
    
    try:
        with open(config_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        # 누락된 키 기본값으로 채우기
        for key, val in default.items():
            if key not in data:
                data[key] = val
        return data
    except Exception as e:
        print(f"[KTR] ktr_config.json 로드 실패: {e}")
        return default


class KTRStrategy(BaseStrategy):
    """김직선 KTR 전략 v17 - 봉마감 시점 체크 + 김직선 캔들 분석"""
    
    VERSION = "v17"
    
    def __init__(self, enabled: bool = True):
        super().__init__("KTR", enabled)
        self.num_levels = 6
        self.risk_percent = 7.0
        self.trailing_lock = 0.5  # 50%
        self.breakeven_target = 0.002  # 0.2%
        self.tf_override = load_tf_override()
        
        # 김직선 설정 로드
        ktr_config = load_ktr_config()
        self.use_kimjikson = ktr_config.get('use_kimjikson', False)
        self.kimjikson_min_score = ktr_config.get('kimjikson_min_score', 4)
        self.version = ktr_config.get('version', 'v16')
        
        self._last_signal_data: Dict[str, Dict] = {}
        self._last_checked: Dict[str, datetime] = {}
        self._last_scan_failures: List[Dict] = []
        
        if self.use_kimjikson:
            print(f"[KTR] 김직선 모드 활성화 (min_score: {self.kimjikson_min_score})")
        else:
            print(f"[KTR] 기본 모드 (v16 호환)")
    
    def get_scan_failures(self) -> List[Dict]:
        """마지막 스캔 실패 정보 반환 및 클리어"""
        failures = self._last_scan_failures.copy()
        self._last_scan_failures.clear()
        return failures
    
    def is_tf_close(self, current_time: datetime, tf: str) -> bool:
        """TF 봉마감 시점인지 체크 (1분 여유)"""
        minute = current_time.minute
        hour = current_time.hour
        
        if tf == 'M5':
            return minute % 5 == 0
        elif tf == 'M15':
            return minute % 15 == 0
        elif tf == 'M30':
            return minute % 30 == 0
        elif tf == 'H1':
            return minute == 0
        elif tf == 'H2':
            return hour % 2 == 0 and minute == 0
        elif tf == 'H4':
            return hour % 4 == 0 and minute == 0
        elif tf == 'D1':
            return hour == 0 and minute == 0
        return minute == 0
    
    def should_check_tf(self, symbol: str, tf: str, current_time: datetime) -> bool:
        """해당 TF를 체크해야 하는지 (중복 방지)"""
        key = f"{symbol}_{tf}"
        
        if not self.is_tf_close(current_time, tf):
            return False
        
        if key in self._last_checked:
            last = self._last_checked[key]
            tf_minutes = {'M5': 5, 'M15': 15, 'M30': 30, 'H1': 60, 'H2': 120, 'H4': 240, 'D1': 1440}
            interval = tf_minutes.get(tf, 60)
            if (current_time - last).total_seconds() < interval * 60:
                return False
        
        self._last_checked[key] = current_time
        return True
    
    def get_tick_value(self, symbol: str) -> float:
        for key, val in TICK_VALUES.items():
            if key in symbol.upper():
                return val
        return 1.0
    
    def get_ohlcv(self, symbol: str, tf_str: str, bars: int = 200) -> Optional[pd.DataFrame]:
        """OHLCV 데이터 로드"""
        tf = TF_MAP.get(tf_str, mt5.TIMEFRAME_M5)
        rates = mt5.copy_rates_from_pos(symbol, tf, 0, bars)
        if rates is None or len(rates) < 50:
            return None
        
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.set_index('time')
        return df
    
    # ==================== 기존 KTR 조건 (v16) ====================
    
    def check_bb_touch(self, df: pd.DataFrame) -> Tuple[bool, str]:
        """더: BB1(20,2,close) or BB2(4,4,open) 터치 - 완성된 캔들 기준"""
        if len(df) < 21:
            return False, "none"
        
        completed = df.iloc[-2]
        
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
        
        bb1_u, bb1_l = bb1_upper.iloc[-2], bb1_lower.iloc[-2]
        bb2_u, bb2_l = bb2_upper.iloc[-2], bb2_lower.iloc[-2]
        
        touch_lower = completed['low'] <= bb1_l or completed['low'] <= bb2_l
        touch_upper = completed['high'] >= bb1_u or completed['high'] >= bb2_u
        
        if touch_lower:
            return True, "long"
        elif touch_upper:
            return True, "short"
        
        return False, "none"
    
    def check_sr(self, df: pd.DataFrame) -> Tuple[bool, str, float]:
        """지: 지지/저항 레벨 근처 - 완성된 캔들 기준"""
        if len(df) < 31:
            return False, "none", 0
        
        completed = df.iloc[-2]
        recent = df.iloc[-31:-1]
        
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
        
        tolerance = completed['close'] * 0.005
        
        for support in support_levels:
            if abs(completed['low'] - support) < tolerance:
                return True, "long", support
        
        for resistance in resistance_levels:
            if abs(completed['high'] - resistance) < tolerance:
                return True, "short", resistance
        
        return False, "none", 0
    
    def check_trend(self, df: pd.DataFrame) -> Tuple[bool, str]:
        """추: 추세 (MA20 방향만) - 완성된 캔들 기준"""
        if len(df) < 26:
            return False, "none"
        
        ma20 = df['close'].rolling(20).mean()
        
        current_ma = ma20.iloc[-2]
        prev_ma = ma20.iloc[-11] if len(ma20) > 11 else ma20.iloc[0]
        
        if current_ma > prev_ma:
            return True, "long"
        elif current_ma < prev_ma:
            return True, "short"
        
        return False, "none"
    
    def check_candle_pattern(self, df: pd.DataFrame) -> Tuple[bool, str]:
        """캔: 캔들 패턴 (망치형/도지형) - 완성된 캔들 기준"""
        if len(df) < 6:
            return False, "none"
        
        completed = df.iloc[-2]
        body = abs(completed['close'] - completed['open'])
        total_range = completed['high'] - completed['low']
        
        if total_range == 0:
            return False, "none"
        
        body_ratio = body / total_range
        upper_wick = completed['high'] - max(completed['open'], completed['close'])
        lower_wick = min(completed['open'], completed['close']) - completed['low']
        
        is_doji = body_ratio < 0.1
        is_hammer = (lower_wick > body * 2) and (upper_wick < body * 0.5)
        is_inverted_hammer = (upper_wick > body * 2) and (lower_wick < body * 0.5)
        
        if is_doji:
            if completed['close'] < df['close'].iloc[-7:-2].mean():
                return True, "long"
            else:
                return True, "short"
        elif is_hammer:
            return True, "long"
        elif is_inverted_hammer:
            return True, "short"
        
        return False, "none"
    
    def check_ma_alignment(self, df: pd.DataFrame) -> Tuple[bool, str]:
        """이: 이평선 배열 (MA5 > MA20 > MA60) - 완성된 캔들 기준"""
        if len(df) < 62:
            return False, "none"
        
        ma5 = df['close'].rolling(5).mean().iloc[-2]
        ma20 = df['close'].rolling(20).mean().iloc[-2]
        ma60 = df['close'].rolling(60).mean().iloc[-2]
        
        if ma5 > ma20 > ma60:
            return True, "long"
        elif ma5 < ma20 < ma60:
            return True, "short"
        
        return False, "none"
    
    def check_divergence(self, df: pd.DataFrame) -> Tuple[bool, str]:
        """격: 이격도 (MA20 대비 ±3%) - 완성된 캔들 기준"""
        if len(df) < 22:
            return False, "none"
        
        completed = df.iloc[-2]
        ma20 = df['close'].rolling(20).mean().iloc[-2]
        
        if ma20 == 0:
            return False, "none"
        
        divergence = (completed['close'] - ma20) / ma20 * 100
        
        if divergence <= -3:
            return True, "long"
        elif divergence >= 3:
            return True, "short"
        
        return False, "none"
    
    def check_breakout(self, df: pd.DataFrame) -> Tuple[bool, str]:
        """깨: 돌파 (최근 고/저점 돌파) - 완성된 캔들 기준"""
        if len(df) < 22:
            return False, "none"
        
        completed = df.iloc[-2]
        recent = df.iloc[-21:-2]
        
        recent_high = recent['high'].max()
        recent_low = recent['low'].min()
        
        if completed['close'] > recent_high:
            return True, "long"
        elif completed['close'] < recent_low:
            return True, "short"
        
        return False, "none"
    
    # ==================== 김직선 조건 (v17 신규) ====================
    
    def check_gap(self, df: pd.DataFrame) -> Tuple[int, str]:
        """
        [김직선] 갭 체크: 금일 시가 vs 전일 종가
        - 갭상 (시가 > 전일종가): 롱 +1
        - 갭하 (시가 < 전일종가): 숏 +1
        """
        if len(df) < 3:
            return 0, "none"
        
        # 완성된 캔들 기준
        today = df.iloc[-2]
        yesterday = df.iloc[-3]
        
        gap_size = today['open'] - yesterday['close']
        gap_pct = abs(gap_size / yesterday['close']) * 100
        
        # 0.1% 이상 갭만 인정
        if gap_pct < 0.1:
            return 0, "none"
        
        if gap_size > 0:
            return 1, "long"
        else:
            return 1, "short"
    
    def check_clean_candle(self, df: pd.DataFrame) -> Tuple[int, str]:
        """
        [김직선] 깔끔한 봉: 시가=저가(양봉) 또는 시가=고가(음봉)
        - 마켓메이커 단독 의도 = 반대 의견 없음
        """
        if len(df) < 2:
            return 0, "none"
        
        last = df.iloc[-2]  # 완성된 캔들
        candle_range = last['high'] - last['low']
        
        if candle_range == 0:
            return 0, "none"
        
        is_bullish = last['close'] > last['open']
        lower_wick = last['open'] - last['low'] if is_bullish else last['close'] - last['low']
        upper_wick = last['high'] - last['close'] if is_bullish else last['high'] - last['open']
        
        lower_wick_pct = lower_wick / candle_range
        upper_wick_pct = upper_wick / candle_range
        
        # 아래꼬리 5% 미만 + 양봉 = 강력 롱
        if is_bullish and lower_wick_pct < 0.05:
            return 1, "long"
        
        # 위꼬리 5% 미만 + 음봉 = 강력 숏
        if not is_bullish and upper_wick_pct < 0.05:
            return 1, "short"
        
        return 0, "none"
    
    def check_big_candle(self, df: pd.DataFrame) -> Tuple[int, str]:
        """
        [김직선] 장대봉: 평균 변동성의 1.5배 이상 = 달러 주머니 캔들
        - 마켓메이커가 만든 강력한 방향성
        """
        if len(df) < 22:
            return 0, "none"
        
        last = df.iloc[-2]  # 완성된 캔들
        candle_range = last['high'] - last['low']
        avg_range = (df['high'].iloc[-22:-2] - df['low'].iloc[-22:-2]).mean()
        
        if candle_range < avg_range * 1.5:
            return 0, "none"
        
        if last['close'] > last['open']:
            return 1, "long"
        elif last['close'] < last['open']:
            return 1, "short"
        
        return 0, "none"
    
    def check_tail_reversal(self, df: pd.DataFrame) -> Tuple[int, str]:
        """
        [김직선] 꼬리 반전: 50% 이상 되돌린 캔들 (망치형/역망치형)
        - 5한막 캔들 패턴
        """
        if len(df) < 2:
            return 0, "none"
        
        last = df.iloc[-2]  # 완성된 캔들
        candle_range = last['high'] - last['low']
        
        if candle_range == 0:
            return 0, "none"
        
        body = abs(last['close'] - last['open'])
        lower_wick = min(last['open'], last['close']) - last['low']
        upper_wick = last['high'] - max(last['open'], last['close'])
        
        # 긴 아래꼬리 (전체의 50% 이상) = 롱 신호
        if lower_wick >= candle_range * 0.5 and lower_wick > body:
            return 1, "long"
        
        # 긴 윗꼬리 (전체의 50% 이상) = 숏 신호
        if upper_wick >= candle_range * 0.5 and upper_wick > body:
            return 1, "short"
        
        return 0, "none"
    
    def check_consolidation_breakout(self, df: pd.DataFrame) -> Tuple[int, str]:
        """
        [김직선] 매집 돌파: 횡보 후 장대봉
        - 작은 봉 5개 이상 후 평균의 2배 이상 장대봉
        """
        if len(df) < 12:
            return 0, "none"
        
        last = df.iloc[-2]  # 완성된 캔들
        prev_5 = df.iloc[-7:-2]  # 직전 5봉
        
        prev_ranges = prev_5['high'] - prev_5['low']
        avg_prev_range = prev_ranges.mean()
        
        current_range = last['high'] - last['low']
        
        full_avg = (df['high'].iloc[-22:-2] - df['low'].iloc[-22:-2]).mean()
        is_consolidation = avg_prev_range < full_avg * 0.7
        is_breakout = current_range >= avg_prev_range * 2
        
        if is_consolidation and is_breakout:
            if last['close'] > last['open']:
                return 2, "long"  # 매집 돌파는 2점
            else:
                return 2, "short"
        
        return 0, "none"
    
    # ==================== 스코어 계산 ====================
    
    def calculate_score(self, df: pd.DataFrame) -> Tuple[int, str, str]:
        """
        스코어 계산
        - v16 기본: 더+지+추 (3점) + 캔+이+격+깨 (4점) = 최대 7점
        - v17 김직선: 위 + 갭+깔끔+장대+꼬리+돌파 (6점) = 최대 13점
        
        Returns: (score, direction, signals_str)
        """
        bb_ok, bb_dir = self.check_bb_touch(df)
        sr_ok, sr_dir, _ = self.check_sr(df)
        trend_ok, trend_dir = self.check_trend(df)
        
        # 필수 조건 체크 (더+지+추)
        if not (bb_ok and sr_ok and trend_ok):
            return 0, "none", ""
        
        if not (bb_dir == sr_dir == trend_dir):
            return 0, "none", ""
        
        direction = bb_dir
        signals = ['더', '지', '추']
        score = 3
        
        # v16 기본 추가 스코어
        candle_ok, candle_dir = self.check_candle_pattern(df)
        if candle_ok and candle_dir == direction:
            signals.append('캔')
            score += 1
        
        ma_ok, ma_dir = self.check_ma_alignment(df)
        if ma_ok and ma_dir == direction:
            signals.append('이')
            score += 1
        
        div_ok, div_dir = self.check_divergence(df)
        if div_ok and div_dir == direction:
            signals.append('격')
            score += 1
        
        break_ok, break_dir = self.check_breakout(df)
        if break_ok and break_dir == direction:
            signals.append('깨')
            score += 1
        
        # v17 김직선 추가 스코어 (옵션이 켜져있을 때만)
        if self.use_kimjikson:
            gap_score, gap_dir = self.check_gap(df)
            if gap_score > 0 and gap_dir == direction:
                signals.append('갭')
                score += gap_score
            
            clean_score, clean_dir = self.check_clean_candle(df)
            if clean_score > 0 and clean_dir == direction:
                signals.append('깔끔')
                score += clean_score
            
            big_score, big_dir = self.check_big_candle(df)
            if big_score > 0 and big_dir == direction:
                signals.append('장대')
                score += big_score
            
            tail_score, tail_dir = self.check_tail_reversal(df)
            if tail_score > 0 and tail_dir == direction:
                signals.append('꼬리')
                score += tail_score
            
            breakout_score, breakout_dir = self.check_consolidation_breakout(df)
            if breakout_score > 0 and breakout_dir == direction:
                signals.append('돌파')
                score += breakout_score
        
        return score, direction, ','.join(signals)
    
    def get_weight_multiplier(self, score: int) -> float:
        """스코어에 따른 비중 배수"""
        if self.use_kimjikson:
            # 김직선 모드: 4점 기준, 더 높은 배수
            if score <= 4:
                return 1.0
            elif score == 5:
                return 1.2
            elif score == 6:
                return 1.4
            elif score == 7:
                return 1.6
            elif score == 8:
                return 1.8
            else:  # 9점 이상
                return 2.0
        else:
            # v16 기본 모드
            if score <= 3:
                return 1.0
            elif score == 4:
                return 1.2
            elif score == 5:
                return 1.4
            elif score == 6:
                return 1.6
            else:
                return 1.8
    
    def check_signal(self, df: pd.DataFrame) -> Tuple[str, str]:
        """시그널: 더 + 지 + 추 모두 같은 방향"""
        bb_ok, bb_dir = self.check_bb_touch(df)
        sr_ok, sr_dir, _ = self.check_sr(df)
        trend_ok, trend_dir = self.check_trend(df)
        
        if bb_ok and sr_ok and trend_ok:
            if bb_dir == sr_dir == trend_dir:
                return bb_dir, "더+지+추"
        
        return "none", ""
    
    def calculate_ktr(self, df: pd.DataFrame) -> Tuple[float, float]:
        """KTR 계산 (20봉 평균) + 장기평균 (50봉)"""
        if len(df) < 20:
            ktr = (df['high'] - df['low']).mean() if len(df) > 0 else 30
            return ktr, ktr
        
        ranges = df['high'].tail(20) - df['low'].tail(20)
        ktr = ranges.mean()
        
        if len(df) >= 50:
            ranges_long = df['high'].tail(50) - df['low'].tail(50)
            ktr_long = ranges_long.mean()
        else:
            ktr_long = ktr
        
        return ktr, ktr_long
    
    def scan(self, symbol: str, current_time: datetime) -> Optional[TradeSignal]:
        """시그널 스캔 (심볼별 TF 순회) - 봉마감 시점에만 체크"""
        if not self.enabled:
            return None
        
        if not self.can_trade(symbol, current_time):
            return None
        
        tfs = self.tf_override.get(symbol, ['M15', 'H1'])
        tick_value = self.get_tick_value(symbol)
        
        for tf in tfs:
            if not self.should_check_tf(symbol, tf, current_time):
                continue
            
            df = self.get_ohlcv(symbol, tf, 200)
            if df is None or len(df) < 62:
                continue
            
            # 스코어 계산
            score, direction, signals = self.calculate_score(df)
            
            # 최소 점수 체크
            min_score = self.kimjikson_min_score if self.use_kimjikson else 3
            if score < min_score:
                # 스캔 실패 정보 저장
                bb_ok, bb_dir = self.check_bb_touch(df)
                sr_ok, sr_dir, _ = self.check_sr(df)
                trend_ok, trend_dir = self.check_trend(df)
                
                if not bb_ok:
                    reason = "BB 미터치"
                elif not sr_ok:
                    reason = "SR 미근접"
                elif not trend_ok:
                    reason = "추세 불명확"
                elif not (bb_dir == sr_dir == trend_dir):
                    reason = f"방향 불일치 (BB:{bb_dir}, SR:{sr_dir}, 추세:{trend_dir})"
                else:
                    reason = f"점수 미달 ({score} < {min_score})"
                
                self._last_scan_failures.append({
                    'symbol': symbol,
                    'tf': tf,
                    'conditions': {
                        'bb': {'ok': bb_ok, 'dir': bb_dir},
                        'sr': {'ok': sr_ok, 'dir': sr_dir},
                        'trend': {'ok': trend_ok, 'dir': trend_dir},
                    },
                    'reason': reason,
                    'score': score,
                })
                continue
            
            current_price = df['close'].iloc[-1]
            ktr, ktr_long = self.calculate_ktr(df)
            
            if ktr <= 0:
                continue
            
            weight_mult = self.get_weight_multiplier(score)
            
            # 손절가 (6.5 * KTR)
            sl_distance = 6.5 * ktr
            if direction == "long":
                sl = current_price - sl_distance
            else:
                sl = current_price + sl_distance
            
            # 익절
            ma60 = df['close'].tail(60).mean() if len(df) >= 60 else df['close'].mean()
            recent_high = df['high'].tail(30).max()
            recent_low = df['low'].tail(30).min()
            
            if direction == "long":
                if ma60 > current_price:
                    tp = ma60
                elif recent_high > current_price:
                    tp = recent_high
                else:
                    tp = current_price + 3 * ktr
            else:
                if ma60 < current_price:
                    tp = ma60
                elif recent_low < current_price:
                    tp = recent_low
                else:
                    tp = current_price - 3 * ktr
            
            self._last_signal_data[symbol] = {
                'ktr': ktr,
                'ktr_long': ktr_long,
                'tick_value': tick_value,
                'direction': direction,
                'current_price': current_price,
                'score': score,
                'weight_mult': weight_mult,
            }
            
            # 시그널 상세 정보
            completed = df.iloc[-2]
            
            bb1_basis = df['close'].rolling(20).mean().iloc[-2]
            bb1_std = df['close'].rolling(20).std().iloc[-2]
            bb1_upper = bb1_basis + 2 * bb1_std
            bb1_lower = bb1_basis - 2 * bb1_std
            bb1_width = (bb1_upper - bb1_lower) / bb1_basis * 100
            
            bb2_basis = df['open'].rolling(4).mean().iloc[-2]
            bb2_std = df['open'].rolling(4).std().iloc[-2]
            bb2_upper = bb2_basis + 4 * bb2_std
            bb2_lower = bb2_basis - 4 * bb2_std
            
            bb_ok, bb_dir = self.check_bb_touch(df)
            sr_ok, sr_dir, sr_level = self.check_sr(df)
            trend_ok, trend_dir = self.check_trend(df)
            
            ma5 = df['close'].rolling(5).mean().iloc[-2] if len(df) >= 7 else 0
            ma20 = df['close'].rolling(20).mean().iloc[-2] if len(df) >= 22 else 0
            ma60_val = df['close'].rolling(60).mean().iloc[-2] if len(df) >= 62 else 0
            ma120 = df['close'].rolling(120).mean().iloc[-2] if len(df) >= 122 else 0
            
            signal_details = {
                'version': self.VERSION,
                'use_kimjikson': self.use_kimjikson,
                'candle': {
                    'open': round(completed['open'], 2),
                    'high': round(completed['high'], 2),
                    'low': round(completed['low'], 2),
                    'close': round(completed['close'], 2),
                },
                'bb1': {
                    'upper': round(bb1_upper, 2),
                    'basis': round(bb1_basis, 2),
                    'lower': round(bb1_lower, 2),
                    'width_pct': round(bb1_width, 2),
                },
                'bb2': {
                    'upper': round(bb2_upper, 2),
                    'basis': round(bb2_basis, 2),
                    'lower': round(bb2_lower, 2),
                },
                'sr': {
                    'direction': sr_dir,
                    'level': round(sr_level, 2) if sr_level else 0,
                },
                'ma': {
                    'ma5': round(ma5, 2),
                    'ma20': round(ma20, 2),
                    'ma60': round(ma60_val, 2),
                    'ma120': round(ma120, 2),
                },
                'ktr_detail': {
                    'ktr': round(ktr, 2),
                    'ktr_long': round(ktr_long, 2),
                    'volatility': 'high' if ktr > ktr_long else 'normal',
                },
                'score_detail': {
                    'total': score,
                    'signals': signals,
                    'weight_mult': weight_mult,
                },
            }
            
            # 김직선 상세 정보 추가
            if self.use_kimjikson:
                gap_score, gap_dir = self.check_gap(df)
                clean_score, clean_dir = self.check_clean_candle(df)
                big_score, big_dir = self.check_big_candle(df)
                tail_score, tail_dir = self.check_tail_reversal(df)
                breakout_score, breakout_dir = self.check_consolidation_breakout(df)
                
                signal_details['kimjikson'] = {
                    'gap': {'score': gap_score, 'dir': gap_dir},
                    'clean_candle': {'score': clean_score, 'dir': clean_dir},
                    'big_candle': {'score': big_score, 'dir': big_dir},
                    'tail_reversal': {'score': tail_score, 'dir': tail_dir},
                    'consolidation_breakout': {'score': breakout_score, 'dir': breakout_dir},
                }
            
            return TradeSignal(
                symbol=symbol,
                direction=direction,
                entry_price=current_price,
                sl_price=sl,
                tp_price=tp,
                strategy=self.name,
                reason=f"{signals} [{tf}]",
                tf=tf,
                is_strong=score >= (5 if self.use_kimjikson else 5),
                extra={
                    'ktr': ktr,
                    'ktr_long': ktr_long,
                    'high_volatility': ktr > ktr_long,
                    'score': score,
                    'signals': signals,
                    'weight_mult': weight_mult,
                    'signal_details': signal_details,
                    'big_tf_analysis': {
                        'signals': signals,
                        'signal_count': score,
                        'trend': direction,
                    }
                }
            )
        
        return None
    
    def get_entries(self, signal: TradeSignal, balance: float, risk_pct: float,
                    symbol_weight: float = 100.0) -> List[Dict]:
        """6구간 분할 진입 계산 (스코어 비중 적용)"""
        symbol = signal.symbol
        
        data = self._last_signal_data.get(symbol, {})
        ktr = data.get('ktr', 0)
        ktr_long = data.get('ktr_long', ktr)
        tick_value = data.get('tick_value', 1.0)
        weight_mult = data.get('weight_mult', 1.0)
        direction = signal.direction
        current_price = signal.entry_price
        
        if ktr <= 0:
            return []
        
        high_volatility = ktr > ktr_long
        start_level = 3 if high_volatility else 1
        
        actual_levels = self.num_levels - start_level + 1
        
        adjusted_risk = risk_pct * (symbol_weight / 100.0) * weight_mult
        total_risk = balance * (adjusted_risk / 100)
        risk_per_level = total_risk / actual_levels
        
        entries = []
        for i in range(start_level - 1, self.num_levels):
            level_num = i + 1
            level_offset = i - (start_level - 1)
            
            if direction == "long":
                entry_price = current_price - (level_offset * ktr)
            else:
                entry_price = current_price + (level_offset * ktr)
            
            sl_distance = (self.num_levels - i + 0.5) * ktr
            
            if sl_distance * tick_value > 0:
                lots = risk_per_level / (sl_distance * tick_value)
            else:
                lots = 0.01
            
            lots = max(0.01, min(round(lots, 2), 10.0))
            
            entries.append({
                'level': level_num,
                'price': round(entry_price, 5),
                'lots': lots,
            })
        
        return entries
    
    def get_tp_levels(self, df: pd.DataFrame, entry_price: float, direction: str) -> Dict:
        """레벨별 익절 타겟"""
        ma60 = df['close'].tail(60).mean() if len(df) >= 60 else df['close'].mean()
        ma120 = df['close'].tail(120).mean() if len(df) >= 120 else ma60
        
        bb_data = df.tail(25)
        bb_basis = bb_data['close'].rolling(20).mean().iloc[-1] if len(bb_data) >= 20 else bb_data['close'].mean()
        bb_std = bb_data['close'].rolling(20).std().iloc[-1] if len(bb_data) >= 20 else bb_data['close'].std()
        bb_upper = bb_basis + 2 * bb_std
        bb_lower = bb_basis - 2 * bb_std
        
        pivot_data = df.tail(20)
        pivot = (pivot_data['high'].max() + pivot_data['low'].min() + pivot_data['close'].iloc[-1]) / 3
        r2 = pivot + (pivot_data['high'].max() - pivot_data['low'].min())
        s2 = pivot - (pivot_data['high'].max() - pivot_data['low'].min())
        
        recent_high = df['high'].tail(50).max()
        recent_low = df['low'].tail(50).min()
        
        if direction == "long":
            return {
                'L1': ma60 if ma60 > entry_price else None,
                'L2': ma120 if ma120 > entry_price else None,
                'L3': bb_upper if bb_upper > entry_price else None,
                'L4': r2 if r2 > entry_price else None,
                'L5': recent_high if recent_high > entry_price else None,
                'L6': 'trailing',
            }
        else:
            return {
                'L1': ma60 if ma60 < entry_price else None,
                'L2': ma120 if ma120 < entry_price else None,
                'L3': bb_lower if bb_lower < entry_price else None,
                'L4': s2 if s2 < entry_price else None,
                'L5': recent_low if recent_low < entry_price else None,
                'L6': 'trailing',
            }
