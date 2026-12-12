# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Watching the game while it runs: a thread that scans /proc every few seconds."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

from refine.adapters.proc import Scanner

FIRST, EVERY = 1.0, 3.0


class Watcher:
    def __init__(self, scanner: Scanner, first: float = FIRST, every: float = EVERY) -> None:
        self.scanner = scanner
        self.first = first
        self.every = every
        self.stopped = threading.Event()
        self.failure = ""
        self.thread = threading.Thread(target=self._loop, name="refine-watch", daemon=True)

    def start(self) -> None:
        self.thread.start()

    def _loop(self) -> None:
        wait = self.first
        while not self.stopped.wait(wait):
            try:
                self.scanner.scan()
            except Exception as exc:  # noqa: BLE001  (watching must never touch the game)
                self.failure = f"{type(exc).__name__}: {exc}"
                return
            wait = self.every

    def stop(self) -> None:
        self.stopped.set()
        if self.thread.is_alive():
            self.thread.join(timeout=5)


class Background:
    """One call in a thread, so the game never waits for it (the vkd3d-proton release lookup)."""

    def __init__(self, call: Callable[[], Any]) -> None:
        self.call = call
        self.result: Any = None
        self.failure = ""
        self.thread = threading.Thread(target=self._run, name="refine-lookup", daemon=True)

    def start(self) -> None:
        self.thread.start()

    def _run(self) -> None:
        try:
            self.result = self.call()
        except Exception as exc:  # noqa: BLE001
            self.failure = f"{type(exc).__name__}: {exc}"

    def wait(self, timeout: float) -> bool:
        """Whether it finished within ``timeout`` seconds."""
        self.thread.join(timeout)
        return not self.thread.is_alive()
