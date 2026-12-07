"""Viết truyện trùng sinh / sống lại dài ~60 phút đọc bằng Ollama chạy trên máy.

Quy trình: chọn kiểu truyện + phôi ngẫu nhiên (mốc quay về, nỗi đau, kẻ phản diện, lợi thế, bí mật) ->
lập dàn ý 2 bước (A nháp theo khung 12 nhịp, B biên tập, hỏng thì giữ A) -> code chọn tiêu đề và dựng chữ
thumbnail -> viết từng chương (có nhịp, cảnh đinh, móc cuối, tóm tắt nối chương, bỏ đoạn lặp) -> làm sạch ->
lưu kich_ban.json + ghi lịch sử chống trùng.
Nguyên tắc: khung cứng do code quyết, model chỉ điền chi tiết; đầu ra quan trọng đều kiểm bằng luật + có dự phòng.
Mỗi chương lưu cache riêng nên chạy lại sẽ viết tiếp từ chương dở.
"""
from __future__ import annotations

import difflib
import json
import logging
import random
import re
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import requests

from .cau_hinh import duong_dan

log = logging.getLogger(__name__)

CJK = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]")

NGOI_KE = {
    "thu_ba": ('- Kể ở ngôi thứ ba (gọi nhân vật bằng tên, "cô", "anh", "bà"...), như người dẫn truyện ngồi kể lại, '
               'giọng ấm, cảm xúc, hợp nghe vào ban đêm; nội tâm nhân vật viết dạng "cô thầm nghĩ..." hoặc lời độc thoại trong ngoặc kép.'),
    "thu_nhat": '- Kể ở ngôi thứ nhất "tôi" của nhân vật chính, giọng trầm, cảm xúc, hợp nghe vào ban đêm.',
}


def _luat(cfg: dict) -> str:
    ngoi = NGOI_KE.get(cfg["kich_ban"].get("ngoi_ke", "thu_ba"), NGOI_KE["thu_ba"])
    return f"""Luật viết bắt buộc:
- Viết hoàn toàn bằng tiếng Việt tự nhiên như người Việt kể chuyện, KHÔNG dùng chữ Hán, không xen tiếng Anh.
- Bối cảnh, tên người, địa danh là Việt Nam (tên kiểu Việt: Minh, Lan, Hùng, Thảo, Quân...).
{ngoi}
- Văn để ĐỌC THÀNH TIẾNG: câu rõ ràng, không dùng ký hiệu, không gạch đầu dòng, không markdown, không tiêu đề, không chú thích.
- Hội thoại đặt trong ngoặc kép, có câu dẫn ai nói để người nghe không lẫn.
- Không có nội dung tình dục, không bạo lực ghê rợn, không chính trị, không nhắc thương hiệu hay người thật."""


# ---------------------------------------------------------------- gọi Ollama

def _hoi(cfg: dict, url: str, he_thong: str, cau_hoi: str, json_mode: bool = False,
         so_token: int = 3500) -> str:
    oc = cfg["ollama"]
    body = {
        "model": oc["model"],
        "messages": [{"role": "system", "content": he_thong}, {"role": "user", "content": cau_hoi}],
        "stream": False,
        "options": {"temperature": oc.get("nhiet_do", 0.85), "num_ctx": oc.get("so_ngu_canh", 8192),
                    "num_predict": so_token, "repeat_penalty": 1.12, "top_p": 0.92},
    }
    if json_mode:
        body["format"] = "json"
    loi = None
    for lan in range(cfg["kich_ban"].get("so_lan_thu_lai", 3)):
        try:
            r = requests.post(f"{url}/api/chat", json=body, timeout=3 * 3600)
            r.raise_for_status()
            return r.json()["message"]["content"]
        except (requests.RequestException, KeyError, ValueError) as e:
            loi = e
            log.warning("Gọi Ollama lỗi (lần %d): %s", lan + 1, e)
            time.sleep(5 * (lan + 1))
    raise RuntimeError(f"Ollama lỗi liên tục: {loi}")


# ---------------------------------------------------------------- lịch sử chống trùng

def _file_lich_su(cfg: dict) -> Path:
    return duong_dan(cfg, cfg["chung"]["thu_muc_du_lieu"]) / "lich_su.json"


def doc_lich_su(cfg: dict) -> list[dict]:
    p = _file_lich_su(cfg)
    return json.loads(p.read_text("utf-8")) if p.exists() else []


def _ghi_lich_su(cfg: dict, muc: dict) -> None:
    p = _file_lich_su(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    ds = doc_lich_su(cfg)
    ds.append(muc)
    tam = p.with_suffix(".tmp")
    tam.write_text(json.dumps(ds, ensure_ascii=False, indent=1), "utf-8")
    tam.replace(p)


def _giong_nhau(a: str, b: str) -> float:
    a, b = a.lower(), b.lower()
    ty_le = difflib.SequenceMatcher(None, a, b).ratio()
    ta, tb = set(re.findall(r"\w+", a)), set(re.findall(r"\w+", b))
    jac = len(ta & tb) / max(1, len(ta | tb))
    return max(ty_le, jac)


def _bi_trung(dan_y: dict, lich_su: list[dict], nguong: float = 0.55) -> str | None:
    for cu in lich_su:
        if _giong_nhau(dan_y["tieu_de"], cu.get("tieu_de", "")) > nguong:
            return cu["tieu_de"]
        if dan_y.get("y_tuong") and cu.get("y_tuong") and _giong_nhau(dan_y["y_tuong"], cu["y_tuong"]) > nguong:
            return cu["tieu_de"]
    return None


def _chon_the_loai(cfg: dict, lich_su: list[dict]) -> str:
    ds = cfg["kich_ban"]["the_loai"]
    gan_day = [m.get("the_loai") for m in lich_su[-len(ds):]]
    it_dung = [t for t in ds if t not in gan_day] or ds
    return random.choice(it_dung)


def _chon_phoi(cfg: dict, lich_su: list[dict]) -> dict:
    """Chọn ngẫu nhiên 1 mục mỗi danh sách phôi, tránh mục đã dùng ở 5 truyện gần nhất nếu được."""
    ds_phoi = cfg["kich_ban"].get("phoi", {})
    gan_day = [m.get("phoi") or {} for m in lich_su[-5:]]
    phoi = {}
    for khoa, ds in ds_phoi.items():
        if not ds:
            continue
        da_dung = {g.get(khoa) for g in gan_day}
        phoi[khoa] = random.choice([x for x in ds if x not in da_dung] or list(ds))
    return phoi


# ---------------------------------------------------------------- làm sạch

def _lam_sach(van: str) -> list[str]:
    van = van.replace("\r", "")
    van = re.sub(r"[*#_`>|~]+", "", van)
    doan_ra = []
    for doan in re.split(r"\n\s*\n|\n", van):
        doan = doan.strip().strip("-•").strip()
        if not doan:
            continue
        if re.match(r"^(chương|phần|hồi)\s*[\dIVXLC]+", doan, re.I) and len(doan) < 80:
            continue  # bỏ dòng tiêu đề chương model tự thêm
        if re.match(r"^(hết chương|còn tiếp|\(còn tiếp\)|end)", doan, re.I):
            continue
        if CJK.search(doan):
            # bỏ câu lẫn chữ Hán/Nhật/Hàn, giữ phần còn lại của đoạn
            cau = [c for c in re.split(r"(?<=[.!?…。！？])\s*", doan) if not CJK.search(c)]
            doan = " ".join(cau).strip()
            if not doan:
                continue
        doan = re.sub(r"\s{2,}", " ", doan)
        doan_ra.append(doan)
    # gộp đoạn quá ngắn vào đoạn trước cho giọng đọc liền mạch
    gop: list[str] = []
    for d in doan_ra:
        if gop and len(d) < 60 and not d.startswith('"') and not gop[-1].endswith('"'):
            gop[-1] += " " + d
        else:
            gop.append(d)
    return gop


def _dem_tu(doan: list[str]) -> int:
    return sum(len(d.split()) for d in doan)




# ---------------------------------------------------------------- khung 12 nhịp

KHUNG_12 = [
    ("Mở màn kiếp trước",
     "Mở màn kiếp trước: cảnh cái chết/nỗi đau tận cùng kể thật cụ thể, rồi tỉnh dậy ở quá khứ, nhận ra thời điểm "
     "qua một chi tiết đời thường (tờ lịch, bài hát, giọng mẹ gọi)."),
    ("Lời thề",
     "Lời thề: nhân vật xác nhận mình đã sống lại, nhớ lại sai lầm, lặng lẽ thề đổi khác; hành động khác đi ngay "
     "lần đầu tiên khiến người xung quanh ngạc nhiên."),
    ("Vả mặt nhỏ đầu tiên",
     "Vả mặt nhỏ đầu tiên: kẻ xấu giở trò quen thuộc như kiếp trước, nhân vật đã biết trước nên khiến hắn bẽ mặt "
     "trước mọi người."),
    ("Phản diện ra tay",
     "Phản diện nghi ngờ và ra tay mạnh hơn; nhân vật bị dồn vào thế khó."),
    ("Thắng lợi đầu tiên",
     "Dùng lợi thế biết trước để lật thế, có thắng lợi đầu tiên rõ ràng (tiền, việc làm, bằng chứng)."),
    ("Đời sống mới",
     "Đời sống mới mở ra: tình thân hàn gắn, có người đồng hành/người thương; cho người nghe thở và ấm lòng."),
    ("Cú lật giữa truyện",
     "Cú lật giữa truyện: lộ ra bí mật (lấy từ phôi) khiến mọi chuyện phức tạp hơn tưởng tượng."),
    ("Phản diện phản công",
     "Phản diện phản công dữ dội, nhân vật mất mát thật sự (người thân gặp nạn, bị vu oan, mất trắng một thứ)."),
    ("Đáy vực",
     "Đáy vực: tưởng như lịch sử kiếp trước lặp lại; nhân vật suýt gục nhưng nhớ lời thề."),
    ("Giăng bẫy ngược",
     "Gom bằng chứng, có đồng minh, giăng bẫy ngược."),
    ("Cao trào vạch mặt",
     "Cao trào: vạch mặt công khai trước họ hàng/làng xóm/công ty, phản diện trả giá xứng đáng (pháp luật, mất hết, "
     "bị mọi người quay lưng), không bạo lực ghê rợn."),
    ("Kết",
     "Kết: cuộc sống mới bình yên, so sánh với kiếp trước, một hình ảnh/câu nói đọng lại; chỉ đến đây mới có bài học."),
]


def _chi_so_nhip(i: int, n: int) -> int:
    """Chương thứ i (từ 0) trong truyện n chương rơi vào nhịp nào (0..11) của KHUNG_12."""
    if n <= 1:
        return 0
    return round(i * (len(KHUNG_12) - 1) / (n - 1))


def khung_theo_so_chuong(n: int) -> list[tuple[str, str]]:
    """Nén/giãn khung 12 nhịp cho n chương: chương đầu luôn nhịp 1, chương cuối luôn nhịp 12."""
    return [KHUNG_12[_chi_so_nhip(i, n)] for i in range(n)]


def _chuong_cua_nhip(n: int, nhip: int) -> int:
    """Số thứ tự chương (từ 1) gần nhất với nhịp `nhip` (từ 1)."""
    return min(range(n), key=lambda i: (abs(_chi_so_nhip(i, n) - (nhip - 1)), i)) + 1


# ---------------------------------------------------------------- tiêu đề + chữ thumbnail

TU_CAM = ["tăng tuổi", "thành công rực rỡ", "cuộc đời mới thành công"]
TU_XUNG_DOT = ["phản bội", "hối hận", "lật", "vạch mặt", "đuổi", "bỏ rơi", "báo hiếu", "bù đắp", "tay trắng", "quyết"]
THUMB_PHU_DU_PHONG = "LẦN NÀY TÔI SẼ KHÁC"

# Mốc quay về -> chữ rút gọn trên thumbnail (đã IN HOA, ngắn để to và dễ đọc)
RUT_GON_MOC = {
    "năm 18 tuổi": "TUỔI 18",
    "ngày cưới": "NGÀY CƯỚI",
    "đêm trước ngày cưới": "TRƯỚC NGÀY CƯỚI",
    "năm 1990": "NĂM 1990",
    "năm 1995": "NĂM 1995",
    "năm 1998": "NĂM 1998",
    "năm 2003": "NĂM 2003",
    "ngày nhận giấy báo đại học": "NGÀY NHẬP HỌC",
    "ngày mẹ đổ bệnh": "MẸ ĐỔ BỆNH",
    "ngày ký giấy bán nhà": "NGÀY BÁN NHÀ",
    "ngày bị đuổi việc": "NGÀY BỊ ĐUỔI",
    "ngày đầu về làm dâu": "NGÀY LÀM DÂU",
    "năm con gái lên năm": "CON LÊN NĂM",
    "mùa lũ năm ấy": "MÙA LŨ NĂM ẤY",
}


def _viet_hoa_dau_tu(s: str) -> str:
    """Title-case tiếng Việt an toàn: chỉ đổi ký tự đầu mỗi từ (từ viết hoa toàn bộ thì hạ phần còn lại)."""
    s = unicodedata.normalize("NFC", s)
    tu = []
    for w in s.split():
        if len(w) > 1 and w.isupper() and not any(c.isdigit() for c in w):
            w = w.lower()
        tu.append(w[:1].upper() + w[1:])
    return " ".join(tu)


def _chuan_hoa_tieu_de(s: str) -> str:
    s = unicodedata.normalize("NFC", str(s or ""))
    s = re.sub(r"[\"“”‘’'«»]", "", s)
    return _viet_hoa_dau_tu(re.sub(r"\s+", " ", s).strip(" .-–:"))


def _co_chu_la(s: str) -> bool:
    """Có chữ Hán/Nhật/Hàn, chữ cái ngoài hệ Latin, hoặc chữ f j w z (không có trong tiếng Việt)."""
    if CJK.search(s) or re.search(r"[fjwzFJWZ]", s):
        return True
    return any(c.isalpha() and not unicodedata.name(c, "").startswith("LATIN") for c in s)


def _moc_bien_the(moc: str) -> list[str]:
    moc = moc.strip().lower()
    if not moc:
        return []
    bt = [moc]
    rut = re.sub(r"^(đêm trước |ngày |năm |mùa )+", "", moc).strip()
    if rut and rut != moc:
        bt.append(rut)
    return bt


def _ly_do_loai(tt: str, lich_su: list[dict]) -> str | None:
    th = tt.lower()
    if _co_chu_la(tt):
        return "chữ lạ"
    if not 35 <= len(tt) <= 95:
        return "độ dài"
    if "trùng sinh" not in th and "sống lại" not in th:
        return "thiếu Trùng Sinh/Sống Lại"
    if "," not in tt:
        return "không có dấu phẩy"
    tu = [re.sub(r"\W+", "", w) for w in th.split()]
    if any(a and a == b for a, b in zip(tu, tu[1:])):
        return "lặp từ liền nhau"
    if any(c in th for c in TU_CAM):
        return "từ cấm"
    for cu in lich_su:
        if _giong_nhau(tt, cu.get("tieu_de", "")) > 0.55:
            return "trùng lịch sử"
    return None


def _diem_tieu_de(tt: str, moc: str) -> int:
    th = tt.lower()
    diem = 0
    if any(b in th for b in _moc_bien_the(moc)):
        diem += 3
    diem += min(3, sum(1 for t in TU_XUNG_DOT if t in th))
    if 55 <= len(tt) <= 85:
        diem += 2
    return diem


def _ngan_hop_le(s, toi_thieu: int, toi_da: int) -> str:
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    if not s or _co_chu_la(s) or not toi_thieu <= len(s.split()) <= toi_da:
        return ""
    return s


def _tieu_de_du_phong(dy: dict) -> str:
    moc = _viet_hoa_dau_tu(dy.get("phoi", {}).get("moc_quay_ve") or "Quá Khứ")
    vai = _ngan_hop_le(_chuan_hoa_tieu_de(dy.get("vai_chinh", "")), 2, 5)
    hd = _ngan_hop_le(_chuan_hoa_tieu_de(dy.get("hanh_dong", "")), 3, 12)
    hd = re.sub(r"^quyết\s+", "", hd, flags=re.I)
    if vai and hd and len(vai) <= 30 and len(hd) <= 70:
        return _viet_hoa_dau_tu(f"Trùng Sinh Về {moc}, {vai} Quyết {hd}")
    return _viet_hoa_dau_tu(f"Trùng Sinh Về {moc}, Cô Quyết Viết Lại Số Phận Của Mình")


def _chon_tieu_de(ung_vien: list, dy: dict, lich_su: list[dict] | None = None) -> str:
    """Chấm điểm các tiêu đề ứng viên, chọn cái tốt nhất; không cái nào đạt thì dựng tiêu đề dự phòng từ phôi."""
    moc = dy.get("phoi", {}).get("moc_quay_ve", "")
    tot = []
    for uv in ung_vien or []:
        if not isinstance(uv, str):
            continue
        tt = _chuan_hoa_tieu_de(uv)
        ly_do = _ly_do_loai(tt, lich_su or [])
        if ly_do:
            log.info("Loại tiêu đề «%s»: %s", tt, ly_do)
            continue
        tot.append((_diem_tieu_de(tt, moc), -len(tot), tt))
    if tot:
        return max(tot)[2]
    log.warning("Không ứng viên tiêu đề nào đạt, dùng tiêu đề dự phòng từ phôi")
    return _tieu_de_du_phong(dy)


def _rut_gon_moc(moc: str) -> str:
    m = re.sub(r"\s+", " ", moc.strip().lower())
    if m in RUT_GON_MOC:
        return RUT_GON_MOC[m]
    if g := re.fullmatch(r"năm (\d{4})", m):
        return f"NĂM {g.group(1)}"
    if g := re.fullmatch(r"năm (\d{1,2}) tuổi", m):
        return f"TUỔI {g.group(1)}"
    return " ".join(m.split()[-3:]).upper()


def _thumbnail_chu(moc: str, tieu_de: str) -> str:
    th = tieu_de.lower()
    vt, vs = th.find("trùng sinh"), th.find("sống lại")
    mo_dau = "SỐNG LẠI" if vs >= 0 and (vt < 0 or vs < vt) else "TRÙNG SINH"
    rut = _rut_gon_moc(moc) if moc else ""
    return f"{mo_dau} {rut}".strip()


def _chon_thumbnail_phu(ung_vien: list, thumbnail_chu: str) -> str:
    chu = set(thumbnail_chu.upper().split())
    for uv in ung_vien or []:
        if not isinstance(uv, str):
            continue
        c = re.sub(r"[\"“”'.!,;:]+", "", uv).strip().upper()
        c = re.sub(r"\s+", " ", c)
        if not c or _co_chu_la(c) or not 3 <= len(c.split()) <= 8:
            continue
        if len(chu & set(c.split())) > 1:
            continue
        return c
    return THUMB_PHU_DU_PHONG


# ---------------------------------------------------------------- dàn ý

VI_DU_TIEU_DE = """Công thức: [Nỗi đau hoặc thân phận] + [mốc sống lại] + [quyết định/hệ quả gây tò mò]. Viết như người Việt nói, rõ ai làm gì.
Ví dụ tốt:
- "Bị Chồng Và Em Gái Phản Bội Đến Chết, Tôi Trùng Sinh Về Ngày Cưới Và Lật Ngược Ván Cờ"
- "Trùng Sinh Về Năm 1995, Cô Gái Nghèo Bị Cướp Công Trình Tay Trắng Dựng Cơ Nghiệp"
- "Sống Lại Năm 18 Tuổi, Cô Quyết Không Để Mẹ Phải Khóc Thêm Lần Nào Nữa"
- "Bị Mẹ Chồng Đuổi Đi Giữa Đêm Mưa, Cô Con Dâu Sống Lại Và Khiến Cả Nhà Chồng Hối Hận"
- "Người Cha Nghèo Sống Lại Năm 1990, Quyết Bù Đắp Cho Vợ Con Những Năm Khổ Cực"
Ví dụ XẤU (không được viết kiểu này): "Sống Lại Tăng Tuổi", "Trùng Sinh Cuộc Đời Mới Thành Công", ghép từ vô nghĩa, tiêu đề không có ai làm gì."""

NHAN_PHOI = {
    "moc_quay_ve": "Mốc quay về",
    "noi_dau_kiep_truoc": "Nỗi đau kiếp trước",
    "ke_phan_dien": "Kẻ phản diện",
    "loi_the": "Lợi thế biết trước",
    "bi_mat": "Bí mật (cú lật giữa truyện)",
}


def _khoi_phoi(phoi: dict, n: int) -> str:
    if not phoi:
        return ""
    dong = [f"- {NHAN_PHOI.get(k, k)}: {v}" for k, v in phoi.items()]
    return ("Bắt buộc dùng các yếu tố sau:\n" + "\n".join(dong)
            + "\nCác yếu tố này đã được chọn ngẫu nhiên nên có thể chưa khớp nhau hoàn toàn: được phép điều chỉnh NHẸ "
              "để câu chuyện hợp lý, nhưng phải giữ tinh thần từng yếu tố (đặc biệt mốc quay về phải xuất hiện đúng trong truyện).")


def _khoi_khung(n: int) -> str:
    return "\n".join(f"- Chương {i + 1} làm nhịp {_chi_so_nhip(i, n) + 1}/12: {mo_ta}"
                     for i, (_, mo_ta) in enumerate(khung_theo_so_chuong(n)))


def _prompt_dan_y_a(cfg: dict, the_loai: str, lich_su: list[dict], phoi: dict) -> tuple[str, str]:
    n = cfg["kich_ban"]["so_chuong"]
    cu = "\n".join(f"- {m['tieu_de']}: {m.get('y_tuong', '')}" for m in lich_su[-40:]) or "(chưa có)"
    he_thong = "Bạn là biên kịch truyện audio tiếng Việt chuyên thể loại trùng sinh, sống lại, làm lại cuộc đời."
    cau_hoi = f"""Hãy nghĩ một truyện trùng sinh/sống lại MỚI. Hướng chung: {the_loai}.

{_khoi_phoi(phoi, n)}

Các truyện kênh đã làm (KHÔNG được trùng ý tưởng, tên nhân vật chính hay tình tiết chính):
{cu}

Khung truyện cố định, mỗi chương PHẢI làm đúng nhịp được giao:
{_khoi_khung(n)}

Yêu cầu thêm:
- Đúng {n} chương. Nhân vật chính chủ động, thông minh; phản diện có động cơ rõ ràng, không ngốc.
- Mỗi chương có xung đột hoặc bước ngoặt cụ thể, không chương nào chỉ có suy nghĩ.
- Mỗi chương có "canh_dinh": 1 câu, cảnh đáng nhớ nhất của chương (có hành động hoặc câu thoại cụ thể);
  và "moc_cuoi": 1 câu, chi tiết treo ở cuối chương khiến người nghe phải nghe tiếp (chương cuối thì là câu kết đọng lại).
- "tieu_de_ung_vien": 5 tiêu đề kiểu YouTube khác nhau, mỗi tiêu đề 55-85 ký tự, bắt đầu hoặc chứa "Trùng Sinh" hoặc "Sống Lại", có dấu phẩy, viết hoa chữ cái đầu mỗi từ, nêu mốc quay về.
{VI_DU_TIEU_DE}
- "thumbnail_phu_ung_vien": 3 câu, mỗi câu 4-7 chữ IN HOA, là lời thề hoặc hệ quả, vd "LẦN NÀY TÔI KHÔNG NHỊN NỮA", "CẢ NHÀ CHỒNG CHẾT LẶNG", "QUYẾT KHÔNG ĐỂ MẸ KHÓC".
- "vai_chinh": thân phận nhân vật chính, 2-4 chữ, vd "Cô Con Dâu". "hanh_dong": điều nhân vật quyết làm, 3-8 chữ, vd "Không Để Ai Chà Đạp Mình Nữa".

{_luat(cfg)}

Trả về JSON đúng dạng:
{{"y_tuong": "một câu tóm ý tưởng chính", "gioi_thieu": "2-3 câu giới thiệu hấp dẫn cho phần mô tả video",
 "boi_canh": "thời gian, nơi chốn", "nhan_vat": [{{"ten": "...", "vai": "...", "tinh_cach": "..."}}],
 "vai_chinh": "...", "hanh_dong": "...",
 "tieu_de_ung_vien": ["...", "...", "...", "...", "..."],
 "thumbnail_phu_ung_vien": ["...", "...", "..."],
 "anh_nhan_vat": "English prompt, 1-2 sentences: the main character (gender, age, era clothing) in the most emotional moment of the story, facial expression, setting",
 "chuong": [{{"ten": "tên chương ngắn, không đánh số", "tom_tat": "3-4 câu: chuyện gì xảy ra, kết chương thế nào", "canh_dinh": "...", "moc_cuoi": "..."}}]}}
Mảng "chuong" phải có đúng {n} phần tử."""
    return he_thong, cau_hoi


HE_THONG_BIEN_TAP = "Bạn là biên tập viên khó tính của kênh truyện audio trùng sinh triệu lượt nghe"


def _prompt_dan_y_b(cfg: dict, nhap: dict) -> tuple[str, str]:
    n = len(nhap["chuong"])
    c3, c7, c11 = (_chuong_cua_nhip(n, k) for k in (3, 7, 11))
    cau_hoi = f"""Dưới đây là dàn ý nháp của một truyện trùng sinh ({n} chương). Hãy kiểm tra kỹ:
(1) nhân vật chính chủ động, thông minh, không chỉ khóc;
(2) phản diện có động cơ, không ngốc;
(3) mỗi chương có xung đột hoặc bước ngoặt cụ thể, không chương nào chỉ "suy nghĩ";
(4) cú lật ở chương {c7} bất ngờ mà hợp lý;
(5) màn vả mặt ở chương {c3} và chương {c11} hả dạ, cụ thể;
(6) không mâu thuẫn tên, tuổi, năm.
Sửa trực tiếp những chỗ yếu và trả về JSON cùng định dạng, đủ {n} chương, giữ nguyên mọi trường hiện có \
(kể cả canh_dinh, moc_cuoi, tieu_de_ung_vien, thumbnail_phu_ung_vien, vai_chinh, hanh_dong, anh_nhan_vat). \
Viết hoàn toàn bằng tiếng Việt, không chữ Hán, không xen tiếng Anh (trừ trường anh_nhan_vat).

Dàn ý nháp:
{json.dumps(nhap, ensure_ascii=False, indent=1)}"""
    return HE_THONG_BIEN_TAP, cau_hoi


def _ban_b_hop_le(a: dict, b) -> bool:
    if not isinstance(b, dict) or CJK.search(json.dumps(b, ensure_ascii=False)):
        return False
    ca, cb = a.get("chuong") or [], b.get("chuong")
    if not isinstance(cb, list) or len(cb) != len(ca):
        return False
    for x, y in zip(ca, cb):
        if not isinstance(y, dict) or not y.get("ten") or not y.get("tom_tat"):
            return False
        if any(x.get(k) and not y.get(k) for k in ("canh_dinh", "moc_cuoi")):
            return False
    for k in ("tieu_de_ung_vien", "thumbnail_phu_ung_vien", "nhan_vat"):
        if a.get(k) and not b.get(k):
            return False
    return True


def _bien_tap(cfg: dict, url: str, nhap: dict) -> dict:
    """Bước B: model biên tập lại bản nháp. Lỗi hoặc làm hỏng thì giữ bản nháp A."""
    he_thong, cau_hoi = _prompt_dan_y_b(cfg, nhap)
    try:
        b = json.loads(_hoi(cfg, url, he_thong, cau_hoi, json_mode=True, so_token=3500))
    except (json.JSONDecodeError, RuntimeError) as e:
        log.warning("Bước biên tập dàn ý lỗi (%s), giữ bản nháp", e)
        return nhap
    if not _ban_b_hop_le(nhap, b):
        log.warning("Bản biên tập dàn ý bị hỏng (thiếu chương/trường), giữ bản nháp")
        return nhap
    return {**nhap, **b}


def _dung_chu_tieu_de(dy: dict, lich_su: list[dict]) -> None:
    """Từ các ứng viên model trả về, code chọn tiêu đề và dựng chữ thumbnail."""
    ung_vien = dy.get("tieu_de_ung_vien")
    if not ung_vien:
        ung_vien = [dy["tieu_de"]] if dy.get("tieu_de") else []
    dy["tieu_de"] = _chon_tieu_de(ung_vien, dy, lich_su)
    moc = dy.get("phoi", {}).get("moc_quay_ve", "")
    dy["thumbnail_chu"] = _thumbnail_chu(moc, dy["tieu_de"])
    dy["thumbnail_phu"] = _chon_thumbnail_phu(dy.get("thumbnail_phu_ung_vien"), dy["thumbnail_chu"])


def _lap_dan_y(cfg: dict, url: str, the_loai: str, lich_su: list[dict], phoi: dict | None = None) -> dict:
    kb = cfg["kich_ban"]
    n = kb["so_chuong"]
    phoi = phoi or {}
    he_thong, cau_hoi = _prompt_dan_y_a(cfg, the_loai, lich_su, phoi)
    for lan in range(4):
        tra = _hoi(cfg, url, he_thong, cau_hoi, json_mode=True, so_token=3500)
        try:
            dy = json.loads(tra)
        except json.JSONDecodeError:
            log.warning("Dàn ý không phải JSON hợp lệ, viết lại")
            continue
        if not isinstance(dy, dict):
            continue
        ch = dy.get("chuong") if isinstance(dy.get("chuong"), list) else []
        ch = [c for c in ch if isinstance(c, dict)]
        if len(ch) < max(2, n - 2) or CJK.search(json.dumps(dy, ensure_ascii=False)):
            log.warning("Dàn ý thiếu/sai (%d chương), viết lại", len(ch))
            continue
        dy["chuong"] = ch[:n]
        dy["phoi"] = phoi
        dy["the_loai"] = the_loai
        dy["phien_ban"] = 2
        nhap = json.loads(json.dumps(dy))
        dy = _bien_tap(cfg, url, dy)
        dy["phoi"], dy["the_loai"], dy["phien_ban"] = phoi, the_loai, 2
        _dung_chu_tieu_de(dy, lich_su)
        trung = _bi_trung(dy, lich_su)
        if trung:
            log.warning("Ý tưởng trùng với truyện cũ «%s», nghĩ lại", trung)
            cau_hoi += f"\n\nLưu ý: ý tưởng «{dy['tieu_de']}» bị trùng truyện cũ, hãy nghĩ hướng khác hẳn."
            continue
        dy["dan_y_nhap"] = nhap  # bản nháp A để soi lại
        return dy
    raise RuntimeError("Không lập được dàn ý hợp lệ sau 4 lần")


def _chuan_hoa_dan_y_cu(dy: dict, lich_su: list[dict]) -> dict:
    """dan_y.json kiểu cũ (chưa có phôi/canh_dinh/moc_cuoi/tieu_de_ung_vien) vẫn chạy được."""
    if dy.get("phien_ban"):
        return dy
    cu_chu, cu_phu = dy.get("thumbnail_chu", ""), dy.get("thumbnail_phu", "")
    dy["tieu_de"] = _chon_tieu_de(dy.get("tieu_de_ung_vien") or [dy.get("tieu_de", "")], dy, lich_su)
    if dy.get("phoi", {}).get("moc_quay_ve") or not cu_chu:
        dy["thumbnail_chu"] = _thumbnail_chu(dy.get("phoi", {}).get("moc_quay_ve", ""), dy["tieu_de"])
    if not cu_phu or dy.get("tieu_de_ung_vien"):
        dy["thumbnail_phu"] = _chon_thumbnail_phu(dy.get("thumbnail_phu_ung_vien"), dy["thumbnail_chu"])
    return dy


# ---------------------------------------------------------------- viết chương

LUAT_KE_HAY = """Luật kể cho hay (bắt buộc):
- Mở chương bằng hành động, âm thanh hoặc câu thoại; KHÔNG mở bằng tóm tắt hay câu kiểu "Sau những chuyện đó...".
- Cho người nghe thấy bằng chi tiết thay vì kể lể cảm xúc: bàn tay run, mùi khói bếp, tiếng mưa trên mái tôn, bát cơm nguội.
- Hội thoại chiếm khoảng một phần ba chương; mỗi nhân vật có giọng riêng; kẻ xấu nói ngọt mà hiểm.
- Mỗi chương phải có ít nhất một khoảnh khắc căng thẳng và kết bằng đúng "móc cuối" được giao.
- Không giảng đạo lý, không tổng kết bài học (trừ chương cuối); không dùng cụm "cô thầm nghĩ"/"trong lòng cô" quá 2 lần."""


def _bo_lap(doan_moi: list[str], doan_cu_toan_truyen: list[str], nguong: float = 0.8) -> list[str]:
    """Bỏ đoạn gần trùng (difflib ratio >= ngưỡng) với đoạn đã có ở chương trước hoặc đã lặp trong cùng chương."""
    da_co = [d.lower() for d in doan_cu_toan_truyen if len(d) >= 40]
    giu = []
    for d in doan_moi:
        dl = d.lower()
        if len(d) >= 40:
            lap = False
            for c in da_co:
                sm = difflib.SequenceMatcher(None, dl, c, autojunk=False)
                if sm.real_quick_ratio() >= nguong and sm.quick_ratio() >= nguong and sm.ratio() >= nguong:
                    lap = True
                    break
            if lap:
                log.info("Bỏ đoạn lặp: %s...", d[:50])
                continue
            da_co.append(dl)
        giu.append(d)
    return giu


def _viet_chuong(cfg: dict, url: str, dy: dict, i: int, tom_tat_truoc: str, duoi_truoc: str,
                 doan_cu: list[str] | None = None) -> list[str]:
    so_tu = cfg["kich_ban"]["so_tu_moi_chuong"]
    tong = len(dy["chuong"])
    ch = dy["chuong"][i]
    nv = "; ".join(f"{x.get('ten')} ({x.get('vai')}, {x.get('tinh_cach')})" for x in dy.get("nhan_vat", []))
    vi_tri = ("chương MỞ ĐẦU: kể cái chết/nỗi đau kiếp trước thật cuốn hút rồi tỉnh lại ở quá khứ" if i == 0 else
              "chương KẾT: giải quyết mọi xung đột, kết ấm áp, câu cuối đọng lại, chỉ đến đây mới có bài học" if i == tong - 1 else
              "chương giữa: đẩy xung đột lên, kết chương bằng một chi tiết khiến người nghe muốn nghe tiếp")
    nhip = ""
    if dy.get("phoi") or ch.get("canh_dinh"):
        ten_nhip, mo_ta = khung_theo_so_chuong(tong)[i]
        nhip = f"\nNhịp của chương này trong khung truyện ({_chi_so_nhip(i, tong) + 1}/12): {mo_ta}"
    moc = ""
    if ch.get("canh_dinh"):
        moc += f"\nCảnh đinh PHẢI có trong chương: {ch['canh_dinh']}"
    if ch.get("moc_cuoi"):
        moc += f"\nKết chương bằng đúng móc cuối này: {ch['moc_cuoi']}"
    sau = ""
    if i + 1 < tong and dy["chuong"][i + 1].get("tom_tat"):
        sau = (f"\nChương sau sẽ là: {dy['chuong'][i + 1]['tom_tat']} "
               "(chỉ để em biết mà gài mầm; TUYỆT ĐỐI không kể trước nội dung này).")
    he_thong = ("Bạn là nhà văn Việt Nam viết truyện audio trùng sinh rất cuốn, giàu cảm xúc, chi tiết đời thường chân thật.\n"
                + _luat(cfg) + "\n" + LUAT_KE_HAY)
    cau_hoi = f"""Truyện: «{dy['tieu_de']}»
Bối cảnh: {dy.get('boi_canh', '')}
Nhân vật: {nv}
Diễn biến cả truyện: {' | '.join(f"{k + 1}. {c.get('tom_tat', '')}" for k, c in enumerate(dy['chuong']))}

Đã xảy ra trước đó: {tom_tat_truoc or 'chưa có, đây là chương đầu'}
Đoạn cuối của chương trước (viết nối tiếp tự nhiên, không lặp lại): {duoi_truoc or '(không có)'}

Bây giờ viết chương {i + 1}/{tong} — "{ch.get('ten', '')}": {ch.get('tom_tat', '')}
Đây là {vi_tri}.{nhip}{moc}{sau}
Độ dài khoảng {so_tu} chữ, chia nhiều đoạn văn, có miêu tả cảnh, nội tâm và hội thoại. Chỉ viết nội dung chương, không viết tiêu đề, không tóm tắt cuối chương."""
    doan = _lam_sach(_hoi(cfg, url, he_thong, cau_hoi, so_token=int(so_tu * 3.2)))
    if _dem_tu(doan) < so_tu * 0.6:
        log.info("Chương %d hơi ngắn (%d chữ), viết thêm", i + 1, _dem_tu(doan))
        tiep = _hoi(cfg, url, he_thong, cau_hoi + "\n\nPhần đã viết:\n" + "\n".join(doan[-6:])
                    + "\n\nHãy viết TIẾP phần còn lại của chương này (khoảng "
                    + str(so_tu - _dem_tu(doan)) + " chữ), không lặp lại phần đã viết.",
                    so_token=int(so_tu * 2.5))
        doan += _lam_sach(tiep)
    return _bo_lap(doan, doan_cu or [])


def _tom_tat(cfg: dict, url: str, tom_tat_cu: str, doan: list[str]) -> str:
    van = "\n".join(doan)[-6000:]
    tra = _hoi(cfg, url, "Bạn tóm tắt truyện ngắn gọn bằng tiếng Việt.",
               f"Tóm tắt cũ: {tom_tat_cu or '(chưa có)'}\n\nChương mới:\n{van}\n\n"
               "Viết lại bản tóm tắt TOÀN BỘ diễn biến đến hết chương mới trong tối đa 200 chữ, "
               "nêu tên nhân vật và chuyện đã xảy ra, ghi rõ điều nhân vật chính đang nắm trong tay "
               "và kẻ xấu đang tính gì để chương sau không quên mạch, không bình luận.", so_token=700)
    return " ".join(_lam_sach(tra))[:1600]


# ---------------------------------------------------------------- hàm chính

def tao_kich_ban(cfg: dict, thu_muc: Path, url: str | None = None) -> dict:
    thu_muc = Path(thu_muc)
    thu_muc.mkdir(parents=True, exist_ok=True)
    out = thu_muc / "kich_ban.json"
    if out.exists():
        return json.loads(out.read_text("utf-8"))
    url = (url or cfg["ollama"]["url"]).rstrip("/")
    lich_su = doc_lich_su(cfg)

    f_dy = thu_muc / "dan_y.json"
    if f_dy.exists():
        dy = _chuan_hoa_dan_y_cu(json.loads(f_dy.read_text("utf-8")), lich_su)
    else:
        the_loai = _chon_the_loai(cfg, lich_su)
        phoi = _chon_phoi(cfg, lich_su)
        log.info("Lập dàn ý, kiểu truyện: %s; phôi: %s", the_loai, phoi)
        dy = _lap_dan_y(cfg, url, the_loai, lich_su, phoi)
        f_dy.write_text(json.dumps(dy, ensure_ascii=False, indent=1), "utf-8")
    log.info("Truyện: %s (%d chương)", dy["tieu_de"], len(dy["chuong"]))

    chuong_ra = []
    tom_tat = ""
    duoi = ""
    doan_da_viet: list[str] = []
    for i, ch in enumerate(dy["chuong"]):
        f_ch = thu_muc / f"chuong_{i + 1:02d}.json"
        if f_ch.exists():
            luu = json.loads(f_ch.read_text("utf-8"))
        else:
            t0 = time.time()
            doan = _viet_chuong(cfg, url, dy, i, tom_tat, duoi, doan_da_viet)
            tt = _tom_tat(cfg, url, tom_tat, doan) if i < len(dy["chuong"]) - 1 else tom_tat
            luu = {"doan": doan, "tom_tat_den_day": tt}
            f_ch.write_text(json.dumps(luu, ensure_ascii=False, indent=1), "utf-8")
            log.info("Xong chương %d/%d: %d chữ, %.0f giây", i + 1, len(dy["chuong"]),
                     _dem_tu(doan), time.time() - t0)
        tom_tat = luu["tom_tat_den_day"]
        duoi = " ".join(luu["doan"])[-500:]
        doan_da_viet += luu["doan"]
        ten = re.sub(r"^(chương\s*\d+\s*[:.\-–]\s*)", "", ch.get("ten", ""), flags=re.I).strip()
        chuong_ra.append({"ten": f"Chương {i + 1}: {ten}" if ten else f"Chương {i + 1}", "doan": luu["doan"]})

    kb = {
        "ma": thu_muc.name,
        "tieu_de": dy["tieu_de"],
        "mo_ta": dy.get("gioi_thieu", ""),
        "the": list(dict.fromkeys(cfg["youtube"].get("the_mac_dinh", []))),
        "thumbnail_chu": dy.get("thumbnail_chu", "").strip().upper()[:40],
        "thumbnail_phu": dy.get("thumbnail_phu", "").strip().upper()[:50],
        "anh_nhan_vat": dy.get("anh_nhan_vat", "").strip()[:400],
        "chuong": chuong_ra,
        "so_chu": sum(_dem_tu(c["doan"]) for c in chuong_ra),
    }
    out.write_text(json.dumps(kb, ensure_ascii=False, indent=1), "utf-8")
    _ghi_lich_su(cfg, {"ma": kb["ma"], "tieu_de": kb["tieu_de"], "y_tuong": dy.get("y_tuong", ""),
                       "the_loai": dy.get("the_loai", ""), "phoi": dy.get("phoi", {}),
                       "ngay": datetime.now().isoformat(timespec="minutes")})
    muc_tieu = int(cfg["kich_ban"]["so_chuong"]) * int(cfg["kich_ban"]["so_tu_moi_chuong"])
    if kb["so_chu"] < 0.75 * muc_tieu:
        log.warning("Truyện ngắn hơn dự kiến: chỉ %d chữ (mục tiêu %d, ngưỡng cảnh báo %d), video sẽ ngắn hơn 60 phút",
                    kb["so_chu"], muc_tieu, int(0.75 * muc_tieu))
    log.info("Kịch bản xong: %d chữ (~%.0f phút đọc)", kb["so_chu"], kb["so_chu"] / 160)
    return kb
