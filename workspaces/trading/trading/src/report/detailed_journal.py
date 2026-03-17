"""
상세 매매일지 시스템

1. 매매일지 (일일): 거래별 상세 기록
2. 주간 보고서: 심볼별 통계
3. 월간 보고서: 월 정산
"""

import json
import os
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
from typing import List, Dict, Optional
import logging

logger = logging.getLogger(__name__)


@dataclass
class TradeEntry:
    """거래 상세 기록"""
    timestamp: str           # 진입 시간
    symbol: str              # 심볼
    direction: str           # long/short
    session: str             # asia/europe/us
    
    # 진입 정보
    entry_price: float       # 진입가
    lots: float              # 랏수
    levels_filled: int       # 체결 레벨 수
    levels_total: int        # 전체 레벨 수
    sl_price: float          # 손절가
    
    # 진입 근거
    signal_score: int        # 더캔이지추격깨 점수 (x/7)
    trend: str               # 추세 방향
    trend_tf: str            # 추세 타임프레임
    entry_tf: str            # 진입 타임프레임
    checks_passed: List[str] # 충족 조건 목록
    
    # 청산 정보
    exit_timestamp: str = "" # 청산 시간
    exit_price: float = 0    # 청산가
    exit_reason: str = ""    # 청산 사유 (bb, ma120, trailing, sl, session_end)
    
    # 손익
    pnl_usd: float = 0       # 달러 손익
    pnl_percent: float = 0   # 퍼센트 손익
    
    # 부스트
    risk_boosted: bool = False
    boost_amount: float = 0


class DetailedJournal:
    """상세 매매일지"""
    
    def __init__(self, data_dir: str = "reports"):
        self.data_dir = data_dir
        self.trades_file = os.path.join(data_dir, "trades_history.json")
        os.makedirs(data_dir, exist_ok=True)
        self.trades: List[TradeEntry] = []
        self._load_trades()
    
    def _load_trades(self):
        """거래 기록 로드"""
        if os.path.exists(self.trades_file):
            try:
                with open(self.trades_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.trades = [TradeEntry(**t) for t in data]
            except Exception as e:
                logger.warning(f"거래 기록 로드 실패: {e}")
                self.trades = []
    
    def _save_trades(self):
        """거래 기록 저장"""
        with open(self.trades_file, 'w', encoding='utf-8') as f:
            json.dump([asdict(t) for t in self.trades], f, indent=2, ensure_ascii=False)
    
    def add_trade(self, trade: TradeEntry):
        """거래 추가"""
        self.trades.append(trade)
        self._save_trades()
        logger.info(f"매매일지 기록: {trade.symbol} {trade.direction} ${trade.pnl_usd:+.2f}")
    
    def get_trades_by_date(self, date: datetime) -> List[TradeEntry]:
        """특정 날짜 거래 조회"""
        date_str = date.strftime("%Y-%m-%d")
        return [t for t in self.trades if t.timestamp.startswith(date_str)]
    
    def get_trades_by_range(self, start: datetime, end: datetime) -> List[TradeEntry]:
        """기간별 거래 조회"""
        start_str = start.strftime("%Y-%m-%d")
        end_str = end.strftime("%Y-%m-%d")
        return [t for t in self.trades 
                if start_str <= t.timestamp[:10] <= end_str]
    
    # ==================== 매매일지 (일일) ====================
    
    def generate_daily_journal(self, date: datetime = None) -> str:
        """일일 매매일지 생성"""
        if date is None:
            date = datetime.now()
        
        trades = self.get_trades_by_date(date)
        date_str = date.strftime("%Y-%m-%d")
        
        html = self._html_header(f"매매일지 - {date_str}")
        
        # 요약
        total_pnl = sum(t.pnl_usd for t in trades)
        wins = len([t for t in trades if t.pnl_usd > 0])
        losses = len([t for t in trades if t.pnl_usd < 0])
        
        html += f"""
        <div class="summary-box">
            <h2>📊 일일 요약</h2>
            <div class="stats-grid">
                <div class="stat">
                    <div class="stat-value">{len(trades)}</div>
                    <div class="stat-label">총 거래</div>
                </div>
                <div class="stat">
                    <div class="stat-value win">{wins}</div>
                    <div class="stat-label">익절</div>
                </div>
                <div class="stat">
                    <div class="stat-value lose">{losses}</div>
                    <div class="stat-label">손절</div>
                </div>
                <div class="stat">
                    <div class="stat-value {'win' if total_pnl >= 0 else 'lose'}">${total_pnl:+.2f}</div>
                    <div class="stat-label">총 손익</div>
                </div>
            </div>
        </div>
        """
        
        # 거래별 상세
        html += "<h2>📝 거래 상세</h2>"
        
        if not trades:
            html += "<p>거래 내역이 없습니다.</p>"
        else:
            for i, t in enumerate(trades, 1):
                pnl_class = "win" if t.pnl_usd >= 0 else "lose"
                direction_icon = "🔴" if t.direction == "short" else "🟢"
                exit_reason_kr = self._exit_reason_kr(t.exit_reason)
                
                html += f"""
                <div class="trade-card">
                    <div class="trade-header">
                        <span class="trade-num">#{i}</span>
                        <span class="trade-symbol">{t.symbol}</span>
                        <span class="trade-direction">{direction_icon} {t.direction.upper()}</span>
                        <span class="trade-pnl {pnl_class}">${t.pnl_usd:+.2f}</span>
                    </div>
                    
                    <div class="trade-body">
                        <div class="trade-section">
                            <h4>진입 정보</h4>
                            <table>
                                <tr><td>시간</td><td>{t.timestamp}</td></tr>
                                <tr><td>세션</td><td>{t.session.upper()}</td></tr>
                                <tr><td>진입가</td><td>{t.entry_price:.2f}</td></tr>
                                <tr><td>랏수</td><td>{t.lots:.2f}</td></tr>
                                <tr><td>레벨</td><td>{t.levels_filled}/{t.levels_total}</td></tr>
                                <tr><td>손절가</td><td>{t.sl_price:.2f}</td></tr>
                            </table>
                        </div>
                        
                        <div class="trade-section">
                            <h4>진입 근거</h4>
                            <table>
                                <tr><td>시그널 점수</td><td><strong>{t.signal_score}/7</strong></td></tr>
                                <tr><td>추세</td><td>{t.trend} ({t.trend_tf})</td></tr>
                                <tr><td>진입 TF</td><td>{t.entry_tf}</td></tr>
                                <tr><td>충족 조건</td><td>{', '.join(t.checks_passed) if t.checks_passed else '-'}</td></tr>
                                {f'<tr><td>리스크 부스트</td><td>+{t.boost_amount}%</td></tr>' if t.risk_boosted else ''}
                            </table>
                        </div>
                        
                        <div class="trade-section">
                            <h4>청산 정보</h4>
                            <table>
                                <tr><td>시간</td><td>{t.exit_timestamp}</td></tr>
                                <tr><td>청산가</td><td>{t.exit_price:.2f}</td></tr>
                                <tr><td>청산 사유</td><td><strong>{exit_reason_kr}</strong></td></tr>
                                <tr><td>손익</td><td class="{pnl_class}">${t.pnl_usd:+.2f} ({t.pnl_percent:+.2f}%)</td></tr>
                            </table>
                        </div>
                    </div>
                </div>
                """
        
        html += self._html_footer()
        
        # 저장
        output_path = os.path.join(self.data_dir, f"journal_{date_str}.html")
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html)
        
        return output_path
    
    # ==================== 주간 보고서 ====================
    
    def generate_weekly_report(self, week_start: datetime = None) -> str:
        """주간 보고서 생성"""
        if week_start is None:
            today = datetime.now()
            week_start = today - timedelta(days=today.weekday())
        
        week_end = week_start + timedelta(days=6)
        trades = self.get_trades_by_range(week_start, week_end)
        
        week_str = week_start.strftime("%Y-%m-%d")
        html = self._html_header(f"주간 보고서 - {week_str} ~ {week_end.strftime('%Y-%m-%d')}")
        
        # 전체 통계
        total_pnl = sum(t.pnl_usd for t in trades)
        total_lots = sum(t.lots for t in trades)
        wins = [t for t in trades if t.pnl_usd > 0]
        losses = [t for t in trades if t.pnl_usd < 0]
        win_rate = len(wins) / len(trades) * 100 if trades else 0
        
        html += f"""
        <div class="summary-box">
            <h2>📊 주간 요약</h2>
            <div class="stats-grid">
                <div class="stat">
                    <div class="stat-value">{len(trades)}</div>
                    <div class="stat-label">총 거래</div>
                </div>
                <div class="stat">
                    <div class="stat-value">{win_rate:.1f}%</div>
                    <div class="stat-label">승률</div>
                </div>
                <div class="stat">
                    <div class="stat-value">{total_lots:.2f}</div>
                    <div class="stat-label">총 랏수</div>
                </div>
                <div class="stat">
                    <div class="stat-value {'win' if total_pnl >= 0 else 'lose'}">${total_pnl:+.2f}</div>
                    <div class="stat-label">총 손익</div>
                </div>
            </div>
        </div>
        """
        
        # 심볼별 통계
        html += "<h2>📈 심볼별 성과</h2>"
        html += "<table class='data-table'>"
        html += "<tr><th>심볼</th><th>거래수</th><th>익절</th><th>손절</th><th>승률</th><th>총 랏</th><th>수익금</th><th>손실금</th><th>순손익</th></tr>"
        
        symbols = set(t.symbol for t in trades)
        for symbol in sorted(symbols):
            sym_trades = [t for t in trades if t.symbol == symbol]
            sym_wins = [t for t in sym_trades if t.pnl_usd > 0]
            sym_losses = [t for t in sym_trades if t.pnl_usd < 0]
            sym_wr = len(sym_wins) / len(sym_trades) * 100 if sym_trades else 0
            sym_lots = sum(t.lots for t in sym_trades)
            profit = sum(t.pnl_usd for t in sym_wins)
            loss = sum(t.pnl_usd for t in sym_losses)
            net = profit + loss
            
            pnl_class = "win" if net >= 0 else "lose"
            html += f"""
            <tr>
                <td><strong>{symbol}</strong></td>
                <td>{len(sym_trades)}</td>
                <td class="win">{len(sym_wins)}</td>
                <td class="lose">{len(sym_losses)}</td>
                <td>{sym_wr:.1f}%</td>
                <td>{sym_lots:.2f}</td>
                <td class="win">${profit:+.2f}</td>
                <td class="lose">${loss:.2f}</td>
                <td class="{pnl_class}"><strong>${net:+.2f}</strong></td>
            </tr>
            """
        
        html += "</table>"
        
        # 일별 추이
        html += "<h2>📅 일별 손익</h2>"
        html += "<table class='data-table'>"
        html += "<tr><th>날짜</th><th>거래수</th><th>손익</th><th>누적</th></tr>"
        
        cumulative = 0
        for i in range(7):
            day = week_start + timedelta(days=i)
            day_trades = self.get_trades_by_date(day)
            day_pnl = sum(t.pnl_usd for t in day_trades)
            cumulative += day_pnl
            pnl_class = "win" if day_pnl >= 0 else "lose"
            cum_class = "win" if cumulative >= 0 else "lose"
            
            html += f"""
            <tr>
                <td>{day.strftime('%Y-%m-%d (%a)')}</td>
                <td>{len(day_trades)}</td>
                <td class="{pnl_class}">${day_pnl:+.2f}</td>
                <td class="{cum_class}">${cumulative:+.2f}</td>
            </tr>
            """
        
        html += "</table>"
        html += self._html_footer()
        
        # 저장
        output_path = os.path.join(self.data_dir, f"weekly_{week_str}.html")
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html)
        
        return output_path
    
    # ==================== 월간 보고서 ====================
    
    def generate_monthly_report(self, year: int = None, month: int = None) -> str:
        """월간 보고서 생성"""
        if year is None or month is None:
            now = datetime.now()
            year, month = now.year, now.month
        
        start = datetime(year, month, 1)
        if month == 12:
            end = datetime(year + 1, 1, 1) - timedelta(days=1)
        else:
            end = datetime(year, month + 1, 1) - timedelta(days=1)
        
        trades = self.get_trades_by_range(start, end)
        month_str = f"{year}-{month:02d}"
        
        html = self._html_header(f"월간 보고서 - {year}년 {month}월")
        
        # 전체 통계
        total_pnl = sum(t.pnl_usd for t in trades)
        total_lots = sum(t.lots for t in trades)
        wins = [t for t in trades if t.pnl_usd > 0]
        losses = [t for t in trades if t.pnl_usd < 0]
        win_rate = len(wins) / len(trades) * 100 if trades else 0
        avg_win = sum(t.pnl_usd for t in wins) / len(wins) if wins else 0
        avg_loss = sum(t.pnl_usd for t in losses) / len(losses) if losses else 0
        
        html += f"""
        <div class="summary-box">
            <h2>📊 월간 요약</h2>
            <div class="stats-grid">
                <div class="stat">
                    <div class="stat-value">{len(trades)}</div>
                    <div class="stat-label">총 거래</div>
                </div>
                <div class="stat">
                    <div class="stat-value">{win_rate:.1f}%</div>
                    <div class="stat-label">승률</div>
                </div>
                <div class="stat">
                    <div class="stat-value">{total_lots:.2f}</div>
                    <div class="stat-label">총 랏수</div>
                </div>
                <div class="stat">
                    <div class="stat-value {'win' if total_pnl >= 0 else 'lose'}">${total_pnl:+.2f}</div>
                    <div class="stat-label">총 손익</div>
                </div>
            </div>
            <div class="stats-grid">
                <div class="stat">
                    <div class="stat-value win">${avg_win:+.2f}</div>
                    <div class="stat-label">평균 수익</div>
                </div>
                <div class="stat">
                    <div class="stat-value lose">${avg_loss:.2f}</div>
                    <div class="stat-label">평균 손실</div>
                </div>
                <div class="stat">
                    <div class="stat-value">{abs(avg_win/avg_loss):.2f}</div>
                    <div class="stat-label">손익비</div>
                </div>
            </div>
        </div>
        """
        
        # 심볼별 통계
        html += "<h2>📈 심볼별 성과</h2>"
        html += "<table class='data-table'>"
        html += "<tr><th>심볼</th><th>거래</th><th>승률</th><th>총 랏</th><th>수익</th><th>손실</th><th>순손익</th></tr>"
        
        symbols = set(t.symbol for t in trades)
        for symbol in sorted(symbols):
            sym_trades = [t for t in trades if t.symbol == symbol]
            sym_wins = [t for t in sym_trades if t.pnl_usd > 0]
            sym_wr = len(sym_wins) / len(sym_trades) * 100 if sym_trades else 0
            sym_lots = sum(t.lots for t in sym_trades)
            profit = sum(t.pnl_usd for t in sym_wins)
            loss = sum(t.pnl_usd for t in [t for t in sym_trades if t.pnl_usd < 0])
            net = profit + loss
            
            pnl_class = "win" if net >= 0 else "lose"
            html += f"""
            <tr>
                <td><strong>{symbol}</strong></td>
                <td>{len(sym_trades)}</td>
                <td>{sym_wr:.1f}%</td>
                <td>{sym_lots:.2f}</td>
                <td class="win">${profit:+.2f}</td>
                <td class="lose">${loss:.2f}</td>
                <td class="{pnl_class}"><strong>${net:+.2f}</strong></td>
            </tr>
            """
        
        html += "</table>"
        
        # 주별 추이
        html += "<h2>📅 주별 손익</h2>"
        html += "<table class='data-table'>"
        html += "<tr><th>주차</th><th>거래수</th><th>손익</th><th>누적</th></tr>"
        
        cumulative = 0
        week_num = 1
        current = start
        while current <= end:
            week_end = min(current + timedelta(days=6), end)
            week_trades = self.get_trades_by_range(current, week_end)
            week_pnl = sum(t.pnl_usd for t in week_trades)
            cumulative += week_pnl
            pnl_class = "win" if week_pnl >= 0 else "lose"
            cum_class = "win" if cumulative >= 0 else "lose"
            
            html += f"""
            <tr>
                <td>{week_num}주차 ({current.strftime('%m/%d')}~{week_end.strftime('%m/%d')})</td>
                <td>{len(week_trades)}</td>
                <td class="{pnl_class}">${week_pnl:+.2f}</td>
                <td class="{cum_class}">${cumulative:+.2f}</td>
            </tr>
            """
            current = week_end + timedelta(days=1)
            week_num += 1
        
        html += "</table>"
        html += self._html_footer()
        
        # 저장
        output_path = os.path.join(self.data_dir, f"monthly_{month_str}.html")
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html)
        
        return output_path
    
    # ==================== 헬퍼 ====================
    
    def _exit_reason_kr(self, reason: str) -> str:
        """청산 사유 한글 변환"""
        reasons = {
            'bb': 'BB 익절',
            'ma120': 'MA120 익절',
            'trailing': '트레일링 스탑',
            'sl': '손절',
            'session_end': '세션 종료',
            'manual': '수동 청산',
            'timeout': '시간 초과'
        }
        return reasons.get(reason, reason)
    
    def _html_header(self, title: str) -> str:
        return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>{title}</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #1a1a2e; color: #eee; padding: 20px; }}
        h1 {{ text-align: center; margin-bottom: 30px; color: #00d4ff; }}
        h2 {{ margin: 30px 0 15px; color: #00d4ff; border-bottom: 2px solid #00d4ff; padding-bottom: 5px; }}
        h4 {{ color: #888; margin-bottom: 10px; }}
        
        .summary-box {{ background: #16213e; padding: 20px; border-radius: 10px; margin-bottom: 20px; }}
        .stats-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 15px; margin-top: 15px; }}
        .stat {{ text-align: center; padding: 15px; background: #1a1a2e; border-radius: 8px; }}
        .stat-value {{ font-size: 24px; font-weight: bold; }}
        .stat-label {{ color: #888; font-size: 12px; margin-top: 5px; }}
        
        .trade-card {{ background: #16213e; border-radius: 10px; margin-bottom: 20px; overflow: hidden; }}
        .trade-header {{ display: flex; align-items: center; gap: 15px; padding: 15px 20px; background: #0f3460; }}
        .trade-num {{ color: #888; }}
        .trade-symbol {{ font-weight: bold; font-size: 18px; }}
        .trade-direction {{ padding: 3px 10px; border-radius: 4px; font-size: 12px; }}
        .trade-pnl {{ margin-left: auto; font-size: 20px; font-weight: bold; }}
        .trade-body {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 20px; padding: 20px; }}
        .trade-section table {{ width: 100%; }}
        .trade-section td {{ padding: 5px 0; }}
        .trade-section td:first-child {{ color: #888; }}
        
        .data-table {{ width: 100%; border-collapse: collapse; background: #16213e; border-radius: 10px; overflow: hidden; }}
        .data-table th, .data-table td {{ padding: 12px 15px; text-align: left; border-bottom: 1px solid #2a2a4a; }}
        .data-table th {{ background: #0f3460; }}
        
        .win {{ color: #00ff88; }}
        .lose {{ color: #ff4757; }}
        
        .footer {{ text-align: center; color: #666; margin-top: 40px; padding: 20px; }}
    </style>
</head>
<body>
<h1>{title}</h1>
"""
    
    def _html_footer(self) -> str:
        return f"""
<div class="footer">
    Generated by 김직선 KTR Bot v2.0 | {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
</div>
</body>
</html>
"""
