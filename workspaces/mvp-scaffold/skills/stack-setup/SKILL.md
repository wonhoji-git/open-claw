---
name: stack-setup
description: 기술 스택 선정 가이드 및 초기 설정
user-invocable: true
---
# Stack Setup Skill

## 목적
- 프로젝트 요구사항에 맞는 기술 스택 추천
- 선택된 스택의 초기 설정 자동화
- 스택 간 호환성 검증
- 개발 환경 설정

## 지원 스택 옵션

### Backend
| 옵션 | 적합한 경우 |
|------|-----------|
| NestJS + TypeORM | 기본값, 엔터프라이즈급 API |
| NestJS + Prisma | 빠른 개발, 타입 안전 ORM |
| Express + Drizzle | 경량 API, 마이크로서비스 |

### Frontend
| 옵션 | 적합한 경우 |
|------|-----------|
| Next.js + TailwindCSS | 기본값, SEO 필요 시 |
| Vite + React + TailwindCSS | SPA, SEO 불필요 시 |

### Database
| 옵션 | 적합한 경우 |
|------|-----------|
| PostgreSQL | 기본값, 관계형 데이터 |
| MongoDB | 비정형 데이터, 빠른 프로토타이핑 |
| SQLite | 임베디드, 소규모 프로젝트 |

### Infra
| 옵션 | 적합한 경우 |
|------|-----------|
| Docker Compose | 기본값, 로컬 개발 |
| Kubernetes | 대규모 배포 |

## 설정 프로세스
1. 요구사항 분석 (규모, 팀, 기간)
2. 스택 추천 및 근거 제시
3. 사용자 최종 선택
4. 초기 설정 실행
