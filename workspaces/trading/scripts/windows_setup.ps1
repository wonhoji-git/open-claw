# Windows 11 ARM - MT5 + Python 자동 설치 스크립트
# PowerShell을 관리자 권한으로 실행 후 이 스크립트 붙여넣기

Write-Host "=== MT5 Trading System Setup ===" -ForegroundColor Green

# 1. Python 3.11 설치
Write-Host "`n[1/4] Python 3.11 다운로드 중..." -ForegroundColor Yellow
$pythonUrl = "https://www.python.org/ftp/python/3.11.9/python-3.11.9-arm64.exe"
$pythonInstaller = "$env:TEMP\python-3.11.9-arm64.exe"
Invoke-WebRequest -Uri $pythonUrl -OutFile $pythonInstaller

Write-Host "[1/4] Python 3.11 설치 중..." -ForegroundColor Yellow
Start-Process -FilePath $pythonInstaller -ArgumentList "/quiet InstallAllUsers=1 PrependPath=1" -Wait
Remove-Item $pythonInstaller

# PATH 새로고침
$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")

Write-Host "[1/4] Python 설치 완료!" -ForegroundColor Green

# 2. MT5 설치
Write-Host "`n[2/4] MetaTrader 5 다운로드 중..." -ForegroundColor Yellow
$mt5Url = "https://download.mql5.com/cdn/web/metaquotes.software.corp/mt5/mt5setup.exe"
$mt5Installer = "$env:TEMP\mt5setup.exe"
Invoke-WebRequest -Uri $mt5Url -OutFile $mt5Installer

Write-Host "[2/4] MetaTrader 5 설치 중..." -ForegroundColor Yellow
Start-Process -FilePath $mt5Installer -ArgumentList "/auto" -Wait
Remove-Item $mt5Installer
Write-Host "[2/4] MT5 설치 완료!" -ForegroundColor Green

# 3. Python 패키지 설치
Write-Host "`n[3/4] Python 패키지 설치 중..." -ForegroundColor Yellow
python -m pip install --upgrade pip
pip install MetaTrader5 pandas numpy ta-lib-bin

Write-Host "[3/4] 패키지 설치 완료!" -ForegroundColor Green

# 4. 작업 디렉토리 생성
Write-Host "`n[4/4] 작업 환경 설정 중..." -ForegroundColor Yellow
$workDir = "$env:USERPROFILE\trading"
New-Item -ItemType Directory -Force -Path $workDir | Out-Null

# 테스트 스크립트 생성
$testScript = @"
import MetaTrader5 as mt5

print("=== MT5 Connection Test ===")

if not mt5.initialize():
    print(f"MT5 초기화 실패: {mt5.last_error()}")
    quit()

print("MT5 초기화 성공!")
print(f"버전: {mt5.version()}")

# 계정 정보
account = mt5.account_info()
if account:
    print(f"브로커: {account.company}")
    print(f"서버: {account.server}")
    print(f"계정: {account.login}")
    print(f"잔고: {account.balance}")

# 심볼 확인
symbols = ["USTEC", "XAUUSD", "BTCUSD"]
print(f"\n심볼 확인:")
for sym in symbols:
    info = mt5.symbol_info(sym)
    if info:
        print(f"  {sym}: 사용가능")
    else:
        print(f"  {sym}: 없음")

mt5.shutdown()
print("\n테스트 완료!")
"@

$testScript | Out-File -FilePath "$workDir\test_mt5.py" -Encoding UTF8

Write-Host "[4/4] 설정 완료!" -ForegroundColor Green

Write-Host "`n=== 설치 완료 ===" -ForegroundColor Green
Write-Host "다음 단계:" -ForegroundColor Cyan
Write-Host "1. MT5 실행 후 Infinox 데모 계정 로그인"
Write-Host "   - 서버: InfinoxLimited-MT5Demo"
Write-Host "   - 로그인: 100100530"
Write-Host "2. MT5 로그인 후 테스트:"
Write-Host "   cd $workDir"
Write-Host "   python test_mt5.py"
