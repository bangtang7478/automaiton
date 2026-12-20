from datetime import datetime

from PIL import Image

from kenh_chung import dung_video, kiem_dinh
from kenh_trai_dat import dung_ban, su_kien
from .ham import su_kien_quake

KB = {"title": "Quake near Ossora, Russia", "thumb_words": "Kamchatka Quake", "hook": ["Under Kamchatka, one plate slides beneath another."],
      "why": ["The Pacific plate sinks beneath the plate to its northwest.", "Stress builds up and is released in earthquakes."], "context": []}


def test_canh_su_kien_khop_du_lieu(cfg, tmp_path):
    e = su_kien_quake()
    kb = dung_ban.hoan_chinh(e, KB)
    canh = dung_ban.canh_su_kien(cfg, e, kb, tmp_path, "dai", 1)
    loai = [c["dong"]["loai"] for c in canh]
    assert loai == ["cau_lon", "ban_do", "so_lieu", "so_lieu", "cau_lon", "cau_lon"]
    assert canh[0]["tieu_de_chuong"] == "1. M5.2 Ossora, Russia"
    the = [c["dong"]["so"] for c in canh if c["dong"]["loai"] == "so_lieu"]
    assert the == ["M5.2", "10 km"]                                              # đúng độ lớn và độ sâu của dữ liệu
    bd = canh[1]["dong"]
    assert bd["ten"] == "Ossora, Russia" and len(bd["diem"]) == 2
    im = Image.open(bd["anh"])
    assert (round(bd["diem"][0]), round(bd["diem"][1])) == (im.width // 2, im.height // 2)      # chấm ở đúng toạ độ (tâm bản đồ)
    assert len(dung_video.gom_cau(canh)) == 1 + 1 + 2 + 2


def test_moi_so_tren_canh_co_trong_nguon(cfg, tmp_path):
    e = su_kien_quake()
    canh = dung_ban.canh_su_kien(cfg, e, dung_ban.hoan_chinh(e, KB), tmp_path, "dai")
    van = su_kien.van_ban_nguon(cfg, e)
    assert kiem_dinh.kiem_tra_du_kien(dung_video.gom_cau(canh), van) == []


def test_chon_hinh_hop_nghia():
    assert dung_ban.chon_hinh("Stress builds up and is released in earthquakes.", "quake", []) == "chan_dong"
    assert dung_ban.chon_hinh("The magma rises through the vent.", "volcano", []) == "nui"
    assert dung_ban.chon_hinh("Nothing special here.", "storm", []) == "bao"
    assert dung_ban.chon_hinh("Stress in the fault.", "quake", ["chan_dong", "dia_cau"]) != "chan_dong"       # không lặp liền nhau


def test_thumbnail_va_tieu_de(cfg, tmp_path):
    e = su_kien_quake()
    p = dung_ban.tao_thumbnail(cfg, e, "Kamchatka quake strikes again today", tmp_path / "t.jpg")
    im = Image.open(p)
    assert im.size == (1280, 720) and p.stat().st_size < 2_000_000
    assert dung_ban.tao_thumbnail(cfg, None, "Ring of fire", tmp_path / "t2.jpg").exists()
    t = dung_ban.tieu_de_ban_tin([e, su_kien_quake("usgs:b")], datetime(2026, 12, 18))
    assert len(t) <= 100 and "Earth Today" in t and "+ 1 more events" in t


def test_khung_mo_dau_xoay_vong():
    d = datetime(2026, 12, 18)
    assert dung_ban.khung_mo_dau(d, 3, 0)[0] != dung_ban.khung_mo_dau(d, 3, 1)[0]
    assert "3" in " ".join(dung_ban.khung_mo_dau(d, 3, 0)[0]) and "December 18" in " ".join(dung_ban.khung_mo_dau(d, 3, 0)[0])


def test_ban_tin_dung_im_lang_dai_va_chuong(cfg, tmp_path):
    """Dựng thật (im lặng, ước lượng thời gian) hai sự kiện + mục Earth explained: ffprobe đọc được, có chương."""
    import json
    import subprocess

    from kenh_trai_dat import lam_mau
    mau = lam_mau.doc_mau()
    muc = [{"e": e, "kb": dung_ban.hoan_chinh(e, mau["kb"][e["id"]])} for e in mau["su_kien"]][:1]
    cfg["video"]["fps"] = 8
    cfg["video"]["crf"] = 35
    kq = dung_ban.lam_ban_tin(cfg, muc, {"tieu_de": "x", "cau": ["Magnitude measures energy."]}, tmp_path, datetime(2026, 12, 18),
                              doc=lambda cau: dung_video.uoc_luong_thoi_gian(cau, "en"))
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(kq["video"])], capture_output=True, text=True)
    assert float(json.loads(out.stdout)["format"]["duration"]) > 20
    assert [m[1] for m in kq["moc"]][0] == "Intro and map" and kq["moc"][1][1].startswith("M5.2") and kq["moc"][-1][1].startswith("Earth explained")
    assert "CHAPTERS" in kq["mo_ta"] and "0:00 Intro and map" in kq["mo_ta"]
    assert kq["thumbnail"].exists()
