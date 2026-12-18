import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from PIL import Image

from kenh_chung import cau_hinh, dang_ky, kiem_hinh, lich, ollama, trang_thai
from kenh_sach_kinh_dien import dung, hinh, kenh, kich_ban, mo_ta, nguon, tap

NY = ZoneInfo("America/New_York")
KB_DIR = Path(__file__).resolve().parents[1]

DOAN = ("Victor Frankenstein left Geneva to study at Ingolstadt in 1816. He built a creature from body parts in his laboratory. The creature fled into the forest "
        "and learned language by watching a family. Victor refused to make a companion for it. His friend Henry Clerval was murdered, and his bride Elizabeth died "
        "on the wedding night. Captain Walton found Victor on the ice near the North Pole. ")
BAI_SACH = ("Frankenstein is a Gothic novel published in 1818 by Mary Shelley. " + DOAN + "\n\n== Plot ==\n" + DOAN * 4 + "\n== Themes ==\n" + DOAN * 3 +
            "\n== Composition ==\n" + DOAN * 2 + "\n== Reception ==\n" + DOAN * 3 + "\n== Films, plays, television ==\nX\n== References ==\nZ")
BAI_TAC_GIA = "Mary Shelley was an English novelist born in 1797. " + DOAN + "\n\n== Early life ==\n" + DOAN * 3 + "\n== Legacy ==\n" + DOAN * 2
SACH = ("It was a dark night in the winter, and the wind carried the smell of snow over the old stone town. " * 3 +
        "\n\n".join(f"Paragraph {i}. Nothing is so painful to the human mind as a great and sudden change number {i}." for i in range(3)))
CHAN = "*** START OF THE PROJECT GUTENBERG EBOOK FRANKENSTEIN ***\n"
CUOI = "\n*** END OF THE PROJECT GUTENBERG EBOOK FRANKENSTEIN ***\nLicense text here"


def tu_lieu(co_trich=True):
    ms, mt = nguon.tach_muc(BAI_SACH), nguon.tach_muc(BAI_TAC_GIA)
    trang = [{"ten": "Frankenstein", "muc": ms, "chu": "\n".join(m["chu"] for m in ms), "phien_ban": 1},
             {"ten": "Mary Shelley", "muc": mt, "chu": "\n".join(m["chu"] for m in mt), "phien_ban": 2}]
    return {"trang": trang, "muc": ms + mt, "chu": "\n".join(t["chu"] for t in trang),
            "trich_ung_vien": TRICH if co_trich else []}


TRICH = [f"Nothing is so painful to the human mind as a great and sudden change in the weather of the soul number {w}." for w in
         ("one", "two", "three", "four", "five", "six", "seven", "eight")]


# ---------------------------------------------------------------- danh sách tập
def test_danh_sach_tap_du_120_sach_truoc_1929():
    ds = tap.danh_sach()
    assert list(ds) == list(range(1, len(ds) + 1)) and len(ds) >= 120
    assert all(t["gutenberg"] > 0 and t["tieu_de"] and t["tac_gia"] and len(t["link"]) == 2 and len(t["trang"]) == 2 for t in ds.values())
    assert all(re.fullmatch(r"https://en\.wikipedia\.org/wiki/\S+", x) for t in ds.values() for x in t["link"])
    assert len({t["gutenberg"] for t in ds.values()}) == len(ds) and len({t["tieu_de"] for t in ds.values()}) == len(ds)
    assert tap.lay(1)["tieu_de"] == "Frankenstein" and tap.lay(1)["trang"] == ["Frankenstein", "Mary Shelley"]
    assert tap.lay(1)["ke_tiep"] == ds[2]["tieu_de"] and tap.lay(len(ds))["ke_tiep"] == "" and tap.lay(9999) is None


def test_danh_sach_khong_cung_tac_gia_lien_tiep():
    ds = tap.danh_sach()
    assert all(ds[i]["tac_gia"] != ds[i + 1]["tac_gia"] for i in range(1, 150))


# ---------------------------------------------------------------- văn bản gốc và trích dẫn
def test_tach_than_sach_bo_header_footer():
    than = nguon.tach_than_sach("Header\r\n" + CHAN + "Body text here.\r\nMore.\r\n" + CUOI)
    assert than == "Body text here.\nMore." and "GUTENBERG" not in than and "License" not in than


def test_ung_vien_la_cau_nguyen_van_ngan_khong_hoi_thoai():
    than = ("Contents. " * 50 + "\n\n" + "\n\n".join(
        f"This is sentence number {i} about the winter. She said \"hello there my friend\" to the whole room full of people today. "
        "The old house stood on a hill above the grey river, and nobody lived in it for many years. CHAPTER ONE is next. "
        "It was a bright cold day in April and the clocks were striking thirteen over the town." for i in range(60)))
    ds = nguon.ung_vien_trich_dan(than, toi_da=12)
    assert 2 <= len(ds) <= 12
    gop = " ".join(than.split())
    for c in ds:
        assert c in gop and 9 <= len(c.split()) <= 34 and c[-1] in ".!?" and not re.search(r"[\"“”_\d]|chapter|CHAPTER", c)


def test_chon_trich_dan_dung_cau_nguyen_van_va_du_phong(cfg):
    ds = [f"Sentence about the long road home and the quiet river number {w} in the valley." for w in "abcdefghij"]
    ollama.dat_phan_hoi_gia([{"choices": [7, 2, 99]}])
    kq = nguon.chon_trich_dan(cfg, "T", "A", ds, 3)
    assert len(kq) == 3 and set(kq) <= set(ds) and ds[7] in kq and ds[2] in kq
    ollama.dat_phan_hoi_gia([{"khong_phai": 1}])
    kq = nguon.chon_trich_dan(cfg, "T", "A", ds, 3)
    assert len(kq) == 3 and set(kq) <= set(ds)
    assert nguon.chon_trich_dan(cfg, "T", "A", ds[:2], 3) == ds[:2]


def test_lay_tu_lieu_van_lam_duoc_khi_khong_co_van_ban_sach(cfg, monkeypatch):
    t = tap.lay(1)
    monkeypatch.setattr(nguon, "lay_trang", lambda cfg, ten: tu_lieu()["trang"][0 if ten == "Frankenstein" else 1])
    monkeypatch.setattr(nguon, "lay_van_ban", lambda cfg, gid: (_ for _ in ()).throw(RuntimeError("mạng chặn")))
    tl = nguon.lay_tu_lieu(cfg, t)
    assert tl["trich_ung_vien"] == [] and len(tl["trang"]) == 2


def test_tach_muc_bo_muc_tham_khao_va_chuyen_the():
    ten = [m["ten"] for m in nguon.tach_muc(BAI_SACH)]
    assert ten == ["", "Plot", "Themes", "Composition", "Reception"]


# ---------------------------------------------------------------- kiểm câu và chia nguồn
def test_loi_cau_bat_so_la_ten_la_ngoac_kep_va_nhac_nguon():
    n = tu_lieu()["chu"]
    assert kich_ban.loi_cau("Victor left Geneva to study at Ingolstadt in 1816.", n) == ""
    assert "1999" in kich_ban.loi_cau("Victor left Geneva to study at Ingolstadt in 1999.", n)
    assert kich_ban.loi_cau("Then Napoleon arrived near the city and spoke to them.", n)
    assert kich_ban.loi_cau("According to Wikipedia the creature fled into the forest.", n)
    assert kich_ban.loi_cau('The creature said "I am alone" in the forest.', n)
    assert kich_ban.loi_cau("The text comes from Project Gutenberg, which is free.", n)


def test_loc_cau_bo_lap_sao_roi_va_loi_thoi():
    n = tu_lieu()["chu"]
    ds = ["The creature fled into the forest.", "The creature fled into the forest quickly.", "Understanding these events helps us appreciate our shared history.",
          "The old report used the word savages for the villagers."]
    giu, bo = kich_ban.loc_cau(ds, n, [])
    assert giu == ds[:1] and [b.split(" | ")[0] for b in bo] == ["lặp câu đã kể", "câu sáo rỗng", "từ ngữ lỗi thời"]


def test_chia_nguon_dinh_tuyen_dung_muc():
    ns = kich_ban.chia_nguon(tu_lieu())
    ten = lambda ds: [m["ten"] for m in ds]  # noqa: E731
    assert "Plot" in ten(ns["cot_truyen"]) and "Reception" not in ten(ns["cot_truyen"]) and "Themes" not in ten(ns["cot_truyen"])
    assert "Themes" in ten(ns["chu_de"]) and "Reception" in ten(ns["hom_nay"])
    assert "Early life" in ten(ns["boi_canh"]) and "Composition" in ten(ns["boi_canh"])


def test_chia_nhom_giu_thu_tu_gioi_han_va_rong():
    muc = [{"ten": f"M{i}", "cap": 2, "chu": "Câu dài. " * (40 + 90 * (i % 4))} for i in range(11)]
    g = kich_ban.chia_nhom(muc, 3, 2000)
    assert len(g) == 3 and [t for x in g for t in x["ten"]] == [m["ten"] for m in muc] and all(len(x["chu"]) <= 2600 for x in g)
    assert kich_ban.chia_nhom([], 3) == []


def test_cat_bot_giu_mo_dau_va_ket():
    ch = [{"ten": str(i), "cau": ["one two three four five."] * 20} for i in range(4)]
    kich_ban.cat_bot(ch, 250)
    assert len(ch[0]["cau"]) == len(ch[3]["cau"]) == 20 and len(ch[1]["cau"]) == len(ch[2]["cau"]) == 5 + 1


CAU = ["Victor left Geneva and traveled to the university at Ingolstadt.", "He worked in secret in his laboratory for many long months.",
       "The creature opened its eyes and Victor ran away in horror.", "Alone in the forest the creature learned language from a family.",
       "Victor refused to make a companion for the creature.", "His friend Henry Clerval was murdered soon afterward.",
       "On the wedding night Elizabeth died in her room.", "Captain Walton found Victor on the ice near the North Pole.",
       "The book was published in 1818 by Mary Shelley.", "Many critics argue about who the real monster is in the story.",
       "The Gothic style gave the novel a dark and restless mood.", "Readers still return to the book because its questions remain open."]


def llm_gia(dem):
    """Mỗi lần gọi trả câu khác nhau (xoay vòng câu, thêm đuôi khác) để không bị coi là lặp; dispatch theo loại lời nhắc."""
    mau = ["before dawn", "under a burning sun", "beside the quiet water", "with great care", "as the dust settled", "far from home", "while the snow fell",
           "once more", "in the grey light", "after a long silence", "under heavy clouds", "with a trembling hand", "at the edge of town", "without any warning",
           "on that cold evening", "through the narrow streets", "behind closed doors", "in the middle of winter", "with growing fear", "at the end of summer"]

    def f(p):
        dem.append(p)
        if "Choose the" in p:
            return {"choices": [0, 3, 5]}
        if "thumbnail caption" in p:
            return {"caption": "who is the monster"}
        so = int(re.search(r"about (\d+) words in total", p)[1])
        n = len(dem)
        ds = [f"{CAU[(i + n) % len(CAU)][:-1]}, {mau[(n * 3 + i) % len(mau)]}." for i in range(12)]
        return {"chapter_title": "The Creature in the Forest", "sentences": ds[:max(4, so // 9)]}
    return f


def cau_hinh_nho(cfg):
    cfg["kich_ban"].update(tu_mo_dau=40, tu_boi_canh=50, tu_cot_truyen=50, tu_chu_de=45, tu_hom_nay=45, tu_ket=30, tu_toi_da=2000)


def doi_tuong_dedup(monkeypatch):
    monkeypatch.setattr(kich_ban, "do_giong", lambda a, b: 1.0 if a == b else 0.0)
    monkeypatch.setattr(kich_ban, "trung_y", lambda a, b: a == b)


def test_viet_tap_day_du_cau_truc_trich_dan_va_cau_hoi_ket(cfg, monkeypatch):
    dem = []
    ollama.dat_phan_hoi_gia([llm_gia(dem)] * 80)
    cau_hinh_nho(cfg)
    doi_tuong_dedup(monkeypatch)
    tl = tu_lieu()
    kb = kich_ban.viet_tap(cfg, tap.lay(1), tl)
    loai = [c["loai"] for c in kb["chuong"]]
    assert loai == ["mo", "boi_canh", *["cot_truyen"] * 3, *["chu_de"] * 3, "hom_nay", "ket"]
    assert kb["chuong"][-1]["cau"][-1].endswith("?") and kb["hook_thumb"] == "WHO IS THE MONSTER"
    assert len(kb["trich_dan"]) == 3 and set(kb["trich_dan"]) <= set(TRICH)
    nguon_ca = "Frankenstein\nMary Shelley\n" + tl["chu"]
    for ch in kb["chuong"]:
        for i, c in enumerate(ch["cau"]):
            if i in ch.get("trich", []):
                assert c == f"“{ch['cau'][i][1:-1]}”" and ch["cau"][i][1:-1] in TRICH
            elif c not in kich_ban.DAN_TRICH and c not in kich_ban.CAU_KET:
                assert kich_ban.loi_cau(c, nguon_ca) == "", c
    assert sum(len(c.get("trich", [])) for c in kb["chuong"]) == 3
    assert "Write the opening" in dem[0] and kich_ban.MO_DAU[1] in dem[0]          # tập 1: kiểu mở đầu số 1


def test_kieu_mo_dau_doi_giua_cac_tap(cfg, monkeypatch):
    kieu = set()
    cau_hinh_nho(cfg)
    doi_tuong_dedup(monkeypatch)
    for so in range(1, 6):
        dem = []
        ollama.dat_phan_hoi_gia([llm_gia(dem)] * 80)
        kich_ban.viet_tap(cfg, tap.lay(so), tu_lieu(False))
        kieu.add(next(k for k in kich_ban.MO_DAU if k in dem[0]))
    assert len(kieu) == 5


def test_viet_tap_khong_co_trich_dan_van_xong(cfg, monkeypatch):
    ollama.dat_phan_hoi_gia([llm_gia([])] * 80)
    cau_hinh_nho(cfg)
    doi_tuong_dedup(monkeypatch)
    kb = kich_ban.viet_tap(cfg, tap.lay(2), tu_lieu(False))
    assert kb["trich_dan"] == [] and not any("trich" in c for c in kb["chuong"])


def test_viet_do_dang_thi_viet_tiep(cfg, tmp_path, monkeypatch):
    dem, f = [], tmp_path / "t.json"
    cau_hinh_nho(cfg)
    doi_tuong_dedup(monkeypatch)
    goc = kich_ban.viet_phan

    def do_dang(*a, **k):
        if len([p for p in dem if "about" in p]) >= 3:
            raise RuntimeError("mất điện")
        return goc(*a, **k)
    ollama.dat_phan_hoi_gia([llm_gia(dem)] * 80)
    monkeypatch.setattr(kich_ban, "viet_phan", do_dang)
    with pytest.raises(RuntimeError):
        kich_ban.viet_tap(cfg, tap.lay(1), tu_lieu(), None, f)
    monkeypatch.setattr(kich_ban, "viet_phan", goc)
    kb = kich_ban.viet_tap(cfg, tap.lay(1), tu_lieu(), None, f)
    assert len(kb["chuong"]) == 10 and sum("Write the opening" in p for p in dem) == 1


def test_viet_tap_hong_thi_bao(cfg):
    ollama.dat_phan_hoi_gia([{"sentences": ["Napoleon came in 1999 with Alexander."]}] * 80)
    with pytest.raises(kich_ban.KhongViet):
        kich_ban.viet_tap(cfg, tap.lay(1), tu_lieu())


def test_chu_hook_thumbnail_loai_hook_xau(cfg):
    ch = [{"cau": ["A line."]}]
    ollama.dat_phan_hoi_gia([{"caption": "frankenstein is alive"}, {"caption": "ONE TWO"}, {"caption": "a b c d e f"}])
    for _ in range(3):
        assert kich_ban.chu_hook_thumbnail(cfg, tap.lay(1), ch) in ("THE STORY EXPLAINED", "WHY IT STILL MATTERS", "THE REAL MEANING", "WHAT IT REALLY SAYS",
                                                                      "READ THIS FIRST", "THE HIDDEN MEANING")


# ---------------------------------------------------------------- hình và kế hoạch cảnh
def anh_gia(d: Path, n=4):
    ra = []
    for i, tu in enumerate(({"frankenstein", "creature"}, {"shelley", "portrait"}, {"geneva", "lake"}, {"laboratory", "victor"})[:n]):
        p = d / f"{i}.jpg"
        Image.linear_gradient("L").resize((1600, 1000 + i)).convert("RGB").save(p)
        ra.append({"file": p, "tu": tu, "tieu_de": str(i)})
    return ra


def test_hop_le_cho_phep_bia_sach_cho_phep_loai_ban_do_va_lac_de():
    a = lambda t, m="", r=1600, c=1000: {"tieu_de": t, "mo_ta": m, "rong": r, "cao": c}  # noqa: E731
    can = hinh.tu_bat_buoc(tap.lay(1))
    assert "shelley" in can and "frankenstein" in can
    assert hinh.hop_le(a("Frankenstein 1831 title page.jpg"), can) and hinh.hop_le(a("Mary Shelley portrait by Rothwell.jpg"), can)
    assert not hinh.hop_le(a("Map of Geneva Frankenstein.png"), can) and not hinh.hop_le(a("Sunset in Paris.jpg"), can)
    assert not hinh.hop_le(a("Frankenstein.jpg", r=600, c=400), can) and not hinh.hop_le(a("Frankenstein 1931 film poster.jpg"), can)
    assert hinh.hop_le(a("Sunset.jpg"), can, can_chu_de=False)


def test_chon_anh_khop_cau(tmp_path):
    a = anh_gia(tmp_path)
    assert hinh.chon_anh("The creature woke up.", a, {}, None)[0] == 0 and hinh.chon_anh("Shelley wrote it at Geneva.", a, {}, None)[0] in (1, 2)
    assert hinh.chon_anh("The creature woke up.", a, {0: 3}, None)[0] != 0


def test_truy_van_co_anh_minh_hoa_va_chan_dung():
    q = hinh.truy_van(tap.lay(1), [{"loai": "cot_truyen", "cau": ["Victor met Henry Clerval.", "Victor and Henry Clerval left."]}])
    assert any("illustration" in x for x in q) and any("portrait" in x for x in q) and any("first edition" in x for x in q) and len(q) <= 9


def kb_gia():
    return {"chuong": [{"ten": "Frankenstein", "loai": "mo", "cau": ["What if you made life and ran away from it?", "Mary Shelley published the novel in 1818."]},
                       {"ten": "The Author and the Age", "loai": "boi_canh", "cau": ["Mary Shelley began the story at eighteen by Lake Geneva.", "It was the summer of 1816."]},
                       {"ten": "A Creature Awakens", "loai": "cot_truyen", "cau": [
                           "Victor builds a creature in Ingolstadt.", "The creature argues with Victor near Geneva while Elizabeth watches.",
                           "Later Henry meets Victor in Geneva where Elizabeth waits.", "Henry warns Victor about the creature.", "Here is how the book puts it.",
                           "“It was on a dreary night of November that I beheld the accomplishment of my toils.”"], "trich": [5]},
                       {"ten": "Playing Creator", "loai": "chu_de", "cau": ["Readers see a warning about ambition.", "The book had 500 copies in its first edition."]},
                       {"ten": "Why Read It Today", "loai": "hom_nay", "cau": ["The book is still read today in many countries."]},
                       {"ten": "The Last Question", "loai": "ket", "cau": ["Would you have run away, or stayed?"]}],
            "trich_dan": ["It was on a dreary night of November that I beheld the accomplishment of my toils."], "hook_thumb": "WHO IS THE MONSTER", "so_tu": 100}


def test_ke_hoach_moi_cau_mot_canh_the_chu_va_trich_dan(tmp_path, cfg):
    kb = kb_gia()
    ch = dung.ke_hoach(kb["chuong"], anh_gia(tmp_path), tap.lay(1), tmp_path / "h", cfg)
    assert [c["cau"][0] for c in ch] == [c for x in kb["chuong"] for c in x["cau"]]
    loai = [c["dong"]["loai"] if "dong" in c else "anh" for c in ch]
    assert loai.count("mo_dau") == 6 and loai[0] == "mo_dau" and "moc_nam" in loai and "so_lieu" in loai
    q = next(c for c in ch if c["cau"][0].startswith("“"))
    assert q["dong"] == {"loai": "cau_lon", "hinh": "loi_noi", "nen": dung.NEN}
    nhan = [c["dong"]["nhan"] for c in ch if c.get("dong", {}).get("loai") == "mo_dau"]
    assert nhan == ["CLASSIC BOOKS EXPLAINED", "THE AUTHOR", "THE STORY · PART 1", "THEME 1", "TODAY", "ONE LAST QUESTION"]
    m = next(c["dong"] for c in ch if c.get("dong", {}).get("loai") == "moc_nam")
    assert m["cac"][m["vi_tri"]] == m["nam"]


def test_so_do_ten_rieng_ve_duoc(tmp_path, cfg):
    kb = kb_gia()
    ten = dung.tim_ten_rieng(kb["chuong"], tap.lay(1))
    assert {"Victor", "Elizabeth", "Geneva", "Henry"} <= set(ten) and "Frankenstein" not in ten and "Shelley" not in ten
    f = dung.ve_so_do(cfg, "Frankenstein", ten, tmp_path / "sd.png")
    assert Image.open(f).size == (1920, 1080)
    ch = dung.ke_hoach(kb["chuong"], [], tap.lay(1), tmp_path / "h", cfg)
    assert any("media" in c and c["media"].endswith("so_do.png") for c in ch)


def test_dung_that_video_dai(tmp_path, cfg, can_kokoro):
    cfg["video"]["fps"] = 10
    t, kb, a = tap.lay(1), kb_gia(), anh_gia(tmp_path)
    d = dung.dung_dai(cfg, t, kb, a, tmp_path)
    assert kiem_hinh.kiem_video(d["video"])["loi"] == []
    assert [m[1] for m in d["moc"]] == [c["ten"] for c in kb["chuong"]] and d["moc"][0][0] == 0.0
    assert dung.tao_thumbnail(cfg, t, kb, a, tmp_path / "t.jpg").exists() and dung.tao_thumbnail(cfg, t, kb, [], tmp_path / "t2.jpg").exists()


def test_giong_va_mau_rieng_cua_kenh(cfg):
    assert cfg["giong"]["voice"] == "bm_lewis" and cfg["giong"]["lang"] == "en"
    assert cfg["mau"]["the_nen"] != cau_hinh.mac_dinh()["mau"]["the_nen"] and cfg["kenh"]["ma"] == "sach_kinh_dien"


def test_chu_thumbnail_va_mo_ta(cfg):
    ds = tap.danh_sach()
    for t in ds.values():
        c = dung.chu_tieu_de(t["tieu_de"])
        assert 1 <= len(c.split()) <= 4 and c.split()[-1].lower() not in dung._NOI, t["tieu_de"]
        assert len(mo_ta.tieu_de_dai(cfg, tap.lay(t["so"]))) <= 100 and len(mo_ta.the(cfg, tap.lay(t["so"]))) <= 15
    assert dung.chu_tieu_de("Strange Case of Dr Jekyll and Mr Hyde") == "Jekyll and Hyde"
    v = mo_ta.mo_ta_dai(cfg, tap.lay(1), kb_gia(), [(0, "A"), (4, "quá sát"), (60, "The Trap"), (700, "Why")])
    assert "0:00 Introduction" in v and "1:00 The Trap" in v and "quá sát" not in v and "gutenberg" not in v.lower() and "wikipedia" not in v.lower()


def test_kich_ban_mau_hop_le():
    m = json.loads((KB_DIR / "kich_ban_mau.json").read_text("utf-8"))
    kb, t = m["kich_ban"], tap.lay(m["so"])
    assert t["tieu_de"] == "Frankenstein" and 2 <= len(kb["trich_dan"]) <= 3
    assert all(len(q.split()) <= 34 for q in kb["trich_dan"])
    cau = [c for ch in kb["chuong"] for c in ch["cau"]]
    for ch in kb["chuong"]:
        for i in ch.get("trich", []):
            assert ch["cau"][i][1:-1] in kb["trich_dan"]
    assert sum(len(c.split()) for c in cau) < 330 and not any("gutenberg" in c.lower() for c in cau)


# ---------------------------------------------------------------- lịch dựng
@pytest.fixture
def lam_gia(monkeypatch, cfg):
    goi = []

    def lam(cfg, so, thu_muc, nhuong=None, **k):
        goi.append(so)
        if so in lam.hong:
            raise kich_ban.KhongViet("thử")
        thu_muc.mkdir(parents=True, exist_ok=True)
        for x in ("dai.mp4", "thumbnail.jpg"):
            (thu_muc / x).write_bytes(b"x")
        return {"tap": tap.lay(so), "kb": kb_gia(), "so_anh": 3, "thumbnail": thu_muc / "thumbnail.jpg",
                "dai": {"video": thu_muc / "dai.mp4", "thoi_luong": 650, "moc": [(0, "A")]}}
    lam.hong, lam.goi = set(), goi
    monkeypatch.setattr(kenh, "lam_tap", lam)
    monkeypatch.setattr(kenh.khoa, "ha_uu_tien_tien_trinh", lambda: {})
    cfg["chung"]["dung_luong_toi_thieu_gb"] = 0
    return lam


def test_dung_nen_toi_da_hai_tap_cho_toi_khi_du_hai_tap_dung_gio_new_york(cfg, lam_gia):
    bay = datetime(2026, 12, 17, 17, 30, tzinfo=NY)
    tt = trang_thai.mo(cfg)
    assert kenh.dung_nen(cfg, bay, nhuong=lambda: True) == [1, 2]
    assert kenh.dung_nen(cfg, bay, nhuong=lambda: True) == []                    # đã có 2 tập chờ đăng thì nghỉ
    h = {x["meta"]["tap"]: x["gio_dang"] for x in tt.hang_doi()}
    assert h == {1: "2026-12-18T16:00:00Z", 2: "2026-12-19T16:00:00Z"}            # 11:00 New York (mùa đông UTC-5)
    for x in tt.hang_doi():                                                     # đã tải lên và hẹn giờ vẫn phải tính là có sẵn
        tt.doi_trang_thai(x["id"], "da_dang", video_id="v")
    assert kenh.dung_nen(cfg, bay, nhuong=lambda: True) == []
    bay2 = datetime(2026, 12, 18, 17, 30, tzinfo=NY)                            # hôm sau: tập 1 đã đăng, còn 1 tập sẵn -> làm thêm 1
    assert kenh.dung_nen(cfg, bay2, nhuong=lambda: True) == [3]
    assert not any(x["loai"] == "short" for x in tt.hang_doi())


def test_gio_dang_mua_he_van_la_11h_new_york(cfg, lam_gia):
    bay = datetime(2026, 7, 1, 17, 30, tzinfo=NY)
    kenh.dung_nen(cfg, bay, nhuong=lambda: True)
    h = sorted(x["gio_dang"] for x in trang_thai.mo(cfg).hang_doi())
    assert h == ["2026-07-02T15:00:00Z", "2026-07-03T15:00:00Z"]


def test_tap_hong_ba_lan_thi_bo_qua(cfg, lam_gia):
    lam_gia.hong = {1}
    bay = datetime(2026, 12, 17, 17, 30, tzinfo=NY)
    tt = trang_thai.mo(cfg)
    assert kenh.dung_nen(cfg, bay, nhuong=lambda: True) == [] and tt.lay_tien_do("tap")["tap"] == 0
    kenh.dung_nen(cfg, bay, nhuong=lambda: True)
    assert kenh.dung_nen(cfg, bay, nhuong=lambda: True) == [2]                    # tập 1 bị bỏ qua nhưng vẫn tính một lượt của lần dựng này
    assert tt.lay_tien_do("tap") == {"tap": 2, "meta": {"bo_qua": [1]}} and lam_gia.goi == [1, 1, 1, 2]


def test_het_danh_sach_thi_dung(cfg, lam_gia):
    trang_thai.mo(cfg).dat_tien_do("tap", len(tap.danh_sach()))
    assert kenh.dung_nen(cfg, nhuong=lambda: True) == []


def test_nhuong_uu_tien_duoc_goi_giua_cac_buoc(cfg, monkeypatch):
    goi = []
    monkeypatch.setattr(kenh.hinh, "lay_anh", lambda *a, **k: goi.append("anh") or [])
    monkeypatch.setattr(kenh.dung, "tao_thumbnail", lambda *a, **k: Path("t.jpg"))
    monkeypatch.setattr(kenh.dung, "dung_dai", lambda *a, **k: {"video": Path("v.mp4"), "thoi_luong": 700, "moc": []})
    kenh.dung_tap(cfg, tap.lay(1), kb_gia(), tu_lieu(), Path("."), lambda: goi.append("nhuong"))
    assert goi == ["nhuong", "anh"]


def test_dang_ky_va_lich():
    assert dang_ky.da_cai("sach_kinh_dien") and dang_ky.nap("sach_kinh_dien") is kenh
    c = cau_hinh.doc("kenh_sach_kinh_dien")
    dv = lich.sinh_don_vi(c)
    assert not any("san-tin" in x for x in dv) and any("dung-nen.timer" in x for x in dv)
    tm = next(v for k, v in dv.items() if k.endswith("dung-nen.timer"))
    assert "17:30" in tm and "America/New_York" in tm
    sv = next(v for k, v in dv.items() if k.endswith("dung-nen.service"))
    assert "Nice=19" in sv and "IOSchedulingClass=idle" in sv
    assert c["youtube"]["gio_dang"] == ["11:00"] and c["youtube"]["mui_gio"] == "America/New_York" and c["youtube"]["danh_muc"] == "27"
    assert c["lich"]["san_tin_bat"] is False and lich.kiem_tra_cu_phap(c) == [] 
