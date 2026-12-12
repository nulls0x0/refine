# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""The Start menu's "Refine": a user-level desktop entry.

Refine runs as the user, so its entry lives in ``~/.local/share/applications``
(Respec's is system-wide). It runs the checkout's ``open-refine``, which opens
the KDE app (or the terminal app in Konsole, without PySide6), and shows the
checkout's icon. Written at each start when missing or different, so a moved
checkout is followed.
"""

from __future__ import annotations

from refine.adapters.files import Files
from refine.core.paths import Paths


def quoted(path: str) -> str:
    """An Exec argument, quoted as the desktop entry specification asks."""
    escaped = path.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
    return f'"{escaped}"'.replace("%", "%%")


def escaped(value: str) -> str:
    """A plain string value (Icon, say): only a backslash is special in one."""
    return value.replace("\\", "\\\\")


def entry(paths: Paths) -> str:
    return "\n".join([
        "# Written by Refine at each start; it follows the checkout.",
        "[Desktop Entry]",
        "Type=Application",
        "Name=Refine",
        "Comment=Per-game graphics tweaks for Steam games",
        f"Exec={quoted(str(paths.checkout / 'open-refine'))}",
        f"Icon={escaped(str(paths.icon))}",
        "Terminal=false",
        "Categories=Game;Settings;",
        "Keywords=sharpen;vkbasalt;dxvk;vkd3d;steam;proton;",
        "",
    ])


def install(files: Files, paths: Paths) -> bool:
    """Write the entry when missing or different. Returns True when it changed."""
    text = entry(paths)
    if files.read(paths.desktop_entry) == text:
        return False
    files.write(paths.desktop_entry, text)
    return True
