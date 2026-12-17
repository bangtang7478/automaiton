from datetime import datetime
from pathlib import Path

from PIL import Image

from kenh_tin_khoa_hoc import dung_ban, kich_ban
from .ham import tin_mau
from .ham import kb_tot


def media(tmp_path, n=2):
    ds = []
    for i in range(n):
        p = tmp_path / f"a{i}.jpg"
        Image.new("RGB", (1600, 900), (20 * i, 40, 90)).save(p)
        ds.append({"file": p, "loai": "image"})
    return ds


def test_chia_canh_gan_media_xoay_vong(tmp_path):
    canh = dung_ban._chia_canh([f"Cau so {i} co mot hai ba bon nam sau bay tam chin muoi." for i in range(6)], media(tmp_path), 30)
    assert sum(len(c["cau"]) for c in canh) == 6 and len(canh) >= 2
    assert canh[0]["media"] != canh[1]["media"] and canh[0]["media"] == canh[2 % len(canh)]["media"] or len(canh) == 2


def test_tieu_de_ban_tin_khong_qua_100_ky_tu():
    muc = [{"kb": {"title": "A very long headline " * 6}}, {"kb": {"title": "b"}}, {"kb": {"title": "c"}}]
    t = dung_ban.tieu_de_ban_tin(muc, datetime(2026, 12, 11))
    assert len(t) <= 100 and t.endswith("| Science News Dec 11") and "+ 2 More Stories" in t


def test_mo_ta_ban_tin_co_moc_thoi_gian_hop_le(cfg):
    muc = [{"kb": kb_tot()} for _ in range(3)]
    moc = [(0.0, "Intro and headlines"), (35.2, "Twin cyclones"), (190.0, "Second"), (3725.0, "Third")]
    mo_ta = dung_ban.mo_ta_ban_tin(cfg, muc, moc, datetime(2026, 12, 11))
    dong = [d for d in mo_ta.splitlines() if d[:1].isdigit()]
    assert dong[0].startswith("0:00 ") and "0:35 Twin cyclones" in dong and "3:10 Second" in dong and "1:02:05 Third" in dong
    assert len(dong) >= 3 and "December 11" in mo_ta


def test_the_khong_trung_va_toi_da_15(cfg):
    the = dung_ban.the_tu_tin(cfg, {"media_queries": ["NASA", "storm"]}, ["storm", "x"] * 20)
    assert len(the) <= 15 and len({t.lower() for t in the}) == len(the)


def test_lam_short_that_gioi_han_do_dai(cfg, tmp_path, can_kokoro):
    kb = kb_tot(8)
    kq = dung_ban.lam_short(cfg, tin_mau(), kb, media(tmp_path), tmp_path / "s")
    assert Path(kq["video"]).exists() and Path(kq["thumbnail"]).exists()
    assert kq["thoi_luong"] <= cfg["short"]["giay_toi_da"] and len(kq["tieu_de"]) <= 100
    assert "#Shorts" in kq["mo_ta"]
    import subprocess, json
    pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height,codec_name", "-of", "json", str(kq["video"])],
                        capture_output=True, text=True)
    st = json.loads(pr.stdout)["streams"]
    v = next(s for s in st if s["codec_name"] == "h264")
    assert (v["width"], v["height"]) == (1080, 1920)


def test_tieu_de_man_hinh_khong_bi_cut_cut():
    t = dung_ban.tieu_de_man_hinh("Twin cyclones spin in opposite directions as one heads for the Maldives")
    assert t == "Twin cyclones spin in opposite directions" and "…" not in t
    assert dung_ban.tieu_de_man_hinh("Short title") == "Short title"
    assert len(dung_ban.tieu_de_man_hinh("A" * 10 + " " + "word " * 30)) <= 64
    assert dung_ban.tieu_de_man_hinh("NASA tests rotors for helicopters that will drop into Mars' atmosphere") == "NASA tests rotors for helicopters"


def test_tieu_de_ban_tin_khong_cut_giua_cau():
    muc = [{"kb": {"title": "Twin cyclones spin in opposite directions as one heads for the Maldives"}}] * 4
    assert dung_ban.tieu_de_ban_tin(muc, datetime(2026, 12, 11)) == "Twin cyclones spin in opposite directions + 3 More Stories | Science News Dec 11"


def test_the_khong_chua_dau_phay(cfg):
    assert all("," not in t for t in dung_ban.the_tu_tin(cfg, {"media_queries": ["a, b"]}, ["1,000 volunteer authors"]))


def test_canh_xen_ke_hinh_that_va_so(tmp_path):
    m = [{"file": tmp_path / f"{i}.jpg", "loai": "image"} for i in range(2)] + [{"file": tmp_path / "the.jpg", "loai": "do_hoa"}]
    cau = ["A quiet start.", "It is 1,200 miles wide.", "Winds stay calm.", "It moves slowly.", "More to come.", "Last one here."]
    ch = dung_ban.canh_xen_ke(cau, m, "Title here", "X")
    assert [c["cau"][0] for c in ch] == cau and "media" in ch[0]
    assert ch[1]["dong"]["loai"] == "so_lieu" and ch[1]["dong"]["so"] == "1,200 miles"
    dung = [c["media"] for c in ch if "media" in c]
    assert all("the.jpg" not in x for x in dung) and max(dung.count(x) for x in dung) <= 2
    assert dung_ban.canh_xen_ke(cau, [m[2]], "Title here", "X")[0]["dong"]["loai"] == "mo_dau"
