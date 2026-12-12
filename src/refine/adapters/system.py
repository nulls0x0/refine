# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""What the app needs from the system, behind one object so tests can fake it."""

from __future__ import annotations

import os
import platform as py_platform
import subprocess
from collections.abc import Mapping
from pathlib import Path

from refine.core import datafiles
from refine.core.paths import Paths
from refine.core.platform import Facts, parse_os_release


def paths_from_env(checkout: Path, environ: Mapping[str, str] | None = None) -> Paths:
    """Paths for this user, following HOME and XDG_CONFIG_HOME, XDG_STATE_HOME and XDG_DATA_HOME when set."""
    env = os.environ if environ is None else environ

    def xdg(name: str) -> Path | None:
        value = env.get(name, "")
        return Path(value) if value and os.path.isabs(value) else None

    home = env.get("HOME", "")
    return Paths(home=Path(home) if home and os.path.isabs(home) else Path.home(), checkout=Path(checkout).resolve(),
                 config_home=xdg("XDG_CONFIG_HOME"), state_home=xdg("XDG_STATE_HOME"), data_home=xdg("XDG_DATA_HOME"))


def package_installed(name: str) -> bool:
    try:
        result = subprocess.run(["dpkg-query", "-W", "-f=${Status}", name], capture_output=True, text=True,
                                timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and result.stdout.strip() == "install ok installed"


class System:
    def __init__(self, paths: Paths) -> None:
        self.paths = paths

    def facts(self) -> Facts:
        table = datafiles.platform()
        try:
            release = parse_os_release(self.paths.os_release.read_text(encoding="utf-8"))
        except OSError:
            release = {}
        return Facts(release=release, machine=py_platform.machine(),
                     steam_package=package_installed(table["steam_package"]),
                     plasma=self.paths.at(table["plasma_session"]).is_file())
