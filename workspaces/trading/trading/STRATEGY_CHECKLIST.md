# 김직선 KTR 전략 완전 체크리스트 v17

> ⚠️ **중요**: 이 문서의 모든 항목은 필수 로직입니다.
> 코드 수정 시 반드시 이 체크리스트를 확인하고, 명시적으로 제외하지 않은 항목은 모두 포함해야 합니다.

---

## 🆕 v17 김직선 캔들 분석 (2026-02-18)

### 버전 관리

| 버전 | 설명 | 옵션 |
|------|------|------|
| **v16** | 기본 KTR (더+지+추 + 캔+이+격+깨) | `use_kimjikson: false` |
| **v17** | 김직선 추가 (갭+깔끔+장대+꼬리+돌파) | `use_kimjikson: true` |

### 설정 파일: `ktr_config.json`
```json
{
  "version": "v17",
  "use_kimjikson": true,
  "kimjikson_min_score": 4
}
```

### 비활성화 (v16 복귀)
```json
{
  "version": "v16",
  "use_kimjikson": false
}
```
> 라이브 성과 안 좋을 시 위처럼 변경하면 즉시 v16 모드로 전환됩니다.

### v17 김직선 조건 (5개, 최대 +6점)

| 조건 | 점수 | 설명 |
|------|------|------|
| **갭** | +1 | 시가 > 전일종가 (롱) / 시가 < 전일종가 (숏) |
| **깔끔봉** | +1 | 시가=저가 양봉 (아래꼬리 5% 미만) = 마켓메이커 단독 |
| **장대봉** | +1 | 평균 변동성 1.5배 이상 = 달러 주머니 캔들 |
| **꼬리반전** | +1 | 50% 이상 되돌린 캔들 (망치형) |
| **매집돌파** | +2 | 횡보 5봉 후 2배 이상 장대봉 |

### 점수 체계 비교

| 점수 | v16 비중 | v17 비중 |
|------|----------|----------|
| 3점 | 100% | - |
| 4점 | 120% | 100% |
| 5점 | 140% | 120% |
| 6점 | 160% | 140% |
| 7점 | 180% | 160% |
| 8점 | - | 180% |
| 9점+ | - | 200% |

### v17 백테스트 결과 (90일)
```
총합: 202거래 | $+17,217

[NAS100]
  M15: 20거래 | 승률 95% | $+2690 | PF 9.72
  H4: 8거래 | 승률 100% | $+763 | PF 763.42
  H1: 23거래 | 승률 91% | $+520 | PF 1.27

[XAUUSD]
  M15: 4거래 | 승률 75% | $+3567 | PF 6.09
  H1: 16거래 | 승률 94% | $+2630 | PF 10.37
  H4: 9거래 | 승률 89% | $+501 | PF 2.41

[BTCUSD]
  M15: 86거래 | 승률 85% | $+6035 | PF 1.67
  H1: 24거래 | 승률 83% | $+806 | PF 1.47
  H4: 12거래 | 승률 92% | $-295 | PF 0.56
```

---

## 🚨 백테스트 ↔ 라이브 일치 검증 (필수! 2026-02-16)

**문제 사례:** 백테스트는 봉마감 완성 캔들 체크, 라이브는 형성중 캔들 체크 → 시그널 누락

### 라이브 반영 전 필수 검증

| # | 검증 항목 | 백테스트 파일 | 라이브 파일 |
|---|----------|--------------|------------|
| 1 | 봉마감 시점 체크 | `data_until = df[df.index <= bar_time]` | `is_tf_close()` |
| 2 | 캔들 기준 | `data_until.iloc[-1]` (완성) | `df.iloc[-2]` (완성) |
| 3 | BB 설정 | BB1(20,2,close), BB2(4,4,open) | 동일 |
| 4 | SR 탐색 | 피봇 5봉 기준 | 동일 |
| 5 | 추세 판단 | MA20 방향만 (가격위치 제외) | 동일 |
| 6 | 손절 | 6.5 * KTR | 동일 |
| 7 | 익절 L1 | MA60 | MA60 ✅ |
| 8 | 익절 L2 | MA120 | MA120 ✅ |
| 9 | 익절 L3 | BB 상단/하단 | BB 상단/하단 ✅ |
| 10 | 익절 L4 | 피봇 R2/S2 | 피봇 R2/S2 ✅ |
| 11 | 익절 L5 | 전고점/전저점 | 전고점/전저점 ✅ |
| 12 | 익절 L6 | 트레일링 50% | 트레일링 50% ✅ |

### 검증 방법
```bash
# 1. 백테스트 실행
python backtest_ktr_v16.py --symbol BTCUSD --tf H1

# 2. 진단 스크립트로 동일 기간 체크
python diagnose_signals.py -s BTCUSD --history 30

# 3. 시그널 개수/시점 일치 확인
# 불일치 시 → 라이브 반영 금지!
```

---

## 🚀 전략 분리 및 Live 현황

### 분리된 전략

| 전략 | 백테스트 파일 | 상태 | Live 적용 |
|------|--------------|------|----------|
| **김직선 v16** (단일TF, 6구간) | `backtest_ktr_v16.py` | ✅ 완료 | `live_trader_v4.py` ✅ |
| **W/M 패턴** (5분봉) | `backtest_wm_pattern.py` | ✅ 검증완료 | `live_trader_v4.py` ✅ |
| **박스 매매** (5분봉) | `backtest_box.py` | 📋 예정 | 추후 적용 |

### Live 파일 구조 (v4)
```
live_trader_v4.py (전략 플러그인 구조)
├── StrategyManager
│   ├── KTRStrategy ✅ ON (v16)
│   └── WMPatternStrategy ✅ ON
│
src/strategies/
├── base.py          # BaseStrategy, TradeSignal
├── ktr_strategy.py  # 김직선 전략 v16 ✅
├── wm_strategy.py   # W/M 패턴 전략
└── manager.py       # 전략 매니저
│
tf_override.json     # 심볼별 흑자 TF 설정 ✅
```

---

## v16 주요 변경 (2026-02-14)

### v13 → v16 변경사항
- **단일 TF**: 큰TF+작은TF 조합 → **단일 TF** (더+지+추 동시 충족)
- **시그널**: 7가지 중 4개 → **더+지+추 3개 모두 필수**
- **분할**: 3~5구간 → **6구간 고정** (변동폭 클 때 L3~L6만)
- **손절**: 5.5*KTR → **6.5*KTR**
- **익절**: 레벨별 분리 (MA60→MA120→BB→피봇→전고/저→트레일링)
- **약익절**: L5 체결 시 평균가+0.2% 도달 → L1~L5 전체 청산 (breakeven)
- **트레일링**: L6만 50% 락인
- **TF 설정**: `tf_override.json`에서 심볼별 TF 로드

### v16 백테스트 결과 (90일, M30 제외)
| 심볼 | 흑자 TF | 총 손익 |
|------|---------|---------|
| NAS100 | M15, H1, H2, H4 | +$2,543 |
| XAUUSD | M5, M15, H1, H2, H4 | +$8,433 |
| BTCUSD | M15, H1 | +$2,734 |
| USOUSD | H1, M15, H4, H2 | +$1,242 |
| EURUSD | M5, H2, M15, H4, H1 | +$1,088 |
| **총합** | | **+$16,040** |

---

## 16. 김직선 v16 핵심 로직 (현재 Live)

### 16.1 시그널 조건 (3개 모두 필수)
```python
# 더: BB1(20,2,close) 또는 BB2(4,4,open) 터치
# 지: 지지/저항 레벨 근처 (피봇 포인트 기반)
# 추: MA20 방향만 (가격위치 제외) ← 2026-02-17 완화

bb_ok, bb_dir = check_bb_touch(df)      # 더
sr_ok, sr_dir, _ = check_sr(df)         # 지
trend_ok, trend_dir = check_trend(df)   # 추

# 3개 모두 같은 방향이어야 진입
if bb_ok and sr_ok and trend_ok:
    if bb_dir == sr_dir == trend_dir:
        signal = bb_dir
```

> **2026-02-17 변경**: "추" 조건 완화
> - 기존: MA20 방향 + 가격 MA 위/아래
> - 변경: **MA20 방향만** (가격위치 제외)
> - 백테스트 결과: +$25,272 → +$34,810 (+$9,538)

### 16.2 6구간 분할 진입
```python
num_levels = 6
ktr = (df['high'] - df['low']).tail(20).mean()
ktr_long = (df['high'] - df['low']).tail(50).mean()

# 변동폭 클 때 (ktr > ktr_long): L1,L2 스킵, L3~L6만 생성
start_level = 3 if ktr > ktr_long else 1

for i in range(start_level - 1, num_levels):
    entry_price = current_price - (i * ktr)  # long
    sl_distance = (num_levels - i + 0.5) * ktr
    lots = risk_per_level / (sl_distance * tick_value)
```

### 16.3 손절
```python
sl_distance = 6.5 * ktr
sl_price = current_price - sl_distance  # long
```

### 16.4 익절 (레벨별) - 백테스트 기준 (2026-02-16 수정)
| 레벨 | 익절 타겟 | 조건 |
|------|----------|------|
| L1 | MA60 | MA60 > entry (long) |
| L2 | MA120 | MA120 > entry (long) |
| L3 | BB 상단/하단 | BB_upper > entry (long) |
| L4 | 피봇 R2/S2 (20봉 기준) | R2 > entry (long) |
| L5 | 전고점/전저점 + Breakeven | recent_high > entry (long) |
| L6 | 트레일링 (50% 락인) | **1% 이상 수익 시 시작** |

### 16.6 트레일링 (L6 전용)
```python
# L6만 트레일링 적용 (백테스트와 동일)
if "_L6" in comment:
    pnl_pct = (current_price - entry_price) / entry_price * 100
    if pnl_pct > 1.0:  # 1% 이상 수익 시에만
        new_sl = entry_price + (current_price - entry_price) * 0.5
```

### 16.7 피봇 계산 (20봉 기준)
```python
# 20봉 중 최고가/최저가 사용 (백테스트와 동일)
pivot_data = df.tail(20)
high_max = pivot_data['high'].max()
low_min = pivot_data['low'].min()
close_last = pivot_data['close'].iloc[-1]

pivot = (high_max + low_min + close_last) / 3
r2 = pivot + (high_max - low_min)
```

> **수정 (2026-02-16 11:44)**:
> - 트레일링: 전체 레벨 → L6만 적용
> - 트레일링 조건: 0% → 1% 이상 수익 시
> - 피봇: D1 전일 → 20봉 기준

### 16.8 7점 스코어 시스템 (2026-02-16 추가)

| 항목 | 설명 | 필수 |
|------|------|------|
| **더** | BB1/BB2 터치 | ✅ |
| **지** | 5봉 피봇 SR 근처 | ✅ |
| **추** | MA20 방향+가격위치 | ✅ |
| **캔** | 망치형/도지형 | ❌ |
| **이** | MA5>MA20>MA60 배열 | ❌ |
| **격** | MA20 대비 ±3% | ❌ |
| **깨** | 최근 고/저점 돌파 | ❌ |

### 16.9 스코어 비중 배수

| 스코어 | 비중 | 설명 |
|--------|------|------|
| 3점 | 100% | 필수만 (더+지+추) |
| 4점 | 120% | +1개 추가 |
| 5점 | 140% | +2개 추가 |
| 6점 | 160% | +3개 추가 |
| 7점 | 180% | 풀스코어 |

> **백테스트 결과 (90일)**: 고정비중 $28,687 → 스코어비중 $33,843 (+$5,156)

### 16.5 약익절 (Breakeven) - 구현 완료 (2026-02-16)
```python
# L5 체결 감지
if "_L5" in comment and not trade.l5_filled:
    trade.l5_filled = True
    # 평균 진입가 계산 (L1~L5 모든 포지션)
    all_positions = mt5.positions_get(symbol=symbol)
    total_lots = sum(p.volume for p in all_positions)
    total_value = sum(p.volume * p.price_open for p in all_positions)
    trade.avg_entry_price = total_value / total_lots

# Breakeven 체크 (L5 체결 후)
if trade.l5_filled and trade.avg_entry_price > 0:
    breakeven_pct = 0.002  # 0.2%
    if direction == "long":
        breakeven_target = avg_entry_price * 1.002
        if current_price >= breakeven_target:
            _close_levels_except_l6(symbol, "breakeven")  # L1~L5 청산
            # L6는 독립 트레일링 유지
```

### 16.6 tf_override.json
```json
{
  "override": {
    "NAS100": ["M15", "H1", "H2", "H4"],
    "XAUUSD": ["M5", "M15", "H1", "H2", "H4"],
    "BTCUSD": ["M15", "H1"],
    "USOUSD": ["H1", "M15", "H4", "H2"],
    "EURUSD": ["M5", "H2", "M15", "H4", "H1"]
  }
}
```

### 16.7 버그 수정 (2026-02-15)

**문제 1**: BTCUSD long 시그널에서 "Invalid stops" 에러 반복 발생

**원인**: TP를 MA60으로 고정 설정 → LONG인데 MA60 < entry면 MT5가 거부

**수정** (`ktr_strategy.py` scan()):
```python
# 수정 전: tp = ma60 (방향 무관)

# 수정 후: 방향에 따라 유효한 TP 설정
if direction == "long":
    if ma60 > current_price:
        tp = ma60
    elif recent_high > current_price:
        tp = recent_high
    else:
        tp = current_price + 3 * ktr  # fallback
else:  # short
    if ma60 < current_price:
        tp = ma60
    elif recent_low < current_price:
        tp = recent_low
    else:
        tp = current_price - 3 * ktr  # fallback
```

---

**문제 2**: L1 포지션이 `tp_ma120`으로 잘못 청산 (손실 발생)

**원인**: L1/L2는 TP 안 맞으면 트레일링 없이 무한 홀딩

**수정** (`live_trader_v4.py` check_positions()):
```python
# 수정 전: L3+ 만 트레일링
if "L3" in comment or "L4" in comment or "L5" in comment:
    # trailing...

# 수정 후: 전체 레벨 트레일링 (TP 미도달 시)
if tp_hit:
    continue  # TP 도달 시 스킵
# 모든 포지션에 트레일링 적용
if pnl_pct > 0 and is_tf_close:
    # trailing...
```

추가 수정:
- 레벨 체크: `"L1"` → `"_L1"` (L10, L11 오탐 방지)

---

**문제 3**: MA120이 진입가보다 아래인데 TP로 인식하여 손실 청산

**원인**: `current_price >= ma120` 조건만 체크, MA 위치 검증 없음

```python
# 수정 전: MA 위치 무관하게 TP 체크
if trade.direction == "long" and current_price >= ma120:
    close_position("tp_ma120")  # MA120 < entry여도 실행!

# 수정 후: MA가 유효한 TP 위치일 때만
if trade.direction == "long" and ma120 > entry_price and current_price >= ma120:
    close_position("tp_ma120")  # MA120이 entry 위에 있을 때만
```

L2(MA120), L3(MA200), L4(피봇) 모두 동일하게 수정

---

## v13 주요 변경 (2026-02-12) (deprecated)
- **전략 분리**: W/M 패턴, 박스 매매를 별도 파일로 분리
- **기존 김직선만 유지**: 큰TF 분석 + 작은TF 진입
- **볼륨프로파일**: 지지/저항에 HVN 추가
- **트레일링 스탑**: 큰TF 캔들 마감 시점에만 업데이트
- **심볼 추가**: EURUSD, USOUSD

---

## 1. TF 조합 (Multi-Timeframe)

### 기본 조합 (17개)
```python
TF_COMBINATIONS = [
    # D1 추세
    ('D1', 'H4'), ('D1', 'H2'), ('D1', 'H1'),
    # H4 추세
    ('H4', 'H1'), ('H4', 'M30'), ('H4', 'M15'), ('H4', 'M5'), ('H4', 'M1'),
    # H2 추세
    ('H2', 'M15'), ('H2', 'M5'), ('H2', 'M1'),
    # H1 추세
    ('H1', 'M15'), ('H1', 'M5'), ('H1', 'M1'),
    # M15 추세
    ('M15', 'M5'), ('M15', 'M1'),
]
```

### 심볼별 오버라이드
```python
SYMBOL_TF_OVERRIDE = {
    'XAUUSD': [
        ('H4', 'M15'), ('H4', 'M5'), 
        ('H2', 'M5'), ('H2', 'M1'), 
        ('H1', 'M5'), ('H1', 'M1'),
        ('M15', 'M5'), ('M15', 'M1'),
    ],
}
```

---

## 2. 큰 TF 분석 (방향 결정)

### 2.1 추세 확인
- [ ] MA20 > MA50 이고 현재가 > MA20 → **LONG**
- [ ] MA20 < MA50 이고 현재가 < MA20 → **SHORT**
- [ ] 그 외 → 진입 금지

### 2.2 BB 위치 확인
- [ ] 현재가 >= BB상단 * 0.995 → **과매수** (롱 금지)
- [ ] 현재가 <= BB하단 * 1.005 → **과매도** (숏 금지)
- [ ] 중간 → 진입 가능

### 2.3 시그널 체크 (7가지 조건)
| 코드 | 이름 | 조건 |
|------|------|------|
| 더 | 더블BB | BB1(20,2,close) + BB2(4,4,open) 터치 |

| 캔 | 캔들패턴 | 망치/역망치/도지/장악형 |
| 이 | 이평선 | MA20 또는 MA120 터치 |
| 지 | 지지저항 | S/R 레벨 근처 |
| 추 | 추세 | MA 정배열/역배열 **(필수)** |
| 격 | 이격도 | 가격-MA20 거리 3% 이상 |
| 깨 | 돌파 | 최근 고점/저점 돌파 |

### 2.4 MA22 필터 (v13 추가)
```python
# MA22 방향 판단
ma22_now = MA(22)[-1]
ma22_prev = MA(22)[-5]
diff_pct = (ma22_now - ma22_prev) / ma22_prev * 100

if diff_pct > 0.1: direction = "up"
elif diff_pct < -0.1: direction = "down"
else: direction = "flat"
```

- [ ] MA22 = down → 롱 W패턴 금지
- [ ] MA22 = up → 숏 W패턴 금지

---

### 더블비 상세 (김직선 전략) ⚠️ 핵심 설정 - 변경 금지
```
BB1: period=20, std=2 (close 기준) - 표준 볼린저
BB2: period=4, std=4 (open 기준) - 김직선 더블비 핵심

둘 다 터치 = 강력 시그널 (더블비) → 최대 5레벨 분할
하나만 터치 = 일반 시그널 → 최대 3레벨 분할
```

- [ ] **4개 이상 충족**
- [ ] **추세(추) 필수 포함**
- [ ] 시그널 방향 = 추세 방향 일치

### 2.4 진입 가능 판정
```
롱 가능 = (추세==long) AND (BB≠upper) AND (시그널==long) AND (점수>=4)
숏 가능 = (추세==short) AND (BB≠lower) AND (시그널==short) AND (점수>=4)
```

---

## 3. 작은 TF 분석 (진입 타이밍)

### 3.1 롱 진입 조건 (BB1 OR BB2)
- [ ] BB1 하단 터치 (**저가** <= BB1하단 * 1.002) - period=20, std=2, close
- [ ] BB2 하단 터치 (**시가** <= BB2하단 * 1.002) - period=4, std=4, open
- [ ] **BB1 + BB2 둘 다 터치 = BB더블 (강력 시그널)**
- [ ] 지지선 터치 (저가 <= 지지선 * 1.003)

### 3.2 숏 진입 조건 (BB1 OR BB2)
- [ ] BB1 상단 터치 (**고가** >= BB1상단 * 0.998) - period=20, std=2, close
- [ ] BB2 상단 터치 (**시가** >= BB2상단 * 0.998) - period=4, std=4, open
- [ ] **BB1 + BB2 둘 다 터치 = BB더블 (강력 시그널)**
- [ ] 저항선 터치 (고가 >= 저항선 * 0.997)

### 3.3 강력 시그널 조건
```
is_strong = (큰TF 더블비) OR (작은TF BB더블)
```
- 강력 시그널 → 최대 5레벨 분할
- 일반 시그널 → 최대 3레벨 분할

### 3.4 지지/저항 찾기 (피봇 + 볼륨 프로파일)

#### 방법 1: 피봇 포인트
```python
# 최근 30봉에서 피봇 포인트 탐색
for i in range(2, len(recent) - 2):
    # 지지선: 5봉 중 가장 낮은 저점
    if low[i] < low[i-1] and low[i] < low[i-2] and 
       low[i] < low[i+1] and low[i] < low[i+2]:
        support_levels.append(low[i])
    
    # 저항선: 5봉 중 가장 높은 고점
    if high[i] > high[i-1] and high[i] > high[i-2] and
       high[i] > high[i+1] and high[i] > high[i+2]:
        resistance_levels.append(high[i])
```

#### 방법 2: 볼륨 프로파일 HVN
```python
# 최근 50봉을 20개 가격대로 분할
# 각 가격대별 거래량 집계
# HVN = 평균 거래량의 1.5배 이상인 가격대
# 현재가 아래 HVN = 지지, 위 HVN = 저항
```

---

## 4. KTR 계산 (큰TF 기준 + 세션별)

> ⚠️ **v12 변경**: KTR, 손절, 익절 모두 **큰 TF (trend_tf)** 기준

### 4.1 세션 시간 (UTC)
| 세션 | 시작 시간 | 한국 시간 |
|------|----------|----------|
| 아시아 | 00:00 | 09:00 |
| 유럽 | 07:00 | 16:00 |
| 미국 | 13:00 | 22:00 |

### 4.2 KTR 산출 (**큰 TF 기준, 보수적**)
- [ ] **trend_tf (큰 TF)** 데이터에서 계산
- [ ] **세션 첫 봉** vs **20봉 평균** 중 **큰 값** 사용
- [ ] 보수적 접근 → 손절 넓게 → 휩쏘 방지

```python
ktr_avg = (df['high'] - df['low']).tail(20).mean()
ktr_session = session_candle['high'] - session_candle['low']
ktr = max(ktr_avg, ktr_session)  # 둘 중 큰 값!

session_starts_utc = {'asia': 0, 'europe': 7, 'us': 13}
target_hour = session_starts_utc.get(session, 13)

for idx in range(len(data) - 1, -1, -1):
    candle_hour = data.iloc[idx]['time'].hour
    if abs(candle_hour - target_hour) <= 1:
        ktr = high[idx] - low[idx]
        if ktr > 0:
            return ktr

# fallback
return (high - low).tail(20).mean()
```

### 4.3 TF 기준 정리
| 항목 | TF | 설명 |
|------|-----|------|
| 방향 판단 | 큰 TF | 추세 + BB + 시그널 |
| 진입 타이밍 | 작은 TF | BB/지지선 터치 |
| **KTR** | **큰 TF** | 손절 거리 계산용 |
| **손절** | **큰 TF** | touch_level - 1 KTR |
| **익절** | **큰 TF** | BB 반대편 |

---

## 5. 분할 진입 (B안: 동일손실)

> **2026-02-13 업데이트**: B안 적용 (동일손실 + 손익비 제거)

### 5.1 레벨 수 계산 (KTR 기반)
```python
ktr = max(20봉평균, 세션첫봉)  # 현재 KTR
ktr_long = 50봉평균            # 장기 평균

# KTR > 장기평균 → 변동성 큼 → 5레벨
# KTR <= 장기평균 → 변동성 정상 → 3레벨
num_levels = 5 if ktr > ktr_long else 3
```

### 5.2 진입가 계산
```python
for i in range(num_levels):
    if direction == "long":
        entry_price = 현재가 - (i * ktr)
    else:
        entry_price = 현재가 + (i * ktr)
```

### 5.3 동일손실 배분 (B안)
```python
# 각 레벨 같은 금액 손실하도록 랏수 조정
total_risk = 계좌잔고 * (리스크% / 100) * (심볼비중 / 100)
risk_per_level = total_risk / num_levels

for i in range(num_levels):
    # SL 거리 = (num_levels - i) * KTR
    level_sl_distance = (num_levels - i) * ktr
    lots = risk_per_level / (level_sl_distance * tick_value)
```

---

## 6. 손절 (Stop Loss) - 큰 TF 기준

### 6.1 손절가 계산 (**큰 TF KTR 사용**)
```python
# v12: 큰 TF 기준 KTR
ktr = calculate_ktr(symbol, trend_tf, session)  # ← 큰 TF!

if direction == "long":
    sl_price = touch_level - (ktr * ktr_sl_buffer)
else:
    sl_price = touch_level + (ktr * ktr_sl_buffer)
```

### 6.2 파라미터
- [ ] `ktr_sl_buffer = 1.0` (1 KTR)
- [ ] **KTR은 큰 TF 기준** (손절 거리가 더 넓음)
- [ ] 최소 스탑 거리 검증 (브로커 제한)

---

## 7. 손익비 체크

### 7.1 익절 목표
- [ ] 큰TF BB 반대편 (롱→상단, 숏→하단)

### 7.2 손익비 계산
```python
if direction == "long":
    reward = 큰TF_BB상단 - 현재가
else:
    reward = 현재가 - 큰TF_BB하단

risk = abs(현재가 - 손절가)
rr_ratio = reward / risk
```

### 7.3 조건
> **2026-02-13 업데이트**: 손익비 제거 테스트 후 **복구** (승률 73%→94%, 수익 23배 증가)
- [x] **BB/지지선 터치: 최소 0.5:1** ✅
- [ ] **W/M 패턴: 최소 0.8:1** (유지)

---

## 8. 분할 익절 (레벨별)

### 8.0 지지/저항 익절 (v13 - 볼륨프로파일 HVN 추가)
- [ ] **큰TF (trend_tf) 기준** 지지/저항 사용
- [ ] **피봇 포인트 + 볼륨프로파일 HVN** (평균 2배 이상)
- [ ] **최소 0.3% 수익** 이상일 때만 SR 익절
- [ ] **최소 0.2% 거리** 이상인 SR만 대상
- [ ] 롱 → 저항선 도달 시 익절
- [ ] 숏 → 지지선 도달 시 익절

### 8.1 L1 (첫 진입)
- [ ] BB 상단 도달 → 익절 (롱)
- [ ] BB 하단 도달 → 익절 (숏)

### 8.2 L2 (두번째)
- [ ] MA120 도달 → 익절

### 8.3 L3 (세번째)
- [ ] MA200 도달 → 익절

### 8.4 L4 (네번째)
- [ ] 피봇 R2/S2 도달 → 익절

### 8.5 L5 (다섯번째)
- [ ] 트레일링 스탑으로만 청산 (스윙)

### 8.6 L2+ 지정가 주문 (v13 추가)
```python
# L1: 시장가 즉시 체결
# L2+: 지정가 대기 (KTR 간격으로)
for entry in entries[1:]:
    limit_type = ORDER_TYPE_BUY_LIMIT if long else ORDER_TYPE_SELL_LIMIT
    order_send(price=entry.price, sl=sl_price, tp=tp_price)
```

---

## 9. 트레일링 스탑

### 9.1 로직 (v13: 큰TF 캔들 마감 시점에만 업데이트)
```python
trailing_lock_percent = 50.0  # 50% 이익 락

# v13: 실시간이 아닌 큰TF 캔들 마감 시점에만 체크
if is_candle_close(trade.trend_tf):
    if pnl_pct > 0:
        lock_move = abs(현재가 - 진입가) * (trailing_lock / 100)
        
        if direction == "long":
            new_sl = 진입가 + lock_move
            if new_sl > 기존_trailing_sl:
                trailing_sl = new_sl
        else:
            new_sl = 진입가 - lock_move
            if new_sl < 기존_trailing_sl:
                trailing_sl = new_sl
```

### 9.2 캔들 마감 시점
| TF | 마감 시점 (분) |
|----|---------------|
| M15 | 0, 15, 30, 45 |
| H1 | 0 (매 정시) |
| H2 | 0 (짝수 시간) |
| H4 | 0 (0,4,8,12,16,20시) |

### 9.2 청산
- [ ] 롱: 현재가 <= trailing_sl → 청산
- [ ] 숏: 현재가 >= trailing_sl → 청산

---

## 10. 리스크 관리

### 10.1 파라미터
| 항목 | 값 |
|------|-----|
| 기본 리스크 | 7% |
| 일일 손실 한도 | 10% |
| 최대 레벨 (강력 시그널) | 5개 |
| 최대 레벨 (일반 시그널) | 3개 |
| 심볼당 포지션 | 1개 |

### 10.2 체크
- [ ] 일일 손실 한도 도달 시 거래 중단
- [ ] 기존 포지션 있으면 신규 진입 금지

---

## 11. 필터

### 11.1 경제지표 회피
- [ ] 별3개 이상 지표
- [ ] 발표 30분 전 ~ 60분 후 진입 금지

### 11.2 세션 관리
- [ ] **KTR**: 장초반 60분 관찰 (진입 X)
- [ ] **W/M**: 장초반 2시간 이내만 진입
- [ ] 세션별 활성화
- [ ] **썸머타임(DST) 적용**

#### 세션 시작 시간 (UTC)
| 세션 | 표준시 | 썸머타임 |
|------|--------|----------|
| 아시아 | 00:00 | 00:00 (변동없음) |
| 유럽 | 07:00 | **06:00** |
| 미국 | 13:00 | **12:00** |

#### 썸머타임 기간
| 지역 | 시작 | 종료 |
|------|------|------|
| 미국 | 3월 둘째 일요일 | 11월 첫째 일요일 |
| 유럽 | 3월 마지막 일요일 | 10월 마지막 일요일 |

### 11.3 쿨다운
- [ ] 심볼당 20분 (동일 심볼 재진입 방지)

### 11.4 주말
- [ ] BTC만 거래 가능

---

## 12. BB 파라미터

```python
bb_period = 20
bb_std = 2.0

bb_basis = close.rolling(bb_period).mean()
bb_std_val = close.rolling(bb_period).std()
bb_upper = bb_basis + bb_std * bb_std_val
bb_lower = bb_basis - bb_std * bb_std_val
```

---

## 13. 심볼 설정

```python
symbols = [
    SymbolConfig("NAS100", weight=40.0),
    SymbolConfig("BTCUSD", weight=35.0),
    SymbolConfig("XAUUSD", weight=25.0),
]
```

### Tick Values
```python
TICK_VALUES = {
    'NAS100': 1.0,
    'XAUUSD': 100.0,
    'BTCUSD': 1.0,
}
```

---

## 14. 파일 구조

```
C:\trading\
├── live_trader_v4.py       # 실거래 봇 (v4 - 전략 플러그인) ✅ 현재
├── live_trader_v3.py       # (deprecated)
├── backtest_ktr_v13.py     # KTR 백테스트
├── backtest_wm_pattern.py  # W/M 패턴 백테스트 ✅
├── STRATEGY_CHECKLIST.md   # 이 문서 (필수 참조)
├── README.md               # 시스템 개요
├── config.json             # 텔레그램 설정
├── bot.log                 # 로그
│
├── src/
│   ├── strategies/         # 전략 플러그인 ✅
│   │   ├── base.py         # BaseStrategy, TradeSignal
│   │   ├── ktr_strategy.py # 김직선 전략
│   │   ├── wm_strategy.py  # W/M 패턴 전략 ✅
│   │   └── manager.py      # StrategyManager
│   ├── strategy/
│   │   └── detector.py     # 7가지 시그널 탐지
│   └── data/
│       ├── timezone_utils.py
│       └── economic_calendar.py
│
└── reports/                # HTML 매매일지
```

---

## 변경 이력

| 날짜 | 버전 | 변경 내용 |
|------|------|----------|
| 02-07 | v5 | 기본 KTR 전략 |
| 02-08 | v7 | 완전 통합 (+$98K) |
| 02-10 | v11 | 멀티 TF 조합 |
| 02-11 | v12 | 큰TF판단 + 작은TF진입 + KTR분할 + 분할익절 |
| 02-12 | v13 | 볼륨프로파일 + 트레일링 캔들마감 |
| 02-12 | v13.5 | **전략 분리**: W/M패턴, 박스 매매 별도 파일로 분리 |
| 02-13 | v14 | KTR+W/M 패턴 Live 적용, 전략 플러그인 구조(v4), 트레일링 30% |
| **02-14** | **v16** | **단일TF+더지추 시그널, 6구간 분할, L5 breakeven, tf_override.json** |

---

## 15. W/M 패턴 전략 (Live 적용됨 ✅)

> **적용일**: 2026-02-13
> **파일**: `backtest_wm_pattern.py`, `src/strategies/wm_strategy.py`
> **백테스트 결과**: 60일, 승률 64.9%, PnL $3,092

### 15.1 감지 조건 (5분봉)
```python
# W바텀만 사용 (M탑 비활성화 - 손실 패턴)
1. BB1(20,2,close) 하단 터치
2. 피봇 저점 2차 확인
3. 현재봉에서 지지 확인 (저점 갱신X + 양봉)
4. 손절: 피봇 저점 - 0.3% 버퍼
```

### 15.2 진입 조건
- [x] **장초반 2시간**: 세션 시작 후 2시간 이내
- [x] **MA22 필터 없음**: 제거됨
- [x] **손익비 0.8 이상**

### 15.3 분할 진입 (5분봉 KTR)
```python
ktr = (df['high'] - df['low']).tail(20).mean()  # 5분봉 KTR
max_levels = min(5, int(sl_distance / ktr))

L1: 현재가 (시장가)
L2: 현재가 + 1 KTR
L3: 현재가 + 2 KTR
...
```

### 15.4 분할 익절 (5분봉 기준)
| 레벨 | 익절 목표 | 비고 |
|------|----------|------|
| L1 | MA60 | 5분봉 5시간 이평선 |
| L2 | MA120 | 5분봉 10시간 이평선 |
| L3+ | BB상단 + 트레일링 30% | 수익 보호 |

### 15.5 트레일링 (L3+ 전용)
```python
# 진입가 이상에서만 발동
trailing_pct = 0.3  # 30%
new_sl = entry_price + (current - entry_price) * 0.3
```

### 15.6 백테스트 L3+ 모드 비교 (60일)
| 모드 | 승률 | PnL |
|------|------|-----|
| **trailing 30%** | 64.9% | **$3,092** ✅ 선택 |
| bb | 64.9% | $1,357 |
| ma120 | 62.2% | $574 |

---

## ⚠️ 코드 수정 시 필수 확인

1. [ ] 세션별 KTR 산출
2. [ ] **큰TF 기준 KTR** (trend_tf)
3. [ ] 손절까지 KTR 균등분할 진입
4. [ ] 균등 손실 배분
5. [ ] 분할 익절 (L1:BB, L2:MA120, L3+:트레일링)
6. [ ] 트레일링 스탑 50% **(v13: 큰TF 캔들 마감 시점에만 업데이트)**
7. [ ] ~~손익비 체크~~ → **v13에서 제거** (BB 체크 + KTR 손절로 대체)
8. [ ] 큰TF BB 과매수/과매도 필터
9. [ ] 7가지 시그널 4/7 + 추세 필수
10. [ ] 경제지표 회피
11. [ ] **더블비/W패턴 강력 시그널 = 5레벨, 일반 = 3레벨**
12. [ ] **KTR/손절/익절 모두 큰TF 기준**
13. [ ] **W패턴: 장초반 + MA22 필터 + 5분봉**
14. [ ] **볼륨프로파일 HVN → 지지/저항 추가**

---

## 🔄 백테스트 → 라이브 반영 프로세스

### 1. 전략 개발/수정 순서

```
1. 백테스트 파일 수정 (backtest_*.py)
      ↓
2. 백테스트 검증 (60일 이상)
      ↓
3. 사용자 승인
      ↓
4. 라이브 파일 동기화 (src/strategies/*.py, live_trader_v4.py)
      ↓
5. STRATEGY_CHECKLIST.md 업데이트
      ↓
6. memory/YYYY-MM-DD.md 기록
```

### 2. 파일 동기화 매핑

| 백테스트 | 라이브 |
|----------|--------|
| `backtest_ktr_v13.py` | `src/strategies/ktr_strategy.py` |
| `backtest_wm_pattern.py` | `src/strategies/wm_strategy.py` |
| `src/strategy/detector.py` | `src/strategies/ktr_strategy.py` (7가지 시그널) |

### 3. 동기화 체크리스트

**매 수정 시 확인:**

| 항목 | 백테스트 | 라이브 |
|------|----------|--------|
| BB 설정 (20,2 / 4,4) | ✓ | ✓ |
| 7가지 시그널 로직 | ✓ | ✓ |
| KTR 계산 (세션첫봉 vs 20봉) | ✓ | ✓ |
| 손절 (큰TF recent_high/low) | ✓ | ✓ |
| 분할 레벨 (강력5/일반3) | ✓ | ✓ |
| 리스크 계산 (7%, 심볼비중) | ✓ | ✓ |
| 일일 손실 한도 (10%) | - | ✓ |
| 트레일링 스탑 (50%) | ✓ | ✓ |

### 4. 금지 사항

- ❌ 백테스트 없이 라이브 직접 수정
- ❌ 라이브만 수정하고 백테스트 방치
- ❌ 문서(STRATEGY_CHECKLIST.md) 미업데이트
- ❌ memory/ 기록 누락

### 5. 로직 변경 시 필수 반영 파일

```
케이스 1: 기존 전략 로직 변경
→ backtest_*.py + src/strategies/*.py + STRATEGY_CHECKLIST.md

케이스 2: 새 전략 추가
→ backtest_*.py 생성 + src/strategies/*.py 생성 + live_trader_v4.py 활성화

케이스 3: 파라미터만 변경 (리스크%, 레벨수 등)
→ backtest 재검증 + 관련 파일 전체 동기화
```
