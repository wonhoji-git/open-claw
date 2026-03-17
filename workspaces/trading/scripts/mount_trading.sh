#!/bin/bash
# SMB 공유 폴더 자동 마운트 및 연결 유지 스크립트

MOUNT_POINT="/Volumes/trading"
SMB_PATH="//astravision@192.168.64.2/trading"
LOG_FILE="/tmp/mount_trading.log"

log() {
    echo "$(date '+%Y-%m-%d %H:%M:%S') $1" >> "$LOG_FILE"
}

check_mount() {
    if /sbin/mount | grep -q "$MOUNT_POINT"; then
        return 0  # 마운트됨
    else
        return 1  # 마운트 안됨
    fi
}

do_mount() {
    log "마운트 시도: $SMB_PATH -> $MOUNT_POINT"
    
    # 마운트 포인트 생성
    if [ ! -d "$MOUNT_POINT" ]; then
        sudo mkdir -p "$MOUNT_POINT"
    fi
    
    # SMB 마운트 (키체인에서 비밀번호 가져오기)
    /sbin/mount_smbfs "$SMB_PATH" "$MOUNT_POINT" 2>> "$LOG_FILE"
    
    if check_mount; then
        log "마운트 성공"
        return 0
    else
        log "마운트 실패"
        return 1
    fi
}

# 메인 로직
case "$1" in
    check)
        if check_mount; then
            echo "✅ 마운트됨: $MOUNT_POINT"
            exit 0
        else
            echo "❌ 마운트 안됨"
            exit 1
        fi
        ;;
    mount)
        if check_mount; then
            echo "✅ 이미 마운트됨"
        else
            do_mount
        fi
        ;;
    watch)
        # 연결 유지 모드 (60초마다 체크)
        echo "🔄 연결 감시 시작 (60초 간격)"
        while true; do
            if ! check_mount; then
                echo "⚠️ 연결 끊김 감지 - 재연결 시도"
                do_mount
            fi
            sleep 60
        done
        ;;
    *)
        echo "사용법: $0 {check|mount|watch}"
        exit 1
        ;;
esac
