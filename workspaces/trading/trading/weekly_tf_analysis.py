"""
주간 TF 조합 분석 스크립트
매주 실행하여 흑자 TF 조합을 찾고 SYMBOL_TF_OVERRIDE 업데이트
"""
import sys
import json
from datetime import datetime
from backtest_ktr_v13 import BacktesterV13, TF_COMBINATIONS
import MetaTrader5 as mt5


def analyze_all_tf_combinations(symbol: str, days: int = 90) -> dict:
    """모든 TF 조합 테스트 후 성과 분석"""
    
    # 전체 TF 조합으로 백테스트 (use_all_tf=True)
    bt = BacktesterV13(debug=False)
    result = bt.run(symbol, days, use_all_tf=True)
    
    if not result:
        return {}
    
    return result.get('tf_stats', {})


def find_profitable_tfs(tf_stats: dict, min_trades: int = 3, min_wr: float = 50.0, min_pf: float = 1.0) -> list:
    """흑자 TF 조합 필터링
    
    조건:
    - PnL > 0
    - 거래 >= min_trades (기본 3)
    - 승률 >= min_wr% (기본 50)
    - PF >= min_pf (기본 1.0)
    """
    profitable = []
    
    for tf_key, stats in tf_stats.items():
        if stats['trades'] < min_trades:
            continue
        if stats['pnl'] <= 0:
            continue
        if stats['wr'] < min_wr:
            continue
        if stats['pf'] < min_pf:
            continue
        
        profitable.append({
            'tf': tf_key,
            'trades': stats['trades'],
            'wr': stats['wr'],
            'pnl': stats['pnl'],
            'pf': stats['pf']
        })
    
    # PnL 순 정렬
    profitable.sort(key=lambda x: x['pnl'], reverse=True)
    
    return profitable


def generate_override_code(results: dict) -> str:
    """SYMBOL_TF_OVERRIDE 코드 생성"""
    
    lines = ["# 심볼별 TF 오버라이드 (흑자 조합만 - {} 기준)".format(
        datetime.now().strftime("%Y-%m-%d")
    )]
    lines.append("# 매주 백테스트로 업데이트")
    lines.append("SYMBOL_TF_OVERRIDE = {")
    
    for symbol, tfs in results.items():
        if not tfs:
            lines.append(f"    # '{symbol}': [],  # 흑자 없음")
            continue
        
        tf_list = ", ".join([f"('{t['tf'].split('+')[0]}', '{t['tf'].split('+')[1]}')" for t in tfs[:3]])  # 상위 3개만
        lines.append(f"    '{symbol}': [{tf_list}],")
    
    lines.append("}")
    
    return "\n".join(lines)


def run_weekly_analysis():
    """주간 분석 실행"""
    
    if not mt5.initialize():
        print("MT5 초기화 실패")
        return
    
    symbols = ["NAS100", "XAUUSD", "BTCUSD", "USOUSD", "EURUSD"]
    days = 90  # 최근 90일 기준 (백테스트와 동일)
    
    print("="*60)
    print(f"주간 TF 조합 분석 ({datetime.now().strftime('%Y-%m-%d')})")
    print(f"기간: 최근 {days}일")
    print("="*60)
    
    all_results = {}
    
    for symbol in symbols:
        print(f"\n[{symbol}] 분석 중...")
        mt5.symbol_select(symbol, True)
        
        tf_stats = analyze_all_tf_combinations(symbol, days)
        profitable = find_profitable_tfs(tf_stats, min_trades=3, min_wr=50.0, min_pf=1.0)
        
        all_results[symbol] = profitable
        
        if profitable:
            print(f"  흑자 TF 조합 {len(profitable)}개:")
            for tf in profitable[:5]:  # 상위 5개만 출력
                print(f"    {tf['tf']}: {tf['trades']}거래 | 승률 {tf['wr']:.0f}% | ${tf['pnl']:+.0f}")
        else:
            print("  흑자 TF 조합 없음")
    
    # 코드 생성
    print("\n" + "="*60)
    print("업데이트용 코드:")
    print("="*60)
    print(generate_override_code(all_results))
    
    # JSON 저장
    output = {
        'date': datetime.now().isoformat(),
        'days': days,
        'results': all_results
    }
    
    # 날짜별 로그 저장
    filename = f"weekly_tf_analysis_{datetime.now().strftime('%Y-%m-%d')}.json"
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    
    print(f"\n결과 저장: {filename}")
    
    # 백테스트/라이브용 최신 파일 저장 (자동 참조용)
    latest_file = "tf_override.json"
    override_data = {}
    for symbol, tfs in all_results.items():
        if tfs:
            override_data[symbol] = [[t['tf'].split('+')[0], t['tf'].split('+')[1]] for t in tfs[:3]]
    
    with open(latest_file, 'w', encoding='utf-8') as f:
        json.dump({
            'updated': datetime.now().isoformat(),
            'override': override_data
        }, f, ensure_ascii=False, indent=2)
    
    print(f"최신 오버라이드 저장: {latest_file}")
    
    mt5.shutdown()


if __name__ == "__main__":
    run_weekly_analysis()
