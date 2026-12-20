import pytest

from kenh_chung import ollama
from kenh_trai_dat import kich_ban, su_kien
from .ham import su_kien_quake


@pytest.fixture
def e():
    return su_kien_quake()


@pytest.fixture
def van(cfg, e):
    return su_kien.van_ban_nguon(cfg, e)


def tot(**kw):
    d = {"title": "Quake near Ossora, Russia", "thumb_words": "Kamchatka Quake", "hook": ["Under Kamchatka, one plate slides beneath another."],
         "why": ["The Pacific plate sinks beneath the plate to its northwest along the Kuril-Kamchatka trench.",
                 "Stress builds up as the plates grind past each other, and it is released in earthquakes.",
                 "The sinking slab also feeds the volcanoes of Kamchatka."],
         "context": ["Scientists measure the energy released by each earthquake."]}
    d.update(kw)
    return d


def test_viet_dat(cfg, e, van):
    ollama.dat_phan_hoi_gia([tot()])
    kb = kich_ban.viet_su_kien(cfg, e, van, 70, kich_ban.MO_DAU[0])
    assert kb and kb["hook"] and len(kb["why"]) == 3 and kb["thumb_words"] == "Kamchatka Quake"


def test_so_bia_bi_loai_roi_viet_lai(cfg, e, van):
    xau = tot(why=["The quake released energy equal to 40 bombs.", "The Pacific plate sinks beneath the plate to its northwest.", "Stress builds up and is released in earthquakes."])
    ollama.dat_phan_hoi_gia([xau, tot()])
    kb = kich_ban.viet_su_kien(cfg, e, van, 70, kich_ban.MO_DAU[0])
    assert kb and "40" not in " ".join(kb["why"])


def test_ten_bia_bi_loai(cfg, e, van):
    xau = tot(why=["The Nazca plate sinks beneath the continent near Lima.", "Stress builds up and is released in earthquakes.", "The slab feeds volcanoes."])
    ollama.dat_phan_hoi_gia([xau, tot()])
    assert kich_ban.viet_su_kien(cfg, e, van, 70, kich_ban.MO_DAU[0])["why"][0].startswith("The Pacific plate")


def test_thuong_vong_bi_cam(cfg, e, van):
    xau = tot(context=["The quake killed many people."])
    ollama.dat_phan_hoi_gia([xau, xau, xau])
    assert kich_ban.viet_su_kien(cfg, e, van, 70, kich_ban.MO_DAU[0]) is None


def test_thuong_vong_duoc_phep_mot_cau_neu_nguon_co(cfg, e, van):
    van2 = van + "\nOfficial report: 3 people were killed."
    kb = tot(context=["Officials reported that 3 people were killed."])
    ollama.dat_phan_hoi_gia([kb])
    assert kich_ban.viet_su_kien(cfg, e, van2, 70, kich_ban.MO_DAU[0]) is not None
    hai = tot(context=["Officials reported that 3 people were killed.", "The report said many were killed."])
    ollama.dat_phan_hoi_gia([hai, hai, hai])
    assert kich_ban.viet_su_kien(cfg, e, van2, 70, kich_ban.MO_DAU[0]) is None


def test_hook_khong_co_so(cfg, e, van):
    ollama.dat_phan_hoi_gia([tot(hook=["A magnitude 5.2 quake shook the coast."]), tot()])
    kb = kich_ban.viet_su_kien(cfg, e, van, 70, kich_ban.MO_DAU[0])
    assert kb and "5.2" not in kb["hook"][0]


def test_json_hong_roi_bo(cfg, e, van):
    ollama.dat_phan_hoi_gia([{"title": ""}, {"x": 1}, "không json"])
    assert kich_ban.viet_su_kien(cfg, e, van, 70, kich_ban.MO_DAU[0]) is None


def test_chu_de(cfg):
    cd = {"id": "x", "tieu_de": "How earthquakes happen", "nhom": "dong_dat", "url": "https://pubs.usgs.gov/gip/earthq1/how.html"}
    van = "An earthquake is the vibration of the Earth's surface that follows a release of energy in the crust. " * 30
    ollama.dat_phan_hoi_gia([{"sentences": ["An earthquake is a vibration of the Earth's surface.", "It follows a release of energy in the crust.", "Rock slips along a fault."]}])
    kb = kich_ban.viet_chu_de(cfg, cd, van, 30, "giai_thich")
    assert kb and len(kb["sentences"]) == 3
    ollama.dat_phan_hoi_gia([{"sentences": ["An earthquake in 1906 destroyed a city."] * 3}] * 3)
    assert kich_ban.viet_chu_de(cfg, cd, van, 30, "giai_thich") is None


def test_ke_hoach_cau():
    kh = kich_ban.ke_hoach_cau(170)
    assert kh["hook"] == 1 and kh["why"] >= 3 and sum(kh.values()) >= 12
