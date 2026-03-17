#!/bin/bash
set -euo pipefail

# ── OpenClaw 배포 스크립트 ──
# 리포(open_claw/)를 ~/.openclaw/에 동기화합니다.
# 사용법: ./deploy.sh [--force]

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
TARGET_DIR="$HOME/.openclaw"
FORCE=false

if [[ "${1:-}" == "--force" ]]; then
  FORCE=true
fi

echo "=== OpenClaw 배포 ==="
echo "소스: $SCRIPT_DIR"
echo "대상: $TARGET_DIR"
echo ""

# ── 1. 대상 디렉토리 생성 ──
echo "[1/6] 기본 디렉토리 생성..."
mkdir -p "$TARGET_DIR"/{credentials,certs,logs,agents}
chmod 700 "$TARGET_DIR/credentials"
chmod 700 "$TARGET_DIR/certs"

# ── 2. 설정 파일 동기화 ──
echo "[2/6] 설정 파일 동기화..."
cp "$SCRIPT_DIR/config/openclaw.json" "$TARGET_DIR/openclaw.json"
echo "  -> openclaw.json"

# ── 3. Workspace 동기화 ──
echo "[3/6] Workspace 동기화..."
WORKSPACES=(trading personal fect-api-portal fect-app-portal fect-app-admin mvp-scaffold openclaw-lab fect-maintenance)

for ws in "${WORKSPACES[@]}"; do
  ws_src="$SCRIPT_DIR/workspaces/$ws"
  ws_dst="$TARGET_DIR/workspaces/$ws"

  mkdir -p "$ws_dst"/{skills,memory}

  # 부트스트랩 파일 동기화 (MEMORY.md는 보존)
  for file in AGENTS.md IDENTITY.md TOOLS.md; do
    if [[ -f "$ws_src/$file" ]]; then
      cp "$ws_src/$file" "$ws_dst/$file"
    fi
  done

  # MEMORY.md: 기존 파일 보존, 없으면 생성
  if [[ ! -f "$ws_dst/MEMORY.md" ]] || [[ "$FORCE" == true ]]; then
    cp "$ws_src/MEMORY.md" "$ws_dst/MEMORY.md"
  fi

  # _shared/ 공통 파일 복사 (SOUL.md, USER.md)
  for shared in SOUL.md USER.md; do
    if [[ -f "$SCRIPT_DIR/workspaces/_shared/$shared" ]]; then
      cp "$SCRIPT_DIR/workspaces/_shared/$shared" "$ws_dst/$shared"
    fi
  done

  # 스킬 동기화
  if [[ -d "$ws_src/skills" ]]; then
    for skill_dir in "$ws_src"/skills/*/; do
      if [[ -d "$skill_dir" ]]; then
        skill_name="$(basename "$skill_dir")"
        mkdir -p "$ws_dst/skills/$skill_name"
        if [[ -f "$skill_dir/SKILL.md" ]]; then
          cp "$skill_dir/SKILL.md" "$ws_dst/skills/$skill_name/SKILL.md"
        fi
      fi
    done
  fi

  echo "  -> workspaces/$ws"
done

# ── 4. 에이전트 세션 디렉토리 생성 ──
echo "[4/6] 에이전트 세션 디렉토리 생성..."
AGENTS=(personal-agent trading-agent fect-api-agent fect-app-agent fect-admin-agent mvp-agent openclaw-lab-agent fect-maintenance-agent)
for agent in "${AGENTS[@]}"; do
  mkdir -p "$TARGET_DIR/agents/$agent/sessions"
  echo "  -> agents/$agent/sessions"
done

# ── 5. 퍼미션 최종 확인 ──
echo "[5/6] 퍼미션 설정..."
chmod 700 "$TARGET_DIR/credentials"
chmod 700 "$TARGET_DIR/certs"

# ── 6. 검증 ──
echo "[6/6] 검증..."
errors=0

for ws in "${WORKSPACES[@]}"; do
  ws_dst="$TARGET_DIR/workspaces/$ws"
  for file in AGENTS.md IDENTITY.md TOOLS.md MEMORY.md SOUL.md USER.md; do
    if [[ ! -f "$ws_dst/$file" ]]; then
      echo "  [WARN] 누락: workspaces/$ws/$file"
      errors=$((errors + 1))
    fi
  done
  if [[ ! -d "$ws_dst/skills" ]]; then
    echo "  [WARN] 누락: workspaces/$ws/skills/"
    errors=$((errors + 1))
  fi
done

if [[ ! -f "$TARGET_DIR/openclaw.json" ]]; then
  echo "  [WARN] 누락: openclaw.json"
  errors=$((errors + 1))
fi

echo ""
if [[ $errors -eq 0 ]]; then
  echo "=== 배포 완료 (오류 없음) ==="
else
  echo "=== 배포 완료 ($errors개 경고) ==="
fi

# ── 7. 런타임 설정 적용 (openclaw config set) ──
# 소스 config(config/openclaw.json)에서 ${keychain:...} 변수는 OpenClaw 런타임에서 치환되지 않으므로
# 여기서 실제 값을 직접 주입합니다.
# 모델 설정은 소스 config의 값을 그대로 사용하므로 별도 주입하지 않습니다.
echo ""
echo "[7/7] 런타임 설정 적용..."

OPENCLAW_BIN="${PNPM_HOME:-$HOME/Library/pnpm}/openclaw"
if ! command -v openclaw &>/dev/null && [[ ! -x "$OPENCLAW_BIN" ]]; then
  echo "  [SKIP] openclaw CLI를 찾을 수 없습니다. 수동으로 config set을 실행하세요."
else
  OC="${OPENCLAW_BIN}"
  command -v openclaw &>/dev/null && OC="openclaw"

  # ── 채널 토큰 주입 ──

  # Telegram 봇 토큰 (Personal - default account)
  TG_TOKEN=$(security find-generic-password -a openclaw -s TELEGRAM_BOT_TOKEN -w 2>/dev/null || true)
  if [[ -n "$TG_TOKEN" ]]; then
    $OC config set channels.telegram.botToken "$TG_TOKEN" 2>/dev/null && echo "  -> channels.telegram.botToken" || echo "  [WARN] Telegram 봇 토큰 설정 실패"
    $OC config set channels.telegram.accounts.default.botToken "$TG_TOKEN" 2>/dev/null && echo "  -> channels.telegram.accounts.default.botToken" || echo "  [WARN] Telegram default account 토큰 설정 실패"
  else
    echo "  [SKIP] TELEGRAM_BOT_TOKEN이 Keychain에 없습니다"
  fi

  # Telegram 봇 토큰 (Trading account)
  TG_TOKEN_TRADING=$(security find-generic-password -a openclaw -s TELEGRAM_BOT_TOKEN_TRADING -w 2>/dev/null || true)
  if [[ -n "$TG_TOKEN_TRADING" ]]; then
    $OC config set channels.telegram.accounts.trading.botToken "$TG_TOKEN_TRADING" 2>/dev/null && echo "  -> channels.telegram.accounts.trading.botToken" || echo "  [WARN] Trading 봇 토큰 설정 실패"
  else
    echo "  [SKIP] TELEGRAM_BOT_TOKEN_TRADING이 Keychain에 없습니다"
  fi

  # Telegram 봇 토큰 (MVP account)
  TG_TOKEN_MVP=$(security find-generic-password -a openclaw -s TELEGRAM_BOT_TOKEN_MVP -w 2>/dev/null || true)
  if [[ -n "$TG_TOKEN_MVP" ]]; then
    $OC config set channels.telegram.accounts.mvp.botToken "$TG_TOKEN_MVP" 2>/dev/null && echo "  -> channels.telegram.accounts.mvp.botToken" || echo "  [WARN] MVP 봇 토큰 설정 실패"
  else
    echo "  [SKIP] TELEGRAM_BOT_TOKEN_MVP이 Keychain에 없습니다"
  fi

  # Telegram 봇 토큰 (Lab account)
  TG_TOKEN_LAB=$(security find-generic-password -a openclaw -s TELEGRAM_BOT_TOKEN_LAB -w 2>/dev/null || true)
  if [[ -n "$TG_TOKEN_LAB" ]]; then
    $OC config set channels.telegram.accounts.lab.botToken "$TG_TOKEN_LAB" 2>/dev/null && echo "  -> channels.telegram.accounts.lab.botToken" || echo "  [WARN] Lab 봇 토큰 설정 실패"
  else
    echo "  [SKIP] TELEGRAM_BOT_TOKEN_LAB이 Keychain에 없습니다"
  fi

  # ── Telegram 바인딩: peer 주입 불필요 ──
  # Telegram 멀티 계정은 accountId만으로 라우팅 (peer 사용 금지)
  # bindings[0] = trading-agent (accountId=trading)
  # bindings[1] = personal-agent (accountId=default)
  # bindings[2] = mvp-agent (accountId=mvp)
  # bindings[3] = openclaw-lab-agent (accountId=lab)

  # ── Slack 토큰 주입 ──
  SLACK_BOT=$(security find-generic-password -a openclaw -s SLACK_BOT_TOKEN -w 2>/dev/null || true)
  if [[ -n "$SLACK_BOT" ]]; then
    $OC config set channels.slack.botToken "$SLACK_BOT" 2>/dev/null && echo "  -> channels.slack.botToken" || echo "  [WARN] Slack 봇 토큰 설정 실패"
  else
    echo "  [SKIP] SLACK_BOT_TOKEN이 Keychain에 없습니다"
  fi

  SLACK_APP=$(security find-generic-password -a openclaw -s SLACK_APP_TOKEN -w 2>/dev/null || true)
  if [[ -n "$SLACK_APP" ]]; then
    $OC config set channels.slack.appToken "$SLACK_APP" 2>/dev/null && echo "  -> channels.slack.appToken" || echo "  [WARN] Slack 앱 토큰 설정 실패"
  else
    echo "  [SKIP] SLACK_APP_TOKEN이 Keychain에 없습니다"
  fi

  # ── Slack 활성화 (토큰이 모두 존재하면 자동 활성화) ──
  if [[ -n "$SLACK_BOT" && -n "$SLACK_APP" ]]; then
    $OC config set channels.slack.enabled true 2>/dev/null && echo "  -> channels.slack.enabled = true" || echo "  [WARN] Slack 활성화 설정 실패"
  else
    echo "  [SKIP] Slack 토큰 미등록 — 비활성 유지"
  fi

  # ── Slack 바인딩 peer ID 주입 ──
  # bindings[4] = fect-maintenance-agent (유일한 Slack 바인딩, Telegram 바인딩 4개 뒤)
  FECT_MAINT_CH=$(security find-generic-password -a openclaw -s SLACK_CHANNEL_FECT_MAINTENANCE -w 2>/dev/null || true)
  if [[ -n "$FECT_MAINT_CH" ]]; then
    $OC config set "bindings[4].match.peer.id" "$FECT_MAINT_CH" 2>/dev/null && echo "  -> bindings[4].match.peer.id (fect-maintenance)" || echo "  [WARN] fect-maintenance channel ID 설정 실패"
  else
    echo "  [SKIP] SLACK_CHANNEL_FECT_MAINTENANCE이 Keychain에 없습니다"
  fi

  # ── 게이트웨이 인증 토큰 주입 ──
  GW_TOKEN=$(security find-generic-password -a openclaw -s GATEWAY_AUTH_TOKEN -w 2>/dev/null || true)
  if [[ -n "$GW_TOKEN" ]]; then
    $OC config set gateway.auth.token "$GW_TOKEN" 2>/dev/null && echo "  -> gateway.auth.token" || echo "  [WARN] 게이트웨이 인증 토큰 설정 실패"
  else
    echo "  [SKIP] GATEWAY_AUTH_TOKEN이 Keychain에 없습니다"
  fi

  # ── Agent Teams 환경변수 (launchd plist) ──
  PLIST="$HOME/Library/LaunchAgents/ai.openclaw.gateway.plist"
  if [[ -f "$PLIST" ]]; then
    if ! /usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS" "$PLIST" &>/dev/null; then
      /usr/libexec/PlistBuddy -c "Add :EnvironmentVariables:CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS string 1" "$PLIST" \
        && echo "  -> launchd: CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1" \
        || echo "  [WARN] launchd plist 환경변수 추가 실패"
    else
      echo "  -> launchd: CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1 (already set)"
    fi
  else
    echo "  [SKIP] launchd plist 없음 — 수동 설정 필요"
  fi
fi

echo ""
echo "=== 설정 완료 ==="
echo ""
echo "다음 단계:"
echo "  openclaw daemon restart"
