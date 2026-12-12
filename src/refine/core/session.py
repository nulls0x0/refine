# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Which session a game starts in."""

from __future__ import annotations

from collections.abc import Mapping


def big_picture(environ: Mapping[str, str]) -> bool:
    """Respec's Big Picture session sets XDG_CURRENT_DESKTOP=gamescope; gamescope sets GAMESCOPE_WAYLAND_DISPLAY."""
    desktops = environ.get("XDG_CURRENT_DESKTOP", "").lower().split(":")
    return "gamescope" in desktops or bool(environ.get("GAMESCOPE_WAYLAND_DISPLAY"))
