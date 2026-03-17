"""
매매일지 HTML 생성
Usage:
    python generate_journal.py [YYYY-MM-DD]
"""
import os
import json
from datetime import datetime, timedelta
import sys


def load_trades(date_str: str):
    """거래 로드"""
    filepath = f"trades/{date_str}.json"
    if os.path.exists(filepath):
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    return []


def generate_journal_html(date_str: str) -> str:
    """매매일지 HTML 생성"""
    trades = load_trades(date_str)
    
    # 집계
    closed_trades = [t for t in trades if t.get('status') == 'closed']
    open_trades = [t for t in trades if t.get('status') == 'open']
    
    total_trades = len(closed_trades)
    wins = len([t for t in closed_trades if (t.get('pnl') or 0) > 0])
    total_pnl = sum(t.get('pnl') or 0 for t in closed_trades)
    win_rate = (wins / total_trades * 100) if total_trades > 0 else 0
    
    # HTML 생성
    html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>매매일지 - {date_str}</title>
    <style>
        body {{
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            margin: 20px;
            background: #f5f5f5;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            background: white;
            padding: 20px;
            border-radius: 10px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }}
        h1 {{
            color: #333;
            border-bottom: 2px solid #007bff;
            padding-bottom: 10px;
        }}
        .summary {{
            display: flex;
            gap: 20px;
            margin: 20px 0;
        }}
        .summary-card {{
            flex: 1;
            padding: 15px;
            border-radius: 8px;
            text-align: center;
        }}
        .summary-card.trades {{ background: #e3f2fd; }}
        .summary-card.winrate {{ background: #e8f5e9; }}
        .summary-card.pnl {{ background: #fff3e0; }}
        .summary-card h3 {{ margin: 0; color: #666; font-size: 14px; }}
        .summary-card .value {{ font-size: 28px; font-weight: bold; margin-top: 5px; }}
        .pnl-positive {{ color: #4caf50; }}
        .pnl-negative {{ color: #f44336; }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin-top: 20px;
        }}
        th, td {{
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid #ddd;
        }}
        th {{
            background: #f8f9fa;
            font-weight: 600;
        }}
        tr:hover {{
            background: #f5f5f5;
        }}
        .long {{ color: #4caf50; font-weight: bold; }}
        .short {{ color: #f44336; font-weight: bold; }}
        .strategy-badge {{
            display: inline-block;
            padding: 3px 8px;
            border-radius: 4px;
            font-size: 12px;
            font-weight: bold;
        }}
        .strategy-KTR {{ background: #e3f2fd; color: #1976d2; }}
        .strategy-WM_Pattern {{ background: #f3e5f5; color: #7b1fa2; }}
        .notes {{
            margin-top: 30px;
            padding: 20px;
            background: #fffde7;
            border-radius: 8px;
        }}
        .notes h3 {{ margin-top: 0; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>📊 매매일지 - {date_str}</h1>
        
        <div class="summary">
            <div class="summary-card trades">
                <h3>총 거래</h3>
                <div class="value">{total_trades}건</div>
            </div>
            <div class="summary-card winrate">
                <h3>승률</h3>
                <div class="value">{win_rate:.1f}%</div>
            </div>
            <div class="summary-card pnl">
                <h3>손익</h3>
                <div class="value {'pnl-positive' if total_pnl >= 0 else 'pnl-negative'}">${total_pnl:.0f}</div>
            </div>
        </div>
        
        <h2>📝 거래 내역</h2>
        <table>
            <thead>
                <tr>
                    <th>#</th>
                    <th>심볼</th>
                    <th>방향</th>
                    <th>전략</th>
                    <th>진입 시간</th>
                    <th>진입가</th>
                    <th>청산 시간</th>
                    <th>청산가</th>
                    <th>청산 사유</th>
                    <th>손익</th>
                </tr>
            </thead>
            <tbody>
"""
    
    for i, trade in enumerate(trades, 1):
        direction_class = 'long' if trade.get('direction') == 'long' else 'short'
        direction_text = 'LONG' if trade.get('direction') == 'long' else 'SHORT'
        strategy = trade.get('strategy', 'unknown')
        pnl = trade.get('pnl') or 0
        pnl_class = 'pnl-positive' if pnl >= 0 else 'pnl-negative'
        
        entry_time = trade.get('entry_time', '')[:16].replace('T', ' ')
        exit_time = (trade.get('exit_time') or '')[:16].replace('T', ' ')
        
        html += f"""
                <tr>
                    <td>{i}</td>
                    <td><strong>{trade.get('symbol', '')}</strong></td>
                    <td class="{direction_class}">{direction_text}</td>
                    <td><span class="strategy-badge strategy-{strategy}">{strategy}</span></td>
                    <td>{entry_time}</td>
                    <td>{trade.get('entry_price', 0):.2f}</td>
                    <td>{exit_time}</td>
                    <td>{trade.get('exit_price', 0):.2f if trade.get('exit_price') else '-'}</td>
                    <td>{trade.get('exit_reason', '-')}</td>
                    <td class="{pnl_class}"><strong>${pnl:.0f}</strong></td>
                </tr>
"""
    
    html += """
            </tbody>
        </table>
        
        <div class="notes">
            <h3>💡 메모 / 교훈</h3>
            <ul>
                <li>오늘의 거래에서 배운 점:</li>
                <li>개선이 필요한 부분:</li>
                <li>내일 주의할 점:</li>
            </ul>
        </div>
    </div>
</body>
</html>
"""
    
    return html


def main():
    if len(sys.argv) > 1:
        date_str = sys.argv[1]
    else:
        date_str = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    
    html = generate_journal_html(date_str)
    
    # 저장
    os.makedirs("reports", exist_ok=True)
    filepath = f"reports/journal_{date_str}.html"
    
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(html)
    
    print(f"매매일지 생성: {filepath}")


if __name__ == "__main__":
    main()
