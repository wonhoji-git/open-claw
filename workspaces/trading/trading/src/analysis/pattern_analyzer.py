"""
거래 패턴 분석기

실거래 데이터를 분석하여:
1. 어떤 조건에서 수익이 좋았는지 패턴 파악
2. 현재 조건과 매칭하여 리스크 조정 추천
"""

import json
import os
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
from typing import List, Dict, Optional, Tuple
from collections import defaultdict


@dataclass
class TradeLog:
    """거래 기록"""
    timestamp: str
    symbol: str
    session: str          # asia, europe, us
    direction: str        # long, short
    signal_score: int     # 4-7
    trend_tf: str         # H1, H4, D1
    entry_tf: str         # M5, M1
    entry_price: float
    exit_price: float
    pnl_usd: float
    pnl_percent: float
    exit_reason: str      # tp, sl, trailing, session_end


@dataclass
class WinningPattern:
    """수익 패턴"""
    symbol: str
    session: str
    direction: str
    min_score: int
    trend_tf: str
    total_trades: int
    wins: int
    win_rate: float
    avg_pnl: float
    profit_factor: float
    confidence: float     # 신뢰도 (거래수 기반)
    risk_boost: float     # 추천 리스크 증가량


class PatternAnalyzer:
    """패턴 분석기"""
    
    def __init__(
        self,
        trade_log_path: str = "trade_logs.json",
        pattern_path: str = "winning_patterns.json",
        min_trades_for_pattern: int = 5,
        min_win_rate: float = 65.0,
        min_pf: float = 1.5
    ):
        self.trade_log_path = trade_log_path
        self.pattern_path = pattern_path
        self.min_trades = min_trades_for_pattern
        self.min_win_rate = min_win_rate
        self.min_pf = min_pf
        
        self.trade_logs: List[TradeLog] = []
        self.patterns: List[WinningPattern] = []
        
        self.load_logs()
        self.load_patterns()
    
    def load_logs(self):
        """거래 기록 로드"""
        if os.path.exists(self.trade_log_path):
            with open(self.trade_log_path, 'r') as f:
                data = json.load(f)
                self.trade_logs = [TradeLog(**d) for d in data]
    
    def save_logs(self):
        """거래 기록 저장"""
        data = [asdict(log) for log in self.trade_logs]
        with open(self.trade_log_path, 'w') as f:
            json.dump(data, f, indent=2)
    
    def load_patterns(self):
        """패턴 로드"""
        if os.path.exists(self.pattern_path):
            with open(self.pattern_path, 'r') as f:
                data = json.load(f)
                self.patterns = [WinningPattern(**d) for d in data]
    
    def save_patterns(self):
        """패턴 저장"""
        data = [asdict(p) for p in self.patterns]
        with open(self.pattern_path, 'w') as f:
            json.dump(data, f, indent=2)
    
    def add_trade(self, trade: TradeLog):
        """거래 추가"""
        self.trade_logs.append(trade)
        self.save_logs()
    
    def analyze_patterns(self, lookback_days: int = 30) -> List[WinningPattern]:
        """패턴 분석"""
        
        # 최근 거래만
        cutoff = datetime.now() - timedelta(days=lookback_days)
        recent_logs = [
            log for log in self.trade_logs
            if datetime.fromisoformat(log.timestamp) > cutoff
        ]
        
        if not recent_logs:
            return []
        
        # 조건별 그룹화
        # 키: (symbol, session, direction, score_bucket, trend_tf)
        groups = defaultdict(list)
        
        for log in recent_logs:
            # 점수 버킷 (4-5: low, 6-7: high)
            score_bucket = "high" if log.signal_score >= 6 else "low"
            
            key = (log.symbol, log.session, log.direction, score_bucket, log.trend_tf)
            groups[key].append(log)
        
        # 패턴 추출
        patterns = []
        
        for key, logs in groups.items():
            if len(logs) < self.min_trades:
                continue
            
            symbol, session, direction, score_bucket, trend_tf = key
            
            wins = [l for l in logs if l.pnl_usd > 0]
            losses = [l for l in logs if l.pnl_usd < 0]
            
            win_rate = len(wins) / len(logs) * 100
            
            gross_profit = sum(l.pnl_usd for l in wins) if wins else 0
            gross_loss = abs(sum(l.pnl_usd for l in losses)) if losses else 1
            pf = gross_profit / gross_loss if gross_loss > 0 else 0
            
            avg_pnl = sum(l.pnl_usd for l in logs) / len(logs)
            
            # 수익 패턴 조건
            if win_rate < self.min_win_rate or pf < self.min_pf:
                continue
            
            # 신뢰도 (거래수 기반, 최대 1.0)
            confidence = min(len(logs) / 20, 1.0)
            
            # 리스크 증가량 계산
            # 승률 70% 이상 + PF 2.0 이상 = +2%
            # 승률 65% 이상 + PF 1.5 이상 = +1%
            if win_rate >= 75 and pf >= 2.0:
                risk_boost = 2.0
            elif win_rate >= 70 and pf >= 1.8:
                risk_boost = 1.5
            else:
                risk_boost = 1.0
            
            # 신뢰도 반영
            risk_boost *= confidence
            
            patterns.append(WinningPattern(
                symbol=symbol,
                session=session,
                direction=direction,
                min_score=6 if score_bucket == "high" else 4,
                trend_tf=trend_tf,
                total_trades=len(logs),
                wins=len(wins),
                win_rate=win_rate,
                avg_pnl=avg_pnl,
                profit_factor=pf,
                confidence=confidence,
                risk_boost=round(risk_boost, 1)
            ))
        
        # 점수순 정렬
        patterns.sort(key=lambda x: x.win_rate * x.profit_factor, reverse=True)
        
        self.patterns = patterns
        self.save_patterns()
        
        return patterns
    
    def get_risk_adjustment(
        self,
        symbol: str,
        session: str,
        direction: str,
        signal_score: int,
        trend_tf: str
    ) -> Tuple[float, Optional[WinningPattern]]:
        """
        현재 조건에 맞는 리스크 조정량 반환
        
        Returns:
            (추가 리스크 %, 매칭된 패턴)
        """
        score_bucket = "high" if signal_score >= 6 else "low"
        
        for pattern in self.patterns:
            # 조건 매칭
            if (pattern.symbol == symbol and
                pattern.session == session and
                pattern.direction == direction and
                pattern.trend_tf == trend_tf):
                
                # 점수 조건
                if score_bucket == "high" and pattern.min_score >= 6:
                    return pattern.risk_boost, pattern
                elif score_bucket == "low" and pattern.min_score < 6:
                    return pattern.risk_boost, pattern
        
        return 0.0, None
    
    def print_patterns(self):
        """패턴 출력"""
        print("\n" + "="*60)
        print("수익 패턴 (Winning Patterns)")
        print("="*60)
        
        if not self.patterns:
            print("분석된 패턴 없음")
            return
        
        for p in self.patterns:
            print(f"\n{p.symbol} | {p.session} | {p.direction.upper()} | "
                  f"점수≥{p.min_score} | {p.trend_tf}")
            print(f"  거래: {p.total_trades} | 승률: {p.win_rate:.1f}% | "
                  f"PF: {p.profit_factor:.2f}")
            print(f"  평균손익: ${p.avg_pnl:.2f} | 신뢰도: {p.confidence:.0%}")
            print(f"  → 리스크 +{p.risk_boost:.1f}%")


def test():
    """테스트"""
    analyzer = PatternAnalyzer()
    
    # 샘플 거래 추가
    sample_trades = [
        TradeLog("2026-02-01T10:00:00", "XAUUSD", "europe", "long", 5, "H1", "M5", 
                 2800, 2820, 200, 2.0, "tp"),
        TradeLog("2026-02-02T11:00:00", "XAUUSD", "europe", "long", 6, "H1", "M5",
                 2810, 2835, 250, 2.5, "tp"),
        TradeLog("2026-02-03T10:30:00", "XAUUSD", "europe", "long", 5, "H1", "M5",
                 2820, 2800, -200, -2.0, "sl"),
        TradeLog("2026-02-04T09:00:00", "XAUUSD", "europe", "long", 6, "H1", "M5",
                 2790, 2820, 300, 3.0, "tp"),
        TradeLog("2026-02-05T10:00:00", "XAUUSD", "europe", "long", 5, "H1", "M5",
                 2815, 2840, 250, 2.5, "tp"),
    ]
    
    for trade in sample_trades:
        analyzer.add_trade(trade)
    
    # 패턴 분석
    patterns = analyzer.analyze_patterns()
    analyzer.print_patterns()
    
    # 리스크 조정 테스트
    risk_adj, pattern = analyzer.get_risk_adjustment(
        "XAUUSD", "europe", "long", 6, "H1"
    )
    
    print(f"\n테스트: XAUUSD 유럽장 LONG 6점")
    print(f"  리스크 조정: +{risk_adj:.1f}%")


if __name__ == "__main__":
    test()
