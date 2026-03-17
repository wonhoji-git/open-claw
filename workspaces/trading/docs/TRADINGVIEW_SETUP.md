# TradingView Alert + Webhook 설정 가이드

## 1. Pine Script 추가

### 방법
1. TradingView 차트 열기
2. Pine Editor 클릭 (하단)
3. 새 지표 생성
4. 아래 코드 붙여넣기:

```
/Users/astravision/.openclaw/workspaces/trading/src/indicators/김직선_WB_전략_v2.pine
```

5. "Add to Chart" 클릭

---

## 2. Webhook 서버 실행

### Mac에서 실행
```bash
cd /Users/astravision/.openclaw/workspaces/trading
npm start
```

### ngrok으로 외부 노출
```bash
ngrok http 3000
```

출력 예시:
```
Forwarding  https://abc123.ngrok.io -> http://localhost:3000
```

**Webhook URL**: `https://abc123.ngrok.io/webhook`

---

## 3. TradingView Alert 설정

### 1) 차트에서 Alert 생성
- 우클릭 → "Add Alert" 또는 단축키 `Alt + A`

### 2) Condition 설정
- Condition: `김직선 WB 전략 v2`
- 선택: `Long Entry` 또는 `Short Entry`

### 3) Actions 설정
- ✅ **Webhook URL** 체크
- URL 입력: `https://your-ngrok-url.ngrok.io/webhook`

### 4) Message 설정 (JSON 형식)
```json
{
  "action": "{{strategy.order.action}}",
  "symbol": "{{ticker}}",
  "price": {{close}},
  "time": "{{timenow}}"
}
```

### 5) 기타 설정
- Alert name: `김직선 롱 신호` 또는 `김직선 숏 신호`
- Expiration: Open-ended (무제한)
- ✅ "Once per bar close" 선택 (봉마감 시 1회)

---

## 4. 신호 확인

### 서버 로그
```bash
# 실시간 로그 확인
tail -f logs/signals-$(date +%Y-%m-%d).jsonl
```

### API 조회
```bash
# 최근 신호 확인
curl http://localhost:3000/signals
```

---

## 5. 심볼 설정

### TradingView 심볼 → MT5 심볼 매핑

| TradingView | MT5 (인피녹스) |
|-------------|---------------|
| NAS100 | USTEC |
| XAUUSD | XAUUSD |
| BTCUSD | BTCUSD |

---

## 6. 테스트 Alert

### 수동 테스트
```bash
curl -X POST http://localhost:3000/webhook \
  -H "Content-Type: application/json" \
  -d '{
    "action": "long",
    "symbol": "NAS100",
    "price": 19800,
    "stop_loss": 19750,
    "take_profit": 20050,
    "time": "2026-02-07T12:00:00Z"
  }'
```

### 예상 응답
```json
{
  "success": true,
  "signal": {
    "action": "long",
    "symbol": "NAS100",
    "price": 19800,
    "stopLoss": 19750,
    "takeProfit": 20050
  }
}
```

---

## 7. 자동 실행 (선택)

### PM2로 서버 관리
```bash
npm install -g pm2
pm2 start src/server/webhook-server.js --name trading-webhook
pm2 save
pm2 startup
```

### ngrok 고정 URL (유료)
- 무료: 매번 URL 변경됨
- 유료 ($8/월): 고정 도메인 사용 가능

---

## 문제 해결

### Alert이 안 옴
1. TradingView Pro 이상 필요 (Webhook 기능)
2. Alert 만료 확인
3. ngrok 실행 중인지 확인

### 신호는 오는데 주문 안 됨
1. MT5 연결 상태 확인
2. 심볼 매핑 확인
3. 잔고/마진 확인
