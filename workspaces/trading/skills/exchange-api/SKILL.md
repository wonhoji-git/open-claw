---
name: exchange-api
description: 거래소 REST/WebSocket API 연동 및 주문 실행
user-invocable: true
metadata:
  openclaw:
    requires:
      env: [EXCHANGE_API_KEY, EXCHANGE_SECRET_KEY]
---
# Exchange API Skill

## 목적
- 거래소 API를 통한 주문 실행 (선물/현물)
- 실시간 호가/체결 데이터 조회
- 포지션 및 잔고 조회
- 주문 이력 조회

## 지원 기능
- 시장가/지정가 주문
- 스탑로스/테이크프로핏 주문
- 포지션 조회 및 청산
- 펀딩비/미결제약정 조회
- 잔고 및 마진 상태 조회

## 보안
- 거래 실행은 사용자 확인 후에만 수행
- 일일 한도 초과 시 자동 차단
- API 키는 Keychain에서만 참조
- 출금 관련 기능은 완전 차단
