import os
import sys
from pathlib import Path

import pytest

GOC_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GOC_REPO))
MODEL_MAC_DINH = "/home/claude/wt/chung/models"


@pytest.fixture(autouse=True)
def moi_truong(tmp_path, monkeypatch):
    """Dữ liệu/khoá riêng mỗi test; LLM giả; không dùng mạng thật (test tự mock)."""
    monkeypatch.setenv("KENH_GOC", str(tmp_path / "goc"))
    monkeypatch.setenv("KENH_KHOA_DIR", str(tmp_path / "khoa"))
    monkeypatch.setenv("KENH_LLM_GIA", "1")
    if "KENH_MODEL_DIR" not in os.environ and Path(MODEL_MAC_DINH, "kokoro-v1.0.onnx").exists():
        monkeypatch.setenv("KENH_MODEL_DIR", MODEL_MAC_DINH)
    from kenh_chung import ollama
    ollama.dat_phan_hoi_gia([])
    yield
    ollama.dat_phan_hoi_gia([])


@pytest.fixture
def cfg():
    from kenh_chung import cau_hinh
    c = cau_hinh.doc("kenh_trai_dat")
    c["chung"]["email_lien_he"] = "test@example.com"
    return c
