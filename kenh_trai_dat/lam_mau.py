"""Video mẫu KHÔNG cần Ollama: dựng từ kich_ban_mau.json (dữ liệu USGS thật đã chụp + kịch bản viết tay) qua đúng đường dựng thật.

    python -m kenh_trai_dat.lam_mau [thu_muc_ra]      # mặc định /home/claude/ketqua/trai_dat
Xuất mau_dai.mp4 (bản dài rút gọn), mau_short.mp4, mau_thumb.jpg. Không có model Kokoro thì dựng im lặng (ghi rõ ra màn hình).
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from kenh_chung import cau_hinh, dung_video

from . import dung_ban, su_kien

MAU = Path(__file__).with_name("kich_ban_mau.json")


def doc_mau() -> dict:
    return json.loads(MAU.read_text("utf-8"))


def co_giong() -> bool:
    try:
        from kenh_chung import giong_doc
        giong_doc.dam_bao_model_kokoro()
        return True
    except Exception as e:  # noqa: BLE001
        print(f"Không có Kokoro ({type(e).__name__}): dựng im lặng", file=sys.stderr)
        return False


def doc_im_lang(cau: list[str]) -> list[dict]:
    return dung_video.uoc_luong_thoi_gian(cau, "en")


def dung(cfg: dict, thu_muc: Path, mau: dict | None = None) -> dict:
    mau = mau or doc_mau()
    thu_muc.mkdir(parents=True, exist_ok=True)
    doc = None if co_giong() else doc_im_lang
    ngay = datetime.strptime(mau["ngay"], "%Y-%m-%d")
    muc = [{"e": e, "kb": dung_ban.hoan_chinh(e, mau["kb"][e["id"]])} for e in mau["su_kien"]]
    gt = {"tieu_de": mau["giai_thich"]["tieu_de"], "cau": mau["giai_thich"]["cau"]}
    dai = dung_ban.lam_ban_tin(cfg, muc, gt, thu_muc / "dai", ngay, doc=doc)
    top = next(m for m in muc if m["e"]["id"] == mau["short"]["id"])
    kb_short = dung_ban.hoan_chinh(top["e"], mau["short"].get("kb") or mau["kb"][top["e"]["id"]])
    short = dung_ban.lam_short(cfg, top["e"], kb_short, thu_muc / "short", doc=doc)
    ra = {"dai": thu_muc / "mau_dai.mp4", "short": thu_muc / "mau_short.mp4", "thumb": thu_muc / "mau_thumb.jpg"}
    Path(dai["video"]).replace(ra["dai"])
    Path(short["video"]).replace(ra["short"])
    Path(dai["thumbnail"]).replace(ra["thumb"])
    return {**ra, "co_giong": doc is None, "thoi_luong_dai": dai["thoi_luong"], "thoi_luong_short": short["thoi_luong"], "moc": dai["moc"]}


def main() -> None:
    thu_muc = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/home/claude/ketqua/trai_dat")
    cfg = cau_hinh.doc("kenh_trai_dat")
    kq = dung(cfg, thu_muc)
    print(json.dumps({k: str(v) if isinstance(v, Path) else v for k, v in kq.items()}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
