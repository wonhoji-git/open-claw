"""
매매일지 HTML 리포트 생성기
- 일간 매매일지
- 주간 결산
- 월간 결산
"""

import os
from datetime import datetime, timedelta
from typing import List, Dict
from dataclasses import dataclass


@dataclass
class TradeRecord:
    """거래 기록"""
    timestamp: datetime
    symbol: str
    direction: str
    entry_price: float
    exit_price: float
    lots: float
    pnl_usd: float
    pnl_percent: float
    session: str
    exit_reason: str
    levels_filled: int
    levels_total: int


class TradeJournal:
    """매매일지 생성기"""
    
    def __init__(self, output_dir: str = "reports"):
        self.output_dir = output_dir
        self.trades: List[TradeRecord] = []
        os.makedirs(output_dir, exist_ok=True)
    
    def add_trade(self, trade: TradeRecord):
        self.trades.append(trade)
    
    def _get_html_header(self, title: str) -> str:
        return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>{title}</title>
    <style>
        body {{ font-family: 'Segoe UI', Arial, sans-serif; margin: 20px; background: #1a1a2e; color: #eee; }}
        h1, h2, h3 {{ color: #00d9ff; }}
        .summary {{ display: flex; gap: 20px; flex-wrap: wrap; margin-bottom: 30px; }}
        .card {{ background: #16213e; padding: 20px; border-radius: 10px; min-width: 200px; }}
        .card h3 {{ margin-top: 0; font-size: 14px; color: #888; }}
        .card .value {{ font-size: 28px; font-weight: bold; }}
        .profit {{ color: #00ff88; }}
        .loss {{ color: #ff4757; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 20px; }}
        th, td {{ padding: 12px; text-align: left; border-bottom: 1px solid #333; }}
        th {{ background: #0f3460; color: #00d9ff; }}
        tr:hover {{ background: #1f4068; }}
        .win {{ color: #00ff88; }}
        .lose {{ color: #ff4757; }}
        .tag {{ padding: 3px 8px; border-radius: 4px; font-size: 12px; }}
        .tag-long {{ background: #00ff8820; color: #00ff88; }}
        .tag-short {{ background: #ff475720; color: #ff4757; }}
        .tag-asia {{ background: #ffd93d20; color: #ffd93d; }}
        .tag-europe {{ background: #6c5ce720; color: #6c5ce7; }}
        .tag-us {{ background: #00d9ff20; color: #00d9ff; }}
        .chart {{ margin: 20px 0; padding: 20px; background: #16213e; border-radius: 10px; }}
        .bar {{ height: 30px; border-radius: 5px; margin: 5px 0; display: flex; align-items: center; padding-left: 10px; }}
        .bar-profit {{ background: linear-gradient(90deg, #00ff8840, #00ff8810); }}
        .bar-loss {{ background: linear-gradient(90deg, #ff475740, #ff475710); }}
    </style>
</head>
<body>
"""
    
    def _get_html_footer(self) -> str:
        return """
</body>
</html>
"""
    
    def generate_daily_report(self, date: datetime) -> str:
        """일간 매매일지 생성"""
        day_trades = [t for t in self.trades if t.timestamp.date() == date.date()]
        
        if not day_trades:
            return ""
        
        # 통계
        total_pnl = sum(t.pnl_usd for t in day_trades)
        wins = [t for t in day_trades if t.pnl_usd > 0]
        losses = [t for t in day_trades if t.pnl_usd < 0]
        win_rate = len(wins) / len(day_trades) * 100 if day_trades else 0
        
        title = f"매매일지 - {date.strftime('%Y-%m-%d')}"
        html = self._get_html_header(title)
        
        html += f"<h1>📊 {title}</h1>"
        
        # 요약 카드
        html += '<div class="summary">'
        html += f'''
        <div class="card">
            <h3>총 거래</h3>
            <div class="value">{len(day_trades)}건</div>
        </div>
        <div class="card">
            <h3>승률</h3>
            <div class="value">{win_rate:.1f}%</div>
        </div>
        <div class="card">
            <h3>총 손익</h3>
            <div class="value {'profit' if total_pnl >= 0 else 'loss'}">${total_pnl:+,.2f}</div>
        </div>
        <div class="card">
            <h3>승/패</h3>
            <div class="value"><span class="profit">{len(wins)}</span> / <span class="loss">{len(losses)}</span></div>
        </div>
        '''
        html += '</div>'
        
        # 거래 테이블
        html += '<h2>거래 내역</h2>'
        html += '<table>'
        html += '<tr><th>시간</th><th>심볼</th><th>방향</th><th>세션</th><th>진입/청산</th><th>랏</th><th>손익</th><th>청산사유</th></tr>'
        
        for t in day_trades:
            direction_class = 'tag-long' if t.direction == 'long' else 'tag-short'
            session_class = f'tag-{t.session}'
            pnl_class = 'win' if t.pnl_usd >= 0 else 'lose'
            
            html += f'''
            <tr>
                <td>{t.timestamp.strftime('%H:%M')}</td>
                <td>{t.symbol}</td>
                <td><span class="tag {direction_class}">{t.direction.upper()}</span></td>
                <td><span class="tag {session_class}">{t.session}</span></td>
                <td>{t.entry_price:.2f} → {t.exit_price:.2f}</td>
                <td>{t.lots:.2f}</td>
                <td class="{pnl_class}">${t.pnl_usd:+,.2f}</td>
                <td>{t.exit_reason}</td>
            </tr>
            '''
        
        html += '</table>'
        html += self._get_html_footer()
        
        # 저장
        filename = f"daily_{date.strftime('%Y%m%d')}.html"
        filepath = os.path.join(self.output_dir, filename)
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(html)
        
        return filepath
    
    def generate_weekly_report(self, week_start: datetime) -> str:
        """주간 결산"""
        week_end = week_start + timedelta(days=7)
        week_trades = [t for t in self.trades 
                       if week_start.date() <= t.timestamp.date() < week_end.date()]
        
        if not week_trades:
            return ""
        
        # 심볼별 통계
        symbol_stats = {}
        for t in week_trades:
            if t.symbol not in symbol_stats:
                symbol_stats[t.symbol] = {'trades': 0, 'wins': 0, 'pnl': 0}
            symbol_stats[t.symbol]['trades'] += 1
            symbol_stats[t.symbol]['pnl'] += t.pnl_usd
            if t.pnl_usd > 0:
                symbol_stats[t.symbol]['wins'] += 1
        
        total_pnl = sum(t.pnl_usd for t in week_trades)
        wins = len([t for t in week_trades if t.pnl_usd > 0])
        win_rate = wins / len(week_trades) * 100
        
        title = f"주간결산 - {week_start.strftime('%Y-%m-%d')} ~ {(week_end - timedelta(days=1)).strftime('%Y-%m-%d')}"
        html = self._get_html_header(title)
        
        html += f"<h1>📈 {title}</h1>"
        
        # 요약
        html += '<div class="summary">'
        html += f'''
        <div class="card">
            <h3>총 거래</h3>
            <div class="value">{len(week_trades)}건</div>
        </div>
        <div class="card">
            <h3>승률</h3>
            <div class="value">{win_rate:.1f}%</div>
        </div>
        <div class="card">
            <h3>주간 손익</h3>
            <div class="value {'profit' if total_pnl >= 0 else 'loss'}">${total_pnl:+,.2f}</div>
        </div>
        '''
        html += '</div>'
        
        # 심볼별 성과
        html += '<h2>심볼별 성과</h2>'
        html += '<div class="chart">'
        
        for symbol, stats in sorted(symbol_stats.items(), key=lambda x: x[1]['pnl'], reverse=True):
            wr = stats['wins'] / stats['trades'] * 100 if stats['trades'] > 0 else 0
            bar_class = 'bar-profit' if stats['pnl'] >= 0 else 'bar-loss'
            width = min(abs(stats['pnl']) / max(abs(total_pnl), 1) * 100, 100)
            
            html += f'''
            <div class="bar {bar_class}" style="width: {max(width, 30)}%">
                <strong>{symbol}</strong>&nbsp;&nbsp;
                {stats['trades']}건 | 승률 {wr:.0f}% | 
                <span class="{'profit' if stats['pnl'] >= 0 else 'loss'}">${stats['pnl']:+,.2f}</span>
            </div>
            '''
        
        html += '</div>'
        
        # 비중 조정 제안
        html += '<h2>💡 비중 조정 제안</h2>'
        html += '<div class="card">'
        
        best_symbol = max(symbol_stats.items(), key=lambda x: x[1]['pnl'])
        worst_symbol = min(symbol_stats.items(), key=lambda x: x[1]['pnl'])
        
        if best_symbol[1]['pnl'] > 0:
            html += f'<p>✅ <strong>{best_symbol[0]}</strong> 비중 증가 권장 (주간 수익: ${best_symbol[1]["pnl"]:+,.2f})</p>'
        if worst_symbol[1]['pnl'] < 0:
            html += f'<p>⚠️ <strong>{worst_symbol[0]}</strong> 비중 감소 또는 일시 중단 고려 (주간 손실: ${worst_symbol[1]["pnl"]:+,.2f})</p>'
        
        html += '</div>'
        html += self._get_html_footer()
        
        # 저장
        filename = f"weekly_{week_start.strftime('%Y%m%d')}.html"
        filepath = os.path.join(self.output_dir, filename)
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(html)
        
        return filepath
    
    def generate_monthly_report(self, year: int, month: int) -> str:
        """월간 결산"""
        month_trades = [t for t in self.trades 
                        if t.timestamp.year == year and t.timestamp.month == month]
        
        if not month_trades:
            return ""
        
        # 통계
        total_pnl = sum(t.pnl_usd for t in month_trades)
        wins = len([t for t in month_trades if t.pnl_usd > 0])
        win_rate = wins / len(month_trades) * 100
        
        # 일별 손익
        daily_pnl = {}
        for t in month_trades:
            day = t.timestamp.date()
            if day not in daily_pnl:
                daily_pnl[day] = 0
            daily_pnl[day] += t.pnl_usd
        
        # 심볼별
        symbol_stats = {}
        for t in month_trades:
            if t.symbol not in symbol_stats:
                symbol_stats[t.symbol] = {'trades': 0, 'wins': 0, 'pnl': 0}
            symbol_stats[t.symbol]['trades'] += 1
            symbol_stats[t.symbol]['pnl'] += t.pnl_usd
            if t.pnl_usd > 0:
                symbol_stats[t.symbol]['wins'] += 1
        
        title = f"월간결산 - {year}년 {month}월"
        html = self._get_html_header(title)
        
        html += f"<h1>📊 {title}</h1>"
        
        # 요약
        html += '<div class="summary">'
        html += f'''
        <div class="card">
            <h3>총 거래</h3>
            <div class="value">{len(month_trades)}건</div>
        </div>
        <div class="card">
            <h3>승률</h3>
            <div class="value">{win_rate:.1f}%</div>
        </div>
        <div class="card">
            <h3>월간 손익</h3>
            <div class="value {'profit' if total_pnl >= 0 else 'loss'}">${total_pnl:+,.2f}</div>
        </div>
        <div class="card">
            <h3>거래일</h3>
            <div class="value">{len(daily_pnl)}일</div>
        </div>
        '''
        html += '</div>'
        
        # 심볼별 비중 추천
        html += '<h2>📈 다음 달 비중 추천</h2>'
        html += '<table>'
        html += '<tr><th>심볼</th><th>거래수</th><th>승률</th><th>손익</th><th>추천 비중</th></tr>'
        
        # 승률 기반 비중 계산
        total_positive_pnl = sum(s['pnl'] for s in symbol_stats.values() if s['pnl'] > 0) or 1
        
        for symbol, stats in sorted(symbol_stats.items(), key=lambda x: x[1]['pnl'], reverse=True):
            wr = stats['wins'] / stats['trades'] * 100 if stats['trades'] > 0 else 0
            
            # 비중 계산 (수익 비례 + 승률 보정)
            if stats['pnl'] > 0:
                weight = (stats['pnl'] / total_positive_pnl) * 100
                weight = weight * (wr / 100)  # 승률 보정
            else:
                weight = 10  # 최소 비중
            
            weight = max(10, min(50, weight))  # 10-50% 범위
            
            pnl_class = 'profit' if stats['pnl'] >= 0 else 'loss'
            
            html += f'''
            <tr>
                <td><strong>{symbol}</strong></td>
                <td>{stats['trades']}건</td>
                <td>{wr:.1f}%</td>
                <td class="{pnl_class}">${stats['pnl']:+,.2f}</td>
                <td><strong>{weight:.0f}%</strong></td>
            </tr>
            '''
        
        html += '</table>'
        html += self._get_html_footer()
        
        # 저장
        filename = f"monthly_{year}{month:02d}.html"
        filepath = os.path.join(self.output_dir, filename)
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(html)
        
        return filepath


def test():
    """테스트"""
    journal = TradeJournal("test_reports")
    
    # 샘플 거래 추가
    from datetime import datetime
    
    trades = [
        TradeRecord(datetime(2026, 2, 7, 10, 30), "NAS100", "long", 21500, 21600, 1.5, 150.0, 1.5, "europe", "bb", 2, 3),
        TradeRecord(datetime(2026, 2, 7, 14, 0), "XAUUSD", "short", 2750, 2740, 0.5, 500.0, 5.0, "us", "ma120", 1, 2),
        TradeRecord(datetime(2026, 2, 7, 16, 30), "BTCUSD", "long", 68000, 67500, 0.1, -50.0, -0.5, "us", "sl", 3, 3),
    ]
    
    for t in trades:
        journal.add_trade(t)
    
    # 리포트 생성
    daily = journal.generate_daily_report(datetime(2026, 2, 7))
    print(f"일간 리포트: {daily}")


if __name__ == "__main__":
    test()
