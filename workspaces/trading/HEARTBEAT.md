# Trading Agent Heartbeat Tasks

## ⚠️ Heartbeat 수신 시 필수 체크

**매 heartbeat마다 아래 순서로 체크:**

### 1. 일간 리포트 전송 여부 확인
```
1. /Volumes/trading/reports/last_sent.txt 읽기
2. 어제 날짜(YYYY-MM-DD)와 비교
3. 다르면 → Telegraph로 리포트 게시 및 URL 전송
4. last_sent.txt 업데이트
```

### 2. 리포트 생성 및 전송 (미전송 시) - Telegraph Instant View

```python
# 스크립트 사용
from scripts.telegraph_publisher import publish_daily_report
import json

yesterday = (today - 1일).strftime("%Y-%m-%d")
trades = json.load(open(f'/Volumes/trading/trades/{yesterday}.json'))
url = publish_daily_report(yesterday, trades)

# 텔레그램 전송 (Instant View URL)
📊 일간 리포트 ({yesterday})
{url}

# last_sent.txt 업데이트
write(yesterday)
```

**또는 에이전트가 직접:**
1. trades JSON 읽기
2. 통계 계산 (총거래, 승률, 손익)
3. `telegraph_publisher.publish_daily_report()` 호출
4. 반환된 URL을 텔레그램 메시지로 전송

## 일간 보고 (매일 06:00 KST)
- Telegraph URL로 Instant View 제공
- 포함: 거래 요약, 심볼별 손익, 개별 거래 상세

## 주간 보고 (월요일 06:00 KST)
**방법**: `/Volumes/trading/trades/` 지난주 파일들 읽고 → `publish_weekly_report()` 호출

```python
from scripts.telegraph_publisher import publish_weekly_report
# 지난주 trades 합치기
url = publish_weekly_report(start_date, end_date, all_trades)
```

포함 내용:
- 총 거래, 승률, 손익
- 심볼별 성과
- 전략별 성과

## 월간 보고 (매월 1일 06:00 KST)
**방법**: `/Volumes/trading/trades/` 지난달 파일들 읽고 → `publish_monthly_report()` 호출

```python
from scripts.telegraph_publisher import publish_monthly_report
# 지난달 trades 합치기
url = publish_monthly_report(year, month, all_trades)
```

포함 내용:
- 총 손익, 승률, MDD
- 심볼별/전략별 성과
- Best/Worst 거래

## 체크 항목
1. 트레일링 스탑 적정성 (너무 타이트?)
2. 진입 타이밍 (시그널 품질)
3. 심볼별 성과 차이
4. TF 조합별 성과
5. 세션별 성과 (아시아/유럽/미국)

## 개선 프로세스
1. 문제 패턴 발견 → memory/에 기록
2. 백테스트로 개선안 검증
3. 사용자 승인 후 적용
