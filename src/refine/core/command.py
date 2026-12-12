# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""What Steam's ``%command%`` and environment say about the game being started."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import PurePosixPath


def game_id(environ: Mapping[str, str]) -> str | None:
    """The game's ID as Refine files it: the Steam app ID, or a shortcut's ID.

    A shortcut's ``SteamGameId`` is its 64-bit game ID, whose upper 32 bits are
    the shortcut's ``appid`` (the ID its compatdata folder uses)."""
    raw = environ.get("SteamGameId", "")
    if raw.isdigit() and int(raw) >= 2**32:
        return str(int(raw) >> 32)
    for name in ("SteamAppId", "SteamGameId", "STEAM_COMPAT_APP_ID"):
        value = environ.get(name, "")
        if value.isdigit() and value != "0":
            return value
    return None


def proton_dir(argv: Sequence[str]) -> PurePosixPath | None:
    """The folder of the ``proton`` script in Steam's command; None for a native game."""
    for arg in argv:
        path = PurePosixPath(arg)
        if path.name == "proton" and path.is_absolute():
            return path.parent
    return None
