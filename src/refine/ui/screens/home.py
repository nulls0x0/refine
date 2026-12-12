# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""The main screen: the menu beside the list of Steam's games or Epic's."""

from __future__ import annotations

from typing import Any

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import DataTable, Footer, Header, Input, OptionList, Static
from textual.widgets.option_list import Option

from refine.adapters import epic
from refine.adapters.library import Entry, Library, Outcome
from refine.core import wording
from refine.core.errors import RefineError
from refine.core.gamestatus import BAD, OK, WARN
from refine.ui.widgets.dialogs import ConfirmScreen, MessageScreen

STEAM, EPIC = "steam", "epic"          # the two lists
MENU = [(STEAM, "Steam games"), (EPIC, "Epic games"), ("steam-defaults", "Steam defaults"),
        ("epic-defaults", "Epic defaults"), ("apply", "Apply now"), ("about", "About"), ("quit", "Quit")]
MARKS = {OK: "[green]✓[/]", WARN: "[yellow]![/]", BAD: "[red]✗[/]"}   # as Respec's status marks
OFF_MARK = "[dim]·[/]"


def mark(entry: Entry) -> Text:
    if entry.status.mark == OK and not entry.status.on:
        return Text.from_markup(OFF_MARK)
    return Text.from_markup(MARKS[entry.status.mark])


class HomeScreen(Screen[None]):
    BINDINGS = [Binding("space", "toggle", "On/off"), Binding("slash", "filter", "Filter"),
                Binding("a", "apply", "Apply now", show=False)]

    def __init__(self) -> None:
        super().__init__()
        self.entries: list[Entry] = []
        self.steam_open: bool | None = None
        self.filter = ""
        self.list = STEAM

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal():
            yield OptionList(*[Option(label, id=key) for key, label in MENU], id="menu")
            with Vertical(id="dashboard"):
                yield Static("", id="steam-line", classes="help")
                yield Input(placeholder="Filter by name (/)", id="filter", compact=True)
                yield DataTable(id="games", cursor_type="row", zebra_stripes=False)
        yield Footer()

    @property
    def library(self) -> Library:
        app: Any = self.app
        return app.library

    def on_mount(self) -> None:
        self.refresh_games()
        if self.library.pending() and not self.library.steam.running():
            self.apply_pending(quiet=True)
        self.query_one("#games", DataTable).focus()
        self.set_interval(3, self.watch_steam)
        self.run_worker(self.look_up_builds, thread=True, exclusive=True, group="lookups")

    def look_up_builds(self) -> None:
        """Find each installed Proton's vkd3d-proton release. Quiet when offline: tried again later."""
        try:
            found = self.library.look_up_builds()
        except Exception:  # noqa: BLE001  (a lookup must never take the app down)
            return
        if found:
            self.app.call_from_thread(self.notify, "\n".join(found), timeout=6)
            self.app.call_from_thread(self.refresh_games)

    def watch_steam(self) -> None:
        """Steam opened or closed: the notice and any waiting changes' text change with it."""
        if self.library.steam.running() != self.steam_open:
            self.refresh_games()

    # The list
    def refresh_games(self) -> None:
        table = self.query_one("#games", DataTable)
        keep = table.cursor_row if table.row_count else 0
        try:
            everything = self.library.epic_entries() if self.list == EPIC else self.library.steam_entries()
            wanted = self.filter.casefold()
            self.entries = [e for e in everything if wanted in e.game.name.casefold()]
        except RefineError as exc:
            self.entries = []
            self.query_one("#steam-line", Static).update(
                f"Refine can't read {self.list.capitalize()}'s files: {exc.what}")
            table.clear(columns=True)
            return
        several = len({e.account.id for e in everything}) > 1
        table.clear(columns=True)
        table.add_column(" ", key="mark", width=1)
        table.add_column(f"{self.list.capitalize()} games", key="game")
        if several:
            table.add_column("Account", key="account")
        table.add_column("Status", key="status")
        for index, entry in enumerate(self.entries):
            cells: list[Any] = [mark(entry), entry.game.name]
            if several:
                cells.append(entry.account.name)
            cells.append(entry.status.text)
            table.add_row(*cells, key=str(index))
        if self.entries:
            table.move_cursor(row=min(keep, len(self.entries) - 1))
        self.update_steam_line(several, bool(everything))
        self.query_one("#menu", OptionList).get_option("apply").disabled = not self.library.pending()

    def update_steam_line(self, several: bool, any_games: bool) -> None:
        accounts = sorted({e.account.name for e in self.entries})
        self.steam_open = self.library.steam.running()
        self.query_one("#steam-line", Static).update(wording.list_line(
            self.list == EPIC, "" if several or not accounts else accounts[0], any_games, bool(self.entries),
            self.filter, self.steam_open))

    def selected(self) -> Entry | None:
        table = self.query_one("#games", DataTable)
        if not self.entries or table.cursor_row is None or table.cursor_row >= len(self.entries):
            return None
        return self.entries[table.cursor_row]

    # Actions
    async def action_toggle(self) -> None:
        entry = self.selected()
        if entry is None:
            return
        try:
            if entry.status.mark == BAD and not entry.status.on:
                await self.repair(entry)
            elif entry.status.on:
                self.done(self.library.turn_off(entry.game))
            else:
                await self.turn_on(entry)
        except RefineError as exc:
            self.app_any.show_error(exc)
        self.refresh_games()

    @property
    def app_any(self) -> Any:
        return self.app

    async def turn_on(self, entry: Entry) -> None:
        names = self.library.managed_variables(entry.game)
        anticheat = self.library.epic.anticheat(entry.game.id) if entry.game.kind == epic.KIND else ""
        if names or anticheat:
            text = wording.anticheat_text(entry.game.name, anticheat) if anticheat else \
                wording.replaced_text(entry.game.name, names)

            def answer(yes: bool | None) -> None:
                if yes:
                    try:
                        self.done(self.library.turn_on(entry.game))
                    except RefineError as exc:
                        self.app_any.show_error(exc)
                    self.refresh_games()

            await self.app.push_screen(ConfirmScreen(f"Turn on {entry.game.name}?", text, confirm="Turn on",
                                                     cancel="Cancel", danger=bool(anticheat)), answer)
            return
        self.done(self.library.turn_on(entry.game))

    async def repair(self, entry: Entry) -> None:
        def answer(yes: bool | None) -> None:
            try:
                if yes:
                    self.done(self.library.turn_on(entry.game))
                else:
                    self.library.forget(entry.game)
            except RefineError as exc:
                self.app_any.show_error(exc)
            self.refresh_games()

        title, text = wording.repair_question(entry.game.name, entry.game.kind == epic.KIND)
        await self.app.push_screen(ConfirmScreen(title, text, confirm="Add it back", cancel="Leave it off",
                                                 danger=False), answer)

    def done(self, outcome: Outcome) -> None:
        self.notify(outcome.message, timeout=4)

    def action_apply(self) -> None:
        self.apply_pending(quiet=False)

    def apply_pending(self, quiet: bool) -> None:
        try:
            results = self.library.apply_pending()
        except RefineError as exc:
            if not quiet:
                self.app_any.show_error(exc, "Changes still waiting")
            return
        problems = [str(getattr(r, "what", r)) for r in results if isinstance(r, RefineError)]
        made = [r.message for r in results if isinstance(r, Outcome)]
        self.refresh_games()
        if problems:
            self.app.push_screen(MessageScreen("Some changes couldn't be made", "\n\n".join(made + problems)))
        elif made and not quiet:
            self.notify("\n".join(made), timeout=5)
        elif made:
            self.notify("Changes waiting for Steam to close were made:\n" + "\n".join(made), timeout=6)

    async def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        app: Any = self.app
        if event.option.id in (STEAM, EPIC):
            self.show_list(event.option.id)
        elif event.option.id in ("steam-defaults", "epic-defaults"):
            from refine.ui.screens.settings import SettingsScreen

            await app.push_screen(SettingsScreen(epic=event.option.id == "epic-defaults"))
        elif event.option.id == "apply":
            self.action_apply()
        elif event.option.id == "about":
            await app.push_screen(MessageScreen(*wording.ABOUT_REFINE))
        elif event.option.id == "quit":
            await app.action_interrupt()

    def show_list(self, which: str) -> None:
        """Steam's games or Epic's, from the top and unfiltered."""
        table = self.query_one("#games", DataTable)
        if which != self.list:
            self.list = which
            self.filter = ""
            with self.prevent(Input.Changed):
                self.query_one("#filter", Input).value = ""
            table.clear()
            self.refresh_games()
        table.focus()

    # The filter
    def action_filter(self) -> None:
        self.query_one("#filter", Input).focus()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "filter":
            self.filter = event.value.strip()
            self.refresh_games()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "filter":
            self.query_one("#games", DataTable).focus()

    def on_key(self, event: events.Key) -> None:
        box = self.query_one("#filter", Input)
        if event.key in ("escape", "down") and box.has_focus:
            event.stop()
            if event.key == "escape":
                box.value = ""
            self.query_one("#games", DataTable).focus()

    async def on_data_table_row_selected(self, _event: DataTable.RowSelected) -> None:
        entry = self.selected()
        if entry is not None:
            from refine.ui.screens.settings import SettingsScreen

            await self.app.push_screen(SettingsScreen(entry))

    def on_screen_resume(self) -> None:
        self.refresh_games()
