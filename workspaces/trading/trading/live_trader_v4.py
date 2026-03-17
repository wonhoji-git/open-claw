"""
김직선 실거래 봇 v4.0 - 전략 플러그인 구조

v4 새 기능:
✓ 전략 플러그인 구조 (StrategyManager)
✓ 전략별 ON/OFF 스위치
✓ 병행 운영 지원 (KTR + W/M 패턴 + 박스)
✓ 전략별 독립적인 손절/익절 로직

기존 기능 유지:
✓ KTR 분할 진입
✓ 부분 익절/트레일링
✓ 경제지표 회피
✓ 텔레그램 알림
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import time
import requests
import os
import json
import logging
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from typing import List, Optional, Dict

import sys
sys.path.append('src')
from data.investing_calendar import InvestingCalendar

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler('bot.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class TradeLogger:
    """거래 로그 저장 (체결 + 시그널 + 스캔)"""
    
    def __init__(self, trades_dir: str = "trades", signals_dir: str = "signals"):
        self.trades_dir = trades_dir
        self.signals_dir = signals_dir
        os.makedirs(trades_dir, exist_ok=True)
        os.makedirs(signals_dir, exist_ok=True)
        
        # 일별 스캔 통계
        self._scan_stats = {
            'total_scans': 0,
            'signals_found': 0,
            'signals_skipped': 0,
            'entries_executed': 0,
        }
    
    def _get_today_file(self) -> str:
        today = datetime.now().strftime("%Y-%m-%d")
        return os.path.join(self.trades_dir, f"{today}.json")
    
    def _get_signals_file(self) -> str:
        today = datetime.now().strftime("%Y-%m-%d")
        return os.path.join(self.signals_dir, f"{today}.json")
    
    def _load_signals(self) -> List[Dict]:
        filepath = self._get_signals_file()
        if os.path.exists(filepath):
            with open(filepath, 'r', encoding='utf-8') as f:
                return json.load(f)
        return []
    
    def _save_signals(self, signals: List[Dict]):
        filepath = self._get_signals_file()
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(signals, f, ensure_ascii=False, indent=2, default=str)
    
    def log_scan_fail(self, symbol: str, tf: str, conditions: Dict, reason: str):
        """스캔 실패 로그 (더+지+추 중 뭐가 안 맞았는지)"""
        self._scan_stats['total_scans'] += 1
        
        signals = self._load_signals()
        scan_log = {
            "type": "scan_fail",
            "time": datetime.now().isoformat(),
            "symbol": symbol,
            "tf": tf,
            "conditions": conditions,  # {'bb': {'ok': True, 'dir': 'long'}, 'sr': {...}, 'trend': {...}}
            "reason": reason,  # "방향 불일치", "BB 미터치" 등
        }
        signals.append(scan_log)
        self._save_signals(signals)
    
    def log_signal_found(self, symbol: str, tf: str, direction: str, score: int, 
                         signal_details: Dict, skip_reason: str = None):
        """시그널 발생 로그 (체결 전, 스킵 여부 포함)"""
        self._scan_stats['signals_found'] += 1
        if skip_reason:
            self._scan_stats['signals_skipped'] += 1
        
        signals = self._load_signals()
        signal_log = {
            "type": "signal_found",
            "time": datetime.now().isoformat(),
            "symbol": symbol,
            "tf": tf,
            "direction": direction,
            "score": score,
            "executed": skip_reason is None,
            "skip_reason": skip_reason,  # "기존 포지션", "일일 손실 한도" 등
            "signal_details": signal_details,
        }
        signals.append(signal_log)
        self._save_signals(signals)
        
        if skip_reason:
            logger.info(f"[Signal] {symbol} {tf} {direction} 스코어:{score} → 스킵: {skip_reason}")
        else:
            logger.info(f"[Signal] {symbol} {tf} {direction} 스코어:{score} → 진입 예정")
    
    def log_daily_summary(self):
        """일별 스캔 요약 로그"""
        signals = self._load_signals()
        summary = {
            "type": "daily_summary",
            "time": datetime.now().isoformat(),
            "stats": {
                "total_scans": self._scan_stats['total_scans'],
                "signals_found": self._scan_stats['signals_found'],
                "signals_skipped": self._scan_stats['signals_skipped'],
                "entries_executed": self._scan_stats['entries_executed'],
            }
        }
        signals.append(summary)
        self._save_signals(signals)
        
        logger.info(f"[DailySummary] 스캔:{self._scan_stats['total_scans']} | "
                   f"시그널:{self._scan_stats['signals_found']} | "
                   f"스킵:{self._scan_stats['signals_skipped']} | "
                   f"진입:{self._scan_stats['entries_executed']}")
        
        # 통계 리셋
        self._scan_stats = {
            'total_scans': 0,
            'signals_found': 0,
            'signals_skipped': 0,
            'entries_executed': 0,
        }
    
    def record_entry_executed(self):
        """진입 실행 기록"""
        self._scan_stats['entries_executed'] += 1
    
    def _load_today(self) -> List[Dict]:
        filepath = self._get_today_file()
        if os.path.exists(filepath):
            with open(filepath, 'r', encoding='utf-8') as f:
                return json.load(f)
        return []
    
    def _save_today(self, trades: List[Dict]):
        filepath = self._get_today_file()
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(trades, f, ensure_ascii=False, indent=2, default=str)
    
    def log_entry(self, symbol: str, direction: str, strategy: str, 
                  entry_price: float, sl_price: float, tp_price: float,
                  lots: float, reason: str, levels: int, tf: str = "",
                  extra: dict = None):
        """진입 로그 (분석 근거 포함)"""
        trades = self._load_today()
        trade = {
            "id": len(trades) + 1,
            "symbol": symbol,
            "direction": direction,
            "strategy": strategy,
            "entry_time": datetime.now().isoformat(),
            "entry_price": entry_price,
            "sl_price": sl_price,
            "tp_price": tp_price,
            "lots": lots,
            "reason": reason,
            "levels": levels,
            "tf": tf,
            "status": "open",
            "exit_time": None,
            "exit_price": None,
            "exit_reason": None,
            "pnl": None,
        }
        
        # 분석 근거 추가 (스코어 + 시그널 상세 포함)
        if extra:
            trade["analysis"] = {
                "big_tf": extra.get('big_tf', ''),
                "small_tf": extra.get('small_tf', ''),
                "big_tf_analysis": extra.get('big_tf_analysis', {}),
                "small_tf_entry": extra.get('small_tf_entry', {}),
                "ktr": extra.get('ktr', 0),
                "score": extra.get('score', 3),
                "signals": extra.get('signals', ''),
                "weight_mult": extra.get('weight_mult', 1.0),
                "signal_details": extra.get('signal_details', {}),  # 더+지+추 상세
            }
        
        trades.append(trade)
        self._save_today(trades)
        
        # 로그 출력 (스코어 포함)
        score = extra.get('score', 3) if extra else 3
        signals = extra.get('signals', '') if extra else ''
        weight_mult = extra.get('weight_mult', 1.0) if extra else 1.0
        
        logger.info(f"[TradeLog] 진입: {symbol} {direction} @ {entry_price}")
        logger.info(f"  스코어: {score}/7 (x{weight_mult:.1f}) | 시그널: {signals}")
        logger.info(f"  TF: {tf} | {reason}")
        
        return trade["id"]
    
    def log_exit(self, symbol: str, exit_price: float, exit_reason: str, pnl: float):
        """청산 로그"""
        trades = self._load_today()
        for trade in reversed(trades):
            if trade["symbol"] == symbol and trade["status"] == "open":
                trade["status"] = "closed"
                trade["exit_time"] = datetime.now().isoformat()
                trade["exit_price"] = exit_price
                trade["exit_reason"] = exit_reason
                trade["pnl"] = pnl
                break
        self._save_today(trades)
        logger.info(f"[TradeLog] 청산 기록: {symbol} @ {exit_price} | {exit_reason} | ${pnl:.2f}")

# 전략 모듈 임포트
import sys
sys.path.append('src')
from strategies import KTRStrategy, WMPatternStrategy, TradeSignal
from strategies.manager import StrategyManager


@dataclass
class SymbolConfig:
    symbol: str
    weight: float
    enabled: bool = True


@dataclass
class ActiveTrade:
    symbol: str
    direction: str
    strategy: str  # 전략 이름
    entry_time: datetime
    entries: List[Dict] = field(default_factory=list)
    sl_price: float = 0
    tp_price: float = 0
    trailing_sl: float = 0
    big_tf: str = "H1"  # 모니터링 큰TF (트레일링 봉마감 기준)
    l5_filled: bool = False  # L5 체결 여부 (breakeven용)
    avg_entry_price: float = 0  # 평균 진입가 (breakeven용)


@dataclass
class LiveConfig:
    symbols: List[SymbolConfig]
    base_risk: float = 7.0
    account_balance: float = 10000
    telegram_token: str = ""
    telegram_chat_id: str = ""
    check_interval: int = 60  # 초
    daily_loss_limit: float = 10.0  # 일일 손실 한도 (%)
    
    # 전략 활성화
    enable_ktr: bool = True
    enable_wm_pattern: bool = False
    enable_box: bool = False


class LiveTraderV4:
    """실거래 봇 v4 - 전략 플러그인 구조"""
    
    def __init__(self, config: LiveConfig):
        self.config = config
        self.active_trades: Dict[str, ActiveTrade] = {}
        self.daily_pnl = 0
        
        # 거래 로거 초기화
        self.trade_logger = TradeLogger()
        
        # 경제 캘린더 초기화 (investing.com 스크래핑)
        self.economic_calendar = InvestingCalendar(
            avoid_minutes_before=30,
            avoid_minutes_after=60
        )
        
        # 전략 매니저 초기화
        self.strategy_manager = StrategyManager()
        self._setup_strategies()
        
        # 기존 MT5 포지션 로드
        self._load_existing_positions()
        
        logger.info("LiveTraderV4 초기화 완료")
        logger.info(self.strategy_manager.get_status())
    
    def _load_existing_positions(self):
        """MT5에서 기존 포지션 로드"""
        positions = mt5.positions_get()
        logger.info(f"MT5 포지션 조회: {len(positions) if positions else 0}개")
        if not positions:
            logger.info("기존 포지션 없음")
            return
        
        for pos in positions:
            symbol = pos.symbol
            if symbol in self.active_trades:
                continue
            
            direction = "long" if pos.type == mt5.POSITION_TYPE_BUY else "short"
            entry_time = datetime.fromtimestamp(pos.time)
            
            # comment에서 TF 추출 (예: v4_KTR_H4_L1 → H4)
            comment = pos.comment or ""
            big_tf = "H1"  # 기본값
            if "_" in comment:
                parts = comment.split("_")
                # v4_KTR_H4_L1 형식이면 parts[2]가 TF
                if len(parts) >= 4 and parts[2] in ['M15', 'M30', 'H1', 'H2', 'H4', 'D1']:
                    big_tf = parts[2]
            
            self.active_trades[symbol] = ActiveTrade(
                symbol=symbol,
                direction=direction,
                strategy="KTR",
                entry_time=entry_time,
                entries=[{'level': 1, 'price': pos.price_open, 'lots': pos.volume}],
                sl_price=pos.sl if pos.sl > 0 else pos.price_open,
                tp_price=pos.tp if pos.tp > 0 else pos.price_open,
                trailing_sl=pos.sl if pos.sl > 0 else pos.price_open,
                big_tf=big_tf,
            )
            logger.info(f"기존 포지션 로드: {symbol} {direction} @ {pos.price_open:.2f} (TF: {big_tf})")
    
    def _setup_strategies(self):
        """전략 설정"""
        # KTR 전략
        ktr = KTRStrategy(enabled=self.config.enable_ktr)
        self.strategy_manager.add_strategy(ktr)
        
        # W/M 패턴 전략
        wm = WMPatternStrategy(enabled=self.config.enable_wm_pattern)
        self.strategy_manager.add_strategy(wm)
        
        # TODO: 박스 전략 추가
        # box = BoxStrategy(enabled=self.config.enable_box)
        # self.strategy_manager.add_strategy(box)
    
    def send_telegram(self, message: str):
        """텔레그램 알림"""
        if not self.config.telegram_token:
            return
        
        try:
            url = f"https://api.telegram.org/bot{self.config.telegram_token}/sendMessage"
            data = {
                "chat_id": self.config.telegram_chat_id,
                "text": message,
                "parse_mode": "HTML"
            }
            requests.post(url, data=data, timeout=10)
        except Exception as e:
            logger.error(f"텔레그램 전송 실패: {e}")
    
    def execute_signal(self, signal: TradeSignal):
        """시그널 실행"""
        symbol = signal.symbol
        
        # 이미 포지션 있으면 스킵
        if symbol in self.active_trades:
            logger.info(f"{symbol} 이미 포지션 있음")
            return
        
        # 전략에서 진입 레벨 계산
        strategy = self.strategy_manager.get_strategy(signal.strategy)
        if strategy is None:
            logger.error(f"전략 없음: {signal.strategy}")
            return
        
        # 심볼별 비중 찾기
        symbol_weight = 100.0
        for sym_config in self.config.symbols:
            if sym_config.symbol == symbol:
                symbol_weight = sym_config.weight
                break
        
        entries = strategy.get_entries(
            signal, 
            self.config.account_balance, 
            self.config.base_risk,
            symbol_weight
        )
        
        if not entries:
            logger.warning(f"{symbol} 진입 레벨 계산 실패")
            return
        
        # L1 시장가 주문
        first_entry = entries[0]
        order_type = mt5.ORDER_TYPE_BUY if signal.direction == "long" else mt5.ORDER_TYPE_SELL
        
        # comment에 TF 정보 포함 (예: v4_KTR_H4_L1)
        big_tf = signal.tf.split("+")[0] if "+" in signal.tf else signal.tf
        
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": first_entry['lots'],
            "type": order_type,
            "price": signal.entry_price,
            "sl": signal.sl_price,
            "deviation": 20,
            "magic": 123456,
            "comment": f"v4_{signal.strategy}_{big_tf}_L1",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        
        result = mt5.order_send(request)
        
        if result is None:
            logger.error(f"{symbol} L1 주문 실패: MT5 반환값 None (심볼 확인 필요)")
            return
        
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            logger.error(f"{symbol} L1 주문 실패: {result.comment} (entry={signal.entry_price:.2f}, sl={signal.sl_price:.2f}, tp={signal.tp_price:.2f})")
            return
        
        logger.info(f"{symbol} L1 체결: {first_entry['lots']}랏 @ {signal.entry_price:.2f}")
        
        # L2+ 지정가 주문
        for entry in entries[1:]:
            limit_type = mt5.ORDER_TYPE_BUY_LIMIT if signal.direction == "long" else mt5.ORDER_TYPE_SELL_LIMIT
            
            request = {
                "action": mt5.TRADE_ACTION_PENDING,
                "symbol": symbol,
                "volume": entry['lots'],
                "type": limit_type,
                "price": entry['price'],
                "sl": signal.sl_price,
                "deviation": 20,
                "magic": 123456,
                "comment": f"v4_{signal.strategy}_{big_tf}_L{entry['level']}",
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": mt5.ORDER_FILLING_RETURN,
            }
            
            result = mt5.order_send(request)
            if result is None:
                logger.warning(f"{symbol} L{entry['level']} 지정가 실패: MT5 반환값 None")
                continue
            if result.retcode == mt5.TRADE_RETCODE_DONE:
                logger.info(f"{symbol} L{entry['level']} 지정가: {entry['lots']}랏 @ {entry['price']:.2f}")
        
        # 활성 거래 기록
        # signal.tf에서 큰TF 추출 (예: "H4+M5" → "H4")
        big_tf = signal.tf.split("+")[0] if "+" in signal.tf else signal.tf
        
        self.active_trades[symbol] = ActiveTrade(
            symbol=symbol,
            direction=signal.direction,
            strategy=signal.strategy,
            entry_time=datetime.now(),
            entries=entries,
            sl_price=signal.sl_price,
            tp_price=signal.tp_price,
            trailing_sl=signal.sl_price,
            big_tf=big_tf,
        )
        
        # 거래 로그 저장 (분석 근거 포함)
        total_lots = sum(e['lots'] for e in entries)
        self.trade_logger.log_entry(
            symbol=symbol,
            direction=signal.direction,
            strategy=signal.strategy,
            entry_price=signal.entry_price,
            sl_price=signal.sl_price,
            tp_price=signal.tp_price,
            lots=total_lots,
            reason=signal.reason,
            levels=len(entries),
            tf=signal.tf,
            extra=signal.extra
        )
        
        self.strategy_manager.record_trade(symbol, signal.strategy)
        
        # 분석 근거 추출
        big_tf_analysis = signal.extra.get('big_tf_analysis', {}) if signal.extra else {}
        signals = signal.extra.get('signals', '') if signal.extra else ''
        score = signal.extra.get('score', 3) if signal.extra else 3
        weight_mult = signal.extra.get('weight_mult', 1.0) if signal.extra else 1.0
        
        # 텔레그램 알림 (스코어 표시)
        msg = f"""🚀 <b>{signal.strategy} 진입</b>
심볼: {symbol}
방향: {signal.direction.upper()}

<b>[{big_tf}]</b> 스코어: {score}/7 (x{weight_mult:.1f})
시그널: {signals}

진입: {signal.entry_price:.2f}
손절: {signal.sl_price:.2f}
익절: {signal.tp_price:.2f}
레벨: {len(entries)}개 | 비중: {int(weight_mult*100)}%
"""
        self.send_telegram(msg)
    
    def check_positions(self):
        """포지션 관리: 분할 익절 + 트레일링 스탑"""
        positions = mt5.positions_get()
        if positions is None:
            return
        
        for pos in positions:
            symbol = pos.symbol
            if symbol not in self.active_trades:
                continue
            
            trade = self.active_trades[symbol]
            current_price = pos.price_current
            entry_price = pos.price_open
            
            # 수익률 계산
            if trade.direction == "long":
                pnl_pct = (current_price - entry_price) / entry_price * 100
            else:
                pnl_pct = (entry_price - current_price) / entry_price * 100
            
            # ========================================
            # 분할 익절 체크 (레벨별)
            # ========================================
            comment = pos.comment or ""
            tp_hit = False
            
            # L1: MA60 익절 (큰TF 기준) - MA가 유효한 TP일 때만
            if "_L1" in comment:
                ma60 = self._get_ma(symbol, trade.big_tf, 60)
                if ma60:
                    # Long: MA60이 진입가보다 위에 있어야 유효한 TP
                    if trade.direction == "long" and ma60 > entry_price and current_price >= ma60:
                        self.close_position(symbol, "tp_ma60")
                        tp_hit = True
                    # Short: MA60이 진입가보다 아래에 있어야 유효한 TP
                    elif trade.direction == "short" and ma60 < entry_price and current_price <= ma60:
                        self.close_position(symbol, "tp_ma60")
                        tp_hit = True
            
            # L2: MA120 익절 (큰TF 기준) - MA가 유효한 TP일 때만
            elif "_L2" in comment:
                ma120 = self._get_ma(symbol, trade.big_tf, 120)
                if ma120:
                    # Long: MA120이 진입가보다 위에 있어야 유효한 TP
                    if trade.direction == "long" and ma120 > entry_price and current_price >= ma120:
                        self.close_position(symbol, "tp_ma120")
                        tp_hit = True
                    # Short: MA120이 진입가보다 아래에 있어야 유효한 TP
                    elif trade.direction == "short" and ma120 < entry_price and current_price <= ma120:
                        self.close_position(symbol, "tp_ma120")
                        tp_hit = True
            
            # L3: BB 상단/하단 익절 (큰TF 기준)
            elif "_L3" in comment:
                bb_levels = self._get_bb_levels(symbol, trade.big_tf)
                if bb_levels:
                    bb_upper, bb_lower = bb_levels['upper'], bb_levels['lower']
                    # Long: BB 상단이 진입가보다 위에 있어야 유효한 TP
                    if trade.direction == "long" and bb_upper > entry_price and current_price >= bb_upper:
                        self.close_position(symbol, "tp_bb_upper")
                        tp_hit = True
                    # Short: BB 하단이 진입가보다 아래에 있어야 유효한 TP
                    elif trade.direction == "short" and bb_lower < entry_price and current_price <= bb_lower:
                        self.close_position(symbol, "tp_bb_lower")
                        tp_hit = True
            
            # L4: 피봇 R2/S2 익절 - 피봇이 유효한 TP일 때만 (20봉 기준)
            elif "_L4" in comment:
                pivot_levels = self._get_pivot_levels(symbol, trade.big_tf)
                if pivot_levels:
                    r2, s2 = pivot_levels['r2'], pivot_levels['s2']
                    # Long: R2가 진입가보다 위에 있어야 유효한 TP
                    if trade.direction == "long" and r2 > entry_price and current_price >= r2:
                        self.close_position(symbol, "tp_pivot_r2")
                        tp_hit = True
                    # Short: S2가 진입가보다 아래에 있어야 유효한 TP
                    elif trade.direction == "short" and s2 < entry_price and current_price <= s2:
                        self.close_position(symbol, "tp_pivot_s2")
                        tp_hit = True
            
            # L5: 전고점/전저점 익절 + Breakeven 트리거
            elif "_L5" in comment:
                # 전고점/전저점 익절 체크
                recent_levels = self._get_recent_high_low(symbol, trade.big_tf)
                if recent_levels:
                    recent_high, recent_low = recent_levels['high'], recent_levels['low']
                    # Long: 전고점 도달
                    if trade.direction == "long" and recent_high > entry_price and current_price >= recent_high:
                        self.close_position(symbol, "tp_recent_high")
                        tp_hit = True
                    # Short: 전저점 도달
                    elif trade.direction == "short" and recent_low < entry_price and current_price <= recent_low:
                        self.close_position(symbol, "tp_recent_low")
                        tp_hit = True
                
                # L5 체결 감지 (breakeven용) - 아직 익절 안 됐으면
                if not tp_hit and not trade.l5_filled:
                    trade.l5_filled = True
                    # 평균 진입가 계산 (L1~L5)
                    all_positions = mt5.positions_get(symbol=symbol)
                    if all_positions:
                        total_lots = sum(p.volume for p in all_positions)
                        total_value = sum(p.volume * p.price_open for p in all_positions)
                        if total_lots > 0:
                            trade.avg_entry_price = total_value / total_lots
                            logger.info(f"{symbol} L5 체결! 평균가: {trade.avg_entry_price:.2f}")
            
            # ========================================
            # Breakeven 체크 (L5 체결 후)
            # ========================================
            if trade.l5_filled and trade.avg_entry_price > 0:
                breakeven_pct = 0.002  # 0.2%
                if trade.direction == "long":
                    breakeven_target = trade.avg_entry_price * (1 + breakeven_pct)
                    if current_price >= breakeven_target:
                        # L1~L5 청산 (L6는 트레일링 유지)
                        self._close_levels_except_l6(symbol, "breakeven")
                        tp_hit = True
                else:
                    breakeven_target = trade.avg_entry_price * (1 - breakeven_pct)
                    if current_price <= breakeven_target:
                        self._close_levels_except_l6(symbol, "breakeven")
                        tp_hit = True
            
            # TP 도달했으면 트레일링 스킵
            if tp_hit:
                continue
            
            # ========================================
            # L6 트레일링 스탑 (1% 이상 수익 시, 봉마감 시 업데이트)
            # ========================================
            if "_L6" not in comment:
                continue  # L6만 트레일링 적용
            
            current_time = datetime.now()
            is_tf_close = self._is_tf_close(current_time, trade.big_tf)
            last_update = getattr(self, '_last_trailing_update', {}).get(symbol)
            already_updated = self._is_same_candle(last_update, current_time, trade.big_tf)
            
            # 1% 이상 수익 시에만 트레일링 시작 (백테스트와 동일)
            if pnl_pct > 1.0 and is_tf_close and not already_updated:
                trailing_lock = 0.5  # 수익의 50% 보호
                
                if trade.direction == "long":
                    lock_move = (current_price - entry_price) * trailing_lock
                    new_sl = entry_price + lock_move
                    if new_sl > trade.trailing_sl:
                        trade.trailing_sl = new_sl
                        self._update_sl_in_mt5(pos.ticket, new_sl, pos.tp)
                        if not hasattr(self, '_last_trailing_update'):
                            self._last_trailing_update = {}
                        self._last_trailing_update[symbol] = current_time
                        logger.info(f"{symbol} L6 [{trade.big_tf}봉마감] 트레일링: {new_sl:.2f} (pnl: {pnl_pct:.1f}%)")
                else:
                    lock_move = (entry_price - current_price) * trailing_lock
                    new_sl = entry_price - lock_move
                    if new_sl < trade.trailing_sl:
                        trade.trailing_sl = new_sl
                        self._update_sl_in_mt5(pos.ticket, new_sl, pos.tp)
                        if not hasattr(self, '_last_trailing_update'):
                            self._last_trailing_update = {}
                        self._last_trailing_update[symbol] = current_time
                        logger.info(f"{symbol} L6 [{trade.big_tf}봉마감] 트레일링: {new_sl:.2f} (pnl: {pnl_pct:.1f}%)")
            
            # 트레일링 스탑 청산 (실시간 체크)
            if trade.trailing_sl != trade.sl_price:
                if trade.direction == "long" and current_price <= trade.trailing_sl:
                    self.close_position(symbol, "trailing_sl")
                elif trade.direction == "short" and current_price >= trade.trailing_sl:
                    self.close_position(symbol, "trailing_sl")
    
    def _is_tf_close(self, current_time: datetime, tf: str) -> bool:
        """TF 봉마감 시점 체크"""
        hour = current_time.hour
        minute = current_time.minute
        
        if tf == "M15":
            return minute % 15 == 0
        elif tf == "M30":
            return minute % 30 == 0
        elif tf == "H1":
            return minute == 0
        elif tf == "H2":
            return hour % 2 == 0 and minute == 0
        elif tf == "H4":
            return hour % 4 == 0 and minute == 0
        elif tf == "D1":
            return hour == 0 and minute == 0
        else:
            return minute == 0  # 기본: H1
    
    def _is_same_candle(self, last_update: Optional[datetime], current_time: datetime, tf: str) -> bool:
        """같은 캔들인지 체크 (중복 업데이트 방지)"""
        if last_update is None:
            return False
        
        if tf == "M15":
            return (last_update.day == current_time.day and 
                    last_update.hour == current_time.hour and
                    last_update.minute // 15 == current_time.minute // 15)
        elif tf == "M30":
            return (last_update.day == current_time.day and 
                    last_update.hour == current_time.hour and
                    last_update.minute // 30 == current_time.minute // 30)
        elif tf == "H1":
            return (last_update.day == current_time.day and 
                    last_update.hour == current_time.hour)
        elif tf == "H2":
            return (last_update.day == current_time.day and 
                    last_update.hour // 2 == current_time.hour // 2)
        elif tf == "H4":
            return (last_update.day == current_time.day and 
                    last_update.hour // 4 == current_time.hour // 4)
        elif tf == "D1":
            return last_update.day == current_time.day
        else:
            return (last_update.day == current_time.day and 
                    last_update.hour == current_time.hour)
    
    def _get_tf_constant(self, tf: str):
        """TF 문자열을 MT5 상수로 변환"""
        tf_map = {
            'M1': mt5.TIMEFRAME_M1, 'M5': mt5.TIMEFRAME_M5, 'M15': mt5.TIMEFRAME_M15,
            'M30': mt5.TIMEFRAME_M30, 'H1': mt5.TIMEFRAME_H1, 'H2': mt5.TIMEFRAME_H2,
            'H4': mt5.TIMEFRAME_H4, 'D1': mt5.TIMEFRAME_D1,
        }
        return tf_map.get(tf, mt5.TIMEFRAME_H1)
    
    def _get_ma(self, symbol: str, tf: str, period: int) -> Optional[float]:
        """MA 계산 (큰TF 기준)"""
        tf_const = self._get_tf_constant(tf)
        bars_needed = period + 20  # 여유분
        rates = mt5.copy_rates_from_pos(symbol, tf_const, 0, bars_needed)
        if rates is None or len(rates) < period:
            return None
        df = pd.DataFrame(rates)
        ma = df['close'].rolling(period).mean().iloc[-1]
        return ma
    
    def _get_pivot_levels(self, symbol: str, tf: str = "H1") -> Optional[Dict]:
        """피봇 레벨 계산 (20봉 기준 - 백테스트와 동일)"""
        tf_const = self._get_tf_constant(tf)
        rates = mt5.copy_rates_from_pos(symbol, tf_const, 0, 25)
        if rates is None or len(rates) < 20:
            return None
        
        df = pd.DataFrame(rates)
        pivot_data = df.tail(20)
        
        # 20봉 중 최고가/최저가 사용 (백테스트와 동일)
        high_max = pivot_data['high'].max()
        low_min = pivot_data['low'].min()
        close_last = pivot_data['close'].iloc[-1]
        
        # 피봇 계산
        pivot = (high_max + low_min + close_last) / 3
        r1 = 2 * pivot - low_min
        s1 = 2 * pivot - high_max
        r2 = pivot + (high_max - low_min)
        s2 = pivot - (high_max - low_min)
        
        return {'pivot': pivot, 'r1': r1, 'r2': r2, 's1': s1, 's2': s2}
    
    def _get_bb_levels(self, symbol: str, tf: str) -> Optional[Dict]:
        """BB 상단/하단 계산 (큰TF 기준)"""
        tf_const = self._get_tf_constant(tf)
        rates = mt5.copy_rates_from_pos(symbol, tf_const, 0, 25)
        if rates is None or len(rates) < 20:
            return None
        
        df = pd.DataFrame(rates)
        bb_basis = df['close'].rolling(20).mean()
        bb_std = df['close'].rolling(20).std()
        bb_upper = (bb_basis + 2 * bb_std).iloc[-1]
        bb_lower = (bb_basis - 2 * bb_std).iloc[-1]
        
        return {'upper': bb_upper, 'lower': bb_lower}
    
    def _get_recent_high_low(self, symbol: str, tf: str) -> Optional[Dict]:
        """전고점/전저점 계산 (큰TF 최근 50봉)"""
        tf_const = self._get_tf_constant(tf)
        rates = mt5.copy_rates_from_pos(symbol, tf_const, 0, 50)
        if rates is None or len(rates) < 30:
            return None
        
        df = pd.DataFrame(rates)
        recent_high = df['high'].max()
        recent_low = df['low'].min()
        
        return {'high': recent_high, 'low': recent_low}
    
    def _close_levels_except_l6(self, symbol: str, reason: str = "breakeven"):
        """L1~L5 청산 (L6는 트레일링 유지)"""
        positions = mt5.positions_get(symbol=symbol)
        if not positions:
            return
        
        total_pnl = 0
        closed_count = 0
        
        for pos in positions:
            comment = pos.comment or ""
            # L6는 스킵 (트레일링 유지)
            if "_L6" in comment:
                logger.info(f"{symbol} L6 유지 (트레일링)")
                continue
            
            close_type = mt5.ORDER_TYPE_SELL if pos.type == mt5.POSITION_TYPE_BUY else mt5.ORDER_TYPE_BUY
            price = mt5.symbol_info_tick(symbol).bid if pos.type == mt5.POSITION_TYPE_BUY else mt5.symbol_info_tick(symbol).ask
            
            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": symbol,
                "volume": pos.volume,
                "type": close_type,
                "position": pos.ticket,
                "price": price,
                "deviation": 20,
                "magic": 123456,
                "comment": f"close_{reason}",
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": mt5.ORDER_FILLING_IOC,
            }
            result = mt5.order_send(request)
            if result is None:
                logger.warning(f"{symbol} 청산 실패: MT5 반환값 None")
                continue
            if result.retcode == mt5.TRADE_RETCODE_DONE:
                total_pnl += pos.profit
                closed_count += 1
        
        if closed_count > 0:
            logger.info(f"{symbol} Breakeven 청산: L1~L5 {closed_count}개 | ${total_pnl:.2f}")
            self.trade_logger.log_exit(symbol, price, reason, total_pnl)
            self.daily_pnl += total_pnl
            
            # L5 체결 상태 리셋
            if symbol in self.active_trades:
                self.active_trades[symbol].l5_filled = False
                self.active_trades[symbol].avg_entry_price = 0
        
        # 미체결 주문 취소 (L6 제외)
        orders = mt5.orders_get(symbol=symbol)
        if orders:
            for order in orders:
                comment = order.comment or ""
                if "_L6" not in comment:
                    mt5.order_send({
                        "action": mt5.TRADE_ACTION_REMOVE,
                        "order": order.ticket,
                    })
    
    def _update_sl_in_mt5(self, ticket: int, new_sl: float, tp: float):
        """MT5 포지션 SL 업데이트"""
        # 포지션 정보 조회
        position = mt5.positions_get(ticket=ticket)
        if not position:
            logger.warning(f"포지션 {ticket} 없음")
            return
        
        pos = position[0]
        symbol = pos.symbol
        
        # SL/TP 소수점 자릿수 맞추기
        symbol_info = mt5.symbol_info(symbol)
        if symbol_info:
            digits = symbol_info.digits
            new_sl = round(new_sl, digits)
            tp = round(tp, digits)
        
        request = {
            "action": mt5.TRADE_ACTION_SLTP,
            "symbol": symbol,
            "position": ticket,
            "sl": new_sl,
            "tp": tp,
        }
        result = mt5.order_send(request)
        if result is None:
            logger.warning(f"SL 업데이트 실패: MT5 반환값 None (ticket={ticket})")
            return
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            logger.warning(f"SL 업데이트 실패: {result.comment} (ticket={ticket}, sl={new_sl})")
    
    def close_position(self, symbol: str, reason: str = "manual"):
        """포지션 청산"""
        positions = mt5.positions_get(symbol=symbol)
        if not positions:
            return
        
        total_pnl = 0
        exit_price = 0
        
        for pos in positions:
            close_type = mt5.ORDER_TYPE_SELL if pos.type == mt5.POSITION_TYPE_BUY else mt5.ORDER_TYPE_BUY
            price = mt5.symbol_info_tick(symbol).bid if pos.type == mt5.POSITION_TYPE_BUY else mt5.symbol_info_tick(symbol).ask
            exit_price = price
            
            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": symbol,
                "volume": pos.volume,
                "type": close_type,
                "position": pos.ticket,
                "price": price,
                "deviation": 20,
                "magic": 123456,
                "comment": f"close_{reason}",
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": mt5.ORDER_FILLING_IOC,
            }
            
            result = mt5.order_send(request)
            if result is None:
                logger.warning(f"{symbol} 청산 실패: MT5 반환값 None")
                continue
            if result.retcode == mt5.TRADE_RETCODE_DONE:
                logger.info(f"{symbol} 청산: {reason}")
                total_pnl += pos.profit
        
        # 청산 로그 저장
        self.trade_logger.log_exit(symbol, exit_price, reason, total_pnl)
        self.daily_pnl += total_pnl
        
        # 미체결 주문 취소
        orders = mt5.orders_get(symbol=symbol)
        if orders:
            for order in orders:
                mt5.order_send({
                    "action": mt5.TRADE_ACTION_REMOVE,
                    "order": order.ticket,
                })
        
        if symbol in self.active_trades:
            del self.active_trades[symbol]
        
        self.strategy_manager.close_trade(symbol)
    
    def check_daily_loss_limit(self) -> bool:
        """일일 손실 한도 체크"""
        loss_limit = self.config.account_balance * (self.config.daily_loss_limit / 100)
        if self.daily_pnl <= -loss_limit:
            logger.warning(f"일일 손실 한도 도달: ${self.daily_pnl:.0f} / -${loss_limit:.0f}")
            return True
        return False
    
    def check_economic_events(self) -> bool:
        """경제지표 회피 (investing.com 별3개 지표)"""
        try:
            is_avoid, event_name = self.economic_calendar.is_high_impact_time()
            if is_avoid:
                logger.info(f"경제지표 회피: {event_name}")
                return True
            return False
        except Exception as e:
            logger.warning(f"경제지표 체크 실패: {e}")
            return False
    
    def run_cycle(self):
        """1 사이클 실행"""
        current_time = datetime.utcnow()
        
        # 날짜 변경 시 일별 요약 로그
        today = current_time.strftime("%Y-%m-%d")
        if not hasattr(self, '_last_summary_date'):
            self._last_summary_date = today
        if today != self._last_summary_date:
            self.trade_logger.log_daily_summary()
            self._last_summary_date = today
            self.daily_pnl = 0  # 일일 손익 리셋
        
        # 일일 손실 한도 체크
        if self.check_daily_loss_limit():
            self.send_telegram(f"⚠️ 일일 손실 한도 도달!\n손익: ${self.daily_pnl:.0f}\n신규 진입 중단")
            return
        
        # 경제지표 회피
        if self.check_economic_events():
            return
        
        for sym_config in self.config.symbols:
            if not sym_config.enabled:
                continue
            
            symbol = sym_config.symbol
            
            # 이미 포지션 있으면 스킵
            if symbol in self.active_trades:
                continue
            
            # 모든 전략 스캔
            signal = self.strategy_manager.scan_all(symbol, current_time)
            
            # 스캔 실패 로그 (KTR 전략)
            ktr_strategy = self.strategy_manager.get_strategy("KTR")
            if ktr_strategy:
                scan_failures = ktr_strategy.get_scan_failures()
                for fail in scan_failures:
                    self.trade_logger.log_scan_fail(
                        symbol=fail['symbol'],
                        tf=fail['tf'],
                        conditions=fail['conditions'],
                        reason=fail['reason']
                    )
            
            if signal:
                # 시그널 발생 로그
                signal_details = signal.extra.get('signal_details', {}) if signal.extra else {}
                score = signal.extra.get('score', 3) if signal.extra else 3
                
                # 기존 포지션 있으면 스킵
                if symbol in self.active_trades:
                    self.trade_logger.log_signal_found(
                        symbol=symbol,
                        tf=signal.tf,
                        direction=signal.direction,
                        score=score,
                        signal_details=signal_details,
                        skip_reason="기존 포지션 있음"
                    )
                    continue
                
                # 시그널 로그 (진입 예정)
                self.trade_logger.log_signal_found(
                    symbol=symbol,
                    tf=signal.tf,
                    direction=signal.direction,
                    score=score,
                    signal_details=signal_details,
                    skip_reason=None
                )
                
                self.execute_signal(signal)
                self.trade_logger.record_entry_executed()
        
        # 포지션 관리
        self.check_positions()
    
    def run(self):
        """메인 루프"""
        logger.info("=== LiveTraderV4 시작 ===")
        self.send_telegram("🤖 LiveTraderV4 시작")
        
        while True:
            try:
                self.run_cycle()
                time.sleep(self.config.check_interval)
            except KeyboardInterrupt:
                logger.info("사용자 중단")
                break
            except Exception as e:
                logger.error(f"오류: {e}")
                time.sleep(60)
        
        self.send_telegram("🛑 LiveTraderV4 종료")


def main():
    # MT5 초기화
    if not mt5.initialize():
        logger.error("MT5 초기화 실패")
        return
    
    # MT5 로그인 상태 확인
    account = mt5.account_info()
    if account is None:
        logger.error("❌ MT5 로그인 안됨! 계정 로그인 필요")
        mt5.shutdown()
        return
    
    logger.info("=" * 50)
    logger.info(f"✅ MT5 로그인 확인")
    logger.info(f"   계정: {account.login}")
    logger.info(f"   서버: {account.server}")
    logger.info(f"   잔고: ${account.balance:,.2f}")
    logger.info(f"   자산: ${account.equity:,.2f}")
    logger.info(f"   레버리지: 1:{account.leverage}")
    logger.info("=" * 50)
    
    # 설정 로드
    config_path = "config.json"
    if os.path.exists(config_path):
        with open(config_path, 'r') as f:
            cfg = json.load(f)
    else:
        cfg = {}
    
    # 심볼 설정
    symbols = [
        SymbolConfig("NAS100", 30.0),
        SymbolConfig("BTCUSD", 25.0),
        SymbolConfig("XAUUSD", 20.0),
        SymbolConfig("USOUSD", 15.0),
        SymbolConfig("EURUSD", 10.0),
    ]
    
    # 설정 생성
    config = LiveConfig(
        symbols=symbols,
        base_risk=cfg.get('base_risk', 7.0),
        account_balance=cfg.get('account_balance', 10000),
        telegram_token=cfg.get('telegram_token', ''),
        telegram_chat_id=cfg.get('telegram_chat_id', ''),
        check_interval=cfg.get('check_interval', 60),
        # 전략 활성화
        enable_ktr=True,
        enable_wm_pattern=True,   # ✅ W바텀 전략 활성화 (2026-02-13 검증완료)
        enable_box=False,
    )
    
    # 심볼 활성화
    for sym in symbols:
        mt5.symbol_select(sym.symbol, True)
    
    # 실행
    trader = LiveTraderV4(config)
    trader.run()
    
    mt5.shutdown()


if __name__ == "__main__":
    main()
