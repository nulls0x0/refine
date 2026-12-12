# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Turning games on and off.

Turning a game on keeps its launch options as Refine found them (per account,
in ``~/.local/state/refine/games/<id>.toml``) before adding the launcher, so
turning it off can put them back byte for byte. While Steam is open nothing is
written: the change waits in ``pending.toml`` until "Apply now" or the app's
next start with Steam closed.

Refine used to be installed in ``~/refine``, and is in /opt/refine now: the copy
was moved and a link left in its place, as the games turned on in it name
``~/refine/refine-run``. Each of them waits, as a change of kind "repoint", to name
this copy's launcher instead; once none names the link, it's removed.
"""

from __future__ import annotations

import contextlib
import os
from dataclasses import dataclass, field
from pathlib import Path

from refine.adapters import epic, proton
from refine.adapters.proton import Releases
from refine.adapters.reports import Reports
from refine.adapters.steam import Steam, SteamOpen
from refine.adapters.store import Store
from refine.core import launchopts
from refine.core.errors import RefineError
from refine.core.gamestatus import Status, epic_status, status
from refine.core.paths import Paths
from refine.core.steam import Account, Game

REPOINT = "repoint"   # a waiting change: name this copy's launcher, which moved


@dataclass(frozen=True)
class Entry:
    account: Account
    game: Game
    status: Status


@dataclass
class Outcome:
    game: Game
    done: bool                 # written to Steam (False: waiting for Steam to close)
    message: str
    replaced: list[str] = field(default_factory=list)   # variables Refine will replace at launch


class Library:
    def __init__(self, paths: Paths, steam: Steam, store: Store) -> None:
        self.paths = paths
        self.steam = steam
        self.store = store
        self.reports = Reports(paths, store)
        self.epic = epic.Epic(paths, store)

    @property
    def run_script(self) -> str:
        return str(self.paths.run_script)

    # State files
    def _game_state_path(self, game: Game):  # noqa: ANN202
        return self.paths.games_state / f"{game.id}.toml"

    def original(self, game: Game) -> str | None:
        data = self.store.read(self._game_state_path(game)).data
        value = data.get("original_launch_options", {}).get(game.account)
        return value if isinstance(value, str) else None

    def _set_original(self, game: Game, options: str | None) -> None:
        path = self._game_state_path(game)
        data = self.store.read(path).data
        originals = dict(data.get("original_launch_options", {}))
        if options is None:
            originals.pop(game.account, None)
        else:
            originals[game.account] = options
        data["original_launch_options"] = originals
        self.store.write(path, data)

    def pending(self) -> dict[tuple[str, str], dict]:
        changes = self.store.read(self.paths.pending_file).data.get("change", [])
        return {(c["account"], c["game"]): c for c in changes if isinstance(c, dict) and "account" in c
                and "game" in c}

    def _set_pending(self, game: Game, want: str | None) -> None:
        if want is None:
            self._drop_pending(game.key)
            return
        changes = self.pending()
        changes[game.key] = {"account": game.account, "game": game.id, "kind": game.kind, "want": want}
        self._write_pending(changes)

    def _drop_pending(self, key: tuple[str, str]) -> None:
        changes = self.pending()
        if changes.pop(key, None) is not None:
            self._write_pending(changes)

    def _write_pending(self, changes: dict[tuple[str, str], dict]) -> None:
        if changes:
            self.store.write(self.paths.pending_file, {"change": list(changes.values())})
        else:
            self.store.remove(self.paths.pending_file)

    # The list
    def entries(self) -> list[Entry]:
        return self.steam_entries() + self.epic_entries()

    def steam_entries(self) -> list[Entry]:
        steam_open = self.steam.running()
        pending = self.pending()
        installed = self.steam.installed()
        out = []
        for account in self.steam.accounts():
            for game in self.steam.games(account.id, installed):
                want = pending.get(game.key, {}).get("want", "")
                want = "" if want == REPOINT else want    # still on, by its old path until then
                last = self.reports.latest(game.id) if launchopts.contains(game.launch_options) else None
                out.append(Entry(account, game, status(game.launch_options, self.original(game) is not None,
                                                       want, steam_open, last)))
        return out

    def epic_entries(self) -> list[Entry]:
        """Games from Epic's launcher, after finishing the report of any launch that has ended."""
        out = []
        with contextlib.suppress(RefineError, OSError):
            self.epic.take_failure(self.reports)
        for game in self.epic.games():
            with contextlib.suppress(RefineError, OSError):
                epic.collect(self.paths, self.store, self.reports, game.id)
            on = self.epic.is_on(game.id)
            out.append(Entry(epic.ACCOUNT, game, epic_status(on, self.epic.hook_present(),
                                                             self.reports.latest(game.id) if on else None)))
        return out

    def managed_variables(self, game: Game) -> list[str]:
        """Variables a game's launch options set that Refine will replace."""
        return [] if game.kind == epic.KIND else launchopts.managed_variables(self.steam.current_options(game))

    # vkd3d-proton releases (the app looks up every build it finds when it opens)
    def releases(self) -> Releases:
        return Releases(self.store, self.paths.state / "vkd3d-releases.toml")

    def builds_to_look_up(self) -> list[str]:
        releases = self.releases()
        commits = []
        try:
            folders = proton.installed(self.steam.root, self.steam.libraries())
        except RefineError:
            folders = proton.installed(self.steam.root)
        for folder in folders + self.epic.protons():
            info = proton.read(folder)
            if info.vkd3d is None or info.vkd3d.commit in commits:
                continue
            if releases.vkd3d(info) is None and releases.needs_lookup(info.vkd3d.commit):
                commits.append(info.vkd3d.commit)
        return commits

    def look_up_builds(self) -> list[str]:
        """Look up each installed Proton's unknown vkd3d-proton build. Returns what was found, for a notice."""
        releases = self.releases()
        found = []
        for commit in self.builds_to_look_up():
            answer = releases.look_up(commit)
            if answer.release is not None:
                found.append(f"vkd3d-proton build {commit[:9]} is release {'.'.join(map(str, answer.release))}")
            elif answer.missing:
                found.append(f"vkd3d-proton build {commit[:9]} isn't in vkd3d-proton's history")
        return found

    # Changes
    def turn_on(self, game: Game) -> Outcome:
        if game.kind == epic.KIND:
            self.epic.turn_on(game.id)
            return Outcome(game, True, f"{game.name} is on. Refine applies its settings from the next launch.")
        current = self.steam.current_options(game)
        replaced = launchopts.managed_variables(current)
        if launchopts.contains(current):
            self._set_pending(game, None)
            return Outcome(game, True, f"{game.name} is already on.", replaced)
        if self.steam.running():
            self._set_pending(game, "on")
            return Outcome(game, False, f"{game.name} will be turned on when Steam closes.", replaced)
        if self.original(game) is None:
            self._set_original(game, current)   # before Steam's file, so a crash can't lose it
        self.steam.set_options(game, launchopts.add(current, self.run_script))
        self._set_pending(game, None)
        return Outcome(game, True, f"{game.name} is on. Refine applies its settings from the next launch.", replaced)

    def turn_off(self, game: Game) -> Outcome:
        if game.kind == epic.KIND:
            self.epic.turn_off(game.id)
            return Outcome(game, True, f"{game.name} is off.")
        current = self.steam.current_options(game)
        if not launchopts.contains(current):
            self._set_pending(game, None)
            self._set_original(game, None)
            return Outcome(game, True, f"{game.name} is off.")
        if self.steam.running():
            self._set_pending(game, "off")
            return Outcome(game, False, f"{game.name} will be turned off when Steam closes.")
        options, exact = launchopts.restore(current, self.original(game), self.run_script)
        self.steam.set_options(game, options)
        self._set_original(game, None)
        self._set_pending(game, None)
        if exact:
            return Outcome(game, True, f"{game.name} is off, with its launch options as they were.")
        return Outcome(game, True, f"{game.name} is off. Its launch options were changed in Steam since it was "
                                   "turned on, so Refine took out only its own refine-run.")

    def forget(self, game: Game) -> None:
        """Stop expecting refine-run for a game whose launcher was removed in Steam."""
        if game.kind == epic.KIND:
            self.epic.turn_off(game.id)
            return
        self._set_original(game, None)
        self._set_pending(game, None)

    # A moved checkout
    @property
    def old_link(self) -> Path:
        """Where Refine used to be installed: a link to this copy, after it moved."""
        return self.paths.home / "refine"

    def moved_launcher(self, options: str) -> bool:
        """Whether the options name this copy's launcher by another path (through the link)."""
        found = launchopts.runner(options)
        if found is None or found == self.run_script:
            return False
        return os.path.realpath(found) == os.path.realpath(self.run_script)

    def queue_repoints(self) -> int:
        """Each Steam game whose launch options name this copy's launcher by another path
        waits to name it by its own. Returns how many now wait."""
        changes = self.pending()
        installed = self.steam.installed()
        queued = 0
        for account in self.steam.accounts():
            for game in self.steam.games(account.id, installed):
                if game.key not in changes and self.moved_launcher(game.launch_options):
                    changes[game.key] = {"account": game.account, "game": game.id, "kind": game.kind,
                                         "want": REPOINT}
                    queued += 1
        if queued:
            self._write_pending(changes)
        return queued

    def repoint(self, game: Game) -> Outcome:
        """Name this copy's launcher in the game's launch options, in place of the old path."""
        current = self.steam.current_options(game)
        if not self.moved_launcher(current):
            self._set_pending(game, None)
            return Outcome(game, True, f"{game.name} already starts through {self.run_script}.")
        if self.steam.running():
            self._set_pending(game, REPOINT)
            return Outcome(game, False, f"{game.name} will start through {self.run_script} once Steam closes.")
        self.steam.set_options(game, launchopts.repoint(current, self.run_script))
        self._set_pending(game, None)
        return Outcome(game, True, f"{game.name} starts through {self.run_script} now.")

    def remove_old_link(self) -> bool:
        """Remove the link where Refine used to be once nothing names it: no game's launch
        options, no waiting change, and not the hook for Epic's games. True if removed."""
        link = self.old_link
        if not link.is_symlink() or os.path.realpath(link) != os.path.realpath(self.paths.checkout):
            return False
        if any(change.get("want") == REPOINT for change in self.pending().values()):
            return False
        inside = f"{link}/"
        try:
            installed = self.steam.installed()
            for account in self.steam.accounts():
                for game in self.steam.games(account.id, installed):
                    if (launchopts.runner(game.launch_options) or "").startswith(inside):
                        return False
        except (RefineError, OSError):
            return False
        with contextlib.suppress(OSError):
            if inside in self.paths.epic_hook.read_text(encoding="utf-8", errors="replace"):
                return False
        try:
            link.unlink()
        except OSError:
            return False
        return True

    def follow_move(self) -> list[Outcome | RefineError]:
        """After the checkout moved, without the app (``refine --repoint``): the games named
        by the old path are repointed while Steam is closed, then the link is removed."""
        self.queue_repoints()
        results: list[Outcome | RefineError] = []
        if any(c.get("want") == REPOINT for c in self.pending().values()) and not self.steam.running():
            results = self.apply_pending(only=REPOINT)
        self.remove_old_link()
        return results

    def apply_pending(self, only: str | None = None) -> list[Outcome | RefineError]:
        """Make every waiting change (only those of kind ``only``, when given). Raises SteamOpen
        if Steam is (still) open."""
        changes = {key: change for key, change in self.pending().items() if only in (None, change.get("want"))}
        if not changes:
            return []
        if self.steam.running():
            raise SteamOpen()
        installed = self.steam.installed()
        games: dict[tuple[str, str], Game] = {}
        for account in {key[0] for key in changes}:
            for game in self.steam.games(account, installed):
                games[game.key] = game
        results: list[Outcome | RefineError] = []
        for key, change in changes.items():
            game = games.get(key)
            if game is None:
                self._drop_pending(key)
                results.append(RefineError(f"Game {key[1]} is no longer in Steam, so its change was dropped."))
                continue
            try:
                want = change.get("want")
                results.append(self.repoint(game) if want == REPOINT else
                               self.turn_on(game) if want == "on" else self.turn_off(game))
            except RefineError as exc:
                results.append(exc)
        with contextlib.suppress(RefineError, OSError):
            self.remove_old_link()
        return results
