"""
트레일링 스탑 수정 - 큰TF 봉마감 시에만 업데이트

live_trader_v4.py에서 트레일링 스탑 부분을 아래 코드로 교체하세요.
"""

# ========================================
# 1. 클래스 상단에 추가 (초기화 부분)
# ========================================

# self.last_trailing_update = {}  # 심볼별 마지막 트레일링 업데이트 시간


# ========================================
# 2. 헬퍼 함수 추가
# ========================================

def is_big_tf_closed(self, current_time: datetime, symbol: str) -> bool:
    """
    큰TF 봉마감 체크 (H1 기준)
    - 매 정시(00분)에만 True 반환
    - 같은 시간에 중복 업데이트 방지
    """
    # H1 봉마감 체크 (정시)
    if current_time.minute != 0:
        return False
    
    # 이미 이 시간에 업데이트했는지 체크
    last_update = self.last_trailing_update.get(symbol)
    if last_update and last_update.hour == current_time.hour:
        return False
    
    return True


# ========================================
# 3. 트레일링 스탑 업데이트 부분 교체
# ========================================

# 기존 코드:
"""
# 트레일링 스탑 (수익의 50% 보호)
if pnl_pct > 0:
    trailing_lock = 0.5  # 50%
    
    if trade.direction == "long":
        lock_move = (current_price - entry_price) * trailing_lock
        new_sl = entry_price + lock_move
        if new_sl > trade.trailing_sl:
            trade.trailing_sl = new_sl
            self._update_sl_in_mt5(pos.ticket, new_sl, pos.tp)
            logger.info(f"{symbol} 트레일링 업데이트: {new_sl:.2f}")
    else:
        lock_move = (entry_price - current_price) * trailing_lock
        new_sl = entry_price - lock_move
        if new_sl < trade.trailing_sl:
            trade.trailing_sl = new_sl
            self._update_sl_in_mt5(pos.ticket, new_sl, pos.tp)
            logger.info(f"{symbol} 트레일링 업데이트: {new_sl:.2f}")
"""

# 새 코드:
"""
# ========================================
# 트레일링 스탑 (큰TF 봉마감 시에만 업데이트)
# ========================================
current_time = datetime.now()

# 큰TF 봉마감 체크 (H1 기준)
if pnl_pct > 0 and self.is_big_tf_closed(current_time, symbol):
    trailing_lock = 0.5  # 50%
    
    if trade.direction == "long":
        lock_move = (current_price - entry_price) * trailing_lock
        new_sl = entry_price + lock_move
        if new_sl > trade.trailing_sl:
            trade.trailing_sl = new_sl
            self._update_sl_in_mt5(pos.ticket, new_sl, pos.tp)
            self.last_trailing_update[symbol] = current_time
            logger.info(f"{symbol} H1 봉마감 트레일링: {new_sl:.2f}")
    else:
        lock_move = (entry_price - current_price) * trailing_lock
        new_sl = entry_price - lock_move
        if new_sl < trade.trailing_sl:
            trade.trailing_sl = new_sl
            self._update_sl_in_mt5(pos.ticket, new_sl, pos.tp)
            self.last_trailing_update[symbol] = current_time
            logger.info(f"{symbol} H1 봉마감 트레일링: {new_sl:.2f}")
"""


# ========================================
# 전체 수정된 트레일링 코드 (복사용)
# ========================================

TRAILING_UPDATE_CODE = '''
            # ========================================
            # 트레일링 스탑 (H1 봉마감 시에만 업데이트)
            # ========================================
            current_time = datetime.now()
            
            # H1 봉마감 체크 (정시 + 중복 방지)
            is_h1_close = current_time.minute == 0
            last_update = self.last_trailing_update.get(symbol)
            already_updated = last_update and last_update.hour == current_time.hour and last_update.day == current_time.day
            
            if pnl_pct > 0 and is_h1_close and not already_updated:
                trailing_lock = 0.5  # 수익의 50% 보호
                
                if trade.direction == "long":
                    lock_move = (current_price - entry_price) * trailing_lock
                    new_sl = entry_price + lock_move
                    if new_sl > trade.trailing_sl:
                        trade.trailing_sl = new_sl
                        self._update_sl_in_mt5(pos.ticket, new_sl, pos.tp)
                        self.last_trailing_update[symbol] = current_time
                        logger.info(f"{symbol} [H1봉마감] 트레일링: {new_sl:.2f}")
                else:
                    lock_move = (entry_price - current_price) * trailing_lock
                    new_sl = entry_price - lock_move
                    if new_sl < trade.trailing_sl:
                        trade.trailing_sl = new_sl
                        self._update_sl_in_mt5(pos.ticket, new_sl, pos.tp)
                        self.last_trailing_update[symbol] = current_time
                        logger.info(f"{symbol} [H1봉마감] 트레일링: {new_sl:.2f}")
            
            # 트레일링 스탑 청산 (이건 실시간 체크)
            if trade.trailing_sl != trade.sl_price:
                if trade.direction == "long" and current_price <= trade.trailing_sl:
                    self.close_position(symbol, "trailing_sl")
                elif trade.direction == "short" and current_price >= trade.trailing_sl:
                    self.close_position(symbol, "trailing_sl")
'''

print("트레일링 스탑 수정 코드")
print("=" * 50)
print("\n1. __init__에 추가:")
print("   self.last_trailing_update = {}")
print("\n2. 트레일링 스탑 부분 교체 (위 코드 참조)")
print("\n변경 효과:")
print("  - 매 틱 업데이트 → H1 봉마감 시에만 업데이트")
print("  - 작은 수익 청산 방지")
print("  - 더 큰 수익까지 홀딩")
