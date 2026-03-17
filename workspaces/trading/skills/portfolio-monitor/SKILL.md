---
name: portfolio-monitor
description: 포트폴리오 현황 모니터링 및 리스크 관리
user-invocable: true
metadata:
  openclaw:
    requires:
      env: [EXCHANGE_API_KEY, EXCHANGE_SECRET_KEY]
---
# Portfolio Monitor Skill

## 목적
- 전체 포트폴리오 현황 요약
- 오픈 포지션 모니터링 (PnL, 청산가, 마진율)
- 리스크 지표 계산 (총 노출, 레버리지, 상관관계)
- 이상 상태 감지 및 알림

## 모니터링 항목
- 총 자산가치 및 변동
- 각 포지션의 미실현 PnL
- 청산가 근접 경고
- 마진 사용률
- 일일 실현 PnL 누적

## 알림 조건
- 단일 포지션 손실 > 자산의 3%
- 일일 누적 손실 > 자산의 5%
- 청산가 접근 (마진율 < 20%)
- 펀딩비 급변
