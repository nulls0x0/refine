# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Write Refine's vkBasalt layer manifest for one copy, with Refine's own code (used by the probes).

    manifest.py ge <GE-Proton folder> <out folder>
    manifest.py ubuntu - <out folder>

Prints the library path the manifest names, or why there's no such copy (exit 1).
"""

import json
import sys
from pathlib import Path

from refine.adapters import proton, vkbasalt


def main(argv: list[str]) -> int:
    kind, folder, out = argv
    if kind == "ge":
        info = proton.read(Path(folder))
        copy = vkbasalt.choose(info, {})
        if copy.name == "ubuntu":
            print(f"{folder} has no vkBasalt of its own")
            return 1
    else:
        copy = vkbasalt.choose(None, {})
        if not copy.library_path:
            print(copy.library.why)
            return 1
    Path(out).mkdir(parents=True, exist_ok=True)
    (Path(out) / vkbasalt.MANIFEST).write_text(json.dumps(vkbasalt.manifest(copy), indent=2) + "\n")
    print(copy.library_path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
