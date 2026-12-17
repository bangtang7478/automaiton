import pytest

from kenh_chung import ollama


def test_gia_mac_dinh(cfg):
    with ollama.ollama(cfg) as url:
        assert url.startswith("http")
        assert ollama.sinh(cfg, "hi") == "(văn bản giả)"
        assert ollama.sinh_json(cfg, "hi") == {"gia": True}


def test_gia_hang_doi(cfg):
    ollama.dat_phan_hoi_gia([{"tieu_de": "A"}, lambda p: p.upper(), "x"])
    assert ollama.sinh_json(cfg, "p") == {"tieu_de": "A"}
    assert ollama.sinh(cfg, "abc") == "ABC"
    assert ollama.sinh(cfg, "p") == "x"
    ollama.dat_phan_hoi_gia([])


def test_gia_bien_moi_truong(cfg, monkeypatch):
    monkeypatch.setenv("KENH_LLM_GIA_TRA", '{"a": 1}')
    assert ollama.sinh_json(cfg, "p") == {"a": 1}


def test_parse_json():
    assert ollama.parse_json('```json\n{"a": 2}\n```') == {"a": 2}
    assert ollama.parse_json('Đây: {"a": 3} xong') == {"a": 3}
    with pytest.raises(ValueError):
        ollama.parse_json("không phải json")


def test_sinh_json_thu_lai(cfg):
    def hong(_p):
        raise ValueError("hỏng")
    ollama.dat_phan_hoi_gia([hong, {"ok": True}])
    assert ollama.sinh_json(cfg, "p") == {"ok": True}
    ollama.dat_phan_hoi_gia([])


def test_that_goi_http(cfg, monkeypatch):
    monkeypatch.delenv("KENH_LLM_GIA")
    gui = {}

    class R:
        def raise_for_status(self): pass
        def json(self): return {"response": '{"x": 1}'}

    def post(url, json=None, timeout=None):
        gui.update(url=url, body=json)
        return R()
    monkeypatch.setattr(ollama.requests, "post", post)
    assert ollama.sinh(cfg, "p", "sys", json_mode=True) == {"x": 1}
    assert gui["url"].endswith("/api/generate") and gui["body"]["format"] == "json" and gui["body"]["system"] == "sys"
    assert gui["body"]["stream"] is False


def test_thu_lai_khi_ollama_loi_500(cfg, monkeypatch):
    import requests
    from kenh_chung import ollama
    monkeypatch.setenv("KENH_LLM_GIA", "0")
    monkeypatch.setattr(ollama.time, "sleep", lambda s: None)
    goi = []

    class R:
        def __init__(self, ma):
            self.status_code = ma

        def raise_for_status(self):
            if self.status_code >= 400:
                raise requests.HTTPError("lỗi", response=self)

        def json(self):
            return {"response": "xong"}
    monkeypatch.setattr(ollama.requests, "post", lambda *a, **k: goi.append(1) or R(500 if len(goi) < 2 else 200))
    assert ollama.sinh(cfg, "x") == "xong" and len(goi) == 2
