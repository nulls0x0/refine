# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Release numbers from Proton's version files and libraries. Pure."""

from __future__ import annotations

import re
from dataclasses import dataclass

from refine.core.ranges import Release

_DESCRIBE = re.compile(rb"v(\d+)\.(\d+)(?:\.(\d+))?-\d+-g([0-9a-f]{7,40})")


@dataclass(frozen=True)
class Build:
    commit: str        # the full hash from the version file
    describe: str      # what's in brackets: "v3.2-11-ga541938e3", "vkd3d-1.1-5788-g020fc9441"


def proton_release(text: str) -> str:
    """``1796087067 GE-Proton11-16`` -> ``GE-Proton11-16``."""
    parts = text.split()
    return parts[-1] if parts else ""


def build(text: str) -> Build | None:
    """``<hash> dxvk (v3.2-11-ga541938e3)`` -> Build(hash, describe)."""
    match = re.match(r"\s*([0-9a-f]{7,40})\s+\S+\s+\((\S+)\)", text)
    return Build(match.group(1), match.group(2)) if match else None


def dxvk_release(describe: str) -> Release | None:
    """``v3.2-11-ga541938e3`` -> (3, 2); ``v3.1.1-240-g…`` -> (3, 1, 1)."""
    match = re.match(r"v(\d+(?:\.\d+)*)(?:-|$)", describe)
    return tuple(int(p) for p in match.group(1).split(".")) if match else None


def embedded_release(data: bytes, commit: str) -> Release | None:
    """The release vkd3d-proton names inside its own library, when it does (GE-Proton's
    ``v3.1-102-g020fc9441-GE-Proton``): only a ``git describe`` for this build's commit counts."""
    for match in _DESCRIBE.finditer(data):
        if commit.startswith(match.group(4).decode()):
            return tuple(int(p) for p in match.groups()[:3] if p is not None)
    return None
