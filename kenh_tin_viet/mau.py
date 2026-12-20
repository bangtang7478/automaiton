"""Làm video MẪU từ tin thật 24 giờ qua: 1 Short + 1 bản tin dài, KHÔNG đăng, không ghi hàng đợi.

    KENH_MAU_MODEL=qwen2.5:3b python -m kenh_tin_viet.mau /home/claude/mau/tin_viet

Xuất short.mp4, ban_tin_dai.mp4, thumbnail.jpg, mo_ta.txt (kèm khối nguồn nội bộ để đối chiếu).
Mẫu dùng đúng đường chạy thật (nguon -> loc_tin -> kich_ban + kiem_dinh -> dung); chỉ khác là không có hàng đợi.
"""
from __future__ import annotations

import contextlib
import json
import logging
import os
import shutil
import sys
import time
from pathlib import Path

from kenh_chung import cau_hinh, ollama

from . import ban_do, dung, do_hoa, kenh, kich_ban, loc_tin, mo_ta, nguon

log = logging.getLogger("kenh_tin_viet.mau")


def chon_da_dang(uvs: list[dict], so: int) -> list[dict]:
    """Chọn `so` ứng viên điểm cao, khác chuyên mục."""
    thay, kq = set(), []
    for u in uvs:
        cm = do_hoa.chuyen_muc(u["chinh"]["tieu_de"] + " " + u["chinh"].get("tom_tat", ""))
        if cm in thay:
            continue
        thay.add(cm)
        kq.append(u)
        if len(kq) >= so:
            break
    return kq


def doc_kich_ban_tay() -> dict:
    """Kịch bản viết tay dự phòng (KENH_MAU_KICH_BAN=file.json: {"mảnh tiêu đề tin": {"tieu_de","cau"}}), chỉ dùng cho MẪU
    khi máy không đủ nhanh để chạy Ollama. Vẫn đi qua đúng kiểm hình thức + kiem_dinh với bài nguồn."""
    p = os.environ.get("KENH_MAU_KICH_BAN")
    return json.loads(Path(p).read_text("utf-8")) if p else {}


def sinh_tay(tay: dict, tieu_de: str):
    for khoa, kb in tay.items():
        if khoa in tieu_de:
            txt = "TIEU_DE: " + kb["tieu_de"] + "\n" + "\n".join(f"{i}. {c}" for i, c in enumerate(kb["cau"], 1))
            return lambda p, h: txt
    return None


def viet_mau(cfg: dict, u: dict, kieu: str, tay: dict, nam: int) -> dict | None:
    """Viết bằng Ollama; nếu có kịch bản tay cho tin này (và KENH_MAU_UU_TIEN_TAY=1) thì dùng kịch bản tay. Ghi rõ người viết."""
    sinh = sinh_tay(tay, u["chinh"]["tieu_de"]) if os.environ.get("KENH_MAU_UU_TIEN_TAY") else None
    kb = kenh.viet_tin(cfg, u, kieu, sinh=sinh, nam=nam)
    if kb:
        kb["tac_gia"] = "viết tay (Claude), theo đúng prompt, chỉ dữ kiện bài nguồn" if sinh else f"Ollama {cfg['ollama']['model']}"
    return kb


def main(ra: str | Path, so_ban_tin: int = 4) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    ra = Path(ra)
    ra.mkdir(parents=True, exist_ok=True)
    cfg = cau_hinh.doc("kenh_tin_viet")
    if os.environ.get("KENH_MAU_MODEL"):
        cfg["ollama"]["model"] = os.environ["KENH_MAU_MODEL"]
    lam = cau_hinh.duong_du_lieu(cfg) / "mau_tam"
    t0 = time.time()
    bay = kenh.bay_gio(cfg)
    tin, bao_cao = nguon.doc_tat_ca(cfg, 24)
    uvs = loc_tin.chon_ung_vien(tin)
    log.info("Feed: %s", json.dumps(bao_cao, ensure_ascii=False))
    log.info("%d tin -> %d ứng viên", len(tin), len(uvs))
    # ưu tiên bài của cơ quan, đủ dài, mới
    uvs = [u for u in uvs if u["chinh"]["loai"] == "co_quan" or len(u["cum"]) >= 2]
    tay = doc_kich_ban_tay()
    chon = [x for x in os.environ.get("KENH_MAU_CHON", "").split("|") if x]   # tiêu đề (mảnh): đầu tiên = Short, còn lại = bản tin dài
    if chon:
        theo = [next((u for u in uvs if k in u["chinh"]["tieu_de"]), None) for k in chon]
        if None in theo:
            log.error("Không thấy tin theo khoá: %s", [k for k, u in zip(chon, theo) if u is None])
            return 1
        uvs = theo
    # Short: tin có địa phương (để có bản đồ) và điểm cao
    ung_short = [uvs[0]] if chon else ([u for u in uvs if ban_do.tim_dia_danh(
        u["chinh"]["tieu_de"] + " " + u["chinh"].get("tom_tat", ""), u["chinh"]["tieu_de"])][:6] or uvs[:6])
    kb_short, u_short = None, None
    with (contextlib.nullcontext() if os.environ.get("KENH_MAU_UU_TIEN_TAY") else ollama.ollama(cfg)):
        for u in ung_short:
            t1 = time.time()
            kb_short = viet_mau(cfg, u, "short", tay, bay.year)
            log.info("Viết Short '%s': %s (%.0fs)", u["chinh"]["tieu_de"][:60], "đạt" if kb_short else "bỏ", time.time() - t1)
            if kb_short:
                u_short = u
                break
        if not kb_short:
            log.error("Không viết được Short đạt kiểm định")
            return 1
        ids_short = {t["url"] for t in u_short["cum"]}
        khac = [u for u in uvs if u["id"] != u_short["id"] and not (ids_short & {t["url"] for t in u["cum"]})]
        khac = [u for u in khac if loc_tin.giong_nhau(u["chinh"], u_short["chinh"]) < 0.5]
        ds_bt = khac if chon else chon_da_dang(khac, so_ban_tin + 4)
        kb_bt = []
        for u in ds_bt:
            if len(kb_bt) >= so_ban_tin:
                break
            t1 = time.time()
            k = viet_mau(cfg, u, "dai", tay, bay.year)
            log.info("Viết mục '%s': %s (%.0fs)", u["chinh"]["tieu_de"][:60], "đạt" if k else "bỏ", time.time() - t1)
            if k:
                kb_bt.append(k)
    t_viet = time.time() - t0
    if len(kb_bt) < 3:
        log.error("Chỉ có %d tin đạt cho bản tin dài", len(kb_bt))
        return 1
    log.info("Viết kịch bản xong sau %.0fs; dựng Short", t_viet)
    t1 = time.time()
    s = dung.dung_short(cfg, kb_short, lam / "short", ra / "short.mp4")
    kb_short = dict(kb_short, cau=s["cau"])
    t_short = time.time() - t1
    log.info("Short %.1fs (dựng %.0fs)", s["thoi_luong"], t_short)
    t1 = time.time()
    ngay_chu = f"ngày {bay.day} tháng {bay.month} năm {bay.year}"
    b = dung.dung_ban_tin(cfg, kb_bt, lam / "ban_tin", ra / "ban_tin_dai.mp4", ngay_chu=ngay_chu)
    t_dai = time.time() - t1
    log.info("Bản tin dài %.1fs (dựng %.0fs)", b["thoi_luong"], t_dai)
    kenh.tao_thumbnail(cfg, "", "mau", ra / "thumbnail.jpg", lam / "hinh", chu=f"Bản tin {bay.day}/{bay.month}")
    md = [f"== SHORT ({s['thoi_luong']:.0f}s) ==", mo_ta.tieu_de_yt(kb_short["tieu_de"], True), "", mo_ta.mo_ta_short(cfg, kb_short), "",
          f"== BẢN TIN DÀI ({b['thoi_luong']:.0f}s) ==",
          kenh.tieu_de_ban_tin(bay, kb_bt), "",
          mo_ta.mo_ta_ban_tin(cfg, kb_bt, b["moc_chuong"], f"{bay.day}/{bay.month}/{bay.year}"), "",
          "== NGUỒN NỘI BỘ (để đối chiếu, KHÔNG đăng) ==", "Short:", mo_ta.nguon_noi_bo_text([kb_short]), "",
          "Bản tin dài:", mo_ta.nguon_noi_bo_text(kb_bt), "",
          "Người viết kịch bản (mọi kịch bản đều qua kiểm hình thức + kiem_dinh với văn bản bài nguồn):",
          f"  Short: {kb_short['tac_gia']} (số lần viết {kb_short['so_lan_viet']})"]
    md += [f"  Mục {i}: {k['tac_gia']} (số lần viết {k['so_lan_viet']})" for i, k in enumerate(kb_bt, 1)]
    md += [
          f"Thời gian: viết kịch bản {t_viet:.0f}s, dựng Short {t_short:.0f}s, dựng bản tin dài {t_dai:.0f}s"]
    (ra / "mo_ta.txt").write_text("\n".join(md), "utf-8")
    log.info("Xong sau %.0fs", time.time() - t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "/home/claude/mau/tin_viet"))
