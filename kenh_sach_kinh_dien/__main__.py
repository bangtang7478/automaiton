"""python -m kenh_sach_kinh_dien mau [thu_muc_ra]  -> dựng video mẫu từ kich_ban_mau.json (không cần Ollama, không đăng)."""
from __future__ import annotations

import sys
from pathlib import Path

from kenh_chung import cau_hinh

from . import kenh


def main(argv: list[str]) -> int:
    if not argv or argv[0] != "mau":
        print(__doc__)
        return 2
    cfg = cau_hinh.doc("kenh_sach_kinh_dien")
    ra = Path(argv[1]) if len(argv) > 1 else cau_hinh.duong_dau_ra(cfg) / "mau"
    kq = kenh.lam_mau(cfg, ra)
    print(f"video: {kq['video']} ({kq['thoi_luong']:.1f} giay, {kq['so_anh']} anh)\nthumbnail: {kq['thumbnail']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
