# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Loading of the TOML data files bundled with Refine.

These files are part of the package, not system state, so reading them keeps
``refine.core`` free of system access.
"""

from __future__ import annotations

import tomllib
from functools import cache
from importlib import resources
from typing import Any


@cache
def load(name: str) -> dict[str, Any]:
    """Return the parsed contents of ``src/refine/data/<name>.toml``."""
    text = resources.files("refine.data").joinpath(f"{name}.toml").read_text(encoding="utf-8")
    return tomllib.loads(text)


def platform() -> dict[str, Any]:
    return load("platforms")["platform"]
