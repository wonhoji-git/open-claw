"""
김직선 자동 트레이딩 봇
- 실시간 모니터링
- 시그널 발생시 자동 주문
- KTR 분할 진입
- 텔레그램 알림
"""

import MetaTrader5 as mt5
import pandas as pd
import time
import requests
from datetime import datetime
from dataclasses import dataclass
from typing import Optional

import sys
sys.path.append('src')
from strategy.detector import KimJikseonDetector, Signal
from trading.position_manager import KTRCalculator, PositionManager, PositionPlan


@dataclass
class TradeConfig:
    """트레이딩 설정"""
    # 리스크 설정
    risk_percent: float = 1.0       # 1회 거래 리스크 %
    max_positions: int = 3          # 최대 동시 포지션
    max_daily_loss: float = 5.0     # 일일 최대 손실 %
    
    # 진입 설정
    entry_levels: int = 3           # 분할 진입 단계
    entry_spacing: float = 0.3      # 진입 간격 %
    
    # 손절/익절
    sl_percent: float = 1.0         # 손절 %
    tp_ratio: float = 2.0           # 익절 배수 (R:R)
    
    # 필터
    min_score: int = 4              # 최소 체크 점수
    require_trend: bool = True      # 추세 필수 여부
    
    # 텔레그램
    telegram_token: str = ""
    telegram_chat_id: str = ""
    
    # 자동 거래 활성화
    auto_trade: bool = False        # 기본 비활성화 (안전)


class AutoTrader:
    """자동 트레이딩 봇"""
    
    def __init__(self, config: TradeConfig):
        self.config = config
        self.detector = KimJikseonDetector(min_checks=config.min_score)
        self.position_manager = PositionManager(magic_number=778899)
        self.ktr_calculator = None  # MT5 연결 후 초기화
        
        self.daily_pnl = 0
        self.trade_history = []
        self.active_signals = {}  # 중복 방지
    
    def send_telegram(self, message: str):
        """텔레그램 알림"""
        if not self.config.telegram_token:
            return
        
        url = f"https://api.telegram.org/bot{self.config.telegram_token}/sendMessage"
        try:
            requests.post(url, data={
                "chat_id": self.config.telegram_chat_id,
                "text": message,
                "parse_mode": "HTML"
            }, timeout=10)
        except:
            pass
    
    def get_ohlcv(self, symbol: str, timeframe: int, bars: int = 200) -> Optional[pd.DataFrame]:
        """OHLCV 데이터"""
        rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, bars)
        if rates is None:
            return None
        
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.rename(columns={'tick_volume': 'volume'})
        return df
    
    def calculate_entry_levels(self, symbol: str, direction: str, current_price: float) -> tuple:
        """진입/손절/익절 레벨 계산"""
        spacing = current_price * (self.config.entry_spacing / 100)
        sl_distance = current_price * (self.config.sl_percent / 100)
        
        if direction == "long":
            entries = [
                current_price,
                current_price - spacing,
                current_price - spacing * 2
            ][:self.config.entry_levels]
            
            sl = min(entries) - sl_distance
            tp = current_price + (sl_distance * self.config.tp_ratio)
        else:
            entries = [
                current_price,
                current_price + spacing,
                current_price + spacing * 2
            ][:self.config.entry_levels]
            
            sl = max(entries) + sl_distance
            tp = current_price - (sl_distance * self.config.tp_ratio)
        
        return entries, sl, tp
    
    def check_risk_limits(self) -> bool:
        """리스크 한도 체크"""
        # 일일 손실 한도
        if self.daily_pnl <= -(self.config.max_daily_loss):
            print("⚠️ 일일 손실 한도 도달")
            return False
        
        # 최대 포지션 수
        positions = self.position_manager.get_positions()
        if len(positions) >= self.config.max_positions:
            print("⚠️ 최대 포지션 도달")
            return False
        
        return True
    
    def execute_signal(self, symbol: str, signal) -> bool:
        """시그널 실행"""
        if not self.config.auto_trade:
            print("  ⚠️ 자동거래 비활성화 - 수동 진입 필요")
            return False
        
        if not self.check_risk_limits():
            return False
        
        # 이미 해당 심볼 포지션 있는지 확인
        existing = self.position_manager.get_positions(symbol)
        if existing:
            print(f"  ⚠️ {symbol} 포지션 이미 존재")
            return False
        
        # 진입 레벨 계산
        direction = signal.signal.value
        entries, sl, tp = self.calculate_entry_levels(symbol, direction, signal.price)
        
        # KTR 포지션 계획
        plan = self.ktr_calculator.calculate_lots(
            symbol=symbol,
            entry_prices=entries,
            sl_price=sl,
            tp_price=tp
        )
        
        print(f"\n  📋 포지션 계획:")
        print(f"     방향: {direction.upper()}")
        print(f"     진입: {[f'{e:.2f}' for e in entries]}")
        print(f"     손절: {sl:.2f}")
        print(f"     익절: {tp:.2f}")
        print(f"     총 랏: {plan.total_lots}")
        print(f"     R:R = 1:{plan.risk_reward}")
        
        # 주문 실행
        print(f"\n  🚀 주문 실행 중...")
        tickets = self.position_manager.execute_plan(plan, market_order=True)
        
        if tickets:
            # 텔레그램 알림
            msg = f"""
<b>🚀 자동 진입: {symbol}</b>

방향: {direction.upper()}
진입: {signal.price:.2f}
손절: {sl:.2f}
익절: {tp:.2f}
랏: {plan.total_lots}
R:R: 1:{plan.risk_reward}

체크: {signal.score}/7
"""
            self.send_telegram(msg)
            
            self.trade_history.append({
                'time': datetime.now(),
                'symbol': symbol,
                'direction': direction,
                'price': signal.price,
                'tickets': tickets
            })
            
            return True
        
        return False
    
    def analyze_symbol(self, symbol: str, timeframe: int):
        """심볼 분석"""
        df = self.get_ohlcv(symbol, timeframe)
        if df is None:
            return None
        
        return self.detector.analyze(df)
    
    def run(self, symbols: list, interval: int = 300):
        """메인 루프"""
        print("=" * 60)
        print("김직선 자동 트레이딩 봇")
        print("=" * 60)
        print(f"심볼: {', '.join(symbols)}")
        print(f"자동거래: {'활성화 ⚠️' if self.config.auto_trade else '비활성화 (모니터링만)'}")
        print(f"리스크: {self.config.risk_percent}% / 거래")
        print(f"간격: {interval}초")
        print("=" * 60)
        print("Ctrl+C로 종료\n")
        
        # MT5 초기화
        if not mt5.initialize():
            print(f"MT5 초기화 실패: {mt5.last_error()}")
            return
        
        acc = mt5.account_info()
        print(f"계정: {acc.login} | 잔고: ${acc.balance:.2f}\n")
        
        # KTR 계산기 초기화
        self.ktr_calculator = KTRCalculator(acc.balance, self.config.risk_percent)
        
        # 심볼 활성화
        for symbol in symbols:
            mt5.symbol_select(symbol, True)
        
        timeframe = mt5.TIMEFRAME_M5
        
        try:
            while True:
                now = datetime.now().strftime('%H:%M:%S')
                print(f"\n[{now}] 스캔...")
                
                for symbol in symbols:
                    signal = self.analyze_symbol(symbol, timeframe)
                    if signal is None:
                        continue
                    
                    # 상태 출력
                    icon = "🟢" if signal.signal == Signal.LONG else "🔴" if signal.signal == Signal.SHORT else "⚪"
                    print(f"  {icon} {symbol}: {signal.score}/7 → {signal.signal.value.upper()}")
                    
                    # 시그널 발생
                    if signal.signal != Signal.NONE:
                        signal_key = f"{symbol}_{signal.signal.value}"
                        
                        # 중복 방지 (30분)
                        if signal_key in self.active_signals:
                            last_time = self.active_signals[signal_key]
                            if (datetime.now() - last_time).seconds < 1800:
                                continue
                        
                        print(f"\n{'='*50}")
                        print(f"🚨 {signal.signal.value.upper()} 시그널: {symbol}")
                        print(self.detector.get_summary(signal))
                        print(f"{'='*50}")
                        
                        # 실행
                        self.execute_signal(symbol, signal)
                        self.active_signals[signal_key] = datetime.now()
                
                # 현재 포지션 상태
                positions = self.position_manager.get_positions()
                if positions:
                    print(f"\n  📊 활성 포지션: {len(positions)}")
                
                print(f"\n  다음 스캔: {interval}초 후...")
                time.sleep(interval)
                
        except KeyboardInterrupt:
            print("\n\n봇 종료")
        finally:
            mt5.shutdown()


def main():
    config = TradeConfig(
        risk_percent=1.0,
        max_positions=3,
        entry_levels=3,
        entry_spacing=0.3,
        sl_percent=1.0,
        tp_ratio=2.0,
        min_score=4,
        auto_trade=False,  # 안전을 위해 기본 비활성화
    )
    
    bot = AutoTrader(config)
    bot.run(
        symbols=["NAS100", "XAUUSD", "BTCUSD"],
        interval=300  # 5분
    )


if __name__ == "__main__":
    main()
