import json
import subprocess

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from kenh_chung import dung_video as dv
from kenh_chung import giong_doc


def tao_anh(duong, w, h, mau):
    im = Image.new("RGB", (w, h), mau)
    d = ImageDraw.Draw(im)
    for i in range(0, w, 120):
        d.line((i, 0, i, h), fill=(255, 255, 255), width=4)
    d.ellipse((w // 3, h // 3, 2 * w // 3, 2 * h // 3), fill=(250, 220, 50))
    im.save(duong)
    return str(duong)


def tao_clip(duong, w, h, giay=2, fps=24):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s={w}x{h}:r={fps}:d={giay}",
                    "-pix_fmt", "yuv420p", str(duong)], check=True)
    return str(duong)


def thong_tin(mp4):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(mp4)], capture_output=True, text=True)
    s = json.loads(r.stdout)["streams"]
    v = next(x for x in s if x["codec_type"] == "video")
    a = next(x for x in s if x["codec_type"] == "audio")
    return v, a, float(v["duration"])


def khung(mp4, t, ra):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(t), "-i", str(mp4), "-frames:v", "1", str(ra)], check=True)
    return np.asarray(Image.open(ra).convert("RGB")).astype(int)


@pytest.fixture
def media(tmp_path):
    return {
        "a": tao_anh(tmp_path / "a.jpg", 1600, 900, (40, 90, 160)),
        "b": tao_anh(tmp_path / "b.jpg", 900, 1400, (160, 60, 60)),
        "c": tao_anh(tmp_path / "c.png", 1000, 1000, (60, 140, 80)),
        "clip": tao_clip(tmp_path / "clip.mp4", 1280, 720),
        "clip_doc": tao_clip(tmp_path / "clip_doc.mp4", 540, 960, giay=1),
    }


def test_dung_short_5_giay_giong_that(tmp_path, media, cfg, can_kokoro):
    canh = [
        {"media": media["a"], "cau": ["NASA found water."], "the_so": "42%", "nguon": "NASA/JPL-Caltech"},
        {"media": media["clip"], "cau": ["The clip loops while the voice goes on and on."]},
    ]
    r = dv.lam_video(canh, tmp_path / "s.mp4", khung="short", cfg=cfg, tieu_de="Water Found Today")
    v, a, dur = thong_tin(r["video"])
    assert (v["width"], v["height"], v["pix_fmt"], v["codec_name"]) == (1080, 1920, "yuv420p", "h264")
    assert a["codec_name"] == "aac"
    assert 4.5 <= dur <= 5.8 and abs(dur - (r["thoi_luong"] + 0.5)) < 0.3
    f = khung(r["video"], 0.5, tmp_path / "f.png")
    assert f.shape == (1920, 1080, 3) and f.std() > 20  # không phải khung đen/trơn
    assert 1 <= len(r["thoi_gian"]) == 2


def test_dung_dai_6_giay_giong_that(tmp_path, media, cfg, can_kokoro):
    canh = [
        {"media": media["a"], "cau": ["Welcome to this long format test."], "tieu_de_chuong": "Chapter One",
         "lower_third": "Dr. Jane Smith|Lead scientist"},
        {"media": media["clip"], "cau": ["Here is a short timeline."],
         "moc_thoi_gian": [{"moc": "1901", "nhan": "First"}, {"moc": "1969", "nhan": "Moon"}]},
        {"media": media["b"], "cau": ["A portrait image."], "the_so": "3 min"},
    ]
    r = dv.lam_video(canh, tmp_path / "d.mp4", khung="dai", cfg=cfg, tieu_de="Long Format Test")
    v, a, dur = thong_tin(r["video"])
    assert (v["width"], v["height"], v["pix_fmt"]) == (1920, 1080, "yuv420p")
    assert 5.8 <= dur <= 7.5 and abs(dur - (r["thoi_luong"] + 1.0)) < 0.3
    for t in (0.5, dur / 2, dur - 0.7):
        assert khung(r["video"], t, tmp_path / "f.png").std() > 15


def test_khong_ve_chu_nguon(tmp_path, media, cfg, monkeypatch):
    ve = []
    goc = ImageDraw.ImageDraw.text

    def ghi(self, xy, text, *a, **k):
        ve.append(text)
        return goc(self, xy, text, *a, **k)
    monkeypatch.setattr(ImageDraw.ImageDraw, "text", ghi)
    canh = [{"media": media["a"], "cau": ["Some narration here."], "nguon": "NASA/JPL-Caltech", "credit": "Getty"}]
    tg = dv.uoc_luong_thoi_gian(["Some narration here."])
    dv.dung(canh, None, tg, tmp_path / "x.mp4", khung="short", cfg=cfg, tieu_de="Title")
    chung = " ".join(ve)
    assert "NASA/JPL" not in chung and "Getty" not in chung and "Some" in chung


def test_chuong_dai_nhieu_loai_media_khong_loi(tmp_path, media, cfg):
    canh = [
        {"media": media["c"], "cau": ["Cảnh một có dấu tiếng Việt."], "tieu_de_chuong": "Chương 1: Khởi đầu",
         "lower_third": {"dong1": "Nguyễn Văn Đức", "dong2": "Chuyên gia"}, "the_so": "1.000 người"},
        {"media": media["clip_doc"], "cau": ["Clip dọc ngắn hơn cảnh nên được lặp lại.", "Câu thứ hai nữa."]},
        {"media": media["clip"], "cau": ["Mốc thời gian."], "bat_dau": 0.5,
         "moc_thoi_gian": [["1914", "Bùng nổ"], ["1918", "Kết thúc"], ["1939", "Lại"]]},
    ]
    tg = dv.uoc_luong_thoi_gian(dv.gom_cau(canh), "vi")
    for kh in ("short", "dai"):
        out = dv.dung(canh, None, tg, tmp_path / f"{kh}.mp4", khung=kh, cfg=cfg, tieu_de="Tiêu đề ếỡ Đức",
                      nhac_nen=(kh == "dai"))
        v, a, dur = thong_tin(out)
        assert dur > tg[-1]["end"]


def test_clip_lap_va_khong_meo(tmp_path, cfg):
    sc = dv._Canh({"media": tao_clip(tmp_path / "c.mp4", 640, 360, giay=1, fps=10)}, 0.0, 4.0, 0, "dai")
    try:
        f0, f3 = sc.khung_hinh(0.0), sc.khung_hinh(3.5)  # đọc quá độ dài clip thì lặp, không lỗi
        assert f0.shape == f3.shape == (1080, 1920, 3) and f3.std() > 10
    finally:
        sc.dong()
    # clip 16:9 trong khung dọc: vừa khung, tỉ lệ giữ nguyên (không méo)
    s2 = dv._Canh({"media": tao_clip(tmp_path / "d.mp4", 1280, 720, giay=1)}, 0.0, 2.0, 0, "short")
    try:
        assert s2.che_do == "vua" and abs(s2.w0 / s2.h0 - 16 / 9) < 0.02
    finally:
        s2.dong()


def test_hinh_hoc():
    assert dv._hinh_hoc(1920, 1080, "dai")[0] == "phu"
    assert dv._hinh_hoc(900, 1400, "dai")[0] == "vua"
    assert dv._hinh_hoc(540, 960, "short")[0] == "toan"
    assert dv._hinh_hoc(1000, 900, "short")[0] == "phu"


def test_nhuong_va_tien_do(tmp_path, media, cfg):
    canh = [{"media": media["a"], "cau": ["Hello world."]}]
    tg = dv.uoc_luong_thoi_gian(dv.gom_cau(canh))
    dem = {"nhuong": 0, "tien": 0}
    dv.dung(canh, None, tg, tmp_path / "n.mp4", khung="short", cfg=cfg,
            nhuong=lambda: dem.__setitem__("nhuong", dem["nhuong"] + 1),
            tien_do=lambda a, b: dem.__setitem__("tien", dem["tien"] + 1))
    assert dem["nhuong"] >= 1 and dem["tien"] >= 1


def test_loi_dau_vao(tmp_path, media, cfg):
    tg = dv.uoc_luong_thoi_gian(["a b c"])
    with pytest.raises(ValueError):
        dv.dung([{"media": media["a"], "cau": ["x", "y"]}], None, tg, tmp_path / "e.mp4", cfg=cfg)  # lệch số câu
    with pytest.raises(ValueError):
        dv.dung([{"media": media["a"], "cau": []}], None, [], tmp_path / "e.mp4", cfg=cfg)
    with pytest.raises(FileNotFoundError):
        dv.dung([{"media": "/khong/co.jpg", "cau": ["x"]}], None, tg, tmp_path / "e.mp4", cfg=cfg)
    with pytest.raises(ValueError):
        dv.dung([{"media": media["a"], "cau": ["x"]}], None, tg, tmp_path / "e.mp4", khung="vuong", cfg=cfg)
