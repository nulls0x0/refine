# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Games from Epic's own Linux launcher.

Epic's launcher has no launch options, so ``refine-run`` can't be named there. It runs
its games through GE-Proton, whose protonfixes runs a user's
``~/.config/protonfixes/localfixes/default.py`` at every launch. Refine's copy of that
file (the hook) asks ``refine.launch.epic`` which variables an Epic game that's on gets,
and passes every other game through. Nothing of Epic's, Proton's or the game's is changed.

What a launch used is read from the layers' logs once the game's Proton has exited. Refine also
watches the game's programs, as it does Steam's, unless an anti-cheat guards them.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from refine.adapters.detection import record
from refine.adapters.files import Files
from refine.adapters.proc import Scanner
from refine.adapters.reports import Reports
from refine.adapters.store import Store
from refine.core import datafiles
from refine.core.errors import RefineError
from refine.core.paths import EPIC, EPIC_PREFIX, Paths
from refine.core.report import Report
from refine.core.steam import Account, Game

ACCOUNT = Account("epic", "Epic Games")
KIND = EPIC
PREFIX = EPIC_PREFIX
SAFE = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]*")     # an artifact that can name Refine's files
DEPTH = 5                                            # folders down to look for an anti-cheat
MARKER = '"""Refine\'s '          # how every version of the hook starts

HOOK = '''"""Refine's hook for games from Epic's launcher. Refine adds and removes this file.

GE-Proton runs it at every launch, for Steam games too. It changes only Epic games turned
on in Refine; everything else gets GE-Proton's own defaults, as without this file. Whatever
fails here, the game still starts.
"""

PYTHON = {python!r}
FAILED = {failed!r}


def _refine():
    import os

    data = os.environ.get("STEAM_COMPAT_DATA_PATH", "").rstrip("/")
    if "/com.epicgames.eglv2/compat/compatdata/" not in data:
        return
    try:
        _apply()
    except Exception as exc:
        # The app and the next launch show this as the launch's report.
        import json

        names = ("STEAM_COMPAT_INSTALL_PATH", "STEAM_COMPAT_DATA_PATH")
        with open(FAILED, "w", encoding="utf-8") as out:
            json.dump({{"error": f"{{type(exc).__name__}}: {{exc}}",
                       "environ": {{name: os.environ.get(name, "") for name in names}}}}, out)
        raise


def _apply():
    import json
    import os
    import subprocess
    import sys

    from protonfixes import util

    session = sys.modules["__main__"].g_session.env
    proton = os.path.abspath(sys.modules["__main__"].g_proton.base_dir)
    env = {{k: v for k, v in os.environ.items() if not k.startswith(("LD_", "PYTHON"))}}
    done = subprocess.run([PYTHON, "-I", "-m", "refine.launch.epic", proton, str(os.getpid())], env=env,
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=10, check=True)
    changes = json.loads(done.stdout)
    for name in changes["unset"]:
        os.environ.pop(name, None)
        session.pop(name, None)
    for name, value in changes["set"].items():
        util.set_environment(name, value)


def _global_defaults():
    # protonfixes' own functions differ between GE-Proton releases: name every argument.
    import importlib
    import inspect

    from protonfixes import fix

    config = getattr(fix.config, "main", fix.config)
    if not getattr(config, "enable_global_fixes", True):
        return
    run = getattr(fix, "_run_fix", None)
    if run is None:
        importlib.import_module("protonfixes.gamefixes.default").main()
        return
    known = inspect.signature(run).parameters
    if "default" not in known or "local" not in known:
        raise RuntimeError("this GE-Proton's protonfixes isn't one Refine knows")
    stage = {{"stage": "main"}} if "stage" in known else {{}}
    run(getattr(fix, "get_game_id", None) and fix.get_game_id() or fix.game_id(), default=True, local=False, **stage)


def main():
    import traceback

    for step in (_global_defaults, _refine):
        try:
            step()
        except Exception:
            traceback.print_exc()
'''


@dataclass(frozen=True)
class Install:
    """A Windows game Epic's launcher has installed."""
    artifact: str       # Epic's name for it
    name: str
    folder: Path

    @property
    def id(self) -> str:
        return PREFIX + self.artifact


class Epic:
    def __init__(self, paths: Paths, store: Store) -> None:
        self.paths = paths
        self.store = store
        self.files: Files = store.files

    # Reading
    def _text(self, path: Path) -> str | None:
        """A file's text; None when it's missing or can't be read."""
        try:
            return self.files.read(path)
        except (OSError, ValueError):
            return None

    def installs(self) -> list[Install]:
        """Epic's installed games, from its journal (the last record of each wins). Add-ons have no
        program of their own, and a game that's gone has lost its program."""
        text = self._text(self.paths.epic_root / "installations.jsonl") or ""
        records: dict[str, dict[str, Any]] = {}
        for line in text.splitlines():
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict) and isinstance(entry.get("artifactId"), str):
                records[entry["artifactId"]] = entry
        titles = self._titles()
        out = []
        for artifact, entry in records.items():
            folder, program = entry.get("dir"), entry.get("launchExecutable")
            if entry.get("platform") != "Windows" or not SAFE.fullmatch(artifact) \
                    or not (isinstance(folder, str) and folder and isinstance(program, str) and program):
                continue
            if has_file(Path(folder), program):
                out.append(Install(artifact, titles.get(str(entry.get("itemId"))) or Path(folder).name, Path(folder)))
        return sorted(out, key=lambda i: i.name.casefold())

    def _titles(self) -> dict[str, str]:
        """Catalogue item -> title, from Epic's cache."""
        try:
            items = json.loads(self._text(self.paths.epic_root / "cache/prod/catalog-cache.json") or "{}")["items"]
            return {k: v["item"]["title"] for k, v in items.items() if isinstance(v["item"].get("title"), str)}
        except (ValueError, KeyError, TypeError, AttributeError):
            return {}

    def games(self) -> list[Game]:
        """Every installed game, and any uninstalled one that's still on, so it can be turned off."""
        names = {game_id: name for game_id, name in self._on().items()}
        names |= {i.id: i.name for i in self.installs()}
        return [Game(ACCOUNT.id, game_id, name, KIND, "") for game_id, name in
                sorted(names.items(), key=lambda g: g[1].casefold())]

    def install(self, game_id: str) -> Install | None:
        return next((i for i in self.installs() if i.id == game_id), None)

    def started_by(self, environ: Mapping[str, str]) -> Install | None:
        """The game a launch is of: the one in the folder Epic gives Proton, else the one its
        compatdata folder is named after."""
        installs = self.installs()
        folder = environ.get("STEAM_COMPAT_INSTALL_PATH", "")
        if folder:
            real = Path(folder).resolve()
            found = next((i for i in installs if i.folder.resolve() == real), None)
            if found is not None:
                return found
        name = Path(environ.get("STEAM_COMPAT_DATA_PATH", "")).name
        return next((i for i in installs if name and name in (i.artifact, i.folder.name)), None)

    def anticheat(self, game_id: str) -> str:
        """The anti-cheat a game comes with, "" for none found."""
        install = self.install(game_id)
        return find_anticheat(install.folder) if install else ""

    def take_failure(self, reports: Reports) -> None:
        """Turn a failure the hook left behind into a launch report."""
        text = self._text(self.paths.epic_failed)
        if text is None:
            return
        when = datetime.fromtimestamp(self.paths.epic_failed.stat().st_mtime).astimezone()
        self.files.remove(self.paths.epic_failed)
        try:
            data = json.loads(text)
            install = self.started_by(data["environ"])
            error = str(data["error"])
        except (ValueError, KeyError, TypeError, AttributeError):
            return
        if install is not None and self.is_on(install.id):
            reports.write(Report(game=install.id, started=when.isoformat(timespec="seconds"), error=error))

    def protons(self) -> list[Path]:
        folder = self.paths.epic_root / "compat/runtime"
        return [p for p in sorted(folder.iterdir()) if (p / "proton").is_file()] if folder.is_dir() else []

    # On and off
    def _state(self, game_id: str) -> Path:
        return self.paths.games_state / f"{game_id}.toml"

    def is_on(self, game_id: str) -> bool:
        return self.store.read(self._state(game_id)).data.get("on") is True

    def _on(self) -> dict[str, str]:
        """The games that are on: ID -> name."""
        folder = self.paths.games_state
        out = {}
        for path in sorted(folder.glob(f"{PREFIX}*.toml")) if folder.is_dir() else []:
            data = self.store.read(path).data
            if data.get("on") is True:
                out[path.stem] = str(data.get("name") or path.stem.removeprefix(PREFIX))
        return out

    def _set_on(self, game_id: str, on: bool) -> None:
        data = self.store.read(self._state(game_id)).data
        install = self.install(game_id)
        if on and install is not None:
            data["name"] = install.name
        data["on"] = on
        self.store.write(self._state(game_id), data)

    def hook_text(self) -> str:
        return HOOK.format(python=str(self.paths.checkout / ".venv/bin/python"), failed=str(self.paths.epic_failed))

    def hook_present(self) -> bool:
        return (self._text(self.paths.epic_hook) or "").startswith(MARKER)

    def turn_on(self, game_id: str) -> None:
        self._write_hook()
        self._set_on(game_id, True)

    def turn_off(self, game_id: str) -> None:
        self._set_on(game_id, False)
        if self.hook_present() and not self._on():
            self.files.remove(self.paths.epic_hook)

    def refresh(self) -> None:
        """Bring an installed hook up to date with this Refine (after an update)."""
        if self.hook_present() and self._on():
            self._write_hook()

    def _write_hook(self) -> None:
        path = self.paths.epic_hook
        there = self._text(path)
        if path.exists() and not (there or "").startswith(MARKER):
            raise RefineError(f"You already have a protonfixes file of your own, {path}, which Refine needs the "
                              "place of.", next="Move it away, then turn the game on again.")
        if there != self.hook_text():
            self.files.write(path, self.hook_text())


def has_file(folder: Path, name: str) -> bool:
    """Whether a Windows path names a file in ``folder``, ignoring case as Wine does."""
    places = [folder]
    for part in re.split(r"[\\/]+", name.strip("\\/")):
        found = []
        for place in places:
            if (place / part).exists():
                found.append(place / part)
                continue
            try:
                found += [p for p in place.iterdir() if p.name.casefold() == part.casefold()]
            except OSError:
                continue
        places = found
    return any(p.is_file() for p in places)


def find_anticheat(folder: Path) -> str:
    """The anti-cheat among a game's files, by the names in platforms.toml."""
    names = datafiles.load("platforms")["epic"]["anticheat"]
    look = [(str(folder), 1)]
    while look:
        place, depth = look.pop()
        try:
            entries = list(os.scandir(place))
        except OSError:
            continue
        for entry in entries:
            lower = entry.name.lower()
            for title, patterns in names.items():
                if any(p in lower for p in patterns):
                    return title
            if depth < DEPTH and entry.is_dir(follow_symlinks=False):
                look.append((entry.path, depth + 1))
    return ""


# After a launch
def started(pid: int, proc: Path = Path("/proc")) -> str:
    """When a process started, in the kernel's ticks; "" when it's gone. Tells a PID from its reuse."""
    try:
        fields = (proc / str(pid) / "stat").read_text().rpartition(")")[2].split()
    except OSError:
        return ""
    return "" if len(fields) < 20 or fields[0] in "ZX" else fields[19]


def running(process: Mapping[str, Any], proc: Path = Path("/proc")) -> bool:
    pid, ticks = process.get("pid"), process.get("started")
    return isinstance(pid, int) and bool(ticks) and started(pid, proc) == ticks


def collect(paths: Paths, store: Store, reports: Reports, game_id: str, proc: Path = Path("/proc"),
            scanner: Scanner | None = None, launch: int | None = None, starting: bool = False) -> bool:
    """Once a launch's Proton has exited, add what its layers' logs show to its report and the
    game's record. Returns whether there was a launch to finish. ``scanner`` and ``launch``: the
    watcher's, for the launch with that Proton PID; until it's done, the report is its to finish, unless
    another launch is ``starting``, which clears the logs."""
    path, data = reports.newest(game_id)
    process = (data or {}).get("process")
    if path is None or data is None or not isinstance(process, dict):
        return False
    if running(process, proc) or (launch is not None and process.get("pid") != launch):
        return False
    if launch is None and not starting and running(process.get("watcher") or {}, proc):
        return False
    report = Report.from_toml(data)
    report.process = {}
    run = paths.run_dir / game_id
    if not report.error:
        record(run, True, scanner, store, paths.games_state / f"{game_id}.toml", report)
        log = run / "vkbasalt.log"
        if report.vkbasalt and report.detected and not report.programs and not (log.is_file() and log.stat().st_size):
            report.skipped.append({"setting": "vkbasalt", "reason": "vkBasalt wrote no log, so it didn't load",
                                   "severity": "warn"})
    store.write(path, report.to_toml())
    return True
