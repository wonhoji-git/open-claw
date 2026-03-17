# Available Tools

## 거래소 API
- ccxt: 통합 거래소 라이브러리 (REST + WebSocket)
- 지원 거래소: Binance Futures, Bybit (설정에 따라)
- 주문 타입: market, limit, stop-loss, take-profit

## 기술적 분석
- ta-lib / tulind: 기술적 지표 계산
- 지원 지표: RSI, MACD, Bollinger Bands, EMA, SMA, ATR, Volume Profile

## 데이터
- 실시간 호가/체결 데이터 (WebSocket)
- OHLCV 히스토리 데이터
- 펀딩비, 미결제약정 데이터

## CLI 도구
- node / ts-node: 스크립트 실행
- jq: JSON 데이터 처리

## 사용 규칙
- 모든 API 호출은 Docker 샌드박스 내에서 실행
- API 키는 Keychain에서만 참조 (${keychain:...})
- rate limit 준수 필수
