# UTM에서 Windows 11 ARM 설정 가이드

## 1. Windows 11 ARM ISO 다운로드

### 방법 A: CrystalFetch (권장)
```bash
# CrystalFetch 설치
brew install --cask crystalfetch

# 실행 후 Windows 11 ARM64 선택하여 다운로드
```

### 방법 B: UUP Dump (수동)
1. https://uupdump.net 접속
2. "Windows 11" 검색
3. arm64 버전 선택
4. "Download using aria2" 선택
5. 스크립트 실행하여 ISO 생성

### 방법 C: Microsoft 공식
1. https://www.microsoft.com/software-download/windows11arm64
2. Windows Insider Program 가입 필요

---

## 2. UTM에서 VM 생성

### 단계별 설정
1. UTM 실행 → "+" 버튼 → "Virtualize"
2. Operating System: "Windows"
3. "Import VHDX Image" 체크 해제
4. "Browse" → 다운로드한 ISO 선택

### VM 설정
- **Memory**: 4096 MB (최소 4GB)
- **CPU Cores**: 4 (권장)
- **Storage**: 64 GB (MT5 + Python용)
- **Network**: Shared Network

### SPICE Guest Tools
Windows 설치 후 UTM 도구 설치:
- https://mac.getutm.app/support/

---

## 3. Windows 설치

1. VM 시작
2. 언어/지역 선택
3. "I don't have a product key" 선택 (평가판)
4. Windows 11 Pro 선택
5. Custom Install → 전체 디스크 선택
6. 설치 완료 후 재부팅

---

## 4. MT5 설치

### PowerShell (관리자)
```powershell
# MT5 다운로드 및 설치
$url = "https://download.mql5.com/cdn/web/metaquotes.software.corp/mt5/mt5setup.exe"
Invoke-WebRequest -Uri $url -OutFile "mt5setup.exe"
Start-Process -Wait -FilePath ".\mt5setup.exe" -ArgumentList "/auto"
```

### Python 설치
```powershell
# Python 3.11 설치
winget install Python.Python.3.11

# 패키지 설치
pip install MetaTrader5 pandas numpy requests flask
```

---

## 5. 프로젝트 배포

### 파일 복사 (공유 폴더 사용)
1. UTM → VM 설정 → Sharing
2. 공유 폴더 추가: trading 폴더
3. Windows에서 네트워크 드라이브로 접근

### 또는 Git 사용
```powershell
winget install Git.Git
git clone [repository-url]
```

---

## 6. MT5 로그인

1. MT5 터미널 실행
2. File → Login to Trade Account
3. 서버: `InfinoxLimited-MT5Demo`
4. 로그인: [저장된 자격증명 사용]

---

## 7. 연동 테스트

```powershell
cd C:\trading
python src\mt5\mt5_connector.py
```

예상 출력:
```
✅ 연결 성공
   계정: 100100530
   서버: InfinoxLimited-MT5Demo
   잔고: $10000.00
```

---

## 8. 자동 시작 설정

```powershell
# 시작 프로그램에 추가
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut("$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\MT5.lnk")
$shortcut.TargetPath = "C:\Program Files\MetaTrader 5\terminal64.exe"
$shortcut.Save()
```

---

## 문제 해결

### MT5 연결 안 됨
- 방화벽 확인
- 서버 주소 확인
- 인터넷 연결 확인

### Python MT5 패키지 오류
```powershell
pip uninstall MetaTrader5
pip install MetaTrader5
```

### VM 느림
- Memory 증가 (6-8GB)
- CPU 코어 증가
- SSD 사용 권장
