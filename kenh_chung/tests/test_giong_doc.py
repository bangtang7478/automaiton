import json

import pytest
import soundfile as sf

from kenh_chung import giong_doc


def test_tach_cau_va_phat_am():
    assert giong_doc.tach_cau("Hello world. How are you? Fine!") == ["Hello world.", "How are you?", "Fine!"]
    dai = "word " * 120
    assert all(len(c) <= 230 for c in giong_doc.tach_cau(dai))
    assert giong_doc.ap_dung_phat_am("NASA and NASAs", {"NASA": "nah-sah"}) == "nah-sah and NASAs"
    assert giong_doc.ap_dung_phat_am("x", None) == "x"


def test_bo_dau():
    assert giong_doc.bo_dau("Minh Đức") == "minh duc"


def test_doc_en_thuc(tmp_path, can_kokoro):
    out = tmp_path / "a.wav"
    tg = giong_doc.doc(["Hello there.", "NASA found water on Mars."], "en", None, out,
                       phat_am={"NASA": "nasa"})
    assert [t["text"] for t in tg] == ["Hello there.", "NASA found water on Mars."]  # chữ hiển thị giữ nguyên
    assert tg[0]["start"] == 0 and tg[0]["end"] < tg[1]["start"]
    assert tg[1]["start"] - tg[0]["end"] == pytest.approx(0.25, abs=0.01)
    info = sf.info(str(out))
    assert info.samplerate == 24000 and info.channels == 1
    assert abs(tg[-1]["end"] - info.duration) < 0.3
    assert json.loads(open(str(out) + ".json").read())["voice"] == "am_michael"


def test_toc_do_va_giong_anh(tmp_path, can_kokoro):
    a = giong_doc.doc("This is a fairly long sentence for timing tests.", "en", "bm_george", tmp_path / "1.wav")
    b = giong_doc.doc("This is a fairly long sentence for timing tests.", "en", "bm_george", tmp_path / "2.wav", toc_do=1.4)
    assert b[-1]["end"] < a[-1]["end"] * 0.9


def test_chuan_hoa_lufs(tmp_path, can_kokoro):
    import re
    import subprocess
    out = tmp_path / "l.wav"
    giong_doc.doc("Loudness check sentence number one. And another one right here.", "en", None, out)
    r = subprocess.run(["ffmpeg", "-i", str(out), "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True)
    i = float(re.findall(r"I:\s+(-?\d+\.\d+) LUFS", r.stderr)[-1])
    assert -18.5 < i < -14.0


def test_giong_sai_bao_loi(tmp_path, can_kokoro):
    with pytest.raises(ValueError):
        giong_doc.doc("Hi.", "en", "khong_co", tmp_path / "x.wav")
    with pytest.raises(ValueError):
        giong_doc.doc("", "en", None, tmp_path / "x.wav")


def test_doc_vi_thuc(tmp_path):
    try:
        tg = giong_doc.doc(["Xin chào các bạn.", "Hôm nay trời đẹp."], "vi", "Minh Đức", tmp_path / "v.wav")
    except Exception as e:  # model VieNeu chưa có / không có mạng
        pytest.skip(f"VieNeu không dùng được: {e!r}"[:200])
    assert len(tg) == 2 and tg[1]["end"] > tg[1]["start"] > tg[0]["end"]


def test_go_lien_ket_mem_thanh_file_that(tmp_path):
    from kenh_chung import giong_doc
    (tmp_path / "blobs").mkdir()
    (tmp_path / "blobs" / "a").write_text("x")
    d = tmp_path / "models--x--VieNeu-TTS" / "snapshots" / "1"
    d.mkdir(parents=True)
    (d / "m.data").symlink_to(tmp_path / "blobs" / "a")
    assert giong_doc.go_lien_ket(tmp_path) == 1 and giong_doc.go_lien_ket(tmp_path) == 0
    assert not (d / "m.data").is_symlink() and (d / "m.data").read_text() == "x"
