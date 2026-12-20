"""Ảnh tư liệu PD/CC0 (tranh, tượng, hiện vật, ảnh cũ) cho một tập và cách ghép ảnh với từng câu."""
from __future__ import annotations

import logging
import re
import time
from pathlib import Path

from kenh_chung import nguon_media

log = logging.getLogger("kenh_lich_su.hinh")
# hình không kể được chuyện (bản đồ, sơ đồ có chữ, huy hiệu) hoặc không phù hợp khán giả phổ thông
_BO = re.compile(r"\b(maps?|routes?|atlas|regions?|states|equidistant|orthographic|projection|satellite|from space|city lights|airlines?|airport|airbus|boeing|spacesuit|construction|karte|mapa|carte|plan|diagram|chart|graph|logo|icon|flag|coat of arms|seal of|locator|blank|template|stub|signature|"
                 r"screenshot|text|page|title ?page|cover|book|newspaper|document|manuscript page|stamp|banknote|sheet|table|haplogroup|network|"
                 r"corpses?|dead bod(y|ies)|executions?|executed|lynch\w*|massacres?|victims?|mutilat\w*|beheading|hanged|atrocit\w*|wounded|"
                 r"nude|naked|erotic\w*|breasts?|genital\w*|phallus|phallic)\b", re.I)
_NGUOI_NAY = re.compile(r"\b(prime minister|president|minister|ambassador|secretary|conference|visit(s|ed|ing)?|delegation|reenact\w*|cosplay|festival|tourists?|"
                        r"students?|selfie|wedding|protest\w*|election)\b", re.I)
_PHO_NAY = re.compile(r"\b(đường|sân bay|bệnh viện|khách sạn|traffic|motorbikes?|motorcycles?|cars?|buses|bus|hotel|restaurant|street view|railway station|metro|"
                      r"hospital|stadium|skyscrapers?|bank|shop|mall)\b", re.I)
# tập về Việt Nam thường ít ảnh tự do: bù bằng hiện vật và cảnh xưa của Việt Nam
BU_VIET = ["Vietnamese ceramic", "Vietnamese bronze", "Cham sculpture", "Tonkin engraving", "Hạ Long Bay", "Red River Delta", "Annam mandarin", "Dong Son drum",
           "Tonkin 1890", "Vietnam pagoda"]
_THUONG = set("""the and for with from that this was were are has had have his her its their they them who which into over under after before about
file image photo photograph picture view detail museum collection gallery century ancient history world early late great new old first second part near
jpg jpeg png public domain unknown artist author date circa made one two three""".split())


def tu_khoa(van: str) -> set[str]:
    """Từ có nghĩa (>= 4 chữ cái), bỏ số nhiều, chữ thường."""
    kq = set()
    for w in re.findall(r"[^\W\d_]{4,}", van.lower()):
        if w not in _THUONG:
            kq.add(w[:-1] if w.endswith("s") and len(w) > 4 and not w.endswith("ss") else w)
    return kq


# chữ chỉ loại ảnh, không chỉ nội dung: khớp mỗi chữ này thì chưa phải ảnh đúng thứ đang tìm
_LOAI_ANH = set("""painting statue relief photograph engraving sculpture bronze figure figurine pottery tablet seal coin vase landscape portrait drawing
miniature mosaic fresco bust ruin dynasty civilization battle siege war king queen emperor temple palace river ship 18th 19th 15th 16th 17th""".split())
TAP_HET_BAO_TANG = 98         # từ Thế chiến I trở đi, bảo tàng mỹ thuật không còn ảnh đúng chuyện


def can_co(q: str) -> set[str]:
    """Từ mà ảnh phải có ít nhất một khi tìm bằng cụm chọn tay."""
    tu = tu_khoa(q) | nam(q)
    return (tu - _LOAI_ANH) or tu


def nam(van: str) -> set[str]:
    return set(re.findall(r"\b1\d{3}\b|\b20\d\d\b", van))


def hop_le(kq: dict, chu_de: set[str], hien_dai: bool = False, can_chu_de: bool = True, so_tu_can: int = 1) -> bool:
    """Ảnh dùng được: đủ lớn, không phải bản đồ/sơ đồ/chữ, không phản cảm, nói về chủ đề của tập."""
    ten = re.sub(r"[_\-]+", " ", kq.get("tieu_de", ""))
    van = f"{ten} {kq.get('mo_ta', '')[:260]}"
    r, c = kq.get("rong"), kq.get("cao")
    if r and c and (max(r, c) < 900 or min(r, c) < 500):          # bảo tàng Met không cho biết cỡ: kiểm sau khi tải
        return False
    if _BO.search(ten) or re.search(r"\b(map|diagram|chart) (of|showing)\b", van, re.I):
        return False
    if re.search(r"\b(corpses?|executions?|lynch\w*|massacres?|mutilat\w*|nude|naked|erotic\w*)\b", van, re.I):
        return False
    if re.search(r"\b(muhammad|mohamm?ed|mahomet|prophet)\b", van, re.I):     # không dùng hình vẽ Nhà tiên tri (điều cấm kỵ của Hồi giáo)
        return False
    if not hien_dai and (_NGUOI_NAY.search(van) or _PHO_NAY.search(van)):
        return False
    return not can_chu_de or len((tu_khoa(van) | nam(van)) & chu_de) >= so_tu_can


def la_viet_nam(tap: dict) -> bool:
    return not tap.get("hien_dai") and bool(re.search(r"viet|việt|[ăđơưạảấầẩẫậắằẳẵặẹẻẽếềểễệịỉĩọỏốồổỗộớờởỡợụủũứừửữựỳỵỷỹ]", f"{tap['tieu_de']} {' '.join(tap['trang'])}", re.I))


def truy_van(tap: dict, chuong: list[dict], dia=()) -> list[str]:
    """Cụm tìm ảnh: cụm chọn tay, trang chính, rồi tên riêng hay được nhắc nhất trong kịch bản (trừ địa danh: chỉ ra bản đồ, ảnh du lịch)."""
    from .ban_do import QUA_RONG
    chu = " ".join(c for ch in chuong for c in ch["cau"])
    dem: dict[str, int] = {}
    for m in re.finditer(r"(?<![.!?]\s)(?<!^)\b([A-ZÀ-Ỹ][\w'’-]+(?:\s+(?:of|the|de|II|III|IV|I|V|[A-ZÀ-Ỹ][\w'’-]+))*\s*[A-ZÀ-Ỹ]?[\w-]*)", chu):
        t = re.sub(r"\s+(of|the|de)$", "", m.group(1).strip())
        t = " ".join(w for w in t.split())
        if len(t) >= 5 and t not in dia and t not in QUA_RONG and not t.startswith(("The ", "In ", "By ")):
            dem[t] = dem.get(t, 0) + 1
    ten = [t for t, n in sorted(dem.items(), key=lambda kv: (-kv[1], -len(kv[0]))) if len(t.split()) <= 4][:12]
    goc = [re.sub(r"\s*\(.*\)", "", t) for t in tap["trang"]]
    return list(dict.fromkeys([*tap.get("tim_anh", []), *goc, *ten]))[:18] + (BU_VIET if la_viet_nam(tap) else [])


def lay_anh(cfg: dict, tap: dict, tu_lieu: dict, chuong: list[dict], thu_muc: Path, nhuong=None) -> list[dict]:
    """Tải ảnh: ảnh trong chính bài viết trước, rồi tìm trên Commons. Trả về [{"file","tu": từ khoá, "tieu_de"}]."""
    from . import nguon
    toi_da = int(cfg["hinh"]["anh_toi_da"])
    chu_de = tu_khoa(" ".join([tap["tieu_de"], *tap["trang"], *[m["ten"] for m in tu_lieu["muc"]]]))
    chu_de |= {w for w, n in _dem(" ".join(c for ch in chuong for c in ch["cau"])).items() if n >= 3}
    hd = bool(tap.get("hien_dai"))
    ung, thay = [], set()

    def them(ds, can, nhieu_nhat=99, so_tu_can=1):
        n = 0
        for k in ds:
            if n >= nhieu_nhat:
                break
            khoa = re.sub(r"\W|\d", "", k["tieu_de"].lower())[:40]
            if k["id"] in thay or khoa in thay or not hop_le(k, can or set(), hd, can is not None, so_tu_can):
                continue
            thay.update((k["id"], khoa))
            ung.append(k)
            n += 1
    for t in tu_lieu["trang"]:
        try:
            them(nguon.anh_trong_trang(cfg, t["ten"]), None)
        except Exception as e:  # noqa: BLE001
            log.warning("Không lấy được ảnh trong trang %s: %s", t["ten"], e)
    for q in truy_van(tap, chuong, tu_lieu["dia_danh"]):
        if len(ung) >= (toi_da * 1.3 if q in tap.get("tim_anh", []) else 16):
            break
        if nhuong:
            nhuong()
        try:
            truoc = len(ung)
            # cụm chọn tay: ảnh chỉ cần nói đúng thứ đang tìm; cụm rút từ kịch bản: phải dính chủ đề của tập
            can = can_co(q) if q in tap.get("tim_anh", []) or q in BU_VIET else chu_de
            for tim, nhieu in ((nguon_media.tim_wikimedia, 4), (nguon_media.tim_cleveland, 2), (nguon_media.tim_met, 3)):
                if tim is not nguon_media.tim_wikimedia and tap["so"] > TAP_HET_BAO_TANG or len(ung) - truoc >= 6:
                    continue
                try:
                    # bảo tàng tìm rất rộng (chỉ cần dính một chữ): bắt khớp hai từ khi cụm tìm có từ hai từ nội dung
                    them(tim(q, 12 if nhieu == 4 else 6, cfg), can, nhieu, 1 if nhieu == 4 else min(2, len(can)))
                except Exception as e:  # noqa: BLE001
                    log.warning("%s '%s' lỗi: %s", tim.__name__, q, e)
            log.info("Ảnh '%s': +%d", q, len(ung) - truoc)
        except Exception as e:  # noqa: BLE001
            log.warning("Tìm ảnh '%s' lỗi: %s", q, e)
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


def _dem(van: str) -> dict[str, int]:
    kq: dict[str, int] = {}
    for w in re.findall(r"[^\W\d_]{4,}", van.lower()):
        w = w[:-1] if w.endswith("s") and len(w) > 4 and not w.endswith("ss") else w
        if w not in _THUONG:
            kq[w] = kq.get(w, 0) + 1
    return kq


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
