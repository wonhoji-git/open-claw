#!/bin/bash
# Windows VPS MT5 설정 스크립트
# AWS Lightsail / Vultr / DigitalOcean 용

echo "=========================================="
echo "MT5 트레이딩 시스템 VPS 설정"
echo "=========================================="

# 1. Python 설치 (Windows용)
echo "[1/5] Python 설치 확인..."
if ! command -v python &> /dev/null; then
    echo "Python 설치 필요: https://python.org/downloads"
    echo "설치 시 'Add to PATH' 체크 필수!"
    exit 1
fi

# 2. 필요 패키지 설치
echo "[2/5] Python 패키지 설치..."
pip install MetaTrader5 pandas numpy

# 3. MT5 터미널 설치 확인
echo "[3/5] MT5 터미널 확인..."
MT5_PATH="C:\Program Files\MetaTrader 5\terminal64.exe"
if [ ! -f "$MT5_PATH" ]; then
    echo "MT5 터미널 설치 필요"
    echo "다운로드: https://www.metatrader5.com/en/download"
    echo "또는 인피녹스에서 다운로드"
fi

# 4. 프로젝트 클론 (Git 사용 시)
echo "[4/5] 프로젝트 설정..."
# git clone https://github.com/your-repo/trading-system.git
# cd trading-system

# 5. 설정 파일 생성
echo "[5/5] 설정 파일 확인..."
CONFIG_FILE="config/.mt5_credentials.json"
if [ ! -f "$CONFIG_FILE" ]; then
    echo "설정 파일 생성 필요: $CONFIG_FILE"
fi

echo ""
echo "=========================================="
echo "설정 완료! 다음 단계:"
echo "1. MT5 터미널에서 인피녹스 서버 로그인"
echo "2. python src/mt5/mt5_connector.py 실행"
echo "=========================================="
