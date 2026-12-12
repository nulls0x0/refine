#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Change where Refine is published, everywhere at once.

src/refine/data/project.toml is the one place that names the repository, and Refine's code
reads it from there. A few files are read before Refine is downloaded, so they carry
copies of the addresses (COPIES below): this changes them with it.

    tools/set-repo.py --repo URL --raw URL   change either
    tools/set-repo.py --check                list copies out of step (a unit test runs it)

--raw is where main's files can be downloaded one by one: install.sh is fetched from it.
On GitHub, for https://github.com/OWNER/refine.git it is https://raw.githubusercontent.com/OWNER/refine/main.
"""

from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = "src/refine/data/project.toml"
TABLE = ""
KEYS = ("repo", "raw")
# Each file that carries a copy, and which addresses it has.
COPIES = {
    "install.sh": ("repo", "raw"),
    "README.md": ("repo", "raw"),
}


def current(root: Path) -> dict[str, str]:
    data = tomllib.loads((root / DATA).read_text(encoding="utf-8"))
    return data[TABLE] if TABLE else data


def check(root: Path) -> list[str]:
    """What is out of step: each copy that lacks an address it should have."""
    values = current(root)
    return [f"{name} doesn't have the {key} address, {values[key]}"
            for name, keys in COPIES.items() for key in keys
            if values[key] not in (root / name).read_text(encoding="utf-8")]


def change(root: Path, new: dict[str, str]) -> list[str]:
    """Each address given that differs: in the data file and in every copy. The files changed."""
    old = current(root)
    swaps = [(old[key], value.rstrip("/")) for key, value in new.items() if value and value.rstrip("/") != old[key]]
    swaps.sort(key=lambda swap: len(swap[0]), reverse=True)   # a longer address first, should one hold another
    changed = []
    for name in (DATA, *COPIES):
        path = root / name
        text = original = path.read_text(encoding="utf-8")
        for before, after in swaps:
            if name == DATA:
                key = next(k for k in KEYS if old[k] == before)
                text = text.replace(f'{key} = "{before}"', f'{key} = "{after}"')
            else:
                text = text.replace(before, after)
        if text != original:
            path.write_text(text, encoding="utf-8")
            changed.append(name)
    return changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for key in KEYS:
        parser.add_argument(f"--{key.replace('_', '-')}", dest=key, metavar="URL")
    parser.add_argument("--check", action="store_true", help="only list copies out of step")
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)   # for the tests
    args = parser.parse_args(argv)
    new = {key: getattr(args, key) for key in KEYS if getattr(args, key)}
    if not args.check and not new:
        parser.error("give an address to change, or --check")
    if new and not args.check:
        for name in change(args.root, new):
            print(f"changed {name}")
    problems = check(args.root)
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        print(f"Change the addresses with {Path(__file__).name}, not by hand: it changes the copies too.",
              file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
