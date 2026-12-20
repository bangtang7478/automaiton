"""Dữ kiện từ Wikipedia tiếng Anh (bài sách + bài tác giả) và văn bản gốc của sách (chỉ để rút trích dẫn ngắn).

Văn bản Wikipedia chỉ dùng làm nguồn dữ kiện (kịch bản viết lại hoàn toàn); trang và số phiên bản được lưu nội bộ để tra lại."""
from __future__ import annotations

import logging
import re

from kenh_chung import nguon_media

log = logging.getLogger("kenh_sach_kinh_dien.nguon")
API = "https://en.wikipedia.org/w/api.php"
_BO_MUC = re.compile(r"^(see also|notes?|references|citations|sources|bibliography|further reading|external links|footnotes|gallery|"
                     r"etymology|name|names|terminology|in popular culture|popular culture|cultural depictions|in fiction|filmography|"
                     r"works cited|primary sources|historiography|genealogy|family tree|ancestry|issue|honou?rs|awards|bibliography|selected works|"
                     r"adaptations?|editions?|translations?|films?|television|stage|radio|musicals?|comics?)\b", re.I)


def _goi(cfg: dict, **tham_so) -> dict:
    tham_so = {"action": "query", "format": "json", "formatversion": 2, "redirects": 1, **tham_so}
    return nguon_media.http_get(API, cfg, params=tham_so).json()


def tach_muc(van_ban: str) -> list[dict]:
    """Văn bản extracts (== Mục ==) -> [{"ten","cap","chu"}]; mục đầu là đoạn mở bài (ten=""). Bỏ mục tham khảo, từ nguyên..."""
    kq, ten, cap, chu, bo_cap = [], "", 1, [], 99

    def dong_lai():
        t = "\n".join(x for x in chu if x.strip()).strip()
        if t and bo_cap == 99:
            kq.append({"ten": ten, "cap": cap, "chu": t})
    for d in van_ban.splitlines():
        m = re.match(r"^(={2,6})\s*(.+?)\s*\1$", d.strip())
        if not m:
            chu.append(re.sub(r"\s+", " ", d))
            continue
        dong_lai()
        ten, cap, chu = m.group(2), len(m.group(1)), []
        if cap <= bo_cap:
            bo_cap = cap if _BO_MUC.match(ten) else 99
    dong_lai()
    return kq


def lay_trang(cfg: dict, ten: str) -> dict:
    """{"ten","muc","chu","phien_ban"}; ném ValueError nếu trang không có."""
    r = _goi(cfg, prop="extracts|revisions|pageprops", explaintext=1, exsectionformat="wiki", rvprop="ids", titles=ten)
    p = (r.get("query", {}).get("pages") or [{}])[0]
    if p.get("missing") or not p.get("extract") or "disambiguation" in p.get("pageprops", {}):
        raise ValueError(f"Wikipedia không có trang '{ten}' (hoặc là trang định hướng)")
    muc = tach_muc(p["extract"])
    return {"ten": p["title"], "muc": muc, "chu": "\n".join(m["chu"] for m in muc),
            "phien_ban": (p.get("revisions") or [{}])[0].get("revid")}


# ---------------------------------------------------------------- văn bản gốc của sách (chỉ để trích dẫn ngắn)
GUTENBERG = "https://www.gutenberg.org/cache/epub/{id}/pg{id}.txt"
_DAU = re.compile(r"\*\*\*\s*START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK.*?\*\*\*[^\n]*\n", re.I | re.S)
_CUOI = re.compile(r"\*\*\*\s*END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK", re.I)
_CAM_TRICH = re.compile(r"gutenberg|http|www\.|\bchapter\b|\bcontents\b|\billustration\b|\be-?book\b|transcriber|[\"“”‘’_\[\]{}*<>|]|\d", re.I)


def tach_than_sach(txt: str) -> str:
    """Bỏ phần đầu và phần cuối giấy phép của file .txt, chỉ giữ thân sách."""
    txt = txt.replace("\r\n", "\n").replace("\ufeff", "")
    m = _DAU.search(txt)
    if m:
        txt = txt[m.end():]
    c = _CUOI.search(txt)
    if c:
        txt = txt[:c.start()]
    return txt.strip()


def lay_van_ban(cfg: dict, gid: int) -> str:
    """Thân sách (không header/footer giấy phép) của sách Gutenberg `gid`; ném lỗi nếu không tải được hoặc quá ngắn."""
    r = nguon_media.http_get(GUTENBERG.format(id=gid), cfg)
    than = tach_than_sach(r.content.decode("utf-8", "replace"))
    if len(than) < 5000:
        raise ValueError(f"Văn bản sách {gid} quá ngắn ({len(than)} ký tự)")
    return than


def ung_vien_trich_dan(than: str, toi_da: int = 40, tu_toi_thieu: int = 9, tu_toi_da: int = 34) -> list[str]:
    """Câu trọn vẹn, ngắn, không phải hội thoại, rải đều trong sách (bỏ 4% đầu: mục lục, lời tựa). Câu đầu tiên của thân truyện luôn đứng đầu danh sách
    nếu đủ điều kiện. Mỗi câu là nguyên văn (chỉ gộp xuống dòng thành dấu cách)."""
    n = len(than)
    doan = than[int(n * 0.04):int(n * 0.96)]
    cau = []
    for p in re.split(r"\n\s*\n", doan):
        p = re.sub(r"\s+", " ", p).strip()
        if len(p) < 40 or p.isupper() or not p[0].isupper():
            continue
        for c in re.split(r"(?<=[.!?])\s+(?=[A-Z])", p):
            c = c.strip()
            tu = len(c.split())
            if tu_toi_thieu <= tu <= tu_toi_da and c[-1] in ".!?" and c[0].isupper() and not _CAM_TRICH.search(c) and c.count("(") == c.count(")"):
                cau.append(c)
    if len(cau) <= toi_da:
        return cau
    buoc = len(cau) / (toi_da - 1)
    chon = [cau[0]] + [cau[int(i * buoc)] for i in range(1, toi_da - 1)] + [cau[-1]]
    return list(dict.fromkeys(chon))


def chon_trich_dan(cfg: dict, tieu_de: str, tac_gia: str, ung_vien: list[str], so: int = 3, tu_toi_da: int = 34) -> list[str]:
    """Nhờ Ollama chọn `so` câu đáng nhớ nhất; hỏng hoặc không hợp lệ thì chọn theo độ dài. Luôn là câu nguyên văn trong `ung_vien`."""
    from kenh_chung import ollama
    ung_vien = [c for c in ung_vien if len(c.split()) <= tu_toi_da]
    if len(ung_vien) <= so:
        return ung_vien
    chon: list[int] = []
    try:
        ds = "\n".join(f"{i}. {c}" for i, c in enumerate(ung_vien))
        d = ollama.sinh_json(cfg, f'Below are numbered sentences taken from the book "{tieu_de}" by {tac_gia}.\n{ds}\n\nChoose the {so} sentences that are most '
                                  "memorable, vivid and understandable on their own without any other context. Prefer sentences that carry an idea. "
                                  f'Return JSON: {{"choices": [<{so} different numbers>]}}', so_lan_thu=1, toi_da_token=80,
                             luoc_do={"type": "object", "properties": {"choices": {"type": "array", "items": {"type": "integer"}, "minItems": so, "maxItems": so}},
                                      "required": ["choices"]})
        chon = [int(i) for i in d.get("choices", []) if isinstance(i, (int, float)) and 0 <= int(i) < len(ung_vien)]
    except Exception as e:  # noqa: BLE001
        log.warning("Ollama không chọn được trích dẫn: %s", e)
    chon = list(dict.fromkeys(chon))[:so]
    for xa in (len(ung_vien) // (so + 2), 0):                  # bổ sung theo độ dài vừa phải, cố gắng rải đều trước, không được thì lấy bất kỳ
        for i in sorted(range(len(ung_vien)), key=lambda i: abs(len(ung_vien[i].split()) - 18)):
            if len(chon) >= so:
                break
            if i not in chon and all(abs(i - j) > xa for j in chon):
                chon.append(i)
    return [ung_vien[i] for i in sorted(chon)]


def lay_tu_lieu(cfg: dict, tap: dict) -> dict:
    """Gom mọi thứ của một tập: {"trang": [sách, tác giả], "muc": [...], "chu": toàn văn Wikipedia để kiểm định, "trich_ung_vien": [câu nguyên văn]}.
    Văn bản Gutenberg không lưu lại, chỉ giữ các câu ứng viên; không tải được thì tập vẫn làm, chỉ không có trích dẫn."""
    trang = []
    for ten in tap["trang"]:
        try:
            trang.append(lay_trang(cfg, ten))
        except ValueError as e:
            if not trang:
                raise
            log.warning("Bỏ trang phụ: %s", e)
    try:
        ung = ung_vien_trich_dan(lay_van_ban(cfg, tap["gutenberg"]))
    except Exception as e:  # noqa: BLE001
        log.warning("Không lấy được văn bản sách %s: %s (làm không có trích dẫn)", tap["gutenberg"], e)
        ung = []
    return {"trang": trang, "muc": [m for t in trang for m in t["muc"]], "chu": "\n".join(t["chu"] for t in trang), "trich_ung_vien": ung}
