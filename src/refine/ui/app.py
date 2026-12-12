# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""The Textual application.

Runs as the user, like everything in Refine. System access goes through the
``system`` object it's given, so tests can hand it a fake. Respec updates Refine.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import sys
from typing import Any

from textual import events
from textual.app import App
from textual.binding import Binding
from textual.widgets import Input

from refine import __version__
from refine.core import datafiles
from refine.core.platform import check
from refine.core.wording import problems_text
from refine.ui.widgets.dialogs import ConfirmScreen, MessageScreen


class RefineApp(App[int]):
    TITLE = "Refine"
    SUB_TITLE = f"v{__version__}"
    CSS_PATH = "app.tcss"
    BINDINGS = [Binding("ctrl+c", "interrupt", "Quit", show=False, priority=True),
                Binding("ctrl+q", "interrupt", "Quit", show=False, priority=True)]

    def __init__(self, system: Any, library: Any) -> None:
        super().__init__()
        self.system = system
        self.library = library
        self.exit_message = ""

    async def on_mount(self) -> None:
        problems = check(self.system.facts(), datafiles.platform())
        if problems:
            def quit_after(_: object) -> None:
                self.exit_message = "Refine can't run on this computer:\n\n" + problems_text(problems)
                self.exit(1)

            await self.push_screen(MessageScreen("Refine can't run on this computer", problems_text(problems),
                                                 button="Quit"), quit_after)
            return
        from refine.ui.screens.home import HomeScreen

        await self.push_screen(HomeScreen())

    def on_descendant_focus(self, event: events.DescendantFocus) -> None:
        """A pre-filled input selects its text when focused, so typing replaces the
        value instead of being inserted before it (as in Respec)."""
        widget = event.widget
        if isinstance(widget, Input) and widget.value:
            self.call_after_refresh(widget.action_select_all)

    def show_error(self, exc: Exception, title: str = "That didn't work") -> None:
        what = getattr(exc, "what", str(exc))
        follow = getattr(exc, "next", "")
        self.push_screen(MessageScreen(title, f"{what}\n\nWhat to try next: {follow}" if follow else what))

    async def action_interrupt(self) -> None:
        def answer(yes: bool | None) -> None:
            if yes:
                self.exit(0)

        await self.push_screen(ConfirmScreen("Quit Refine?", "Settings are saved as you change them, so it's "
                                             "safe to quit.", confirm="Quit", cancel="Stay", danger=False), answer)


def main(argv: list[str] | None = None) -> int:
    from refine.adapters import desktop
    from refine.adapters.files import Files
    from refine.adapters.library import Library
    from refine.adapters.steam import Steam
    from refine.adapters.store import Store
    from refine.adapters.system import System, paths_from_env

    parser = argparse.ArgumentParser(prog="refine")
    parser.add_argument("--checkout", default=os.getcwd())
    args, _ = parser.parse_known_args(argv)
    paths = paths_from_env(args.checkout)
    files = Files(paths.home)
    with contextlib.suppress(Exception):      # the Start menu entry is a convenience: never in the way
        desktop.install(files, paths)
    library = Library(paths, Steam(paths.steam_root, files), Store(files))
    with contextlib.suppress(Exception):      # an out-of-date hook still works
        library.epic.refresh()
    with contextlib.suppress(Exception):      # moved from ~/refine: its games wait to name this copy
        library.queue_repoints()
        library.remove_old_link()
    app = RefineApp(System(paths), library)
    code = app.run()
    if app.exit_message:
        print(app.exit_message, file=sys.stderr)
    return code if isinstance(code, int) else 0
