#!/usr/bin/env bash
# Lệnh `kenh`: menu điều khiển các kênh. Gõ `kenh` để hiện menu, hoặc `kenh <lệnh> <ma_kenh>`.
set -uo pipefail
REPO="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
cd "$REPO" || exit 1
PY="$REPO/.venv/bin/python"
if [ ! -x "$PY" ]; then
  echo "Chưa cài đặt. Chạy: bash $REPO/kenh_chung/cai_nhanh.sh"; exit 1
fi
exec "$PY" -m kenh_chung "$@"
