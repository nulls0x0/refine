# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Release numbers and the checked ranges: ``">=3.0,<4.0"``."""

from __future__ import annotations

import operator
import re

Release = tuple[int, ...]

_OPS = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt, "==": operator.eq}
_PART = re.compile(r"^\s*(>=|<=|==|>|<)\s*(\d+(?:\.\d+)*)\s*$")


def release(text: str) -> Release:
    if not re.fullmatch(r"\d+(?:\.\d+)*", text):
        raise ValueError(f"not a release number: {text!r}")
    return tuple(int(p) for p in text.split("."))


def show(value: Release) -> str:
    return ".".join(str(p) for p in value)


def parse(text: str) -> list[tuple[str, Release]]:
    parts = []
    for piece in text.split(","):
        match = _PART.match(piece)
        if not match:
            raise ValueError(f"not a range: {text!r}")
        parts.append((match.group(1), release(match.group(2))))
    return parts


def _padded(a: Release, b: Release) -> tuple[Release, Release]:
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)), b + (0,) * (width - len(b))


def contains(text: str, value: Release) -> bool:
    for op, bound in parse(text):
        left, right = _padded(value, bound)
        if not _OPS[op](left, right):
            return False
    return True
