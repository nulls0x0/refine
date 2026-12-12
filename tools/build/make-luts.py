#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Make Refine's colour-grading LUT presets as .cube files.

Run from the checkout: tools/build/make-luts.py. The output is deterministic, and
a test checks assets/luts matches it. vkBasalt reads a data line only when it
starts with a digit, with red changing fastest, which is the .cube order.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

SIZE = 17    # the grades are smooth; vkBasalt interpolates between points
LUMA = (0.2126, 0.7152, 0.0722)
RGB = tuple[float, float, float]


def clamp(v: float) -> float:
    return min(1.0, max(0.0, v))


def luma(c: RGB) -> float:
    return sum(w * v for w, v in zip(LUMA, c, strict=True))


def saturate(c: RGB, amount: float) -> RGB:
    y = luma(c)
    return tuple(y + (v - y) * amount for v in c)  # type: ignore[return-value]


def s_curve(v: float, amount: float) -> float:
    smooth = v * v * (3 - 2 * v)
    return v + (smooth - v) * amount


def warm(c: RGB) -> RGB:
    r, g, b = c
    return (r * 1.06 + 0.01, g * 1.01, b * 0.90)


def cool(c: RGB) -> RGB:
    r, g, b = c
    return (r * 0.92, g * 1.0, b * 1.07 + 0.01)


def high_contrast(c: RGB) -> RGB:
    return tuple(s_curve(v, 0.6) for v in c)  # type: ignore[return-value]


def faded(c: RGB) -> RGB:
    lifted = tuple(0.08 + v * 0.82 for v in c)
    return saturate(lifted, 0.75)  # type: ignore[arg-type]


def vivid(c: RGB) -> RGB:
    return saturate(tuple(s_curve(v, 0.2) for v in c), 1.35)  # type: ignore[arg-type]


PRESETS: dict[str, tuple[str, Callable[[RGB], RGB]]] = {
    "warm": ("Warm", warm), "cool": ("Cool", cool), "high-contrast": ("High contrast", high_contrast),
    "faded": ("Faded", faded), "vivid": ("Vivid", vivid),
}


def cube(title: str, grade: Callable[[RGB], RGB]) -> str:
    lines = [f"# Refine LUT preset: {title}. Made by tools/build/make-luts.py; don't edit by hand.",
             f'TITLE "Refine {title}"', f"LUT_3D_SIZE {SIZE}"]
    step = SIZE - 1
    for b in range(SIZE):
        for g in range(SIZE):
            for r in range(SIZE):
                out = grade((r / step, g / step, b / step))
                lines.append(" ".join(f"{clamp(v):.6f}" for v in out))
    return "\n".join(lines) + "\n"


def write(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, (title, grade) in PRESETS.items():
        (folder / f"{name}.cube").write_text(cube(title, grade))


if __name__ == "__main__":
    write(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "assets/luts")
