"""Giọng đọc: biến kịch bản thành một file audio (m4a) kèm mốc chương."""
from __future__ import annotations

import asyncio
import copy
import hashlib
import logging
import os
import re
import subprocess
import tempfile
import time
import wave
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

TOI_DA_KY_TU = 2500            # độ dài tối đa mỗi khúc gửi TTS (edge / piper)
TOI_DA_VIENEU = 256            # VieNeu tự cắt câu ở 256 ký tự (tham số max_chars của infer)
LAN_CHO_THU_LAI = (2, 4, 8, 16)  # giây chờ giữa các lần thử lại
LANG_GIUA_DOAN = 0.6
LANG_GIUA_CHUONG = 1.5
TAN_SO = 44100


# ---------- tách khúc ----------

def _tach_cau(van_ban: str) -> list[str]:
    cau = re.split(r"(?<=[.!?…。])\s+|\n+", van_ban.strip())
    return [c.strip() for c in cau if c.strip()]


def tach_khuc(van_ban: str, toi_da: int = TOI_DA_KY_TU) -> list[str]:
    """Chia văn bản thành các khúc <= toi_da ký tự, cắt ở ranh giới câu."""
    van_ban = van_ban.strip()
    if not van_ban:
        return []
    if len(van_ban) <= toi_da:
        return [van_ban]
    khuc: list[str] = []
    hien_tai = ""
    for cau in _tach_cau(van_ban):
        # câu quá dài: cắt cứng theo dấu phẩy / khoảng trắng
        while len(cau) > toi_da:
            cat = max(cau.rfind(", ", 0, toi_da), cau.rfind("; ", 0, toi_da))
            if cat < toi_da // 2:
                cat = cau.rfind(" ", 0, toi_da)
            if cat <= 0:
                cat = toi_da
            phan, cau = cau[: cat + 1].strip(), cau[cat + 1:].strip()
            if hien_tai:
                khuc.append(hien_tai)
                hien_tai = ""
            khuc.append(phan)
        if not cau:
            continue
        if hien_tai and len(hien_tai) + 1 + len(cau) > toi_da:
            khuc.append(hien_tai)
            hien_tai = cau
        else:
            hien_tai = f"{hien_tai} {cau}".strip()
    if hien_tai:
        khuc.append(hien_tai)
    return khuc


# ---------- engine ----------

def _tts_edge(van_ban: str, cfg: dict, ra: Path) -> None:
    """Gọi edge-tts, ghi mp3 ra `ra`. (Tách riêng để test monkeypatch.)"""
    import edge_tts

    g = cfg.get("giong", {})
    giong = g.get("voice", "vi-VN-NamMinhNeural")
    rate = g.get("rate", "+0%")
    pitch = g.get("pitch", "+0Hz")

    async def chay():
        await edge_tts.Communicate(van_ban, giong, rate=rate, pitch=pitch).save(str(ra))

    asyncio.run(chay())


_VIENEU: dict = {"tts": None, "hong": False}  # đối tượng Vieneu dùng chung (khởi tạo lười)

DOAN_TRUYEN_MAU = (
    "Đêm ấy, Lâm mở mắt và thấy mình đang nằm trong căn phòng nhỏ của tuổi mười tám. "
    "Mẹ anh vẫn còn sống, tiếng bà quét sân ngoài hiên nghe quen thuộc đến nghẹn lòng. "
    "Anh siết chặt bàn tay và thầm hứa rằng kiếp này, anh sẽ không để ai phải chịu khổ thêm nữa."
)


def _dat_lai_vieneu() -> None:
    _VIENEU["tts"] = None
    _VIENEU["hong"] = False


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


def _lay_vieneu():
    """Khởi tạo lười một đối tượng Vieneu (v3 Turbo, ONNX chạy CPU, 48 kHz)."""
    if _VIENEU["tts"] is None:
        from vieneu import Vieneu

        # mode="v3turbo": backend="onnx" -> chạy CPU không cần torch. Tham số style đã bị
        # bỏ ở v3 (kiểu đọc nằm trong giọng mẫu), nên chọn giọng "phong cách kể chuyện".
        try:
            _VIENEU["tts"] = Vieneu(mode="v3turbo", backend="onnx")
        except Exception as e:  # noqa: BLE001
            if "escapes model directory" not in str(e) or not go_lien_ket():
                raise
            _VIENEU["tts"] = Vieneu(mode="v3turbo", backend="onnx")
    return _VIENEU["tts"]


def _tts_vieneu(van_ban: str, cfg: dict, ra: Path) -> None:
    """Đọc bằng VieNeu-TTS, ghi wav ra `ra`. (Tách riêng để test monkeypatch.)"""
    from .cau_hinh import duong_dan

    g = cfg.get("giong", {})
    tts = _lay_vieneu()
    ref = str(g.get("vieneu_ref_audio", "") or "").strip()
    if ref:
        # clone giọng từ file mẫu; v3 Turbo không cần ref_text
        audio = tts.infer(van_ban, ref_audio=str(duong_dan(cfg, ref)), max_chars=TOI_DA_VIENEU)
    else:
        audio = tts.infer(van_ban, voice=g.get("vieneu_voice", "Ngọc Linh"), max_chars=TOI_DA_VIENEU)
    audio = np.asarray(audio, dtype=np.float32)
    if audio.size == 0:
        raise RuntimeError("VieNeu không trả về âm thanh")
    tts.save(audio, ra)


def _giong_nu_vieneu() -> list[str]:
    """Tên các giọng nữ có sẵn của VieNeu (lấy từ thư viện)."""
    tts = _lay_vieneu()
    ten = []
    for _nhan, ten_giong in tts.list_preset_voices():
        v = tts.get_preset_voice(ten_giong)
        if str(v.get("gender", "")).lower() == "female":
            ten.append(ten_giong)
    return ten


def nghe_thu(cfg: dict) -> list[Path]:
    """Đọc đoạn truyện mẫu bằng mọi giọng nữ của VieNeu (+ 1 bản edge HoaiMy)."""
    from .cau_hinh import duong_dan

    thu_muc = duong_dan(cfg, cfg["chung"]["thu_muc_ra"]) / "nghe_thu"
    thu_muc.mkdir(parents=True, exist_ok=True)
    ket_qua: list[Path] = []
    try:
        ten_list = _giong_nu_vieneu()
    except Exception as e:
        logger.error("Không nạp được VieNeu: %s", e)
        ten_list = []
    for ten in ten_list:
        ra = thu_muc / f"{ten.replace(' ', '_')}.wav"
        c = copy.deepcopy(cfg)
        c.setdefault("giong", {})["vieneu_voice"] = ten
        c["giong"]["vieneu_ref_audio"] = ""
        try:
            _tts_vieneu(DOAN_TRUYEN_MAU, c, ra)
            ket_qua.append(ra)
        except Exception as e:
            logger.error("Giọng %s lỗi: %s", ten, e)
    ra = thu_muc / "edge_HoaiMy.mp3"
    c = copy.deepcopy(cfg)
    c.setdefault("giong", {})["voice"] = "vi-VN-HoaiMyNeural"
    try:
        _tts_edge(DOAN_TRUYEN_MAU, c, ra)
        ket_qua.append(ra)
    except Exception as e:
        logger.error("edge HoaiMy lỗi: %s", e)
    return ket_qua


def _tts_piper(van_ban: str, cfg: dict, ra: Path) -> None:
    model = cfg.get("giong", {}).get("piper_model", "")
    subprocess.run(["piper", "--model", model, "--output_file", str(ra)],
                   input=van_ban.encode("utf-8"), check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _doc_khuc(van_ban: str, cfg: dict, thu_muc_tts: Path, stt: int) -> Path:
    """Đọc 1 khúc, có cache. Trả về đường dẫn file âm thanh (mp3 hoặc wav)."""
    ma = hashlib.sha1((van_ban + str(cfg.get("giong", {}))).encode("utf-8")).hexdigest()[:10]
    mp3 = thu_muc_tts / f"{stt:04d}_{ma}.mp3"
    wav = thu_muc_tts / f"{stt:04d}_{ma}.wav"
    for p in (mp3, wav):
        if p.exists() and p.stat().st_size > 0:
            return p

    engine = cfg.get("giong", {}).get("engine", "edge")
    loi_cuoi: Exception | None = None
    # Một video không bao giờ trộn 2 giọng: đã có khúc edge (mp3) mà chưa có wav thì mọi khúc còn lại dùng edge
    da_dung_edge = engine == "vieneu" and not any(thu_muc_tts.glob("*.wav")) \
        and any(f for f in thu_muc_tts.glob("*.mp3") if ".part" not in f.name)
    if engine == "vieneu":
        for lan in range(3):
            if _VIENEU["hong"] or da_dung_edge:
                break
            try:
                tam = wav.with_suffix(".part.wav")
                _tts_vieneu(van_ban, cfg, tam)
                if not tam.exists() or tam.stat().st_size == 0:
                    raise RuntimeError("VieNeu không ghi ra file")
                tam.replace(wav)
                return wav
            except Exception as e:
                loi_cuoi = e
                if isinstance(e, (ImportError, OSError)):
                    _VIENEU["hong"] = True  # không nạp được model: khỏi thử lại ở các khúc sau
                logger.warning("VieNeu lỗi khúc %d lần %d: %s", stt, lan + 1, e)
        # Không trộn 2 giọng trong một video: nếu đã có khúc đọc bằng VieNeu thì báo lỗi để lần sau làm lại,
        # chỉ chuyển cả video sang edge khi VieNeu hỏng ngay từ đầu.
        if any(thu_muc_tts.glob("*.wav")):
            raise RuntimeError(f"VieNeu lỗi giữa chừng ở khúc {stt}: {loi_cuoi}")
        if da_dung_edge:
            logger.info("Khúc %d: video này đã đọc bằng edge, giữ nguyên giọng dự phòng", stt)
        elif loi_cuoi is not None:  # chỉ báo một lần
            logger.error("VieNeu không dùng được (%s), cả video đọc bằng giọng dự phòng", loi_cuoi)
        # dự phòng: edge với giọng nữ voice_du_phong
        cfg = copy.deepcopy(cfg)
        cfg.setdefault("giong", {})["voice"] = cfg["giong"].get("voice_du_phong", "vi-VN-HoaiMyNeural")
        engine = "edge"
    if engine == "edge":
        for lan in range(len(LAN_CHO_THU_LAI) + 1):
            try:
                tam = mp3.with_suffix(".part.mp3")
                _tts_edge(van_ban, cfg, tam)
                if not tam.exists() or tam.stat().st_size == 0:
                    raise RuntimeError("edge-tts không trả về âm thanh")
                tam.replace(mp3)
                return mp3
            except Exception as e:  # lỗi mạng / dịch vụ
                loi_cuoi = e
                if lan < len(LAN_CHO_THU_LAI):
                    cho = LAN_CHO_THU_LAI[lan]
                    logger.warning("edge-tts lỗi khúc %d (%s), thử lại sau %d s", stt, e, cho)
                    time.sleep(cho)
        logger.error("edge-tts hỏng hẳn ở khúc %d: %s", stt, loi_cuoi)

    if cfg.get("giong", {}).get("piper_model"):
        try:
            logger.info("Dùng piper cho khúc %d", stt)
            _tts_piper(van_ban, cfg, wav)
            return wav
        except Exception as e:
            loi_cuoi = e
            logger.error("piper lỗi: %s", e)
    raise RuntimeError(f"Không tạo được giọng đọc khúc {stt}: {loi_cuoi}")


# ---------- ghép ----------

def _chay(lenh: list[str]) -> None:
    r = subprocess.run(lenh, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{lenh[0]} lỗi: {r.stderr[-800:]}")


def _sang_wav(nguon: Path, dich: Path) -> float:
    """Chuyển về wav 44.1k mono s16, trả về thời lượng chính xác (giây)."""
    _chay(["ffmpeg", "-y", "-v", "error", "-i", str(nguon), "-ar", str(TAN_SO), "-ac", "1",
           "-c:a", "pcm_s16le", str(dich)])
    with wave.open(str(dich), "rb") as w:
        return w.getnframes() / w.getframerate()


def _ghi_lang(duong: Path, giay: float) -> float:
    n = int(round(giay * TAN_SO))
    with wave.open(str(duong), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TAN_SO)
        w.writeframes(b"\x00\x00" * n)
    return n / TAN_SO


def _thoi_luong_file(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(p)], capture_output=True, text=True)
    return float(r.stdout.strip())


def loi_mo_dau_va_ket(kb: dict, cfg) -> dict:
    """Lời giới thiệu kênh ở đầu và lời chào ở cuối video, lấy từ mục [kenh] của cấu hình."""
    k = cfg.get("kenh", {}) if isinstance(cfg, dict) else {}
    ten = (k.get("ten_kenh") or "").strip()
    gia_tri = {"ten_kenh": ten or "truyện audio", "tieu_de": kb.get("tieu_de", "").strip()}
    mo = (k.get("loi_mo_dau") or "").strip()
    ket = (k.get("loi_ket") or "").strip()
    try:
        mo = mo.format(**gia_tri) if mo else ""
        ket = ket.format(**gia_tri) if ket else ""
    except (KeyError, IndexError, ValueError):
        logger.warning("Lời mở đầu/kết trong cấu hình sai mẫu, bỏ qua")
        mo, ket = "", ""
    return {"mo_dau": mo, "ket": ket}


def doc_kich_ban(kb: dict, thu_muc: Path, cfg) -> dict:
    """Đọc toàn bộ kịch bản -> thu_muc/giong.m4a. Trả {audio, thoi_luong, moc_chuong}."""
    thu_muc = Path(thu_muc)
    thu_muc_tts = thu_muc / "tts"
    thu_muc_tts.mkdir(parents=True, exist_ok=True)

    # danh sách đoạn: (văn bản, chỉ số chương bắt đầu hoặc None, lặng sau đoạn)
    doan_list: list[tuple[str, int | None, float]] = []
    loi = loi_mo_dau_va_ket(kb, cfg)
    if loi["mo_dau"]:
        doan_list.append((loi["mo_dau"], None, LANG_GIUA_CHUONG))
    elif kb.get("tieu_de"):
        doan_list.append((kb["tieu_de"], None, LANG_GIUA_CHUONG))
    for i, ch in enumerate(kb.get("chuong", [])):
        cac_doan = [d.strip() for d in ch.get("doan", []) if d.strip()]
        doan_list.append((ch.get("ten", f"Chương {i + 1}"), i, LANG_GIUA_DOAN if cac_doan else LANG_GIUA_CHUONG))
        for j, d in enumerate(cac_doan):
            doan_list.append((d, None, LANG_GIUA_CHUONG if j == len(cac_doan) - 1 else LANG_GIUA_DOAN))
    if not doan_list:
        raise ValueError("Kịch bản rỗng")
    if loi["ket"]:
        doan_list.append((loi["ket"], None, LANG_GIUA_CHUONG))
    # sau đoạn cuối cùng không cần lặng dài
    doan_list[-1] = (doan_list[-1][0], doan_list[-1][1], 0.0)

    engine = cfg.get("giong", {}).get("engine", "edge")
    toi_da = TOI_DA_VIENEU if engine == "vieneu" else TOI_DA_KY_TU
    moc = [0.0] * len(kb.get("chuong", []))
    t = 0.0
    stt = 0
    with tempfile.TemporaryDirectory(prefix="wav_", dir=thu_muc) as tmp:
        tmp = Path(tmp)
        ds_concat: list[Path] = []
        lang_cache: dict[float, Path] = {}
        for van_ban, chuong_idx, lang in doan_list:
            if chuong_idx is not None:
                moc[chuong_idx] = round(t, 3)
            khuc_list = tach_khuc(van_ban, toi_da)
            for k in khuc_list:
                nguon = _doc_khuc(k, cfg, thu_muc_tts, stt)
                wav = tmp / f"{stt:04d}.wav"
                t += _sang_wav(nguon, wav)
                ds_concat.append(wav)
                stt += 1
            if lang > 0:
                if lang not in lang_cache:
                    lang_cache[lang] = tmp / f"lang_{lang}.wav"
                    _ghi_lang(lang_cache[lang], lang)
                ds_concat.append(lang_cache[lang])
                t += int(round(lang * TAN_SO)) / TAN_SO
            logger.info("Đã đọc %d khúc, %.0f s", stt, t)

        ds = tmp / "ds.txt"
        ds.write_text("".join(f"file '{p.as_posix()}'\n" for p in ds_concat), encoding="utf-8")
        audio = thu_muc / "giong.m4a"
        _chay(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(ds),
               "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", str(TAN_SO), "-ac", "1",
               "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(audio)])

    thoi_luong = _thoi_luong_file(audio)
    logger.info("Xong giọng đọc: %.1f s, %d chương", thoi_luong, len(moc))
    return {"audio": audio, "thoi_luong": thoi_luong, "moc_chuong": moc}
