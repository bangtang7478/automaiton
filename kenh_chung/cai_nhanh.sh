#!/usr/bin/env bash
# Cài nhanh lõi kênh chung lên VPS Ubuntu 24.04 bằng MỘT lệnh:
#   curl -fsSL https://raw.githubusercontent.com/bangtang7478/automaiton/kenh-chung/kenh_chung/cai_nhanh.sh | bash
# Chạy lại lệnh này bất cứ lúc nào để cập nhật. Biến: KENH_NHANH (nhánh), KENH_THU_MUC (thư mục cài).
set -euo pipefail

REPO_URL="https://github.com/bangtang7478/automaiton"
NHANH="${KENH_NHANH:-kenh-chung}"
THU_MUC="${KENH_THU_MUC:-$HOME/automaiton}"
SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO="sudo"

echo "==> Cài gói hệ thống (ffmpeg, font có dấu, python venv, git)"
$SUDO apt-get update -y
$SUDO apt-get install -y ffmpeg fonts-dejavu libcairo2 libfreetype6 python3-venv python3-pip git curl

if [ -d "$THU_MUC/.git" ]; then
  echo "==> Đã có code ở $THU_MUC, cập nhật"
  git -C "$THU_MUC" fetch origin "$NHANH"
  git -C "$THU_MUC" checkout "$NHANH"
  git -C "$THU_MUC" pull --ff-only origin "$NHANH"
else
  echo "==> Tải code về $THU_MUC (nhánh $NHANH)"
  git clone -b "$NHANH" "$REPO_URL" "$THU_MUC"
fi
cd "$THU_MUC"

echo "==> Tạo môi trường Python và cài thư viện (vài phút)"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r kenh_chung/requirements.txt

echo "==> Tải model giọng đọc Kokoro (~350 MB, một lần)"
mkdir -p models
.venv/bin/python - <<'PY'
from kenh_chung import giong_doc
print(giong_doc.dam_bao_model_kokoro())
PY

echo "==> Đặt múi giờ Việt Nam và tạo lệnh tắt 'kenh'"
$SUDO timedatectl set-timezone Asia/Ho_Chi_Minh 2>/dev/null || true
chmod +x kenh_chung/kenh.sh
$SUDO ln -sf "$THU_MUC/kenh_chung/kenh.sh" /usr/local/bin/kenh

cat <<'XONG'

============================================================
 CÀI XONG. Từ giờ chỉ cần gõ:   kenh
 Model giọng Việt (VieNeu) sẽ tự tải ở lần đọc tiếng Việt đầu tiên.
 Ollama (viết kịch bản) cài riêng nếu kênh cần: xem HUONG_DAN.md
============================================================
XONG
