import pytest

from kenh_chung import ollama, trang_thai
from kenh_tin_khoa_hoc import kich_ban

from .ham import FRASES, NGUON, kb_tot  # noqa: F401


def tin():
    return {"tieu_de": "Twin Cyclones, Opposite Spin", "url": "u", "van_ban": NGUON}


def test_dat_yeu_cau_dung_ngay_dau_tien(cfg):
    ollama.dat_phan_hoi_gia([kb_tot(18)])
    kb = kich_ban.viet_muc(cfg, tin(), NGUON, 125, kich_ban.MO_DAU[0], "short")
    assert kb and kb["title"].startswith("Twin") and kich_ban.dem_tu(kb) >= cfg["short"]["tu_toi_thieu"]


def test_sai_du_kien_viet_lai_roi_dat(cfg):
    sai = kb_tot(18, " and Hurricane Zelda reached 999 kilometers")
    prompts = []
    ollama.dat_phan_hoi_gia([lambda p: prompts.append(p) or sai, lambda p: prompts.append(p) or kb_tot(18)])
    kb = kich_ban.viet_muc(cfg, tin(), NGUON, 125, kich_ban.MO_DAU[0], "short")
    assert kb is not None and len(prompts) == 2
    assert "REJECTED" in prompts[1] and "999" in prompts[1]  # lỗi được đưa vào prompt viết lại


def test_sai_mai_thi_bo_tin_sau_toi_da_2_lan_viet_lai(cfg):
    sai = kb_tot(18, " and Hurricane Zelda reached 999 kilometers")
    dem = []
    ollama.dat_phan_hoi_gia([lambda p: dem.append(1) or sai] * 10)
    assert kich_ban.viet_muc(cfg, tin(), NGUON, 125, kich_ban.MO_DAU[0], "short") is None
    assert len(dem) == 3  # 1 lần viết + tối đa 2 lần viết lại


def test_so_tu_ngoai_khoang_bi_viet_lai(cfg):
    ngan = kb_tot(5)
    ollama.dat_phan_hoi_gia([ngan, kb_tot(18)])
    kb = kich_ban.viet_muc(cfg, tin(), NGUON, 125, kich_ban.MO_DAU[0], "short")
    assert kb and kich_ban.dem_tu(kb) >= cfg["short"]["tu_toi_thieu"]


def test_json_hong_duoc_thu_lai(cfg):
    ollama.dat_phan_hoi_gia(["khong phai json"] * 3 + [kb_tot(18)])
    # sinh_json thử 3 lần -> ValueError -> viet_muc coi là lần hỏng và viết lại
    kb = kich_ban.viet_muc(cfg, tin(), NGUON, 125, kich_ban.MO_DAU[0], "short")
    assert kb is None or kb["title"]


def test_thieu_muc_bat_buoc():
    with pytest.raises(ValueError):
        kich_ban._chuan({"title": "x", "hook": ["a."], "what_happened": [], "why_it_matters": ["b."]})


def test_chuan_cat_cau_dai():
    cau = ("One two three four five six seven eight nine ten eleven twelve thirteen, " * 5).strip(", ") + "."
    kb = kich_ban._chuan({"title": "t", "hook": [cau], "what_happened": ["a."], "why_it_matters": ["b."]})
    assert all(len(c) <= 230 for c in kb["hook"]) and len(kb["hook"]) > 1


def test_mo_dau_xoay_vong_khong_lap(cfg):
    tt = trang_thai.mo(cfg)
    ds = [kich_ban.chon_mo_dau(tt)[0] for _ in range(len(kich_ban.MO_DAU) + 2)]
    assert ds[:len(kich_ban.MO_DAU)] == list(range(len(kich_ban.MO_DAU)))
    assert all(a != b for a, b in zip(ds, ds[1:]))


def test_khung_ban_tin_kiem_dinh_ngay_va_ten(cfg):
    tieu_de = ["Twin cyclones spin in opposite directions", "NASA volunteers reach 1000 papers"]
    tot = {"mo_dau": ["Welcome to Space, Earth and Science News for December 11.", "Today: twin cyclones and NASA volunteers."],
           "ket": ["Thanks for watching.", "Subscribe and come back tomorrow."]}
    sai = {"mo_dau": ["Welcome. Today astronaut Jane Doe flew 500 days."], "ket": ["Bye."]}
    ollama.dat_phan_hoi_gia([sai, tot])
    kb = kich_ban.viet_khung_ban_tin(cfg, tieu_de, "December 11", kich_ban.MO_DAU[0])
    assert kb and "Jane" not in " ".join(kb["mo_dau"])
    ollama.dat_phan_hoi_gia([sai, sai, sai])
    assert kich_ban.viet_khung_ban_tin(cfg, tieu_de, "December 11", kich_ban.MO_DAU[0]) is None


def test_prompt_chua_quy_tac_chi_dung_dich_bai_nguon(cfg):
    p = kich_ban._prompt(tin(), NGUON, 125, kich_ban.MO_DAU[2], "short")
    assert "ONLY facts" in kich_ban.HE_THONG and "SOURCE ARTICLE" in p and kich_ban.MO_DAU[2] in p
    assert "what_happened" in p and "why_it_matters" in p and "context" in p and "what_next" in p
