# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Refine's KDE app: the terminal app's screens and workflow, in Qt Widgets.

Runs on Ubuntu's own Python and PySide6, never pip's, so that KDE's platform
theme applies: nothing here sets a style, palette, colour or font. Everything
it does goes through ``refine.adapters`` and ``refine.core``, as the terminal
app's does.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import signal
import sys
import threading
from collections.abc import Callable
from types import TracebackType
from typing import Any

from PySide6.QtCore import QEvent, QObject, QSignalBlocker, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from refine.adapters import desktop, epic, settings
from refine.adapters.files import Files
from refine.adapters.library import Entry, Library, Outcome
from refine.adapters.steam import Steam
from refine.adapters.store import Store
from refine.adapters.system import System, paths_from_env
from refine.core import datafiles, form, reportview, wording
from refine.core.errors import RefineError
from refine.core.gamestatus import BAD, OK, WARN
from refine.core.paths import EPIC
from refine.core.plan import API_NAMES
from refine.core.platform import check
from refine.core.rules import Rule, load

STEAM, STEAM_DEFAULTS, EPIC_DEFAULTS, ABOUT_PAGE = "steam", "steam-defaults", "epic-defaults", "about"
SIDEBAR = [(STEAM, "Steam games", "applications-games"), (EPIC, "Epic games", "applications-games"),
           (STEAM_DEFAULTS, "Steam defaults", "preferences-system"),
           (EPIC_DEFAULTS, "Epic defaults", "preferences-system"), (ABOUT_PAGE, "About", "help-about")]
ICONS = {OK: "emblem-success", WARN: "dialog-warning", BAD: "dialog-error"}
DATA = Qt.ItemDataRole.UserRole


# Small helpers
def label(text: str = "") -> QLabel:
    """Wrapped plain text: a game's name is never read as markup."""
    return QLabel(text, textFormat=Qt.TextFormat.PlainText, wordWrap=True)


def button(text: str, icon: str, clicked: Callable[[], Any], key: str = "") -> QPushButton:
    out = QPushButton(QIcon.fromTheme(icon), text)
    out.clicked.connect(lambda: clicked())
    if key:
        out.setShortcut(key)
        out.setToolTip(f"{text} ({key})")
    return out


def keep_place(widget: QWidget) -> None:
    """Hiding it doesn't move what's beside it."""
    policy = widget.sizePolicy()
    policy.setRetainSizeWhenHidden(True)
    widget.setSizePolicy(policy)


def message(parent: QWidget | None, title: str, text: str,
            icon: QMessageBox.Icon = QMessageBox.Icon.Information) -> None:
    QMessageBox(icon, "Refine", title, QMessageBox.StandardButton.Ok, parent, informativeText=text,
                textFormat=Qt.TextFormat.PlainText).exec()


def ask(parent: QWidget, title: str, text: str, yes: str, no: str = "Cancel", danger: bool = False) -> bool:
    """A question whose default, for Enter and Escape alike, is no."""
    icon = QMessageBox.Icon.Warning if danger else QMessageBox.Icon.Question
    box = QMessageBox(icon, "Refine", title, QMessageBox.StandardButton.NoButton, parent, informativeText=text,
                      textFormat=Qt.TextFormat.PlainText)
    confirm = box.addButton(yes, QMessageBox.ButtonRole.AcceptRole)
    cancel = box.addButton(no, QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    box.exec()
    return box.clickedButton() == confirm


def show_error(parent: QWidget | None, exc: BaseException, title: str = "That didn't work") -> None:
    what = getattr(exc, "what", "") or str(exc) or repr(exc)
    follow = getattr(exc, "next", "")
    message(parent, title, f"{what}\n\nWhat to try next: {follow}" if follow else what, QMessageBox.Icon.Warning)


def about_page() -> QWidget:
    """Refine's copyright, licence and source: the GPL's legal notices."""
    page = QWidget(windowTitle="About")
    notice = QLabel(wording.ABOUT_REFINE[1], textFormat=Qt.TextFormat.PlainText, wordWrap=True)
    notice.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    layout = QVBoxLayout(page)
    layout.addWidget(notice)
    layout.addStretch()
    return page


class Window(QMainWindow):
    """The sidebar, and the page it chose beside it."""

    background_done = Signal(object, object)      # what to call in this thread, and with what

    def __init__(self, library: Library) -> None:
        super().__init__()
        self.library = library
        self.background_done.connect(self.finish)
        self.shown = ""                           # the sidebar page shown; "" in a game's settings
        self.sidebar = QListWidget()
        for key, text, icon in SIDEBAR:
            item = QListWidgetItem(QIcon.fromTheme(icon), text, self.sidebar)
            item.setData(DATA, key)
        self.sidebar.currentItemChanged.connect(lambda item: self.go(item.data(DATA)))
        self.sidebar.itemClicked.connect(lambda item: self.go(item.data(DATA)))   # back from a game's settings
        self.games = GamesPage(self)
        self.about = about_page()
        self.settings: SettingsPage | None = None
        self.pages = QStackedWidget()
        self.pages.addWidget(self.games)
        self.pages.addWidget(self.about)
        split = QSplitter()
        split.addWidget(self.sidebar)
        split.addWidget(self.pages)
        split.setStretchFactor(1, 1)
        split.setSizes([180, 820])
        self.setCentralWidget(split)
        self.statusBar()
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self.back)
        QShortcut(QKeySequence(QKeySequence.StandardKey.Quit), self, self.close)
        self.sidebar.setCurrentRow(0)
        self.games.tree.setFocus()

    def start(self) -> None:
        """What the app does once it's open."""
        if self.library.pending() and not self.library.steam.running():
            self.games.apply_pending(quiet=True)
        self.in_background(self.library.look_up_builds, self.builds_found)
        timer = QTimer(self)
        timer.timeout.connect(self.games.watch_steam)
        timer.start(3000)

    def builds_found(self, found: list[str] | Exception) -> None:
        """Each installed Proton's vkd3d-proton release. Quiet when offline: tried again later."""
        if found and isinstance(found, list):
            self.notify("; ".join(found))
            self.games.refresh()

    # Pages
    def go(self, key: str) -> None:
        if key == self.shown:
            return
        self.shown = key
        if key in (STEAM, EPIC):
            self.games.show_list(key)
            self.show_page(self.games)
        elif key == ABOUT_PAGE:
            self.show_page(self.about)
        else:
            self.show_settings(SettingsPage(self, epic=key == EPIC_DEFAULTS))

    def open_game(self, entry: Entry) -> None:
        self.shown = ""
        page = SettingsPage(self, entry)
        self.show_settings(page)
        page.focus_first()

    def show_settings(self, page: SettingsPage) -> None:
        self.pages.addWidget(page)
        self.show_page(page)
        self.settings = page

    def show_page(self, page: QWidget) -> None:
        self.pages.setCurrentWidget(page)
        self.setWindowTitle(page.windowTitle())
        if self.settings is not None:             # the one shown until now
            self.pages.removeWidget(self.settings)
            self.settings.deleteLater()
            self.settings = None

    def back(self) -> None:
        """Escape: to the game list, whose filter it clears."""
        row = next(i for i, (key, *_) in enumerate(SIDEBAR) if key == self.games.which)
        if self.pages.currentWidget() is self.games:
            self.games.filter.clear()
        elif self.sidebar.currentRow() == row:    # from a game's settings
            self.go(self.games.which)
        else:
            self.sidebar.setCurrentRow(row)
        self.games.tree.setFocus()

    # For the pages
    def notify(self, text: str) -> None:
        self.statusBar().showMessage(text, 6000)

    def in_background(self, work: Callable[[], Any], done: Callable[[Any], None]) -> None:
        """``work()`` in a thread, then ``done`` in this one with its result, or with what it raised."""
        def run() -> None:
            try:
                result = work()
            except Exception as exc:  # noqa: BLE001  (``done`` handles it)
                result = exc
            with contextlib.suppress(RuntimeError):           # the window has closed
                self.background_done.emit(done, result)

        threading.Thread(target=run, daemon=True).start()

    @Slot(object, object)
    def finish(self, done: Callable[[Any], None], result: Any) -> None:
        done(result)


class GamesPage(QWidget):
    """Steam's games or Epic's: one page, so the list keeps its place behind a game's settings."""

    def __init__(self, window: Window) -> None:
        super().__init__(windowTitle="Games")
        self.main = window
        self.library = window.library
        self.which = ""
        self.steam_open: bool | None = None
        self.filter = QLineEdit(placeholderText="Filter by name (/)", clearButtonEnabled=True)
        self.filter.textChanged.connect(lambda: self.refresh())
        self.tree = QTreeWidget(rootIsDecorated=False, allColumnsShowFocus=True, uniformRowHeights=True)
        self.filter.returnPressed.connect(self.tree.setFocus)
        self.tree.itemChanged.connect(self.item_changed)
        self.tree.itemActivated.connect(lambda item: self.main.open_game(item.data(0, DATA)))
        self.configure = button("Settings", "configure", self.open_current)
        self.apply = button("Apply now", "dialog-ok-apply", lambda: self.apply_pending(quiet=False), "A")
        self.line = label()
        top = QHBoxLayout()
        for widget in (self.filter, self.configure, self.apply):
            top.addWidget(widget)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.line)
        layout.addWidget(self.tree)
        QShortcut(QKeySequence(Qt.Key.Key_Space), self.tree, self.toggle_current,
                  context=Qt.ShortcutContext.WidgetShortcut)
        for key in (QKeySequence("/"), QKeySequence(QKeySequence.StandardKey.Find)):
            QShortcut(key, self, self.filter.setFocus, context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence(Qt.Key.Key_Down), self.filter, self.tree.setFocus,
                  context=Qt.ShortcutContext.WidgetShortcut)

    def show_list(self, which: str) -> None:
        """From the top and unfiltered, when it's the other list."""
        if which != self.which:
            self.which = which
            self.setWindowTitle(f"{which.capitalize()} games")
            self.tree.clear()
            with QSignalBlocker(self.filter):
                self.filter.clear()
        self.refresh()

    def refresh(self) -> None:
        keep = max(0, self.tree.indexOfTopLevelItem(self.tree.currentItem())) if self.tree.currentItem() else 0
        self.steam_open = self.library.steam.running()
        self.apply.setEnabled(bool(self.library.pending()))
        with QSignalBlocker(self.tree):
            self.tree.clear()
            try:
                everything = self.library.epic_entries() if self.which == EPIC else self.library.steam_entries()
            except RefineError as exc:
                self.line.setText(f"Refine can't read {self.which.capitalize()}'s files: {exc.what}")
                return
            wanted = self.filter.text().strip()
            entries = [e for e in everything if wanted.casefold() in e.game.name.casefold()]
            accounts = sorted({e.account.name for e in everything})
            several = len({e.account.id for e in everything}) > 1
            columns = [f"{self.which.capitalize()} games", *(["Account"] if several else []), "Status"]
            self.tree.setColumnCount(len(columns))
            self.tree.setHeaderLabels(columns)
            for entry in entries:
                cells = [entry.game.name, *([entry.account.name] if several else []), entry.status.text]
                item = QTreeWidgetItem(self.tree, cells)
                item.setData(0, DATA, entry)
                on = entry.status.on
                item.setCheckState(0, Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
                if on or entry.status.mark != OK:
                    item.setIcon(len(cells) - 1, QIcon.fromTheme(ICONS[entry.status.mark]))
                item.setToolTip(len(cells) - 1, entry.status.text)
        for column in range(len(columns) - 1):
            self.tree.resizeColumnToContents(column)
        if entries:
            self.tree.setCurrentItem(self.tree.topLevelItem(min(keep, len(entries) - 1)))
        self.configure.setEnabled(bool(entries))
        self.line.setText(wording.list_line(self.which == EPIC, accounts[0] if len(accounts) == 1 else "",
                                            bool(everything), bool(entries), wanted, self.steam_open))

    def watch_steam(self) -> None:
        """Steam opened or closed: the line above the list and any waiting changes' text change with it."""
        if self.library.steam.running() != self.steam_open:
            self.refresh()

    def open_current(self) -> None:
        if self.tree.currentItem():
            self.main.open_game(self.tree.currentItem().data(0, DATA))

    # Turning games on and off
    def toggle_current(self) -> None:
        if self.tree.currentItem():
            self.toggle(self.tree.currentItem().data(0, DATA))

    def item_changed(self, item: QTreeWidgetItem, _column: int) -> None:
        """Its checkbox was clicked. Turning it on or off rebuilds the list, so not while the list handles the click."""
        entry = item.data(0, DATA)
        QTimer.singleShot(0, self, lambda: self.toggle(entry))

    def toggle(self, entry: Entry) -> None:
        library, game = self.library, entry.game
        try:
            if entry.status.mark == BAD and not entry.status.on:
                title, text = wording.repair_question(game.name, game.kind == epic.KIND)
                if ask(self, title, text, "Add it back", "Leave it off"):
                    self.done(library.turn_on(game))
                else:
                    library.forget(game)
            elif entry.status.on:
                self.done(library.turn_off(game))
            elif self.sure(entry):
                self.done(library.turn_on(game))
        finally:
            self.refresh()

    def sure(self, entry: Entry) -> bool:
        """Turning it on may need a word first."""
        game = entry.game
        names = self.library.managed_variables(game)
        anticheat = self.library.epic.anticheat(game.id) if game.kind == epic.KIND else ""
        if not names and not anticheat:
            return True
        text = wording.anticheat_text(game.name, anticheat) if anticheat else wording.replaced_text(game.name, names)
        return ask(self, f"Turn on {game.name}?", text, "Turn on", danger=bool(anticheat))

    def done(self, outcome: Outcome) -> None:
        self.main.notify(outcome.message)

    def apply_pending(self, quiet: bool) -> None:
        try:
            results = self.library.apply_pending()
        except RefineError as exc:
            if not quiet:
                show_error(self, exc, "Changes still waiting")
            return
        problems = [str(getattr(r, "what", r)) for r in results if isinstance(r, RefineError)]
        made = [r.message for r in results if isinstance(r, Outcome)]
        self.refresh()
        if problems:
            message(self, "Some changes couldn't be made", "\n\n".join(made + problems), QMessageBox.Icon.Warning)
        elif made:
            self.main.notify(("Changes waiting for Steam to close were made: " if quiet else "") + " ".join(made))


class SettingsPage(QWidget):
    """The settings form, for a game, or without one for Steam's defaults or Epic's. Each change is saved at once."""

    def __init__(self, window: Window, entry: Entry | None = None, epic: bool = False) -> None:
        self.launcher = "Epic" if epic else "Steam"
        super().__init__(windowTitle=entry.game.name if entry else f"Your {self.launcher} defaults")
        self.main = window
        self.library = window.library
        self.entry = entry
        self.game = entry.game.id if entry else None
        self.target = self.game if entry else EPIC if epic else None            # whose file
        self.rules = load()
        self.current = ""                         # the setting the help is about
        self.about_lines: list[tuple[str, str]] = []
        self.showing = False                      # the controls are being set from the file
        self.names: dict[str, QLabel] = {}
        self.markers: dict[str, QLabel] = {}
        self.resets: dict[str, QToolButton] = {}
        self.show_value: dict[str, Callable[[Any], None]] = {}

        self.unknown_button = button("Remove unknown settings", "edit-delete", self.remove_unknown, "X")
        top = QHBoxLayout()
        if entry:
            top.addWidget(button("Back", "go-previous", window.back))
        top.addWidget(label(self.windowTitle()), 1)
        top.addWidget(self.unknown_button)
        if entry:
            top.addWidget(button("APIs", "preferences-system", self.choose_apis, "P"))
            top.addWidget(button("Reports", "document-open-recent", self.show_reports, "R"))
            top.addWidget(button("Allowances", "dialog-password", self.allowances, "L"))
        self.about = QVBoxLayout()
        self.help = QLabel(textFormat=Qt.TextFormat.PlainText, wordWrap=True, margin=8,
                           alignment=Qt.AlignmentFlag.AlignTop)
        help_area = QScrollArea(widgetResizable=True)
        help_area.setWidget(self.help)
        split = QSplitter()
        split.addWidget(self.form())
        split.addWidget(help_area)
        split.setStretchFactor(0, 1)
        split.setSizes([560, 260])
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addLayout(self.about)
        layout.addWidget(split, 1)
        QShortcut(QKeySequence("U"), self, lambda: self.use_default(self.current),
                  context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
        QApplication.instance().focusChanged.connect(self.focus_changed)
        self.refresh()

    # The form
    def form(self) -> QScrollArea:
        inside = QWidget()
        column = QVBoxLayout(inside)
        group, rows = "", QFormLayout()
        for rule in self.rules.settings:
            if rule.group != group:
                group = rule.group
                box = QGroupBox(form.GROUPS.get(group, group))
                rows = QFormLayout(box, fieldGrowthPolicy=QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
                column.addWidget(box)
            rows.addRow(*self.row(rule))
        width = max(name.sizeHint().width() for name in self.names.values())
        for name in self.names.values():
            name.setMinimumWidth(width)           # the groups' columns line up
        column.addStretch()
        area = QScrollArea(widgetResizable=True)
        area.setWidget(inside)
        area.setMinimumWidth(inside.minimumSizeHint().width() + area.verticalScrollBar().sizeHint().width()
                             + 2 * area.frameWidth())     # only ever scrolled up and down
        return area

    def row(self, rule: Rule) -> tuple[QLabel, QHBoxLayout]:
        name = self.names[rule.id] = QLabel(rule.title)
        marker = self.markers[rule.id] = QLabel("invalid")
        marker.setMinimumWidth(marker.sizeHint().width())     # the longest it says
        reset = self.resets[rule.id] = QToolButton(icon=QIcon.fromTheme("edit-undo"), autoRaise=True,
                                                   toolTip="Use the default (U)")
        keep_place(reset)
        reset.clicked.connect(lambda: self.use_default(rule.id))
        controls, self.show_value[rule.id] = self.controls(rule)
        layout = QHBoxLayout()
        for control in controls:
            control.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            control.installEventFilter(self)
            layout.addWidget(control)
        if not isinstance(controls[0], QSlider):
            layout.addStretch()
        layout.addWidget(marker)
        layout.addWidget(reset)
        for widget in (*controls, reset):
            widget.setProperty("setting", rule.id)
        name.setBuddy(controls[0])
        return name, layout

    def controls(self, rule: Rule) -> tuple[list[QWidget], Callable[[Any], None]]:
        """A setting's controls, and what shows a value in them."""
        def save(value: Any) -> None:
            self.save(rule, value)

        if rule.control == "switch":
            box = QCheckBox()
            box.toggled.connect(save)
            return [box], box.setChecked

        if rule.control == "slider":
            low, high, step, precision = rule.min or 0.0, rule.max or 0.0, rule.step or 1.0, rule.precision
            slider = QSlider(Qt.Orientation.Horizontal, minimum=0, maximum=round((high - low) / step), pageStep=5)
            exact = QDoubleSpinBox(decimals=precision, minimum=low, maximum=high, singleStep=step,
                                   keyboardTracking=False)
            slider.valueChanged.connect(lambda index: exact.setValue(low + index * step))
            exact.valueChanged.connect(lambda value: save(round(value, precision) if precision else int(value)))

            def show_number(value: float) -> None:
                slider.setValue(round((value - low) / step))     # its nearest step, then the exact value
                exact.setValue(value)

            return [slider, exact], show_number

        choice = QComboBox()
        choice.addItems(rule.labels)
        if not rule.number:
            choice.currentIndexChanged.connect(lambda index: save(rule.choices[index]))
            return [choice], lambda value: choice.setCurrentIndex(rule.choices.index(value))

        # The frame cap: the choices, or a number
        a_number = len(rule.choices)
        choice.addItem("A number")
        number = QSpinBox(minimum=rule.number["min"], maximum=rule.number["max"], suffix=" fps",
                          keyboardTracking=False)
        keep_place(number)
        number.valueChanged.connect(save)

        def chosen(index: int) -> None:
            if not self.showing:
                save(rule.choices[index] if index < a_number else max(60, rule.number["min"]))
                if index == a_number:
                    number.setFocus()

        choice.currentIndexChanged.connect(chosen)

        def show_choice(value: Any) -> None:
            is_number = value not in rule.choices
            choice.setCurrentIndex(a_number if is_number else rule.choices.index(value))
            number.setVisible(is_number)
            if is_number:
                number.setValue(value)

        return [choice, number], show_choice

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """Scrolling the form never changes a setting on the way past: only one that has the focus."""
        if event.type() == QEvent.Type.Wheel and not watched.hasFocus():
            event.ignore()
            return True
        return super().eventFilter(watched, event)

    def focus_first(self) -> None:
        self.names[self.rules.settings[0].id].buddy().setFocus()

    def focus_changed(self, _old: QWidget | None, now: QWidget | None) -> None:
        if now is not None and self.isAncestorOf(now) and now.property("setting"):
            self.current = now.property("setting")
            self.show_help()

    # Showing state
    def refresh(self) -> None:
        """Everything, as the files now say."""
        store, paths = self.library.store, self.library.paths
        self.scope = settings.read_scope(store, paths, self.target)
        self.found = settings.load(store, paths, self.rules, self.game) if self.game else None
        inherited = settings.defaults_values(store, paths, self.rules, self.game) if self.game else None
        self.rows = {row.rule.id: row for row in form.rows(
            self.rules, self.scope.own, inherited, self.found.apis if self.found else None, self.game is not None)}
        self.unknown = form.unknown(self.rules, self.scope.own)
        self.last = self.library.reports.latest(self.game) if self.game else None
        self.showing = True
        for setting, row in self.rows.items():
            self.show_value[setting](row.value)
            self.names[setting].setEnabled(not row.greyed)
            self.markers[setting].setText("invalid" if row.problem else "own" if row.own and self.game else
                                          "set" if row.own else "")
            self.resets[setting].setVisible(row.own or bool(row.problem))
        self.showing = False
        self.unknown_button.setVisible(bool(self.unknown))
        self.show_about(wording.about(self.launcher, self.scope.problem, self.unknown,
                                      self.entry.status if self.entry else None, self.found, self.last))
        self.show_help()

    def show_about(self, lines: list[tuple[str, str]]) -> None:
        if lines == self.about_lines:
            return
        self.about_lines = lines
        while self.about.count():
            self.about.takeAt(0).widget().deleteLater()
        for mark, text in lines:
            line = QWidget()
            layout = QHBoxLayout(line)
            layout.setContentsMargins(0, 0, 0, 0)
            if mark != OK:
                icon = QLabel()
                icon.setPixmap(QIcon.fromTheme(ICONS[mark]).pixmap(16))
                layout.addWidget(icon)
            layout.addWidget(label(text), 1)
            self.about.addWidget(line)

    def show_help(self) -> None:
        row = self.rows.get(self.current)
        self.help.setText(form.help_text(self.rules, row, self.game is not None) if row else
                          "Move to a setting to see what it does.")

    # Changes
    def save(self, rule: Rule, value: Any) -> None:
        if self.showing:
            return
        try:
            settings.save_value(self.library.store, self.library.paths, self.rules, self.target, rule.id, value)
        finally:
            self.refresh()

    def use_default(self, setting: str) -> None:
        row = self.rows.get(setting)
        if row is None or not (row.own or row.problem):
            self.main.notify("This setting already uses the default.")
            return
        settings.use_default(self.library.store, self.library.paths, self.target, [setting])
        self.refresh()

    def remove_unknown(self) -> None:
        if ask(self, *wording.unknown_question(self.unknown), "Remove", danger=True):
            settings.use_default(self.library.store, self.library.paths, self.target, self.unknown)
            self.refresh()

    # The game's parts
    def choose_apis(self) -> None:
        chosen = choose_apis(self, self.entry.game.name, self.found)
        if chosen is not False:
            settings.set_apis_by_hand(self.library.store, self.library.paths, self.game, chosen)
            self.refresh()

    def show_reports(self) -> None:
        show_reports(self, self.library, self.entry)

    def allowances(self) -> None:
        needed = {k: v for k, v in reportview.allowances_needed(self.last).items() if k not in self.found.allowed}
        name = self.entry.game.name
        if needed:
            layer, reason = min(needed.items())
            sure = ask(self, *wording.allow_question(name, layer, reason), "Allow", danger=True)
        elif self.found.allowed:
            layer = min(self.found.allowed)
            sure = ask(self, *wording.stop_allowing_question(name, layer), "Stop allowing")
        else:
            self.main.notify("Nothing needs allowing for this game.")
            return
        if sure:
            settings.set_allowed(self.library.store, self.library.paths, self.game, layer, bool(needed))
            self.refresh()


def choose_apis(parent: QWidget, game: str, found: settings.GameSettings) -> list[str] | None | bool:
    """Setting a game's APIs by hand: the APIs chosen, None to go back to detection, or False to change nothing."""
    dialog = QDialog(parent, windowTitle=f"{game}: the APIs it uses")
    layout = QVBoxLayout(dialog)
    layout.addWidget(label(wording.apis_text(found.detected)))
    boxes = {}
    for api in settings.KNOWN_APIS:
        boxes[api] = QCheckBox(API_NAMES.get(api, api), checked=api in found.apis)
        layout.addWidget(boxes[api])
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
    buttons.addButton("Set by hand", QDialogButtonBox.ButtonRole.AcceptRole)
    detect = buttons.addButton("Use detection", QDialogButtonBox.ButtonRole.ResetRole)
    detect.setEnabled(found.by_hand is not None)
    detect.clicked.connect(lambda: dialog.done(2))
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    answer = dialog.exec()
    if answer == 2:
        return None
    return [api for api, box in boxes.items() if box.isChecked()] if answer else False


def show_reports(parent: QWidget, library: Library, entry: Entry) -> None:
    """A game's last launch reports, newest first."""
    loaded = [library.store.read(path) for path in reversed(library.reports.files(entry.game.id))]
    reports = [found.data for found in loaded if not found.problem]
    dialog = QDialog(parent, windowTitle=f"{entry.game.name}: launch reports")
    dialog.resize(760, 560)
    text = QPlainTextEdit(readOnly=True, plainText="No launches with Refine yet.")
    listing = QListWidget()
    listing.addItems([reportview.summary(report) for report in reports])
    listing.currentRowChanged.connect(lambda row: text.setPlainText(reportview.details(reports[row])))
    listing.setCurrentRow(0)
    listing.setVisible(bool(reports))
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.rejected.connect(dialog.reject)
    layout = QVBoxLayout(dialog)
    layout.addWidget(listing, 1)
    layout.addWidget(text, 3)
    layout.addWidget(buttons)
    dialog.exec()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="refine")
    parser.add_argument("--checkout", default=os.getcwd())
    args, _ = parser.parse_known_args(argv)
    signal.signal(signal.SIGINT, signal.SIG_DFL)              # Ctrl+C, when started from a terminal
    app = QApplication(["refine"])
    app.setApplicationDisplayName("Refine")
    app.setDesktopFileName("refine")                          # the Start menu entry: the window's icon
    paths = paths_from_env(args.checkout)
    files = Files(paths.home)
    with contextlib.suppress(Exception):      # the Start menu entry is a convenience: never in the way
        desktop.install(files, paths)
    problems = check(System(paths).facts(), datafiles.platform())
    if problems:
        message(None, "Refine can't run on this computer", wording.problems_text(problems),
                QMessageBox.Icon.Critical)
        return 0                              # said so: open-refine needn't try the terminal app
    library = Library(paths, Steam(paths.steam_root, files), Store(files))
    with contextlib.suppress(Exception):      # an out-of-date hook still works
        library.epic.refresh()
    with contextlib.suppress(Exception):      # moved from ~/refine: its games wait to name this copy
        library.queue_repoints()
        library.remove_old_link()
    window = Window(library)

    def report(kind: type[BaseException], exc: BaseException, trace: TracebackType | None) -> None:
        """Whatever a click raised is shown, never lost."""
        sys.__excepthook__(kind, exc, trace)
        if QApplication.activeModalWidget() is None:          # one at a time
            show_error(window, exc)

    sys.excepthook = report
    window.resize(1100, 750)
    window.show()
    window.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
