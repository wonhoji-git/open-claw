"""
김직선 KTR 실거래 봇 v3.0 - 멀티 TF 조합

v3 새 기능:
✓ 5개 TF 조합 동시 체크
  - D1+H1, D1+H2, H1+M15, H1+M5, H1+M1
✓ 어느 조합에서든 시그널 발생하면 진입
✓ 중복 진입 방지 (심볼당 1포지션)

기존 v2 기능 유지:
✓ KTR 분할 진입
✓ 부분 익절/트레일링
✓ 경제지표 회피
✓ SL 안전장치
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import time
import requests
import os
import json
import logging
from datetime import datetime, timedelta, time as dtime
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Tuple
from enum import Enum

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler('bot.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

import sys
sys.path.append('src')
from strategy.detector import KimJikseonDetector, Signal
from data.economic_calendar import EconomicCalendar
from data.timezone_utils import get_current_session
from report.detailed_journal import DetailedJournal, TradeEntry


class Session(Enum):
    ASIA = "asia"
    EUROPE = "europe"
    US = "us"
    CLOSED = "closed"


# v12 TF 조합 (큰TF 판단 + 작은TF 진입)
TF_COMBINATIONS = [
    # D1 추세
    ('D1', 'H4'),
    ('D1', 'H2'),
    ('D1', 'H1'),
    # H4 추세
    ('H4', 'H1'),
    ('H4', 'M30'),
    ('H4', 'M15'),
    ('H4', 'M5'),
    ('H4', 'M1'),
    # H2 추세
    ('H2', 'M15'),
    ('H2', 'M5'),
    ('H2', 'M1'),
    # H1 추세
    ('H1', 'M15'),
    ('H1', 'M5'),
    ('H1', 'M1'),
    # M15 추세 (빠른 거래)
    ('M15', 'M5'),
    ('M15', 'M1'),
]

# 심볼별 TF 오버라이드
SYMBOL_TF_OVERRIDE = {
    'XAUUSD': [
        ('H4', 'M15'), ('H4', 'M5'), 
        ('H2', 'M5'), ('H2', 'M1'), 
        ('H1', 'M5'), ('H1', 'M1'),
        ('M15', 'M5'), ('M15', 'M1'),
    ],
}


@dataclass
class SymbolConfig:
    symbol: str
    weight: float
    enabled: bool = True


@dataclass
class EntryLevel:
    level: int
    price: float
    lots: float
    ticket: int = 0
    filled: bool = False
    closed: bool = False
    close_price: float = 0
    close_reason: str = ""
    pnl: float = 0


@dataclass
class ActiveTrade:
    symbol: str
    direction: str
    entries: List[EntryLevel]
    sl_price: float
    sr_level: float
    ktr: float
    entry_time: datetime
    session: str
    signal_score: int
    trend: str
    trend_tf: str
    entry_tf: str
    trailing_sl: Dict[int, float] = field(default_factory=dict)


@dataclass
class LiveConfig:
    account_balance: float = 10000
    max_risk_percent: float = 7.0
    daily_loss_limit: float = 10.0
    symbols: List[SymbolConfig] = None
    ktr_sl_buffer: float = 1.0
    trailing_lock_percent: float = 50.0  # 30%→50% 복구 (2/11)
    session_observation_minutes: int = 60
    ma_long: int = 120
    bb_period: int = 20
    bb_std: float = 2.0
    scan_interval: int = 60
    position_check_interval: int = 10
    telegram_token: str = os.environ.get('TELEGRAM_TOKEN', '')
    telegram_chat_id: str = os.environ.get('TELEGRAM_CHAT_ID', '')
    dry_run: bool = False
    min_score: int = 4
    
    def __post_init__(self):
        if self.symbols is None:
            self.symbols = [
                SymbolConfig("NAS100", 30.0),
                SymbolConfig("BTCUSD", 25.0),
                SymbolConfig("XAUUSD", 20.0),
                SymbolConfig("EURUSD", 15.0),  # v13 추가
                SymbolConfig("USOUSD", 10.0),  # v13 추가
            ]


class LiveTraderV3:
    """v3 실거래 봇 - 멀티 TF 조합"""
    
    TICK_VALUES = {
        'NAS100': 1.0, 'XAUUSD': 100.0, 'BTCUSD': 1.0,
        'USOUSD': 10.0, 'EURUSD': 100000.0,
    }
    TF_MAP = {
        'M1': mt5.TIMEFRAME_M1, 'M5': mt5.TIMEFRAME_M5,
        'M15': mt5.TIMEFRAME_M15, 'M30': mt5.TIMEFRAME_M30,
        'H1': mt5.TIMEFRAME_H1, 'H2': mt5.TIMEFRAME_H2, 
        'H4': mt5.TIMEFRAME_H4, 'D1': mt5.TIMEFRAME_D1,
    }
    
    def __init__(self, config: LiveConfig):
        self.config = config
        self.detector = KimJikseonDetector(min_checks=config.min_score)
        self.economic_calendar = EconomicCalendar(30, 60)
        self.journal = DetailedJournal("reports")
        
        self.active_trades: Dict[str, ActiveTrade] = {}
        self.last_signals: Dict[str, datetime] = {}
        self.daily_pnl = 0
        self.running = False
        self.magic = 778899
        self.last_report_date = None
    
    def send_telegram(self, message: str):
        if not self.config.telegram_token:
            return
        try:
            url = f"https://api.telegram.org/bot{self.config.telegram_token}/sendMessage"
            requests.post(url, data={
                "chat_id": self.config.telegram_chat_id,
                "text": message, "parse_mode": "HTML"
            }, timeout=10)
        except:
            pass
    
    def send_telegram_file(self, file_path: str, caption: str = ""):
        """텔레그램으로 파일 전송"""
        if not self.config.telegram_token:
            return False
        try:
            url = f"https://api.telegram.org/bot{self.config.telegram_token}/sendDocument"
            with open(file_path, 'rb') as f:
                files = {'document': f}
                data = {
                    'chat_id': self.config.telegram_chat_id,
                    'caption': caption
                }
                response = requests.post(url, files=files, data=data, timeout=30)
                return response.status_code == 200
        except Exception as e:
            logger.warning(f"파일 전송 실패: {e}")
            return False
    
    def get_tick_value(self, symbol: str) -> float:
        for key, val in self.TICK_VALUES.items():
            if key in symbol.upper():
                return val
        return 1.0
    
    # ========== v13 추가 기능 ==========
    
    def is_session_early(self) -> bool:
        """v13: 장초반 체크 (세션 시작 후 60분 이내)"""
        now = datetime.utcnow()
        hour = now.hour
        # 세션 시작: 아시아 00:00, 유럽 07:00, 미국 13:00 UTC
        session_starts = [0, 7, 13]
        for start in session_starts:
            if hour == start or (hour == (start + 1) % 24 and now.minute < 1):
                return True
        return False
    
    def is_candle_close(self, tf: str) -> bool:
        """v13: 큰TF 캔들 마감 시점 체크 (트레일링 업데이트용)"""
        now = datetime.utcnow()
        minute = now.minute
        
        # TF별 캔들 마감 시점 (분 단위)
        tf_close_minutes = {
            'M1': [0],  # 매분
            'M5': [0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55],
            'M15': [0, 15, 30, 45],
            'M30': [0, 30],
            'H1': [0],  # 매 정시
            'H2': [0] if now.hour % 2 == 0 else [],  # 짝수 시간 정시
            'H4': [0] if now.hour % 4 == 0 else [],  # 4시간마다
            'D1': [0] if now.hour == 0 else [],  # 자정
        }
        
        close_mins = tf_close_minutes.get(tf, [0])
        # 마감 직후 2분 이내면 True
        return any(abs(minute - m) <= 2 or abs(minute - m) >= 58 for m in close_mins)
    
    def detect_w_pattern_m5(self, symbol: str) -> tuple:
        """v13: 5분봉 W패턴 (더블바텀/더블탑) + 1B 감지
        Returns: (pattern_type, neckline, is_1b_pullback)
        """
        df = self.get_ohlcv(symbol, 'M5', 50)
        if df is None or len(df) < 30:
            return ("none", 0, False)
        
        data = df.tail(30)
        highs = data['high'].values
        lows = data['low'].values
        closes = data['close'].values
        current_price = closes[-1]
        
        # 피봇 저점/고점 찾기
        pivot_lows = []
        pivot_highs = []
        
        for i in range(5, len(data) - 5):
            if lows[i] == min(lows[i-5:i+6]):
                pivot_lows.append((i, lows[i]))
            if highs[i] == max(highs[i-5:i+6]):
                pivot_highs.append((i, highs[i]))
        
        w_pattern = "none"
        neckline = 0
        is_1b = False
        
        # 더블 바텀: 저점 2개 비슷 (±1%)
        if len(pivot_lows) >= 2 and len(pivot_highs) >= 1:
            l1_idx, l1_price = pivot_lows[-2]
            l2_idx, l2_price = pivot_lows[-1]
            
            middle_highs = [h for i, h in pivot_highs if l1_idx < i < l2_idx]
            neckline = max(middle_highs) if middle_highs else max(highs[l1_idx:l2_idx+1]) if l2_idx > l1_idx else 0
            
            if neckline > 0 and abs(l1_price - l2_price) / l1_price < 0.01:
                if current_price > neckline and l2_idx < len(data) - 3:
                    w_pattern = "double_bottom"
                    # 1B 체크: 넥라인 근처 풀백
                    if abs(current_price - neckline) / neckline < 0.005:
                        is_1b = True
                    elif min(lows[-5:]) <= neckline * 1.005:
                        is_1b = True
        
        # 더블 탑: 고점 2개 비슷
        if w_pattern == "none" and len(pivot_highs) >= 2 and len(pivot_lows) >= 1:
            h1_idx, h1_price = pivot_highs[-2]
            h2_idx, h2_price = pivot_highs[-1]
            
            middle_lows = [l for i, l in pivot_lows if h1_idx < i < h2_idx]
            neckline = min(middle_lows) if middle_lows else min(lows[h1_idx:h2_idx+1]) if h2_idx > h1_idx else 0
            
            if neckline > 0 and abs(h1_price - h2_price) / h1_price < 0.01:
                if current_price < neckline and h2_idx < len(data) - 3:
                    w_pattern = "double_top"
                    if abs(current_price - neckline) / neckline < 0.005:
                        is_1b = True
                    elif max(highs[-5:]) >= neckline * 0.995:
                        is_1b = True
        
        return (w_pattern, neckline, is_1b)
    
    def get_ma22_direction(self, symbol: str, tf: str) -> str:
        """v13: MA22 방향 (up/down/flat)"""
        df = self.get_ohlcv(symbol, tf, 30)
        if df is None or len(df) < 25:
            return "flat"
        
        ma22 = df['close'].rolling(22).mean()
        if len(ma22) < 5:
            return "flat"
        
        ma_now = ma22.iloc[-1]
        ma_prev = ma22.iloc[-5]
        
        diff_pct = (ma_now - ma_prev) / ma_prev * 100
        if diff_pct > 0.1:
            return "up"
        elif diff_pct < -0.1:
            return "down"
        return "flat"
    
    def find_sr_levels_for_exit(self, df: pd.DataFrame, direction: str, entry_price: float) -> dict:
        """v13: 익절용 지지/저항 레벨 찾기 (피봇 + 볼륨프로파일 HVN)"""
        if df is None or len(df) < 30:
            return None
        
        recent = df.tail(50)
        current_price = recent['close'].iloc[-1]
        
        support_levels = []
        resistance_levels = []
        
        # 1. 피봇 포인트 방식 (5봉 중 최고/최저)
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
        
        # 2. 볼륨 프로파일 HVN (큰TF 기준)
        vol_col = 'tick_volume' if 'tick_volume' in df.columns else 'volume'
        if vol_col in df.columns and len(df) >= 20:
            vp_data = df.tail(50)
            price_min = vp_data['low'].min()
            price_max = vp_data['high'].max()
            price_range = price_max - price_min
            
            if price_range > 0:
                num_bins = 20
                bin_size = price_range / num_bins
                volume_profile = {}
                
                for idx in range(len(vp_data)):
                    candle = vp_data.iloc[idx]
                    vol = candle.get(vol_col, 0)
                    if vol > 0:
                        mid_price = (candle['high'] + candle['low']) / 2
                        bin_idx = int((mid_price - price_min) / bin_size)
                        bin_idx = min(bin_idx, num_bins - 1)
                        bin_price = price_min + (bin_idx + 0.5) * bin_size
                        volume_profile[bin_price] = volume_profile.get(bin_price, 0) + vol
                
                if volume_profile:
                    avg_vol = sum(volume_profile.values()) / len(volume_profile)
                    # HVN = 평균의 2배 이상 (더 엄격하게)
                    for price, vol in volume_profile.items():
                        if vol > avg_vol * 2.0:
                            if price < current_price:
                                support_levels.append(price)
                            else:
                                resistance_levels.append(price)
        
        # 롱: 진입가 위의 저항선만 (최소 거리 조건)
        # 숏: 진입가 아래의 지지선만
        min_distance = entry_price * 0.002  # 최소 0.2% 거리
        
        if direction == "long":
            resistance_levels = [r for r in resistance_levels if r > entry_price + min_distance]
            resistance_levels = sorted(resistance_levels)[:3]
        else:
            support_levels = [s for s in support_levels if s < entry_price - min_distance]
            support_levels = sorted(support_levels, reverse=True)[:3]
        
        return {'support': support_levels, 'resistance': resistance_levels}
    
    def get_session(self, dt: datetime) -> Tuple[str, bool, int]:
        session_name, is_obs, minutes_left, _ = get_current_session(dt)
        return session_name, is_obs, minutes_left
    
    def get_ohlcv(self, symbol: str, tf_str: str, bars: int = 200) -> Optional[pd.DataFrame]:
        tf = self.TF_MAP.get(tf_str, mt5.TIMEFRAME_M5)
        rates = mt5.copy_rates_from_pos(symbol, tf, 0, bars)
        if rates is None:
            return None
        
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.rename(columns={'tick_volume': 'volume'})
        return df
    
    def get_trend(self, symbol: str, trend_tf: str) -> str:
        """지정된 TF에서 추세 확인"""
        df = self.get_ohlcv(symbol, trend_tf, 60)
        if df is None or len(df) < 50:
            return "none"
        
        ma20 = df['close'].rolling(20).mean().iloc[-1]
        ma50 = df['close'].rolling(50).mean().iloc[-1]
        current = df['close'].iloc[-1]
        
        if current > ma20 > ma50:
            return "long"
        elif current < ma20 < ma50:
            return "short"
        return "none"
    
    def check_signal(self, symbol: str, entry_tf: str) -> Tuple[Optional[object], int]:
        """지정된 진입 TF에서 시그널 체크"""
        df = self.get_ohlcv(symbol, entry_tf, 200)
        if df is None or len(df) < 100:
            return None, 0
        
        signal = self.detector.analyze(df)
        return signal, signal.score
    
    def analyze_big_tf(self, symbol: str, trend_tf: str) -> Optional[Dict]:
        """v12: 큰 TF 분석 (추세 + BB위치 + 시그널)"""
        df = self.get_ohlcv(symbol, trend_tf, 100)
        if df is None or len(df) < 50:
            return None
        
        # 추세 (MA20 > MA50)
        ma20 = df['close'].rolling(20).mean().iloc[-1]
        ma50 = df['close'].rolling(50).mean().iloc[-1]
        current = df['close'].iloc[-1]
        
        if current > ma20 > ma50:
            trend = "long"
        elif current < ma20 < ma50:
            trend = "short"
        else:
            return None  # 추세 없으면 스킵
        
        # BB 위치
        bb_basis = df['close'].rolling(self.config.bb_period).mean().iloc[-1]
        bb_std = df['close'].rolling(self.config.bb_period).std().iloc[-1]
        bb_upper = bb_basis + self.config.bb_std * bb_std
        bb_lower = bb_basis - self.config.bb_std * bb_std
        
        # 과매수/과매도 체크
        if current >= bb_upper * 0.995:
            bb_position = "upper"
        elif current <= bb_lower * 1.005:
            bb_position = "lower"
        else:
            bb_position = "middle"
        
        # 시그널 (7가지 조건)
        signal = self.detector.analyze(df.tail(200).reset_index(drop=True))
        signal_direction = signal.signal.value if signal.signal != Signal.NONE else "none"
        
        # 롱 가능: 추세 long + BB상단 아님 + 시그널 long
        can_long = (trend == "long" and bb_position != "upper" and 
                    signal_direction == "long" and signal.score >= self.config.min_score)
        
        # 숏 가능: 추세 short + BB하단 아님 + 시그널 short
        can_short = (trend == "short" and bb_position != "lower" and 
                     signal_direction == "short" and signal.score >= self.config.min_score)
        
        if not can_long and not can_short:
            return None
        
        return {
            'trend': trend,
            'bb_position': bb_position,
            'signal': signal,
            'can_long': can_long,
            'can_short': can_short,
            'bb_upper': bb_upper,
            'bb_lower': bb_lower,
        }
    
    def check_small_tf_entry(self, symbol: str, entry_tf: str, direction: str) -> Optional[Tuple[str, float]]:
        """v12: 작은 TF에서 진입 타이밍 (BB1/BB2/지지선 터치)"""
        df = self.get_ohlcv(symbol, entry_tf, 50)
        if df is None or len(df) < self.config.bb_period + 5:
            return None
        
        current = df.iloc[-1]
        current_price = current['close']
        
        # BB1 계산 (20, 2, close) - 표준 볼린저
        bb1_basis = df['close'].rolling(self.config.bb_period).mean().iloc[-1]
        bb1_std = df['close'].rolling(self.config.bb_period).std().iloc[-1]
        bb1_upper = bb1_basis + self.config.bb_std * bb1_std
        bb1_lower = bb1_basis - self.config.bb_std * bb1_std
        
        # BB2 계산 (4, 4, open) - 김직선 더블비 핵심 설정
        bb2_basis = df['open'].rolling(4).mean().iloc[-1]
        bb2_std = df['open'].rolling(4).std().iloc[-1]
        bb2_upper = bb2_basis + 4.0 * bb2_std
        bb2_lower = bb2_basis - 4.0 * bb2_std
        
        # 지지/저항 찾기 (피봇 포인트 + 볼륨 프로파일)
        recent = df.tail(30)
        support_levels = []
        resistance_levels = []
        
        # 1. 피봇 포인트 방식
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
        
        # 2. 볼륨 프로파일 HVN (High Volume Node) 추가
        if 'tick_volume' in df.columns and len(df) >= 20:
            vp_data = df.tail(50)
            price_min = vp_data['low'].min()
            price_max = vp_data['high'].max()
            price_range = price_max - price_min
            
            if price_range > 0:
                num_bins = 20
                bin_size = price_range / num_bins
                volume_profile = {}
                
                for idx in range(len(vp_data)):
                    candle = vp_data.iloc[idx]
                    vol = candle.get('tick_volume', 0)
                    if vol > 0:
                        mid_price = (candle['high'] + candle['low']) / 2
                        bin_idx = int((mid_price - price_min) / bin_size)
                        bin_idx = min(bin_idx, num_bins - 1)
                        bin_price = price_min + (bin_idx + 0.5) * bin_size
                        volume_profile[bin_price] = volume_profile.get(bin_price, 0) + vol
                
                if volume_profile:
                    avg_vol = sum(volume_profile.values()) / len(volume_profile)
                    
                    for price, vol in volume_profile.items():
                        if vol > avg_vol * 1.5:
                            if price < current_price:
                                support_levels.append(price)
                            else:
                                resistance_levels.append(price)
        
        if direction == "long":
            bb1_touch = current['low'] <= bb1_lower * 1.002    # BB1: close 기준 → low로 터치
            bb2_touch = current['open'] <= bb2_lower * 1.002   # BB2: open 기준 → open으로 터치
            
            if bb1_touch and bb2_touch:
                return ("BB더블", bb2_lower, True)  # 강력 시그널
            elif bb1_touch:
                return ("BB1하단", bb1_lower, False)
            elif bb2_touch:
                return ("BB2하단", bb2_lower, False)
            
            # 지지선 터치
            for support in sorted(support_levels, reverse=True):
                if support < current_price and current['low'] <= support * 1.003:
                    return ("지지선", support, False)
        
        elif direction == "short":
            bb1_touch = current['high'] >= bb1_upper * 0.998   # BB1: close 기준 → high로 터치
            bb2_touch = current['open'] >= bb2_upper * 0.998   # BB2: open 기준 → open으로 터치
            
            if bb1_touch and bb2_touch:
                return ("BB더블", bb2_upper, True)  # 강력 시그널
            elif bb1_touch:
                return ("BB1상단", bb1_upper, False)
            elif bb2_touch:
                return ("BB2상단", bb2_upper, False)
            # 저항선 터치
            for resistance in sorted(resistance_levels):
                if resistance > current_price and current['high'] >= resistance * 0.997:
                    return ("저항선", resistance, False)
        
        return None
    
    def scan_all_tf_combinations(self, symbol: str) -> Optional[Tuple[str, str, object, str, str, float, bool]]:
        """
        v13: 모든 TF 조합 스캔 (큰TF 판단 + 작은TF 진입 + W패턴)
        Returns: (trend_tf, entry_tf, signal, trend, entry_reason, touch_level, is_strong) or None
        """
        tf_combos = SYMBOL_TF_OVERRIDE.get(symbol, TF_COMBINATIONS)
        
        # v13: 장초반에만 W패턴 체크
        is_early = self.is_session_early()
        w_pattern, w_neckline, w_is_1b = ("none", 0, False)
        
        if is_early:
            w_pattern, w_neckline, w_is_1b = self.detect_w_pattern_m5(symbol)
        
        for trend_tf, entry_tf in tf_combos:
            # 1. 큰 TF 분석
            big_analysis = self.analyze_big_tf(symbol, trend_tf)
            if big_analysis is None:
                continue
            
            # v13: MA22 방향
            ma22_dir = self.get_ma22_direction(symbol, trend_tf)
            
            # v13: W패턴 우선 (장초반 + MA22 필터)
            if is_early and w_pattern == "double_bottom" and w_is_1b and ma22_dir != "down":
                direction = "long"
                entry_reason = "W바텀1B"
                touch_level = w_neckline
                return (trend_tf, entry_tf, big_analysis['signal'], direction, entry_reason, touch_level, True)
            
            if is_early and w_pattern == "double_top" and w_is_1b and ma22_dir != "up":
                direction = "short"
                entry_reason = "M탑1B"
                touch_level = w_neckline
                return (trend_tf, entry_tf, big_analysis['signal'], direction, entry_reason, touch_level, True)
            
            # 방향 결정 (기존 로직)
            if big_analysis['can_long']:
                direction = "long"
            elif big_analysis['can_short']:
                direction = "short"
            else:
                continue
            
            # 2. 작은 TF 진입 타이밍
            entry_check = self.check_small_tf_entry(symbol, entry_tf, direction)
            if entry_check is None:
                continue
            
            entry_reason, touch_level, entry_is_strong = entry_check
            
            # 큰TF 더블비 OR 작은TF BB더블 = 강력 시그널
            is_strong = big_analysis['signal'].is_strong or entry_is_strong
            
            return (trend_tf, entry_tf, big_analysis['signal'], direction, entry_reason, touch_level, is_strong)
        
        return None
    
    def calculate_ktr(self, symbol: str, tf: str, session: str) -> float:
        """큰TF 기준 KTR (세션첫봉 vs 20봉평균 중 큰 값)"""
        df = self.get_ohlcv(symbol, tf, 50)
        if df is None or len(df) < 20:
            return self._calculate_ktr_fallback(symbol, tf)
        
        # 1. 20봉 평균
        ranges = df['high'].tail(20) - df['low'].tail(20)
        ktr_avg = ranges.mean()
        
        # 2. 세션 첫 봉
        session_starts_utc = {'asia': 0, 'europe': 7, 'us': 13}
        target_hour = session_starts_utc.get(session, 13)
        ktr_session = 0
        
        for idx in range(len(df) - 1, -1, -1):
            row = df.iloc[idx]
            candle_hour = row['time'].hour
            if abs(candle_hour - target_hour) <= 1:
                ktr_session = row['high'] - row['low']
                break
        
        # 둘 중 큰 값 (보수적)
        ktr = max(ktr_avg, ktr_session)
        
        return ktr if ktr > 0 else self._calculate_ktr_fallback(symbol, tf)
    
    def _calculate_ktr_fallback(self, symbol: str, entry_tf: str) -> float:
        df = self.get_ohlcv(symbol, entry_tf, 50)
        if df is None:
            return 0
        return (df['high'] - df['low']).tail(20).mean()
    
    def find_support_resistance(self, df, current_price, direction) -> float:
        recent = df.tail(50)
        levels = []
        
        if direction == "long":
            for i in range(2, len(recent) - 2):
                if (recent['low'].iloc[i] < recent['low'].iloc[i-1] and
                    recent['low'].iloc[i] < recent['low'].iloc[i-2] and
                    recent['low'].iloc[i] < recent['low'].iloc[i+1] and
                    recent['low'].iloc[i] < recent['low'].iloc[i+2]):
                    if recent['low'].iloc[i] < current_price:
                        levels.append(recent['low'].iloc[i])
            return max(levels) if levels else recent['low'].min()
        else:
            for i in range(2, len(recent) - 2):
                if (recent['high'].iloc[i] > recent['high'].iloc[i-1] and
                    recent['high'].iloc[i] > recent['high'].iloc[i-2] and
                    recent['high'].iloc[i] > recent['high'].iloc[i+1] and
                    recent['high'].iloc[i] > recent['high'].iloc[i+2]):
                    if recent['high'].iloc[i] > current_price:
                        levels.append(recent['high'].iloc[i])
            return min(levels) if levels else recent['high'].max()
    
    def find_nearest_barrier(self, df, current_price, direction) -> Optional[float]:
        if len(df) < 120:
            return None
        
        ma60 = df['close'].rolling(60).mean().iloc[-1]
        ma120 = df['close'].rolling(120).mean().iloc[-1]
        
        bb_basis = df['close'].rolling(self.config.bb_period).mean().iloc[-1]
        bb_std = df['close'].rolling(self.config.bb_period).std().iloc[-1]
        bb_upper = bb_basis + self.config.bb_std * bb_std
        bb_lower = bb_basis - self.config.bb_std * bb_std
        
        if direction == "long":
            barriers = [b for b in [bb_upper, ma60, ma120] if b > current_price]
            return min(barriers) if barriers else None
        else:
            barriers = [b for b in [bb_lower, ma60, ma120] if b < current_price]
            return max(barriers) if barriers else None
    
    def check_risk_reward(self, current_price, direction, sl_price, barrier, min_rr=1.2) -> Tuple[bool, float]:
        if barrier is None:
            return True, 999
        
        risk = abs(current_price - sl_price)
        if direction == "long":
            reward = barrier - current_price
        else:
            reward = current_price - barrier
        
        if risk <= 0:
            return False, 0
        
        rr_ratio = reward / risk
        return rr_ratio >= min_rr, rr_ratio
    
    def calculate_entries_v12(self, symbol: str, direction: str, current_price: float,
                              sl_price: float, ktr: float, 
                              risk_percent: float, weight: float,
                              is_strong: bool = False) -> List[EntryLevel]:
        """v12: 손절가까지 KTR 균등분할"""
        tick_value = self.get_tick_value(symbol)
        account_risk = self.config.account_balance * (risk_percent / 100)
        symbol_risk = account_risk * (weight / 100)
        
        # 손절가까지 거리로 레벨 수 계산
        distance_to_sl = abs(current_price - sl_price)
        max_levels = max(1, int(distance_to_sl / ktr))
        
        # 강력 시그널(더블비) = 최대 5레벨, 일반 = 최대 3레벨
        level_limit = 5 if is_strong else 3
        max_levels = min(max_levels, level_limit)
        
        entries = []
        for i in range(max_levels):
            if direction == "long":
                entry_price = current_price - (i * ktr)
                if entry_price <= sl_price:
                    break
            else:
                entry_price = current_price + (i * ktr)
                if entry_price >= sl_price:
                    break
            
            # 각 레벨별 손절 거리
            level_sl_distance = abs(entry_price - sl_price)
            risk_per_level = symbol_risk / max_levels
            
            if level_sl_distance * tick_value > 0:
                lots = risk_per_level / (level_sl_distance * tick_value)
            else:
                lots = 0.01
            
            lots = max(0.01, min(round(lots, 2), 10.0))
            entries.append(EntryLevel(level=i+1, price=entry_price, lots=lots))
        
        return entries
    
    def calculate_entries(self, symbol: str, direction: str, current_price: float,
                          sr_level: float, ktr: float, sl_price: float,
                          risk_percent: float, weight: float) -> List[EntryLevel]:
        """분할 진입 계산"""
        tick_value = self.get_tick_value(symbol)
        account_risk = self.config.account_balance * (risk_percent / 100)
        symbol_risk = account_risk * (weight / 100)
        
        distance_to_sr = abs(current_price - sr_level)
        max_levels = max(1, int(distance_to_sr / ktr) + 1)
        max_levels = min(max_levels, 5)
        
        entries = []
        for i in range(max_levels):
            if direction == "long":
                entry_price = current_price - (i * ktr)
                if entry_price < sr_level:
                    break
            else:
                entry_price = current_price + (i * ktr)
                if entry_price > sr_level:
                    break
            
            distance_to_sl = abs(entry_price - sl_price)
            risk_per_level = symbol_risk / max_levels
            
            if distance_to_sl * tick_value > 0:
                lots = risk_per_level / (distance_to_sl * tick_value)
            else:
                lots = 0.01
            
            lots = max(0.01, min(round(lots, 2), 10.0))
            entries.append(EntryLevel(level=i+1, price=entry_price, lots=lots))
        
        return entries
    
    def place_entry_orders(self, symbol: str, direction: str, entries: List[EntryLevel],
                           sl_price: float, tp_price: float) -> List[EntryLevel]:
        """주문 실행"""
        filled = []
        
        if self.config.dry_run:
            for entry in entries:
                entry.filled = True
                entry.ticket = 99999 + entry.level
                filled.append(entry)
                print(f"  [DRY] L{entry.level} 진입: {entry.lots}랏 @ {entry.price:.2f}")
            return filled
        
        tick = mt5.symbol_info_tick(symbol)
        if not tick:
            return filled
        
        # 심볼 정보 (최소 스톱 거리)
        symbol_info = mt5.symbol_info(symbol)
        if not symbol_info:
            return filled
        
        order_type = mt5.ORDER_TYPE_BUY if direction == "long" else mt5.ORDER_TYPE_SELL
        price = tick.ask if direction == "long" else tick.bid
        
        # 최소 스톱 거리 확인 (포인트 단위)
        min_stop_points = symbol_info.trade_stops_level
        point = symbol_info.point
        min_stop_distance = min_stop_points * point
        
        # SL 검증 및 조정
        sl_distance = abs(price - sl_price)
        if sl_distance < min_stop_distance:
            # 최소 거리로 조정
            if direction == "long":
                sl_price = price - min_stop_distance - (10 * point)
            else:
                sl_price = price + min_stop_distance + (10 * point)
            logger.info(f"SL 조정: 최소거리 {min_stop_distance:.2f} → {sl_price:.2f}")
        
        # SL 방향 검증
        if direction == "long" and sl_price >= price:
            sl_price = price - min_stop_distance - (10 * point)
            logger.warning(f"SL 방향 오류 수정: {sl_price:.2f}")
        elif direction == "short" and sl_price <= price:
            sl_price = price + min_stop_distance + (10 * point)
            logger.warning(f"SL 방향 오류 수정: {sl_price:.2f}")
        
        # TP 검증 (0이면 제거)
        if tp_price == 0:
            tp_price = None
        
        # L1: 시장가 진입
        entry = entries[0]
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": entry.lots,
            "type": order_type,
            "price": price,
            "sl": round(sl_price, symbol_info.digits),
            "magic": self.magic,
            "comment": f"KTR_v3_L{entry.level}",
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        
        # TP 있으면 추가
        if tp_price:
            request["tp"] = round(tp_price, symbol_info.digits)
        
        result = mt5.order_send(request)
        if result.retcode == mt5.TRADE_RETCODE_DONE:
            entry.filled = True
            entry.ticket = result.order
            entry.price = result.price
            filled.append(entry)
            logger.info(f"주문 체결: {symbol} {direction} #{result.order} @ {result.price:.2f} lots={entry.lots}")
        else:
            logger.warning(f"주문 실패: {symbol} {direction} - {result.comment} (SL:{sl_price:.2f} 현재가:{price:.2f})")
            return filled
        
        # L2+: 지정가 주문 (KTR 균등분할)
        for entry in entries[1:]:
            limit_type = mt5.ORDER_TYPE_BUY_LIMIT if direction == "long" else mt5.ORDER_TYPE_SELL_LIMIT
            
            limit_request = {
                "action": mt5.TRADE_ACTION_PENDING,
                "symbol": symbol,
                "volume": entry.lots,
                "type": limit_type,
                "price": round(entry.price, symbol_info.digits),
                "sl": round(sl_price, symbol_info.digits),
                "magic": self.magic,
                "comment": f"KTR_v3_L{entry.level}",
            }
            
            if tp_price:
                limit_request["tp"] = round(tp_price, symbol_info.digits)
            
            limit_result = mt5.order_send(limit_request)
            if limit_result.retcode == mt5.TRADE_RETCODE_DONE:
                entry.filled = False  # 아직 체결 안 됨 (대기)
                entry.ticket = limit_result.order
                entry.price = entry.price
                filled.append(entry)
                logger.info(f"지정가 주문: {symbol} {direction} L{entry.level} @ {entry.price:.5f} lots={entry.lots}")
            else:
                logger.warning(f"지정가 실패: {symbol} L{entry.level} - {limit_result.comment}")
        
        return filled
    
    def check_entry_conditions(self, symbol: str, session: str, is_obs: bool) -> bool:
        """진입 조건 체크"""
        # 이미 포지션 있음
        if symbol in self.active_trades:
            return False
        
        # 세션 관찰 시간
        if is_obs:
            return False
        
        # 일일 손실 한도
        if self.daily_pnl <= -(self.config.account_balance * self.config.daily_loss_limit / 100):
            return False
        
        # 쿨다운
        if symbol in self.last_signals:
            if (datetime.utcnow() - self.last_signals[symbol]).seconds < 300:
                return False
        
        # 경제지표 회피
        is_avoid, _ = self.economic_calendar.is_high_impact_time(datetime.utcnow())
        if is_avoid:
            return False
        
        return True
    
    def execute_entry_v12(self, symbol: str, trend_tf: str, entry_tf: str,
                          signal, trend: str, entry_reason: str, touch_level: float,
                          weight: float, session: str, is_strong: bool = False):
        """v12 진입 실행 (큰TF 판단 + 작은TF 진입)"""
        df = self.get_ohlcv(symbol, entry_tf, 200)
        if df is None:
            logger.warning(f"스킵: {symbol} - {entry_tf} 데이터 없음")
            return
        
        current_price = df['close'].iloc[-1]
        direction = trend  # v12: 큰TF에서 결정된 방향 사용
        
        # v12: 큰TF 기준 KTR (손절/익절 모두 큰TF 기준)
        ktr = self.calculate_ktr(symbol, trend_tf, session)
        
        # v12: 터치 레벨 기반 SL
        if direction == "long":
            sl_price = touch_level - ktr * self.config.ktr_sl_buffer
        else:
            sl_price = touch_level + ktr * self.config.ktr_sl_buffer
        
        # 큰TF BB를 익절 목표로
        trend_df = self.get_ohlcv(symbol, trend_tf, 50)
        if trend_df is None or len(trend_df) < self.config.bb_period:
            logger.warning(f"스킵: {symbol} - {trend_tf} 데이터 부족")
            return
        
        trend_bb_basis = trend_df['close'].rolling(self.config.bb_period).mean().iloc[-1]
        trend_bb_std = trend_df['close'].rolling(self.config.bb_period).std().iloc[-1]
        trend_bb_upper = trend_bb_basis + self.config.bb_std * trend_bb_std
        trend_bb_lower = trend_bb_basis - self.config.bb_std * trend_bb_std
        
        if direction == "long":
            tp_price = trend_bb_upper
            reward = tp_price - current_price
        else:
            tp_price = trend_bb_lower
            reward = current_price - tp_price
        
        risk = abs(current_price - sl_price)
        
        # 손익비 체크 (최소 1.0 이상)
        rr_ratio = reward / risk if risk > 0 else 0
        if risk <= 0:
            logger.info(f"스킵: {symbol} {direction} - 리스크 0")
            return
        if rr_ratio < 1.0:
            logger.info(f"스킵: {symbol} {direction} - 손익비 {rr_ratio:.2f} < 1.0")
            return
        
        # v12: 손절가까지 KTR 균등분할 (강력 시그널 = 5레벨, 일반 = 3레벨)
        # is_strong은 파라미터로 전달받음 (큰TF 더블비 OR 작은TF BB더블)
        entries = self.calculate_entries_v12(
            symbol, direction, current_price, sl_price, ktr,
            self.config.max_risk_percent, weight, is_strong
        )
        
        if not entries:
            logger.warning(f"스킵: {symbol} - 진입 레벨 계산 실패")
            return
        
        print(f"\n{'='*50}")
        strength_mark = "★강력" if is_strong else ""
        print(f"🚀 v12 진입: {symbol} {direction.upper()} {strength_mark}")
        print(f"   TF: {trend_tf} → {entry_tf}")
        print(f"   진입사유: {entry_reason}")
        print(f"   시그널: {signal.score}/7 {'(더블비)' if is_strong else ''}")
        print(f"   현재가: {current_price:.5f}")
        print(f"   손절: {sl_price:.5f}")
        print(f"   KTR: {ktr:.5f}")
        print(f"   익절: {tp_price:.5f} (큰TF BB)")
        print(f"   손익비: {reward/risk:.2f}")
        print(f"   레벨: {len(entries)}개")
        for e in entries:
            print(f"     L{e.level}: {e.price:.5f} ({e.lots}랏)")
        print(f"{'='*50}")
        
        filled_entries = self.place_entry_orders(symbol, direction, entries, sl_price, tp_price)
        
        if filled_entries:
            self.active_trades[symbol] = ActiveTrade(
                symbol=symbol,
                direction=direction,
                entries=filled_entries,
                sl_price=sl_price,
                sr_level=touch_level,
                ktr=ktr,
                entry_time=datetime.utcnow(),
                session=session,
                signal_score=signal.score,
                trend=trend,
                trend_tf=trend_tf,
                entry_tf=entry_tf,
                trailing_sl={e.level: sl_price for e in filled_entries}
            )
            
            self.last_signals[symbol] = datetime.utcnow()
            
            logger.info(f"진입: {symbol} {direction} TF:{trend_tf}+{entry_tf} [{entry_reason}] 손익비:{reward/risk:.2f}")
            
            self.send_telegram(f"""
🚀 <b>v12 진입: {symbol}</b>
방향: {direction.upper()}
TF: {trend_tf} → {entry_tf}
진입사유: {entry_reason}
시그널: {signal.score}/7
진입가: {current_price:.2f}
손절: {sl_price:.2f}
익절: {tp_price:.2f}
손익비: {reward/risk:.2f}
""")
    
    def execute_entry(self, symbol: str, trend_tf: str, entry_tf: str,
                      signal, trend: str, weight: float, session: str):
        """진입 실행 (기존 호환용)"""
        df = self.get_ohlcv(symbol, entry_tf, 200)
        if df is None:
            return
        
        current_price = df['close'].iloc[-1]
        direction = signal.signal.value
        ktr = self.calculate_ktr(symbol, entry_tf, session)
        
        sr_level = self.find_support_resistance(df, current_price, direction)
        
        if direction == "long":
            sl_price = sr_level - (ktr * self.config.ktr_sl_buffer)
        else:
            sl_price = sr_level + (ktr * self.config.ktr_sl_buffer)
        
        barrier = self.find_nearest_barrier(df, current_price, direction)
        rr_ok, rr_ratio = self.check_risk_reward(current_price, direction, sl_price, barrier)
        
        if not rr_ok:
            print(f"    ⚠️ 손익비 불량: {rr_ratio:.2f}")
            return
        
        # 상위 TF BB 위치 체크 (과매수/과매도 필터)
        trend_df = self.get_ohlcv(symbol, trend_tf, 50)
        if trend_df is not None and len(trend_df) >= self.config.bb_period:
            trend_bb_basis = trend_df['close'].rolling(self.config.bb_period).mean().iloc[-1]
            trend_bb_std = trend_df['close'].rolling(self.config.bb_period).std().iloc[-1]
            trend_bb_upper = trend_bb_basis + self.config.bb_std * trend_bb_std
            trend_bb_lower = trend_bb_basis - self.config.bb_std * trend_bb_std
            
            # 롱: 상위TF BB 상단 근처면 진입 금지
            if direction == "long" and current_price >= trend_bb_upper * 0.995:
                print(f"    ⚠️ {trend_tf} BB 상단 근처 - 롱 진입 금지")
                logger.info(f"스킵: {symbol} long - {trend_tf} BB 상단 과매수")
                return
            
            # 숏: 상위TF BB 하단 근처면 진입 금지
            if direction == "short" and current_price <= trend_bb_lower * 1.005:
                print(f"    ⚠️ {trend_tf} BB 하단 근처 - 숏 진입 금지")
                logger.info(f"스킵: {symbol} short - {trend_tf} BB 하단 과매도")
                return
        
        entries = self.calculate_entries(
            symbol, direction, current_price, sr_level, ktr, sl_price,
            self.config.max_risk_percent, weight
        )
        
        if not entries:
            return
        
        # BB 익절가
        bb_basis = df['close'].rolling(self.config.bb_period).mean().iloc[-1]
        bb_std = df['close'].rolling(self.config.bb_period).std().iloc[-1]
        if direction == "long":
            tp_price = bb_basis + self.config.bb_std * bb_std
        else:
            tp_price = bb_basis - self.config.bb_std * bb_std
        
        print(f"\n{'='*50}")
        print(f"🚀 진입: {symbol} {direction.upper()}")
        print(f"   TF: {trend_tf} → {entry_tf}")
        print(f"   시그널: {signal.score}/7")
        print(f"   현재가: {current_price:.2f}")
        print(f"   손절: {sl_price:.2f}")
        print(f"   분할: {len(entries)}레벨")
        print(f"{'='*50}")
        
        filled_entries = self.place_entry_orders(symbol, direction, entries, sl_price, tp_price)
        
        if filled_entries:
            self.active_trades[symbol] = ActiveTrade(
                symbol=symbol,
                direction=direction,
                entries=filled_entries,
                sl_price=sl_price,
                sr_level=sr_level,
                ktr=ktr,
                entry_time=datetime.utcnow(),
                session=session,
                signal_score=signal.score,
                trend=trend,
                trend_tf=trend_tf,
                entry_tf=entry_tf,
                trailing_sl={e.level: sl_price for e in filled_entries}
            )
            
            self.last_signals[symbol] = datetime.utcnow()
            
            logger.info(f"진입: {symbol} {direction} {len(filled_entries)}레벨 리스크:{self.config.max_risk_percent}% TF:{trend_tf}+{entry_tf}")
            
            self.send_telegram(f"""
🚀 <b>진입: {symbol}</b>
방향: {direction.upper()}
TF: {trend_tf} → {entry_tf}
시그널: {signal.score}/7
진입가: {current_price:.2f}
손절: {sl_price:.2f}
레벨: {len(filled_entries)}
""")
    
    def check_and_manage_positions(self):
        """포지션 관리"""
        for symbol, trade in list(self.active_trades.items()):
            df = self.get_ohlcv(symbol, trade.entry_tf, 50)
            if df is None:
                continue
            
            current_price = df['close'].iloc[-1]
            tick_value = self.get_tick_value(symbol)
            
            # BB 계산
            bb_basis = df['close'].rolling(self.config.bb_period).mean().iloc[-1]
            bb_std = df['close'].rolling(self.config.bb_period).std().iloc[-1]
            bb_upper = bb_basis + self.config.bb_std * bb_std
            bb_lower = bb_basis - self.config.bb_std * bb_std
            
            for entry in trade.entries:
                if not entry.filled or entry.closed:
                    continue
                
                # 트레일링 업데이트 (v13: 큰TF 캔들 마감 시점에만)
                if self.is_candle_close(trade.trend_tf):
                    if trade.direction == "long":
                        pnl_pct = ((current_price - entry.price) / entry.price) * 100
                    else:
                        pnl_pct = ((entry.price - current_price) / entry.price) * 100
                    
                    if pnl_pct > 0:
                        lock_move = abs(current_price - entry.price) * (self.config.trailing_lock_percent / 100)
                        if trade.direction == "long":
                            new_sl = entry.price + lock_move
                            if new_sl > trade.trailing_sl.get(entry.level, trade.sl_price):
                                trade.trailing_sl[entry.level] = new_sl
                                logger.info(f"트레일링 업데이트: {symbol} L{entry.level} SL={new_sl:.2f} ({trade.trend_tf} 마감)")
                        else:
                            new_sl = entry.price - lock_move
                            if new_sl < trade.trailing_sl.get(entry.level, trade.sl_price):
                                trade.trailing_sl[entry.level] = new_sl
                                logger.info(f"트레일링 업데이트: {symbol} L{entry.level} SL={new_sl:.2f} ({trade.trend_tf} 마감)")
                
                # 지지/저항 익절 (큰TF 기준 + 볼륨프로파일 HVN + 최소 0.3% 수익)
                if not entry.closed:
                    if trade.direction == "long":
                        pnl_pct = (current_price - entry.price) / entry.price * 100
                    else:
                        pnl_pct = (entry.price - current_price) / entry.price * 100
                    
                    if pnl_pct >= 0.3:  # 최소 0.3% 수익
                        big_df = self.get_ohlcv(symbol, trade.trend_tf, 100)
                        sr_levels = self.find_sr_levels_for_exit(big_df, trade.direction, entry.price) if big_df is not None else None
                        if sr_levels:
                            if trade.direction == "long" and sr_levels['resistance']:
                                for resistance in sr_levels['resistance']:
                                    if current_price >= resistance * 0.998:
                                        logger.info(f"SR익절: {symbol} 저항선={resistance:.2f} (큰TF:{trade.trend_tf}) 현재가={current_price:.2f} 수익:{pnl_pct:.2f}%")
                                        self._close_entry(trade, entry, resistance, 'sr_resistance', tick_value)
                                        break
                            elif trade.direction == "short" and sr_levels['support']:
                                for support in sr_levels['support']:
                                    if current_price <= support * 1.002:
                                        logger.info(f"SR익절: {symbol} 지지선={support:.2f} (큰TF:{trade.trend_tf}) 현재가={current_price:.2f} 수익:{pnl_pct:.2f}%")
                                        self._close_entry(trade, entry, support, 'sr_support', tick_value)
                                        break
                
                # L1: BB 익절
                if entry.level == 1 and not entry.closed:
                    if trade.direction == "long" and current_price >= bb_upper:
                        self._close_entry(trade, entry, bb_upper, 'bb', tick_value)
                    elif trade.direction == "short" and current_price <= bb_lower:
                        self._close_entry(trade, entry, bb_lower, 'bb', tick_value)
                
                # L2: MA120 익절
                if entry.level == 2 and not entry.closed:
                    ma120 = df['close'].rolling(120).mean().iloc[-1]
                    if trade.direction == "long" and current_price >= ma120:
                        self._close_entry(trade, entry, ma120, 'ma120', tick_value)
                    elif trade.direction == "short" and current_price <= ma120:
                        self._close_entry(trade, entry, ma120, 'ma120', tick_value)
                
                # L3+: 트레일링 SL
                if not entry.closed:
                    entry_sl = trade.trailing_sl.get(entry.level, trade.sl_price)
                    if trade.direction == "long" and current_price <= entry_sl:
                        self._close_entry(trade, entry, entry_sl, 'trailing', tick_value)
                    elif trade.direction == "short" and current_price >= entry_sl:
                        self._close_entry(trade, entry, entry_sl, 'trailing', tick_value)
                
                # 원본 SL
                if not entry.closed:
                    if trade.direction == "long" and current_price <= trade.sl_price:
                        self._close_entry(trade, entry, trade.sl_price, 'sl', tick_value)
                    elif trade.direction == "short" and current_price >= trade.sl_price:
                        self._close_entry(trade, entry, trade.sl_price, 'sl', tick_value)
            
            # 모두 청산됨
            if all(e.closed for e in trade.entries if e.filled):
                self._finalize_trade(trade)
    
    def _cancel_pending_orders(self, symbol: str):
        """미체결 지정가 주문 취소"""
        if self.config.dry_run:
            print(f"  [DRY] {symbol} 미체결 주문 취소")
            return
        
        orders = mt5.orders_get(symbol=symbol)
        if orders:
            for order in orders:
                if order.magic == self.magic:
                    request = {
                        "action": mt5.TRADE_ACTION_REMOVE,
                        "order": order.ticket,
                    }
                    result = mt5.order_send(request)
                    if result.retcode == mt5.TRADE_RETCODE_DONE:
                        logger.info(f"주문 취소: {symbol} #{order.ticket}")
                    else:
                        logger.warning(f"주문 취소 실패: {symbol} #{order.ticket} - {result.comment}")
    
    def _close_entry(self, trade: ActiveTrade, entry: EntryLevel,
                     close_price: float, reason: str, tick_value: float):
        if self.config.dry_run:
            entry.closed = True
            entry.close_price = close_price
            entry.close_reason = reason
            if trade.direction == "long":
                entry.pnl = (close_price - entry.price) * entry.lots * tick_value
            else:
                entry.pnl = (entry.price - close_price) * entry.lots * tick_value
            print(f"  [DRY] L{entry.level} 청산: {reason} @ {close_price:.2f} PnL: ${entry.pnl:.2f}")
        else:
            position = mt5.positions_get(ticket=entry.ticket)
            if position:
                pos = position[0]
                order_type = mt5.ORDER_TYPE_SELL if trade.direction == "long" else mt5.ORDER_TYPE_BUY
                tick = mt5.symbol_info_tick(trade.symbol)
                price = tick.bid if trade.direction == "long" else tick.ask
                
                request = {
                    "action": mt5.TRADE_ACTION_DEAL,
                    "symbol": trade.symbol,
                    "volume": entry.lots,
                    "type": order_type,
                    "position": entry.ticket,
                    "price": price,
                    "magic": self.magic,
                    "comment": f"Close_{reason}",
                    "type_filling": mt5.ORDER_FILLING_IOC,
                }
                
                result = mt5.order_send(request)
                if result.retcode == mt5.TRADE_RETCODE_DONE:
                    entry.closed = True
                    entry.close_price = price
                    entry.close_reason = reason
                    entry.pnl = pos.profit
                    logger.info(f"청산: {trade.symbol} L{entry.level} {reason} PnL: ${entry.pnl:.2f}")
    
    def _finalize_trade(self, trade: ActiveTrade):
        total_pnl = sum(e.pnl for e in trade.entries if e.closed)
        
        # 미체결 지정가 주문 취소
        self._cancel_pending_orders(trade.symbol)
        
        icon = "✅" if total_pnl > 0 else "❌"
        self.send_telegram(f"{icon} {trade.symbol} 청산\nPnL: ${total_pnl:+.2f}\nTF: {trade.trend_tf}+{trade.entry_tf}")
        logger.info(f"거래 완료: {trade.symbol} ${total_pnl:+.2f}")
        
        # 매매일지 기록
        filled_entries = [e for e in trade.entries if e.filled]
        try:
            journal_entry = TradeEntry(
                timestamp=trade.entry_time.isoformat(),
                symbol=trade.symbol,
                direction=trade.direction,
                session=trade.session,
                entry_price=trade.entries[0].price if trade.entries else 0,
                lots=sum(e.lots for e in filled_entries),
                levels_filled=len(filled_entries),
                levels_total=len(trade.entries),
                sl_price=trade.sl_price,
                signal_score=trade.signal_score,
                trend=trade.trend,
                trend_tf=trade.trend_tf,
                entry_tf=trade.entry_tf,
                checks_passed=[],
                exit_timestamp=datetime.utcnow().isoformat(),
                exit_price=trade.entries[0].close_price if trade.entries else 0,
                exit_reason=trade.entries[0].close_reason if trade.entries else '',
                pnl_usd=total_pnl,
                pnl_percent=(total_pnl / self.config.account_balance) * 100,
                risk_boosted=False,
                boost_amount=0
            )
            self.journal.add_trade(journal_entry)
        except Exception as e:
            logger.warning(f"매매일지 기록 실패: {e}")
        
        if trade.symbol in self.active_trades:
            del self.active_trades[trade.symbol]
        
        self.daily_pnl += total_pnl
    
    def _generate_daily_report(self, now_kst: datetime):
        """매일 06시 보고서 생성 및 전송"""
        today = now_kst.date()
        
        # 오늘 이미 생성했으면 스킵
        if self.last_report_date == today:
            return
        
        # 06시가 아니면 스킵
        if now_kst.hour != 6:
            return
        
        try:
            # 어제 매매일지 생성
            yesterday = now_kst - timedelta(days=1)
            daily_path = self.journal.generate_daily_journal(yesterday)
            
            if daily_path:
                logger.info(f"매매일지 생성: {daily_path}")
                # 텔레그램으로 파일 전송
                if self.send_telegram_file(daily_path, f"📊 매매일지 {yesterday.strftime('%Y-%m-%d')}"):
                    logger.info(f"매매일지 전송 완료")
                else:
                    self.send_telegram(f"📊 매매일지 생성됨: {yesterday.strftime('%Y-%m-%d')}\n(파일 전송 실패)")
            else:
                self.send_telegram(f"📊 {yesterday.strftime('%Y-%m-%d')} 거래 없음")
            
            # 월요일이면 주간 보고서
            if now_kst.weekday() == 0:
                week_start = now_kst - timedelta(days=7)
                weekly_path = self.journal.generate_weekly_report(week_start)
                if weekly_path:
                    logger.info(f"주간 보고서 생성: {weekly_path}")
                    self.send_telegram_file(weekly_path, "📈 주간 보고서")
            
            # 1일이면 월간 보고서
            if now_kst.day == 1:
                last_month = now_kst - timedelta(days=1)
                monthly_path = self.journal.generate_monthly_report(last_month.year, last_month.month)
                if monthly_path:
                    logger.info(f"월간 보고서 생성: {monthly_path}")
                    self.send_telegram_file(monthly_path, "📈 월간 보고서")
            
            self.last_report_date = today
            
        except Exception as e:
            logger.warning(f"보고서 생성 실패: {e}")
            self.last_report_date = today
    
    def restore_existing_positions(self):
        """기존 포지션 복원"""
        positions = mt5.positions_get()
        if not positions:
            return
        
        for pos in positions:
            if pos.magic != self.magic:
                continue
            if pos.symbol in self.active_trades:
                continue
            
            direction = "short" if pos.type == 1 else "long"
            entry = EntryLevel(
                level=1, price=pos.price_open, lots=pos.volume,
                ticket=pos.ticket, filled=True
            )
            
            trade = ActiveTrade(
                symbol=pos.symbol,
                direction=direction,
                entries=[entry],
                sl_price=pos.sl if pos.sl > 0 else pos.price_open,
                sr_level=pos.price_open,
                ktr=0,
                entry_time=datetime.utcnow(),
                session="restored",
                signal_score=0,
                trend="none",
                trend_tf="H1",
                entry_tf="M5",
                trailing_sl={1: pos.sl if pos.sl > 0 else pos.price_open}
            )
            
            self.active_trades[pos.symbol] = trade
            logger.info(f"포지션 복원: {pos.symbol} {direction} {pos.volume}랏 #{pos.ticket}")
    
    def run(self):
        """메인 루프"""
        print("="*60)
        print("김직선 KTR 실거래 봇 v3.0 - 멀티 TF")
        print("="*60)
        print(f"모드: {'DRY RUN' if self.config.dry_run else '실거래'}")
        print(f"리스크: {self.config.max_risk_percent}%")
        print(f"TF 조합:")
        for trend_tf, entry_tf in TF_COMBINATIONS:
            print(f"  {trend_tf} → {entry_tf}")
        print("="*60)
        
        if not mt5.initialize():
            print(f"MT5 초기화 실패: {mt5.last_error()}")
            return
        
        acc = mt5.account_info()
        print(f"계정: {acc.login}")
        print(f"잔고: ${acc.balance:.2f}")
        self.config.account_balance = acc.balance
        
        for sym in self.config.symbols:
            mt5.symbol_select(sym.symbol, True)
        
        self.running = True
        last_position_check = datetime.utcnow()
        
        self.send_telegram("🟢 김직선 봇 v3.0 시작 (멀티 TF)")
        logger.info("봇 시작")
        
        self.restore_existing_positions()
        
        try:
            while self.running:
                now = datetime.utcnow()
                now_kst = now + timedelta(hours=9)
                is_weekend = now.weekday() >= 5
                
                # 매일 06시 보고서 생성
                self._generate_daily_report(now_kst)
                
                session, is_obs, minutes_left = self.get_session(now)
                status = f"[{now_kst.strftime('%H:%M:%S')} KST] {session}"
                if is_obs:
                    status += " (관찰)"
                print(f"\n{status}")
                
                # 포지션 관리
                if (now - last_position_check).seconds >= self.config.position_check_interval:
                    self.check_and_manage_positions()
                    last_position_check = now
                
                # 신규 진입 스캔
                for sym_config in self.config.symbols:
                    if is_weekend and 'BTC' not in sym_config.symbol:
                        continue
                    
                    if not sym_config.enabled:
                        continue
                    
                    symbol = sym_config.symbol
                    
                    # 진입 조건 체크
                    can_enter = self.check_entry_conditions(symbol, session, is_obs)
                    
                    if symbol in self.active_trades:
                        trade = self.active_trades[symbol]
                        print(f"  {symbol}: 포지션 보유 ({trade.direction} {trade.trend_tf}+{trade.entry_tf})")
                        continue
                    
                    if not can_enter:
                        print(f"  {symbol}: 대기")
                        continue
                    
                    # v12: 모든 TF 조합 스캔 (큰TF 판단 + 작은TF 진입)
                    result = self.scan_all_tf_combinations(symbol)
                    
                    if result:
                        trend_tf, entry_tf, signal, trend, entry_reason, touch_level, is_strong = result
                        strength = "★강력" if is_strong else ""
                        print(f"  {symbol}: ✓ {trend_tf}→{entry_tf} {signal.score}/7 {trend} [{entry_reason}@{touch_level:.2f}] {strength}")
                        logger.info(f"시그널: {symbol} {trend} ({signal.score}/7) TF:{trend_tf}+{entry_tf} [{entry_reason}@{touch_level:.2f}] {strength}")
                        self.execute_entry_v12(symbol, trend_tf, entry_tf, signal, trend, 
                                               entry_reason, touch_level, sym_config.weight, session, is_strong)
                    else:
                        print(f"  {symbol}: 시그널 없음")
                
                print(f"  활성: {list(self.active_trades.keys())}")
                print(f"  다음 스캔: {self.config.scan_interval}초")
                time.sleep(self.config.scan_interval)
                
        except KeyboardInterrupt:
            print("\n봇 종료")
        finally:
            self.send_telegram("🔴 김직선 봇 v3.0 종료")
            mt5.shutdown()


def load_config() -> dict:
    """config.json에서 설정 로드"""
    config_path = "config.json"
    if os.path.exists(config_path):
        with open(config_path, 'r') as f:
            return json.load(f)
    return {}


def main():
    # config.json에서 텔레그램 설정 로드
    file_config = load_config()
    
    config = LiveConfig(
        max_risk_percent=7.0,
        daily_loss_limit=10.0,
        symbols=[
            SymbolConfig("NAS100", 30.0),
            SymbolConfig("BTCUSD", 25.0),
            SymbolConfig("XAUUSD", 20.0),
            SymbolConfig("EURUSD", 15.0),
            SymbolConfig("USOUSD", 10.0),
        ],
        scan_interval=60,
        position_check_interval=10,
        dry_run=False,
        min_score=4,
        telegram_token=file_config.get('telegram_token', os.environ.get('TELEGRAM_TOKEN', '')),
        telegram_chat_id=file_config.get('telegram_chat_id', os.environ.get('TELEGRAM_CHAT_ID', '')),
    )
    
    if config.telegram_token:
        print(f"텔레그램 연결됨: {config.telegram_chat_id}")
    else:
        print("⚠️ 텔레그램 미설정 (config.json 또는 환경변수 필요)")
    
    bot = LiveTraderV3(config)
    bot.run()


if __name__ == "__main__":
    main()
