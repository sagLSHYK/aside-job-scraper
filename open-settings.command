#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[안내] python3 가 설치되어 있지 않습니다."
  echo "https://www.python.org/downloads/ 에서 Python 3.9 이상을 설치한 뒤 다시 실행해 주세요."
  read -r -p "엔터를 누르면 창이 닫힙니다..." _
  exit 1
fi

python3 -c 'import sys; assert sys.version_info >= (3, 9)' || {
  echo "[안내] Python 3.9 이상이 필요합니다."
  read -r -p "엔터를 누르면 창이 닫힙니다..." _
  exit 1
}

python3 "./job_collector.py" web
