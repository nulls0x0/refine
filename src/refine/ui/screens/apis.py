# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Setting a game's APIs by hand: they replace detection until cleared."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Label, SelectionList, Static

from refine.adapters.settings import KNOWN_APIS
from refine.core.plan import API_NAMES
from refine.core.wording import apis_text


class ApisScreen(ModalScreen[list[str] | None | bool]):
    """Dismissed with the APIs chosen, None to go back to detection, or False to change nothing."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, game: str, detected: frozenset[str], by_hand: frozenset[str] | None) -> None:
        super().__init__()
        self.game = game
        self.detected = detected
        self.by_hand = by_hand

    def compose(self) -> ComposeResult:
        chosen = self.by_hand if self.by_hand is not None else self.detected
        with Vertical(classes="dialog"):
            yield Label(f"{self.game}: the APIs it uses", classes="dialog-title")
            yield Static(apis_text(self.detected), classes="help")
            yield SelectionList[str](*[(API_NAMES.get(a, a), a, a in chosen) for a in KNOWN_APIS], id="apis")
            with Horizontal(classes="buttons"):
                yield Button("Cancel", id="cancel")
                yield Button("Use detection", id="detect", disabled=self.by_hand is None)
                yield Button("Set by hand", id="save", variant="primary")

    def on_mount(self) -> None:
        self.query_one("#apis", SelectionList).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "save":
            self.dismiss(list(self.query_one("#apis", SelectionList).selected))
        elif event.button.id == "detect":
            self.dismiss(None)
        else:
            self.dismiss(False)

    def action_cancel(self) -> None:
        self.dismiss(False)
