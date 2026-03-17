#!/bin/bash
# Design Agent 산출물 검증 스크립트
set -e

PROJECT_ROOT="${1:-.}"
cd "$PROJECT_ROOT"

echo "🔍 Design Agent 산출물 검증 시작..."

# 1. 표정 SVG 10개
echo -n "표정 SVG 확인... "
count=$(find design/character/expressions -name "*.svg" 2>/dev/null | wc -l | tr -d ' ')
if [ "$count" -ne 10 ]; then
  echo "❌ FAIL: $count개 (예상: 10개)"
  exit 1
fi
echo "✅ PASS: 10개"

# 2. 포즈 SVG 5개
echo -n "포즈 SVG 확인... "
count=$(find design/character/poses -name "*.svg" 2>/dev/null | wc -l | tr -d ' ')
if [ "$count" -ne 5 ]; then
  echo "❌ FAIL: $count개 (예상: 5개)"
  exit 1
fi
echo "✅ PASS: 5개"

# 3. 시그니처 SVG 3개
echo -n "시그니처 SVG 확인... "
count=$(find design/character/signature -name "*.svg" 2>/dev/null | wc -l | tr -d ' ')
if [ "$count" -ne 3 ]; then
  echo "❌ FAIL: $count개 (예상: 3개)"
  exit 1
fi
echo "✅ PASS: 3개"

# 4. 애니메이션 Lottie JSON 8개
echo -n "애니메이션 JSON 확인... "
count=$(find design/animations -name "*.json" 2>/dev/null | wc -l | tr -d ' ')
if [ "$count" -lt 8 ]; then
  echo "❌ FAIL: $count개 (최소: 8개)"
  exit 1
fi
echo "✅ PASS: ${count}개"

# 5. 파일 크기 확인 (모든 SVG > 500 bytes)
echo -n "파일 크기 확인... "
for file in design/character/*/*.svg; do
  if [ -f "$file" ]; then
    size=$(wc -c < "$file" | tr -d ' ')
    if [ "$size" -lt 500 ]; then
      echo "❌ FAIL: $file 크기 ${size}bytes (최소: 500bytes)"
      exit 1
    fi
  fi
done
echo "✅ PASS: 모든 SVG 크기 적절"

# 6. SVG 내용 검증 (viewBox 존재)
echo -n "SVG 내용 검증... "
for file in design/character/*/*.svg; do
  if [ -f "$file" ]; then
    if ! grep -q "viewBox" "$file"; then
      echo "❌ FAIL: $file에 viewBox 없음"
      exit 1
    fi
  fi
done
echo "✅ PASS: 모든 SVG viewBox 존재"

# 7. 완료 문서 확인
echo -n "완료 문서 확인... "
if [ ! -f "design/DESIGN_WEEK1-2_COMPLETE.md" ]; then
  echo "❌ FAIL: DESIGN_WEEK1-2_COMPLETE.md 없음"
  exit 1
fi
echo "✅ PASS: 완료 문서 존재"

echo ""
echo "🎉 Design Agent 검증 완료!"
echo "   - 표정 10개 ✅"
echo "   - 포즈 5개 ✅"
echo "   - 시그니처 3개 ✅"
echo "   - 애니메이션 ${count}개 ✅"
echo "   - 파일 크기/내용 검증 ✅"
echo ""
exit 0
