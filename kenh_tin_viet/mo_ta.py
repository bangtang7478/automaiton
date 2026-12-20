"""Tiêu đề, mô tả, thẻ YouTube. Mô tả công khai chỉ ghi TÊN báo; URL nguồn chỉ lưu nội bộ."""
from __future__ import annotations

import re

from . import dung


def ten_nguon(cum: list[dict]) -> list[str]:
    """Tên các nguồn trong cụm, cơ quan trước, không trùng."""
    thay, kq = set(), []
    for t in sorted(cum, key=lambda t: t["loai"] != "co_quan"):
        if t["ma_nguon"] not in thay:
            thay.add(t["ma_nguon"])
            kq.append(t["nguon"])
    return kq


CHAN = ("Nội dung được tổng hợp từ các nguồn tin công khai; lời đọc bằng giọng tổng hợp (AI). "
        "Thông tin có thể được cập nhật, vui lòng đối chiếu nguồn chính thức.")


def tieu_de_yt(tieu_de: str, short: bool = True) -> str:
    t = re.sub(r"\s+", " ", tieu_de).strip().rstrip(".")
    if len(t) > 92:
        t = t[:91].rsplit(" ", 1)[0] + "…"
    return t + (" #Shorts" if short and len(t) + 8 <= 100 else "")


def the_yt(cfg: dict, tieu_de: str) -> list[str]:
    them = [w for w in re.findall(r"[^\W\d_]{4,}", tieu_de.lower())][:4]
    kq = list(cfg["youtube"].get("the_mac_dinh", []))
    for w in them:
        if w not in kq:
            kq.append(w)
    return kq[:15]


def mo_ta_short(cfg: dict, tin: dict) -> str:
    nguon = ", ".join(ten_nguon(tin["chinh_cum"]))
    return (f"{tin['tieu_de']}\n\n{' '.join(tin['cau'][:2])}\n\nNguồn tin: {nguon}.\n\n{CHAN}\n\n"
            "#tintuc #thoisu #vietnam #shorts")


def mo_ta_ban_tin(cfg: dict, tin_ds: list[dict], moc_chuong: list[tuple[str, float]], ngay_chu: str) -> str:
    dong = [f"Bản tin tổng hợp tối {ngay_chu}: {len(tin_ds)} tin đáng chú ý trong ngày.", "", "Mục lục:"]
    for nhan, t in moc_chuong:
        dong.append(f"{dung.dinh_dang_gio(t)} {nhan}")
    nguon = sorted({n for t in tin_ds for n in ten_nguon(t["chinh_cum"])})
    dong += ["", f"Nguồn tin: {', '.join(nguon)}.", "", CHAN, "", "#tintuc #thoisu #bantin #vietnam"]
    return "\n".join(dong)


def nguon_noi_bo_text(tin_ds: list[dict]) -> str:
    """Khối đối chiếu cho người vận hành (KHÔNG đưa vào mô tả đăng)."""
    dong = []
    for i, t in enumerate(tin_ds, 1):
        dong.append(f"[{i}] {t['tieu_de']}")
        for b in t["chinh_cum"]:
            dau = "*" if b["url"] == t["chinh"]["url"] else "-"
            dong.append(f"  {dau} {b['nguon']} ({b['loai']}) {b['ngay']}  {b['url']}")
    return "\n".join(dong)
