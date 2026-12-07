"""Test engine VieNeu bằng đối tượng Vieneu giả (không tải model)."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

GOC = Path(__file__).resolve().parents[2]
if str(GOC) not in sys.path:
    sys.path.insert(0, str(GOC))

from kenh_audio import cau_hinh, giong_doc  # noqa: E402


class VieneuGia:
    sample_rate = 48000

    def __init__(self):
        self.goi = []
        self._v = {"Ngọc Linh": "female", "Ngọc Huyền": "female", "Trúc Ly": "female", "Hải Đăng": "male"}

    def list_preset_voices(self):
        return [(f"⭐ {n}", n) for n in self._v]

    def get_preset_voice(self, n):
        return {"gender": self._v[n]}

    def infer(self, text, **kw):
        self.goi.append((text, kw))
        return np.zeros(4800, dtype=np.float32)

    def save(self, audio, ra):
        import wave
        with wave.open(str(ra), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(self.sample_rate)
            w.writeframes((audio * 32767).astype("<i2").tobytes())


@pytest.fixture
def cfg(tmp_path):
    c = cau_hinh.doc()
    c["_goc"] = str(tmp_path)
    return c


@pytest.fixture
def gia(monkeypatch):
    giong_doc._dat_lai_vieneu()
    g = VieneuGia()
    monkeypatch.setattr(giong_doc, "_lay_vieneu", lambda: g)
    yield g
    giong_doc._dat_lai_vieneu()


def test_mac_dinh_la_vieneu_nu(cfg):
    assert cfg["giong"]["engine"] == "vieneu"
    assert cfg["giong"]["vieneu_voice"] == "Ngọc Huyền"
    assert cfg["giong"]["voice_du_phong"] == "vi-VN-HoaiMyNeural"


def test_tach_khuc_vieneu():
    khuc = giong_doc.tach_khuc("Một câu khá dài để thử. " * 100, giong_doc.TOI_DA_VIENEU)
    assert len(khuc) > 1 and all(len(k) <= giong_doc.TOI_DA_VIENEU for k in khuc)


def test_goi_dung_voice_va_ref(cfg, gia, tmp_path):
    giong_doc._tts_vieneu("Xin chào.", cfg, tmp_path / "a.wav")
    assert (tmp_path / "a.wav").stat().st_size > 0
    text, kw = gia.goi[-1]
    assert kw["voice"] == "Ngọc Huyền" and "ref_audio" not in kw
    assert kw["max_chars"] == giong_doc.TOI_DA_VIENEU

    cfg["giong"]["vieneu_ref_audio"] = "du_lieu/giong_mau.wav"
    giong_doc._tts_vieneu("Xin chào.", cfg, tmp_path / "b.wav")
    _, kw = gia.goi[-1]
    assert kw["ref_audio"] == str(tmp_path / "du_lieu" / "giong_mau.wav") and "voice" not in kw


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="cần ffmpeg")
def test_khuc_doc_vieneu_va_fallback(cfg, gia, tmp_path, monkeypatch):
    d = tmp_path / "tts"
    d.mkdir()
    p = giong_doc._doc_khuc("Xin chào.", cfg, d, 0)
    assert p.suffix == ".wav" and p.exists()

    # vieneu lỗi hẳn -> edge với voice_du_phong
    def loi(*a, **k):
        raise RuntimeError("hỏng")
    monkeypatch.setattr(giong_doc, "_tts_vieneu", loi)
    dung = {}

    def edge_gia(van_ban, c, ra):
        dung["voice"] = c["giong"]["voice"]
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=duration=0.5", str(ra)], check=True)
    monkeypatch.setattr(giong_doc, "_tts_edge", edge_gia)
    cfg["giong"]["voice_du_phong"] = "vi-VN-HoaiMyNeural"
    cfg["giong"]["voice"] = "vi-VN-NamMinhNeural"
    # đã có khúc VieNeu trong video -> không trộn giọng, báo lỗi để lần sau làm lại
    with pytest.raises(RuntimeError):
        giong_doc._doc_khuc("Câu khác.", cfg, d, 1)
    # VieNeu hỏng ngay từ đầu (thư mục mới) -> cả video dùng edge giọng nữ dự phòng
    d2 = tmp_path / "tts2"
    d2.mkdir()
    p = giong_doc._doc_khuc("Câu khác.", cfg, d2, 0)
    assert p.suffix == ".mp3" and dung["voice"] == "vi-VN-HoaiMyNeural"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="cần ffmpeg")
def test_nghe_thu(cfg, gia, monkeypatch):
    monkeypatch.setattr(giong_doc, "_tts_edge",
                        lambda t, c, ra: Path(ra).write_bytes(b"mp3"))
    files = giong_doc.nghe_thu(cfg)
    ten = sorted(f.name for f in files)
    assert ten == sorted(["edge_HoaiMy.mp3", "Ngọc_Linh.wav", "Ngọc_Huyền.wav", "Trúc_Ly.wav"])
    assert all(f.exists() for f in files)
    assert [kw["voice"] for _, kw in gia.goi] == ["Ngọc Linh", "Ngọc Huyền", "Trúc Ly"]  # không có giọng nam
