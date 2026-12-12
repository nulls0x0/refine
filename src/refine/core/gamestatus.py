# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""A game's line in the list: its mark and status.

Pure: from the game's launch options, Refine's record of turning it on, any
waiting change, and its last launch report.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from refine.core import launchopts
from refine.core.plan import API_NAMES

OK, WARN, BAD = "ok", "warn", "bad"


@dataclass(frozen=True)
class Status:
    on: bool          # Refine starts the game (or will, once a waiting change is made)
    mark: str
    text: str
    pending: str = ""  # "on" or "off" while a change waits for Steam to close


def after_launch(last: dict[str, Any] | None) -> Status:
    """An on game's status from its last launch report."""
    if last is None or last.get("outcome") == "detect":
        return Status(True, WARN, "launch once to detect")
    if last.get("outcome") == "detected":
        names = ", ".join(API_NAMES.get(a, a) for a in sorted(last.get("detected", {}))) or "the API"
        return Status(True, WARN, f"detected {names}: settings apply from the next launch")
    if last.get("outcome") == "without-refine":
        return Status(True, BAD, f"the last launch ran without Refine: {last.get('error', 'see the report')}")
    skipped = [s for s in last.get("skipped", []) if isinstance(s, dict)]
    for severity in (BAD, WARN):
        first = next((s for s in skipped if s.get("severity") == severity), None)
        if first is not None:
            more = len([s for s in skipped if s.get("severity") in (BAD, WARN)]) - 1
            text = f"{first.get('setting', '')}: {first.get('reason', '')}" + (f" (and {more} more)" if more else "")
            return Status(True, severity, text)
    return Status(True, OK, "applied")


def epic_status(on: bool, hooked: bool, last: dict[str, Any] | None = None) -> Status:
    """A game from Epic's launcher: turned on in Refine, and whether Refine's hook is in place."""
    if not on:
        return Status(False, OK, "off")
    if not hooked:
        return Status(False, BAD, "Refine's hook for Epic games was removed")
    if last is not None and last.get("outcome") == "detect" and "process" not in last:    # over, and no wiser
        return Status(True, WARN, "couldn't tell its graphics API: set it with P in its settings")
    return after_launch(last)


def status(options: str, original_recorded: bool, pending: str, steam_open: bool,
           last: dict[str, Any] | None = None) -> Status:
    """``original_recorded``: Refine turned the game on (it kept the options it found).
    ``pending``: "on", "off" or "" for a change waiting to be written.
    ``last``: the game's last launch report."""
    if pending:
        wait = "Steam is open: changes wait until it closes" if steam_open else "a change is waiting: Apply now"
        word = "Turning on" if pending == "on" else "Turning off"
        return Status(pending == "on", WARN, f"{word}. {wait[0].upper()}{wait[1:]}", pending)
    if launchopts.contains(options):
        return after_launch(last)
    if original_recorded:
        return Status(False, BAD, "refine-run was removed from the launch options in Steam")
    return Status(False, OK, "off")
