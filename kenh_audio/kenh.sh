#!/usr/bin/env bash
# Lệnh điều khiển kênh audio trên VPS. Gõ `kenh` để hiện menu, hoặc `kenh <lệnh>`.
set -uo pipefail

REPO="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
cd "$REPO" || exit 1
PY="$REPO/.venv/bin/python"
DL="$REPO/du_lieu"
NHANH="kenh-audio-trung-sinh"

can_cai() {
  if [ ! -x "$PY" ]; then
    echo "Chưa cài đặt. Chạy: bash $REPO/kenh_audio/cai_dat.sh"; exit 1
  fi
}

cap_nhat() {
  echo "==> Cập nhật code mới nhất"
  git fetch origin "$NHANH" && git checkout "$NHANH" && git pull --ff-only origin "$NHANH" || {
    echo "Không cập nhật được (anh có sửa file trong repo không? xem: git status)"; return 1; }
  "$REPO/.venv/bin/pip" install -q -r kenh_audio/requirements.txt
  sudo timedatectl set-timezone Asia/Ho_Chi_Minh 2>/dev/null || true
  local dich="$HOME/.config/systemd/user"; mkdir -p "$dich"
  for f in kenh-audio.service kenh-audio.timer; do
    sed "s|__REPO__|$REPO|g" "kenh_audio/he_thong/$f" > "$dich/$f"
  done
  systemctl --user daemon-reload 2>/dev/null && systemctl --user enable --now kenh-audio.timer 2>/dev/null
  echo "Đã cập nhật."
}

trang_thai() {
  echo "== Máy"
  free -h | sed -n 1,2p
  df -h "$REPO" | tail -1 | awk '{print "Ổ đĩa: đã dùng "$3" / "$2" (còn "$4")"}'
  local trong_gb
  trong_gb="$(df -Pk "$REPO" | awk 'NR==2{printf "%d", $4/1048576}')"
  if [ -n "$trong_gb" ] && [ "$trong_gb" -lt 12 ]; then
    echo "CẢNH BÁO: ổ đĩa chỉ còn ${trong_gb} GB trống (< 12 GB), agent sẽ không tạo video mới. Xóa thư mục video đã đăng tay trong dau_ra/."
  fi
  if [ -f "$DL/token.json" ]; then
    local tuoi_ngay=$(( ( $(date +%s) - $(stat -c %Y "$DL/token.json") ) / 86400 ))
    echo "Token YouTube: ${tuoi_ngay} ngày tuổi"
    if [ "$tuoi_ngay" -gt 6 ]; then
      echo "CẢNH BÁO: Token có thể hết hạn (app ở chế độ Testing): chạy kenh dang-nhap"
    fi
  else
    echo "Token YouTube: chưa có (chạy kenh dang-nhap)"
  fi
  echo
  echo "== Lịch tự chạy hằng đêm"
  systemctl --user list-timers kenh-audio.timer --no-pager 2>/dev/null | head -3 || echo "(chưa bật)"
  if systemctl --user is-active --quiet kenh-audio.service 2>/dev/null; then echo ">> Agent ĐANG CHẠY"; fi
  echo
  echo "== Đăng tự động"
  "$PY" - "$DL/kiem_duyet.json" <<'PYEOF'
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
try:
    d = json.loads(p.read_text("utf-8")) if p.exists() else {}
except ValueError:
    d = {}
if d.get("da_duyet"):
    print("Đăng tự động: ĐÃ BẬT (YouTube đã duyệt)")
else:
    print(f"Đăng tự động: CHƯA (đang chờ YouTube duyệt, đăng tay theo dang_tay.txt; kiểm tra lần cuối: {d.get('lan_kiem_tra_cuoi', 'chưa kiểm tra')[:16]})")
PYEOF
  echo
  echo "== Video"
  if [ -d "$REPO/dau_ra" ]; then
    "$PY" - "$REPO/dau_ra" <<'PYEOF'
import json, re, sys
from pathlib import Path
goc = Path(sys.argv[1])
ds = sorted(d for d in goc.iterdir() if d.is_dir() and re.match(r"^\d{8}-\d{6}-\d+$", d.name))
if not ds:
    print("(chưa có video nào)")
for d in ds[-15:]:
    tt = json.loads((d / "trang_thai.json").read_text("utf-8")) if (d / "trang_thai.json").exists() else {}
    kb = json.loads((d / "kich_ban.json").read_text("utf-8")) if (d / "kich_ban.json").exists() else {}
    if tt.get("video_id") == "dang-tay":
        buoc = "ĐÃ ĐĂNG TAY"
    elif tt.get("video_id"):
        buoc = f"ĐÃ ĐĂNG https://youtu.be/{tt['video_id']} (công khai: {tt.get('gio_dang', '?')[:16]})"
    elif tt.get("cho_dang_tay"):
        buoc = f"XONG, chờ đăng tay lúc {tt.get('gio_dang', '?')[11:16]} ngày {tt.get('gio_dang', '?')[8:10]}/{tt.get('gio_dang', '?')[5:7]} ({d})"
    elif tt.get("video_xong"):
        buoc = "đã dựng, chờ đăng"
    elif tt.get("thoi_luong"):
        buoc = "đã có giọng đọc"
    elif kb:
        buoc = "đã có kịch bản"
    else:
        so = len(list(d.glob("chuong_*.json")))
        buoc = f"đang viết ({so} chương)"
    print(f"- {d.name}: {kb.get('tieu_de', '...')[:60]} | {buoc}")
PYEOF
  else
    echo "(chưa có video nào)"
  fi
}

chay_lenh() {
  local lenh="${1:-}"; shift || true
  case "$lenh" in
    cap-nhat)    cap_nhat ;;
    nghe-thu)    can_cai; "$PY" -m kenh_audio nghe-thu
                 echo; echo "Tải file về laptop để nghe (chạy trên laptop):"
                 echo "  scp -r $(whoami)@<IP-VPS>:$REPO/dau_ra/nghe_thu ."
                 echo "Chọn xong: sửa dòng vieneu_voice trong kenh_audio/cau_hinh.toml (kenh sua-cau-hinh)" ;;
    thu)         can_cai; "$PY" -m kenh_audio thu ;;
    dang-nhap)   can_cai
                 if [ ! -f "$DL/client_secret.json" ]; then
                   echo "Thiếu $DL/client_secret.json. Xem mục 2 trong kenh_audio/HUONG_DAN.md, rồi copy lên bằng:"
                   echo "  scp client_secret.json $(whoami)@<IP-VPS>:$DL/"; exit 1
                 fi
                 "$PY" -m kenh_audio dang-nhap ;;
    lam)         can_cai; "$PY" -m kenh_audio lam --so-video "${1:-1}" ;;
    lam-nen)     can_cai; systemctl --user start --no-block kenh-audio.service
                 echo "Agent đang chạy nền (tắt SSH vẫn chạy). Xem tiến độ: kenh nhat-ky" ;;
    nhat-ky)     tail -n 40 -f "$DL/nhat_ky.log" ;;
    kiem-tra-duyet) can_cai; "$PY" -m kenh_audio kiem-tra-duyet ;;
    lam-moi-anh) can_cai; "$PY" -m kenh_audio lam-moi-anh ;;
    trang-thai)  trang_thai ;;
    sua-cau-hinh) mkdir -p "$DL"
                 [ -f "$DL/cau_hinh_rieng.toml" ] || printf '# Chỗ anh tự chỉnh. Chỉ ghi mục muốn đổi, ví dụ:\n# [kenh]\n# ten_kenh = "Tên kênh"\n# [youtube]\n# gio_dang = ["11:00", "19:00"]\n# Xem đủ các mục trong kenh_audio/cau_hinh.toml\n' > "$DL/cau_hinh_rieng.toml"
                 "${EDITOR:-nano}" "$DL/cau_hinh_rieng.toml" ;;
    bat-tu-dong) systemctl --user enable --now kenh-audio.timer && echo "Đã bật: tự làm video lúc 01:00 mỗi đêm." ;;
    tat-tu-dong) systemctl --user disable --now kenh-audio.timer && echo "Đã tắt tự chạy hằng đêm." ;;
    ""|menu)     menu ;;
    *)           echo "Lệnh không rõ: $lenh"; echo "Các lệnh: cap-nhat nghe-thu thu dang-nhap lam [N] lam-nen nhat-ky trang-thai kiem-tra-duyet lam-moi-anh sua-cau-hinh bat-tu-dong tat-tu-dong"; exit 1 ;;
  esac
}

menu() {
  cat <<'MENU'

 ===== KÊNH AUDIO TRUYỆN TRÙNG SINH =====
  1) Nghe thử các giọng nữ để chọn giọng
  2) Làm 1 video ngắn để xem thử (không đăng)
  3) Đăng nhập YouTube (làm 1 lần)
  4) Làm video thật và hẹn giờ đăng (chạy nền, tắt SSH vẫn chạy)
  5) Xem nhật ký đang chạy (Ctrl+C để thoát)
  6) Xem trạng thái máy, lịch, video
  7) Sửa cấu hình (giọng, giờ đăng, số video/ngày)
  8) Cập nhật code mới nhất
  9) Bật / tắt tự làm video mỗi đêm
  0) Thoát
MENU
  read -rp " Chọn số: " so < /dev/tty
  case "$so" in
    1) chay_lenh nghe-thu ;;
    2) chay_lenh thu ;;
    3) chay_lenh dang-nhap ;;
    4) chay_lenh lam-nen ;;
    5) chay_lenh nhat-ky ;;
    6) chay_lenh trang-thai ;;
    7) chay_lenh sua-cau-hinh ;;
    8) chay_lenh cap-nhat ;;
    9) if systemctl --user is-enabled --quiet kenh-audio.timer 2>/dev/null; then chay_lenh tat-tu-dong; else chay_lenh bat-tu-dong; fi ;;
    0|"") exit 0 ;;
    *) echo "Không có lựa chọn $so" ;;
  esac
}

chay_lenh "$@"
