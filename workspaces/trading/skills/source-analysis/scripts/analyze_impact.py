#!/usr/bin/env python3
"""
소스 코드 영향도 분석 스크립트
수정할 패턴과 연관된 모든 코드를 찾아 보고
"""

import re
import sys
from pathlib import Path
from typing import List, Tuple

# 기본 분석 대상 파일
DEFAULT_FILES = [
    "/Volumes/trading/live_trader_v4.py",
    "/Volumes/trading/src/strategies/ktr_strategy.py",
    "/Volumes/trading/src/strategies/wm_strategy.py",
]

# 연관 패턴 매핑 (한 패턴 수정 시 함께 확인해야 할 패턴)
RELATED_PATTERNS = {
    "close_position": ["_close_single_position", "_close_levels_except_l6"],
    "trailing_sl": ["current_price", "direction", "long", "short"],
    "tp_": ["close_position", "_close_single_position"],
    "direction == \"long\"": ["direction == \"short\""],
    "direction == \"short\"": ["direction == \"long\""],
    "_L1": ["_L2", "_L3", "_L4", "_L5", "_L6"],
    ">=": ["<=", ">", "<"],
    "<=": [">=", ">", "<"],
}


def search_pattern(filepath: str, pattern: str) -> List[Tuple[int, str]]:
    """파일에서 패턴 검색"""
    results = []
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            for i, line in enumerate(f, 1):
                if re.search(pattern, line):
                    results.append((i, line.rstrip()))
    except FileNotFoundError:
        print(f"[WARN] 파일 없음: {filepath}")
    return results


def analyze_impact(pattern: str, files: List[str]) -> dict:
    """영향도 분석"""
    results = {
        "pattern": pattern,
        "related_patterns": RELATED_PATTERNS.get(pattern, []),
        "findings": {}
    }
    
    # 메인 패턴 검색
    for filepath in files:
        matches = search_pattern(filepath, pattern)
        if matches:
            results["findings"][filepath] = {
                "main": matches,
                "related": {}
            }
    
    # 연관 패턴 검색
    for related in results["related_patterns"]:
        for filepath in files:
            matches = search_pattern(filepath, related)
            if matches and filepath in results["findings"]:
                results["findings"][filepath]["related"][related] = matches
    
    return results


def print_report(results: dict):
    """분석 결과 출력"""
    print("=" * 70)
    print(f"## 영향도 분석 결과")
    print("=" * 70)
    print()
    print(f"### 검색 패턴: `{results['pattern']}`")
    print()
    
    if results["related_patterns"]:
        print(f"### 연관 패턴 (함께 확인 필요)")
        for p in results["related_patterns"]:
            print(f"  - `{p}`")
        print()
    
    for filepath, data in results["findings"].items():
        filename = Path(filepath).name
        print(f"### {filename}")
        print()
        
        # 메인 패턴 결과
        print(f"**메인 패턴 (`{results['pattern']}`):**")
        print("| 라인 | 코드 |")
        print("|------|------|")
        for line_no, code in data["main"][:20]:  # 최대 20개
            code_short = code[:60] + "..." if len(code) > 60 else code
            code_escaped = code_short.replace("|", "\\|")
            print(f"| {line_no} | `{code_escaped}` |")
        print()
        
        # 연관 패턴 결과
        for related_pattern, matches in data["related"].items():
            if matches:
                print(f"**연관 패턴 (`{related_pattern}`):**")
                print("| 라인 | 코드 |")
                print("|------|------|")
                for line_no, code in matches[:10]:  # 최대 10개
                    code_short = code[:60] + "..." if len(code) > 60 else code
                    code_escaped = code_short.replace("|", "\\|")
                    print(f"| {line_no} | `{code_escaped}` |")
                print()
    
    print("=" * 70)
    print("### 확인 체크리스트")
    print("- [ ] Long 수정 시 Short도 확인?")
    print("- [ ] L1 수정 시 L2~L6도 확인?")
    print("- [ ] 비교 연산자 방향 확인? (>=, <=)")
    print("- [ ] 청산 방식 확인? (전체/개별)")
    print("=" * 70)


def main():
    if len(sys.argv) < 2:
        print("Usage: python analyze_impact.py <pattern> [files...]")
        print()
        print("Examples:")
        print("  python analyze_impact.py 'close_position'")
        print("  python analyze_impact.py 'trailing_sl' /Volumes/trading/live_trader_v4.py")
        sys.exit(1)
    
    pattern = sys.argv[1]
    files = sys.argv[2:] if len(sys.argv) > 2 else DEFAULT_FILES
    
    results = analyze_impact(pattern, files)
    print_report(results)


if __name__ == "__main__":
    main()
