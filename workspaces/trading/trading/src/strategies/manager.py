"""
전략 매니저 - 여러 전략을 관리하고 실행
"""
from datetime import datetime
from typing import List, Optional, Dict
import logging

from .base import BaseStrategy, TradeSignal
from .ktr_strategy import KTRStrategy
from .wm_strategy import WMPatternStrategy

logger = logging.getLogger(__name__)


class StrategyManager:
    """전략 매니저"""
    
    def __init__(self):
        self.strategies: List[BaseStrategy] = []
        self.active_trades: Dict[str, str] = {}  # symbol -> strategy_name
    
    def add_strategy(self, strategy: BaseStrategy):
        """전략 추가"""
        self.strategies.append(strategy)
        logger.info(f"전략 추가: {strategy}")
    
    def remove_strategy(self, name: str):
        """전략 제거"""
        self.strategies = [s for s in self.strategies if s.name != name]
    
    def enable_strategy(self, name: str):
        """전략 활성화"""
        for s in self.strategies:
            if s.name == name:
                s.enabled = True
                logger.info(f"전략 활성화: {name}")
    
    def disable_strategy(self, name: str):
        """전략 비활성화"""
        for s in self.strategies:
            if s.name == name:
                s.enabled = False
                logger.info(f"전략 비활성화: {name}")
    
    def get_status(self) -> str:
        """전략 상태"""
        lines = ["=== 전략 상태 ==="]
        for s in self.strategies:
            status = "✅ ON" if s.enabled else "❌ OFF"
            lines.append(f"  {s.name}: {status}")
        return "\n".join(lines)
    
    def scan_all(self, symbol: str, current_time: datetime) -> Optional[TradeSignal]:
        """
        모든 활성 전략 스캔
        Returns: 첫 번째 시그널 (우선순위 순)
        """
        # 이미 포지션 있으면 스킵
        if symbol in self.active_trades:
            return None
        
        for strategy in self.strategies:
            if not strategy.enabled:
                continue
            
            try:
                signal = strategy.scan(symbol, current_time)
                if signal:
                    ktr = signal.extra.get('ktr', 0) if signal.extra else 0
                    logger.info(f"[{strategy.name}] {symbol} 시그널: {signal.direction} @ {signal.entry_price:.2f} | SL={signal.sl_price:.2f} TP={signal.tp_price:.2f} KTR={ktr:.2f}")
                    return signal
            except Exception as e:
                logger.error(f"[{strategy.name}] 스캔 오류: {e}")
        
        return None
    
    def record_trade(self, symbol: str, strategy_name: str):
        """거래 기록"""
        self.active_trades[symbol] = strategy_name
    
    def close_trade(self, symbol: str):
        """거래 종료"""
        if symbol in self.active_trades:
            del self.active_trades[symbol]
    
    def get_strategy(self, name: str) -> Optional[BaseStrategy]:
        """전략 조회"""
        for s in self.strategies:
            if s.name == name:
                return s
        return None


def create_default_manager() -> StrategyManager:
    """기본 전략 매니저 생성"""
    manager = StrategyManager()
    
    # 기존 김직선 전략 (활성화)
    manager.add_strategy(KTRStrategy(enabled=True))
    
    # W/M 패턴 전략 (비활성화 - 검증 후 활성화)
    manager.add_strategy(WMPatternStrategy(enabled=False))
    
    return manager
