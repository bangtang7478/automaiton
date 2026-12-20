"""python -m kenh_lua_dao.mau [thu_muc_ra] : dựng video mẫu từ kich_ban_mau.json qua đường dựng thật (không cần Ollama).

Ra: mau_dai.mp4, mau_short.mp4, mau_thumb.jpg. Kokoro không tải được thì dựng im lặng (in rõ).
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from kenh_chung import cau_hinh

from . import dung_ban

MAU = Path(__file__).with_name("kich_ban_mau.json")


def lam_mau(cfg: dict, ra: Path, tam: Path | None = None) -> dict:
    ra = Path(ra)
    ra.mkdir(parents=True, exist_ok=True)
    tam = Path(tam or ra / "_tam")
    kb = json.loads(MAU.read_text("utf-8"))
    d = dung_ban.lam_dai(cfg, kb["dai"], tam / "dai")
    s = dung_ban.lam_short(cfg, kb["short"], tam / "short")
    shutil.copy2(d["video"], ra / "mau_dai.mp4")
    shutil.copy2(s["video"], ra / "mau_short.mp4")
    shutil.copy2(d["thumbnail"], ra / "mau_thumb.jpg")
    return {"dai": d, "short": s, "im_lang": d["im_lang"] or s["im_lang"], "ra": ra}


if __name__ == "__main__":
    cfg = cau_hinh.doc("kenh_lua_dao")
    kq = lam_mau(cfg, Path(sys.argv[1] if len(sys.argv) > 1 else "/home/claude/ketqua/lua_dao"))
    print(f"dai {kq['dai']['thoi_luong']:.1f}s, short {kq['short']['thoi_luong']:.1f}s, giong {cfg['giong']['voice']}, im_lang={kq['im_lang']}")
