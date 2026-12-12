# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""After the game exits: read the layers' logs, update the game's record, fill in the report."""

from __future__ import annotations

from pathlib import Path

from refine.adapters.proc import Scanner
from refine.adapters.store import Store
from refine.core import detect
from refine.core.plan import API_NAMES, api_list
from refine.core.report import Report

MAX_LOG = 4 * 1024 * 1024      # read at most this much of one log


def read_text(path: Path) -> str | None:
    try:
        with open(path, "rb") as handle:
            return handle.read(MAX_LOG).decode(errors="replace").replace("\r\n", "\n")   # Wine writes CRLF
    except OSError:
        return None


def record(run: Path, proton: bool, scanner: Scanner | None, store: Store, state_file: Path,
           report: Report) -> None:
    logs = {}
    folder = run / "dxvk"
    if folder.is_dir():
        for path in sorted(folder.glob("*.log")):
            text = read_text(path)
            if text is not None:
                logs[path.name] = text
    found = detect.Detection()
    detect.from_logs(logs, read_text(run / "vkd3d.log"), found)
    programs = scanner.programs if scanner is not None else {}
    game_logs = [n for n in logs if not detect.is_helper(n.rsplit("_", 1)[0])]
    detect.finish(found, programs, proton, bool(game_logs))

    state, dropped = detect.update_record(store.read(state_file).data, found)
    if state is not None and (found.apis or found.programs):
        store.write(state_file, state)

    report.detected = dict(found.apis)
    report.programs = [p.to_toml() for p in found.programs]
    report.dxvk_used = found.dxvk_build
    report.vkd3d_used = found.vkd3d_build
    report.notes += found.notes
    check_vkbasalt(report, found.programs)
    new = sorted(set(found.apis) - set(report.apis))
    if new and report.apis:
        report.notes.append(f"{api_list(set(new))} seen for the first time: its settings apply from the next launch.")
    if dropped:
        report.notes.append(f"{api_list(set(dropped))} not seen for {detect.DROP_AFTER} launches, so it's no "
                            "longer counted.")
    if report.apis_by_hand and set(found.apis) != set(report.apis):
        shown = ", ".join(API_NAMES.get(a, a) for a in sorted(found.apis)) or "nothing"
        report.notes.append(f"APIs are set by hand; detection saw {shown}.")


def check_vkbasalt(report: Report, programs: list[detect.Program]) -> None:
    """Exactly the intended vkBasalt, and it loaded. Otherwise the game turns amber. Only when Refine
    planned effects: without them it leaves the user's own vkBasalt setup alone."""
    if not report.vkbasalt:
        return
    intended = set(report.vkbasalt.get("libraries", []))
    loaded = {path: p.name for p in programs for path in p.vkbasalt}
    other = {path: name for path, name in loaded.items() if path not in intended}
    if other:
        path, name = next(iter(sorted(other.items())))
        reason = f"{name} loaded a vkBasalt Refine didn't choose ({path})"
        report.skipped.append({"setting": "vkbasalt", "reason": reason, "severity": "warn"})
    elif intended and programs and not loaded:
        reason = f"the intended vkBasalt ({report.vkbasalt.get('copy', '')}) didn't load in any of the game's programs"
        report.skipped.append({"setting": "vkbasalt", "reason": reason, "severity": "warn"})
