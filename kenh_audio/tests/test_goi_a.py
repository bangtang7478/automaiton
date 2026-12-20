"""Test offline cho gói A: giong_doc, anh_phong_canh, dung_video, thumbnail."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from PIL import Image

GOC = Path(__file__).resolve().parents[2]
if str(GOC) not in sys.path:
    sys.path.insert(0, str(GOC))

from kenh_audio import anh_phong_canh, dung_video, giong_doc, thumbnail  # noqa: E402
from kenh_audio import cau_hinh  # noqa: E402

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="cần ffmpeg")


def _probe(p: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(p)],
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


@pytest.fixture
def cfg(tmp_path):
    c = cau_hinh.doc()
    c["_goc"] = str(tmp_path)  # mọi đường dẫn tương đối nằm trong thư mục tạm
    c["chung"]["thu_muc_du_lieu"] = "du_lieu"
    c["anh"]["tu_lam_moi_kho"] = False  # ảnh giả trong test không có metadata
    c["giong"]["engine"] = "edge"  # test cũ dùng edge giả; test VieNeu ở test_vieneu.py
    c["kenh"] = {"loi_mo_dau": "", "loi_ket": ""}  # test cũ đo mốc chương không có lời giới thiệu
    return c


def _anh_gia(duong: Path, i: int, kich_thuoc=(2400, 1500)) -> Path:
    w, h = kich_thuoc
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(0, h, 4):
        for x in range(0, w, 4):
            c = ((x * 255 // w + i * 50) % 256, y * 255 // h, (i * 60 + 80) % 256)
            for dy in range(4):
                for dx in range(4):
                    if x + dx < w and y + dy < h:
                        px[x + dx, y + dy] = c
    duong.parent.mkdir(parents=True, exist_ok=True)
    im.save(duong, "JPEG", quality=85)
    return duong


# ---------- anh_phong_canh ----------

def test_chuan_hoa_va_lay_anh(cfg, tmp_path, monkeypatch):
    kho = tmp_path / "du_lieu" / "kho_anh"
    for i in range(5):
        goc = _anh_gia(tmp_path / "goc" / f"{i}.jpg", i)
        anh_phong_canh.chuan_hoa_anh(goc, kho / f"{i}.jpg")
        with Image.open(kho / f"{i}.jpg") as im:
            assert im.size == (1920, 1080)

    def cam_mang(*a, **k):
        raise AssertionError("Không được gọi mạng khi kho đủ ảnh")
    monkeypatch.setattr("requests.Session.get", cam_mang)

    ds = anh_phong_canh.lay_anh(cfg, 3)
    assert len(ds) == 3 and len(set(ds)) == 3
    dem = json.loads((kho / "dung.json").read_text())
    assert sum(dem.values()) == 3
    # lần 2: ưu tiên 2 ảnh chưa dùng
    ds2 = anh_phong_canh.lay_anh(cfg, 3)
    assert len(set(ds2)) == 3
    chua_dung = {p.name for p in kho.glob("*.jpg")} - {p.name for p in ds}
    assert chua_dung <= {p.name for p in ds2}


def test_loc_ten_loai():
    assert anh_phong_canh.TEN_LOAI.search("File:World map.jpg")
    assert not anh_phong_canh.TEN_LOAI.search("File:Alps sunrise.jpg")


# ---------- giong_doc ----------

def test_tach_khuc():
    cau = "Đây là một câu khá dài để thử nghiệm việc tách khúc. " * 200
    khuc = giong_doc.tach_khuc(cau)
    assert len(khuc) > 1
    assert all(len(k) <= 2500 for k in khuc)
    assert all(k.endswith(".") for k in khuc)  # cắt đúng ranh giới câu
    assert giong_doc.tach_khuc("Ngắn.") == ["Ngắn."]
    # câu đơn dài hơn giới hạn vẫn bị cắt
    assert all(len(k) <= 2500 for k in giong_doc.tach_khuc("từ " * 3000))


def test_doc_kich_ban(cfg, tmp_path, monkeypatch):
    def tts_gia(van_ban, cfg_, ra):  # 0.05 s mỗi ký tự, tối thiểu 0.5 s
        giay = max(0.5, len(van_ban) * 0.05)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency=300:duration={giay}",
                        "-ar", "24000", "-ac", "1", "-b:a", "48k", str(ra)], check=True)
    monkeypatch.setattr(giong_doc, "_tts_edge", tts_gia)

    kb = {"tieu_de": "Trùng sinh", "chuong": [
        {"ten": "Chương 1: Mở đầu", "doan": ["Đoạn một của chương một.", "Đoạn hai, dài hơn một chút nữa."]},
        {"ten": "Chương 2: Tiếp", "doan": ["Chỉ có một đoạn " + "x" * 100 + "."]},
        {"ten": "Chương 3: Kết", "doan": ["Cuối cùng.", "Hết rồi."]},
    ]}
    out = tmp_path / "ra"
    kq = giong_doc.doc_kich_ban(kb, out, cfg)
    assert kq["audio"] == out / "giong.m4a" and kq["audio"].exists()
    moc = kq["moc_chuong"]
    assert len(moc) == 3 and moc[0] > 0
    assert moc == sorted(moc) and len(set(moc)) == 3
    # tiêu đề 10 ký tự = 0.5 s + 1.5 s lặng -> chương 1 bắt đầu ~2.0 s
    assert moc[0] == pytest.approx(2.0, abs=0.01)
    ff = float(_probe(kq["audio"])["format"]["duration"])
    assert kq["thoi_luong"] == pytest.approx(ff, abs=0.05)
    a = [s for s in _probe(kq["audio"])["streams"] if s["codec_type"] == "audio"][0]
    assert a["codec_name"] == "aac" and a["sample_rate"] == "44100" and a["channels"] == 1
    # chạy lại: dùng cache, không gọi TTS nữa
    monkeypatch.setattr(giong_doc, "_tts_edge", lambda *a, **k: (_ for _ in ()).throw(AssertionError("cache")))
    kq2 = giong_doc.doc_kich_ban(kb, out, cfg)
    assert kq2["moc_chuong"] == moc


def test_edge_loi_thu_lai(cfg, tmp_path, monkeypatch):
    monkeypatch.setattr(giong_doc, "LAN_CHO_THU_LAI", (0, 0, 0, 0))
    goi = {"n": 0}

    def tts(van_ban, cfg_, ra):
        goi["n"] += 1
        if goi["n"] < 3:
            raise ConnectionError("mạng")
        ra.write_bytes(b"x")
    monkeypatch.setattr(giong_doc, "_tts_edge", tts)
    d = tmp_path / "tts"
    d.mkdir()
    assert giong_doc._doc_khuc("xin chào", cfg, d, 0).exists() and goi["n"] == 3

    monkeypatch.setattr(giong_doc, "_tts_edge", lambda *a: (_ for _ in ()).throw(ConnectionError("x")))
    with pytest.raises(RuntimeError):
        giong_doc._doc_khuc("khác", cfg, d, 1)


# ---------- dung_video ----------

def test_dung_video(cfg, tmp_path, caplog):
    kho = tmp_path / "du_lieu" / "kho_anh"
    anh = []
    for i in range(5):
        anh_phong_canh.chuan_hoa_anh(_anh_gia(tmp_path / "goc" / f"{i}.jpg", i), kho / f"{i}.jpg")
        anh.append(kho / f"{i}.jpg")
    audio = tmp_path / "giong.m4a"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=150",
                    "-c:a", "aac", "-b:a", "64k", "-ar", "44100", "-ac", "1", str(audio)], check=True)
    cfg["anh"]["giay_moi_anh"] = 12
    ra = tmp_path / "dau_ra" / "v.mp4"

    t0 = time.time()
    dung_video.dung_video(audio, anh, ra, cfg, 150.0)
    lan1 = time.time() - t0
    info = _probe(ra)
    loai = {s["codec_type"]: s for s in info["streams"]}
    assert "video" in loai and "audio" in loai
    assert (loai["video"]["width"], loai["video"]["height"]) == (1920, 1080)
    assert loai["video"]["codec_name"] == "h264"
    assert float(info["format"]["duration"]) == pytest.approx(150.0, abs=1.5)
    print(f"\n[dung_video] lần 1 (encode 5 clip): {lan1:.1f} s")

    # lần 2: clip đã cache -> chỉ concat copy, rất nhanh
    ra2 = tmp_path / "dau_ra" / "v2.mp4"
    t0 = time.time()
    dung_video.dung_video(audio, anh, ra2, cfg, 150.0)
    lan2 = time.time() - t0
    print(f"[dung_video] lần 2 (cache): {lan2:.1f} s")
    assert lan2 < lan1
    assert float(_probe(ra2)["format"]["duration"]) == pytest.approx(150.0, abs=1.5)
    assert len(list((tmp_path / "du_lieu" / "clip_cache").glob("*_than.mp4"))) == 5
    # nối ảnh bằng hoà hình, không còn chớp đen giữa các ảnh
    e = subprocess.run(["ffmpeg", "-v", "info", "-i", str(ra), "-vf", "blackdetect=d=0.05:pix_th=0.08", "-an", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    assert "black_start" not in e


def test_mo_dau_co_ten_truyen(cfg, tmp_path):
    import cv2
    anh = [anh_phong_canh.chuan_hoa_anh(_anh_gia(tmp_path / "goc" / f"{i}.jpg", i), tmp_path / f"{i}.jpg") for i in range(2)]
    audio = tmp_path / "g.m4a"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=14", "-c:a", "aac", str(audio)], check=True)
    cfg["anh"]["giay_moi_anh"] = 6
    ds = {}
    for ten, td in (("co", "Sống lại năm mười tám tuổi"), ("khong", None)):
        ra = dung_video.dung_video(audio, anh, tmp_path / f"{ten}.mp4", cfg, 14.0, td)
        cap = cv2.VideoCapture(str(ra))
        cap.set(cv2.CAP_PROP_POS_MSEC, 3000)
        ds[ten] = cap.read()[1]
        assert float(_probe(ra)["format"]["duration"]) == pytest.approx(14.0, abs=1.0)
    chu = lambda f: int((f[560:960, 100:1500].min(axis=2) > 235).sum())
    assert chu(ds["co"]) > chu(ds["khong"]) + 5000


def test_xep_clip_khong_trung_lien_nhau():
    for so_anh in (2, 3, 5, 9):
        for _ in range(50):
            tt = dung_video._xep_clip(so_anh, 40)
            assert len(tt) == 40
            assert all(a != b for a, b in zip(tt, tt[1:]))


# ---------- thumbnail ----------

def test_thumbnail(cfg, tmp_path):
    anh = _anh_gia(tmp_path / "nen.jpg", 2, (1920, 1080))
    cfg["thumbnail"]["font"] = "kenh_audio/fonts/KhongCo.ttf"  # chưa có -> dùng DejaVuSans-Bold
    ra = tmp_path / "tb" / "thumb.jpg"
    tieu_de = "Trùng Sinh Về Năm 18 Tuổi, Tôi Quyết Không Để Mẹ Phải Khóc Thêm Lần Nào"
    thumbnail.tao_thumbnail(anh, tieu_de, ra, cfg)
    with Image.open(ra) as im:
        assert im.size == (1280, 720) and im.format == "JPEG"
    assert ra.stat().st_size < 2 * 1024 * 1024


def test_loi_mo_dau_va_ket():
    c = cau_hinh.doc()
    c["kenh"]["ten_kenh"] = "Truyện Đêm"
    loi = giong_doc.loi_mo_dau_va_ket({"tieu_de": "Sống Lại"}, c)
    assert "kênh Truyện Đêm" in loi["mo_dau"] and "Sống Lại" in loi["mo_dau"]
    assert "Truyện Đêm" in loi["ket"]
