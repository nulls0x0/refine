# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""One launch of a game from Epic's launcher.

The protonfixes hook (``adapters/epic.py``) runs ``python -m refine.launch.epic <proton
folder> <proton's pid>`` inside GE-Proton's start-up, with the environment Epic gave.
This prints the variables to set and unset, as JSON. On any failure it exits non-zero, and the
game starts unchanged.
"""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

from refine.launch.main import checkout, log_failure

FIRST, EVERY = 1.0, 3.0        # seconds between looks at the game's programs


def changes(proton: str, pid: int, environ: dict[str, str]) -> dict:
    from refine.adapters.epic import Epic, collect, started
    from refine.adapters.files import Files
    from refine.adapters.reports import Reports
    from refine.adapters.store import Store
    from refine.adapters.system import paths_from_env
    from refine.core.report import Report
    from refine.launch.prepare import now, prepare

    none: dict = {"set": {}, "unset": []}
    paths = paths_from_env(checkout(), environ)
    store = Store(Files(paths.home))
    epic = Epic(paths, store)
    install = epic.started_by(environ)
    if install is None or not epic.is_on(install.id):
        return none
    game = install.id
    reports = Reports(paths, store)
    try:
        collect(paths, store, reports, game, starting=True)     # the last launch's logs, before they're cleared
    except Exception:  # noqa: BLE001
        log_failure(environ, f"reading {game}'s last launch failed:\n" + traceback.format_exc())
    lookup = None
    try:
        launch = prepare([str(Path(proton) / "proton")], environ, paths, game=game)
        env, report = launch.env, launch.report
        lookup = launch.lookup[1] if launch.lookup else None
    except Exception:  # noqa: BLE001
        trace = traceback.format_exc()
        log_failure(environ, f"preparing {game} failed; started it without Refine:\n" + trace)
        env, report = environ, Report(game=game, started=now(), error=trace.strip().splitlines()[-1])
    try:
        assert report is not None
        report.process = {"pid": pid, "started": started(pid)}
        if started(pid):
            watcher = watch_apart(game, pid, environ, lookup)
            report.process["watcher"] = {"pid": watcher, "started": started(watcher)}
        reports.write(report)
    except Exception:  # noqa: BLE001
        log_failure(environ, f"writing {game}'s launch report failed:\n" + traceback.format_exc())
    return {"set": {k: v for k, v in env.items() if environ.get(k) != v},
            "unset": sorted(k for k in environ if k not in env)}


def watch_apart(game: str, pid: int, environ: dict[str, str], lookup: str | None = None) -> int:
    """Start watching the game's programs in a process of its own. Returns its PID."""
    return subprocess.Popen([sys.executable, "-I", "-m", "refine.launch.epic", "watch", game, str(pid), lookup or ""],
                            env=environ, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, start_new_session=True).pid


def watch(game: str, pid: int, environ: dict[str, str], lookup: str = "", first: float = FIRST,
          every: float = EVERY) -> None:
    """Until the game's Proton exits, look at its programs, unless an anti-cheat guards them; then finish
    the launch's report. Also looks up a vkd3d-proton build's release, for the next launch."""
    from refine.adapters import proton
    from refine.adapters.epic import Epic, collect, started
    from refine.adapters.files import Files
    from refine.adapters.proc import Scanner
    from refine.adapters.reports import Reports
    from refine.adapters.store import Store
    from refine.adapters.system import paths_from_env

    ticks = started(pid)
    paths = paths_from_env(checkout(), environ)
    store = Store(Files(paths.home))
    if lookup:
        try:
            proton.Releases(store, paths.state / "vkd3d-releases.toml").look_up(lookup)
        except Exception:  # noqa: BLE001
            log_failure(environ, "the vkd3d-proton lookup failed:\n" + traceback.format_exc())
    guarded = bool(Epic(paths, store).anticheat(game))
    marker = f"STEAM_COMPAT_DATA_PATH={environ.get('STEAM_COMPAT_DATA_PATH', '')}"
    scanner = None if guarded else Scanner(marker.encode())
    wait = first
    while ticks and started(pid) == ticks:
        time.sleep(wait)
        if scanner is not None:
            scanner.scan()
        wait = every
    collect(paths, store, Reports(paths, store), game, scanner=scanner, launch=pid)


def main(argv: list[str]) -> int:
    environ = dict(os.environ)
    if argv[:1] == ["watch"]:
        try:
            watch(argv[1], int(argv[2]), environ, *argv[3:4])
            return 0
        except Exception:  # noqa: BLE001
            log_failure(environ, "watching an Epic game failed:\n" + traceback.format_exc())
            return 1
    try:
        proton, pid = argv
        with contextlib.redirect_stdout(sys.stderr):      # only the answer goes to stdout
            answer = changes(proton, int(pid), environ)
        print(json.dumps(answer))
        return 0
    except Exception:  # noqa: BLE001
        log_failure(environ, "an Epic game started without Refine:\n" + traceback.format_exc())
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
