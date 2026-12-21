import os
import sys
from pathlib import Path

import pytest

GOC_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GOC_REPO))
MODEL_MAC_DINH = "/home/claude/lam/chaycn/goc/models"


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
    c = cau_hinh.doc("kenh_tai_chinh")
    c["chung"]["email_lien_he"] = "test@example.com"
    return c


@pytest.fixture(scope="session")
def co_kokoro():
    from kenh_chung import giong_doc
    if "KENH_MODEL_DIR" not in os.environ and Path(MODEL_MAC_DINH, "kokoro-v1.0.onnx").exists():
        os.environ["KENH_MODEL_DIR"] = MODEL_MAC_DINH
    try:
        giong_doc.dam_bao_model_kokoro()
        return True
    except Exception:
        return False


@pytest.fixture
def can_kokoro(co_kokoro):
    if not co_kokoro:
        pytest.skip("Không có model Kokoro")


@pytest.fixture(autouse=True)
def gioi_han_cu(monkeypatch):
    """Kịch bản mẫu trong test là bản ngắn; độ dài thật kiểm ở test_short_du_dai."""
    from kenh_tai_chinh import kich_ban
    monkeypatch.setattr(kich_ban, "SO_CAU", {"meo": (4, 13), "tin": (4, 12)})
    monkeypatch.setattr(kich_ban, "SO_TU", (24, 230))
