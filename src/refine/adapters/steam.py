# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Steam's files on disk. Reads any time; writes only while Steam is closed."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from refine.adapters.files import Files
from refine.core import binvdf, datafiles, vdf
from refine.core import steam as model
from refine.core.errors import RefineError


class SteamOpen(RefineError):
    default_what = "Steam is open, and it rewrites its files when it closes."
    default_next = "Close Steam, then try again."


class SteamFileError(RefineError):
    default_next = "Open the game's properties in Steam once, close Steam, and try again."


def steam_running(proc: Path = Path("/proc"), uid: int | None = None) -> bool:
    """Whether a process named ``steam`` runs as this user (as Respec's ``pgrep -u <user> -x steam``)."""
    uid = os.getuid() if uid is None else uid
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if entry.stat().st_uid == uid and (entry / "comm").read_text().strip() == "steam":
                return True
        except OSError:
            continue
    return False


class Steam:
    def __init__(self, root: Path, files: Files, running: Callable[[], bool] = steam_running) -> None:
        self.root = Path(root)
        self.files = files
        self.running = running

    # Paths
    def localconfig(self, account: str) -> Path:
        return self.root / "userdata" / account / "config/localconfig.vdf"

    def shortcuts(self, account: str) -> Path:
        return self.root / "userdata" / account / "config/shortcuts.vdf"

    # Reading
    def _text(self, path: Path) -> dict[str, Any] | None:
        text = self.files.read(path)
        if text is None:
            return None
        try:
            return vdf.parse(text)
        except (vdf.VdfError, UnicodeDecodeError) as exc:
            raise SteamFileError(f"Refine can't read {path}: {exc}") from exc

    def _binary(self, path: Path) -> dict[str, Any] | None:
        data = self.files.read_bytes(path)
        if data is None:
            return None
        try:
            return binvdf.parse(data)
        except binvdf.BinVdfError as exc:
            raise SteamFileError(f"Refine can't read {path}: {exc}") from exc

    def accounts(self) -> list[model.Account]:
        userdata = self.root / "userdata"
        folders = [p.name for p in userdata.iterdir() if (p / "config/localconfig.vdf").is_file()] \
            if userdata.is_dir() else []
        return model.accounts(self._text(self.root / "config/loginusers.vdf"), folders)

    def libraries(self) -> list[str]:
        return model.library_paths(self._text(self.root / "steamapps/libraryfolders.vdf")) or [str(self.root)]

    def installed(self) -> list[model.Installed]:
        tool_ids = datafiles.load("platforms")["steam"]["tool_app_ids"]
        libraries = self.libraries()
        found: dict[str, model.Installed] = {}
        for library in libraries:
            steamapps = Path(library) / "steamapps"
            if not steamapps.is_dir():
                continue
            for path in sorted(steamapps.glob("appmanifest_*.acf")):
                try:
                    app = model.manifest(self._text(path) or {})
                except SteamFileError:
                    continue      # one damaged manifest hides only its own game
                if app is None or app.app_id in found:
                    continue
                tool = (steamapps / "common" / app.installdir / "toolmanifest.vdf").is_file() \
                    if app.installdir else False
                if not model.is_tool(app.app_id, tool, tool_ids):
                    found[app.app_id] = app
        return sorted(found.values(), key=lambda a: a.name.casefold())

    def games(self, account: str, installed: list[model.Installed] | None = None) -> list[model.Game]:
        localconfig = self._text(self.localconfig(account))
        apps = self.installed() if installed is None else installed
        games = [model.Game(account, app.app_id, app.name, "steam", model.launch_options(localconfig, app.app_id))
                 for app in apps]
        games += model.shortcut_games(account, self._binary(self.shortcuts(account)))
        return sorted(games, key=lambda g: g.name.casefold())

    def current_options(self, game: model.Game) -> str:
        """The game's launch options as Steam has them now (re-read from disk)."""
        if game.kind == "steam":
            return model.launch_options(self._text(self.localconfig(game.account)), game.id)
        for shortcut in model.shortcut_games(game.account, self._binary(self.shortcuts(game.account))):
            if shortcut.id == game.id:
                return shortcut.launch_options
        raise SteamFileError(f"The shortcut {game.name} is no longer in Steam.")

    # Writing
    def set_options(self, game: model.Game, options: str) -> None:
        """Write a game's launch options. Refuses while Steam is open, as Steam would undo it."""
        if self.running():
            raise SteamOpen()
        if game.kind == "steam":
            path = self.localconfig(game.account)
            root = self._text(path)
            if root is None:
                raise SteamFileError(f"{path} is missing.")
            model.set_launch_options(root, game.id, options)
            self.files.write(path, vdf.dump(root))
        else:
            path = self.shortcuts(game.account)
            root = self._binary(path)
            if root is None:
                raise SteamFileError(f"{path} is missing.")
            index = next((g.index for g in model.shortcut_games(game.account, root) if g.id == game.id), None)
            if index is None:
                raise SteamFileError(f"The shortcut {game.name} is no longer in Steam.")
            model.set_shortcut_options(root, index, game.id, options)
            self.files.write(path, binvdf.dump(root))
