"""Vẽ nhân vật chính bằng AI chạy trên CPU (diffusers + sd-turbo), miễn phí.

Mọi lỗi (thiếu thư viện, hết RAM, không tải được model) chỉ ghi cảnh báo và trả None
để thumbnail dùng bố cục dự phòng.
"""
from __future__ import annotations

import gc
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

MODEL_MAC_DINH = "stabilityai/sd-turbo"
SO_BUOC_MAC_DINH = 4
PHONG_CACH = (
    "cinematic portrait, East Asian Vietnamese person, dramatic emotional expression, "
    "soft rim light, high detail, upper body, centered, dark moody background"
)


def ghep_prompt(prompt: str) -> str:
    return f"{prompt.strip().rstrip(',.')}, {PHONG_CACH}"


def ve_nhan_vat(prompt: str, ra: Path, cfg) -> Path | None:
    """Vẽ ảnh 512x512 lưu vào `ra`; trả None nếu có bất kỳ lỗi nào."""
    pipe = None
    try:
        import torch  # import trong hàm: máy không cài vẫn chạy được phần còn lại
        from diffusers import AutoPipelineForText2Image

        tt = cfg.get("thumbnail", {})
        model = tt.get("model_ve", MODEL_MAC_DINH)
        so_buoc = int(tt.get("so_buoc_ve", SO_BUOC_MAC_DINH))
        torch.set_num_threads(os.cpu_count() or 1)
        logger.info("Vẽ nhân vật bằng %s (%d bước, CPU)", model, so_buoc)
        pipe = AutoPipelineForText2Image.from_pretrained(model, torch_dtype=torch.float32)
        pipe = pipe.to("cpu")
        with torch.inference_mode():
            anh = pipe(
                prompt=ghep_prompt(prompt),
                num_inference_steps=so_buoc,
                guidance_scale=0.0,
                width=512,
                height=512,
            ).images[0]
        ra = Path(ra)
        ra.parent.mkdir(parents=True, exist_ok=True)
        anh.save(ra)
        return ra
    except Exception as e:  # noqa: BLE001 - mọi lỗi đều phải rơi về dự phòng
        logger.warning("Không vẽ được nhân vật bằng AI (%s: %s); dùng bố cục không nhân vật", type(e).__name__, e)
        return None
    finally:
        try:
            del pipe
            gc.collect()
        except Exception:  # noqa: BLE001
            pass
