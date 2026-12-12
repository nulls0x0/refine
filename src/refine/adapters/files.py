# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""File operations: atomic writes that never go through a symlink.

From Respec's ``adapters/files.py``, cut down for a program that runs as the
user and writes only in the home folder: no owner
changes, and every write refuses a symlink anywhere between ``within`` and the
file, as Respec's Steam Play step does for Steam's files.
"""

from __future__ import annotations

import contextlib
import os
import tempfile
from pathlib import Path

from refine.core.errors import RefineError


class LinkedPath(RefineError):
    default_next = "Refine doesn't write through links. Replace the link with a folder or file, then try again."


def check_no_links(path: Path, within: Path) -> None:
    """Raise LinkedPath if ``path``, or any folder from ``within`` down to it, is a symlink.

    ``within`` itself (the home folder, say) may be a link: only what's below it is checked."""
    path, within = Path(path), Path(within)
    try:
        rel = path.relative_to(within)
    except ValueError as exc:
        raise RefineError(f"{path} isn't inside {within}.") from exc
    current = within
    for part in rel.parts:
        current = current / part
        if current.is_symlink():
            raise LinkedPath(f"{current} is a link, so Refine won't write {path}.")


class Files:
    def __init__(self, home: Path) -> None:
        self.home = Path(home)

    def write(self, path: Path, data: str | bytes, mode: int | None = None) -> bool:
        """Atomically write ``data``: a temporary file next to it, then a rename.
        Keeps an existing file's mode unless ``mode`` is given (new files get 0644).
        Returns True if the content changed."""
        path = Path(path)
        check_no_links(path, self.home)
        payload = data.encode() if isinstance(data, str) else data
        changed = True
        with contextlib.suppress(FileNotFoundError, IsADirectoryError, PermissionError):
            changed = path.read_bytes() != payload
        if mode is None:
            try:
                mode = path.stat().st_mode & 0o7777
            except FileNotFoundError:
                mode = 0o644
        self.mkdir(path.parent)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(tmp, mode)
            os.replace(tmp, path)
            dir_fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(tmp)
            raise
        return changed

    def read(self, path: Path) -> str | None:
        try:
            return Path(path).read_text(encoding="utf-8")
        except FileNotFoundError:
            return None

    def read_bytes(self, path: Path) -> bytes | None:
        try:
            return Path(path).read_bytes()
        except FileNotFoundError:
            return None

    def mkdir(self, path: Path, mode: int = 0o755) -> None:
        path = Path(path)
        check_no_links(path, self.home)
        path.mkdir(mode=mode, parents=True, exist_ok=True)

    def remove(self, path: Path) -> None:
        path = Path(path)
        check_no_links(path.parent, self.home)
        with contextlib.suppress(FileNotFoundError):
            path.unlink()
