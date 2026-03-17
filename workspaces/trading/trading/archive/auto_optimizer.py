"""
자동 최적화 시스템

1. 주간 백테스트 실행
2. 실거래 성과 분석
3. 최적 설정 도출
4. 자동 적용
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import json
import os
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
from typing import List, Dict, Tuple, Optional
import itertools

import sys
sys.path.append('src')
from strategy.detector import KimJikseonDetector, Signal


@dataclass
class BacktestResult:
    """백테스트 결과"""
    symbol: str
    trend_tf: str
    entry_tf: str
    total_trades: int
    win_rate: float
    profit_factor: float
    total_return: float
    max_drawdown: float
    sharpe_ratio: float
    
    def score(self) -> float:
        """종합 점수 (높을수록 좋음)"""
        if self.total_trades < 10:
            return 0
        return (
            self.win_rate * 0.3 +
            min(self.profit_factor, 3) / 3 * 30 +
            min(self.total_return, 200) / 200 * 20 +
            max(0, 50 - self.max_drawdown) / 50 * 20
        )


@dataclass
class OptimalConfig:
    """최적 설정"""
    symbol: str
    weight: float
    trend_tf: str
    entry_tf: str
    score: float
    updated_at: str


class AutoOptimizer:
    """자동 최적화 시스템"""
    
    TIMEFRAMES = {
        'M1': mt5.TIMEFRAME_M1,
        'M5': mt5.TIMEFRAME_M5,
        'M15': mt5.TIMEFRAME_M15,
        'H1': mt5.TIMEFRAME_H1,
        'H2': mt5.TIMEFRAME_H2,
        'H4': mt5.TIMEFRAME_H4,
        'D1': mt5.TIMEFRAME_D1,
    }
    
    # 테스트할 타임프레임 조합
    TREND_TFS = ['H1', 'H2', 'H4', 'D1']
    ENTRY_TFS = ['M1', 'M5', 'M15']
    
    def __init__(
        self,
        symbols: List[str] = None,
        config_path: str = "optimal_config.json",
        min_trades: int = 10,
        lookback_days: int = 30
    ):
        self.symbols = symbols or ['NAS100', 'BTCUSD', 'XAUUSD']
        self.config_path = config_path
        self.min_trades = min_trades
        self.lookback_days = lookback_days
        self.detector = KimJikseonDetector(min_checks=4)
        self.results: List[BacktestResult] = []
    
    def get_ohlcv(self, symbol: str, timeframe: int, bars: int = 500) -> Optional[pd.DataFrame]:
        rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, bars)
        if rates is None:
            return None
        
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.rename(columns={'tick_volume': 'volume'})
        return df
    
    def get_trend(self, df: pd.DataFrame) -> str:
        """MA 기반 추세 판단"""
        if len(df) < 50:
            return "none"
        
        ma20 = df['close'].rolling(20).mean().iloc[-1]
        ma50 = df['close'].rolling(50).mean().iloc[-1]
        current = df['close'].iloc[-1]
        
        if current > ma20 > ma50:
            return "long"
        elif current < ma20 < ma50:
            return "short"
        return "none"
    
    def run_backtest(
        self,
        symbol: str,
        trend_tf: str,
        entry_tf: str,
        days: int = 30
    ) -> Optional[BacktestResult]:
        """단일 조합 백테스트"""
        
        # 데이터 로드
        entry_tf_mt5 = self.TIMEFRAMES[entry_tf]
        trend_tf_mt5 = self.TIMEFRAMES[trend_tf]
        
        # 진입 타임프레임 데이터
        bars_needed = days * 24 * 12 if entry_tf == 'M5' else days * 24 * 60
        bars_needed = min(bars_needed, 5000)
        
        entry_df = self.get_ohlcv(symbol, entry_tf_mt5, bars_needed)
        if entry_df is None or len(entry_df) < 200:
            return None
        
        # 추세 타임프레임 데이터
        trend_df = self.get_ohlcv(symbol, trend_tf_mt5, 200)
        if trend_df is None:
            return None
        
        # 시뮬레이션
        trades = []
        balance = 10000
        position = None
        
        for i in range(200, len(entry_df) - 10):
            current_time = entry_df.iloc[i]['time']
            
            # 추세 판단 (해당 시점의 추세 데이터)
            trend_data = trend_df[trend_df['time'] <= current_time].tail(50)
            if len(trend_data) < 20:
                continue
            
            trend = self.get_trend(trend_data)
            
            # 진입 시그널
            analysis_df = entry_df.iloc[i-199:i+1].copy().reset_index(drop=True)
            signal = self.detector.analyze(analysis_df)
            
            # 포지션 없을 때 진입
            if position is None and signal.signal != Signal.NONE:
                if trend != "none" and signal.signal.value == trend:
                    position = {
                        'direction': signal.signal.value,
                        'entry_price': entry_df.iloc[i]['close'],
                        'entry_idx': i,
                    }
            
            # 포지션 있을 때 청산 체크 (단순: 20봉 후 또는 1% 손익)
            elif position is not None:
                current_price = entry_df.iloc[i]['close']
                entry_price = position['entry_price']
                
                if position['direction'] == 'long':
                    pnl_pct = (current_price - entry_price) / entry_price * 100
                else:
                    pnl_pct = (entry_price - current_price) / entry_price * 100
                
                # 청산 조건
                bars_held = i - position['entry_idx']
                if abs(pnl_pct) >= 1.0 or bars_held >= 20:
                    trades.append({
                        'direction': position['direction'],
                        'pnl_pct': pnl_pct,
                        'bars_held': bars_held,
                    })
                    position = None
        
        if len(trades) < self.min_trades:
            return None
        
        # 성과 계산
        wins = [t for t in trades if t['pnl_pct'] > 0]
        losses = [t for t in trades if t['pnl_pct'] < 0]
        
        win_rate = len(wins) / len(trades) * 100
        
        gross_profit = sum(t['pnl_pct'] for t in wins) if wins else 0
        gross_loss = abs(sum(t['pnl_pct'] for t in losses)) if losses else 1
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else 0
        
        total_return = sum(t['pnl_pct'] for t in trades)
        
        # MDD 계산
        equity = [0]
        for t in trades:
            equity.append(equity[-1] + t['pnl_pct'])
        
        peak = 0
        max_dd = 0
        for e in equity:
            if e > peak:
                peak = e
            dd = peak - e
            if dd > max_dd:
                max_dd = dd
        
        # Sharpe (간단 버전)
        returns = [t['pnl_pct'] for t in trades]
        sharpe = np.mean(returns) / np.std(returns) * np.sqrt(252) if np.std(returns) > 0 else 0
        
        return BacktestResult(
            symbol=symbol,
            trend_tf=trend_tf,
            entry_tf=entry_tf,
            total_trades=len(trades),
            win_rate=win_rate,
            profit_factor=profit_factor,
            total_return=total_return,
            max_drawdown=max_dd,
            sharpe_ratio=sharpe
        )
    
    def run_full_optimization(self) -> Dict[str, OptimalConfig]:
        """전체 최적화 실행"""
        print("="*60)
        print("자동 최적화 시작")
        print(f"심볼: {self.symbols}")
        print(f"기간: {self.lookback_days}일")
        print("="*60)
        
        if not mt5.initialize():
            print("MT5 초기화 실패")
            return {}
        
        all_results = []
        
        for symbol in self.symbols:
            print(f"\n[{symbol}] 최적화 중...")
            mt5.symbol_select(symbol, True)
            
            for trend_tf in self.TREND_TFS:
                for entry_tf in self.ENTRY_TFS:
                    # 추세 TF가 진입 TF보다 커야 함
                    if self.TIMEFRAMES[trend_tf] <= self.TIMEFRAMES[entry_tf]:
                        continue
                    
                    result = self.run_backtest(symbol, trend_tf, entry_tf, self.lookback_days)
                    
                    if result:
                        all_results.append(result)
                        print(f"  {trend_tf}/{entry_tf}: {result.total_trades}거래, "
                              f"승률 {result.win_rate:.1f}%, PF {result.profit_factor:.2f}, "
                              f"점수 {result.score():.1f}")
        
        # 심볼별 최적 설정 도출
        optimal_configs = {}
        
        for symbol in self.symbols:
            symbol_results = [r for r in all_results if r.symbol == symbol]
            
            if not symbol_results:
                continue
            
            # 점수 기준 정렬
            symbol_results.sort(key=lambda x: x.score(), reverse=True)
            best = symbol_results[0]
            
            # 비중 계산 (점수 기반)
            total_score = sum(r.score() for r in [
                max([r for r in all_results if r.symbol == s], key=lambda x: x.score(), default=None)
                for s in self.symbols
            ] if r)
            
            weight = (best.score() / total_score * 100) if total_score > 0 else 33.3
            
            optimal_configs[symbol] = OptimalConfig(
                symbol=symbol,
                weight=round(weight, 1),
                trend_tf=best.trend_tf,
                entry_tf=best.entry_tf,
                score=best.score(),
                updated_at=datetime.now().isoformat()
            )
            
            print(f"\n[{symbol}] 최적 설정:")
            print(f"  추세 TF: {best.trend_tf}")
            print(f"  진입 TF: {best.entry_tf}")
            print(f"  점수: {best.score():.1f}")
            print(f"  비중: {weight:.1f}%")
        
        mt5.shutdown()
        
        return optimal_configs
    
    def analyze_live_trades(self) -> Dict:
        """실거래 성과 분석"""
        if not mt5.initialize():
            return {}
        
        # 최근 거래 내역 조회
        from_date = datetime.now() - timedelta(days=7)
        deals = mt5.history_deals_get(from_date, datetime.now())
        
        if not deals:
            mt5.shutdown()
            return {}
        
        # 심볼별 성과
        symbol_stats = {}
        
        for deal in deals:
            if deal.profit == 0:  # 진입 거래 제외
                continue
            
            symbol = deal.symbol
            if symbol not in symbol_stats:
                symbol_stats[symbol] = {
                    'trades': 0,
                    'wins': 0,
                    'total_profit': 0,
                    'gross_profit': 0,
                    'gross_loss': 0,
                }
            
            symbol_stats[symbol]['trades'] += 1
            symbol_stats[symbol]['total_profit'] += deal.profit
            
            if deal.profit > 0:
                symbol_stats[symbol]['wins'] += 1
                symbol_stats[symbol]['gross_profit'] += deal.profit
            else:
                symbol_stats[symbol]['gross_loss'] += abs(deal.profit)
        
        # 성과 지표 계산
        for symbol, stats in symbol_stats.items():
            stats['win_rate'] = stats['wins'] / stats['trades'] * 100 if stats['trades'] > 0 else 0
            stats['profit_factor'] = (
                stats['gross_profit'] / stats['gross_loss'] 
                if stats['gross_loss'] > 0 else 0
            )
        
        mt5.shutdown()
        
        return symbol_stats
    
    def save_config(self, configs: Dict[str, OptimalConfig]):
        """설정 저장"""
        data = {k: asdict(v) for k, v in configs.items()}
        
        with open(self.config_path, 'w') as f:
            json.dump(data, f, indent=2)
        
        print(f"\n설정 저장: {self.config_path}")
    
    def load_config(self) -> Dict[str, OptimalConfig]:
        """설정 로드"""
        if not os.path.exists(self.config_path):
            return {}
        
        with open(self.config_path, 'r') as f:
            data = json.load(f)
        
        return {k: OptimalConfig(**v) for k, v in data.items()}
    
    def generate_live_config(self, configs: Dict[str, OptimalConfig]) -> str:
        """live_trader.py용 설정 생성"""
        lines = [
            "# 자동 생성된 최적 설정",
            f"# 생성일: {datetime.now().isoformat()}",
            "",
            "symbols=[",
        ]
        
        for symbol, cfg in configs.items():
            lines.append(f'    SymbolConfig("{symbol}", {cfg.weight}),')
        
        lines.append("],")
        
        # 가장 좋은 타임프레임 조합 선택
        best_cfg = max(configs.values(), key=lambda x: x.score)
        lines.append(f'trend_timeframe="{best_cfg.trend_tf}",')
        lines.append(f'entry_timeframe="{best_cfg.entry_tf}",')
        
        return "\n".join(lines)
    
    def run_weekly_optimization(self):
        """주간 최적화 실행 및 적용"""
        print("="*60)
        print("주간 자동 최적화")
        print(f"시간: {datetime.now()}")
        print("="*60)
        
        # 1. 백테스트 최적화
        optimal_configs = self.run_full_optimization()
        
        if not optimal_configs:
            print("최적화 실패")
            return
        
        # 2. 실거래 성과 분석
        live_stats = self.analyze_live_trades()
        
        if live_stats:
            print("\n실거래 성과 (최근 7일):")
            for symbol, stats in live_stats.items():
                print(f"  {symbol}: {stats['trades']}거래, "
                      f"승률 {stats['win_rate']:.1f}%, "
                      f"PF {stats['profit_factor']:.2f}")
            
            # 실거래 성과로 비중 조정
            for symbol, stats in live_stats.items():
                if symbol in optimal_configs:
                    # 실거래 성과가 좋으면 비중 증가
                    if stats['win_rate'] > 60 and stats['profit_factor'] > 1.5:
                        optimal_configs[symbol].weight *= 1.1
                    # 나쁘면 감소
                    elif stats['win_rate'] < 40 or stats['profit_factor'] < 0.8:
                        optimal_configs[symbol].weight *= 0.9
            
            # 비중 정규화
            total_weight = sum(c.weight for c in optimal_configs.values())
            for cfg in optimal_configs.values():
                cfg.weight = round(cfg.weight / total_weight * 100, 1)
        
        # 3. 설정 저장
        self.save_config(optimal_configs)
        
        # 4. live_trader 설정 출력
        print("\n" + "="*60)
        print("live_trader.py 설정 업데이트:")
        print("="*60)
        print(self.generate_live_config(optimal_configs))
        
        return optimal_configs


def main():
    optimizer = AutoOptimizer(
        symbols=['NAS100', 'BTCUSD', 'XAUUSD'],
        lookback_days=30,
        min_trades=10
    )
    
    # 주간 최적화 실행
    configs = optimizer.run_weekly_optimization()
    
    if configs:
        print("\n최적화 완료!")
        print("optimal_config.json 파일이 업데이트되었습니다.")


if __name__ == "__main__":
    main()
