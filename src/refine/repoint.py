# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""``refine --repoint``: after Refine's folder moved, with no screen.

Refine used to be installed in ``~/refine`` and is in /opt/refine now; whatever
moved it (Respec, or install.sh) left a link in its place and runs this, as the
user. The games turned on in Refine name the link's ``refine-run`` in their launch
options: while Steam is closed they're made to name this copy's, and the link is
removed once nothing names it. With Steam open it changes nothing, and the app
does it the next time it's opened. The Start menu entry and the hook for Epic's
games follow the move too, as at each start of the app.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import sys

from refine.adapters.library import Outcome


def main(argv: list[str] | None = None) -> int:
    from refine.adapters import desktop
    from refine.adapters.files import Files
    from refine.adapters.library import Library
    from refine.adapters.steam import Steam
    from refine.adapters.store import Store
    from refine.adapters.system import paths_from_env

    parser = argparse.ArgumentParser(prog="refine --repoint")
    parser.add_argument("--checkout", default=os.getcwd())
    args = parser.parse_args(argv)
    paths = paths_from_env(args.checkout)
    files = Files(paths.home)
    with contextlib.suppress(Exception):
        desktop.install(files, paths)
    library = Library(paths, Steam(paths.steam_root, files), Store(files))
    with contextlib.suppress(Exception):
        library.epic.refresh()
    try:
        results = library.follow_move()
    except Exception as exc:  # noqa: BLE001   # the app does it when it's next opened
        print(f"Refine: the games' launch options weren't changed: {getattr(exc, 'what', exc)}", file=sys.stderr)
        return 0
    for result in results:
        print(f"Refine: {result.message if isinstance(result, Outcome) else getattr(result, 'what', result)}")
    if library.old_link.is_symlink():
        print(f"Refine: {library.old_link} stays until the games that name it are changed, with Steam closed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
