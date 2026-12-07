"""Viết truyện trùng sinh / sống lại dài ~60 phút đọc bằng Ollama chạy trên máy.

Quy trình: chọn kiểu truyện ít dùng gần đây -> lập dàn ý (JSON) không trùng ý cũ -> viết từng chương
(có tóm tắt chương trước để giữ mạch) -> làm sạch -> lưu kich_ban.json + ghi lịch sử chống trùng.
Mỗi chương lưu cache riêng nên chạy lại sẽ viết tiếp từ chương dở.
"""
from __future__ import annotations

import difflib
import json
import logging
import random
import re
import time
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
        if _giong_nhau(dan_y.get("y_tuong", ""), cu.get("y_tuong", "")) > nguong:
            return cu["tieu_de"]
    return None


def _chon_the_loai(cfg: dict, lich_su: list[dict]) -> str:
    ds = cfg["kich_ban"]["the_loai"]
    gan_day = [m.get("the_loai") for m in lich_su[-len(ds):]]
    it_dung = [t for t in ds if t not in gan_day] or ds
    return random.choice(it_dung)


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


# ---------------------------------------------------------------- dàn ý

def _lap_dan_y(cfg: dict, url: str, the_loai: str, lich_su: list[dict]) -> dict:
    kb = cfg["kich_ban"]
    n = kb["so_chuong"]
    cu = "\n".join(f"- {m['tieu_de']}: {m.get('y_tuong', '')}" for m in lich_su[-40:]) or "(chưa có)"
    he_thong = "Bạn là biên kịch truyện audio tiếng Việt chuyên thể loại trùng sinh, sống lại, làm lại cuộc đời."
    cau_hoi = f"""Hãy nghĩ một truyện trùng sinh/sống lại MỚI, kiểu: {the_loai}.

Các truyện kênh đã làm (KHÔNG được trùng ý tưởng, tên nhân vật chính hay tình tiết chính):
{cu}

Yêu cầu truyện:
- Mở đầu bằng khoảnh khắc nhân vật chết hoặc tuyệt vọng ở kiếp trước rồi tỉnh dậy ở quá khứ (nêu rõ năm, tuổi).
- Nhân vật biết trước tương lai nên từng bước sửa sai, có xung đột với kẻ xấu, có tình thân, có những màn "vả mặt" hả dạ.
- Đúng {n} chương, mỗi chương một bước ngoặt, chương cuối kết thúc trọn vẹn, ấm áp, có bài học.
- Tiêu đề kiểu YouTube, gây tò mò, nêu đúng chuyện chính, bắt đầu bằng "Trùng Sinh" hoặc "Sống Lại", tối đa 90 ký tự, viết hoa chữ cái đầu mỗi từ.

{_luat(cfg)}

Trả về JSON đúng dạng:
{{"tieu_de": "...", "y_tuong": "một câu tóm ý tưởng chính", "gioi_thieu": "2-3 câu giới thiệu hấp dẫn cho phần mô tả video",
 "boi_canh": "thời gian, nơi chốn", "nhan_vat": [{{"ten": "...", "vai": "...", "tinh_cach": "..."}}],
 "thumbnail_chu": "3-6 chữ IN HOA gây tò mò cho ảnh bìa, vd SỐNG LẠI TUỔI 18",
 "thumbnail_phu": "dòng phụ tối đa 7 chữ IN HOA, vd QUYẾT KHÔNG ĐỂ MẸ KHÓC",
 "anh_nhan_vat": "English prompt, 1-2 sentences: the main character (gender, age, era clothing) in the most emotional moment of the story, facial expression, setting",
 "chuong": [{{"ten": "tên chương ngắn, không đánh số", "tom_tat": "3-4 câu: chuyện gì xảy ra, kết chương thế nào"}}]}}
Mảng "chuong" phải có đúng {n} phần tử."""
    for lan in range(4):
        tra = _hoi(cfg, url, he_thong, cau_hoi, json_mode=True, so_token=3000)
        try:
            dy = json.loads(tra)
        except json.JSONDecodeError:
            log.warning("Dàn ý không phải JSON hợp lệ, viết lại")
            continue
        ch = dy.get("chuong") or []
        if not dy.get("tieu_de") or len(ch) < max(2, n - 2) or CJK.search(json.dumps(dy, ensure_ascii=False)):
            log.warning("Dàn ý thiếu/sai (%d chương), viết lại", len(ch))
            continue
        dy["chuong"] = ch[:n]
        dy["tieu_de"] = re.sub(r"\s+", " ", dy["tieu_de"]).strip(' "')[:95]
        trung = _bi_trung(dy, lich_su)
        if trung:
            log.warning("Ý tưởng trùng với truyện cũ «%s», nghĩ lại", trung)
            cau_hoi += f"\n\nLưu ý: ý tưởng «{dy['tieu_de']}» bị trùng truyện cũ, hãy nghĩ hướng khác hẳn."
            continue
        dy["the_loai"] = the_loai
        return dy
    raise RuntimeError("Không lập được dàn ý hợp lệ sau 4 lần")


# ---------------------------------------------------------------- viết chương

def _viet_chuong(cfg: dict, url: str, dy: dict, i: int, tom_tat_truoc: str, duoi_truoc: str) -> list[str]:
    so_tu = cfg["kich_ban"]["so_tu_moi_chuong"]
    tong = len(dy["chuong"])
    ch = dy["chuong"][i]
    nv = "; ".join(f"{x.get('ten')} ({x.get('vai')}, {x.get('tinh_cach')})" for x in dy.get("nhan_vat", []))
    vi_tri = ("chương MỞ ĐẦU: kể cái chết/nỗi đau kiếp trước thật cuốn hút rồi tỉnh lại ở quá khứ" if i == 0 else
              "chương KẾT: giải quyết mọi xung đột, kết ấm áp, câu cuối đọng lại" if i == tong - 1 else
              "chương giữa: đẩy xung đột lên, kết chương bằng một chi tiết khiến người nghe muốn nghe tiếp")
    he_thong = ("Bạn là nhà văn Việt Nam viết truyện audio trùng sinh rất cuốn, giàu cảm xúc, chi tiết đời thường chân thật.\n"
                + _luat(cfg))
    cau_hoi = f"""Truyện: «{dy['tieu_de']}»
Bối cảnh: {dy.get('boi_canh', '')}
Nhân vật: {nv}
Diễn biến cả truyện: {' | '.join(f"{k + 1}. {c.get('tom_tat', '')}" for k, c in enumerate(dy['chuong']))}

Đã xảy ra trước đó: {tom_tat_truoc or 'chưa có, đây là chương đầu'}
Đoạn cuối của chương trước (viết nối tiếp tự nhiên, không lặp lại): {duoi_truoc or '(không có)'}

Bây giờ viết chương {i + 1}/{tong} — "{ch.get('ten', '')}": {ch.get('tom_tat', '')}
Đây là {vi_tri}.
Độ dài khoảng {so_tu} chữ, chia nhiều đoạn văn, có miêu tả cảnh, nội tâm và hội thoại. Chỉ viết nội dung chương, không viết tiêu đề, không tóm tắt cuối chương."""
    doan = _lam_sach(_hoi(cfg, url, he_thong, cau_hoi, so_token=int(so_tu * 3.2)))
    if _dem_tu(doan) < so_tu * 0.6:
        log.info("Chương %d hơi ngắn (%d chữ), viết thêm", i + 1, _dem_tu(doan))
        tiep = _hoi(cfg, url, he_thong, cau_hoi + "\n\nPhần đã viết:\n" + "\n".join(doan[-6:])
                    + "\n\nHãy viết TIẾP phần còn lại của chương này (khoảng "
                    + str(so_tu - _dem_tu(doan)) + " chữ), không lặp lại phần đã viết.",
                    so_token=int(so_tu * 2.5))
        doan += _lam_sach(tiep)
    return doan


def _tom_tat(cfg: dict, url: str, tom_tat_cu: str, doan: list[str]) -> str:
    van = "\n".join(doan)[-6000:]
    tra = _hoi(cfg, url, "Bạn tóm tắt truyện ngắn gọn bằng tiếng Việt.",
               f"Tóm tắt cũ: {tom_tat_cu or '(chưa có)'}\n\nChương mới:\n{van}\n\n"
               "Viết lại bản tóm tắt TOÀN BỘ diễn biến đến hết chương mới trong tối đa 150 chữ, "
               "nêu tên nhân vật và chuyện đã xảy ra, không bình luận.", so_token=500)
    return " ".join(_lam_sach(tra))[:1200]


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
        dy = json.loads(f_dy.read_text("utf-8"))
    else:
        the_loai = _chon_the_loai(cfg, lich_su)
        log.info("Lập dàn ý, kiểu truyện: %s", the_loai)
        dy = _lap_dan_y(cfg, url, the_loai, lich_su)
        f_dy.write_text(json.dumps(dy, ensure_ascii=False, indent=1), "utf-8")
    log.info("Truyện: %s (%d chương)", dy["tieu_de"], len(dy["chuong"]))

    chuong_ra = []
    tom_tat = ""
    duoi = ""
    for i, ch in enumerate(dy["chuong"]):
        f_ch = thu_muc / f"chuong_{i + 1:02d}.json"
        if f_ch.exists():
            luu = json.loads(f_ch.read_text("utf-8"))
        else:
            t0 = time.time()
            doan = _viet_chuong(cfg, url, dy, i, tom_tat, duoi)
            tt = _tom_tat(cfg, url, tom_tat, doan) if i < len(dy["chuong"]) - 1 else tom_tat
            luu = {"doan": doan, "tom_tat_den_day": tt}
            f_ch.write_text(json.dumps(luu, ensure_ascii=False, indent=1), "utf-8")
            log.info("Xong chương %d/%d: %d chữ, %.0f giây", i + 1, len(dy["chuong"]),
                     _dem_tu(doan), time.time() - t0)
        tom_tat = luu["tom_tat_den_day"]
        duoi = " ".join(luu["doan"])[-500:]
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
                       "the_loai": dy.get("the_loai", ""), "ngay": datetime.now().isoformat(timespec="minutes")})
    muc_tieu = int(cfg["kich_ban"]["so_chuong"]) * int(cfg["kich_ban"]["so_tu_moi_chuong"])
    if kb["so_chu"] < 0.75 * muc_tieu:
        log.warning("Truyện ngắn hơn dự kiến: chỉ %d chữ (mục tiêu %d, ngưỡng cảnh báo %d), video sẽ ngắn hơn 60 phút",
                    kb["so_chu"], muc_tieu, int(0.75 * muc_tieu))
    log.info("Kịch bản xong: %d chữ (~%.0f phút đọc)", kb["so_chu"], kb["so_chu"] / 160)
    return kb
