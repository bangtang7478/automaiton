"""Ảnh tư liệu PD/CC0 cho một tập (tranh minh hoạ, chân dung tác giả, bìa/trang tên ấn bản cổ) và cách ghép ảnh với từng câu.
Không đủ ảnh thì kịch bản dùng thẻ chữ do code vẽ (dung.py), nên thiếu ảnh không làm hỏng tập."""
from __future__ import annotations

import logging
import re
import time
import unicodedata
from pathlib import Path

from kenh_chung import nguon_media

log = logging.getLogger("kenh_sach_kinh_dien.hinh")
# hình không kể được chuyện (bản đồ, sơ đồ, huy hiệu, ảnh chụp màn hình) hoặc không phù hợp khán giả phổ thông; bìa và trang tên sách cổ thì được dùng
_BO = re.compile(r"\b(maps?|atlas|locator|diagram|chart|graph|logo|icon|flag|coat of arms|signature|autograph|stamp|banknote|screenshot|template|stub|blank|"
                 r"film|movie|poster|actors?|actress|cast|premiere|cosplay|statue of|monument|grave|tomb|museum|exhibition|plaque|memorial|signed|"
                 r"corpses?|dead bod(y|ies)|executions?|lynch\w*|massacres?|victims?|mutilat\w*|nude|naked|erotic\w*|breasts?|genital\w*)\b", re.I)
_THUONG = set("""the and for with from that this was were are has had have his her its their they them who which into over under after before about
file image photo photograph picture view detail museum collection gallery century ancient history world early late great new old first second part near
jpg jpeg png public domain unknown artist author date circa made one two three book novel story edition illustration illustrated cover title page""".split())


def _bo_dau(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def tu_khoa(van: str) -> set[str]:
    """Từ có nghĩa (>= 4 chữ cái, bỏ dấu), bỏ số nhiều, chữ thường."""
    kq = set()
    for w in re.findall(r"[^\W\d_]{4,}", _bo_dau(van).lower()):
        if w not in _THUONG:
            kq.add(w[:-1] if w.endswith("s") and len(w) > 4 and not w.endswith("ss") else w)
    return kq


def tu_bat_buoc(tap: dict) -> set[str]:
    """Từ mà ảnh tìm theo cụm phải có ít nhất một: họ tác giả và các từ của tên sách (tên một chữ như Emma, Kim: chỉ cần chính chữ đó, nên phải kèm họ tác giả
    trong cụm tìm)."""
    ho = [w for w in re.findall(r"[^\W\d_]{3,}", _bo_dau(tap["tac_gia"]).lower())]
    tu = tu_khoa(tap["tieu_de"]) | {w[:-1] if w.endswith("s") and len(w) > 4 else w for w in re.findall(r"[^\W\d_]{5,}", _bo_dau(tap["tieu_de"]).lower())}
    return (tu | set(ho[-1:] if ho else [])) - _THUONG


def hop_le(kq: dict, can: set[str], can_chu_de: bool = True) -> bool:
    """Ảnh dùng được: đủ lớn, không phải bản đồ/sơ đồ/chữ, không phản cảm, nói về sách hoặc tác giả."""
    ten = re.sub(r"[_\-]+", " ", kq.get("tieu_de", ""))
    van = f"{ten} {kq.get('mo_ta', '')[:260]}"
    r, c = kq.get("rong"), kq.get("cao")
    if r and c and (max(r, c) < 900 or min(r, c) < 500):          # bảo tàng Met không cho biết cỡ: kiểm sau khi tải
        return False
    if _BO.search(ten) or re.search(r"\b(map|diagram|chart) (of|showing)\b", van, re.I):
        return False
    if re.search(r"\b(corpses?|executions?|lynch\w*|massacres?|mutilat\w*|nude|naked|erotic\w*)\b", van, re.I):
        return False
    return not can_chu_de or bool((tu_khoa(van) | {w for w in re.findall(r"[^\W\d_]{3,}", _bo_dau(van).lower())}) & can)


def truy_van(tap: dict, chuong: list[dict]) -> list[str]:
    """Cụm tìm ảnh: tranh minh hoạ và ấn bản cổ của sách, chân dung tác giả, rồi tên riêng hay được nhắc nhất trong phần cốt truyện kèm tên sách."""
    ho = tap["tac_gia"].split()[-1] if tap["tac_gia"] not in ("Anonymous",) else ""
    ten = re.sub(r"\s*\(.*\)", "", tap["tieu_de"])
    chu = " ".join(c for ch in chuong if ch.get("loai") == "cot_truyen" for c in ch["cau"])
    dem: dict[str, int] = {}
    for m in re.finditer(r"(?<![.!?]\s)(?<!^)\b([A-ZÀ-Ỹ][\w'’-]{3,}(?:\s+[A-ZÀ-Ỹ][\w'’-]+)?)", chu):
        dem[m.group(1)] = dem.get(m.group(1), 0) + 1
    nhan_vat = [t for t, n in sorted(dem.items(), key=lambda kv: -kv[1])[:4] if n >= 2 and t.split()[0] not in ten.split()]
    return list(dict.fromkeys([f"{ten} {ho}".strip(), f"{ten} illustration", f"{ten} first edition", f"{tap['tac_gia']} portrait", tap["tac_gia"], f"{ten} frontispiece",
                               *[f"{ten} {t}" for t in nhan_vat]]))[:9]


def lay_anh(cfg: dict, tap: dict, tu_lieu: dict, chuong: list[dict], thu_muc: Path, nhuong=None) -> list[dict]:
    """Tải ảnh: ảnh trong chính hai bài Wikipedia trước (sách, tác giả), rồi tìm trên Commons và bảo tàng CC0.
    Trả về [{"file","tu": từ khoá, "tieu_de"}] (có thể rỗng)."""
    from . import nguon
    toi_da = int(cfg["hinh"]["anh_toi_da"])
    can = tu_bat_buoc(tap)
    ung, thay = [], set()

    def them(ds, can_ve, nhieu_nhat=99):
        n = 0
        for k in ds:
            if n >= nhieu_nhat:
                break
            khoa = re.sub(r"\W|\d", "", k["tieu_de"].lower())[:40]
            if k["id"] in thay or khoa in thay or not hop_le(k, can_ve or set(), can_ve is not None):
                continue
            thay.update((k["id"], khoa))
            ung.append(k)
            n += 1
    for t in tu_lieu["trang"]:
        try:
            them(nguon.anh_trong_trang(cfg, t["ten"]), None, 12)
        except Exception as e:  # noqa: BLE001
            log.warning("Không lấy được ảnh trong trang %s: %s", t["ten"], e)
    for q in truy_van(tap, chuong):
        if len(ung) >= toi_da * 1.4:
            break
        if nhuong:
            nhuong()
        truoc = len(ung)
        for tim, nhieu in ((nguon_media.tim_wikimedia, 4), (nguon_media.tim_met, 2)):
            try:
                them(tim(q, 12 if nhieu == 4 else 6, cfg), can, nhieu)
            except Exception as e:  # noqa: BLE001
                log.warning("%s '%s' lỗi: %s", tim.__name__, q, e)
        log.info("Ảnh '%s': +%d", q, len(ung) - truoc)
    ra, hong = [], 0
    for k in ung:
        if len(ra) >= toi_da:
            break
        if k["nguon"] == "wikimedia" and hong >= 3:               # Wikimedia đang chặn bớt: dùng ảnh bảo tàng, khỏi chờ từng ảnh
            continue
        try:
            f = nguon_media.tai(k, thu_muc, cfg, so_lan=3)
            if k["nguon"] == "wikimedia":
                time.sleep(float(cfg["hinh"].get("nghi_giay", 1.5)))          # tải thong thả, Wikimedia chặn khi dồn dập
            hong = 0 if k["nguon"] == "wikimedia" else hong
        except Exception as e:  # noqa: BLE001
            log.warning("Không tải được %s: %s", k["id"], e)
            hong += k["nguon"] == "wikimedia"
            continue
        if f and du_ro(f):
            ra.append({"file": f, "tu": tu_khoa(re.sub(r"[_\-]+", " ", k["tieu_de"]) + " " + k.get("mo_ta", "")[:260]), "tieu_de": k["tieu_de"]})
    log.info("Tập %d: %d ảnh tư liệu", tap["so"], len(ra))
    return ra


def du_ro(duong: Path) -> bool:
    """Loại ảnh gần như trơn (đen, trắng, trang giấy trống)."""
    import cv2
    im = cv2.imread(str(duong), cv2.IMREAD_GRAYSCALE)
    if im is None:
        return False
    nho = cv2.resize(im, (160, 120), interpolation=cv2.INTER_AREA)
    return bool(nho.std() > 16 and (nho > 34).mean() > 0.12 and (nho < 240).mean() > 0.25)


def chon_anh(cau: str, anh: list[dict], dung: dict[int, int], truoc: int | None, toi_da: int = 3) -> tuple[int | None, float]:
    """(chỉ số ảnh hợp nhất với câu, điểm khớp). Từ càng hiếm trong bộ ảnh càng nặng điểm; ảnh ít dùng được ưu tiên."""
    tu = tu_khoa(cau)
    tot, diem_tot = None, -9.0
    for i, a in enumerate(anh):
        if i == truoc or dung.get(i, 0) >= toi_da:
            continue
        khop = sum(1.0 / sum(w in b["tu"] for b in anh) ** 0.5 for w in tu & a["tu"])
        d = khop - 0.9 * dung.get(i, 0) - i * 1e-4
        if d > diem_tot:
            tot, diem_tot = i, d
    return tot, diem_tot
