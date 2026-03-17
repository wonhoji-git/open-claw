"""
김직선 KTR 포지션 사이즈 계산기
https://ktrlots.com 로직 분석 기반

구간 매매 (분할 진입) 시 최적의 랏 사이즈 계산
"""

from dataclasses import dataclass
from typing import List, Dict
from enum import Enum


class Instrument(Enum):
    """거래 종목"""
    NASDAQ = ("NASDAQ", 1, "NAS100", "USTEC")           # $1 per 0.01 lot per 1pt
    GOLD = ("GOLD", 100, "XAUUSD", "GOLD")              # $100 per 1 lot per 1pt
    OIL = ("OIL", 100, "USOIL", "CL")                   # $100 per 1 lot per 1pt
    EURUSD = ("EURUSD", 100000, "EURUSD", "EUR/USD")    # $100,000 per 1 lot per 1pip
    BITCOIN = ("BITCOIN", 1, "BTCUSD", "BTC")           # $1 per 0.01 lot per 1pt
    USDJPY = ("USDJPY", 688, "USDJPY", "USD/JPY")       # ~$688 per 1 lot per 1pip
    
    def __init__(self, name: str, tick_value: float, mt5_symbol: str, alias: str):
        self._name = name
        self.tick_value = tick_value
        self.mt5_symbol = mt5_symbol
        self.alias = alias


@dataclass
class PositionResult:
    """포지션 계산 결과"""
    interval: int           # 구간 번호 (1부터)
    lot_size: float         # 랏 크기
    stop_distance: float    # 손절 거리 (KTR 기준)
    max_loss: float         # 최대 손실 ($)
    profit_per_ktr: float   # 1 KTR 상승 시 수익 ($)


class KTRPositionCalculator:
    """
    김직선 KTR 포지션 계산기
    
    동일손실 방식:
        - 각 구간 진입 시 동일한 금액의 손실을 감수
        - 나중에 진입할수록 더 큰 랏 (손절폭이 작으므로)
        
    차등손실 방식:
        - 나중에 진입할수록 더 작은 손실 감수
        - 리스크 분산
    """
    
    def __init__(
        self,
        margin: float,
        risk_percent: float,
        ktr: float,
        instrument: Instrument = Instrument.NASDAQ
    ):
        """
        Args:
            margin: 증거금 ($)
            risk_percent: 리스크 비율 (%)
            ktr: KTR (1구간 거리, 포인트/핍)
            instrument: 거래 종목
        """
        self.margin = margin
        self.risk_percent = risk_percent
        self.ktr = ktr
        self.instrument = instrument
        self.tick_value = instrument.tick_value
        
        # 총 리스크 금액
        self.total_risk = margin * risk_percent / 100
    
    def calculate_equal_loss(self, intervals: int) -> List[PositionResult]:
        """
        동일손실 방식 계산
        
        공식:
            - 각 포지션 최대 손실 = total_risk / N
            - i번째 포지션 손절폭 = (N - i + 1) * KTR
            - lot_i = 포지션손실 / (손절폭 * tick_value)
        
        Args:
            intervals: 구간 수 (N)
            
        Returns:
            각 구간별 포지션 정보
        """
        results = []
        loss_per_position = self.total_risk / intervals
        
        for i in range(1, intervals + 1):
            # i번째 포지션의 손절폭 (마지막 구간까지의 거리)
            stop_distance = (intervals - i + 1) * self.ktr
            
            # 랏 계산
            lot_size = loss_per_position / (stop_distance * self.tick_value)
            
            # 1 KTR 상승 시 수익
            profit = lot_size * self.ktr * self.tick_value
            
            results.append(PositionResult(
                interval=i,
                lot_size=round(lot_size, 3),
                stop_distance=stop_distance,
                max_loss=round(loss_per_position, 2),
                profit_per_ktr=round(profit, 2)
            ))
        
        return results
    
    def calculate_differential_loss(self, intervals: int) -> List[PositionResult]:
        """
        차등손실 방식 계산
        
        공식:
            - 늦은 포지션일수록 적은 리스크
            - 가중치: 1/i (i번째 포지션)
            - 마지막 두 포지션은 동일 가중치
        
        Args:
            intervals: 구간 수 (N)
            
        Returns:
            각 구간별 포지션 정보
        """
        results = []
        
        # 가중치 계산 (1, 1/2, 1/3, ..., 단 마지막 두개는 같음)
        weights = []
        for i in range(1, intervals + 1):
            if i >= intervals - 1:
                weights.append(1 / (intervals - 1) if intervals > 1 else 1)
            else:
                weights.append(1 / i)
        
        total_weight = sum(weights)
        
        for i in range(1, intervals + 1):
            # 가중치에 따른 리스크 배분
            position_risk = self.total_risk * (weights[i-1] / total_weight)
            
            # 손절폭
            stop_distance = (intervals - i + 1) * self.ktr
            
            # 랏 계산
            lot_size = position_risk / (stop_distance * self.tick_value)
            
            # 1 KTR 상승 시 수익
            profit = lot_size * self.ktr * self.tick_value
            
            results.append(PositionResult(
                interval=i,
                lot_size=round(lot_size, 3),
                stop_distance=stop_distance,
                max_loss=round(position_risk, 2),
                profit_per_ktr=round(profit, 2)
            ))
        
        return results
    
    def summary(self, intervals: int) -> Dict:
        """
        계산 결과 요약
        """
        equal = self.calculate_equal_loss(intervals)
        diff = self.calculate_differential_loss(intervals)
        
        return {
            'settings': {
                'margin': self.margin,
                'risk_percent': self.risk_percent,
                'total_risk': self.total_risk,
                'ktr': self.ktr,
                'instrument': self.instrument._name,
                'intervals': intervals
            },
            'equal_loss': {
                'lots': [p.lot_size for p in equal],
                'total_lots': sum(p.lot_size for p in equal),
                'total_profit_per_ktr': sum(p.profit_per_ktr for p in equal)
            },
            'differential_loss': {
                'lots': [p.lot_size for p in diff],
                'total_lots': sum(p.lot_size for p in diff),
                'total_profit_per_ktr': sum(p.profit_per_ktr for p in diff)
            }
        }


def calculate_position_sizes(
    margin: float,
    risk_percent: float,
    intervals: int,
    ktr: float,
    instrument: str = "NASDAQ",
    method: str = "equal"
) -> Dict:
    """
    편의 함수: 포지션 사이즈 계산
    
    Args:
        margin: 증거금 ($)
        risk_percent: 리스크 (%)
        intervals: 구간 수
        ktr: KTR (포인트)
        instrument: 종목 (NASDAQ, GOLD, BITCOIN 등)
        method: "equal" 또는 "differential"
    
    Returns:
        계산 결과 딕셔너리
    """
    # 종목 매핑
    inst_map = {
        'NASDAQ': Instrument.NASDAQ,
        'NAS100': Instrument.NASDAQ,
        'USTEC': Instrument.NASDAQ,
        'GOLD': Instrument.GOLD,
        'XAUUSD': Instrument.GOLD,
        'OIL': Instrument.OIL,
        'USOIL': Instrument.OIL,
        'EURUSD': Instrument.EURUSD,
        'BITCOIN': Instrument.BITCOIN,
        'BTCUSD': Instrument.BITCOIN,
        'USDJPY': Instrument.USDJPY
    }
    
    inst = inst_map.get(instrument.upper(), Instrument.NASDAQ)
    calc = KTRPositionCalculator(margin, risk_percent, ktr, inst)
    
    if method == "equal":
        results = calc.calculate_equal_loss(intervals)
    else:
        results = calc.calculate_differential_loss(intervals)
    
    return {
        'lots': [r.lot_size for r in results],
        'profits': [r.profit_per_ktr for r in results],
        'max_losses': [r.max_loss for r in results],
        'total_lots': sum(r.lot_size for r in results),
        'total_profit_per_ktr': sum(r.profit_per_ktr for r in results)
    }


def test():
    """테스트 - ktrlots.com 결과와 비교"""
    print("=== KTR 포지션 계산기 테스트 ===\n")
    
    # 테스트 1: 나스닥 3구간
    calc = KTRPositionCalculator(
        margin=10000,
        risk_percent=2,
        ktr=50,
        instrument=Instrument.NASDAQ
    )
    
    print("설정: 증거금=$10,000, 리스크=2%, KTR=50, 나스닥")
    print("-" * 50)
    
    print("\n[동일손실 방식]")
    equal = calc.calculate_equal_loss(3)
    for p in equal:
        print(f"  {p.interval}번 포지션: {p.lot_size} 랏, "
              f"손절폭={p.stop_distance}pt, 손실=${p.max_loss}, "
              f"수익/KTR=${p.profit_per_ktr}")
    
    print("\n[차등손실 방식]")
    diff = calc.calculate_differential_loss(3)
    for p in diff:
        print(f"  {p.interval}번 포지션: {p.lot_size} 랏, "
              f"손절폭={p.stop_distance}pt, 손실=${p.max_loss}, "
              f"수익/KTR=${p.profit_per_ktr}")
    
    # ktrlots.com 결과와 비교
    print("\n[ktrlots.com 결과 비교]")
    print("  동일손실 예상: [0.444, 0.666, 1.333]")
    print(f"  계산 결과:    {[p.lot_size for p in equal]}")
    print("  차등손실 예상: [0.761, 0.571, 0.571]")
    print(f"  계산 결과:    {[p.lot_size for p in diff]}")
    
    # 요약
    print("\n" + "=" * 50)
    summary = calc.summary(3)
    print(f"총 랏수 (동일): {summary['equal_loss']['total_lots']:.3f}")
    print(f"총 랏수 (차등): {summary['differential_loss']['total_lots']:.3f}")


if __name__ == "__main__":
    test()
