# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

OpenClaw deployment configuration for a Mac Mini. This repository is the **source of truth** for all workspace definitions, skills, and configuration. Changes are made here and deployed to `~/.openclaw/` via `deploy.sh`.

OpenClaw is an AI agent automation framework that communicates exclusively through Telegram (personal use) and Slack (company use) channels. All external access is blocked — the gateway binds to loopback only.

## Core Design Principles

- **Channel = Access Boundary**: Telegram (personal life) and Slack (company work) separate life domains. Channels determine "who accesses from where."
- **Workspace = Agent Unit**: Each channel routes to purpose-specific workspaces. 1 workspace = 1 agent = 1 independent context.
- **Repo = Source of Truth**: All workspace/skill/config files live in this repo. `deploy.sh` syncs to `~/.openclaw/`.

## Architecture

```
External (Telegram/Slack servers)
        ↓ outbound polling only
OpenClaw Gateway (port 28891, loopback-only, no TLS)
  ↓ launchd daemon (ai.openclaw.gateway)
  Agent Router
        ↓
Telegram (Personal Boundary)          Slack (Company Boundary)
  ├── personal-agent (J.A.R.V.I.S.)    └── #fect-maintenance
  │   → workspaces/personal/ [default]      → fect-maintenance-agent (orchestrator)
  ├── trading-agent                         → workspaces/fect-maintenance/
  │   → workspaces/trading/                 └─ Team 모드 위임 →
  ├── mvp-agent                                 ├── fect-api-agent → workspaces/fect-api-portal/
  │   → workspaces/mvp-scaffold/                ├── fect-app-agent → workspaces/fect-app-portal/
  └── openclaw-lab-agent                        └── fect-admin-agent → workspaces/fect-app-admin/
      → workspaces/openclaw-lab/
        ↓
  macOS Keychain (secrets) + Workspaces (skills/tools) + Claude API
```

**Key design constraints:**
- No inbound network access — loopback binding + macOS firewall
- Sandbox mode: `off` (Docker 설치 시 `non-main`으로 변경 가능)
- Secrets live in macOS Keychain, `deploy.sh`가 런타임 config에 직접 주입
- User authorization via DM pairing policy (pairing codes, allowlists)
- Agent isolation — no cross-talk between workspaces
- Gateway는 launchd LaunchAgent로 등록되어 재부팅 시 자동 시작

## Agents

| Agent ID | Workspace | Channel | Model (Primary) | Model (Fallback) | Persona |
|----------|-----------|---------|-----------------|-------------------|---------|
| `personal-agent` | `workspaces/personal` | Telegram (account: default) | `claude-opus-4-5` | `claude-sonnet-4-5` | J.A.R.V.I.S. (자비스) |
| `trading-agent` | `workspaces/trading` | Telegram (account: trading) | `claude-opus-4-5` | `claude-sonnet-4-5` | trading-specialist |
| `fect-maintenance-agent` | `workspaces/fect-maintenance` | Slack (#fect-maintenance) | `claude-sonnet-4-5` | `claude-haiku-4-5` | orchestrator |
| `fect-api-agent` | `workspaces/fect-api-portal` | Slack (Team 위임) | `claude-sonnet-4-5` | `claude-haiku-4-5` | - |
| `fect-app-agent` | `workspaces/fect-app-portal` | Slack (Team 위임) | `claude-sonnet-4-5` | `claude-haiku-4-5` | - |
| `fect-admin-agent` | `workspaces/fect-app-admin` | Slack (Team 위임) | `claude-sonnet-4-5` | `claude-haiku-4-5` | - |
| `mvp-agent` | `workspaces/mvp-scaffold` | Telegram (account: mvp) | `claude-sonnet-4-5` | `claude-haiku-4-5` | orchestrator (Agent Teams) |
| `openclaw-lab-agent` | `workspaces/openclaw-lab` | Telegram (account: lab) | `claude-opus-4-5` | `claude-sonnet-4-5` | researcher / code-analyst |

## Trading Bot (운용 현황)

Trading 워크스페이스는 **김직선 WB 전략** 기반의 선물 트레이딩 자동화 시스템으로, 데모 계좌에서 실거래 운용 중입니다.

**핵심 전략: "더캔이지추격깨"**
| 요소 | 의미 | 설명 |
|------|------|------|
| 더 | Double Bollinger | BB1(20,2σ close) + BB2(4,4σ open) |
| 캔 | Candle | Hammer/Doji 패턴 인식 |
| 이 | 이동평균 | 20 EMA + 120 EMA |
| 지 | 지지/저항 | Volume Profile + 이전 저점 |
| 추 | 추세 | 1차 추세 방향 (최우선) |
| 격 | 격차(이격도) | 이평선 대비 3% 이격 |
| 깨 | 돌파 | 고/저점 돌파 |

**시스템 구성:**
- **TradingView**: Pine Script 지표 (v4) → 웹훅 시그널 발생
- **Webhook Server**: Node.js (port 3000) → 시그널 수신/검증 (R:R ≥ 1:3)
- **MT5 Connector**: Windows 11 ARM (UTM VM) + Infinox 데모 계좌 ($10,000)
- **KTR 포지션 사이징**: 종목별 (NAS100, GOLD, BTC, OIL) 로트 자동 계산
- **지원 종목**: NAS100, XAUUSD, BTCUSD, US30, US2000

**리스크 관리:**
- 단일 포지션 최대 10%, 일일 최대 손실 5%, 레버리지 상한 5x
- 동시 오픈 포지션 최대 3개, 거래 전 반드시 사용자 승인
- R:R 목표 비율 1:5 (김직선 전략 기준)

## Repository Structure

```
open_claw/
├── CLAUDE.md                              # This file
├── OPENCLAW_SETUP_STRATEGY.md             # Full setup/config strategy (Korean)
├── .gitignore
├── deploy.sh                              # Deploy to ~/.openclaw/ + 런타임 config 자동 적용
├── scripts/
│   └── add-workspace.sh                   # New workspace scaffolding helper
├── config/
│   └── openclaw.json                      # Main config (소스 템플릿, ${keychain:...} 참조)
└── workspaces/
    ├── _shared/                           # Common files (copied to each workspace)
    │   ├── SOUL.md                        # Agent persona (기본)
    │   └── USER.md                        # User profile
    ├── trading/                           # Futures trading automation (데모 실거래 운용 중)
    │   ├── AGENTS.md, IDENTITY.md, TOOLS.md, MEMORY.md
    │   ├── skills/ (exchange-api, technical-analysis, portfolio-monitor)
    │   ├── src/                              # 트레이딩 봇 구현 코드
    │   │   ├── bot/trading_bot.py            # 코어 트레이딩 봇
    │   │   ├── strategy/detector.py          # 김직선 WB 전략 패턴 감지
    │   │   ├── mt5/mt5_connector.py          # MT5 연동 (Windows)
    │   │   ├── trading/position_manager.py   # 포지션 관리
    │   │   ├── analysis/ktr_position_calc.py # KTR 포지션 사이징
    │   │   ├── server/webhook-server.js      # TradingView 웹훅 서버
    │   │   ├── indicators/                   # Pine Script 지표 (v1-v4)
    │   │   ├── backtest/                     # 백테스트 엔진
    │   │   └── data/                         # OHLCV 테스트 데이터
    │   ├── 김직선_전략/                       # 전략 분석 문서 (23개 영상 트랜스크립트)
    │   ├── config/                           # MT5 인증 정보 (암호화)
    │   ├── docs/                             # 셋업 가이드 (UTM, TradingView, VPS)
    │   └── scripts/                          # 자동화 스크립트
    ├── personal/                          # Personal task automation (J.A.R.V.I.S.)
    │   ├── AGENTS.md, IDENTITY.md, TOOLS.md, MEMORY.md
    │   └── skills/ (task-automation, project-helper)
    ├── fect-api-portal/                   # NestJS API maintenance
    │   ├── AGENTS.md, IDENTITY.md, TOOLS.md, MEMORY.md
    │   └── skills/ (api-dev, api-test, api-deploy)
    ├── fect-app-portal/                   # Next.js frontend maintenance
    │   ├── AGENTS.md, IDENTITY.md, TOOLS.md, MEMORY.md
    │   └── skills/ (app-dev, app-test, app-deploy)
    ├── fect-app-admin/                    # Admin panel maintenance
    │   ├── AGENTS.md, IDENTITY.md, TOOLS.md, MEMORY.md
    │   └── skills/ (admin-dev, admin-test, admin-deploy)
    ├── mvp-scaffold/                      # MVP project scaffolding (Agent Teams orchestrator)
    │   ├── AGENTS.md, IDENTITY.md, TOOLS.md, MEMORY.md
    │   └── skills/ (project-scaffold, boilerplate, stack-setup,
    │                project-analysis, team-delegation, team-orchestration, progress-tracking)
    ├── openclaw-lab/                      # OpenClaw source code analysis (read-only researcher)
    │   ├── AGENTS.md, IDENTITY.md, TOOLS.md, MEMORY.md
    │   └── skills/ (codebase-analysis, pattern-extraction, agent-design-review, learning-journal)
    └── fect-maintenance/                  # Maintenance orchestrator
        ├── AGENTS.md, IDENTITY.md, TOOLS.md, MEMORY.md
        └── skills/ (task-analysis, task-delegation, progress-tracking, team-orchestration)
```

## Deployment

```bash
# Deploy repo → ~/.openclaw/ + 런타임 config 자동 적용 (봇 토큰, 모델명)
./deploy.sh

# Force overwrite (including MEMORY.md)
./deploy.sh --force

# Add a new workspace
./scripts/add-workspace.sh <workspace-name>
```

**`deploy.sh` 동작 (7단계):**
1. 기본 디렉토리 생성 (`~/.openclaw/{credentials,certs,logs,agents}`, 퍼미션 700)
2. 설정 파일 동기화 (`config/openclaw.json` → `~/.openclaw/openclaw.json`)
3. Workspace 동기화 (AGENTS.md, IDENTITY.md, TOOLS.md + 공유 파일 + 스킬)
   - MEMORY.md는 기존 파일 보존 (`--force` 시 덮어쓰기)
   - `_shared/` → 각 워크스페이스에 SOUL.md, USER.md 복사
4. 에이전트 세션 디렉토리 생성 (`agents/<agentId>/sessions/`)
5. 퍼미션 최종 확인 (credentials/, certs/ → 700)
6. 검증 (필수 파일 존재 확인)
7. **런타임 config 자동 적용** (`openclaw config set`):
   - Telegram 봇 토큰: `channels.telegram.botToken` + 각 account별 `botToken`
   - Slack 봇/앱 토큰: `channels.slack.botToken`, `channels.slack.appToken`
   - Slack 활성화: `channels.slack.enabled = true` (토큰 존재 시)
   - Slack 바인딩 peer ID: `bindings[4].match.peer.id` (#fect-maintenance 채널 ID)
   - 게이트웨이 인증 토큰: `gateway.auth.token`
   - Agent Teams 환경변수: launchd plist에 `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1` 추가
   - **Telegram 바인딩은 accountId만 사용** — peer ID 주입 불필요

> **주의**: `config/openclaw.json`은 소스 템플릿이며 `${keychain:...}` 변수를 포함합니다.
> 이 변수는 OpenClaw 런타임에서 치환되지 않으므로, `deploy.sh`의 Step 7에서 `openclaw config set`으로 실제 값을 직접 주입합니다.

## Authentication

- **인증 방식**: Claude Max 구독 → `claude setup-token` → OpenClaw setup-token
- **Auth profile 경로**: `~/.openclaw/agents/<agentId>/agent/auth-profiles.json`
- **토큰 형식**: `sk-ant-oat01-...` (OAuth Access Token)
- **토큰 갱신**: setup-token 만료 시 `openclaw models auth setup-token --provider anthropic` 재실행

```bash
# 인증 설정 (최초 1회 또는 토큰 만료 시)
claude setup-token                                          # Claude CLI에서 토큰 생성
openclaw models auth setup-token --provider anthropic       # OpenClaw에 토큰 등록

# 인증 상태 확인
openclaw models status
```

## Gateway Service (launchd)

게이트웨이는 macOS LaunchAgent로 등록되어 재부팅 시 자동 시작됩니다.

| 항목 | 값 |
|------|-----|
| Service name | `ai.openclaw.gateway` |
| Plist | `~/Library/LaunchAgents/ai.openclaw.gateway.plist` |
| Port | 28891 (loopback only) |
| Logs | `~/.openclaw/logs/openclaw.log` |
| Dashboard | `http://127.0.0.1:28891/` |

```bash
# 데몬 관리
openclaw daemon status                    # 상태 확인
openclaw daemon restart                   # 재시작
openclaw daemon stop                      # 중지
openclaw daemon start                     # 시작
openclaw daemon install --port 28891      # 재설치
openclaw daemon uninstall                 # 제거
```

## Key Paths (Runtime)

| Path | Purpose |
|------|---------|
| `~/.openclaw/openclaw.json` | Main OpenClaw config (JSON5, deployed from `config/`) |
| `~/.openclaw/workspaces/` | Multi-workspace root (deployed from `workspaces/`) |
| `~/.openclaw/workspaces/<name>/` | Agent workspace: AGENTS.md, SOUL.md, USER.md, IDENTITY.md, TOOLS.md, MEMORY.md |
| `~/.openclaw/workspaces/<name>/skills/` | Workspace-specific skill definitions (SKILL.md with YAML frontmatter) |
| `~/.openclaw/workspaces/<name>/memory/` | Daily memory logs (YYYY-MM-DD.md, created at runtime) |
| `~/.openclaw/agents/<id>/agent/auth-profiles.json` | Per-agent auth profiles (OAuth token) |
| `~/.openclaw/credentials/` | Encrypted credentials (chmod 700) |
| `~/.openclaw/certs/` | TLS certificates (chmod 700, 현재 미사용 — TLS off) |
| `~/.openclaw/logs/` | Application logs (openclaw.log, gateway.log, gateway.err.log) |
| `~/.openclaw/agents/` | Per-agent state and session storage |
| `~/.openclaw/subagents/` | Agent Teams 서브에이전트 상태 |
| `~/.openclaw/telegram/` | Telegram 클라이언트 상태 |
| `~/.openclaw/media/` | 미디어 저장소 (browser, inbound) |
| `~/.openclaw/cron/` | 크론 작업 스케줄링 |
| `~/Library/LaunchAgents/ai.openclaw.gateway.plist` | Gateway launchd service |

## Common Commands

```bash
# Installation
pnpm add -g openclaw@latest
openclaw daemon install --port 28891

# Deploy & restart
./deploy.sh && openclaw daemon restart

# Status and diagnostics
openclaw status
openclaw doctor
openclaw security audit --deep

# Channel management
openclaw channels list

# Pairing (user authorization)
openclaw pairing list
openclaw pairing approve telegram <code>
openclaw pairing approve slack <code>
openclaw pairing revoke telegram <user_id>

# Model management
openclaw models list
openclaw models status
openclaw models auth setup-token --provider anthropic

# Skills
openclaw skills list
openclaw skills reload

# Logs
openclaw logs --follow
```

## Channel → Agent Routing

라우팅은 `bindings[]` 배열로 결정됩니다.

**Match resolution order**: `peer → guildId → teamId → exact accountId → wildcard accountId → default agent`

- **Telegram** (personal access boundary — accountId 기반 라우팅):
  - `@wonhoji_personal_bot` (account: `default`) → `personal-agent` (J.A.R.V.I.S.)
  - `@wonhoji_trading_bot` (account: `trading`) → `trading-agent`
  - `@wonhoji_mvp_bot` (account: `mvp`) → `mvp-agent`
  - `@wonhoji_lab_bot` (account: `lab`) → `openclaw-lab-agent`
- **Slack** (company access boundary — peer 기반 라우팅):
  - `#fect-maintenance` → `fect-maintenance-agent` (orchestrator, `requireMention: false`)
  - `fect-api-agent`, `fect-app-agent`, `fect-admin-agent` → 직접 Slack 바인딩 없음
    - `fect-maintenance-agent`가 Agent Teams 프레임워크로 작업 위임 (Team 모드)

> **중요**: Telegram 멀티 계정에서는 바인딩에 `peer` 필드를 사용하지 않습니다.
> `peer`를 넣으면 peer-level 매칭이 accountId보다 우선하여, 첫 번째 바인딩에 모든 메시지가 라우팅됩니다.
> Telegram 봇별 에이전트 분리는 반드시 `accountId`만으로 해야 합니다.

## Telegram Bots

| 항목 | Personal Bot | Trading Bot | MVP Bot | Lab Bot |
|------|-------------|-------------|---------|---------|
| Bot username | `@wonhoji_personal_bot` | `@wonhoji_trading_bot` | `@wonhoji_mvp_bot` | `@wonhoji_lab_bot` |
| Account ID | `default` | `trading` | `mvp` | `lab` |
| Agent | `personal-agent` | `trading-agent` | `mvp-agent` | `openclaw-lab-agent` |
| Keychain key (token) | `TELEGRAM_BOT_TOKEN` | `TELEGRAM_BOT_TOKEN_TRADING` | `TELEGRAM_BOT_TOKEN_MVP` | `TELEGRAM_BOT_TOKEN_LAB` |
| DM policy | `pairing` | `pairing` | `pairing` | `pairing` |
| Group policy | `allowlist` + `requireMention` | `allowlist` + `requireMention` | `allowlist` + `requireMention` | `allowlist` + `requireMention` |
| Group Privacy | **ON** (BotFather에서 설정) | **ON** | **ON** | **ON** |

> **Group Privacy**: 반드시 ON으로 설정해야 합니다. OFF면 봇이 그룹의 모든 메시지를 수신하여
> 다른 봇 멘션 메시지까지 처리하게 됩니다. BotFather → /mybots → Bot Settings → Group Privacy → Turn on

## Keychain Secrets

```bash
# 등록된 시크릿 목록
security find-generic-password -a openclaw -s TELEGRAM_BOT_TOKEN            # Personal 봇 토큰
security find-generic-password -a openclaw -s TELEGRAM_BOT_TOKEN_TRADING    # Trading 봇 토큰
security find-generic-password -a openclaw -s TELEGRAM_BOT_TOKEN_MVP        # MVP 봇 토큰
security find-generic-password -a openclaw -s TELEGRAM_BOT_TOKEN_LAB        # Lab 봇 토큰
security find-generic-password -a openclaw -s SLACK_BOT_TOKEN               # Slack 봇 토큰 (xoxb-...)
security find-generic-password -a openclaw -s SLACK_APP_TOKEN               # Slack 앱 토큰 (xapp-...)
security find-generic-password -a openclaw -s SLACK_CHANNEL_FECT_MAINTENANCE # #fect-maintenance 채널 ID
security find-generic-password -a openclaw -s GATEWAY_AUTH_TOKEN             # 게이트웨이 인증 토큰
security find-generic-password -a openclaw -s EXCHANGE_API_KEY              # 거래소 API 키 (trading)
security find-generic-password -a openclaw -s EXCHANGE_SECRET_KEY           # 거래소 시크릿 키 (trading)
security find-generic-password -a openclaw -s GITHUB_TOKEN                  # GitHub 토큰 (fect 워크스페이스)

# 시크릿 등록
security add-generic-password -a openclaw -s KEY_NAME -w "value"

# 시크릿 업데이트 (기존 값 삭제 후 재등록)
security delete-generic-password -a openclaw -s KEY_NAME
security add-generic-password -a openclaw -s KEY_NAME -w "new_value"
```

## Configuration Conventions

- Config uses JSON5 (supports comments and trailing commas)
- 소스 config(`config/openclaw.json`)는 `${keychain:VARIABLE_NAME}` 템플릿 사용
- 런타임 config는 `deploy.sh` Step 7 또는 `openclaw config set`으로 실제 값 주입
- Gateway runs on custom port **28891** (not default 18789)
- Gateway TLS: **off** (loopback 전용이므로 불필요. `wss/ws` 프로토콜 불일치로 CLI RPC probe 실패 방지)
- Agent model: `anthropic/claude-opus-4-5` (Telegram) / `anthropic/claude-sonnet-4-5` (Slack)
- Max concurrency: 4 sessions per agent, 8 subagents

## Requirements

- Node.js 22+ (현재 24.11.1)
- pnpm
- Docker (optional, sandbox mode)
- macOS (Keychain integration, launchd)
- Claude Max 구독 (setup-token 인증)

## Adding a New Telegram Bot (새 봇 추가 가이드)

새 Telegram 봇을 추가하고 별도 에이전트에 연결하는 절차:

### 1. BotFather에서 봇 생성
```
/newbot → 봇 이름 입력 → 토큰 복사
/mybots → Bot Settings → Group Privacy → Turn on
```

### 2. Keychain에 토큰 등록
```bash
security add-generic-password -a openclaw -s TELEGRAM_BOT_TOKEN_<NAME> -w "<bot_token>"
```

### 3. 소스 config 수정 (`config/openclaw.json`)

**3a. agents.list에 에이전트 추가:**
```json5
{ "id": "<name>-agent", "name": "...", "workspace": "~/.openclaw/workspaces/<name>", "model": { ... } }
```

**3b. channels.telegram.accounts에 계정 추가:**
```json5
"<name>": {
  "name": "<Bot Name>",
  "enabled": true,
  "dmPolicy": "pairing",
  "botToken": "${keychain:TELEGRAM_BOT_TOKEN_<NAME>}",
  "groupPolicy": "allowlist",
  "groups": { "*": { "requireMention": true } },
  "streamMode": "partial"
}
```

**3c. bindings에 바인딩 추가 (accountId만 사용, peer 금지):**
```json5
{ "agentId": "<name>-agent", "match": { "channel": "telegram", "accountId": "<name>" } }
```

### 4. deploy.sh 수정

**4a. 봇 토큰 주입 블록 추가:**
```bash
TG_TOKEN_<NAME>=$(security find-generic-password -a openclaw -s TELEGRAM_BOT_TOKEN_<NAME> -w 2>/dev/null || true)
if [[ -n "$TG_TOKEN_<NAME>" ]]; then
  $OC config set channels.telegram.accounts.<name>.botToken "$TG_TOKEN_<NAME>" 2>/dev/null \
    && echo "  -> channels.telegram.accounts.<name>.botToken" \
    || echo "  [WARN] <name> 봇 토큰 설정 실패"
else
  echo "  [SKIP] TELEGRAM_BOT_TOKEN_<NAME>이 Keychain에 없습니다"
fi
```

**4b. Slack 바인딩 인덱스 업데이트** (Telegram 바인딩 수가 늘어나므로):
```bash
# bindings[N] = 새 에이전트 (N = Telegram 바인딩 수)
# Slack 바인딩 시작 인덱스 = Telegram 바인딩 수
```

### 5. Workspace 생성
```bash
./scripts/add-workspace.sh <name>
```

### 6. 배포 및 테스트
```bash
./deploy.sh && openclaw daemon restart
openclaw agents list --bindings    # 라우팅 확인
```

### 주의사항
- **바인딩에 `peer` 필드 사용 금지**: Telegram 멀티 계정에서 peer를 넣으면 peer-level 매칭이 우선하여 라우팅이 깨짐
- **Group Privacy 반드시 ON**: OFF면 그룹의 모든 메시지를 수신하여 다른 봇 멘션까지 처리함
- **deploy.sh 실행 시 Slack 바인딩 인덱스 확인**: Telegram 바인딩 수가 변경되면 Slack 인덱스도 조정 필요
