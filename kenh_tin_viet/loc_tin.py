"""Lọc tin, gom cụm cùng sự việc, áp quy tắc nguồn (cơ quan 1 nguồn; báo lớn >= 2 nguồn) và chấm điểm tin nóng."""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta, timezone

from kenh_chung import trang_thai

# ---- bỏ qua: tin đồn, hình sự chưa kết luận, giật gân người nổi tiếng
TU_DON = ["tin đồn", "đồn đoán", "rộ tin", "rộ thông tin", "chưa được xác nhận", "chưa xác thực", "chưa kiểm chứng",
          "nghi vấn", "lan truyền", "mạng xã hội xôn xao", "xôn xao", "cư dân mạng", "dân mạng"]
TU_HINH_SU = ["khởi tố", "bắt tạm giam", "bắt giữ", "bị bắt", "nghi phạm", "nghi can", "đối tượng", "truy nã", "án mạng",
              "giết người", "sát hại", "hiếp dâm", "xâm hại", "cướp", "trộm", "lừa đảo", "ma túy", "ma tuý",
              "đánh bạc", "tử vong", "thi thể", "vụ án", "điều tra", "tố cáo", "tai nạn", "đâm", "chém", "bạo hành",
              "tự tử", "nhảy lầu", "cháy", "vây đánh", "hành hung", "clip", "tố giác", "hầu tòa", "xét xử", "tuyên án", "kêu án", "viện kiểm sát"]
TU_NGUOI_NOI_TIENG = ["sao việt", "nghệ sĩ", "ca sĩ", "diễn viên", "hoa hậu", "á hậu", "người mẫu", "showbiz", "scandal",
                      "drama", "lộ ảnh", "ly hôn", "ly dị", "bạn trai", "bạn gái", "kol", "tiktoker", "youtuber",
                      "idol", "cầu thủ", "vợ chồng", "đám cưới", "hẹn hò", "nghi án", "bóc phốt", "phốt",
                      "gây sốc", "kinh hoàng", "rùng mình", "sốc", "bất ngờ", "không thể tin", "chấn động"]
# bài quảng cáo / tài trợ
TU_QUANG_CAO = ["pr", "quảng cáo", "advertorial", "khuyến mãi", "ưu đãi", "tặng quà", "ra mắt sản phẩm",
                "tuyển sinh", "hợp tác", "tri ân", "đồng hành"]
# tin nóng / có giá trị dịch vụ công
TU_NONG = {
    "thủ tướng": 3, "chủ tịch nước": 3, "quốc hội": 3, "chính phủ": 2, "nghị quyết": 3, "nghị định": 3, "thông tư": 2,
    "quyết định": 2, "phê duyệt": 2, "bộ trưởng": 2, "tổng bí thư": 3, "bão": 6, "áp thấp": 4, "lũ": 4, "lụt": 4,
    "sạt lở": 5, "sơ tán": 3, "khẩn cấp": 3, "động đất": 6, "mưa lớn": 3, "rét đậm": 3, "nắng nóng": 2, "thiên tai": 3, "dịch": 3, "giá xăng": 4,
    "giá vàng": 3, "lãi suất": 3, "tỷ giá": 2, "gdp": 3, "tăng trưởng": 3, "xuất khẩu": 2, "lạm phát": 3,
    "cao tốc": 2, "sân bay": 2, "đường sắt": 2, "luật": 2, "mức lương": 3, "lương cơ sở": 4, "bảo hiểm": 2,
    "tuyển sinh": 1, "kỳ thi": 2, "học sinh": 1, "giá điện": 4, "thuế": 2, "thị trường": 1, "hội nghị": 1, "thăm": 1,
    "ký kết": 2, "hiệp định": 3, "asean": 2, "apec": 2, "liên hợp quốc": 2, "chuyển đổi số": 1, "an toàn giao thông": 2,
}

_STOP = set("""và của là có cho các một những được trong với này đó khi để tại theo từ đã sẽ đang cũng như không
về ra vào lên xuống hơn nhiều rất đến sau trước năm ngày tháng tin mới nhất người việc làm nhưng nếu thì mà bị
""".split())


def bo_dau(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


def _chua(van_ban: str, ds: list[str]) -> str | None:
    v = (van_ban or "").lower()
    for t in ds:
        if re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", v):
            return t
    return None


def ly_do_bo(tin: dict) -> str | None:
    """None = giữ; ngược lại trả lý do bỏ (tin đồn, hình sự, người nổi tiếng giật gân, quảng cáo)."""
    vb = tin["tieu_de"] + " " + tin.get("tom_tat", "")
    for ten, ds in (("tin đồn", TU_DON), ("hình sự", TU_HINH_SU), ("giật gân người nổi tiếng", TU_NGUOI_NOI_TIENG)):
        t = _chua(vb, ds)
        if t:
            return f"{ten}: '{t}'"
    t = _chua(tin["tieu_de"], TU_QUANG_CAO)
    if t:
        return f"quảng cáo: '{t}'"
    if len(tin["tieu_de"]) < 20:
        return "tiêu đề quá ngắn"
    if re.match(r"^\s*\[|^(video|clip|ảnh|infographic|podcast|emagazine|trực tiếp|điểm tin|bản tin|tiêu điểm|phóng sự)\b",
                tin["tieu_de"], re.I):
        return "dạng video/tổng hợp, không phải một sự việc"
    return None


def loc(tin: list[dict]) -> tuple[list[dict], list[tuple[dict, str]]]:
    giu, bo = [], []
    for t in tin:
        ly = ly_do_bo(t)
        (bo.append((t, ly)) if ly else giu.append(t))
    return giu, bo


# ---- gom cụm
_CHUNG_HOA = {bo_dau(x) for x in """Chủ Tịch Thủ Tướng Bộ Trưởng Quốc Hội Tổng Bí Thư Chính Phủ Việt Nam Thành Phố Tỉnh Nhà Nước
Công An Ủy Ban Nhân Dân Hà Nội Tin Mới Phó Giám Đốc Đại Hội Hội Nghị Trung Ương Đảng""".split()}


def _tu_khoa_manh(s: str) -> set[str]:
    """Số và tên riêng đặc thù (bỏ chức danh/cơ quan phổ biến) trong tiêu đề: tín hiệu mạnh cùng sự việc."""
    so = set(re.findall(r"\d[\d.,]*", s))
    ten = {bo_dau(w) for w in re.findall(r"(?<!^)(?<![.!?]\s)\b[A-ZĐÀ-Ỹ][\wà-ỹ]+", s)} - _CHUNG_HOA
    return so | ten


_STOP_KHONG_DAU = {bo_dau(x) for x in _STOP}


_CACHE_F: dict[str, dict] = {}


def _dac_trung(t: dict) -> dict:
    """Đặc trưng tính sẵn (bộ nhớ đệm theo url+tiêu đề, không nhét vào dict tin để còn ghi JSON) để so sánh nhanh."""
    khoa = t["url"] + "|" + t["tieu_de"]
    if khoa not in _CACHE_F:
        if len(_CACHE_F) > 20000:
            _CACHE_F.clear()
        ta = {w for w in re.findall(r"[a-z0-9]+", bo_dau(t["tieu_de"])) if w not in _STOP_KHONG_DAU and len(w) > 1}
        sa = {w for w in re.findall(r"[a-z0-9]+", bo_dau(t["tieu_de"] + " " + t.get("tom_tat", "")))
              if w not in _STOP_KHONG_DAU and len(w) > 1}
        _CACHE_F[khoa] = {"td": ta, "nd": sa, "manh": _tu_khoa_manh(t["tieu_de"])}
    return _CACHE_F[khoa]


def giong_nhau(a: dict, b: dict) -> float:
    """Điểm 0..1 hai tin cùng một sự việc: độ giống tiêu đề + trùng từ trong tiêu đề/tóm tắt."""
    fa, fb = _dac_trung(a), _dac_trung(b)
    j_td = len(fa["td"] & fb["td"]) / max(1, len(fa["td"] | fb["td"]))
    j_nd = len(fa["nd"] & fb["nd"]) / max(1, min(len(fa["nd"]), len(fb["nd"])))
    manh = len(fa["manh"] & fb["manh"])
    diem = max(j_td * 1.4, j_nd * 0.8)
    if diem >= 0.35:  # chỉ tính so khớp chuỗi (chậm) khi đã có dấu hiệu giống
        diem = max(diem, trang_thai.do_giong(a["tieu_de"], b["tieu_de"]))
    if manh >= 2 and j_td >= 0.35:
        diem = max(diem, 0.7)
    return min(1.0, diem)


NGUONG_CUM = 0.6
NGUONG_DOI_CHUNG = 0.65  # hai báo lớn đưa cùng sự việc: so trực tiếp với nhau


def gom_cum(tin: list[dict], nguong: float = NGUONG_CUM) -> list[list[dict]]:
    """Gom tin cùng sự việc: so với tin đầu cụm (tránh nối chuỗi các tin khác nhau), dùng chỉ mục từ để chỉ so các tin có >= 2 từ chung."""
    cum: list[list[dict]] = []
    chi_muc: dict[str, set[int]] = {}
    for t in tin:
        tu = _dac_trung(t)["td"]
        ung: dict[int, int] = {}
        for w in tu:
            for i in chi_muc.get(w, ()):
                ung[i] = ung.get(i, 0) + 1
        dat = None
        for i in sorted(ung, key=lambda k: -ung[k]):
            if ung[i] >= 2 and len(cum[i]) < 12 and giong_nhau(t, cum[i][0]) >= nguong:
                dat = i
                break
        if dat is None:
            cum.append([t])
            dat = len(cum) - 1
        else:
            cum[dat].append(t)
        for w in tu:
            chi_muc.setdefault(w, set()).add(dat)
    return cum


def dat_quy_tac_nguon(cum: list[dict]) -> bool:
    """Có >= 1 nguồn cơ quan, hoặc >= 2 báo lớn khác nhau."""
    if any(t["loai"] == "co_quan" for t in cum):
        return True
    lon = [t for t in cum if t["loai"] == "bao_lon"]
    for i, a in enumerate(lon):
        for b in lon[i + 1:]:
            if a["ma_nguon"] != b["ma_nguon"] and giong_nhau(a, b) >= NGUONG_DOI_CHUNG:
                return True
    return False


def tin_chinh(cum: list[dict]) -> dict:
    """Bài dùng làm văn bản nguồn: ưu tiên bài của cơ quan, rồi bài sớm nhất."""
    return sorted(cum, key=lambda t: (t["loai"] != "co_quan", t["ngay"]))[0]


# Tin lễ tân: đúng nhưng ít giá trị với người xem Short (điện mừng, tiếp khách, dự hội nghị...)
_LE_TAN = re.compile(r"^(Điện mừng|Điện chia buồn|Chúc mừng)|(?<!\w)(điện mừng|tiếp (Tổng Giám đốc|Đại sứ|Chủ tịch|Bộ trưởng|đoàn)|"
                     r"dự (hội nghị|lễ|phiên)|thăm và chúc|trao quà|gặp mặt)(?!\w)", re.I)


def cham_diem(cum: list[dict], bay_gio: datetime | None = None) -> float:
    bay_gio = bay_gio or datetime.now(timezone.utc)
    chinh = tin_chinh(cum)
    vb = chinh["tieu_de"] + " " + chinh.get("tom_tat", "")
    d = 0.0
    v = vb.lower()
    for t, w in TU_NONG.items():
        if re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", v):
            d += w
    d += 2.0 * (len({t["ma_nguon"] for t in cum}) - 1)
    d += 1.5 if any(t["loai"] == "co_quan" for t in cum) else 0
    if re.search(r"\d", chinh["tieu_de"]):
        d += 1
    tuoi_h = (bay_gio - datetime.strptime(max(t["ngay"] for t in cum), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
              ).total_seconds() / 3600
    d += max(0.0, 2.0 - tuoi_h / 6)
    if _LE_TAN.search(chinh["tieu_de"]):
        d -= 6.0
    return round(d, 2)


def chon_ung_vien(tin: list[dict], bay_gio: datetime | None = None, da_dung=None) -> list[dict]:
    """Từ tin thô -> danh sách ứng viên {"cum","chinh","diem","id"} đã lọc, đạt quy tắc nguồn, chưa dùng; điểm cao trước.

    `da_dung(tieu_de, url) -> bool` kiểm trùng tin đã làm (SQLite).
    """
    giu, _ = loc(tin)
    ket = []
    for c in gom_cum(sorted(giu, key=lambda x: x["ngay"])):
        if not dat_quy_tac_nguon(c):
            continue
        ch = tin_chinh(c)
        if da_dung and any(da_dung(t["tieu_de"], t["url"]) for t in c):
            continue
        ket.append({"cum": c, "chinh": ch, "diem": cham_diem(c, bay_gio), "id": trang_thai.chuan_hoa_url(ch["url"])})
    ket.sort(key=lambda x: (-x["diem"], x["chinh"]["ngay"]))
    return ket
