"""Đồ hoạ tĩnh cho video: thẻ tiêu đề, thẻ số liệu, thẻ ý chính, bản đồ. KHÔNG ảnh báo, KHÔNG chữ ghi nguồn."""
from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import ban_do

CHUYEN_MUC = [  # (nhãn hiển thị, từ khoá) — nhãn là chuyên mục, KHÔNG phải tên báo
    ("THỜI TIẾT", ["thời tiết", "bão", "áp thấp", "mưa", "rét", "nắng nóng", "lũ", "sạt lở", "gió mùa", "không khí lạnh"]),
    ("XÃ HỘI", ["tái định cư", "nhà ở xã hội", "an sinh", "hộ gia đình", "hộ dân", "hộ", "hỗ trợ", "lao động", "việc làm", "người nghèo"]),
    ("CÔNG NGHỆ", ["chuyển đổi số", "công dân số", "vneid", "định danh điện tử", "trí tuệ nhân tạo", "công nghệ", "dịch vụ công", "tự phục vụ"]),
    ("DU LỊCH", ["du lịch", "du khách", "khách quốc tế", "điểm đến", "lễ hội"]),
    ("KINH TẾ", ["kinh tế", "gdp", "tăng trưởng", "xuất khẩu", "nhập khẩu", "giá vàng", "lãi suất", "doanh nghiệp",
                 "thị trường", "đầu tư", "ngân sách", "thuế", "tỷ giá", "lạm phát", "trái phiếu"]),
    ("GIAO THÔNG", ["cao tốc", "sân bay", "đường sắt", "giao thông", "cầu vượt", "cây cầu", "xây cầu", "metro", "đường bộ"]),
    ("PHÁP LUẬT", ["luật", "nghị định", "nghị quyết", "thông tư", "quyết định", "văn bản", "lệnh"]),
    ("GIÁO DỤC", ["giáo dục", "học sinh", "sinh viên", "trường", "thi", "tuyển sinh"]),
    ("Y TẾ", ["y tế", "bệnh", "sức khỏe", "bảo hiểm", "vắc xin", "thuốc"]),
    ("ĐỐI NGOẠI", ["thăm", "hội kiến", "hội đàm", "ngoại giao", "đại sứ", "g20", "asean", "apec", "liên hợp quốc",
                   "tổng thống", "thủ tướng"]),
    ("THẾ GIỚI", ["mỹ", "trung quốc", "nga", "ukraine", "israel", "châu âu", "thế giới", "quốc tế"]),
]
_SO = re.compile(r"(\d[\d.,]*\d|\d)\s*(%|phần trăm|nghìn tỷ đồng|tỷ đồng|triệu đồng|nghìn đồng|đồng|tỷ USD|triệu USD|"
                 r"tỷ đô la Mỹ|triệu đô la Mỹ|triệu người|nghìn người|người|km|ki lô mét|ha|héc ta|tấn|MW|kWh|"
                 r"dự án|văn bản|luật|bộ luật|căn|xã|phường|tỉnh|thành phố|trường hợp|tuyến|điểm|lần|năm|ngày|tháng)?",
                 re.I)


def chuyen_muc(tieu_de: str, noi_dung: str = "") -> str:
    """Chuyên mục theo từ khoá: tiêu đề tính gấp 3 lần nội dung (tránh nhãn sai do từ lẻ trong thân bài)."""
    diem = {}
    for ten, ds in CHUYEN_MUC:
        def dem(vb):
            v = vb.lower()
            return sum(1 for t in ds if re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", v))
        diem[ten] = 3 * dem(tieu_de) + dem(noi_dung)
    ten, d = max(diem.items(), key=lambda kv: kv[1])
    return ten if d > 0 else "THỜI SỰ"


def _f(font: str, pt: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(font, pt)


def _ngat(d: ImageDraw.ImageDraw, text: str, f, maxw: int) -> list[str]:
    dong, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= maxw or not cur:
            cur = t
        else:
            dong.append(cur)
            cur = w
    if cur:
        dong.append(cur)
    return dong


def _hat(seed: str) -> int:
    return int(hashlib.md5(seed.encode()).hexdigest()[:8], 16)


def _nen(rong: int, cao: int, mau: dict, seed: str) -> Image.Image:
    """Nền gradient xanh đậm + hoạ tiết hình học thay đổi theo `seed` (mỗi tin một dáng)."""
    a, b = tuple(mau["nen"]), tuple(mau["nen2"])
    h = _hat(seed)
    ngang = h % 2 == 0
    yy, xx = np.mgrid[0:cao, 0:rong].astype(np.float32)
    u, v = (xx / rong, yy / cao) if ngang else (yy / cao, xx / rong)
    t = (u * 0.7 + v * 0.3)[..., None]
    arr = np.array(a, np.float32) + (np.array(b, np.float32) - np.array(a, np.float32)) * t
    im = Image.fromarray(arr.astype(np.uint8), "RGB")
    d = ImageDraw.Draw(im, "RGBA")
    nhan = tuple(mau["nhan"])
    kieu = (h >> 3) % 3
    if kieu == 0:  # vòng tròn
        for i in range(3):
            r = int(min(rong, cao) * (0.35 + 0.18 * i))
            cx, cy = int(rong * (0.85 - 0.1 * (h % 3))), int(cao * 0.2)
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=nhan + (28,), width=3)
    elif kieu == 1:  # sọc chéo
        for i in range(-cao, rong, 90):
            d.line([i, cao, i + cao, 0], fill=nhan + (14,), width=22)
    else:  # lưới chấm
        for yy in range(40, cao, 70):
            for xx in range(40, rong, 70):
                d.ellipse([xx - 3, yy - 3, xx + 3, yy + 3], fill=nhan + (26,))
    return im


def _chu_bong(d: ImageDraw.ImageDraw, xy, text, f, fill, anchor="la"):
    x, y = xy
    d.text((x + 3, y + 4), text, font=f, fill=(0, 0, 0, 120), anchor=anchor)
    d.text((x, y), text, font=f, fill=fill, anchor=anchor)


def the_tieu_de(chuyen_muc_: str, tieu_de: str, rong: int, cao: int, font: str, mau: dict, out: str | Path,
                seed: str = "") -> Path:
    """Thẻ chữ: nhãn chuyên mục + tiêu đề lớn."""
    im = _nen(rong, cao, mau, seed or tieu_de)
    d = ImageDraw.Draw(im, "RGBA")
    nhan = tuple(mau["nhan"])
    le = int(rong * 0.08)
    pt = int(cao * 0.092) if rong < cao * 1.5 else int(cao * 0.085)
    f = _f(font, pt)
    dong = _ngat(d, tieu_de, f, rong - 2 * le - 30)
    while len(dong) > 6 and pt > 30:
        pt = int(pt * 0.9)
        f = _f(font, pt)
        dong = _ngat(d, tieu_de, f, rong - 2 * le - 30)
    lh = int(pt * 1.28)
    kf = _f(font, int(cao * 0.046))
    kw = d.textlength(chuyen_muc_, font=kf)
    tong = len(dong) * lh + int(kf.size * 2.6)
    y0 = (cao - tong) // 2
    d.rounded_rectangle([le, y0, le + kw + 44, y0 + kf.size + 26], radius=10, fill=nhan + (255,))
    d.text((le + 22, y0 + 13), chuyen_muc_, font=kf, fill=tuple(mau["nen"]) + (255,))
    y = y0 + int(kf.size * 2.4)
    d.rectangle([le - 26, y, le - 14, y + len(dong) * lh - 10], fill=nhan + (255,))
    for i, t in enumerate(dong):
        _chu_bong(d, (le, y + i * lh), t, f, (255, 255, 255, 255))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out, quality=92)
    return out


_QUAL = r"(?:hơn|gần|khoảng|trên|tới|dưới|ít nhất|tối đa)"
_DUOI_BO = {"của", "đối", "với", "là", "đạt", "lên", "tăng", "giảm", "có", "gồm", "được", "khoảng", "tới", "đến", "về", "cho", "từ",
            "và", "thì", "ở", "tại", "đã", "sẽ", "mức", "hơn", "gần", "trên", "dưới"}


_NEO = ("tổng mức đầu tư", "mức đầu tư", "thiệt hại", "thâm hụt", "kinh phí", "vốn đầu tư", "tổng vốn", "doanh thu", "lợi nhuận",
        "chi tiêu", "mức hỗ trợ", "ngân sách", "tổng số", "dự án")
_DAU_BO = {"và", "đã", "sẽ", "cũng", "đang", "vừa", "nhưng", "khi", "để", "do", "rằng", "là", "thì"}


def _viet_hoa(t: str) -> str:
    return t[:1].upper() + t[1:] if t else t


def _nhan_so(truoc: str) -> str:
    """Cụm danh từ hoàn chỉnh (không dấu '…', không bị cắt giữa chừng) mô tả con số, lấy từ phần câu đứng trước số."""
    doan = [x.strip() for x in re.split(r"[,;:]", truoc) if x.strip()]
    doan = [x for x in doan if not re.match(r"^theo\b", x, re.I)] or doan
    tu = (doan[-1] if doan else "").split()

    def cat_duoi(t):
        while len(t) > 1 and t[-1].lower().strip(",.;:") in _DUOI_BO:
            t = t[:-1]
        return t
    tu = cat_duoi(tu)
    while tu and tu[0].lower() in _DAU_BO:
        tu = tu[1:]
    chuoi = " ".join(tu)
    # cụm danh từ then chốt gần số nhất (lấy từ cụm đó đến hết)
    cac = [chuoi.lower().find(n) for n in _NEO]
    cac = [v for v in cac if v >= 0]
    vt = min(cac) if cac else -1
    if vt >= 0:
        goc = re.split(r"\s(?:của|là|dự kiến)\b", chuoi[vt:])[0]
        if len(goc.split()) <= 8:
            return _viet_hoa(goc)
    if 2 <= len(tu) <= 8:
        return _viet_hoa(chuoi)
    # câu dài: bắt đầu từ danh từ riêng/viết hoa gần cuối (vd "Lệnh của Chủ tịch nước")
    cuoi = tu[-8:]
    for i, w in enumerate(cuoi):
        if w[:1].isupper() and len(cuoi) - i >= 2:
            return " ".join(cuoi[i:])
    return "Số liệu nổi bật"


def tim_so_lieu(cau: list[str]) -> tuple[str, str] | None:
    """Số liệu nổi bật trong các câu (đã kiểm định): (số kèm đơn vị, nhãn). Bỏ năm, ngày, số thứ tự.
    Ưu tiên số có đơn vị tiền/phần trăm/người và xuất hiện sớm (thường là số của sự việc chính)."""
    tot = None
    for ci, c in enumerate(cau):
        for m in _SO.finditer(c):
            so, dv = m.group(1), (m.group(2) or "").strip()
            truoc = c[:m.start()].rstrip()
            if re.search(r"(ngày|tháng|năm|số|lúc|giờ|khóa|lần thứ|tuyến|Kỳ họp thứ)$", truoc, re.I) or \
                    re.match(r"^(năm|tháng|ngày)$", dv.lower()):
                continue
            if re.search(r"\d$", truoc) or c[m.end():m.end() + 1] in "/-":
                continue  # ngày tháng, dải số, mã văn bản
            if not dv and (len(so) <= 2 or re.fullmatch(r"(19|20)\d\d", so)):
                continue
            diem = (3 if dv else 0) + (2 if re.search(r"tỷ|triệu|%|phần trăm|người|hộ", dv) else 0) - 0.5 * ci
            q = re.search(r"(" + _QUAL + r")\s*$", truoc, re.I)
            hien = f"{q.group(1)} " if q else ""
            phia_truoc = truoc[:q.start()] if q else truoc
            nhan = _nhan_so(phia_truoc)
            sau = re.split(r"[,.;:]|\b(?:để|và|so với|trong|theo|nhằm|tại|với|do|của|đã|sẽ|là)\b", c[m.end():])[0].strip()
            if sau and 2 <= len(sau.split()) <= 7 and dv not in ("%", "phần trăm"):
                nhan = _viet_hoa(sau)
            so_hien = f"{hien}{so} {dv}".replace(" %", "%").strip()
            if tot is None or diem > tot[0]:
                tot = (diem, so_hien, nhan)
    return (tot[1], tot[2]) if tot else None


def nhan_gon(cau: str, so: str, nhan: str) -> tuple[str, str]:
    """Nhãn dưới con số khi đã có phụ đề: chỉ giữ cụm chắc chắn trọn nghĩa (danh từ then chốt, hoặc chữ ngay sau số).
    Số không có đơn vị thì ghép danh từ đứng sau ("hơn 700" -> "hơn 700 hộ") để không trơ con số."""
    i = cau.find(so)
    sau = cau[i + len(so):] if i >= 0 else ""
    m = re.match(r", (phường|thị trấn|đặc khu|thành phố|cá nhân|tổ chức)\b", sau)
    if m:                                  # "5 xã, phường": cắt còn "5 xã" là sai nghĩa
        return so + m.group(0), ""
    if nhan.split()[:1] and nhan.split()[0].lower() in _DAU_BO | _DUOI_BO | {"mà", "so", "như", "nhờ"}:
        nhan = ""
    if nhan and nhan.lower().startswith(_NEO) or (nhan and sau and sau.strip().lower().startswith(nhan.lower())):
        return so, nhan
    if re.search(r"\d$", so):
        tu = []
        for w in sau.split():
            if re.sub(r"\W", "", w).lower() in _DUOI_BO | _DAU_BO | {"bị", "vẫn", "chưa", "trong", "trở"} or len(tu) == 3:
                break
            tu.append(w)
            if w[-1] in ",.;:":
                break
        so = " ".join([so, *tu]).rstrip(",.;:")
    return so, ""


def the_so_lieu(so: str, nhan: str, rong: int, cao: int, font: str, mau: dict, out: str | Path, seed: str = "") -> Path:
    im = _nen(rong, cao, mau, seed or so)
    d = ImageDraw.Draw(im, "RGBA")
    nh = tuple(mau["nhan"])
    pt = int(cao * 0.22)
    f = _f(font, pt)
    while d.textlength(so, font=f) > rong * 0.84 and pt > 40:
        pt = int(pt * 0.92)
        f = _f(font, pt)
    lf = _f(font, int(cao * 0.06))
    dong = _ngat(d, nhan, lf, int(rong * 0.8))[:3]
    tong = pt + 30 + len(dong) * int(lf.size * 1.35)
    y = (cao - tong) // 2 - int(cao * 0.02)
    _chu_bong(d, (rong // 2, y), so, f, nh + (255,), anchor="ma")
    d.rounded_rectangle([rong // 2 - 90, y + int(pt * 1.25), rong // 2 + 90, y + int(pt * 1.25) + 8], radius=4, fill=nh + (255,))
    for i, t in enumerate(dong):
        d.text((rong // 2, y + int(pt * 1.25) + 34 + i * int(lf.size * 1.35)), t, font=lf, fill=(255, 255, 255, 255), anchor="ma")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out, quality=92)
    return out


def the_y_chinh(chuyen_muc_: str, y: list[str], rong: int, cao: int, font: str, mau: dict, out: str | Path,
                seed: str = "") -> Path:
    """Thẻ 2-3 gạch đầu dòng ngắn (rút từ chính các câu của kịch bản)."""
    im = _nen(rong, cao, mau, seed or "".join(y))
    d = ImageDraw.Draw(im, "RGBA")
    nh = tuple(mau["nhan"])
    le = int(rong * 0.08)
    pt = int(cao * 0.058)
    f = _f(font, pt)
    khoi = []
    for t in y[:3]:
        khoi.append(_ngat(d, t, f, rong - 2 * le - 70)[:3])
    lh = int(pt * 1.3)
    tong = sum(len(k) * lh + 34 for k in khoi)
    yy = (cao - tong) // 2
    for k in khoi:
        d.ellipse([le, yy + lh // 2 - 11, le + 22, yy + lh // 2 + 11], fill=nh + (255,))
        for i, t in enumerate(k):
            _chu_bong(d, (le + 56, yy + i * lh), t, f, (255, 255, 255, 255))
        yy += len(k) * lh + 34
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out, quality=92)
    return out


def the_chuyen_muc(chuyen_muc_: str, phu: str, rong: int, cao: int, font: str, mau: dict, out: str | Path,
                   seed: str = "") -> Path:
    """Thẻ mở đầu cho Short (tiêu đề đã hiện cố định phía trên nên không lặp lại): tên chuyên mục lớn + dòng phụ (ngày)."""
    im = _nen(rong, cao, mau, seed or chuyen_muc_)
    d = ImageDraw.Draw(im, "RGBA")
    nh = tuple(mau["nhan"])
    f = _f(font, int(cao * 0.15))
    while d.textlength(chuyen_muc_, font=f) > rong * 0.86:
        f = _f(font, int(f.size * 0.9))
    _chu_bong(d, (rong // 2, int(cao * 0.36)), chuyen_muc_, f, nh + (255,), anchor="ma")
    y = int(cao * 0.36) + int(f.size * 1.3)
    d.rectangle([rong // 2 - 120, y, rong // 2 + 120, y + 8], fill=(255, 255, 255, 230))
    pf = _f(font, int(cao * 0.058))
    d.text((rong // 2, y + 34), phu, font=pf, fill=(255, 255, 255, 255), anchor="ma")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out, quality=92)
    return out


def the_nen_chuong(chuyen_muc_: str, rong: int, cao: int, font: str, mau: dict, out: str | Path, seed: str = "") -> Path:
    """Nền hoạ tiết + nhãn chuyên mục nhỏ ở góc trên: dùng làm cảnh mở đầu mỗi chương (biển tên chương phủ ở giữa)."""
    im = _nen(rong, cao, mau, seed or chuyen_muc_)
    d = ImageDraw.Draw(im, "RGBA")
    nh = tuple(mau["nhan"])
    kf = _f(font, int(cao * 0.046))
    kw = d.textlength(chuyen_muc_, font=kf)
    x0, y0 = int(rong * 0.08), int(cao * 0.12)
    d.rounded_rectangle([x0, y0, x0 + kw + 44, y0 + kf.size + 26], radius=10, fill=nh + (255,))
    d.text((x0 + 22, y0 + 13), chuyen_muc_, font=kf, fill=tuple(mau["nen"]) + (255,))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out, quality=92)
    return out


def the_chuong(tieu_de: str, phu: str, rong: int, cao: int, font: str, mau: dict, out: str | Path) -> Path:
    """Thẻ mở đầu/ kết bản tin dài."""
    im = _nen(rong, cao, mau, tieu_de)
    d = ImageDraw.Draw(im, "RGBA")
    nh = tuple(mau["nhan"])
    f = _f(font, int(cao * 0.11))
    pf = _f(font, int(cao * 0.05))
    _chu_bong(d, (rong // 2, int(cao * 0.38)), tieu_de, f, (255, 255, 255, 255), anchor="ma")
    d.rectangle([rong // 2 - 140, int(cao * 0.38) + int(cao * 0.16), rong // 2 + 140, int(cao * 0.38) + int(cao * 0.16) + 8], fill=nh + (255,))
    d.text((rong // 2, int(cao * 0.38) + int(cao * 0.2)), phu, font=pf, fill=nh + (255,), anchor="ma")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out, quality=92)
    return out


def ban_do_dia_phuong(ten: str, toa_do, rong: int, cao: int, font: str, mau: dict, out: str | Path) -> Path:
    return ban_do.ve(ten, toa_do, rong, cao, font, {"nen": mau["nen"], "vien": mau["nhan"], "vn": mau["vn"], "nhan": mau["nhan"]}, out)
