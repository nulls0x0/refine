# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""The game launcher.

Steam starts ``refine-run %command%``; ``argv`` here is Steam's command. Refine
prepares the game's environment and files, starts the command as a child,
waits for it and exits with its status.

It never keeps a game from starting: everything
before the start runs inside a guard, and on any failure the command starts
with the environment Steam gave, and the failure is logged.

``launch/prepare.py`` does the work before the start; the report is written
after the game exits.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import traceback
from datetime import datetime
from pathlib import Path
from types import FrameType
from typing import Any

FORWARDED = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)


def state_dir(environ: dict[str, str]) -> Path:
    base = environ.get("XDG_STATE_HOME", "")
    if not (base and os.path.isabs(base)):
        base = os.path.join(environ.get("HOME") or os.path.expanduser("~"), ".local/state")
    return Path(base) / "refine"


def log_failure(environ: dict[str, str], what: str) -> None:
    """Append to launcher-errors.log. Never raises: logging must not stop a game either."""
    try:
        folder = state_dir(environ)
        folder.mkdir(parents=True, exist_ok=True)
        with open(folder / "launcher-errors.log", "a", encoding="utf-8") as log:
            log.write(f"{datetime.now().isoformat(timespec='seconds')} {what}\n")
    except Exception:  # noqa: BLE001, S110
        pass


def checkout() -> Path:
    """The checkout this launcher runs from (``<checkout>/src/refine/launch/main.py``)."""
    return Path(__file__).resolve().parents[3]


def prepare(argv: list[str], environ: dict[str, str]) -> Any:
    """The launch: its environment and report. Raising here starts the game unchanged."""
    from refine.adapters.system import paths_from_env
    from refine.launch.prepare import prepare as prepare_launch

    return prepare_launch(argv, environ, paths_from_env(checkout(), environ))


def failed(environ: dict[str, str], trace: str) -> Any:
    """A report for a launch that started without Refine, if the game and Refine's files can be found."""
    try:
        from refine.adapters.files import Files
        from refine.adapters.reports import Reports
        from refine.adapters.store import Store
        from refine.adapters.system import paths_from_env
        from refine.core.command import game_id
        from refine.core.report import Report
        from refine.launch.prepare import Launch, now

        game = game_id(environ)
        if game is None:
            return None
        paths = paths_from_env(checkout(), environ)
        report = Report(game=game, started=now(), error=trace.strip().splitlines()[-1])
        return Launch(dict(environ), report, Reports(paths, Store(Files(paths.home))))
    except Exception:  # noqa: BLE001
        return None


LOOKUP_WAIT = 5.0      # seconds the launcher waits, after the game, for a lookup still running


def look_up(environ: dict[str, str], launch: Any) -> Any:
    """Start the vkd3d-proton release lookup, if one is due. Never raises."""
    if launch is None or getattr(launch, "lookup", None) is None:
        return None
    try:
        from refine.launch.watch import Background

        releases, commit = launch.lookup
        background = Background(lambda: releases.look_up(commit))
        background.start()
        return background
    except Exception:  # noqa: BLE001
        log_failure(environ, "the vkd3d-proton lookup failed to start:\n" + traceback.format_exc())
        return None


def lookup_note(background: Any) -> str:
    if background is None:
        return ""
    if not background.wait(LOOKUP_WAIT):
        return "The vkd3d-proton release lookup didn't finish; the app or the next launch tries again."
    answer = background.result
    if background.failure or answer is None:
        return f"Looking up vkd3d-proton's release failed: {background.failure}"
    if answer.release is not None:
        return (f"vkd3d-proton's release was looked up: {'.'.join(map(str, answer.release))} ({answer.detail}). "
                "Its settings apply from the next launch.")
    if answer.missing:
        return f"vkd3d-proton's build isn't in its public history ({answer.detail}), so it counts as unchecked."
    return f"Looking up vkd3d-proton's release failed ({answer.error}); it's tried again in an hour."


def watch(environ: dict[str, str], launch: Any) -> Any:
    """Start watching the game's processes. Never raises; None when there's nothing to watch."""
    if launch is None or launch.report is None:
        return None
    try:
        from refine.adapters.proc import Scanner, marker
        from refine.launch.watch import Watcher

        entry = marker(environ)
        if entry is None:
            return None
        watcher = Watcher(Scanner(entry))
        watcher.start()
        return watcher
    except Exception:  # noqa: BLE001
        log_failure(environ, "watching the game failed to start:\n" + traceback.format_exc())
        return None


def finish(environ: dict[str, str], launch: Any, status: int, watcher: Any = None, background: Any = None) -> None:
    """Record what the launch used and write its report. Never raises."""
    try:
        note = lookup_note(background)
        if note and launch is not None and launch.report is not None:
            launch.report.notes.append(note)
    except Exception:  # noqa: BLE001
        log_failure(environ, "the vkd3d-proton lookup failed:\n" + traceback.format_exc())
    if watcher is not None:
        try:
            watcher.stop()
            watcher.scanner.scan()        # programs still there as the game ends
        except Exception:  # noqa: BLE001
            log_failure(environ, "watching the game failed:\n" + traceback.format_exc())
    if launch is None or launch.report is None or launch.reports is None:
        return
    try:
        if launch.run is not None and launch.store is not None and launch.state is not None:
            from refine.adapters.detection import record

            record(launch.run, launch.proton, watcher.scanner if watcher is not None else None, launch.store,
                   launch.state, launch.report)
            if watcher is not None and watcher.failure:
                launch.report.notes.append(f"Watching the game's programs stopped: {watcher.failure}")
    except Exception:  # noqa: BLE001
        log_failure(environ, "detecting the game's APIs failed:\n" + traceback.format_exc())
        launch.report.notes.append("Detecting the game's APIs failed; see launcher-errors.log.")
    try:
        from refine.launch.prepare import now

        launch.report.exit_status = status
        launch.report.ended = now()
        launch.reports.write(launch.report)
    except Exception:  # noqa: BLE001
        log_failure(environ, "writing the launch report failed:\n" + traceback.format_exc())


def exit_status(returncode: int) -> int:
    """A shell's status for the child's: 128 + N when it was killed by signal N."""
    return 128 - returncode if returncode < 0 else returncode


def run(argv: list[str], env: dict[str, str]) -> int:
    child = subprocess.Popen(argv, env=env)

    def forward(signum: int, _frame: FrameType | None) -> None:
        if child.poll() is None:
            child.send_signal(signum)

    for sig in FORWARDED:
        signal.signal(sig, forward)
    while True:
        try:
            return exit_status(child.wait())
        except InterruptedError:
            continue


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print("refine-run: no command given. In Steam the launch options must end with %command%.",
              file=sys.stderr)
        return 64
    environ = dict(os.environ)
    try:
        launch = prepare(argv, environ)
        env = launch.env
    except BaseException:  # noqa: BLE001
        trace = traceback.format_exc()
        log_failure(environ, "preparing failed; started the game without Refine:\n" + trace)
        launch = failed(environ, trace)
        env = environ
    watcher = watch(environ, launch)
    background = look_up(environ, launch)
    try:
        status = run(argv, env)
    except OSError as exc:
        # The command itself can't be started: Steam would fail the same way without Refine.
        log_failure(environ, f"could not start {argv[0]!r}: {exc}")
        print(f"refine-run: could not start {argv[0]}: {exc}", file=sys.stderr)
        if watcher is not None:
            watcher.stop()
        return 127
    finish(environ, launch, status, watcher, background)
    return status
