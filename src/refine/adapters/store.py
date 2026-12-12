# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Refine's TOML files under ~/.config/refine and ~/.local/state/refine, written atomically.

Each file carries ``schema = 1``. A file that can't be read is reported, never
silently replaced: ``read`` returns its problem and
an empty table, and ``write`` refuses to overwrite a file that last failed to
parse until the caller says so.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import tomli_w

from refine.adapters.files import Files
from refine.core.errors import RefineError

SCHEMA = 1


@dataclass
class Loaded:
    data: dict[str, Any] = field(default_factory=dict)
    problem: str = ""        # why the file couldn't be read ("" when it could, or doesn't exist)


def strip_none(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: strip_none(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [strip_none(v) for v in value if v is not None]
    return value


class Store:
    def __init__(self, files: Files) -> None:
        self.files = files
        self.damaged: set[Path] = set()

    def read(self, path: Path) -> Loaded:
        text = self.files.read(path)
        if text is None:
            self.damaged.discard(path)
            return Loaded()
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError as exc:
            self.damaged.add(path)
            return Loaded(problem=f"{path} can't be read: {exc}")
        schema = data.pop("schema", SCHEMA)
        if schema != SCHEMA:
            self.damaged.add(path)
            return Loaded(problem=f"{path} was written by a newer Refine (schema {schema}).")
        self.damaged.discard(path)
        return Loaded(data)

    def write(self, path: Path, data: dict[str, Any], *, replace_damaged: bool = False) -> None:
        if path in self.damaged and not replace_damaged:
            raise RefineError(f"{path} couldn't be read, so Refine won't overwrite it.",
                              next="Fix or remove the file, then try again.")
        self.files.write(path, tomli_w.dumps({"schema": SCHEMA, **strip_none(data)}))
        self.damaged.discard(path)

    def remove(self, path: Path) -> None:
        self.files.remove(path)
        self.damaged.discard(path)
