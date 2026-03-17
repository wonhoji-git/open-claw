#!/bin/bash
set -euo pipefail

# ── 새 Workspace 추가 헬퍼 ──
# 사용법: ./scripts/add-workspace.sh <workspace-name>
# 예시:   ./scripts/add-workspace.sh new-project

SCRIPT_DIR="$(cd "$(dirname "$0")/.." && pwd)"

if [[ $# -lt 1 ]]; then
  echo "사용법: $0 <workspace-name>"
  echo "예시:   $0 new-project"
  exit 1
fi

WS_NAME="$1"
WS_DIR="$SCRIPT_DIR/workspaces/$WS_NAME"

if [[ -d "$WS_DIR" ]]; then
  echo "오류: workspaces/$WS_NAME 이미 존재합니다."
  exit 1
fi

echo "=== Workspace 생성: $WS_NAME ==="

# 디렉토리 생성
mkdir -p "$WS_DIR/skills"

# AGENTS.md 템플릿
cat > "$WS_DIR/AGENTS.md" << EOF
# ${WS_NAME} Agent Operating Instructions

## 규칙
- 항상 한국어로 응답
- 코드 변경 전 반드시 확인 요청
- 민감 정보 출력 금지

## 우선순위
1. 보안 > 정확성 > 속도
2. 사용자 명시 지시 > 기본 규칙

## 역할
(이 workspace의 역할을 정의하세요)

## 메모리 사용
- 중요 결정사항은 MEMORY.md에 기록
- 일별 작업 로그는 memory/ 디렉토리에 자동 기록
EOF

# IDENTITY.md 템플릿
cat > "$WS_DIR/IDENTITY.md" << EOF
# Agent Identity

## 이름
${WS_NAME}-agent

## 역할 클래스
(역할 클래스를 정의하세요)

## 전문 영역
(이 에이전트의 전문 영역을 정의하세요)
EOF

# TOOLS.md 템플릿
cat > "$WS_DIR/TOOLS.md" << EOF
# Available Tools

## CLI 도구
- git
- pnpm
- docker

## 사용 규칙
- 모든 도구는 Docker 샌드박스 내에서 실행
- 파일 시스템 접근은 workspace 범위로 제한
EOF

# MEMORY.md (빈 파일)
touch "$WS_DIR/MEMORY.md"

echo ""
echo "생성 완료: workspaces/$WS_NAME/"
echo "  - AGENTS.md   (운영 규칙 — 수정 필요)"
echo "  - IDENTITY.md (에이전트 ID — 수정 필요)"
echo "  - TOOLS.md    (도구 목록 — 수정 필요)"
echo "  - MEMORY.md   (빈 파일)"
echo "  - skills/     (스킬 디렉토리)"
echo ""
echo "다음 단계:"
echo "  1. 각 .md 파일의 템플릿을 프로젝트에 맞게 수정"
echo "  2. skills/ 에 SKILL.md 작성"
echo "  3. config/openclaw.json의 agents.list에 에이전트 추가"
echo "  4. ./deploy.sh 실행하여 ~/.openclaw/에 배포"
