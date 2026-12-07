#!/usr/bin/env bash
# Cài nhanh kênh audio lên VPS bằng MỘT lệnh:
#   curl -fsSL https://raw.githubusercontent.com/bangtang7478/automaiton/kenh-audio-trung-sinh/kenh_audio/cai_nhanh.sh | bash
# Chạy lại lệnh này bất cứ lúc nào để cập nhật code mới nhất.
set -euo pipefail

REPO_URL="https://github.com/bangtang7478/automaiton"
NHANH="kenh-audio-trung-sinh"
THU_MUC="${KENH_THU_MUC:-$HOME/automaiton}"

echo "==> Cài git (nếu chưa có)"
if ! command -v git >/dev/null 2>&1; then
  sudo apt-get update -y && sudo apt-get install -y git
fi

if [ -d "$THU_MUC/.git" ]; then
  echo "==> Đã có code ở $THU_MUC, cập nhật bản mới nhất"
  git -C "$THU_MUC" fetch origin "$NHANH"
  git -C "$THU_MUC" checkout "$NHANH"
  git -C "$THU_MUC" pull --ff-only origin "$NHANH"
else
  echo "==> Tải code về $THU_MUC"
  git clone -b "$NHANH" "$REPO_URL" "$THU_MUC"
fi

echo "==> Cài đặt (lần đầu mất khoảng 15-25 phút do tải model AI)"
bash "$THU_MUC/kenh_audio/cai_dat.sh"

echo "==> Tạo lệnh tắt 'kenh'"
chmod +x "$THU_MUC/kenh_audio/kenh.sh"
sudo ln -sf "$THU_MUC/kenh_audio/kenh.sh" /usr/local/bin/kenh

cat <<'XONG'

============================================================
 CÀI XONG. Từ giờ anh chỉ cần gõ:   kenh
 (hiện menu chọn từng bước). Hoặc gõ thẳng:
   kenh nghe-thu    nghe thử các giọng nữ để chọn
   kenh thu         làm 1 video ngắn để xem thử
   kenh dang-nhap   đăng nhập YouTube (cần client_secret.json)
   kenh lam 3       làm 3 video và hẹn giờ đăng
   kenh trang-thai  xem máy, lịch chạy, video đã làm
============================================================
XONG
