import os
import sys
from pathlib import Path

import pytest

GOC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GOC))
MODEL_MAC_DINH = "/home/claude/video5/models"


@pytest.fixture(autouse=True)
def moi_truong(tmp_path, monkeypatch):
    """Mỗi test có thư mục dữ liệu riêng, khoá riêng, LLM giả; không đụng mạng thật."""
    monkeypatch.setenv("KENH_GOC", str(tmp_path / "goc"))
    monkeypatch.setenv("KENH_KHOA_DIR", str(tmp_path / "khoa"))
    monkeypatch.setenv("KENH_LLM_GIA", "1")
    if "KENH_MODEL_DIR" not in os.environ and Path(MODEL_MAC_DINH, "kokoro-v1.0.onnx").exists():
        monkeypatch.setenv("KENH_MODEL_DIR", MODEL_MAC_DINH)
    yield


@pytest.fixture
def cfg():
    from kenh_chung import cau_hinh
    c = cau_hinh.doc("kenh_tin_viet")
    c["tin"]["diem_short_toi_thieu"] = 5.0   # test điều phối không phụ thuộc vào chấm điểm
    return c


BAI_MAU = (
    "Chiều 11/12, tại Hà Nội, Thủ tướng Chính phủ Lê Minh Hưng đã ký Quyết định phê duyệt Chiến lược Ngoại giao văn hóa "
    "đến năm 2035, tầm nhìn đến năm 2045. Chiến lược đặt mục tiêu đưa văn hóa trở thành trụ cột của ngoại giao Việt Nam. "
    "Theo quyết định, đến năm 2035 có ít nhất 30 trung tâm văn hóa Việt Nam ở nước ngoài. Bộ Ngoại giao chủ trì phối hợp "
    "với Bộ Văn hóa, Thể thao và Du lịch để triển khai. Kinh phí thực hiện lấy từ ngân sách nhà nước và nguồn xã hội hóa. "
) * 3


def tin_gia(ma="baochinhphu", loai="co_quan", tieu_de="Phê duyệt Chiến lược Ngoại giao văn hóa đến năm 2035", gio_truoc=2.0,
            bay=None, url=None, nguon_ten="Báo Chính phủ", doc="Báo Chính phủ"):
    from datetime import datetime, timedelta, timezone
    bay = bay or datetime.now(timezone.utc)
    return {"tieu_de": tieu_de, "url": url or f"https://{ma}.vn/{abs(hash(tieu_de)) % 10**8}.htm", "tom_tat": tieu_de + ". Tóm tắt.",
            "ngay": (bay - timedelta(hours=gio_truoc)).strftime("%Y-%m-%dT%H:%M:%SZ"), "nguon": nguon_ten, "ma_nguon": ma,
            "loai": loai, "doc": doc}
