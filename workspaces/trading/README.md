# 김직선 WB 자동 트레이딩 시스템

> 인피녹스 MT5 연동 자동 트레이딩 시스템

## 현재 상태
- [x] 김직선 전략 학습 (11개 영상 분석)
- [x] TradingView Pine Script v2 (탑다운 분석)
- [x] Webhook 수신 서버
- [x] 백테스트 엔진 + 5일 데이터 테스트
- [x] MT5 연동 모듈
- [x] UTM + Windows 11 ARM 설정 중
- [ ] 실시간 거래 테스트
- [ ] 실전 배포

## 프로젝트 구조
```
trading/
├── 김직선_전략/           # 전략 자료
│   ├── 전략_요약.md       # 핵심 규칙
│   └── *.vtt             # 영상 자막
├── src/
│   ├── indicators/       # TradingView 지표
│   │   └── 김직선_WB_전략.pine
│   ├── server/           # Webhook 서버
│   │   └── webhook-server.js
│   └── mt5/              # MT5 연동 (예정)
├── config/               # 설정 파일
├── logs/                 # 거래 로그
└── package.json
```

## 빠른 시작

### 1. Webhook 서버 실행
```bash
cd /Users/astravision/.openclaw/workspaces/trading
npm start
```

### 2. TradingView 설정
1. Pine Script 복사: `src/indicators/김직선_WB_전략.pine`
2. TradingView에서 새 지표로 추가
3. Alert 설정:
   - Condition: 김직선 WB 전략
   - Webhook URL: `http://your-server:3000/webhook`
   - Message:
```json
{
  "ticker": "{{ticker}}",
  "action": "{{strategy.order.action}}",
  "price": {{close}},
  "time": "{{timenow}}"
}
```

### 3. 테스트
```bash
npm run test:webhook
```

## 전략 핵심 규칙

### 진입 조건
- 5분봉 쌍바닥/쌍봉 패턴
- 볼린저 밴드 터치 (WB: 20-2 + 4-4)
- 캔들 확인: 망치형 또는 도지형

### 손익 관리
- 손익비: 1:5 고정
- 손절: 직전 저점/고점
- 비중: 시간봉 매매 대비 3배

## 다음 단계
1. 인피녹스 MT5 데모 계정 발급
2. MT5 Python API 연동
3. 백테스트 실행
4. 소액 실전 테스트
