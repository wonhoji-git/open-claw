# 김직선 KTR 트레이딩 봇

## 디렉토리 구조

```
C:\trading\
├── live_trader_v4.py          # 실거래 봇 (현재 버전)
├── backtest_ktr_v13.py        # KTR 백테스트
├── backtest_wm_pattern.py     # W/M 패턴 백테스트
├── fetch_economic_calendar.py # 경제지표 스크래핑 (Mac에서 실행)
├── check_positions.py         # 포지션 확인
├── send_report.py             # 텔레그램 리포트
├── generate_journal.py        # 매매일지 생성
├── cancel_all_orders.py       # 주문 취소
│
├── config.json.example        # 설정 예시
├── economic_events.json       # 경제지표 데이터
├── STRATEGY_CHECKLIST.md      # 전략 체크리스트
│
├── src/                       # 소스 코드
│   ├── strategies/            # 전략 클래스
│   │   ├── ktr_strategy.py
│   │   ├── wm_strategy.py
│   │   └── base.py
│   ├── data/                  # 데이터 모듈
│   │   ├── investing_calendar.py
│   │   └── economic_calendar.py
│   └── strategy/              # 시그널 감지
│       └── detector.py
│
├── trades/                    # 거래 로그 (JSON)
├── reports/                   # 매매일지 (HTML)
├── archive/                   # 이전 버전 백업
└── scripts/                   # 유틸리티 스크립트
```

## 사용법

### 실거래 봇 실행
```bash
python live_trader_v4.py
```

### 백테스트
```bash
python backtest_ktr_v13.py     # KTR 전략
python backtest_wm_pattern.py  # W/M 패턴
```

### 포지션 확인
```bash
python check_positions.py
```

## 전략

| 전략 | 파일 | 설명 |
|------|------|------|
| KTR v13 | `ktr_strategy.py` | 큰TF+작은TF, 7가지 시그널, 분할진입 |
| W/M 패턴 | `wm_strategy.py` | 5분봉 W바텀, 장초반 2시간 |

## 설정

`config.json` 생성:
```json
{
  "mt5_account": 123456,
  "mt5_password": "password",
  "mt5_server": "server",
  "telegram_token": "bot_token",
  "telegram_chat_id": "chat_id",
  "symbols": [
    {"symbol": "NAS100", "weight": 40},
    {"symbol": "BTCUSD", "weight": 35},
    {"symbol": "XAUUSD", "weight": 25}
  ]
}
```

## 경제지표

Mac mini에서 매일 06:00 KST에 자동 실행:
```bash
python fetch_economic_calendar.py
```

결과: `economic_events.json`
