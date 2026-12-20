import os
import sys
from pathlib import Path

import pytest

GOC_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GOC_REPO))
UNG_VIEN_MODEL = ["/home/claude/video5/models", "/home/claude/wt/chung/models", str(GOC_REPO / "models")]


def _thu_muc_model() -> str | None:
    return next((d for d in UNG_VIEN_MODEL if Path(d, "kokoro-v1.0.onnx").exists()), None)


@pytest.fixture(autouse=True)
def moi_truong(tmp_path, monkeypatch):
    """Dữ liệu/khoá riêng mỗi test; LLM giả; không dùng mạng thật (test tự mock)."""
    monkeypatch.setenv("KENH_GOC", str(tmp_path / "goc"))
    monkeypatch.setenv("KENH_KHOA_DIR", str(tmp_path / "khoa"))
    monkeypatch.setenv("KENH_LLM_GIA", "1")
    if "KENH_MODEL_DIR" not in os.environ and _thu_muc_model():
        monkeypatch.setenv("KENH_MODEL_DIR", _thu_muc_model())
    from kenh_chung import ollama
    ollama.dat_phan_hoi_gia([])
    yield
    ollama.dat_phan_hoi_gia([])


@pytest.fixture
def cfg():
    from kenh_chung import cau_hinh
    c = cau_hinh.doc("kenh_sach_kinh_dien")
    c["chung"]["email_lien_he"] = "test@example.com"
    return c


@pytest.fixture(scope="session")
def co_kokoro():
    from kenh_chung import giong_doc
    if "KENH_MODEL_DIR" not in os.environ and _thu_muc_model():
        os.environ["KENH_MODEL_DIR"] = _thu_muc_model()
    try:
        giong_doc.dam_bao_model_kokoro()
        return True
    except Exception:
        return False


@pytest.fixture
def can_kokoro(co_kokoro):
    if not co_kokoro:
        pytest.skip("Không có model Kokoro")
