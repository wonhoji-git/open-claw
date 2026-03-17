"""
일간/주간/월간 보고서 생성 및 텔레그램 전송
Usage:
    python send_report.py daily
    python send_report.py weekly
    python send_report.py monthly
"""
import os
import json
import requests
from datetime import datetime, timedelta
from typing import List, Dict
import sys


def load_config():
    """설정 로드"""
    config_path = "config.json"
    if os.path.exists(config_path):
        with open(config_path, 'r') as f:
            return json.load(f)
    return {}


def load_trades(date_str: str) -> List[Dict]:
    """특정 날짜 거래 로드"""
    filepath = f"trades/{date_str}.json"
    if os.path.exists(filepath):
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    return []


def load_trades_range(start_date: datetime, end_date: datetime) -> List[Dict]:
    """날짜 범위 거래 로드"""
    all_trades = []
    current = start_date
    while current <= end_date:
        date_str = current.strftime("%Y-%m-%d")
        trades = load_trades(date_str)
        all_trades.extend(trades)
        current += timedelta(days=1)
    return all_trades


def send_telegram(message: str, config: dict):
    """텔레그램 전송"""
    token = config.get('telegram_token', '')
    chat_id = config.get('telegram_chat_id', '')
    
    if not token or not chat_id:
        print("텔레그램 설정 없음")
        print(message)
        return
    
    try:
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        data = {
            "chat_id": chat_id,
            "text": message,
            "parse_mode": "HTML"
        }
        requests.post(url, data=data, timeout=10)
        print("텔레그램 전송 완료")
    except Exception as e:
        print(f"텔레그램 전송 실패: {e}")


def generate_daily_report(date: datetime = None):
    """일간 보고서"""
    if date is None:
        date = datetime.now() - timedelta(days=1)  # 전일
    
    date_str = date.strftime("%Y-%m-%d")
    trades = load_trades(date_str)
    
    if not trades:
        return f"📊 일간 리포트 ({date_str})\n거래 없음"
    
    # 집계
    closed_trades = [t for t in trades if t.get('status') == 'closed']
    total_trades = len(closed_trades)
    wins = len([t for t in closed_trades if (t.get('pnl') or 0) > 0])
    total_pnl = sum(t.get('pnl') or 0 for t in closed_trades)
    win_rate = (wins / total_trades * 100) if total_trades > 0 else 0
    
    # 전략별
    by_strategy = {}
    for t in closed_trades:
        strategy = t.get('strategy', 'unknown')
        if strategy not in by_strategy:
            by_strategy[strategy] = {'count': 0, 'pnl': 0}
        by_strategy[strategy]['count'] += 1
        by_strategy[strategy]['pnl'] += t.get('pnl') or 0
    
    # 심볼별
    by_symbol = {}
    for t in closed_trades:
        symbol = t.get('symbol', 'unknown')
        if symbol not in by_symbol:
            by_symbol[symbol] = {'count': 0, 'pnl': 0}
        by_symbol[symbol]['count'] += 1
        by_symbol[symbol]['pnl'] += t.get('pnl') or 0
    
    # 메시지 생성
    msg = f"""📊 <b>일간 리포트</b> ({date_str})
거래: {total_trades}건 | 승률: {win_rate:.1f}% | 손익: ${total_pnl:.0f}

<b>전략별:</b>"""
    
    for strategy, stats in by_strategy.items():
        msg += f"\n  • {strategy}: {stats['count']}건, ${stats['pnl']:.0f}"
    
    msg += "\n\n<b>심볼별:</b>"
    for symbol, stats in by_symbol.items():
        msg += f"\n  • {symbol}: {stats['count']}건, ${stats['pnl']:.0f}"
    
    return msg


def generate_weekly_report():
    """주간 보고서"""
    today = datetime.now()
    # 지난주 월요일~일요일
    days_since_monday = today.weekday()
    last_monday = today - timedelta(days=days_since_monday + 7)
    last_sunday = last_monday + timedelta(days=6)
    
    trades = load_trades_range(last_monday, last_sunday)
    
    if not trades:
        return f"📈 주간 리포트 ({last_monday.strftime('%m/%d')} ~ {last_sunday.strftime('%m/%d')})\n거래 없음"
    
    closed_trades = [t for t in trades if t.get('status') == 'closed']
    total_trades = len(closed_trades)
    wins = len([t for t in closed_trades if (t.get('pnl') or 0) > 0])
    total_pnl = sum(t.get('pnl') or 0 for t in closed_trades)
    win_rate = (wins / total_trades * 100) if total_trades > 0 else 0
    
    # 전략별
    by_strategy = {}
    for t in closed_trades:
        strategy = t.get('strategy', 'unknown')
        if strategy not in by_strategy:
            by_strategy[strategy] = {'count': 0, 'pnl': 0}
        by_strategy[strategy]['count'] += 1
        by_strategy[strategy]['pnl'] += t.get('pnl') or 0
    
    # 심볼별
    by_symbol = {}
    for t in closed_trades:
        symbol = t.get('symbol', 'unknown')
        if symbol not in by_symbol:
            by_symbol[symbol] = {'count': 0, 'pnl': 0}
        by_symbol[symbol]['count'] += 1
        by_symbol[symbol]['pnl'] += t.get('pnl') or 0
    
    msg = f"""📈 <b>주간 리포트</b> ({last_monday.strftime('%m/%d')} ~ {last_sunday.strftime('%m/%d')})
총 거래: {total_trades}건 | 승률: {win_rate:.1f}% | 손익: ${total_pnl:.0f}

<b>심볼별:</b>"""
    
    for symbol, stats in sorted(by_symbol.items(), key=lambda x: x[1]['pnl'], reverse=True):
        msg += f"\n  • {symbol}: ${stats['pnl']:.0f}"
    
    msg += "\n\n<b>전략별:</b>"
    for strategy, stats in sorted(by_strategy.items(), key=lambda x: x[1]['pnl'], reverse=True):
        msg += f"\n  • {strategy}: ${stats['pnl']:.0f} ({stats['count']}건)"
    
    return msg


def generate_monthly_report():
    """월간 보고서"""
    today = datetime.now()
    # 지난달 1일~말일
    first_of_this_month = today.replace(day=1)
    last_of_prev_month = first_of_this_month - timedelta(days=1)
    first_of_prev_month = last_of_prev_month.replace(day=1)
    
    trades = load_trades_range(first_of_prev_month, last_of_prev_month)
    
    month_str = first_of_prev_month.strftime("%Y년 %m월")
    
    if not trades:
        return f"🏆 월간 리포트 ({month_str})\n거래 없음"
    
    closed_trades = [t for t in trades if t.get('status') == 'closed']
    total_trades = len(closed_trades)
    wins = len([t for t in closed_trades if (t.get('pnl') or 0) > 0])
    total_pnl = sum(t.get('pnl') or 0 for t in closed_trades)
    win_rate = (wins / total_trades * 100) if total_trades > 0 else 0
    
    # 주차별
    weekly_pnl = {}
    for t in closed_trades:
        entry_time = t.get('entry_time', '')
        if entry_time:
            dt = datetime.fromisoformat(entry_time.replace('Z', '+00:00'))
            week_num = (dt.day - 1) // 7 + 1
            if week_num not in weekly_pnl:
                weekly_pnl[week_num] = 0
            weekly_pnl[week_num] += t.get('pnl') or 0
    
    # Best/Worst
    by_symbol = {}
    for t in closed_trades:
        symbol = t.get('symbol', 'unknown')
        if symbol not in by_symbol:
            by_symbol[symbol] = 0
        by_symbol[symbol] += t.get('pnl') or 0
    
    best_symbol = max(by_symbol.items(), key=lambda x: x[1]) if by_symbol else ('N/A', 0)
    worst_symbol = min(by_symbol.items(), key=lambda x: x[1]) if by_symbol else ('N/A', 0)
    
    msg = f"""🏆 <b>월간 리포트</b> ({month_str})
총 손익: ${total_pnl:.0f} | 승률: {win_rate:.1f}%

<b>주차별:</b>"""
    
    for week, pnl in sorted(weekly_pnl.items()):
        msg += f"\n  • {week}주: ${pnl:.0f}"
    
    msg += f"""

<b>Best:</b> {best_symbol[0]} (${best_symbol[1]:.0f})
<b>Worst:</b> {worst_symbol[0]} (${worst_symbol[1]:.0f})"""
    
    return msg


def main():
    if len(sys.argv) < 2:
        print("Usage: python send_report.py [daily|weekly|monthly]")
        return
    
    report_type = sys.argv[1].lower()
    config = load_config()
    
    if report_type == 'daily':
        msg = generate_daily_report()
    elif report_type == 'weekly':
        msg = generate_weekly_report()
    elif report_type == 'monthly':
        msg = generate_monthly_report()
    else:
        print(f"Unknown report type: {report_type}")
        return
    
    print(msg)
    send_telegram(msg, config)


if __name__ == "__main__":
    main()
