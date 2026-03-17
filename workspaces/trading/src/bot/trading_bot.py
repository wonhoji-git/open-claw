"""
김직선 트레이딩 봇
- 더캔이지추격깨 전략 자동 감지
- KTR 구간 매매 자동 포지션 사이징
- MT5 연동 (준비 중)
"""

import sys
sys.path.append('..')

import time
import json
from datetime import datetime
from typing import Dict, Optional, Callable
from dataclasses import dataclass

from strategy.detector import KimJikseonDetector, Signal, StrategySignal
from trading.position_manager import PositionManager, TradeSetup
from analysis.volume_profile import VolumeProfileAnalyzer
from analysis.ktr_position_calc import calculate_position_sizes


@dataclass
class BotConfig:
    """봇 설정"""
    symbol: str = "USTEC"
    timeframe: str = "5m"
    
    # 리스크 설정
    margin: float = 10000
    risk_percent: float = 2.0
    max_positions: int = 3
    
    # KTR 설정
    default_ktr: float = 50
    intervals: int = 3
    
    # 전략 설정
    min_checks: int = 4  # 최소 체크 수
    
    # 실행 설정
    check_interval: int = 60  # 초


class TradingBot:
    """김직선 트레이딩 봇"""
    
    def __init__(self, config: BotConfig = None):
        self.config = config or BotConfig()
        
        # 전략 감지기
        self.detector = KimJikseonDetector(
            min_checks=self.config.min_checks
        )
        
        # 포지션 관리자
        self.position_manager = PositionManager(
            default_margin=self.config.margin,
            default_risk=self.config.risk_percent
        )
        
        # 볼륨 프로파일 분석기
        self.vp_analyzer = VolumeProfileAnalyzer()
        
        # 상태
        self.is_running = False
        self.last_signal: Optional[StrategySignal] = None
        self.active_setup: Optional[TradeSetup] = None
        
        # 콜백
        self.on_signal: Optional[Callable] = None
        self.on_entry: Optional[Callable] = None
        self.on_exit: Optional[Callable] = None
        
        # 로그
        self.logs = []
    
    def log(self, message: str, level: str = "INFO"):
        """로그 기록"""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_entry = f"[{timestamp}] [{level}] {message}"
        self.logs.append(log_entry)
        print(log_entry)
    
    def analyze(self, df) -> StrategySignal:
        """
        데이터 분석
        
        Args:
            df: OHLCV 데이터프레임
            
        Returns:
            StrategySignal
        """
        signal = self.detector.analyze(df)
        self.last_signal = signal
        
        # 시그널 로그
        self.log(f"분석: {signal}")
        
        # 콜백 호출
        if self.on_signal:
            self.on_signal(signal)
        
        return signal
    
    def create_setup_from_signal(
        self, 
        signal: StrategySignal,
        ktr: Optional[float] = None
    ) -> Optional[TradeSetup]:
        """
        시그널로부터 트레이드 셋업 생성
        
        Args:
            signal: 전략 시그널
            ktr: KTR (미지정시 기본값)
            
        Returns:
            TradeSetup or None
        """
        if signal.signal == Signal.NONE:
            return None
        
        ktr = ktr or self.config.default_ktr
        
        setup = self.position_manager.create_setup(
            symbol=self.config.symbol,
            side=signal.signal.value,
            entry_start=signal.price,
            ktr=ktr,
            intervals=self.config.intervals
        )
        
        self.active_setup = setup
        self.log(f"셋업 생성: {self.config.symbol} {signal.signal.value.upper()}")
        self.log(f"  진입: {setup.entry_start}, KTR: {ktr}, 구간: {self.config.intervals}")
        
        for level in setup.levels:
            self.log(f"  {level.interval}번: {level.price} @ {level.lot_size} 랏")
        
        return setup
    
    def get_status(self) -> Dict:
        """현재 상태"""
        return {
            'running': self.is_running,
            'symbol': self.config.symbol,
            'timeframe': self.config.timeframe,
            'last_signal': str(self.last_signal) if self.last_signal else None,
            'active_setup': self.active_setup.to_dict() if self.active_setup else None,
            'config': {
                'margin': self.config.margin,
                'risk_percent': self.config.risk_percent,
                'ktr': self.config.default_ktr,
                'intervals': self.config.intervals,
                'min_checks': self.config.min_checks
            }
        }
    
    def summary(self) -> str:
        """상태 요약"""
        status = self.get_status()
        
        lines = [
            "=== 트레이딩 봇 상태 ===",
            f"종목: {status['symbol']} ({status['timeframe']})",
            f"상태: {'실행 중' if status['running'] else '중지'}",
            f"",
            f"설정:",
            f"  증거금: ${status['config']['margin']:,.0f}",
            f"  리스크: {status['config']['risk_percent']}%",
            f"  KTR: {status['config']['ktr']}pt",
            f"  구간: {status['config']['intervals']}개",
            f"  최소 체크: {status['config']['min_checks']}/7",
        ]
        
        if status['last_signal']:
            lines.extend([
                f"",
                f"마지막 시그널:",
                f"  {status['last_signal']}"
            ])
        
        if status['active_setup']:
            setup = status['active_setup']
            lines.extend([
                f"",
                f"활성 셋업:",
                f"  {setup['symbol']} {setup['side'].upper()}",
                f"  진입: {setup['entry_start']}",
                f"  손절: {setup['stop_loss']}",
                f"  익절: {setup['take_profit']}",
                f"  총 랏: {setup['total_lots']:.3f}"
            ])
        
        return "\n".join(lines)


def demo():
    """데모"""
    import numpy as np
    import pandas as pd
    
    print("=== 김직선 트레이딩 봇 데모 ===\n")
    
    # 봇 설정
    config = BotConfig(
        symbol="USTEC",
        margin=10000,
        risk_percent=2,
        default_ktr=50,
        intervals=3,
        min_checks=3  # 데모용으로 낮춤
    )
    
    bot = TradingBot(config)
    
    # 샘플 데이터 (하락 후 반등 시나리오)
    np.random.seed(123)
    n = 200
    
    # 하락 후 반등 패턴
    trend = np.concatenate([
        np.linspace(0, -15, 150),  # 하락
        np.linspace(-15, -10, 50)   # 반등
    ])
    noise = np.random.randn(n) * 1
    prices = 21500 + trend + noise
    
    # 마지막 봉을 망치형으로 조작
    df = pd.DataFrame({
        'open': prices + np.random.randn(n) * 0.3,
        'high': prices + np.abs(np.random.randn(n) * 1),
        'low': prices - np.abs(np.random.randn(n) * 1),
        'close': prices + np.random.randn(n) * 0.3,
        'volume': np.random.randint(1000, 10000, n)
    }, index=pd.date_range('2024-01-01', periods=n, freq='5min'))
    
    # 마지막 캔들을 망치형으로
    df.iloc[-1, df.columns.get_loc('low')] = df.iloc[-1]['close'] - 30
    
    # 분석
    signal = bot.analyze(df)
    
    print("\n" + bot.detector.get_check_summary(signal))
    
    # 시그널이 있으면 셋업 생성
    if signal.signal != Signal.NONE:
        setup = bot.create_setup_from_signal(signal)
        print("\n" + bot.position_manager.get_setup_summary(setup))
    
    print("\n" + "=" * 50)
    print(bot.summary())


if __name__ == "__main__":
    demo()
