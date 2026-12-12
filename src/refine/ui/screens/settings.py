# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""The settings form, for the defaults or one game.

Each value is checked as it changes and saved at once through the validator;
the game's next launch uses it. A row shows where its value comes from, a
problem with what its file holds, and why it's greyed; the help pane beside the
form follows the focus.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.screen import Screen
from textual.widget import Widget
from textual.widgets import Footer, Header, Input, Label, Select, Static, Switch

from refine.adapters import settings
from refine.adapters.library import Entry, Library
from refine.core import form, reportview, wording
from refine.core.errors import RefineError
from refine.core.gamestatus import BAD, WARN
from refine.core.paths import EPIC
from refine.core.rules import Rule, Rules, load
from refine.core.validate import describe, validate
from refine.ui.widgets.dialogs import ConfirmScreen, MessageScreen
from refine.ui.widgets.slider import SliderField

NUMBER = -1           # the frame cap's "a number" choice in its drop-down
COLOURS = {WARN: "yellow", BAD: "red"}


def row_id(rule: Rule) -> str:
    return "row-" + rule.id.replace(".", "-")


def parse(rule: Rule, text: str, lo: float, hi: float, precision: int) -> tuple[Any, str | None]:
    """Typed text -> (value, None) or (None, what's allowed)."""
    try:
        number = Decimal(text.strip())
    except InvalidOperation:
        number = None
    value: Any = None
    if number is not None and number.is_finite():
        value = int(number) if precision == 0 and number == number.to_integral_value() else float(number)
    problem = validate(rule, value) if value is not None else "x"
    if problem is None and lo <= value <= hi:
        return value, None
    return None, describe(lo, hi, precision)


class SettingsScreen(Screen[None]):
    BINDINGS = [Binding("escape", "back", "Back"), Binding("u", "use_default", "Use default"),
                Binding("p", "apis", "APIs"), Binding("r", "reports", "Reports"),
                Binding("l", "allowances", "Allowances"), Binding("x", "remove_unknown", "Remove unknown")]
    GAME_ONLY = ("apis", "reports", "allowances")

    def __init__(self, entry: Entry | None = None, epic: bool = False) -> None:
        """A game's settings, or without one Steam's defaults, or Epic's."""
        super().__init__()
        self.entry = entry
        self.launcher = "Epic" if epic else "Steam"
        self.target = entry.game.id if entry else EPIC if epic else None      # whose file
        self.rules: Rules = load()
        self.rows: dict[str, form.Row] = {}
        self.current: str = ""

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        """Hide the keys that do nothing here: the game's parts on the defaults, X without unknown names."""
        if action in self.GAME_ONLY:
            return self.entry is not None
        if action == "remove_unknown":
            return bool(self.rows) and bool(form.unknown(self.rules, self.scope.own))
        return True

    # Where things are
    @property
    def library(self) -> Library:
        app: Any = self.app
        return app.library

    @property
    def game(self) -> str | None:
        return self.entry.game.id if self.entry else None

    def read(self) -> tuple[settings.Scope, settings.GameSettings | None]:
        lib = self.library
        scope = settings.read_scope(lib.store, lib.paths, self.target)
        found = settings.load(lib.store, lib.paths, self.rules, self.game) if self.game else None
        return scope, found

    def compute(self) -> None:
        lib = self.library
        self.scope, self.found = self.read()
        inherited = settings.defaults_values(lib.store, lib.paths, self.rules, self.game) if self.game else None
        apis = self.found.apis if self.found else None
        self.rows = {r.rule.id: r for r in form.rows(self.rules, self.scope.own, inherited, apis, self.game
                                                    is not None)}

    # Building the form
    def compose(self) -> ComposeResult:
        self.compute()
        yield Header()
        with Horizontal():
            with VerticalScroll(id="form"):
                yield Static("", id="about", classes="help")
                group = ""
                for rule in self.rules.settings:
                    if rule.group != group:
                        group = rule.group
                        yield Label(form.GROUPS.get(group, group), classes="group")
                    with Horizontal(id=row_id(rule), classes="row"):
                        yield Label(rule.title, classes="name")
                        yield self.control(self.rows[rule.id])
                        yield Static("", classes="source")
            with VerticalScroll(id="help-pane"):
                yield Static("", id="help-text")
        yield Footer()

    def control(self, row: form.Row) -> Widget:
        rule = row.rule
        if rule.control == "switch":
            return Switch(bool(row.value), animate=False)
        if rule.control == "slider":
            assert rule.min is not None and rule.max is not None and rule.step is not None
            return SliderField(rule.min, rule.max, rule.step, rule.precision, float(row.value),
                               lambda text, r=rule: parse(r, text, r.min, r.max, r.precision))  # type: ignore[misc]
        options = [(label, index) for index, label in enumerate(rule.labels)]
        if rule.number:
            options.append(("A number", NUMBER))
            box = Input(str(row.value) if isinstance(row.value, int) and row.value not in rule.choices else "",
                        restrict=r"[0-9]*", classes="number", compact=True)
            box.display = not self.is_choice(rule, row.value)
            return Horizontal(Select(options, value=self.choice_index(rule, row.value), allow_blank=False,
                                     compact=True), box, classes="with-number")
        return Select(options, value=self.choice_index(rule, row.value), allow_blank=False, compact=True)

    @staticmethod
    def is_choice(rule: Rule, value: Any) -> bool:
        return value in rule.choices and type(value) in {type(c) for c in rule.choices}

    def choice_index(self, rule: Rule, value: Any) -> int:
        return rule.choices.index(value) if self.is_choice(rule, value) else NUMBER

    def on_mount(self) -> None:
        self.title = self.entry.game.name if self.entry else f"Your {self.launcher} defaults"
        self.sub_title = "Settings" if self.entry else f"Every {self.launcher} game starts from these"
        self.show()
        first = self.query(".row").first()
        focusable = [w for w in first.query("*") if w.focusable]
        if focusable:
            focusable[0].focus()

    # Showing state
    def show(self) -> None:
        """Markers, greyed rows, the top lines and the help: everything but the controls' values."""
        for row in self.rows.values():
            widget = self.query_one(f"#{row_id(row.rule)}")
            widget.set_class(bool(row.greyed), "-greyed")
            widget.set_class(bool(row.problem), "-invalid")
            source = self.query_one(f"#{row_id(row.rule)} .source", Static)
            source.update("[red]invalid[/]" if row.problem else "own" if row.own and self.game else
                          "set" if row.own else "")
        self.query_one("#about", Static).update(self.about())
        self.refresh_bindings()
        self.show_help()

    def about(self) -> str:
        status = last = None
        if self.entry is not None:
            status, last = self.entry.status, self.library.reports.latest(self.entry.game.id)
        lines = wording.about(self.launcher, self.scope.problem, form.unknown(self.rules, self.scope.own), status,
                              self.found, last)
        return "\n".join(f"[{COLOURS[mark]}]{text}[/]" if mark in COLOURS else text for mark, text in lines)

    def show_help(self) -> None:
        row = self.rows.get(self.current)
        text = form.help_text(self.rules, row, self.game is not None) if row else \
            "Move to a setting to see what it does."
        self.query_one("#help-text", Static).update(text)

    def row_of(self, widget: Widget | None) -> form.Row | None:
        while widget is not None:
            if widget.id and widget.id.startswith("row-"):
                return next((r for r in self.rows.values() if row_id(r.rule) == widget.id), None)
            widget = widget.parent  # type: ignore[assignment]
        return None

    def on_descendant_focus(self, event: events.DescendantFocus) -> None:
        row = self.row_of(event.widget)
        if row is not None and row.rule.id != self.current:
            self.current = row.rule.id
            self.show_help()

    # Changes
    def save(self, row: form.Row, value: Any) -> None:
        if value == row.value and type(value) is type(row.value) and not row.problem:
            return                      # the control caught up with the file: nothing new
        try:
            settings.save_value(self.library.store, self.library.paths, self.rules, self.target, row.rule.id, value)
        except (settings.InvalidValue, RefineError) as exc:
            self.app.push_screen(MessageScreen("That value wasn't saved", str(getattr(exc, "what", exc))))
            return
        self.compute()
        self.show()

    def on_switch_changed(self, event: Switch.Changed) -> None:
        row = self.row_of(event.switch)
        if row is not None:
            self.save(row, event.value)

    def on_select_changed(self, event: Select.Changed) -> None:
        row = self.row_of(event.select)
        if row is None or not isinstance(event.value, int):
            return
        rule = row.rule
        if event.value == NUMBER:
            box = self.query_one(f"#{row_id(rule)} Input.number", Input)
            box.display = True
            if self.is_choice(rule, row.value):
                start = 60 if rule.number and rule.number["min"] <= 60 <= rule.number["max"] else rule.number["min"]
                box.value = str(start)
                self.save(row, start)
            box.focus()
            return
        if rule.number:
            self.query_one(f"#{row_id(rule)} Input.number", Input).display = False
        self.save(row, rule.choices[event.value])

    def on_input_changed(self, event: Input.Changed) -> None:
        if not event.input.has_class("number"):
            return
        row = self.row_of(event.input)
        if row is None or not row.rule.number:
            return
        number = row.rule.number
        value, problem = parse(row.rule, event.value, number["min"], number["max"], number.get("precision", 0))
        event.input.set_class(value is None, "-refused")
        if value is None:
            self.query_one("#help-text", Static).update(f"[red]Allowed: {problem}[/]\n\n" +
                                                        form.help_text(self.rules, row, self.game is not None))
            return
        self.save(row, value)

    def on_descendant_blur(self, event: events.DescendantBlur) -> None:
        widget = event.widget
        if isinstance(widget, Input) and widget.has_class("number") and widget.has_class("-refused"):
            row = self.row_of(widget)
            if row is not None:
                widget.value = str(row.value) if isinstance(row.value, int) else ""
                widget.remove_class("-refused")
                self.show_help()

    def on_slider_field_changed(self, event: SliderField.Changed) -> None:
        row = self.row_of(event.field)
        if row is not None:
            self.save(row, round(event.value, row.rule.precision) if row.rule.precision else int(event.value))

    def on_slider_field_problem(self, event: SliderField.Problem) -> None:
        row = self.row_of(event.field)
        if row is None:
            return
        help_text = form.help_text(self.rules, row, self.game is not None)
        self.query_one("#help-text", Static).update(f"[red]Allowed: {event.message}[/]\n\n{help_text}"
                                                    if event.message else help_text)

    def set_control(self, row: form.Row) -> None:
        """Put a row's control back to the value that applies (after Use default)."""
        widget = self.query_one(f"#{row_id(row.rule)}")
        rule = row.rule
        if rule.control == "switch":
            widget.query_one(Switch).value = bool(row.value)
        elif rule.control == "slider":
            field = widget.query_one(SliderField)
            field.value = float(row.value)
            field.slider.set_value(float(row.value), announce=False)
            field._echo = True                                  # noqa: SLF001
            field.box.value = field.text(float(row.value))
        else:
            widget.query_one(Select).value = self.choice_index(rule, row.value)
            if rule.number:
                box = widget.query_one("Input.number", Input)
                box.display = not self.is_choice(rule, row.value)
                box.value = str(row.value) if box.display else ""

    def action_use_default(self) -> None:
        row = self.rows.get(self.current)
        if row is None or not (row.own or row.problem):
            self.notify("This setting already uses the default.", timeout=3)
            return
        try:
            settings.use_default(self.library.store, self.library.paths, self.target, [row.rule.id])
        except RefineError as exc:
            self.app.push_screen(MessageScreen("That didn't work", exc.what))
            return
        self.compute()
        self.set_control(self.rows[row.rule.id])
        self.show()

    def action_remove_unknown(self) -> None:
        extra = form.unknown(self.rules, self.scope.own)
        if not extra:
            return

        def answer(yes: bool | None) -> None:
            if yes:
                settings.use_default(self.library.store, self.library.paths, self.target, extra)
                self.compute()
                self.show()

        self.app.push_screen(ConfirmScreen(*wording.unknown_question(extra), confirm="Remove"), answer)

    # The game's parts
    def action_apis(self) -> None:
        if self.entry is None or self.found is None:
            return
        from refine.ui.screens.apis import ApisScreen

        def done(choice: list[str] | None | bool) -> None:
            if choice is False:
                return
            settings.set_apis_by_hand(self.library.store, self.library.paths, self.entry.game.id,  # type: ignore[union-attr]
                                      None if choice is None else list(choice))  # type: ignore[arg-type]
            self.compute()
            self.show()

        self.app.push_screen(ApisScreen(self.entry.game.name, self.found.detected, self.found.by_hand), done)

    def action_reports(self) -> None:
        if self.entry is None:
            return
        from refine.ui.screens.reports import ReportsScreen

        self.app.push_screen(ReportsScreen(self.entry))

    def action_allowances(self) -> None:
        if self.entry is None or self.found is None:
            return
        last = self.library.reports.latest(self.entry.game.id)
        needed = {k: v for k, v in reportview.allowances_needed(last).items() if k not in self.found.allowed}
        game = self.entry.game

        def change(layer: str, allowed: bool) -> None:
            settings.set_allowed(self.library.store, self.library.paths, game.id, layer, allowed)
            self.compute()
            self.show()

        if needed:
            layer, reason = next(iter(sorted(needed.items())))
            self.app.push_screen(ConfirmScreen(*wording.allow_question(game.name, layer, reason), confirm="Allow"),
                                 lambda yes: change(layer, True) if yes else None)
        elif self.found.allowed:
            layer = sorted(self.found.allowed)[0]
            self.app.push_screen(ConfirmScreen(*wording.stop_allowing_question(game.name, layer),
                                               confirm="Stop allowing", danger=False),
                                 lambda yes: change(layer, False) if yes else None)
        else:
            self.notify("Nothing needs allowing for this game.", timeout=3)

    def action_back(self) -> None:
        self.app.pop_screen()
