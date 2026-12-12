# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Every filesystem location Refine uses.

Refine writes only in the user's home folder.
``home`` lets tests place everything under a temporary directory; the XDG
folders follow ``XDG_CONFIG_HOME`` and ``XDG_STATE_HOME`` when they are set,
which ``from_env`` in ``refine.adapters.system`` reads. ``checkout`` is the git
checkout Refine runs from; its vendored assets live there.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

EPIC = "epic"             # Epic's launcher: its games' kind, and the scope of their defaults
EPIC_PREFIX = "epic-"     # how its games' IDs start


@dataclass(frozen=True)
class Paths:
    home: Path
    checkout: Path = Path(".")
    config_home: Path | None = None   # XDG_CONFIG_HOME, else ~/.config
    state_home: Path | None = None    # XDG_STATE_HOME, else ~/.local/state
    data_home: Path | None = None     # XDG_DATA_HOME, else ~/.local/share
    root: Path = Path("/")            # system files read (never written), for tests

    def at(self, path: str) -> Path:
        """A system path such as /etc/os-release, under ``root``."""
        return self.root / path.lstrip("/")

    # Refine's own files
    @property
    def config(self) -> Path:
        return (self.config_home or self.home / ".config") / "refine"

    @property
    def defaults_file(self) -> Path:
        return self.config / "defaults.toml"

    @property
    def epic_defaults_file(self) -> Path:
        return self.config / "epic-defaults.toml"

    def defaults_for(self, game_id: str | None) -> Path:
        """The defaults a game starts from: Steam's, or Epic's for a game from its launcher."""
        epic = game_id is not None and (game_id == EPIC or game_id.startswith(EPIC_PREFIX))
        return self.epic_defaults_file if epic else self.defaults_file

    @property
    def games_config(self) -> Path:
        return self.config / "games"

    @property
    def state(self) -> Path:
        return (self.state_home or self.home / ".local/state") / "refine"

    @property
    def games_state(self) -> Path:
        return self.state / "games"

    @property
    def pending_file(self) -> Path:
        return self.state / "pending.toml"

    @property
    def run_dir(self) -> Path:
        return self.state / "run"

    @property
    def reports(self) -> Path:
        return self.state / "reports"

    @property
    def layers(self) -> Path:
        return self.state / "layers"

    @property
    def desktop_entry(self) -> Path:
        """The Start menu's "Refine"."""
        return (self.data_home or self.home / ".local/share") / "applications/refine.desktop"

    @property
    def launcher_errors(self) -> Path:
        return self.state / "launcher-errors.log"

    # Steam (Valve's package keeps everything here; ~/.steam/steam links to it)
    @property
    def steam_root(self) -> Path:
        return self.home / ".local/share/Steam"

    @property
    def steam_userdata(self) -> Path:
        return self.steam_root / "userdata"

    @property
    def steam_libraries(self) -> Path:
        return self.steam_root / "steamapps/libraryfolders.vdf"

    @property
    def steam_pid(self) -> Path:
        return self.home / ".steam/steam.pid"

    # Epic's launcher, and the hook its games' GE-Proton runs (protonfixes always looks in ~/.config)
    @property
    def epic_root(self) -> Path:
        return (self.data_home or self.home / ".local/share") / "com.epicgames.eglv2"

    @property
    def epic_hook(self) -> Path:
        return self.home / ".config/protonfixes/localfixes/default.py"

    @property
    def epic_failed(self) -> Path:
        """What the hook leaves when Refine couldn't prepare a launch."""
        return self.state / "epic-hook-failed.json"

    # System facts (read only)
    @property
    def os_release(self) -> Path:
        return self.at("/etc/os-release")

    # The checkout
    @property
    def run_script(self) -> Path:
        """What a game's launch options name: ``<checkout>/refine-run``."""
        return self.checkout / "refine-run"

    @property
    def assets(self) -> Path:
        return self.checkout / "assets"

    @property
    def icon(self) -> Path:
        """The Start menu entry's icon."""
        return self.assets / "logo/refine.svg"
