import multiprocessing as mp
import os
import time

from kenh_chung import khoa


def _giu(ten, san, thoat):
    with khoa.uu_tien(ten):
        san.set()
        thoat.wait(20)


def test_nhuong_khi_co_uu_tien_khac():
    san, thoat = mp.Event(), mp.Event()
    p = mp.get_context("fork").Process(target=_giu, args=("tin_khoa_hoc", san, thoat))
    p.start()
    try:
        assert san.wait(10)
        assert khoa.ten_dang_giu() == ["tin_khoa_hoc"]
        assert khoa.nhuong_uu_tien(toi_da_cho=0.3, chu_ky=0.1) is False
        thoat.set()
        p.join(10)
        assert khoa.nhuong_uu_tien(toi_da_cho=3, chu_ky=0.1) is True
        assert khoa.ten_dang_giu() == []
    finally:
        thoat.set()
        p.join(5)


def test_khoa_cua_chinh_minh_khong_chan_minh():
    with khoa.uu_tien("a"):
        assert khoa.ten_dang_giu() == ["a"]
        assert khoa.nhuong_uu_tien(toi_da_cho=0.2, chu_ky=0.05) is True


def test_khong_cho_khi_bi_giu():
    san, thoat = mp.Event(), mp.Event()
    p = mp.get_context("fork").Process(target=_giu, args=("x", san, thoat))
    p.start()
    try:
        assert san.wait(10)
        import pytest
        with pytest.raises(BlockingIOError):
            with khoa.uu_tien("x", cho=False):
                pass
    finally:
        thoat.set()
        p.join(5)


def test_ha_uu_tien():
    pid = os.fork()
    if pid == 0:
        r = khoa.ha_uu_tien_tien_trinh()
        os._exit(0 if r["nice"] == 19 else 1)
    _, st = os.waitpid(pid, 0)
    assert os.WEXITSTATUS(st) == 0
