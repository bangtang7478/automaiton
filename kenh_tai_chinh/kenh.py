"""Kênh tài chính: kịch bản -> giọng -> hình -> âm -> tự kiểm. Bản này mới có `lam_thu`; viết kịch bản tự động và đăng làm sau khi chốt kiểu hình."""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import soundfile as sf

from kenh_chung import giong_doc, kiem_hinh

from . import am, dung

MAU = Path(__file__).with_name("kich_ban_mau.json")


def tach_cum(wav, tg) -> list[list[tuple[str, float, float]]]:
    """Mốc thật của từng cụm trong câu ("Rent." "Food." "Fun."): tách theo dấu câu rồi khớp với các quãng nghỉ dài nhất trong giọng đọc."""
    x, sr = sf.read(str(wav)); h = int(.01 * sr)
    im = np.array([np.sqrt(np.mean(x[i:i + h] ** 2)) for i in range(0, len(x) - h, h)]) < .012
    nghi, i = [], 0
    while i < len(im):
        j = i
        while j < len(im) and im[j]: j += 1
        if j - i >= 5: nghi.append((i * .01, j * .01))
        i = max(j, i + 1)
    ra = []
    for c in tg:
        cum = re.findall(r"[^.,?!]+[.,?!]*", c["text"]); cum = [q.strip() for q in cum if q.strip()]
        a = min([q[1] for q in nghi if c["start"] - .12 <= q[1] <= c["start"] + .25] or [c["start"] + .04])
        b = max([q[0] for q in nghi if c["end"] - .5 <= q[0] <= c["end"]] or [c["end"] - .15])
        giua = sorted(sorted([q for q in nghi if a + .1 < q[0] and q[1] < b - .05], key=lambda q: q[0] - q[1])[:len(cum) - 1])
        if len(giua) == len(cum) - 1:
            dau = [a] + [q[1] for q in giua]; cuoi = [q[0] for q in giua] + [b]
        else:
            n = np.cumsum([0] + [len(q) for q in cum]) / sum(map(len, cum)); dau = [a + (b - a) * v for v in n[:-1]]; cuoi = [a + (b - a) * v for v in n[1:]]
        ra.append(list(zip(cum, dau, cuoi)))
    return ra


def lam_short(cfg, kb: dict, thu_muc) -> Path:
    d = Path(thu_muc); d.mkdir(parents=True, exist_ok=True); g = cfg["giong"]
    tg = giong_doc.doc(kb["cau"], g["lang"], g["voice"], d / "giong.wav", toc_do=g["toc_do"], khoang_lang=g["khoang_lang_giay"])
    cum = tach_cum(d / "giong.wav", tg)
    canh = dung.KIEU[kb["kieu"]](kb, tg, cum)
    canh.dat_phu_de([q for c in cum for q in c])
    ra = dung.dung(canh, am.tron(d / "giong.wav", canh.su_kien(), canh.tong, d / "am.wav"), d / "short.mp4")
    kq = kiem_hinh.kiem_video(ra)
    if kq["loi"]:
        raise RuntimeError("Tự kiểm không đạt: " + "; ".join(map(str, kq["loi"])))
    (d / "kiem.json").write_text(json.dumps(kq, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return ra


def lam_thu(cfg, thu_muc) -> Path:
    return lam_short(cfg, json.loads(MAU.read_text(encoding="utf-8")), thu_muc)


def san_tin(cfg):
    raise NotImplementedError("Kênh tài chính chưa bật chạy tự động")


dung_nen = san_tin
