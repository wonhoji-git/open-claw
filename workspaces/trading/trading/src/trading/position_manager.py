"""
KTR 포지션 매니저
- 분할 진입 (3단계)
- 균등 손실 배분
- 자동 손절/익절
"""

import MetaTrader5 as mt5
from dataclasses import dataclass
from typing import List, Optional, Tuple
import math


@dataclass
class EntryLevel:
    """진입 레벨"""
    price: float
    lots: float
    sl: float
    tp: float
    level: int  # 1, 2, 3


@dataclass
class PositionPlan:
    """포지션 계획"""
    symbol: str
    direction: str  # 'long' or 'short'
    entries: List[EntryLevel]
    total_lots: float
    total_risk: float
    risk_reward: float


class KTRCalculator:
    """
    KTR (균등 손실) 포지션 계산기
    
    ktrlots.com 공식 역설계:
    - 각 진입 레벨에서 손실액이 동일하도록 랏 계산
    - lot_i = (totalRisk/N) / ((N-i+1) * KTR * tick_value)
    """
    
    # 상품별 틱 가치 (1랏 기준, 1포인트당)
    TICK_VALUES = {
        'NAS100': 1.0,      # 나스닥: $1 per point per lot
        'US30': 1.0,        # 다우
        'US2000': 1.0,      # 러셀
        'XAUUSD': 100.0,    # 금: $100 per point per lot
        'XAGUSD': 50.0,     # 은
        'BTCUSD': 1.0,      # 비트코인
        'USDJPY': 6.88,     # 달러엔 (변동)
        'EURUSD': 10.0,     # 유로달러
        'GBPUSD': 10.0,     # 파운드달러
    }
    
    def __init__(self, account_balance: float, risk_percent: float = 1.0):
        """
        Args:
            account_balance: 계좌 잔고
            risk_percent: 1회 거래 리스크 (%, 기본 1%)
        """
        self.account_balance = account_balance
        self.risk_percent = risk_percent
        self.total_risk = account_balance * (risk_percent / 100)
    
    def get_tick_value(self, symbol: str) -> float:
        """심볼의 틱 가치 반환"""
        for key, value in self.TICK_VALUES.items():
            if key in symbol.upper():
                return value
        return 1.0  # 기본값
    
    def calculate_ktr(self, entry_prices: List[float], sl_price: float) -> float:
        """
        KTR (평균 손절폭) 계산
        
        Args:
            entry_prices: 진입가 리스트 [entry1, entry2, entry3]
            sl_price: 손절가
        
        Returns:
            KTR (평균 손절폭, 포인트)
        """
        distances = [abs(price - sl_price) for price in entry_prices]
        return sum(distances) / len(distances)
    
    def calculate_lots(
        self, 
        symbol: str,
        entry_prices: List[float], 
        sl_price: float,
        tp_price: float
    ) -> PositionPlan:
        """
        균등 손실 랏 계산
        
        Args:
            symbol: 심볼
            entry_prices: 진입가 리스트 (최대 3개)
            sl_price: 손절가
            tp_price: 익절가
        
        Returns:
            PositionPlan
        """
        n = len(entry_prices)
        tick_value = self.get_tick_value(symbol)
        ktr = self.calculate_ktr(entry_prices, sl_price)
        
        # 방향 판단
        direction = "long" if entry_prices[0] < tp_price else "short"
        
        entries = []
        total_lots = 0
        
        for i, entry_price in enumerate(entry_prices):
            # 균등 손실 공식: lot_i = (totalRisk/N) / ((N-i) * KTR * tick_value)
            # i는 0부터 시작, 멀수록 큰 랏
            distance_to_sl = abs(entry_price - sl_price)
            
            # 각 레벨의 리스크 배분 (균등)
            level_risk = self.total_risk / n
            
            # 랏 계산
            lots = level_risk / (distance_to_sl * tick_value)
            lots = max(0.01, round(lots, 2))  # 최소 0.01랏
            
            entries.append(EntryLevel(
                price=entry_price,
                lots=lots,
                sl=sl_price,
                tp=tp_price,
                level=i + 1
            ))
            total_lots += lots
        
        # 리스크/리워드 계산
        avg_entry = sum(e.price for e in entries) / len(entries)
        risk_points = abs(avg_entry - sl_price)
        reward_points = abs(tp_price - avg_entry)
        risk_reward = reward_points / risk_points if risk_points > 0 else 0
        
        return PositionPlan(
            symbol=symbol,
            direction=direction,
            entries=entries,
            total_lots=round(total_lots, 2),
            total_risk=self.total_risk,
            risk_reward=round(risk_reward, 2)
        )


class PositionManager:
    """MT5 포지션 관리자"""
    
    def __init__(self, magic_number: int = 123456):
        self.magic = magic_number
    
    def place_order(
        self,
        symbol: str,
        order_type: str,  # 'buy' or 'sell'
        lots: float,
        price: float = 0,  # 0이면 시장가
        sl: float = 0,
        tp: float = 0,
        comment: str = "",
        require_sl: bool = True  # SL 필수 여부
    ) -> Optional[int]:
        """
        주문 실행
        
        Returns:
            주문 티켓 번호 (실패시 None)
        """
        # SL 필수 검증
        if require_sl and sl == 0:
            print(f"⚠️ SL 미설정! 주문 거부 (안전장치)")
            return None
        
        symbol_info = mt5.symbol_info(symbol)
        if symbol_info is None:
            print(f"심볼 정보 없음: {symbol}")
            return None
        
        if not symbol_info.visible:
            mt5.symbol_select(symbol, True)
        
        point = symbol_info.point
        stops_level = symbol_info.trade_stops_level * point
        
        # 최소 SL/TP 거리 체크 및 조정
        if sl != 0:
            tick = mt5.symbol_info_tick(symbol)
            current_price = tick.ask if order_type == 'buy' else tick.bid
            sl_distance = abs(current_price - sl)
            
            if sl_distance < stops_level:
                # 최소 거리로 조정
                if order_type == 'buy':
                    sl = current_price - stops_level - point
                else:
                    sl = current_price + stops_level + point
                print(f"  ⚠️ SL 조정: 최소거리 {stops_level:.2f} 적용")
        
        if tp != 0:
            tick = mt5.symbol_info_tick(symbol)
            current_price = tick.ask if order_type == 'buy' else tick.bid
            tp_distance = abs(current_price - tp)
            
            if tp_distance < stops_level:
                # 최소 거리로 조정
                if order_type == 'buy':
                    tp = current_price + stops_level + point
                else:
                    tp = current_price - stops_level - point
                print(f"  ⚠️ TP 조정: 최소거리 {stops_level:.2f} 적용")
        
        # 주문 타입 결정
        is_market_order = (price == 0)
        
        if is_market_order:
            # 시장가
            tick = mt5.symbol_info_tick(symbol)
            if order_type == 'buy':
                order_type_mt5 = mt5.ORDER_TYPE_BUY
                price = tick.ask
            else:
                order_type_mt5 = mt5.ORDER_TYPE_SELL
                price = tick.bid
        else:
            # 지정가
            if order_type == 'buy':
                order_type_mt5 = mt5.ORDER_TYPE_BUY_LIMIT
            else:
                order_type_mt5 = mt5.ORDER_TYPE_SELL_LIMIT
        
        request = {
            "action": mt5.TRADE_ACTION_DEAL if is_market_order else mt5.TRADE_ACTION_PENDING,
            "symbol": symbol,
            "volume": lots,
            "type": order_type_mt5,
            "price": price,
            "sl": sl,
            "tp": tp,
            "magic": self.magic,
            "comment": comment,
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        
        result = mt5.order_send(request)
        
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            print(f"주문 실패: {result.comment}")
            return None
        
        return result.order
    
    def execute_plan(self, plan: PositionPlan, market_order: bool = False) -> List[int]:
        """
        포지션 계획 실행
        
        Args:
            plan: 포지션 계획
            market_order: True면 첫 진입을 시장가로
        
        Returns:
            주문 티켓 리스트
        """
        tickets = []
        order_type = 'buy' if plan.direction == 'long' else 'sell'
        
        for i, entry in enumerate(plan.entries):
            # 첫 진입만 시장가 옵션
            price = 0 if (i == 0 and market_order) else entry.price
            
            ticket = self.place_order(
                symbol=plan.symbol,
                order_type=order_type,
                lots=entry.lots,
                price=price,
                sl=entry.sl,
                tp=entry.tp,
                comment=f"KTR_L{entry.level}"
            )
            
            if ticket:
                tickets.append(ticket)
                print(f"  ✓ 레벨{entry.level}: {entry.lots}랏 @ {entry.price:.2f}")
        
        return tickets
    
    def get_positions(self, symbol: str = None) -> list:
        """현재 포지션 조회"""
        if symbol:
            positions = mt5.positions_get(symbol=symbol)
        else:
            positions = mt5.positions_get()
        
        return list(positions) if positions else []
    
    def close_position(self, ticket: int) -> bool:
        """포지션 청산"""
        position = mt5.positions_get(ticket=ticket)
        if not position:
            return False
        
        position = position[0]
        
        # 반대 주문
        order_type = mt5.ORDER_TYPE_SELL if position.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY
        tick = mt5.symbol_info_tick(position.symbol)
        price = tick.bid if order_type == mt5.ORDER_TYPE_SELL else tick.ask
        
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": position.symbol,
            "volume": position.volume,
            "type": order_type,
            "position": ticket,
            "price": price,
            "magic": self.magic,
            "comment": "Close",
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        
        result = mt5.order_send(request)
        return result.retcode == mt5.TRADE_RETCODE_DONE
    
    def close_all(self, symbol: str = None) -> int:
        """전체 청산"""
        positions = self.get_positions(symbol)
        closed = 0
        
        for pos in positions:
            if self.close_position(pos.ticket):
                closed += 1
        
        return closed
    
    def verify_all_sl(self) -> List[int]:
        """
        모든 포지션의 SL 설정 여부 확인
        SL 없는 포지션 티켓 반환
        """
        positions = self.get_positions()
        no_sl_tickets = []
        
        for pos in positions:
            if pos.sl == 0:
                no_sl_tickets.append(pos.ticket)
                print(f"⚠️ SL 미설정 포지션 발견: {pos.symbol} #{pos.ticket}")
        
        return no_sl_tickets
    
    def emergency_close_no_sl(self) -> int:
        """SL 없는 포지션 긴급 청산"""
        no_sl = self.verify_all_sl()
        closed = 0
        
        for ticket in no_sl:
            print(f"🚨 긴급 청산: #{ticket}")
            if self.close_position(ticket):
                closed += 1
        
        return closed
    
    def set_sl_for_position(self, ticket: int, sl: float) -> bool:
        """기존 포지션에 SL 설정"""
        position = mt5.positions_get(ticket=ticket)
        if not position:
            return False
        
        position = position[0]
        
        request = {
            "action": mt5.TRADE_ACTION_SLTP,
            "symbol": position.symbol,
            "position": ticket,
            "sl": sl,
            "tp": position.tp,
            "magic": self.magic,
        }
        
        result = mt5.order_send(request)
        
        if result.retcode == mt5.TRADE_RETCODE_DONE:
            print(f"✓ SL 설정 완료: #{ticket} SL={sl}")
            return True
        else:
            print(f"✗ SL 설정 실패: {result.comment}")
            return False


def test_ktr():
    """KTR 계산 테스트"""
    print("=== KTR 포지션 계산 테스트 ===\n")
    
    calc = KTRCalculator(account_balance=10000, risk_percent=1.0)
    
    # 나스닥 롱 시나리오
    plan = calc.calculate_lots(
        symbol="NAS100",
        entry_prices=[21500, 21400, 21300],  # 3단계 분할 진입
        sl_price=21200,                       # 손절가
        tp_price=22000                        # 익절가
    )
    
    print(f"심볼: {plan.symbol}")
    print(f"방향: {plan.direction.upper()}")
    print(f"총 리스크: ${plan.total_risk:.2f}")
    print(f"R:R = 1:{plan.risk_reward}")
    print(f"\n진입 계획:")
    
    for entry in plan.entries:
        print(f"  레벨{entry.level}: {entry.lots}랏 @ {entry.price}")
        print(f"         SL: {entry.sl}, TP: {entry.tp}")
    
    print(f"\n총 랏: {plan.total_lots}")


if __name__ == "__main__":
    test_ktr()
