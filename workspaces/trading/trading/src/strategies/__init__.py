"""
Trading Strategies Module
"""
from .base import BaseStrategy, TradeSignal
from .ktr_strategy import KTRStrategy
from .wm_strategy import WMPatternStrategy

__all__ = [
    'BaseStrategy',
    'TradeSignal', 
    'KTRStrategy',
    'WMPatternStrategy',
]
