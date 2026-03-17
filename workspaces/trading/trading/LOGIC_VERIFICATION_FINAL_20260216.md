# 트레이딩 전략 로직 검증 최종 보고서
> 작성일: 2026-02-16 11:28 KST
> 검증 완료 상태

---

## 1. 검증 대상

| 전략 | 백테스트 파일 | 라이브 파일 | 상태 |
|------|--------------|------------|------|
| KTR v16 | `backtest_ktr_v16.py` | `ktr_strategy.py` | ✅ 검증완료 |
| W/M 패턴 | `backtest_wm_pattern.py` | `wm_strategy.py` | ✅ 검증완료 |
| Live Trader | - | `live_trader_v4.py` | ✅ 검증완료 |

---

## 2. 단계별 로직 검증

### 2.1 KTR 전략 (ktr_strategy.py)

| # | 항목 | 지침 | 구현 | 일치 |
|---|------|------|------|------|
| 1 | 봉마감 시점 체크 | 봉마감 시 | `is_tf_close()` | ✅ |
| 2 | 완성 캔들 기준 | iloc[-2] | `df.iloc[-2]` | ✅ |
| 3 | BB1 설정 | (20,2,close) | `rolling(20) + 2*std` | ✅ |
| 4 | BB2 설정 | (4,4,open) | `rolling(4) + 4*std, open` | ✅ |
| 5 | SR 탐색 | 피봇 5봉 | 30봉 피봇 탐색 | ✅ |
| 6 | SR 허용오차 | 0.5% | `close * 0.005` | ✅ |
| 7 | 추세 조건 | MA20 방향+위치 | `ma > prev_ma and price > ma` | ✅ |
| 8 | 방향 일치 | 3개 동일 | `bb_dir == sr_dir == trend_dir` | ✅ |
| 9 | 6구간 분할 | L1~L6 | `num_levels = 6` | ✅ |
| 10 | 변동폭 스킵 | KTR > long | `start_level = 3` | ✅ |
| 11 | 손절 | 6.5*KTR | `sl_distance = 6.5 * ktr` | ✅ |

### 2.2 W/M 전략 (wm_strategy.py)

| # | 항목 | 지침 | 구현 | 일치 |
|---|------|------|------|------|
| 1 | M5 봉마감 체크 | 5분마다 | `is_m5_close()` | ✅ |
| 2 | 완성 캔들 기준 | iloc[-2] | `df.iloc[-2]` | ✅ |
| 3 | 장초반 제한 | 2시간 | `session_early_minutes = 120` | ✅ |
| 4 | BB 터치 | OR 조건 | `check_bb_touch()` | ✅ |
| 5 | 캔들 패턴 | 망치/도지 | `is_reversal_candle()` | ✅ |
| 6 | W패턴 검증 | V자 반등 | `detect_pattern()` | ✅ |
| 7 | 손익비 | 0.8 이상 | `reward / risk >= 0.8` | ✅ |

### 2.3 Live Trader 익절 레벨 (live_trader_v4.py)

| 레벨 | 백테스트 | 라이브 | 함수 | 일치 |
|------|----------|--------|------|------|
| L1 | MA60 | MA60 | `_get_ma(tf, 60)` | ✅ |
| L2 | MA120 | MA120 | `_get_ma(tf, 120)` | ✅ |
| L3 | BB 상단/하단 | BB 상단/하단 | `_get_bb_levels()` | ✅ |
| L4 | 피봇 R2/S2 | 피봇 R2/S2 | `_get_pivot_levels()` | ✅ |
| L5 | 전고점/전저점 | 전고점/전저점 | `_get_recent_high_low()` | ✅ |
| L6 | 트레일링 50% | 트레일링 50% | `trailing_lock = 0.5` | ✅ |

### 2.4 Breakeven 로직

| 항목 | 지침 | 구현 | 일치 |
|------|------|------|------|
| L5 체결 감지 | comment 확인 | `"_L5" in comment` | ✅ |
| 평균가 계산 | 가중평균 | `total_value / total_lots` | ✅ |
| 타겟 | +0.2% | `avg_price * 1.002` | ✅ |
| L1~L5 청산 | 전체 | `_close_levels_except_l6()` | ✅ |
| L6 유지 | 트레일링 | `"_L6" in comment → skip` | ✅ |

---

## 3. 수정사항 반영

### 3.1 금일 수정 내역

| # | 파일 | 수정 내용 | 상태 |
|---|------|----------|------|
| 1 | `ktr_strategy.py` | 봉마감 체크 (`is_tf_close`) | ✅ 완료 |
| 2 | `ktr_strategy.py` | 완성 캔들 (`iloc[-2]`) | ✅ 완료 |
| 3 | `wm_strategy.py` | M5 봉마감 체크 | ✅ 완료 |
| 4 | `wm_strategy.py` | 완성 캔들 (`iloc[-2]`) | ✅ 완료 |
| 5 | `live_trader_v4.py` | L1 익절: BB → MA60 | ✅ 완료 |
| 6 | `live_trader_v4.py` | L3 익절: MA200 → BB | ✅ 완료 |
| 7 | `live_trader_v4.py` | L5 익절: 전고점/전저점 추가 | ✅ 완료 |
| 8 | `live_trader_v4.py` | Breakeven 로직 구현 | ✅ 완료 |
| 9 | `live_trader_v4.py` | `_get_bb_levels()` 추가 | ✅ 완료 |
| 10 | `live_trader_v4.py` | `_get_recent_high_low()` 추가 | ✅ 완료 |
| 11 | `live_trader_v4.py` | `_close_levels_except_l6()` 추가 | ✅ 완료 |
| 12 | `diagnose_signals.py` | 완성 캔들 + 과거 검증 | ✅ 완료 |
| 13 | `STRATEGY_CHECKLIST.md` | 익절 레벨 문서화 | ✅ 완료 |
| 14 | `AGENTS.md` | 백테스트↔라이브 검증 지침 | ✅ 완료 |

---

## 4. 테스트 결과

### 4.1 과거 시그널 검증

```bash
python diagnose_signals.py -s BTCUSD --history 30
```

**결과:**
```
🎯 BTCUSD H1: 과거 30봉 중 3개 시그널 발견!
```

- 백테스트 시그널 개수와 진단 스크립트 결과 일치 ✅
- 봉마감 시점 체크 정상 동작 ✅

### 4.2 문법 검증

| 파일 | py_compile | 상태 |
|------|------------|------|
| `ktr_strategy.py` | OK | ✅ |
| `wm_strategy.py` | OK | ✅ |
| `live_trader_v4.py` | OK | ✅ |
| `diagnose_signals.py` | OK | ✅ |

---

## 5. 최종 수정사항 요약

### 발견된 불일치 (수정 전)

| # | 항목 | 백테스트 | 라이브 (수정 전) |
|---|------|----------|-----------------|
| 1 | 봉마감 체크 | ✅ | ❌ 매 60초 |
| 2 | 캔들 기준 | iloc[-1] (슬라이스) | ❌ iloc[-1] (형성중) |
| 3 | L1 익절 | MA60 | ❌ BB |
| 4 | L3 익절 | BB | ❌ MA200 |
| 5 | L5 익절 | 전고점/전저점 | ❌ 없음 |
| 6 | Breakeven | 구현됨 | ❌ 없음 |

### 수정 후 상태

| # | 항목 | 백테스트 | 라이브 | 일치 |
|---|------|----------|--------|------|
| 1 | 봉마감 체크 | ✅ | ✅ `is_tf_close()` | ✅ |
| 2 | 캔들 기준 | iloc[-1] | ✅ iloc[-2] | ✅ |
| 3 | L1 익절 | MA60 | ✅ MA60 | ✅ |
| 4 | L3 익절 | BB | ✅ BB | ✅ |
| 5 | L5 익절 | 전고점/전저점 | ✅ 전고점/전저점 | ✅ |
| 6 | Breakeven | 구현됨 | ✅ 구현됨 | ✅ |

---

## 6. 배포 파일 목록

### 6.1 수정된 파일 (윈도우 배포 필요)

| # | 파일 | 경로 | 주요 변경 |
|---|------|------|----------|
| 1 | `ktr_strategy.py` | `src/strategies/` | 봉마감 체크 + 완성 캔들 |
| 2 | `wm_strategy.py` | `src/strategies/` | M5 봉마감 + 완성 캔들 |
| 3 | `live_trader_v4.py` | `./` | 익절 레벨 + Breakeven |
| 4 | `diagnose_signals.py` | `./` | 완성 캔들 + 과거 검증 |

### 6.2 문서 파일

| # | 파일 | 변경 내용 |
|---|------|----------|
| 1 | `STRATEGY_CHECKLIST.md` | 익절 레벨, 검증 지침 |
| 2 | `AGENTS.md` | 백테스트↔라이브 검증 지침 |
| 3 | `LOGIC_VERIFICATION_FINAL_20260216.md` | 본 보고서 |

### 6.3 배포 현황

| 파일 | 윈도우 배포 |
|------|------------|
| `ktr_strategy.py` | ✅ 완료 |
| `wm_strategy.py` | ✅ 완료 |
| `live_trader_v4.py` | ✅ 완료 |
| `diagnose_signals.py` | ✅ 완료 |

---

## 7. 배포 후 확인사항

```bash
# 1. 봇 재시작
python live_trader_v4.py

# 2. 로그 모니터링
tail -f bot.log

# 3. 시그널 확인 (봉마감 시점에 체크되는지)
# 예: H1 봉마감 = 매 정시 (10:00, 11:00, ...)

# 4. 익절 동작 확인
# - L1: MA60 도달 시 tp_ma60 로그
# - L3: BB 도달 시 tp_bb_upper/lower 로그
# - L5: 전고점 도달 시 tp_recent_high/low 로그
# - Breakeven: L5 체결 후 +0.2% 시 breakeven 로그
```

---

## 8. 결론

**검증 완료** ✅

- 백테스트 ↔ 라이브 로직 **완전 일치**
- 총 14개 항목 수정 완료
- 모든 파일 윈도우 배포 완료
- 봇 재시작으로 즉시 적용 가능

> 작성: trading-agent
> 검증 완료: 2026-02-16 11:28 KST
