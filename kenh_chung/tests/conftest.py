import os
import sys
from pathlib import Path

import pytest

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
MODEL_MAC_DINH = "/home/claude/video5/models"


@pytest.fixture(autouse=True)
def moi_truong(tmp_path, monkeypatch):
    """Mỗi test có gốc repo, thư mục khoá riêng; LLM giả; model Kokoro dùng chung nếu có."""
    monkeypatch.setenv("KENH_GOC", str(tmp_path / "goc"))
    monkeypatch.setenv("KENH_KHOA_DIR", str(tmp_path / "khoa"))
    monkeypatch.setenv("KENH_LLM_GIA", "1")
    if "KENH_MODEL_DIR" not in os.environ and Path(MODEL_MAC_DINH, "kokoro-v1.0.onnx").exists():
        monkeypatch.setenv("KENH_MODEL_DIR", MODEL_MAC_DINH)
    yield


@pytest.fixture
def cfg():
    from kenh_chung import cau_hinh
    return cau_hinh.doc("kenh_thu")


@pytest.fixture(scope="session")
def co_kokoro():
    """True nếu có model Kokoro (có sẵn hoặc tải được); ngược lại test giọng thật được bỏ qua."""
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
