# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Where Refine is published: ``data/project.toml``, the one place that names it.

install.sh and README.md carry copies, read before Refine is downloaded: ``tools/set-repo.py``
changes them all, and a unit test finds one out of step.
"""

from __future__ import annotations

from refine.core import datafiles

PROJECT: dict[str, str] = datafiles.load("project")
REPO = PROJECT["repo"]      # Refine's git repository
RAW = PROJECT["raw"]        # main's files, one by one: install.sh


def web(repo: str) -> str:
    """A repository's page: its git address without ``.git``."""
    return repo.removesuffix(".git")
