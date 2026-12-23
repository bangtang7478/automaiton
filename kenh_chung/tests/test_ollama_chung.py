import threading
import time

from kenh_chung import ollama


def test_kenh_khac_con_dung_thi_khong_tat(monkeypatch, tmp_path):
    monkeypatch.setenv("KENH_KHOA_DIR", str(tmp_path))
    monkeypatch.delenv("KENH_LLM_GIA", raising=False)
    tt = {"chay": False, "bat": 0, "tat": 0}
    monkeypatch.setattr(ollama, "dang_chay", lambda url: tt["chay"])
    monkeypatch.setattr(ollama.shutil, "which", lambda x: "/usr/bin/" + x)
    monkeypatch.setattr(ollama, "_dam_bao_model", lambda url, m: None)

    def bat(url):
        tt["chay"] = True; tt["bat"] += 1
        ollama._dau().write_text("systemd")

    def tat():
        if ollama._dau().exists():
            tt["chay"] = False; tt["tat"] += 1; ollama._dau().unlink()
    monkeypatch.setattr(ollama, "_bat", bat)
    monkeypatch.setattr(ollama, "_tat", tat)
    cfg = {"ollama": {"url": "http://127.0.0.1:11434", "model": "m"}}
    a_vao, b_vao, a_ra = threading.Event(), threading.Event(), threading.Event()
    trong_b = []

    def kenh_a():
        with ollama.ollama(cfg):
            a_vao.set(); b_vao.wait(5)
        a_ra.set()

    def kenh_b():
        a_vao.wait(5)
        with ollama.ollama(cfg):
            b_vao.set(); a_ra.wait(5); time.sleep(.05)
            trong_b.append(tt["chay"])               # A xong rồi mà Ollama vẫn phải còn
    ta, tb = threading.Thread(target=kenh_a), threading.Thread(target=kenh_b)
    ta.start(); tb.start(); ta.join(10); tb.join(10)
    assert trong_b == [True]
    assert tt["bat"] == 1 and tt["tat"] == 1 and tt["chay"] is False    # kênh ra cuối cùng mới tắt


def test_khong_tat_ollama_he_thong(monkeypatch, tmp_path):
    monkeypatch.setenv("KENH_KHOA_DIR", str(tmp_path))
    monkeypatch.delenv("KENH_LLM_GIA", raising=False)
    monkeypatch.setattr(ollama, "dang_chay", lambda url: True)
    monkeypatch.setattr(ollama, "_dam_bao_model", lambda url, m: None)
    goi = []
    monkeypatch.setattr(ollama.subprocess, "run", lambda *a, **k: goi.append(a))
    with ollama.ollama({"ollama": {"url": "http://x", "model": "m"}}):
        pass
    assert goi == []                                  # không có file dấu: Ollama của hệ thống, để nguyên
