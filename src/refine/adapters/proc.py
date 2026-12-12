# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""The game's processes in /proc.

The game's programs run in Steam Linux Runtime's container but in the host's
PID namespace, so they're found by the game's ``SteamGameId`` (or
``SteamAppId``) in ``/proc/<pid>/environ``, readable as the same user.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from refine.core.detect import Program, merge, sample

EPIC = b"/com.epicgames.eglv2/compat/compatdata/"


def marker(environ: Mapping[str, str]) -> bytes | None:
    """The environment entry every process of this game carries."""
    for name in ("SteamGameId", "SteamAppId"):
        value = environ.get(name, "")
        if value and value != "0":
            return f"{name}={value}".encode()
    return None


def ancestors(proc: Path, pid: int) -> set[int]:
    """``pid`` and every process above it: they carry the game's variables too, and wait for us."""
    out = set()
    while pid > 1 and pid not in out:
        out.add(pid)
        try:
            stat = (proc / str(pid) / "stat").read_text()
            pid = int(stat.rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            break
    return out


class Scanner:
    def __init__(self, entry: bytes, proc: Path = Path("/proc"), me: int | None = None) -> None:
        self.entry = entry
        self.proc = proc
        self.skip = ancestors(proc, os.getpid() if me is None else me)
        self.seen: dict[str, bool] = {}            # pid -> one of the game's
        self.programs: dict[str, Program] = {}

    def _ours(self, pid: str) -> bool:
        known = self.seen.get(pid)
        if known is None:
            try:
                environ = (self.proc / pid / "environ").read_bytes()
            except OSError:
                return False          # gone, or not this user's: try again next time
            entries = environ.split(b"\0")
            # A game Epic's launcher started is watched on its own account or, with an anti-cheat, not
            # at all: not through a Steam entry that started the launcher.
            epic = any(e.startswith(b"STEAM_COMPAT_DATA_PATH=") and EPIC in e and e != self.entry for e in entries)
            known = self.entry in entries and not epic
            self.seen[pid] = known
        return known

    def scan(self) -> None:
        try:
            pids = [p.name for p in self.proc.iterdir() if p.name.isdigit()]
        except OSError:
            return
        for pid in pids:
            if int(pid) in self.skip or not self._ours(pid):
                continue
            folder = self.proc / pid
            try:
                exe = os.readlink(folder / "exe")
                cmdline = [a.decode(errors="replace") for a in (folder / "cmdline").read_bytes().split(b"\0") if a]
                mapped = {line.split(None, 5)[5] for line in (folder / "maps").read_text(errors="replace")
                          .splitlines() if len(line.split(None, 5)) == 6}
            except OSError:
                continue
            program = sample(exe, cmdline, mapped)
            if program is not None:
                merge(self.programs, program)
