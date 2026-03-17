"""
전략 베이스 클래스
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional, Dict, List
from datetime import datetime


@dataclass
class TradeSignal:
    """거래 시그널"""
    symbol: str
    direction: str  # "long" or "short"
    entry_price: float
    sl_price: float
    tp_price: float
    strategy: str  # 전략 이름
    reason: str    # 진입 사유
    tf: str = ""   # 타임프레임
    is_strong: bool = False  # 강력 시그널 여부
    extra: Dict = None  # 추가 데이터


class BaseStrategy(ABC):
    """전략 베이스 클래스"""
    
    def __init__(self, name: str, enabled: bool = True):
        self.name = name
        self.enabled = enabled
        self.last_signal_time: Dict[str, datetime] = {}  # 심볼별 마지막 시그널 시간
        self.cooldown_minutes: int = 20  # 쿨다운 (분)
    
    @abstractmethod
    def scan(self, symbol: str, current_time: datetime) -> Optional[TradeSignal]:
        """
        시그널 스캔
        Returns: TradeSignal or None
        """
        pass
    
    @abstractmethod
    def get_entries(self, signal: TradeSignal, balance: float, risk_pct: float,
                    symbol_weight: float = 100.0) -> List[Dict]:
        """
        분할 진입 계산 (심볼별 비중 적용)
        Returns: [{'level': 1, 'price': ..., 'lots': ...}, ...]
        """
        pass
    
    def can_trade(self, symbol: str, current_time: datetime) -> bool:
        """쿨다운 체크"""
        if symbol not in self.last_signal_time:
            return True
        
        elapsed = (current_time - self.last_signal_time[symbol]).total_seconds()
        return elapsed >= self.cooldown_minutes * 60
    
    def record_signal(self, symbol: str, current_time: datetime):
        """시그널 기록"""
        self.last_signal_time[symbol] = current_time
    
    def __repr__(self):
        status = "ON" if self.enabled else "OFF"
        return f"{self.name}[{status}]"
