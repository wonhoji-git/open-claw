"""
포지션 관리자
- KTR 구간 매매 로직 통합
- 진입/청산 관리
- 리스크 계산
"""

import sys
sys.path.append('..')

from dataclasses import dataclass, field
from typing import List, Dict, Optional
from enum import Enum
from datetime import datetime

from analysis.ktr_position_calc import (
    KTRPositionCalculator, 
    Instrument, 
    PositionResult,
    calculate_position_sizes
)


class PositionSide(Enum):
    LONG = "long"
    SHORT = "short"


class PositionStatus(Enum):
    PENDING = "pending"      # 대기 중
    OPEN = "open"            # 진입됨
    CLOSED = "closed"        # 청산됨
    CANCELLED = "cancelled"  # 취소됨


@dataclass
class EntryLevel:
    """진입 레벨"""
    interval: int           # 구간 번호
    price: float            # 진입 가격
    lot_size: float         # 랏 크기
    status: PositionStatus = PositionStatus.PENDING
    entry_time: Optional[datetime] = None
    exit_time: Optional[datetime] = None
    exit_price: Optional[float] = None
    pnl: Optional[float] = None


@dataclass
class TradeSetup:
    """트레이드 셋업"""
    symbol: str
    side: PositionSide
    entry_start: float      # 1구간 진입가
    ktr: float              # 1구간 거리
    intervals: int          # 총 구간 수
    stop_loss: float        # 손절가
    take_profit: float      # 익절가
    
    margin: float           # 증거금
    risk_percent: float     # 리스크 %
    
    levels: List[EntryLevel] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    status: str = "active"
    
    def __post_init__(self):
        if not self.levels:
            self._calculate_levels()
    
    def _calculate_levels(self):
        """KTR 기반 진입 레벨 계산"""
        # 종목 매핑
        inst_map = {
            'USTEC': Instrument.NASDAQ,
            'NAS100': Instrument.NASDAQ,
            'XAUUSD': Instrument.GOLD,
            'GOLD': Instrument.GOLD,
            'BTCUSD': Instrument.BITCOIN,
        }
        instrument = inst_map.get(self.symbol, Instrument.NASDAQ)
        
        # KTR 계산기
        calc = KTRPositionCalculator(
            margin=self.margin,
            risk_percent=self.risk_percent,
            ktr=self.ktr,
            instrument=instrument
        )
        
        # 동일손실 방식으로 포지션 크기 계산
        positions = calc.calculate_equal_loss(self.intervals)
        
        # 진입 레벨 생성
        for pos in positions:
            if self.side == PositionSide.LONG:
                # 롱: 가격이 내려갈수록 진입
                entry_price = self.entry_start - (pos.interval - 1) * self.ktr
            else:
                # 숏: 가격이 올라갈수록 진입
                entry_price = self.entry_start + (pos.interval - 1) * self.ktr
            
            self.levels.append(EntryLevel(
                interval=pos.interval,
                price=round(entry_price, 2),
                lot_size=pos.lot_size
            ))
    
    def get_total_lots(self) -> float:
        """총 랏 수"""
        return sum(level.lot_size for level in self.levels)
    
    def get_open_lots(self) -> float:
        """진입된 랏 수"""
        return sum(
            level.lot_size 
            for level in self.levels 
            if level.status == PositionStatus.OPEN
        )
    
    def get_average_price(self) -> Optional[float]:
        """평균 진입가"""
        open_levels = [l for l in self.levels if l.status == PositionStatus.OPEN]
        if not open_levels:
            return None
        
        total_value = sum(l.price * l.lot_size for l in open_levels)
        total_lots = sum(l.lot_size for l in open_levels)
        return round(total_value / total_lots, 2) if total_lots > 0 else None
    
    def check_entry(self, current_price: float) -> Optional[EntryLevel]:
        """현재가 기준 진입 가능한 레벨 확인"""
        for level in self.levels:
            if level.status != PositionStatus.PENDING:
                continue
            
            if self.side == PositionSide.LONG:
                # 롱: 현재가가 진입가 이하면 진입
                if current_price <= level.price:
                    return level
            else:
                # 숏: 현재가가 진입가 이상이면 진입
                if current_price >= level.price:
                    return level
        
        return None
    
    def check_stop_loss(self, current_price: float) -> bool:
        """손절 확인"""
        if self.side == PositionSide.LONG:
            return current_price <= self.stop_loss
        else:
            return current_price >= self.stop_loss
    
    def check_take_profit(self, current_price: float) -> bool:
        """익절 확인"""
        if self.side == PositionSide.LONG:
            return current_price >= self.take_profit
        else:
            return current_price <= self.take_profit
    
    def to_dict(self) -> Dict:
        """딕셔너리 변환"""
        return {
            'symbol': self.symbol,
            'side': self.side.value,
            'entry_start': self.entry_start,
            'ktr': self.ktr,
            'intervals': self.intervals,
            'stop_loss': self.stop_loss,
            'take_profit': self.take_profit,
            'margin': self.margin,
            'risk_percent': self.risk_percent,
            'total_lots': self.get_total_lots(),
            'average_price': self.get_average_price(),
            'levels': [
                {
                    'interval': l.interval,
                    'price': l.price,
                    'lot_size': l.lot_size,
                    'status': l.status.value
                }
                for l in self.levels
            ],
            'status': self.status
        }


class PositionManager:
    """포지션 관리자"""
    
    def __init__(self, default_margin: float = 10000, default_risk: float = 2):
        self.default_margin = default_margin
        self.default_risk = default_risk
        self.active_setups: Dict[str, TradeSetup] = {}
        self.history: List[TradeSetup] = []
    
    def create_setup(
        self,
        symbol: str,
        side: str,
        entry_start: float,
        ktr: float,
        intervals: int = 3,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        margin: Optional[float] = None,
        risk_percent: Optional[float] = None
    ) -> TradeSetup:
        """
        트레이드 셋업 생성
        
        Args:
            symbol: 종목 (USTEC, XAUUSD, BTCUSD)
            side: 방향 (long/short)
            entry_start: 1구간 진입가
            ktr: 1구간 거리 (포인트)
            intervals: 구간 수
            stop_loss: 손절가 (미지정시 자동 계산)
            take_profit: 익절가
            margin: 증거금
            risk_percent: 리스크 %
        
        Returns:
            TradeSetup
        """
        side_enum = PositionSide.LONG if side.lower() == 'long' else PositionSide.SHORT
        
        # 기본값
        margin = margin or self.default_margin
        risk_percent = risk_percent or self.default_risk
        
        # 손절가 자동 계산 (마지막 구간 + 1 KTR)
        if stop_loss is None:
            if side_enum == PositionSide.LONG:
                stop_loss = entry_start - intervals * ktr
            else:
                stop_loss = entry_start + intervals * ktr
        
        # 익절가 자동 계산 (진입가 + 2 KTR)
        if take_profit is None:
            if side_enum == PositionSide.LONG:
                take_profit = entry_start + 2 * ktr
            else:
                take_profit = entry_start - 2 * ktr
        
        setup = TradeSetup(
            symbol=symbol,
            side=side_enum,
            entry_start=entry_start,
            ktr=ktr,
            intervals=intervals,
            stop_loss=stop_loss,
            take_profit=take_profit,
            margin=margin,
            risk_percent=risk_percent
        )
        
        # 활성 셋업에 추가
        setup_id = f"{symbol}_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        self.active_setups[setup_id] = setup
        
        return setup
    
    def get_setup_summary(self, setup: TradeSetup) -> str:
        """셋업 요약 문자열"""
        lines = [
            f"=== {setup.symbol} {setup.side.value.upper()} ===",
            f"진입 시작: {setup.entry_start}",
            f"KTR: {setup.ktr}pt",
            f"구간: {setup.intervals}개",
            f"손절: {setup.stop_loss}",
            f"익절: {setup.take_profit}",
            f"",
            "진입 레벨:",
        ]
        
        for level in setup.levels:
            lines.append(
                f"  {level.interval}번: {level.price} @ {level.lot_size} 랏"
            )
        
        lines.extend([
            f"",
            f"총 랏: {setup.get_total_lots():.3f}",
            f"리스크: ${setup.margin * setup.risk_percent / 100:.2f} "
            f"({setup.risk_percent}%)"
        ])
        
        return "\n".join(lines)


def test():
    """테스트"""
    print("=== 포지션 관리자 테스트 ===\n")
    
    pm = PositionManager(default_margin=10000, default_risk=2)
    
    # 나스닥 롱 셋업
    setup = pm.create_setup(
        symbol="USTEC",
        side="long",
        entry_start=21500,
        ktr=50,
        intervals=3
    )
    
    print(pm.get_setup_summary(setup))
    print("\n" + "-" * 40)
    print("\nJSON:")
    import json
    print(json.dumps(setup.to_dict(), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    test()
