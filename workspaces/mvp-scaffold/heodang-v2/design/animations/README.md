# 허당이 애니메이션

허당이의 움직임을 표현하는 애니메이션 모음입니다.

## 애니메이션 목록

### 1. 걷기 애니메이션 (`walk/`)
- 5프레임, 뒤뚱뒤뚱 걷는 모습
- 60fps 최적화
- Lottie JSON 포함

### 2. 먹기 애니메이션 (`eat/`)
- 5프레임, 허겁지겁 먹는 모습
- 입 움직임 + 볼 부풀어오름
- Lottie JSON 포함

### 3. 입기 애니메이션 (`dress/`)
- 5프레임, 옷을 거꾸로 입는 모습
- 허당미 포인트!
- Lottie JSON 포함

### 4. 실수 애니메이션 5종 (`mistakes/`)
- 각 3프레임
- 넘어지기, 깜빡하기, 졸다가 깨기, 메모지 날아가기, 음식 흘리기
- Lottie JSON 포함

## 총 산출물

- SVG: 30개 (5+5+5+15)
- Lottie JSON: 8개 (walk, eat, dress, mistake1~5)

## 기술 스펙

- **프레임 레이트**: 60fps
- **Duration**: 
  - 5프레임 애니메이션: 0.5초 (각 프레임 100ms)
  - 3프레임 애니메이션: 0.3초 (각 프레임 100ms)
- **Easing**: ease-in-out
- **포맷**: SVG (소스), Lottie JSON (최종)

## Lottie 변환 가이드

1. SVG 파일들을 After Effects로 임포트
2. 타임라인 설정 (60fps)
3. Bodymovin 플러그인으로 Lottie JSON Export
4. 최적화: 압축, 불필요한 레이어 제거

## 작업 진행

### walk/ (Day 4)
- [ ] frame1.svg
- [ ] frame2.svg
- [ ] frame3.svg
- [ ] frame4.svg
- [ ] frame5.svg
- [ ] walk.json (Lottie)

### eat/ (Day 5)
- [ ] frame1.svg
- [ ] frame2.svg
- [ ] frame3.svg
- [ ] frame4.svg
- [ ] frame5.svg
- [ ] eat.json (Lottie)

### dress/ (Day 6)
- [ ] frame1.svg
- [ ] frame2.svg
- [ ] frame3.svg
- [ ] frame4.svg
- [ ] frame5.svg
- [ ] dress.json (Lottie)

### mistakes/ (Day 7)
- [ ] fall_1.svg, fall_2.svg, fall_3.svg, fall.json
- [ ] forget_1.svg, forget_2.svg, forget_3.svg, forget.json
- [ ] wakeup_1.svg, wakeup_2.svg, wakeup_3.svg, wakeup.json
- [ ] paper_1.svg, paper_2.svg, paper_3.svg, paper.json
- [ ] spill_1.svg, spill_2.svg, spill_3.svg, spill.json

---

**담당**: Design Agent
**마감**: Day 4-7 (2026-02-29 ~ 2026-03-03)
