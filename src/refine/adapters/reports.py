# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Launch reports on disk: ``~/.local/state/refine/reports/<id>/<time>.toml``, the last 10 kept."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from refine.adapters.store import Store
from refine.core.paths import Paths
from refine.core.report import Report

KEEP = 10


class Reports:
    def __init__(self, paths: Paths, store: Store) -> None:
        self.paths = paths
        self.store = store

    def folder(self, game_id: str) -> Path:
        return self.paths.reports / game_id

    def files(self, game_id: str) -> list[Path]:
        folder = self.folder(game_id)
        return sorted(folder.glob("*.toml")) if folder.is_dir() else []

    def write(self, report: Report) -> Path:
        stamp = report.started.replace(":", "").replace("-", "")[:15]   # 20261207T201500
        folder = self.folder(report.game)
        n = 1
        path = folder / f"{stamp}-{n:02d}.toml"   # same-second launches stay in order
        while path.exists():
            n += 1
            path = folder / f"{stamp}-{n:02d}.toml"
        self.store.write(path, report.to_toml())
        for old in self.files(report.game)[:-KEEP]:
            self.store.remove(old)
        return path

    def newest(self, game_id: str) -> tuple[Path | None, dict[str, Any] | None]:
        """The newest report that can be read, and its file."""
        for path in reversed(self.files(game_id)):
            loaded = self.store.read(path)
            if not loaded.problem:
                return path, loaded.data
        return None, None

    def latest(self, game_id: str) -> dict[str, Any] | None:
        return self.newest(game_id)[1]
