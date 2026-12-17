"""Giọng đọc CPU: tiếng Anh = Kokoro (kokoro-onnx), tiếng Việt = VieNeu (ONNX).

`doc(van_ban_hoac_ds_cau, lang, voice, out_wav)` trả về `[{text, start, end}]` theo từng câu
(giây, tính trên file wav cuối cùng đã chuẩn hoá -16 LUFS, mono 24 kHz).
"""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import tempfile
import unicodedata
from pathlib import Path

import numpy as np
import soundfile as sf

from . import cau_hinh as _ch

log = logging.getLogger("kenh_chung.giong_doc")

OUT_SR = 24000
GIONG_MAC_DINH = {"en": "am_michael", "vi": "Minh Đức"}
GIONG_EN = ["am_michael", "am_adam", "am_echo", "am_eric", "am_fenrir", "am_liam", "am_onyx", "am_puck",
            "bm_daniel", "bm_fable", "bm_george", "bm_lewis"]
KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO_FILES = ("kokoro-v1.0.onnx", "voices-v1.0.bin")

_engine: dict[str, object] = {}


# ---------------------------------------------------------------- văn bản
def bo_dau(s: str) -> str:
    """Bỏ dấu tiếng Việt, về chữ thường (để so tên giọng)."""
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower().strip()


def tach_cau(van_ban: str, toi_da: int = 220) -> list[str]:
    """Tách văn bản thành câu; câu quá dài được cắt ở dấu phẩy/khoảng trắng."""
    van_ban = re.sub(r"\s+", " ", van_ban.replace("\r", "\n").replace("\n", " ")).strip()
    kq: list[str] = []
    for p in re.split(r"(?<=[.!?…])\s+", van_ban):
        p = p.strip()
        while len(p) > toi_da:
            cat = max(p.rfind(", ", 0, toi_da), p.rfind("; ", 0, toi_da))
            if cat < 60:
                cat = p.rfind(" ", 0, toi_da)
            if cat <= 0:
                cat = toi_da
            kq.append(p[:cat + 1].strip())
            p = p[cat + 1:].strip()
        if p:
            kq.append(p)
    return [s for s in kq if re.search(r"\w", s)]


def ap_dung_phat_am(van_ban: str, phat_am: dict | None) -> str:
    """Thay chữ hiển thị bằng chữ đọc (vd "NASA" -> "nah-sah"), khớp nguyên từ, ưu tiên cụm dài."""
    if not phat_am:
        return van_ban
    for k in sorted(phat_am, key=len, reverse=True):
        if not k:
            continue
        van_ban = re.sub(r"(?<!\w)" + re.escape(k) + r"(?!\w)", lambda _m, v=phat_am[k]: v, van_ban)
    return van_ban


# ---------------------------------------------------------------- engine
def _tai_file(url: str, dich: Path) -> None:
    import requests
    log.info("Tải %s", url)
    tam = dich.with_suffix(dich.suffix + ".tmp")
    with requests.get(url, stream=True, timeout=60, allow_redirects=True) as r:
        r.raise_for_status()
        with open(tam, "wb") as f:
            for c in r.iter_content(1 << 20):
                f.write(c)
    os.replace(tam, dich)


def dam_bao_model_kokoro() -> tuple[Path, Path]:
    """Đảm bảo có model Kokoro trong thư mục model; thiếu thì tự tải (github release kokoro-onnx v1.0)."""
    d = _ch.thu_muc_mo_hinh()
    duong = []
    for ten in KOKORO_FILES:
        p = d / ten
        if not p.exists() or p.stat().st_size < 1000:
            _tai_file(KOKORO_URL + ten, p)
        duong.append(p)
    return duong[0], duong[1]


class _EN:
    ten = "kokoro"

    def __init__(self):
        from kokoro_onnx import Kokoro
        m, v = dam_bao_model_kokoro()
        self.k = Kokoro(str(m), str(v))

    def chon(self, ten: str) -> str:
        if ten not in self.k.get_voices():
            raise ValueError(f"Giọng Kokoro '{ten}' không có. Có: {', '.join(GIONG_EN)}")
        return ten

    def noi(self, cau: str, voice: str, toc_do: float) -> np.ndarray:
        lang = "en-gb" if voice.startswith("b") else "en-us"
        a, sr = self.k.create(cau, voice=voice, speed=float(toc_do), lang=lang)
        return _resample(np.asarray(a, dtype=np.float32).reshape(-1), sr)


def go_lien_ket(thu_muc_hub=None) -> int:
    """Thay liên kết mềm trong bộ nhớ đệm Hugging Face của VieNeu bằng liên kết cứng (không tốn thêm ổ đĩa).

    onnxruntime bản mới từ chối file dữ liệu ngoài nằm sau liên kết mềm ("escapes model directory")."""
    import shutil
    if thu_muc_hub is None:
        from huggingface_hub import constants
        thu_muc_hub = constants.HF_HUB_CACHE
    n = 0
    for mau in ("models--*VieNeu*", "models--*MOSS-Audio*"):
        for goc in Path(thu_muc_hub).glob(mau):
            for p in (goc / "snapshots").rglob("*"):
                if p.is_symlink() and p.exists():
                    that, tam = p.resolve(), p.with_name(p.name + ".tam")
                    try:
                        os.link(that, tam)
                    except OSError:
                        shutil.copy2(that, tam)
                    os.replace(tam, p)
                    n += 1
    return n


class _VI:
    ten = "vieneu"

    def __init__(self):
        from vieneu import Vieneu
        try:
            self.t = Vieneu()
        except Exception as e:  # noqa: BLE001
            if "escapes model directory" not in str(e) or not go_lien_ket():
                raise
            log.warning("Đã sửa liên kết trong bộ nhớ đệm model VieNeu, nạp lại")
            self.t = Vieneu()

    def danh_sach(self) -> list[str]:
        return [n for _, n in self.t.list_preset_voices()]

    def chon(self, ten: str) -> str:
        for n in self.danh_sach():
            if bo_dau(n) == bo_dau(ten):
                return n
        raise ValueError(f"Giọng VieNeu '{ten}' không có.")

    def noi(self, cau: str, voice: str, toc_do: float) -> np.ndarray:
        a = np.asarray(self.t.infer(cau, voice=voice), dtype=np.float32).reshape(-1)
        return _resample(a, self.t.sample_rate)  # tốc độ xử lý sau bằng atempo


def _resample(x: np.ndarray, sr: int) -> np.ndarray:
    if sr == OUT_SR:
        return x
    import soxr
    return soxr.resample(x, sr, OUT_SR)


def _lay_engine(lang: str):
    if lang not in _engine:
        _engine[lang] = _EN() if lang == "en" else _VI()
    return _engine[lang]


def liet_ke_giong(lang: str) -> list[str]:
    """Danh sách tên giọng của ngôn ngữ."""
    return list(GIONG_EN) if lang == "en" else _lay_engine("vi").danh_sach()


# ---------------------------------------------------------------- ffmpeg
def _chay_ffmpeg(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["ffmpeg", "-y", "-hide_banner", "-nostats", *args], capture_output=True, text=True)


def chuan_hoa_lufs(vao: str | Path, ra: str | Path, muc: float = -16.0, toc_do_sau: float = 1.0) -> None:
    """Chuẩn hoá âm lượng 2 lượt (loudnorm) về `muc` LUFS; `toc_do_sau` != 1 thì đổi tốc độ giữ cao độ (atempo)."""
    tien = f"atempo={toc_do_sau:.4f}," if abs(toc_do_sau - 1.0) > 1e-3 else ""
    f = f"loudnorm=I={muc}:TP=-1.5:LRA=11"
    r = _chay_ffmpeg("-i", str(vao), "-af", tien + f + ":print_format=json", "-f", "null", "-")
    m = re.search(r"\{[^{}]*input_i[^{}]*\}", r.stderr, re.S)
    af = tien + f
    if m:
        d = json.loads(m.group(0))
        if d["input_i"] not in ("-inf", "inf"):
            af = (f"{tien}{f}:measured_I={d['input_i']}:measured_TP={d['input_tp']}:measured_LRA={d['input_lra']}"
                  f":measured_thresh={d['input_thresh']}:offset={d['target_offset']}:linear=true")
    r = _chay_ffmpeg("-loglevel", "error", "-i", str(vao), "-af", af, "-ar", str(OUT_SR), "-ac", "1",
                     "-c:a", "pcm_s16le", str(ra))
    if r.returncode != 0:
        raise RuntimeError("ffmpeg loudnorm lỗi: " + r.stderr[-500:])


# ---------------------------------------------------------------- hàm chính
def doc(van_ban: str | list[str], lang: str, voice: str | None, out_wav: str | Path, *,
        toc_do: float = 1.0, khoang_lang: float = 0.25, phat_am: dict | None = None,
        muc_lufs: float = -16.0) -> list[dict]:
    """Đọc văn bản thành file wav mono 24 kHz chuẩn hoá -16 LUFS.

    - `van_ban`: chuỗi (tự tách câu) hoặc danh sách câu (mỗi phần tử = đúng 1 mục thời gian trả về,
      nên khớp 1-1 với danh sách `cau` của các cảnh dựng video).
    - `lang`: "en" (Kokoro, mặc định am_michael) | "vi" (VieNeu, mặc định "Minh Đức").
    - `toc_do`: 1.0 = bình thường (Kokoro dùng speed gốc, VieNeu dùng atempo).
    - `khoang_lang`: giây lặng giữa các câu.
    - `phat_am`: bảng {chữ hiển thị: chữ đọc}; `text` trả về vẫn là chữ hiển thị.
    Trả về `[{"text","start","end"}]` (giây) và ghi thêm `<out_wav>.json`.
    """
    if lang not in ("en", "vi"):
        raise ValueError("lang phải là 'en' hoặc 'vi'")
    cau = tach_cau(van_ban) if isinstance(van_ban, str) else [re.sub(r"\s+", " ", c).strip() for c in van_ban]
    cau = [c for c in cau if c]
    if not cau:
        raise ValueError("Văn bản rỗng")
    eng = _lay_engine(lang)
    voice = eng.chon(voice or GIONG_MAC_DINH[lang])
    gap = np.zeros(int(khoang_lang * OUT_SR), np.float32)
    kokoro = lang == "en"
    toc_engine = toc_do if kokoro else 1.0
    manh, meta, pos = [], [], 0
    for i, c in enumerate(cau):
        doc_c = ap_dung_phat_am(c, phat_am)
        phan = tach_cau(doc_c) or [doc_c]
        au = np.concatenate([eng.noi(p, voice, toc_engine) for p in phan]) if len(phan) > 1 \
            else eng.noi(phan[0], voice, toc_engine)
        meta.append({"text": c, "start": pos, "end": pos + len(au)})
        manh.append(au)
        pos += len(au)
        if i < len(cau) - 1:
            manh.append(gap)
            pos += len(gap)
    audio = np.concatenate(manh)
    he_so = 1.0 if kokoro else float(toc_do)
    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        tho = os.path.join(td, "tho.wav")
        sf.write(tho, audio, OUT_SR, subtype="PCM_16")
        chuan_hoa_lufs(tho, out_wav, muc_lufs, he_so)
    kq = [{"text": m["text"], "start": round(m["start"] / OUT_SR / he_so, 3),
           "end": round(m["end"] / OUT_SR / he_so, 3)} for m in meta]
    # Kokoro với speed != 1 đã tính vào độ dài mẫu, nên start/end ở trên là đúng; VieNeu chia thêm atempo.
    tong = sf.info(str(out_wav)).duration
    kq[-1]["end"] = round(min(kq[-1]["end"], tong), 3)
    with open(str(out_wav) + ".json", "w", encoding="utf-8") as f:
        json.dump({"voice": voice, "lang": lang, "duration": round(tong, 3), "sentences": kq}, f,
                  ensure_ascii=False, indent=1)
    return kq


def doc_theo_cau_hinh(cfg: dict, van_ban: str | list[str], out_wav: str | Path) -> list[dict]:
    """Như `doc` nhưng lấy lang/voice/tốc độ/phát âm từ cfg["giong"]."""
    g = cfg["giong"]
    return doc(van_ban, g.get("lang") or cfg["kenh"]["ngon_ngu"], g.get("voice") or None, out_wav,
               toc_do=g.get("toc_do", 1.0), khoang_lang=g.get("khoang_lang_giay", 0.25),
               phat_am=g.get("phat_am") or None)
