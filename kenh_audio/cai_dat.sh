#!/usr/bin/env bash
# Cài đặt kênh audio trên VPS Ubuntu 24.04. Chạy lại nhiều lần được (idempotent).
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"
buoc() { echo; echo "==> $*"; }

buoc "1/10 Cài gói hệ thống (apt)"
sudo apt-get update -y
sudo apt-get install -y python3-venv python3-pip ffmpeg fonts-dejavu-core git curl zstd

buoc "2/10 Thêm swap 4G nếu máy chưa có swap (máy 8 GB RAM chạy model 7B)"
if [ "$(swapon --show --noheadings | wc -l)" -eq 0 ]; then
  if [ ! -f /swapfile ]; then
    sudo fallocate -l 4G /swapfile
    sudo chmod 600 /swapfile
    sudo mkswap /swapfile
  fi
  sudo swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
else
  echo "Máy đã có swap, bỏ qua."
fi

buoc "3/10 Tạo môi trường Python (.venv) và cài thư viện"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu   # bản CPU, nhẹ hơn nhiều bản GPU
.venv/bin/pip install -r kenh_audio/requirements.txt

buoc "4/10 Tải font Be Vietnam Pro"
mkdir -p kenh_audio/fonts
FONT=kenh_audio/fonts/BeVietnamPro-ExtraBold.ttf
if [ ! -s "$FONT" ]; then
  curl -fL --retry 3 -o "$FONT.tmp" \
    "https://github.com/google/fonts/raw/main/ofl/bevietnampro/BeVietnamPro-ExtraBold.ttf"
  mv "$FONT.tmp" "$FONT"
else
  echo "Đã có font."
fi

buoc "5/10 Cài Ollama"
if ! command -v ollama >/dev/null 2>&1; then
  curl -fsSL https://ollama.com/install.sh | sh
else
  echo "Đã có Ollama."
fi

buoc "6/10 Tắt service Ollama (agent tự bật khi cần viết truyện)"
sudo systemctl disable --now ollama 2>/dev/null || echo "Không có service ollama, bỏ qua."

buoc "7/10 Tải model Ollama"
MODEL="$(python3 -c 'import tomllib,sys; print(tomllib.load(open(sys.argv[1],"rb"))["ollama"]["model"])' kenh_audio/cau_hinh.toml)"
echo "Model: $MODEL"
if ollama list 2>/dev/null | awk 'NR>1{print $1}' | grep -qx "$MODEL"; then
  echo "Đã có model."
else
  ollama serve >/dev/null 2>&1 &
  OLLAMA_PID=$!
  trap 'kill "$OLLAMA_PID" 2>/dev/null || true' EXIT
  for _ in $(seq 1 60); do
    (exec 3<>/dev/tcp/127.0.0.1/11434) 2>/dev/null && break
    sleep 1
  done
  ollama pull "$MODEL"
  kill "$OLLAMA_PID" 2>/dev/null || true
  wait "$OLLAMA_PID" 2>/dev/null || true
  trap - EXIT
fi

buoc "8/10 Tạo thư mục du_lieu/ và dau_ra/"
mkdir -p du_lieu dau_ra

buoc "8b. Tải sẵn model giọng đọc VieNeu (từ Hugging Face, một lần)"
.venv/bin/python -c "from vieneu import Vieneu; Vieneu(mode='v3turbo', backend='onnx'); print('Đã tải model VieNeu.')"

buoc "8c. Tải sẵn model vẽ nhân vật thumbnail sd-turbo (~2.5 GB, một lần)"
.venv/bin/python -c "from diffusers import AutoPipelineForText2Image as P; P.from_pretrained('stabilityai/sd-turbo'); print('xong')" \
  || echo "Chưa tải được model vẽ, thumbnail sẽ dùng bố cục không nhân vật."

buoc "9/10 Cài systemd user timer"
DICH="$HOME/.config/systemd/user"
mkdir -p "$DICH"
for f in kenh-audio.service kenh-audio.timer; do
  sed "s|__REPO__|$REPO|g" "kenh_audio/he_thong/$f" > "$DICH/$f"
done
systemctl --user daemon-reload
systemctl --user enable --now kenh-audio.timer

buoc "10/10 Bật linger để timer chạy khi không đăng nhập"
sudo loginctl enable-linger "$USER"

echo
echo "Xong. Bước tiếp theo: làm theo kenh_audio/HUONG_DAN.md (OAuth YouTube, đăng nhập, chạy thử)."
