"""Nạp font từ file cho cairo qua FreeType (không cần cài font vào hệ thống)."""
from __future__ import annotations

import ctypes
import ctypes.util
from functools import lru_cache
from pathlib import Path

import cairocffi as cairo

_giu = []


@lru_cache(maxsize=8)
def mat_chu(duong_dan: str | Path):
    ft = ctypes.CDLL(ctypes.util.find_library("freetype") or "libfreetype.so.6")
    cr = ctypes.CDLL(ctypes.util.find_library("cairo") or "libcairo.so.2")
    lib, face = ctypes.c_void_p(), ctypes.c_void_p()
    if ft.FT_Init_FreeType(ctypes.byref(lib)) or ft.FT_New_Face(lib, str(duong_dan).encode(), 0, ctypes.byref(face)):
        raise RuntimeError(f"Không mở được font {duong_dan}")
    cr.cairo_ft_font_face_create_for_ft_face.restype = ctypes.c_void_p
    cr.cairo_ft_font_face_create_for_ft_face.argtypes = [ctypes.c_void_p, ctypes.c_int]
    p = cr.cairo_ft_font_face_create_for_ft_face(face, 0)
    _giu.append((lib, face))
    return cairo.FontFace._from_pointer(cairo.ffi.cast("cairo_font_face_t *", p), incref=False)
