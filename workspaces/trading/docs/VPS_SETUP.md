# Windows VPS MT5 설정 가이드

## 옵션 1: AWS Lightsail (권장)

### 1. 인스턴스 생성
1. https://lightsail.aws.amazon.com 접속
2. Create instance → Windows → Windows Server 2022
3. Plan: $12/월 (2GB RAM) 또는 $20/월 (4GB RAM)
4. Create!

### 2. 접속
1. 인스턴스 → Connect → RDP 클라이언트 다운로드
2. 또는 Mac에서: `brew install --cask microsoft-remote-desktop`
3. 기본 비밀번호는 Lightsail 콘솔에서 확인

### 3. MT5 설치
```powershell
# PowerShell에서 실행
# 1. MT5 다운로드
Invoke-WebRequest -Uri "https://download.mql5.com/cdn/web/metaquotes.software.corp/mt5/mt5setup.exe" -OutFile "mt5setup.exe"

# 2. 설치 (기본 경로)
.\mt5setup.exe /auto

# 3. Python 설치
Invoke-WebRequest -Uri "https://www.python.org/ftp/python/3.11.0/python-3.11.0-amd64.exe" -OutFile "python.exe"
.\python.exe /quiet InstallAllUsers=1 PrependPath=1

# 4. 패키지 설치
pip install MetaTrader5 pandas numpy requests
```

### 4. 프로젝트 배포
```powershell
# Git 설치
winget install Git.Git

# 프로젝트 다운로드 (또는 직접 복사)
git clone https://github.com/your-repo/trading.git
cd trading

# 설정 파일 생성
# config/.mt5_credentials.json 에 계정 정보 입력
```

### 5. MT5 로그인
1. MT5 터미널 실행
2. File → Login to Trade Account
3. 서버: InfinoxLimited-MT5Demo
4. 로그인/비밀번호 입력

### 6. 연동 테스트
```powershell
python src/mt5/mt5_connector.py
```

---

## 옵션 2: Vultr

### 가격
- Windows VPS: $24/월 (1 vCPU, 2GB RAM)
- https://www.vultr.com/products/cloud-compute/

### 생성
1. Deploy → Cloud Compute → Windows
2. 서울 또는 도쿄 리전 선택
3. Windows Server 2022

---

## 옵션 3: 로컬 가상화 (UTM/Parallels)

### UTM (무료)
1. `brew install --cask utm`
2. Windows 11 ARM ISO 다운로드
3. UTM에서 Windows VM 생성
4. MT5 + Python 설치

### Windows ARM ISO
- Microsoft 공식: https://www.microsoft.com/software-download/windows11arm64
- 또는 UUP dump: https://uupdump.net

---

## 자동 시작 설정

### Windows Task Scheduler
```powershell
# MT5 자동 시작
schtasks /create /tn "MT5 AutoStart" /tr "C:\Program Files\MetaTrader 5\terminal64.exe" /sc onlogon

# Python 스크립트 자동 시작
schtasks /create /tn "Trading Bot" /tr "python C:\trading\src\server\webhook_handler.py" /sc onlogon
```

---

## 비용 비교

| 서비스 | 사양 | 월 비용 |
|--------|------|---------|
| AWS Lightsail | 2GB RAM | $12 |
| AWS Lightsail | 4GB RAM | $20 |
| Vultr | 2GB RAM | $24 |
| Azure | 2GB RAM | ~$15 |
| UTM (로컬) | Mac 리소스 사용 | 무료 |
