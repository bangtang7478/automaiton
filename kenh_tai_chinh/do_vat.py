"""Đạo cụ vẽ bằng cairo; gốc toạ độ ở tâm (ngài đêm, đồng xu)."""
from __future__ import annotations

import math

import cairocffi as cairo


def _r(c, x, y, w, h, r):
    c.new_sub_path(); c.arc(x + w - r, y + r, r, -math.pi / 2, 0); c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi); c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi); c.close_path()


def _elip(c, x, y, a, b, *m):
    c.save(); c.translate(x, y); c.scale(a, b); c.arc(0, 0, 1, 0, 7); c.restore(); c.set_source_rgba(*m) if len(m) == 4 else c.set_source_rgb(*m); c.fill()


def ngai(c, t):
    k = abs(math.sin(t * 24)) * .9 + .1
    for s in (-1, 1):
        c.save(); c.scale(s * k, 1); c.move_to(0, 0); c.curve_to(10, -24, 32, -22, 28, -4); c.curve_to(26, 8, 10, 10, 0, 4); c.close_path(); c.set_source_rgb(.80, .76, .70); c.fill_preserve()
        c.set_line_width(2); c.set_source_rgb(.45, .40, .38); c.stroke(); c.restore()
    _r(c, -3, -9, 6, 20, 3); c.set_source_rgb(.40, .34, .32); c.fill()


def dong_xu(c, r=15, lat=1.0):
    c.save(); c.scale(max(.15, abs(lat)), 1); c.arc(0, 0, r, 0, 7); c.set_source_rgb(1, .80, .25); c.fill_preserve(); c.set_line_width(3); c.set_source_rgb(.78, .50, .08); c.stroke()
    c.rectangle(-2, -r * .5, 4, r); c.fill(); c.restore()
