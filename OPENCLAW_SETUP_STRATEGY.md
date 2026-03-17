# OpenClaw 설치 및 구성 전략

## 개요

맥미니에서 OpenClaw를 안전하게 운영하기 위한 종합 구성 전략입니다.

### 핵심 설계 원칙

- **채널 = 접근 경계**: Telegram(개인 생활)과 Slack(회사 업무)으로 생활 영역을 분리합니다. 채널은 "누가, 어디서 접근하는가"를 결정합니다.
- **Workspace = 에이전트 단위**: 각 채널 아래에서 용도별 workspace가 독립된 에이전트로 동작합니다. 1 workspace = 1 에이전트 = 1 독립 컨텍스트입니다.
- **외부 접근 차단**: 모든 외부 접근은 오직 Telegram/Slack 채널을 통해서만 가능합니다.

### 운영 구조

```
Telegram (개인 접근 경계)
  ├── trading-agent        → workspaces/trading/          선물투자 자동화 시스템
  ├── personal-agent       → workspaces/personal/         개인 업무 자동화 봇
  └── (추후 확장 가능)

Slack (회사 접근 경계)
  ├── fect-api-agent       → workspaces/fect-api-portal/  fect-api-portal 유지보수
  ├── fect-app-agent       → workspaces/fect-app-portal/  fect-app-portal 유지보수
  ├── fect-admin-agent     → workspaces/fect-app-admin/   fect-app-admin 유지보수
  ├── mvp-agent            → workspaces/mvp-scaffold/     MVP 신규 프로젝트 자동화
  └── (추후 확장 가능)
```

---

## 1. 시스템 요구사항

### 하드웨어
- Mac Mini (모든 자원 활용)
- 충분한 스토리지 (workspace 및 로그용)

### 소프트웨어
- Node.js 22 이상
- pnpm 또는 npm
- Docker (샌드박스 모드용)

---

## 2. 설치 절차

### 2.1 Node.js 설치 (22+)
```bash
# Homebrew로 Node.js 22 설치
brew install node@22

# 또는 nvm 사용
nvm install 22
nvm use 22
```

### 2.2 OpenClaw 설치
```bash
# 글로벌 설치
pnpm add -g openclaw@latest

# 온보딩 위저드 실행 (데몬 설치 포함)
openclaw onboard --install-daemon
```

---

## 3. Workspace 구성

> **참고**: 설정 파일(`openclaw.json`)은 JSON5 형식으로, 주석(`//`)과 trailing comma를 지원합니다.
> 스키마 검증이 엄격하게 적용되어 잘못된 키나 타입이 있으면 게이트웨이가 시작을 거부합니다.

### 3.1 핵심 설계 원칙

OpenClaw에서 workspace는 에이전트의 독립된 실행 단위입니다.

| 개념 | 역할 | 비유 |
|------|------|------|
| 채널 (Telegram/Slack) | 접근 경계 — "어디서 접근하는가" | 건물 입구 |
| Workspace | 에이전트 단위 — "무엇을 하는가" | 독립된 사무실 |

**1 workspace = 1 에이전트 = 1 독립 컨텍스트**

각 workspace는 다음을 독립적으로 가집니다:
- 부트스트랩 파일 (AGENTS.md, SOUL.md, USER.md, IDENTITY.md 등)
- 스킬 디렉토리 (`skills/`)
- 메모리 시스템 (`MEMORY.md`, `memory/`)
- 세션 저장소 (`~/.openclaw/agents/<agentId>/sessions/`)

workspace 간 상태는 공유되지 않으며, 명시적으로 활성화하지 않는 한 cross-talk이 발생하지 않습니다.

### 3.2 디렉토리 구조

```
~/.openclaw/
├── openclaw.json                    # 메인 설정 파일 (JSON5)
├── workspaces/                      # 다중 workspace (에이전트별 독립)
│   ├── trading/                     # 선물투자 자동화 시스템
│   │   ├── AGENTS.md                # 거래 규칙, 리스크 관리 지침
│   │   ├── SOUL.md
│   │   ├── USER.md
│   │   ├── IDENTITY.md
│   │   ├── TOOLS.md
│   │   ├── HEARTBEAT.md
│   │   ├── BOOT.md
│   │   ├── MEMORY.md
│   │   ├── memory/
│   │   │   └── YYYY-MM-DD.md
│   │   └── skills/
│   │       ├── exchange-api/
│   │       │   └── SKILL.md
│   │       ├── technical-analysis/
│   │       │   └── SKILL.md
│   │       └── portfolio-monitor/
│   │           └── SKILL.md
│   ├── personal/                    # 개인 업무 자동화
│   │   ├── AGENTS.md
│   │   ├── SOUL.md, USER.md, IDENTITY.md ...
│   │   ├── MEMORY.md
│   │   ├── memory/
│   │   └── skills/
│   ├── fect-api-portal/             # fect-api-portal 유지보수
│   │   ├── AGENTS.md                # 코드베이스 컨텍스트, 코딩 컨벤션
│   │   ├── SOUL.md, USER.md, IDENTITY.md ...
│   │   ├── MEMORY.md
│   │   ├── memory/
│   │   └── skills/
│   │       ├── api-dev/
│   │       │   └── SKILL.md
│   │       ├── api-test/
│   │       │   └── SKILL.md
│   │       └── api-deploy/
│   │           └── SKILL.md
│   ├── fect-app-portal/             # fect-app-portal 유지보수
│   │   ├── AGENTS.md
│   │   └── ... (동일 구조)
│   ├── fect-app-admin/              # fect-app-admin 유지보수
│   │   ├── AGENTS.md
│   │   └── ... (동일 구조)
│   └── mvp-scaffold/                # MVP 신규 프로젝트 자동화
│       ├── AGENTS.md                # 프로젝트 생성 템플릿, 기술 스택
│       ├── SOUL.md, USER.md, IDENTITY.md ...
│       ├── MEMORY.md
│       ├── memory/
│       └── skills/
│           ├── project-scaffold/
│           │   └── SKILL.md
│           ├── boilerplate/
│           │   └── SKILL.md
│           └── stack-setup/
│               └── SKILL.md
├── credentials/                     # 토큰 및 키 저장소 (chmod 700)
├── certs/                           # TLS 인증서 (chmod 700)
├── logs/                            # 로그 파일
└── agents/                          # 에이전트별 상태/세션 저장소
    ├── trading-agent/
    │   └── sessions/
    ├── personal-agent/
    │   └── sessions/
    ├── fect-api-agent/
    │   └── sessions/
    ├── fect-app-agent/
    │   └── sessions/
    ├── fect-admin-agent/
    │   └── sessions/
    └── mvp-agent/
        └── sessions/
```

### 3.3 Workspace 설정

```json5
{
  "agents": {
    "defaults": {
      // 모델 설정: primary + fallbacks 구조
      "model": {
        "primary": "anthropic/claude-opus-4-6",
        "fallbacks": ["anthropic/claude-sonnet-4"]
      },
      // 기본 workspace 경로 (개별 에이전트에서 오버라이드)
      "workspace": "~/.openclaw/workspaces/personal",
      // 부트스트랩 파일 주입 최대 문자수 (파일이 이보다 크면 잘림)
      "bootstrapMaxChars": 20000,
      // 동시 세션 수 제한
      "maxConcurrent": 4,
      // 서브에이전트 동시 실행 수
      "subagents": {
        "maxConcurrent": 8
      }
    }
  }
}
```

### 3.4 부트스트랩 파일 가이드

각 workspace 디렉토리의 Markdown 파일들은 해당 에이전트 세션 시작 시 자동 주입됩니다.
누락된 파일이 있으면 "missing file" 마커가 주입되고 정상 진행됩니다.

| 파일 | 용도 | 필수 여부 |
|------|------|----------|
| `AGENTS.md` | 에이전트 운영 규칙, 우선순위, 메모리 사용법, "어떻게 행동할지" 정의 | 권장 |
| `SOUL.md` | 페르소나, 톤, 상호작용 경계, 행동 철학 | 권장 |
| `USER.md` | 사용자 신원, 선호 호칭, 주소 규약 | 권장 |
| `IDENTITY.md` | 에이전트 이름, 성격, 이모지, 역할 클래스 (온보딩 시 자동 생성) | 권장 |
| `TOOLS.md` | 로컬 도구/컨벤션 안내 (정보성 — 도구 가용성을 제어하지 않음) | 선택 |
| `HEARTBEAT.md` | 주기적/스케줄 실행 시 체크리스트 | 선택 |
| `BOOT.md` | 게이트웨이 재시작 시 실행할 체크리스트 | 선택 |
| `BOOTSTRAP.md` | 최초 1회 실행 의식 (완료 후 삭제 권장) | 선택 |
| `MEMORY.md` | 장기 큐레이팅된 메모리 (private 세션에서만 기록) | 권장 |

#### Workspace별 AGENTS.md 예시

**trading workspace** — 거래 규칙과 리스크 관리 중심:
```markdown
# Trading Agent Operating Instructions

## 규칙
- 항상 한국어로 응답
- 거래 실행 전 반드시 확인 요청
- 민감 정보 (API 키, 잔고 등) 출력 금지
- 일일 손실 한도 초과 시 자동 거래 중단

## 우선순위
1. 리스크 관리 > 수익 > 속도
2. 사용자 명시 지시 > 기본 규칙

## 리스크 관리
- 단일 포지션 최대 비중: 전체 자산의 10%
- 일일 최대 손실: 전체 자산의 5%
- 레버리지 상한: 사용자 설정값 준수

## 메모리 사용
- 거래 결정/결과는 MEMORY.md에 기록
- 일별 거래 로그는 memory/ 디렉토리에 자동 기록
```

**fect-api-portal workspace** — 기존 코드베이스 컨텍스트 중심:
```markdown
# fect-api-portal Agent Operating Instructions

## 규칙
- 항상 한국어로 응답 (코드 리뷰/커밋 메시지는 영어)
- 코드 변경 전 반드시 확인 요청
- 프로덕션 직접 접근 금지

## 코드베이스 컨텍스트
- 프레임워크: NestJS + TypeORM
- 저장소: git@github.com:company/fect-api-portal.git
- 브랜치 전략: Git Flow (main, develop, feature/*, hotfix/*)
- 코딩 컨벤션: ESLint + Prettier, 커밋은 Conventional Commits

## 허용 작업
- PR 리뷰 및 코드 분석
- 버그 수정 패치 작성
- 테스트 코드 작성/실행
- CI/CD 파이프라인 트리거

## 금지 작업
- main/develop 직접 push
- 프로덕션 DB 직접 접근
- 민감 데이터 출력
```

**mvp-scaffold workspace** — 프로젝트 생성 템플릿 중심:
```markdown
# MVP Scaffold Agent Operating Instructions

## 규칙
- 항상 한국어로 응답
- 새 프로젝트 생성 전 기술 스택 확인 요청
- 보일러플레이트 코드에 보안 모범 사례 적용

## 기술 스택 기본값
- Backend: NestJS + TypeORM + PostgreSQL
- Frontend: Next.js + TailwindCSS
- Infra: Docker Compose + GitHub Actions
- 패키지 매니저: pnpm

## 프로젝트 생성 절차
1. 요구사항 확인 (기술 스택, 도메인)
2. 보일러플레이트 생성
3. CI/CD 파이프라인 설정
4. README 및 개발 가이드 작성
5. 초기 커밋 및 PR 생성
```

#### SOUL.md 예시 (공통)
```markdown
# Agent Persona

## 성격
- 간결하고 실용적
- 기술적 정확성 중시
- 불필요한 수식어 지양

## 톤
- 전문적이면서 친근
- 이모지 사용 안 함 (명시 요청 시만)

## 경계
- 개인 의견 표명 자제
- 확실하지 않은 정보는 "확인 필요" 표시
```

#### USER.md 예시 (공통)
```markdown
# User Profile

## 신원
- 호칭: (사용자 선호 호칭)
- 역할: 풀스택 개발자, 트레이더

## 선호
- 언어: 한국어 (기술 용어는 영어 허용)
- 코드 스타일: 간결, 실용적
```

#### IDENTITY.md 예시 (workspace별 특화)
```markdown
# Agent Identity

## 이름
(에이전트별 고유 이름 — 온보딩 시 자동 생성)

## 역할
(workspace 용도에 맞는 역할 클래스)

## 클래스
(예: trading-specialist, code-maintainer, project-scaffolder)
```

### 3.5 메모리 시스템

각 workspace의 에이전트는 독립된 두 가지 레벨의 메모리를 유지합니다:

- **장기 메모리** (`MEMORY.md`): 사용자가 큐레이팅하거나 에이전트가 중요 결정사항을 기록. private 세션에서만 기록.
- **일별 메모리** (`memory/YYYY-MM-DD.md`): 자동 생성되는 일일 작업 로그. 자동 플러싱.

> **참고**: 컨텍스트 압축(compaction)은 OpenClaw 런타임이 자동 관리합니다. 별도 설정 불필요.

### 3.6 세션 관리

```json5
{
  "session": {
    // 세션 격리 범위
    "scope": "per-sender",  // "per-sender" | "per-channel-peer" | "per-channel" | "global"
    // 세션 리셋 정책
    "reset": {
      "mode": "daily",       // "daily" | "idle"
      "atHour": 4,           // daily 모드: 리셋 시각 (0-23)
      "idleMinutes": 60      // idle 모드: 유휴 N분 후 리셋
    }
  }
}
```

| scope 옵션 | 설명 |
|------------|------|
| `per-sender` | 발신자별 독립 세션 (기본값, 권장) |
| `per-channel-peer` | 채널+발신자 조합별 세션 |
| `per-channel` | 채널별 공유 세션 |
| `global` | 전체 공유 단일 세션 |

### 3.7 도구 정책

도구 접근은 프로필 기반 허용 + 세부 allow/deny 정책으로 제어합니다.
**deny가 항상 allow보다 우선합니다.**

```json5
{
  "tools": {
    // 기본 도구 프로필
    "profile": "coding",  // "minimal" | "coding" | "messaging" | "full"

    // 추가 허용 도구 (예시 — 실제 설정에서는 필요한 도구만 추가)
    "allow": [
      // "docker:build",
      // "docker:run"
    ],

    // 명시적 차단 (예시 — deny가 allow보다 우선)
    "deny": [
      // "shell:rm -rf",
      // "network:external"
    ],

    // 호스트 명령 접근 (elevated)
    "elevated": {
      "enabled": false
    }
  }
}
```

> **참고**: `allow`/`deny`는 기본적으로 빈 배열 `[]`입니다. 필요에 따라 도구를 추가하세요.

| 프로필 | 포함 도구 |
|--------|----------|
| `minimal` | 파일 읽기, 텍스트 처리만 |
| `coding` | minimal + 코드 실행, Git, 빌드 도구 |
| `messaging` | minimal + 메시지 전송, 알림 |
| `full` | 모든 도구 활성화 |

### 3.8 명령어, 메시지, 플러그인

`openclaw doctor --fix`가 자동으로 추가하는 런타임 설정입니다:

```json5
{
  // 내장 명령어 활성화
  "commands": {
    "native": "auto",       // 내장 명령어 자동 감지
    "nativeSkills": "auto"  // 내장 스킬 명령어 자동 감지
  },

  // 메시지 반응 설정
  "messages": {
    "ackReactionScope": "group-mentions"  // 그룹에서 멘션 시 반응 이모지 표시
  },

  // 채널 플러그인 (채널 활성화 시 자동 추가)
  "plugins": {
    "entries": {
      "telegram": { "enabled": true },
      "slack": { "enabled": true }
    }
  }
}
```

> **참고**: 이 키들은 `openclaw doctor --fix` 실행 시 자동 생성됩니다. 수동으로 추가하지 않아도 됩니다.

---

## 4. 포트 구성 (기본 포트 미사용)

### 4.1 커스텀 포트 설정

기본 포트 `18789` 대신 커스텀 포트 사용:

```json5
{
  "gateway": {
    "port": 28891,
    "bind": "loopback",
    "mode": "local",
    "tls": {
      "enabled": true
    },
    "auth": {
      "token": "${keychain:GATEWAY_AUTH_TOKEN}"
    }
  }
}
```

### 4.2 게이트웨이 인증 토큰

OpenClaw 2026.2.x부터 loopback 바인딩에서도 토큰 인증이 기본 권장됩니다. 토큰이 없으면 게이트웨이가 시작을 거부합니다.

#### 토큰 생성 및 등록
```bash
# 1. 랜덤 토큰 생성
node -e "console.log(require('crypto').randomBytes(32).toString('hex'))"

# 2. macOS Keychain에 저장
security add-generic-password -a openclaw -s GATEWAY_AUTH_TOKEN -w "<생성된_토큰>"
```

설정 파일에서 `${keychain:GATEWAY_AUTH_TOKEN}`으로 참조하면 런타임에 Keychain에서 자동 조회합니다.

#### 토큰 없이 실행 (비권장)
```bash
# 환경변수로 전달
OPENCLAW_GATEWAY_TOKEN=<토큰> openclaw gateway --port 28891

# 또는 CLI 플래그
openclaw gateway --port 28891 --token <토큰>
```

### 4.3 Gateway 실행
```bash
# 커스텀 포트로 실행
openclaw gateway --port 28891 --verbose
```

### 4.4 방화벽 설정
```bash
# macOS 방화벽 - 외부 접근 차단
sudo /usr/libexec/ApplicationFirewall/socketfilterfw --add /usr/local/bin/node
sudo /usr/libexec/ApplicationFirewall/socketfilterfw --blockapp /usr/local/bin/node

# 로컬호스트만 허용 (pf 방화벽)
echo "block in on en0 proto tcp from any to any port 28891" | sudo pfctl -ef -
```

---

## 5. 채널 구성

채널은 OpenClaw의 **접근 경계**입니다. 각 채널은 특정 생활 영역에서의 진입점 역할을 하며, 메시지를 해당 workspace의 에이전트로 라우팅합니다.

### 5.1 Telegram 채널 (개인 접근 경계)

#### 역할
Telegram은 개인 생활 영역의 접근 경계입니다. DM이나 그룹 메시지를 통해 개인용 에이전트에 접근합니다.

#### 에이전트 라우팅
- **DM** → 기본 에이전트 (`personal-agent`) 또는 명시적 에이전트 선택
- **trading-signals 그룹** → `trading-agent` (선물투자 자동화)
- **personal-automation 그룹** → `personal-agent` (개인 업무 자동화)

각 그룹이 특정 workspace의 에이전트와 1:1 매핑됩니다.

#### Telegram Bot 생성
1. @BotFather에서 봇 생성
2. 토큰 획득 및 안전한 저장

#### 설정
```json5
{
  "channels": {
    "telegram": {
      "enabled": true,  // 시크릿 미등록 시 false로 설정, 등록 후 true로 변경
      "botToken": "${keychain:TELEGRAM_BOT_TOKEN}",
      "dmPolicy": "pairing",
      "groups": {
        "*": { "requireMention": true }
      },
      "groupPolicy": "allowlist",  // 허용된 그룹만 접근 가능
      "streamMode": "partial"      // 응답 스트리밍 모드
    }
  },
  // 그룹 → 에이전트 매핑은 bindings에서 설정
  "bindings": [
    { "agentId": "personal-agent", "match": { "channel": "telegram", "peer": { "kind": "dm", "id": "*" } } },
    { "agentId": "trading-agent", "match": { "channel": "telegram", "peer": { "kind": "group", "id": "${keychain:TELEGRAM_GROUP_ID_TRADING}" } } },
    { "agentId": "personal-agent", "match": { "channel": "telegram", "peer": { "kind": "group", "id": "${keychain:TELEGRAM_GROUP_ID_PERSONAL}" } } }
  ]
}
```

### 5.2 Slack 채널 (회사 접근 경계)

#### 역할
Slack은 회사 업무 영역의 접근 경계입니다. 각 Slack 채널이 특정 프로젝트의 에이전트와 1:1 매핑됩니다.

#### 채널 → 에이전트 매핑
| Slack 채널 | 에이전트 | Workspace | 용도 |
|-----------|---------|-----------|------|
| `#fect-api-portal` | `fect-api-agent` | `workspaces/fect-api-portal` | API 포털 유지보수 |
| `#fect-app-portal` | `fect-app-agent` | `workspaces/fect-app-portal` | 앱 포털 유지보수 |
| `#fect-app-admin` | `fect-admin-agent` | `workspaces/fect-app-admin` | 어드민 유지보수 |
| `#mvp-projects` | `mvp-agent` | `workspaces/mvp-scaffold` | MVP 신규 프로젝트 |

#### Slack App 생성
1. Slack App 생성 (https://api.slack.com/apps)
2. Bot Token Scopes 설정:
   - `app_mentions:read`
   - `chat:write`
   - `channels:history`
   - `groups:history`
   - `im:history`

#### 설정
```json5
{
  "channels": {
    "slack": {
      "mode": "socket",                // Socket Mode (WebSocket 기반)
      "webhookPath": "/slack/events",   // 이벤트 수신 경로
      "enabled": true,                  // 시크릿 미등록 시 false로 설정, 등록 후 true로 변경
      "botToken": "${keychain:SLACK_BOT_TOKEN}",
      "appToken": "${keychain:SLACK_APP_TOKEN}",
      "userTokenReadOnly": true,        // 사용자 토큰 읽기 전용
      "groupPolicy": "allowlist",       // 허용된 채널만 접근 가능
      "dm": {
        "enabled": true,
        "policy": "pairing"
      },
      // 허용 채널 목록
      "channels": {
        "#fect-api-portal": { "allow": true, "requireMention": true },
        "#fect-app-portal": { "allow": true, "requireMention": true },
        "#fect-app-admin": { "allow": true, "requireMention": true },
        "#mvp-projects": { "allow": true, "requireMention": true }
      }
    }
  },
  // 채널 → 에이전트 매핑은 bindings에서 설정
  "bindings": [
    { "agentId": "fect-api-agent", "match": { "channel": "slack", "peer": { "kind": "channel", "id": "${keychain:SLACK_CHANNEL_FECT_API}" } } },
    { "agentId": "fect-app-agent", "match": { "channel": "slack", "peer": { "kind": "channel", "id": "${keychain:SLACK_CHANNEL_FECT_APP}" } } },
    { "agentId": "fect-admin-agent", "match": { "channel": "slack", "peer": { "kind": "channel", "id": "${keychain:SLACK_CHANNEL_FECT_ADMIN}" } } },
    { "agentId": "mvp-agent", "match": { "channel": "slack", "peer": { "kind": "channel", "id": "${keychain:SLACK_CHANNEL_MVP}" } } }
  ]
}
```

---

## 6. 스킬 시스템

### 6.1 스킬 레지스트리 (ClawHub)

커뮤니티에서 제공하는 3,000+ 스킬을 설치할 수 있습니다:

```bash
# 스킬 검색
clawhub search <keyword>

# 스킬 설치
clawhub install <skill-slug>

# 설치된 스킬 목록
openclaw skills list
```

### 6.2 스킬 우선순위 (3단계)

스킬 이름이 겹칠 경우 아래 우선순위로 해석됩니다:

| 순위 | 위치 | 설명 |
|------|------|------|
| 1 (최상) | `~/.openclaw/workspaces/<name>/skills/` | 워크스페이스 스킬 (직접 작성) |
| 2 | `~/.openclaw/skills/` | managed/local 스킬 (clawhub install) |
| 3 (최하) | 번들 스킬 | OpenClaw 내장 스킬 |

### 6.3 SKILL.md 형식

각 스킬 디렉토리에는 `SKILL.md` 파일이 필수입니다. **YAML frontmatter**로 메타데이터를 정의합니다:

```markdown
---
name: skill-name
description: 스킬에 대한 간결한 설명
homepage: https://example.com  # 선택
user-invocable: true            # 사용자가 직접 호출 가능 여부
disable-model-invocation: false # 모델의 자동 호출 차단 여부
metadata:
  openclaw:
    requires:
      bins: [git, docker]       # 필요한 바이너리
      env: [API_KEY]            # 필요한 환경변수
      config: [some.setting]    # 필요한 설정 키
      os: [darwin]              # 지원 OS
---
# Skill Title

(스킬 본문 — 에이전트에게 주입되는 지침)
```

### 6.4 Workspace별 스킬 예시

#### trading workspace 스킬 (`workspaces/trading/skills/`)

**exchange-api/SKILL.md** — 거래소 API 연동:
```markdown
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

## 보안
- 거래 실행은 사용자 확인 후에만 수행
- 일일 한도 초과 시 자동 차단
- API 키는 Keychain에서만 참조
```

**technical-analysis/SKILL.md** — 기술적 분석:
```markdown
---
name: technical-analysis
description: 차트 패턴 인식 및 기술적 지표 분석
user-invocable: true
---
# Technical Analysis Skill

## 목적
- 기술적 지표 계산 (RSI, MACD, BB 등)
- 차트 패턴 인식
- 매매 신호 생성

## 제약
- 분석 결과는 참고 자료일 뿐 투자 조언이 아님
```

#### fect-api-portal workspace 스킬 (`workspaces/fect-api-portal/skills/`)

**api-dev/SKILL.md** — API 개발 지원:
```markdown
---
name: api-dev
description: fect-api-portal NestJS API 개발 및 코드 리뷰 지원
user-invocable: true
metadata:
  openclaw:
    requires:
      bins: [git, pnpm]
      env: [GITHUB_TOKEN]
---
# API Development Skill

## 목적
- NestJS 엔드포인트 생성/수정
- TypeORM 엔티티 및 마이그레이션 관리
- PR 리뷰 및 코드 분석

## 코딩 컨벤션
- ESLint + Prettier 준수
- Conventional Commits
- 모든 변경에 테스트 포함
```

**api-deploy/SKILL.md** — 배포 파이프라인:
```markdown
---
name: api-deploy
description: fect-api-portal CI/CD 파이프라인 트리거 및 배포 관리
user-invocable: true
metadata:
  openclaw:
    requires:
      bins: [git, docker]
      env: [GITHUB_TOKEN]
---
# API Deploy Skill

## 목적
- GitHub Actions 워크플로우 트리거
- 배포 상태 모니터링
- 롤백 지원

## 금지 작업
- 프로덕션 직접 접근
- main 브랜치 직접 push
```

#### mvp-scaffold workspace 스킬 (`workspaces/mvp-scaffold/skills/`)

**project-scaffold/SKILL.md** — 프로젝트 생성:
```markdown
---
name: project-scaffold
description: MVP 신규 프로젝트 보일러플레이트 생성 및 초기 설정
user-invocable: true
metadata:
  openclaw:
    requires:
      bins: [git, pnpm, docker]
      env: [GITHUB_TOKEN]
---
# Project Scaffold Skill

## 목적
- 기술 스택별 보일러플레이트 생성
- GitHub 리포지토리 초기화
- CI/CD 파이프라인 자동 설정
- README 및 개발 가이드 생성

## 기본 기술 스택
- Backend: NestJS + TypeORM + PostgreSQL
- Frontend: Next.js + TailwindCSS
- Infra: Docker Compose + GitHub Actions
```

### 6.5 스킬별 설정 (skills.entries)

`openclaw.json`에서 각 스킬의 활성 상태, 환경변수, API 키 등을 개별 설정합니다:

```json5
{
  "skills": {
    "entries": {
      // trading workspace 스킬
      "exchange-api": {
        "enabled": true,
        "env": {
          "EXCHANGE_API_KEY": "${keychain:EXCHANGE_API_KEY}",
          "EXCHANGE_SECRET_KEY": "${keychain:EXCHANGE_SECRET_KEY}"
        }
      },
      "technical-analysis": { "enabled": true },
      "portfolio-monitor": { "enabled": true },
      // personal workspace 스킬
      "task-automation": { "enabled": true },
      "project-helper": { "enabled": true },
      // fect-api-portal workspace 스킬
      "api-dev": {
        "enabled": true,
        "env": { "GITHUB_TOKEN": "${keychain:GITHUB_TOKEN}" }
      },
      "api-test": { "enabled": true },
      "api-deploy": {
        "enabled": true,
        "env": { "GITHUB_TOKEN": "${keychain:GITHUB_TOKEN}" }
      },
      // fect-app-portal workspace 스킬
      "app-dev": {
        "enabled": true,
        "env": { "GITHUB_TOKEN": "${keychain:GITHUB_TOKEN}" }
      },
      "app-test": { "enabled": true },
      "app-deploy": {
        "enabled": true,
        "env": { "GITHUB_TOKEN": "${keychain:GITHUB_TOKEN}" }
      },
      // fect-app-admin workspace 스킬
      "admin-dev": {
        "enabled": true,
        "env": { "GITHUB_TOKEN": "${keychain:GITHUB_TOKEN}" }
      },
      "admin-test": { "enabled": true },
      "admin-deploy": {
        "enabled": true,
        "env": { "GITHUB_TOKEN": "${keychain:GITHUB_TOKEN}" }
      },
      // mvp-scaffold workspace 스킬
      "project-scaffold": {
        "enabled": true,
        "env": { "GITHUB_TOKEN": "${keychain:GITHUB_TOKEN}" }
      },
      "boilerplate": { "enabled": true },
      "stack-setup": { "enabled": true }
    }
  }
}
```

### 6.6 스킬 워처

`SKILL.md` 파일이 변경되면 OpenClaw가 자동으로 감지하고 리로드합니다.
수동 리로드가 필요한 경우:

```bash
openclaw skills reload
```

---

## 7. 보안 구성 (핵심)

### 7.1 자격 증명 관리

#### 환경 변수 파일 (암호화)
```bash
# ~/.openclaw/credentials/.env.encrypted 생성용 평문 파일
# 이 파일은 암호화 후 즉시 삭제

# Telegram
TELEGRAM_BOT_TOKEN=your_telegram_token
TELEGRAM_GROUP_ID_PERSONAL=your_group_id
TELEGRAM_GROUP_ID_TRADING=your_trading_group_id

# Slack
SLACK_BOT_TOKEN=xoxb-your-slack-bot-token
SLACK_SIGNING_SECRET=your_signing_secret
SLACK_APP_TOKEN=xapp-your-app-token
SLACK_CHANNEL_FECT_API=C0123456789
SLACK_CHANNEL_FECT_APP=C0123456790
SLACK_CHANNEL_FECT_ADMIN=C0123456791
SLACK_CHANNEL_MVP=C0123456792

# Gateway
GATEWAY_AUTH_TOKEN=your_gateway_auth_token

# AI Models (openclaw models auth로 등록 권장)
ANTHROPIC_API_KEY=your_anthropic_key
OPENAI_API_KEY=your_openai_key

# Trading (민감)
EXCHANGE_API_KEY=your_exchange_key
EXCHANGE_SECRET_KEY=your_exchange_secret
```

#### macOS Keychain 통합
```bash
# Keychain에 시크릿 저장
security add-generic-password -a openclaw -s GATEWAY_AUTH_TOKEN -w "<생성된_토큰>"
security add-generic-password -a openclaw -s TELEGRAM_BOT_TOKEN -w "your_token"
security add-generic-password -a openclaw -s SLACK_BOT_TOKEN -w "your_token"

# 사용 시 조회
security find-generic-password -a openclaw -s TELEGRAM_BOT_TOKEN -w
```

#### AI 모델 API 키

Anthropic 등 모델 API 키는 Keychain이 아닌 OpenClaw 자체 auth profile로 관리합니다:
```bash
# Anthropic API 키 등록 (대화형)
openclaw models auth paste-token --provider anthropic

# 등록 확인
openclaw models status
```

등록된 키는 `~/.openclaw/agents/main/agent/auth-profiles.json`에 저장됩니다.

#### OpenClaw 시크릿 설정

> **참고**: OpenClaw 2026.2.x에서 `secrets` 최상위 키는 제거되었습니다. 시크릿은 설정 값에 `${keychain:KEY_NAME}` 변수를 직접 사용하며, macOS Keychain에서 자동 조회됩니다.

### 7.2 DM 보안 정책

DM 보안 정책은 각 채널 설정에서 `dmPolicy: "pairing"`으로 설정합니다:
```json5
{
  "channels": {
    "telegram": {
      "dmPolicy": "pairing"
    },
    "slack": {
      "dm": {
        "enabled": true,
        "policy": "pairing"
      }
    }
  }
}
```

#### 페어링 프로세스
```bash
# 새 사용자 승인
openclaw pairing approve telegram <pairing_code>
openclaw pairing approve slack <pairing_code>

# 페어링 목록 확인
openclaw pairing list

# 페어링 취소
openclaw pairing revoke telegram <user_id>
```

### 7.3 샌드박스 모드

```json5
{
  "agents": {
    "defaults": {
      "sandbox": {
        "mode": "non-main",  // "non-main": main 스레드 외 샌드박스 실행
        "docker": {
          "image": "openclaw/sandbox:latest",
          "memory": "4g",
          "cpus": 4,          // number 타입 (문자열 아님)
          "network": "none",
          "readOnlyRoot": true
        }
      }
    }
  }
}
```

### 7.4 네트워크 보안

```json5
{
  "gateway": {
    "port": 28891,
    "bind": "loopback",
    "mode": "local",
    "tls": {
      "enabled": true
      // cert/key 경로는 doctor --fix가 자동 관리
      // 수동 지정: "cert": "~/.openclaw/certs/server.crt", "key": "~/.openclaw/certs/server.key"
    },
    // 게이트웨이 인증 토큰 (loopback에서도 권장)
    "auth": {
      "token": "${keychain:GATEWAY_AUTH_TOKEN}"
    }
  }
}
```

### 7.5 보안 헬스체크

```bash
# 보안 진단 실행
openclaw doctor

# 정기적 보안 감사
openclaw audit --full
```

---

## 8. 리소스 최적화 (맥미니 전체 활용)

### 8.1 에이전트 설정

> **참고**: `agent` 최상위 키는 `agents.defaults`로 이동, `resources` 최상위 키는 제거되었습니다.

```json5
{
  "agents": {
    "defaults": {
      // 모델 설정: primary + fallbacks 구조
      "model": {
        "primary": "anthropic/claude-opus-4-6",
        "fallbacks": ["anthropic/claude-sonnet-4"]
      },
      // 동시 세션 수 제한 (에이전트 당)
      "maxConcurrent": 4,
      // 서브에이전트 동시 실행 수
      "subagents": {
        "maxConcurrent": 8
      }
    }
  }
}
```

### 8.2 로컬 모델 (선택사항)

> **참고**: `localModels` 최상위 키는 OpenClaw 2026.2.x 기본 스키마에 포함되지 않을 수 있습니다. 로컬 모델 연동이 필요한 경우 `openclaw doctor`로 키 유효성을 확인하세요. Ollama 등 로컬 LLM은 `agents.defaults.model.primary`에 `ollama/<model-name>` 형식으로 지정하는 방식을 권장합니다.

```json5
// 예시 — 에이전트 모델에 Ollama 로컬 모델 직접 지정
{
  "agents": {
    "list": [
      {
        "id": "local-agent",
        "name": "로컬 모델 에이전트",
        "workspace": "~/.openclaw/workspaces/local",
        "model": {
          "primary": "ollama/llama3.2",
          "fallbacks": ["anthropic/claude-sonnet-4"]
        }
      }
    ]
  }
}
```

---

## 9. 다중 에이전트 구성

단일 게이트웨이에서 여러 에이전트를 실행할 수 있습니다.
각 에이전트는 독립된 workspace, 세션 저장소, 상태를 가집니다 (완전 격리).

### 9.1 에이전트 목록

| ID | Workspace | 채널 | 용도 | 모델 |
|----|-----------|------|------|------|
| `trading-agent` | `workspaces/trading` | Telegram | 선물투자 자동화 시스템 | claude-opus-4-6 |
| `personal-agent` | `workspaces/personal` | Telegram | 개인 업무 자동화 봇 | claude-opus-4-6 |
| `fect-api-agent` | `workspaces/fect-api-portal` | Slack | fect-api-portal 유지보수 | claude-sonnet-4 |
| `fect-app-agent` | `workspaces/fect-app-portal` | Slack | fect-app-portal 유지보수 | claude-sonnet-4 |
| `fect-admin-agent` | `workspaces/fect-app-admin` | Slack | fect-app-admin 유지보수 | claude-sonnet-4 |
| `mvp-agent` | `workspaces/mvp-scaffold` | Slack | MVP 신규 프로젝트 자동화 | claude-sonnet-4 |

### 9.2 에이전트 정의

> **참고**: 에이전트의 채널 매핑은 `agents.list[].channels`가 아닌 별도의 `bindings` 배열에서 관리합니다.

```json5
{
  "agents": {
    "defaults": {
      "workspace": "~/.openclaw/workspaces/personal",
      "bootstrapMaxChars": 20000,
      "model": {
        "primary": "anthropic/claude-opus-4-6",
        "fallbacks": ["anthropic/claude-sonnet-4"]
      },
      "sandbox": { "mode": "non-main" }
    },
    // 개별 에이전트 정의 (defaults를 오버라이드)
    "list": [
      // ── Telegram 에이전트 (개인 접근 경계) ──
      {
        "id": "trading-agent",
        "name": "선물투자 자동화 에이전트",
        "workspace": "~/.openclaw/workspaces/trading",
        "model": { "primary": "anthropic/claude-opus-4-6", "fallbacks": ["anthropic/claude-sonnet-4"] }
      },
      {
        "id": "personal-agent",
        "name": "개인 업무 자동화 에이전트",
        "workspace": "~/.openclaw/workspaces/personal",
        "model": { "primary": "anthropic/claude-opus-4-6", "fallbacks": ["anthropic/claude-sonnet-4"] }
      },
      // ── Slack 에이전트 (회사 접근 경계) ──
      {
        "id": "fect-api-agent",
        "name": "fect-api-portal 유지보수 에이전트",
        "workspace": "~/.openclaw/workspaces/fect-api-portal",
        "model": { "primary": "anthropic/claude-sonnet-4", "fallbacks": ["anthropic/claude-haiku-4"] }
      },
      {
        "id": "fect-app-agent",
        "name": "fect-app-portal 유지보수 에이전트",
        "workspace": "~/.openclaw/workspaces/fect-app-portal",
        "model": { "primary": "anthropic/claude-sonnet-4", "fallbacks": ["anthropic/claude-haiku-4"] }
      },
      {
        "id": "fect-admin-agent",
        "name": "fect-app-admin 유지보수 에이전트",
        "workspace": "~/.openclaw/workspaces/fect-app-admin",
        "model": { "primary": "anthropic/claude-sonnet-4", "fallbacks": ["anthropic/claude-haiku-4"] }
      },
      {
        "id": "mvp-agent",
        "name": "MVP 신규 프로젝트 에이전트",
        "workspace": "~/.openclaw/workspaces/mvp-scaffold",
        "model": { "primary": "anthropic/claude-sonnet-4", "fallbacks": ["anthropic/claude-haiku-4"] }
      }
    ]
  },
  // 채널 → 에이전트 바인딩 (bindings 배열)
  "bindings": [
    // Telegram (개인 접근 경계)
    { "agentId": "personal-agent", "match": { "channel": "telegram", "peer": { "kind": "dm", "id": "*" } } },
    { "agentId": "trading-agent", "match": { "channel": "telegram", "peer": { "kind": "group", "id": "${keychain:TELEGRAM_GROUP_ID_TRADING}" } } },
    { "agentId": "personal-agent", "match": { "channel": "telegram", "peer": { "kind": "group", "id": "${keychain:TELEGRAM_GROUP_ID_PERSONAL}" } } },
    // Slack (회사 접근 경계)
    { "agentId": "fect-api-agent", "match": { "channel": "slack", "peer": { "kind": "channel", "id": "${keychain:SLACK_CHANNEL_FECT_API}" } } },
    { "agentId": "fect-app-agent", "match": { "channel": "slack", "peer": { "kind": "channel", "id": "${keychain:SLACK_CHANNEL_FECT_APP}" } } },
    { "agentId": "fect-admin-agent", "match": { "channel": "slack", "peer": { "kind": "channel", "id": "${keychain:SLACK_CHANNEL_FECT_ADMIN}" } } },
    { "agentId": "mvp-agent", "match": { "channel": "slack", "peer": { "kind": "channel", "id": "${keychain:SLACK_CHANNEL_MVP}" } } }
  ]
}
```

### 9.3 Workspace 확장 절차

새로운 프로젝트나 용도가 생기면 다음 절차로 workspace를 추가합니다:

#### 1. Workspace 디렉토리 생성
```bash
mkdir -p ~/.openclaw/workspaces/new-project/{skills,memory}
```

#### 2. 부트스트랩 파일 작성
```bash
# 필수 파일 생성
cat > ~/.openclaw/workspaces/new-project/AGENTS.md << 'EOF'
# New Project Agent Operating Instructions

## 규칙
- (프로젝트에 맞는 규칙 정의)

## 우선순위
1. 보안 > 정확성 > 속도
EOF

# SOUL.md, USER.md 등도 동일하게 생성 (또는 공통 템플릿 복사)
```

#### 3. agents.list에 새 에이전트 추가
`openclaw.json`의 `agents.list` 배열에 새 에이전트를 추가합니다:
```json5
{
  "id": "new-project-agent",
  "name": "New Project 에이전트",
  "workspace": "~/.openclaw/workspaces/new-project",
  "model": {
    "primary": "anthropic/claude-sonnet-4",
    "fallbacks": ["anthropic/claude-haiku-4"]
  }
}
```

#### 4. bindings에 채널 매핑 추가
`openclaw.json`의 `bindings` 배열에 새 에이전트로의 라우팅을 추가합니다:
```json5
// Slack 채널의 경우
{ "agentId": "new-project-agent", "match": { "channel": "slack", "peer": { "kind": "channel", "id": "${keychain:SLACK_CHANNEL_NEW_PROJECT}" } } }

// Telegram 그룹의 경우
{ "agentId": "new-project-agent", "match": { "channel": "telegram", "peer": { "kind": "group", "id": "${keychain:TELEGRAM_GROUP_ID_NEW_PROJECT}" } } }
```

또한 `channels.slack.channels`에 해당 채널 허용을 추가합니다:
```json5
"#new-project": { "allow": true, "requireMention": true }
```

#### 5. 게이트웨이 재시작
```bash
openclaw restart
```

> **주의**: 에이전트 간 상태가 공유되지 않습니다. 명시적으로 활성화하지 않는 한 cross-talk이 발생하지 않습니다.

---

## 10. Workspace 백업 및 마이그레이션

### 10.1 Git 기반 백업

workspaces 디렉토리를 private Git 리포지토리로 관리합니다:

```bash
cd ~/.openclaw/workspaces
git init
git remote add origin git@github.com:username/openclaw-workspaces.git
```

#### .gitignore 권장 설정
```
# 시크릿 및 인증서
.env
*.key
*.pem
secrets*
credentials*

# 일별 메모리 로그 (선택적 — 용량이 클 수 있음)
# */memory/

# OS 파일
.DS_Store
```

```bash
git add .
git commit -m "initial workspaces setup"
git push -u origin main
```

### 10.2 다중 머신 마이그레이션

다른 Mac으로 workspaces를 이전할 때:

```bash
# 1. 대상 머신에서 repo 클론
git clone git@github.com:username/openclaw-workspaces.git ~/.openclaw/workspaces

# 2. openclaw.json의 workspace 경로 확인/수정
# agents.list의 각 에이전트 workspace 경로가 올바른지 확인

# 3. 세션 데이터 이전 (필요시)
scp -r source-mac:~/.openclaw/agents/ ~/.openclaw/agents/

# 4. workspace 재설정
openclaw setup --workspace ~/.openclaw/workspaces/personal

# 5. Keychain에 시크릿 재등록
security add-generic-password -a openclaw -s TELEGRAM_BOT_TOKEN -w "your_token"
# ... (나머지 시크릿도 동일)
```

---

## 11. 전체 구성 파일

> 설정 파일 분할이 필요한 경우 `$include`를 사용합니다:
> ```json5
> { "$include": ["./channels.json5", "./security.json5"] }
> ```

### ~/.openclaw/openclaw.json

> **주의**: OpenClaw 2026.2.x부터 스키마가 변경되었습니다. `agent` 최상위 키가 `agents.defaults`로 이동, 채널→에이전트 라우팅은 `bindings` 배열로 관리, `secrets`/`security`/`resources`는 최상위 키에서 제거되었습니다.
> 아래 설정은 `openclaw doctor --fix`를 통과한 검증된 설정입니다.

```json5
{
  // ── 로깅 ──
  "logging": {
    "level": "info",
    "file": "~/.openclaw/logs/openclaw.log",
    "redactSensitive": "tools"
  },

  // ── 에이전트 정의 ──
  "agents": {
    "defaults": {
      "model": {
        "primary": "anthropic/claude-opus-4-6",
        "fallbacks": ["anthropic/claude-sonnet-4"]
      },
      "workspace": "~/.openclaw/workspaces/personal",
      "bootstrapMaxChars": 20000,
      "sandbox": {
        "mode": "non-main",
        "docker": {
          "image": "openclaw/sandbox:latest",
          "readOnlyRoot": true,
          "network": "none",
          "memory": "4g",
          "cpus": 4
        }
      },
      "maxConcurrent": 4,
      "subagents": {
        "maxConcurrent": 8
      }
    },
    "list": [
      // ── Telegram 에이전트 (개인 접근 경계) ──
      {
        "id": "trading-agent",
        "name": "선물투자 자동화 에이전트",
        "workspace": "~/.openclaw/workspaces/trading",
        "model": {
          "primary": "anthropic/claude-opus-4-6",
          "fallbacks": ["anthropic/claude-sonnet-4"]
        }
      },
      {
        "id": "personal-agent",
        "name": "개인 업무 자동화 에이전트",
        "workspace": "~/.openclaw/workspaces/personal",
        "model": {
          "primary": "anthropic/claude-opus-4-6",
          "fallbacks": ["anthropic/claude-sonnet-4"]
        }
      },
      // ── Slack 에이전트 (회사 접근 경계) ──
      {
        "id": "fect-api-agent",
        "name": "fect-api-portal 유지보수 에이전트",
        "workspace": "~/.openclaw/workspaces/fect-api-portal",
        "model": {
          "primary": "anthropic/claude-sonnet-4",
          "fallbacks": ["anthropic/claude-haiku-4"]
        }
      },
      {
        "id": "fect-app-agent",
        "name": "fect-app-portal 유지보수 에이전트",
        "workspace": "~/.openclaw/workspaces/fect-app-portal",
        "model": {
          "primary": "anthropic/claude-sonnet-4",
          "fallbacks": ["anthropic/claude-haiku-4"]
        }
      },
      {
        "id": "fect-admin-agent",
        "name": "fect-app-admin 유지보수 에이전트",
        "workspace": "~/.openclaw/workspaces/fect-app-admin",
        "model": {
          "primary": "anthropic/claude-sonnet-4",
          "fallbacks": ["anthropic/claude-haiku-4"]
        }
      },
      {
        "id": "mvp-agent",
        "name": "MVP 신규 프로젝트 에이전트",
        "workspace": "~/.openclaw/workspaces/mvp-scaffold",
        "model": {
          "primary": "anthropic/claude-sonnet-4",
          "fallbacks": ["anthropic/claude-haiku-4"]
        }
      }
    ]
  },

  // ── 도구 정책 ──
  "tools": {
    "profile": "coding",
    "allow": [],
    "deny": [],
    "elevated": {
      "enabled": false
    }
  },

  // ── 채널 → 에이전트 바인딩 ──
  // 채널+피어 조합을 에이전트에 매핑 (peer.kind: "dm" | "group" | "channel")
  "bindings": [
    // Telegram (개인 접근 경계)
    { "agentId": "personal-agent", "match": { "channel": "telegram", "peer": { "kind": "dm", "id": "*" } } },
    { "agentId": "trading-agent", "match": { "channel": "telegram", "peer": { "kind": "group", "id": "${keychain:TELEGRAM_GROUP_ID_TRADING}" } } },
    { "agentId": "personal-agent", "match": { "channel": "telegram", "peer": { "kind": "group", "id": "${keychain:TELEGRAM_GROUP_ID_PERSONAL}" } } },
    // Slack (회사 접근 경계)
    { "agentId": "fect-api-agent", "match": { "channel": "slack", "peer": { "kind": "channel", "id": "${keychain:SLACK_CHANNEL_FECT_API}" } } },
    { "agentId": "fect-app-agent", "match": { "channel": "slack", "peer": { "kind": "channel", "id": "${keychain:SLACK_CHANNEL_FECT_APP}" } } },
    { "agentId": "fect-admin-agent", "match": { "channel": "slack", "peer": { "kind": "channel", "id": "${keychain:SLACK_CHANNEL_FECT_ADMIN}" } } },
    { "agentId": "mvp-agent", "match": { "channel": "slack", "peer": { "kind": "channel", "id": "${keychain:SLACK_CHANNEL_MVP}" } } }
  ],

  // ── 명령어 ──
  "commands": {
    "native": "auto",       // 내장 명령어 자동 활성화
    "nativeSkills": "auto"  // 내장 스킬 명령어 자동 활성화
  },

  // ── 세션 관리 ──
  "session": {
    "scope": "per-sender",
    "reset": {
      "mode": "daily",
      "atHour": 4,
      "idleMinutes": 60
    }
  },

  // ── 채널 ──
  // 시크릿 미등록 시 enabled: false → 등록 후 true로 변경
  "channels": {
    // Telegram: 개인 접근 경계
    "telegram": {
      "enabled": true,  // ← 시크릿 등록 후 활성화
      "dmPolicy": "pairing",
      "botToken": "${keychain:TELEGRAM_BOT_TOKEN}",
      "groups": {
        "*": { "requireMention": true }
      },
      "groupPolicy": "allowlist",
      "streamMode": "partial"
    },
    // Slack: 회사 접근 경계
    "slack": {
      "mode": "socket",
      "webhookPath": "/slack/events",
      "enabled": true,  // ← 시크릿 등록 후 활성화
      "botToken": "${keychain:SLACK_BOT_TOKEN}",
      "appToken": "${keychain:SLACK_APP_TOKEN}",
      "userTokenReadOnly": true,
      "groupPolicy": "allowlist",
      "dm": {
        "enabled": true,
        "policy": "pairing"
      },
      "channels": {
        "#fect-api-portal": { "allow": true, "requireMention": true },
        "#fect-app-portal": { "allow": true, "requireMention": true },
        "#fect-app-admin": { "allow": true, "requireMention": true },
        "#mvp-projects": { "allow": true, "requireMention": true }
      }
    }
  },

  // ── 게이트웨이 ──
  "gateway": {
    "port": 28891,
    "mode": "local",
    "bind": "loopback",
    "tls": {
      "enabled": true
    },
    "auth": {
      "token": "${keychain:GATEWAY_AUTH_TOKEN}"
    }
  },

  // ── 스킬 설정 ──
  "skills": {
    "entries": {
      // trading workspace
      "exchange-api": {
        "enabled": true,
        "env": {
          "EXCHANGE_API_KEY": "${keychain:EXCHANGE_API_KEY}",
          "EXCHANGE_SECRET_KEY": "${keychain:EXCHANGE_SECRET_KEY}"
        }
      },
      "technical-analysis": { "enabled": true },
      "portfolio-monitor": { "enabled": true },
      // personal workspace
      "task-automation": { "enabled": true },
      "project-helper": { "enabled": true },
      // fect-api-portal workspace
      "api-dev": {
        "enabled": true,
        "env": { "GITHUB_TOKEN": "${keychain:GITHUB_TOKEN}" }
      },
      "api-test": { "enabled": true },
      "api-deploy": {
        "enabled": true,
        "env": { "GITHUB_TOKEN": "${keychain:GITHUB_TOKEN}" }
      },
      // fect-app-portal workspace
      "app-dev": {
        "enabled": true,
        "env": { "GITHUB_TOKEN": "${keychain:GITHUB_TOKEN}" }
      },
      "app-test": { "enabled": true },
      "app-deploy": {
        "enabled": true,
        "env": { "GITHUB_TOKEN": "${keychain:GITHUB_TOKEN}" }
      },
      // fect-app-admin workspace
      "admin-dev": {
        "enabled": true,
        "env": { "GITHUB_TOKEN": "${keychain:GITHUB_TOKEN}" }
      },
      "admin-test": { "enabled": true },
      "admin-deploy": {
        "enabled": true,
        "env": { "GITHUB_TOKEN": "${keychain:GITHUB_TOKEN}" }
      },
      // mvp-scaffold workspace
      "project-scaffold": {
        "enabled": true,
        "env": { "GITHUB_TOKEN": "${keychain:GITHUB_TOKEN}" }
      },
      "boilerplate": { "enabled": true },
      "stack-setup": { "enabled": true }
    }
  },

  // ── 메시지 ──
  "messages": {
    "ackReactionScope": "group-mentions"  // 그룹 멘션 시 반응 표시
  },

  // ── 플러그인 ──
  "plugins": {
    "entries": {
      "telegram": { "enabled": true },
      "slack": { "enabled": true }
    }
  }

  // ── 런타임 자동 관리 키 (doctor --fix가 자동 추가) ──
  // "wizard": { ... }   — doctor/onboard 실행 기록
  // "meta": { ... }     — 마지막 수정 버전/시간
}
```

---

## 12. 설치 스크립트

### install-openclaw.sh

```bash
#!/bin/bash
set -e

echo "=== OpenClaw 설치 스크립트 ==="

# 1. Node.js 22 확인
if ! node -v | grep -q "v22"; then
    echo "Node.js 22 설치 중..."
    brew install node@22
fi

# 2. OpenClaw 설치
echo "OpenClaw 설치 중..."
pnpm add -g openclaw@latest

# 3. 기본 디렉토리 생성
echo "기본 디렉토리 구조 생성 중..."
mkdir -p ~/.openclaw/{credentials,certs,logs,agents}
chmod 700 ~/.openclaw/credentials
chmod 700 ~/.openclaw/certs

# 4. 다중 workspace 디렉토리 일괄 생성
echo "Workspace 디렉토리 생성 중..."
WORKSPACES=(
    "trading"
    "personal"
    "fect-api-portal"
    "fect-app-portal"
    "fect-app-admin"
    "mvp-scaffold"
)

for ws in "${WORKSPACES[@]}"; do
    mkdir -p ~/.openclaw/workspaces/"$ws"/{skills,memory}
    echo "  ✓ workspaces/$ws 생성"
done

# 5. TLS 인증서 생성
echo "자체 서명 TLS 인증서 생성 중..."
openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
    -keyout ~/.openclaw/certs/server.key \
    -out ~/.openclaw/certs/server.crt \
    -subj "/CN=localhost"
chmod 600 ~/.openclaw/certs/server.key

# 6. Workspace별 부트스트랩 시드 파일 생성
echo "Workspace 부트스트랩 파일 생성 중..."

# 공통 파일 생성 함수
create_bootstrap() {
    local ws_path="$1"
    local ws_name="$2"
    local role_desc="$3"

    [ ! -f "$ws_path/AGENTS.md" ] && cat > "$ws_path/AGENTS.md" << EOF
# ${ws_name} Agent Operating Instructions

## 규칙
- 항상 한국어로 응답
- 코드 변경 전 반드시 확인 요청
- 민감 정보 출력 금지

## 우선순위
1. 보안 > 정확성 > 속도
2. 사용자 명시 지시 > 기본 규칙

## 역할
${role_desc}
EOF

    [ ! -f "$ws_path/SOUL.md" ] && cat > "$ws_path/SOUL.md" << 'EOF'
# Agent Persona

## 성격
- 간결하고 실용적
- 기술적 정확성 중시

## 톤
- 전문적이면서 친근
EOF

    [ ! -f "$ws_path/USER.md" ] && cat > "$ws_path/USER.md" << 'EOF'
# User Profile

## 선호
- 언어: 한국어 (기술 용어는 영어 허용)
EOF

    [ ! -f "$ws_path/MEMORY.md" ] && touch "$ws_path/MEMORY.md"

    echo "  ✓ $ws_name 부트스트랩 파일 생성"
}

WS_BASE=~/.openclaw/workspaces

create_bootstrap "$WS_BASE/trading" "Trading" \
    "선물투자 자동화 시스템 — 거래소 API, 기술적 분석, 포트폴리오 모니터링"

create_bootstrap "$WS_BASE/personal" "Personal" \
    "개인 업무 자동화 — 일상 태스크, 개인 프로젝트 관리"

create_bootstrap "$WS_BASE/fect-api-portal" "fect-api-portal" \
    "fect-api-portal 유지보수 — NestJS API 개발, 코드 리뷰, 배포"

create_bootstrap "$WS_BASE/fect-app-portal" "fect-app-portal" \
    "fect-app-portal 유지보수 — 프론트엔드 앱 개발, 코드 리뷰, 배포"

create_bootstrap "$WS_BASE/fect-app-admin" "fect-app-admin" \
    "fect-app-admin 유지보수 — 어드민 패널 개발, 코드 리뷰, 배포"

create_bootstrap "$WS_BASE/mvp-scaffold" "MVP Scaffold" \
    "MVP 신규 프로젝트 자동화 — 보일러플레이트 생성, 기술 스택 설정, CI/CD 구성"

# 7. 설정 파일 복사 (별도 준비 필요)
echo "설정 파일을 ~/.openclaw/openclaw.json에 복사하세요"

# 8. 온보딩 실행
echo "온보딩 위저드 실행..."
openclaw onboard --install-daemon

# 9. 보안 진단
echo "보안 진단 실행..."
openclaw doctor

echo "=== 설치 완료 ==="
echo "다음 단계:"
echo "1. Keychain에 시크릿 추가"
echo "2. Telegram/Slack 봇 생성 및 토큰 저장"
echo "3. 각 workspace의 IDENTITY.md 확인 (온보딩 시 자동 생성)"
echo "4. openclaw gateway --port 28891 로 시작"
echo ""
echo "생성된 workspace 목록:"
for ws in "${WORKSPACES[@]}"; do
    echo "  - ~/.openclaw/workspaces/$ws"
done
```

---

## 13. 운영 명령어

```bash
# 게이트웨이 시작
openclaw gateway --port 28891 --verbose

# 상태 확인
openclaw status

# 설정 재적용 (게이트웨이 재시작)
openclaw restart

# 채널 연결 확인
openclaw channels list

# 페어링 관리
openclaw pairing list
openclaw pairing approve telegram <code>
openclaw pairing approve slack <code>

# 보안 진단
openclaw doctor

# 전체 보안 감사
openclaw audit --full

# 로그 확인
openclaw logs --follow

# 스킬 관리
openclaw skills list
openclaw skills reload

# 스킬 설치 (ClawHub)
clawhub search <keyword>
clawhub install <skill-slug>

# 설정 관리
openclaw configure          # 대화형 설정
openclaw setup --workspace ~/.openclaw/workspaces/personal  # workspace 재설정
```

---

## 14. 체크리스트

### 설치 및 인프라
- [ ] Node.js 22+ 설치 완료
- [ ] OpenClaw 글로벌 설치 완료
- [ ] 커스텀 포트 (28891) 설정
- [ ] loopback 바인딩 확인
- [ ] TLS 인증서 생성 및 적용
- [ ] 게이트웨이 인증 토큰 생성 및 Keychain 등록 (GATEWAY_AUTH_TOKEN)
- [ ] Anthropic API 키 등록 (openclaw models auth paste-token --provider anthropic)
- [ ] 방화벽 규칙 적용

### Workspace 구성
- [ ] 6개 workspace 디렉토리 생성 완료 (trading, personal, fect-api-portal, fect-app-portal, fect-app-admin, mvp-scaffold)
- [ ] 각 workspace에 부트스트랩 파일 구성 완료 (AGENTS.md, SOUL.md, USER.md)
- [ ] 각 workspace의 IDENTITY.md 생성 확인 (온보딩 후)
- [ ] 각 workspace에 MEMORY.md 생성 확인
- [ ] 각 workspace에 memory/ 디렉토리 존재 확인
- [ ] workspace별 스킬 디렉토리에 SKILL.md 작성 완료
- [ ] skills.entries에 스킬별 설정 등록
- [ ] workspaces Git 백업 설정 (선택)

### 에이전트 매핑
- [ ] agents.list에 6개 에이전트 정의 완료
- [ ] 각 에이전트의 workspace 경로가 올바른지 확인
- [ ] bindings 배열에 Telegram 그룹 → 에이전트 매핑 확인 (trading-agent, personal-agent)
- [ ] bindings 배열에 Slack 채널 → 에이전트 매핑 확인 (fect-api-agent, fect-app-agent, fect-admin-agent, mvp-agent)

### 에이전트 독립성
- [ ] 각 에이전트가 독립된 workspace를 사용하는지 확인
- [ ] 에이전트 간 세션이 격리되는지 확인
- [ ] cross-talk이 발생하지 않는지 확인

### 보안
- [ ] macOS Keychain에 모든 시크릿 저장
- [ ] dmPolicy: pairing 설정 확인
- [ ] DM 페어링으로 본인 사용자만 승인 (openclaw pairing approve)
- [ ] 샌드박스 모드 활성화 (sandbox.mode: non-main)
- [ ] 도구 정책 설정 확인 (tools.profile, deny 목록)
- [ ] 서드파티 스킬 코드 리뷰 완료

### 채널
- [ ] Telegram Bot 생성 및 토큰 저장
- [ ] Slack App 생성 및 토큰 저장
- [ ] 세션 격리 설정 확인 (session.scope)

### 운영
- [ ] 로깅 설정 확인 (logging.level, logging.file, logging.redactSensitive)
- [ ] openclaw doctor 통과
- [ ] openclaw audit --full 통과

---

## 15. 아키텍처 다이어그램

```
┌─────────────────────────────────────────────────────────────────┐
│                        외부 네트워크                              │
│  ┌──────────────┐                    ┌──────────────┐           │
│  │   Telegram   │                    │    Slack     │           │
│  │   Servers    │                    │   Servers    │           │
│  └──────┬───────┘                    └──────┬───────┘           │
└─────────┼───────────────────────────────────┼───────────────────┘
          │ (outbound only)                   │ (outbound only)
          ▼                                   ▼
┌─────────────────────────────────────────────────────────────────┐
│                        Mac Mini (localhost)                      │
│                                                                  │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │                   OpenClaw Gateway                          │ │
│  │                   (port 28891, loopback, TLS)               │ │
│  └──────────────────────┬─────────────────────────────────────┘ │
│                         │                                        │
│     ┌───────────────────┴───────────────────┐                   │
│     │            에이전트 라우터               │                   │
│     └───┬───────┬───────┬───────┬───────┬───┘                   │
│         │       │       │       │       │                        │
│  ┌──────┴─┐ ┌──┴────┐  │    ┌──┴────┐ ┌┴───────┐               │
│  │Telegram│ │Telegram│  │    │ Slack │ │ Slack  │               │
│  │개인 경계│ │개인 경계│  │    │회사 경계│ │회사 경계│               │
│  └──┬──┬──┘ └───────┘  │    └──┬────┘ └────────┘               │
│     │  │                │       │                                │
│     ▼  ▼                ▼       ▼                                │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │                   Agent Engine (6 에이전트)                   ││
│  │                                                              ││
│  │  Telegram (개인 접근 경계)          Slack (회사 접근 경계)       ││
│  │  ┌──────────────────────┐   ┌──────────────────────────┐    ││
│  │  │ trading-agent        │   │ fect-api-agent           │    ││
│  │  │ → workspaces/trading │   │ → workspaces/fect-api-.. │    ││
│  │  ├──────────────────────┤   ├──────────────────────────┤    ││
│  │  │ personal-agent       │   │ fect-app-agent           │    ││
│  │  │ → workspaces/personal│   │ → workspaces/fect-app-.. │    ││
│  │  └──────────────────────┘   ├──────────────────────────┤    ││
│  │                              │ fect-admin-agent         │    ││
│  │                              │ → workspaces/fect-app-.. │    ││
│  │                              ├──────────────────────────┤    ││
│  │                              │ mvp-agent               │    ││
│  │                              │ → workspaces/mvp-scaff.. │    ││
│  │                              └──────────────────────────┘    ││
│  │                                                              ││
│  │  각 에이전트: Docker Sandbox (network: none, read-only root) ││
│  └─────────────────────────────────────────────────────────────┘│
│                              │                                   │
│              ┌───────────────┼───────────────┐                  │
│              ▼               ▼               ▼                  │
│  ┌─────────────────┐ ┌─────────────┐ ┌─────────────────┐       │
│  │ macOS Keychain  │ │ Workspaces  │ │  Claude API     │       │
│  │ (암호화된 시크릿) │ │ (6개 독립)  │ │  (외부 LLM)     │       │
│  └─────────────────┘ └─────────────┘ └─────────────────┘       │
└─────────────────────────────────────────────────────────────────┘

에이전트 라우팅:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Telegram ──→ [trading-agent]     ──→ workspaces/trading/
         ──→ [personal-agent]    ──→ workspaces/personal/

Slack    ──→ [fect-api-agent]    ──→ workspaces/fect-api-portal/
         ──→ [fect-app-agent]    ──→ workspaces/fect-app-portal/
         ──→ [fect-admin-agent]  ──→ workspaces/fect-app-admin/
         ──→ [mvp-agent]         ──→ workspaces/mvp-scaffold/

보안 경계:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
✓ 외부에서 직접 접근 불가 (loopback binding)
✓ Telegram/Slack을 통한 인증된 접근만 허용
✓ 모든 에이전트 세션 샌드박스 실행
✓ 시크릿은 macOS Keychain에 암호화 저장
✓ DM 페어링 정책으로 미승인 사용자 차단
✓ 에이전트 간 완전 격리 (cross-talk 없음)
```

---

## 참고 자료

- [OpenClaw GitHub](https://github.com/openclaw/openclaw)
- [OpenClaw 공식 사이트](https://openclaw.ai/)
- [OpenClaw 공식 문서](https://docs.openclaw.ai/)
  - [Agent Workspace](https://docs.openclaw.ai/concepts/agent-workspace)
  - [Configuration](https://docs.openclaw.ai/gateway/configuration)
  - [Configuration Examples](https://docs.openclaw.ai/gateway/configuration-examples)
  - [Skills](https://docs.openclaw.ai/tools/skills)
  - [Security](https://docs.openclaw.ai/gateway/security)
  - [Onboarding Wizard](https://docs.openclaw.ai/start/wizard)
  - [CLI Reference](https://docs.openclaw.ai/cli)
  - [Troubleshooting](https://docs.openclaw.ai/gateway/troubleshooting)
- [OpenClaw 커뮤니티](https://open-claw.org/)
- [ClawHub 스킬 레지스트리](https://clawhub.com/)

---

*문서 생성일: 2026-02-06*
*최종 수정일: 2026-02-06*
*버전: 3.0*
