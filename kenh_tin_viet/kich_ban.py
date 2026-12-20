"""Viết kịch bản tin bằng Ollama: chỉ dữ kiện bài nguồn, giọng trung lập, nói rõ "Theo <báo>" bằng lời.

Sau khi viết: kiểm hình thức + `kiem_dinh` với văn bản nguồn; sai thì viết lại (tối đa `so_lan_viet_lai` = 2 lần) rồi bỏ.
"""
from __future__ import annotations

import logging
import re
import unicodedata

from kenh_chung import kiem_dinh, ollama

from .loc_tin import bo_dau

log = logging.getLogger("kenh_tin_viet.kich_ban")

HE_THONG = ("Bạn là biên tập viên bản tin tiếng Việt, giọng trung lập, rõ ràng, súc tích. "
            "CHỈ dùng dữ kiện có trong BÀI NGUỒN. Tuyệt đối KHÔNG thêm số liệu, tên người, tên cơ quan, địa danh, "
            "ngày tháng không có trong bài. Không bình luận, không phóng đại, không suy đoán, không kết luận thay bài. "
            "Chỉ viết tiếng Việt.")
CAM_TU = ["chắc chắn", "kinh hoàng", "gây sốc", "chấn động", "theo tôi", "tôi cho rằng", "như chúng ta biết", "thật đáng tiếc"]
_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
_LATIN_LA = re.compile(r"\b(the|and|of|with|that)\b", re.I)

LOI_HINH_THUC = "hinh_thuc"


class KhongViet(Exception):
    """Không có kịch bản hợp lệ sau số lần viết lại cho phép."""


def lam_sach_bai(txt: str) -> str:
    """Bỏ tiền tố nguồn kiểu '(Chinhphu.vn) -', dòng thừa."""
    txt = re.sub(r"^.{0,140}?\((?:Chinhphu\.vn|VTV\.vn|VOV\.VN|Nhandan\.vn|TTXVN|VietnamPlus)[^)]*\)\s*[-–—]\s*", "", txt.strip(),
                 flags=re.I | re.S, count=1) if "(" in txt[:200] else txt
    return re.sub(r"\n{2,}", "\n", txt).strip()


def tu_khoa_ten_doc(ten_doc: str) -> list[str]:
    return re.findall(r"\w+", ten_doc)


def cho_phep(cfg: dict, ten_doc: str, nam: int | None = None) -> list[str]:
    """Từ được miễn kiểm định: tên báo đọc thành lời, tên kênh, năm hiện tại."""
    ds = tu_khoa_ten_doc(ten_doc) + tu_khoa_ten_doc(cfg["kenh"].get("ten", "")) + ["Theo", "TP"]
    if nam:
        ds.append(str(nam))
    return ds


def tao_prompt(chinh: dict, van_ban: str, kieu: str, ghi_chu_loi: str = "") -> str:
    if kieu == "short":
        n_cau, gioi_han = 9, 3600
        yeu_cau = ("Viết lời đọc cho một video tin ngắn (khoảng 50 giây, tổng cộng khoảng 145 từ) gồm đúng 9 câu. "
                   "Thứ tự ý: câu 1 sự việc chính; câu 2-6 các chi tiết và số liệu quan trọng; câu 7-8 bối cảnh hoặc lý do NẾU bài nêu; "
                   "câu 9 bước tiếp theo hoặc tác động NẾU bài nêu (bài không nêu thì thêm một chi tiết khác của bài).")
    else:
        n_cau, gioi_han = 9, 5000
        yeu_cau = ("Viết lời đọc cho một mục trong bản tin tổng hợp (khoảng 1 phút, tổng cộng khoảng 140 từ) gồm đúng 9 câu. "
                   "Thứ tự ý: câu 1 sự việc chính; câu 2-6 diễn biến, chi tiết và số liệu quan trọng; câu 7 giải thích bối cảnh hoặc lý do "
                   "NẾU bài nêu; câu 8-9 bước tiếp theo hoặc tác động NẾU bài nêu (bài không nêu thì thêm chi tiết khác của bài).")
    mau = "\n".join(f"{i}. <câu {i}>" for i in range(1, n_cau + 1))
    return (f"{yeu_cau}\n"
            f"Quy tắc:\n"
            f"- Câu 1 bắt đầu bằng \"Theo {chinh['doc']},\" rồi nêu sự việc chính.\n"
            f"- Mỗi câu chỉ một ý, dài 10 đến 22 từ, kết thúc bằng dấu chấm. Tổng cộng khoảng {n_cau * 14} từ.\n"
            f"- Chép đúng số liệu, tên người, tên địa danh như trong bài. Nếu bài không nêu thì không viết.\n"
            f"- Không cảm thán, không bình luận, không nhắc đến 'bài viết' hay 'đoạn văn', không dùng tiếng nước ngoài.\n"
            + (f"- SỬA LỖI lần trước: {ghi_chu_loi}\n" if ghi_chu_loi else "")
            + f"\nBÀI NGUỒN (tiêu đề): {chinh['tieu_de']}\nBÀI NGUỒN (nội dung):\n{van_ban[:gioi_han]}\n\n"
            f"ĐỊNH DẠNG TRẢ LỜI (chỉ in đúng như sau, không thêm gì khác):\n"
            f"TIEU_DE: <tiêu đề nêu rõ sự việc, tối đa 90 ký tự>\n{mau}\n")


def phan_tich(txt: str) -> tuple[str, list[str]]:
    """Văn bản LLM -> (tiêu đề, danh sách câu)."""
    tieu_de, cau = "", []
    for dong in txt.replace("\r", "").split("\n"):
        d = dong.replace("*", "").strip(" #\t")
        if not d:
            continue
        m = re.match(r"^(?:TIEU_DE|TIÊU ĐỀ|Tiêu đề)\s*[:：]\s*(.+)$", d, re.I)
        if m:
            tieu_de = m.group(1).strip().strip('"“”')
            continue
        d = re.sub(r"^(?:[-•*]|\d+[.)])\s*", "", d).strip()
        if d:
            cau.extend(re.split(r"(?<=[.!?…])\s+(?=[A-ZÀ-Ỵ])", d))
    cau = [c.strip() for c in cau if len(c.strip()) > 8]
    return tieu_de, cau


def kiem_hinh_thuc(tieu_de: str, cau: list[str], chinh: dict, kieu: str) -> list[str]:
    """Danh sách lỗi hình thức (rỗng = đạt)."""
    loi = []
    tong = " ".join(cau)
    if not tieu_de or len(tieu_de) > 100 or len(tieu_de) < 15:
        loi.append("tiêu đề thiếu hoặc không dài 15-100 ký tự")
    lo, hi = (6, 11) if kieu == "short" else (7, 12)
    if not lo <= len(cau) <= hi:
        loi.append(f"số câu {len(cau)} ngoài khoảng {lo}-{hi}")
    dau = bo_dau(" ".join(cau[:2]))
    if f"theo {bo_dau(chinh['doc'])}" not in dau:
        loi.append(f"hai câu đầu phải có 'Theo {chinh['doc']}'")
    if _CJK.search(tieu_de + tong):
        loi.append("có chữ Hán/Nhật/Hàn")
    if len(_LATIN_LA.findall(tong)) >= 2:
        loi.append("lẫn tiếng Anh")
    for t in CAM_TU:
        if t in tong.lower():
            loi.append(f"từ cấm '{t}'")
    n_tu = len(tong.split())
    toi_thieu = 110 if kieu == "short" else 100
    if n_tu < toi_thieu:
        loi.append(f"quá ngắn ({n_tu} từ, cần >= {toi_thieu})")
    toi_da = 190 if kieu == "short" else 300
    if n_tu > toi_da:
        loi.append(f"quá dài ({n_tu} từ, tối đa {toi_da})")
    return loi


def viet(cfg: dict, chinh: dict, van_ban: str, kieu: str = "short", nam: int | None = None,
         sinh=None) -> dict:
    """Viết kịch bản đã qua kiểm định. Trả về {"tieu_de","cau","so_lan","loi_cuoi"}; ném KhongViet nếu hỏng quá số lần.

    `sinh(prompt, he_thong) -> str`; mặc định `ollama.sinh` (gọi trong `with ollama.ollama(cfg)`).
    """
    van_ban = lam_sach_bai(van_ban)
    sinh = sinh or (lambda p, h: ollama.sinh(cfg, p, h, toi_da_token=1100))
    so_lan_toi_da = 1 + int(cfg["kich_ban"].get("so_lan_viet_lai", 2))
    ghi_chu, loi_cuoi = "", []
    for lan in range(1, so_lan_toi_da + 1):
        txt = sinh(tao_prompt(chinh, van_ban, kieu, ghi_chu), HE_THONG)
        tieu_de, cau = phan_tich(str(txt))
        loi_ht = kiem_hinh_thuc(tieu_de, cau, chinh, kieu)
        loi_kd = []
        if cau:
            nguon_kd = chinh["tieu_de"] + "\n" + chinh.get("tom_tat", "") + "\n" + van_ban
            loi_kd = kiem_dinh.kiem_tra_du_kien([tieu_de] + cau, nguon_kd, cho_phep(cfg, chinh["doc"], nam))
            # "19C", "QL1A"...: kiem_dinh tách chữ cái đơn thành "tên riêng" -> báo nhầm, bỏ qua
            loi_kd = [x for x in loi_kd if not (x["loai"] == "ten" and len(x["gia_tri"]) < 2)]
        if not loi_ht and not loi_kd:
            return {"tieu_de": tieu_de, "cau": cau, "so_lan": lan, "loi_cuoi": []}
        loi_cuoi = [f"{x}" for x in loi_ht] + [f"{x['loai']}: {x['gia_tri']}" for x in loi_kd]
        log.warning("Kịch bản lần %d không đạt: %s", lan, "; ".join(loi_cuoi)[:300])
        ghi_chu = "; ".join(
            ([f"các giá trị sau KHÔNG có trong bài nguồn, phải bỏ: {kiem_dinh.tom_tat_loi(loi_kd)}"] if loi_kd else [])
            + loi_ht)
    raise KhongViet("; ".join(loi_cuoi))
