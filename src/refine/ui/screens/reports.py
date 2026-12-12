# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""A game's last launch reports, newest first."""

from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.screen import Screen
from textual.widgets import Footer, Header, OptionList, Static
from textual.widgets.option_list import Option

from refine.adapters.library import Entry
from refine.core import reportview


class ReportsScreen(Screen[None]):
    BINDINGS = [Binding("escape", "back", "Back")]

    def __init__(self, entry: Entry) -> None:
        super().__init__()
        self.entry = entry
        self.reports: list[dict[str, Any]] = []

    def compose(self) -> ComposeResult:
        app: Any = self.app
        reports = app.library.reports
        for path in reversed(reports.files(self.entry.game.id)):
            loaded = reports.store.read(path)
            if not loaded.problem:
                self.reports.append(loaded.data)
        yield Header()
        yield OptionList(*[Option(reportview.summary(r), id=str(i)) for i, r in enumerate(self.reports)],
                         id="report-list")
        with VerticalScroll(id="report-body"):
            yield Static("No launches with Refine yet." if not self.reports else "", id="report-text",
                         markup=False)
        yield Footer()

    def on_mount(self) -> None:
        self.title = self.entry.game.name
        self.sub_title = "Launch reports"
        listing = self.query_one("#report-list", OptionList)
        listing.display = bool(self.reports)
        if self.reports:
            listing.highlighted = 0
            listing.focus()
            self.show(0)

    def show(self, index: int) -> None:
        self.query_one("#report-text", Static).update(reportview.details(self.reports[index]))

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        if event.option.id is not None:
            self.show(int(event.option.id))

    def action_back(self) -> None:
        self.app.pop_screen()
