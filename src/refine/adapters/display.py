# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""The display's refresh rate, for a frame cap at "the display's refresh rate"."""

from __future__ import annotations

import json
import subprocess
from typing import Any


def refresh_from_kscreen(data: dict[str, Any]) -> int | None:
    """The highest current refresh rate of the enabled outputs, rounded down."""
    best = None
    for output in data.get("outputs", []):
        if not output.get("enabled"):
            continue
        current = output.get("currentModeId")
        for mode in output.get("modes", []):
            if str(mode.get("id")) == str(current) and isinstance(mode.get("refreshRate"), int | float):
                rate = int(mode["refreshRate"])
                best = rate if best is None else max(best, rate)
    return best


def refresh_rate(timeout: float = 2.0) -> int | None:
    try:
        result = subprocess.run(["kscreen-doctor", "-j"], capture_output=True, text=True, timeout=timeout,
                                check=False)
        return refresh_from_kscreen(json.loads(result.stdout)) if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
