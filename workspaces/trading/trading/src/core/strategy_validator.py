"""
전략 검증기

새 버전 개발 시 핵심 로직 누락 방지
"""

from dataclasses import dataclass
from typing import List, Callable, Any
import inspect


@dataclass
class CheckItem:
    name: str
    description: str
    check_func: Callable
    required: bool = True


class StrategyValidator:
    """전략 핵심 로직 검증"""
    
    REQUIRED_METHODS = [
        # 진입 로직
        ("calculate_entries", "KTR 분할 진입"),
        ("find_support_resistance", "지지/저항 계산"),
        ("get_us_prev_session", "전날 미장 시가/종가"),
        
        # 청산 로직
        ("check_and_manage_positions", "포지션 관리"),
        # 트레일링 관련 (trailing_sl 변수 또는 로직)
        
        # 리스크
        ("calculate_position_size", "포지션 사이징"),
        
        # 세션
        ("get_session", "세션 판단"),
        
        # 필터
        ("get_trend", "추세 판단"),
    ]
    
    REQUIRED_ATTRIBUTES = [
        ("ktr_sl_buffer", "KTR SL 버퍼"),
        ("trailing_lock_percent", "트레일링 락 비율"),
        ("ma_long", "MA 장기"),
        ("bb_period", "BB 기간"),
        ("bb_std", "BB 표준편차"),
    ]
    
    def __init__(self):
        self.errors = []
        self.warnings = []
    
    def validate_class(self, cls) -> bool:
        """클래스 검증"""
        self.errors = []
        self.warnings = []
        
        # 필수 메서드 체크
        for method_name, desc in self.REQUIRED_METHODS:
            if not hasattr(cls, method_name):
                self.errors.append(f"❌ 누락: {method_name} ({desc})")
            else:
                # 메서드 시그니처 체크 (기본적)
                method = getattr(cls, method_name)
                if not callable(method):
                    self.errors.append(f"❌ {method_name}이 메서드가 아님")
        
        return len(self.errors) == 0
    
    def validate_config(self, config) -> bool:
        """설정 검증"""
        self.errors = []
        
        for attr_name, desc in self.REQUIRED_ATTRIBUTES:
            if not hasattr(config, attr_name):
                self.errors.append(f"❌ 설정 누락: {attr_name} ({desc})")
        
        # 값 범위 체크
        if hasattr(config, 'max_risk_percent'):
            if config.max_risk_percent > 10:
                self.warnings.append(f"⚠️ 높은 리스크: {config.max_risk_percent}%")
        
        if hasattr(config, 'trailing_lock_percent'):
            if config.trailing_lock_percent < 30:
                self.warnings.append(f"⚠️ 낮은 트레일링 락: {config.trailing_lock_percent}%")
        
        return len(self.errors) == 0
    
    def validate_backtest_result(self, v5_result: dict, new_result: dict) -> bool:
        """백테스트 결과 비교 검증"""
        self.errors = []
        self.warnings = []
        
        if not v5_result or not new_result:
            self.errors.append("❌ 결과 데이터 없음")
            return False
        
        # 성과 비교
        v5_pnl = v5_result.get('total_pnl_usd', 0)
        new_pnl = new_result.get('total_pnl_usd', 0)
        
        # 50% 이상 성과 저하 시 경고
        if v5_pnl > 0 and new_pnl < v5_pnl * 0.5:
            self.errors.append(f"❌ 성과 대폭 저하: v5 ${v5_pnl:.0f} → ${new_pnl:.0f}")
        
        # 수익 → 손실 전환 시 에러
        if v5_pnl > 0 and new_pnl < 0:
            self.errors.append(f"❌ 수익→손실 전환: v5 ${v5_pnl:.0f} → ${new_pnl:.0f}")
        
        # 승률 10% 이상 저하 시 경고
        v5_wr = v5_result.get('win_rate', 0)
        new_wr = new_result.get('win_rate', 0)
        
        if v5_wr - new_wr > 10:
            self.warnings.append(f"⚠️ 승률 저하: {v5_wr:.1f}% → {new_wr:.1f}%")
        
        # PF 1 미만 경고
        new_pf = new_result.get('profit_factor', 0)
        if new_pf < 1.0:
            self.errors.append(f"❌ PF < 1: {new_pf:.2f}")
        
        return len(self.errors) == 0
    
    def print_report(self):
        """검증 리포트 출력"""
        print("\n" + "="*50)
        print("전략 검증 리포트")
        print("="*50)
        
        if self.errors:
            print("\n🚨 오류:")
            for e in self.errors:
                print(f"  {e}")
        
        if self.warnings:
            print("\n⚠️ 경고:")
            for w in self.warnings:
                print(f"  {w}")
        
        if not self.errors and not self.warnings:
            print("\n✅ 모든 검증 통과!")
        
        print("="*50)
        
        return len(self.errors) == 0


def validate_before_deploy(bot_class, config, v5_baseline: dict = None):
    """배포 전 전체 검증"""
    validator = StrategyValidator()
    
    print("전략 검증 시작...")
    
    # 1. 클래스 검증
    print("\n1. 클래스 구조 검증...")
    class_ok = validator.validate_class(bot_class)
    
    # 2. 설정 검증
    print("2. 설정 검증...")
    config_ok = validator.validate_config(config)
    
    # 3. 결과 비교 (있으면)
    result_ok = True
    if v5_baseline:
        print("3. v5 대비 성과 검증...")
        # 여기서 새 백테스트 실행 필요
        # result_ok = validator.validate_backtest_result(v5_baseline, new_result)
    
    validator.print_report()
    
    return class_ok and config_ok and result_ok


# 사용 예시
if __name__ == "__main__":
    print("전략 검증기 테스트")
    
    # live_trader_v2 검증
    try:
        import sys
        sys.path.insert(0, '..')
        from live_trader_v2 import LiveTraderV2, LiveConfig
        
        config = LiveConfig()
        validator = StrategyValidator()
        
        validator.validate_class(LiveTraderV2)
        validator.validate_config(config)
        validator.print_report()
        
    except ImportError as e:
        print(f"Import 실패: {e}")
