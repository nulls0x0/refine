# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""The startup check: Ubuntu 26.04 LTS or newer on x86_64,
Valve's Steam package and KDE Plasma.

``Facts`` are gathered by ``refine.adapters.system``; ``check`` turns them into
plain-language problems. An empty list means Refine can run.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Facts:
    release: dict[str, str]     # /etc/os-release, parsed
    machine: str                # uname -m
    steam_package: bool         # Valve's steam-launcher is installed
    plasma: bool                # KDE Plasma's session file is present


@dataclass(frozen=True)
class Problem:
    what: str
    why: str


def parse_os_release(text: str) -> dict[str, str]:
    """``KEY=value`` lines, with shell-style quotes taken off."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        out[key.strip()] = value
    return out


def version_tuple(version: str) -> tuple[int, ...] | None:
    """"26.04" -> (26, 4); None for anything that isn't numbers and dots."""
    if not re.fullmatch(r"\d+(\.\d+)*", version):
        return None
    return tuple(int(part) for part in version.split("."))


def release_ok(release: dict[str, str], table: dict[str, Any]) -> bool:
    found = version_tuple(release.get("VERSION_ID", ""))
    wanted = version_tuple(table["min_version"])
    return release.get("ID") == table["id"] and found is not None and wanted is not None and found >= wanted


def check(facts: Facts, table: dict[str, Any]) -> list[Problem]:
    problems: list[Problem] = []
    if not release_ok(facts.release, table) or facts.machine != table["arch"]:
        running = facts.release.get("PRETTY_NAME") or "an unknown system"
        problems.append(Problem(
            f"This computer runs {running} ({facts.machine}).",
            f"Refine is built for {table['name']} {table['min_version']} LTS or newer, on {table['arch']}."))
    if not facts.steam_package:
        problems.append(Problem(
            f"Valve's Steam package ({table['steam_package']}) isn't installed.",
            "Refine works with Valve's Steam package, whose files it knows. The snap and Flatpak keep "
            "Steam's files elsewhere and run games differently."))
    if not facts.plasma:
        problems.append(Problem(
            "KDE Plasma isn't installed.",
            "Refine is built and tested for the Plasma desktop and Big Picture, as Respec sets them up."))
    return problems
