# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""The KDE app, on Qt's offscreen platform. Skipped without Ubuntu's python3-pyside6.qtwidgets."""

import os
import sys
import time
from collections.abc import Callable
from typing import Any

import pytest

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.append("/usr/lib/python3/dist-packages")      # PySide6 is Ubuntu's, never in the virtualenv
pytest.importorskip("PySide6.QtWidgets")

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialogButtonBox,
    QDoubleSpinBox,
    QLabel,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QSlider,
    QSpinBox,
    QWidget,
)

from refine import gui
from refine.core.report import Report
from tests.ui.test_settings import defaults, game_file, write
from tests.unit.test_epic import install

REAL_ASK = gui.ask
DRG = 2          # Deep Rock Galactic's place in the list


class Asked:
    """Stands in for the question box: what was asked, and the answer to give."""

    def __init__(self) -> None:
        self.questions: list[str] = []
        self.answer = False

    def __call__(self, _parent: QWidget, title: str, text: str, *_: Any, **__: Any) -> bool:
        self.questions.append(f"{title}\n{text}")
        return self.answer


@pytest.fixture
def asked(monkeypatch) -> Asked:
    out = Asked()
    monkeypatch.setattr(gui, "ask", out)
    return out


@pytest.fixture
def opened(library, asked):
    """Opens the app's window."""
    app = QApplication.instance() or QApplication(["refine"])
    windows = []

    def start() -> gui.Window:
        window = gui.Window(library)
        windows.append(window)
        window.show()
        window.activateWindow()
        app.processEvents()
        return window

    yield start
    for window in windows:
        window.close()
        window.deleteLater()
    app.processEvents()


def wait(until: Callable[[], Any]) -> None:
    end = time.monotonic() + 5
    while not until() and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.005)
    assert until()


def games(window: gui.Window) -> list[list[str]]:
    tree = window.games.tree
    items = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    return [[item.text(c) for c in range(tree.columnCount())] for item in items]


def checked(window: gui.Window, row: int) -> bool:
    return window.games.tree.topLevelItem(row).checkState(0) == Qt.CheckState.Checked


def click(window: gui.Window, row: int) -> None:
    """Click a game's checkbox."""
    item = window.games.tree.topLevelItem(row)
    item.setCheckState(0, Qt.CheckState.Unchecked if checked(window, row) else Qt.CheckState.Checked)
    QApplication.processEvents()


def open_page(window: gui.Window, key: str) -> None:
    window.sidebar.setCurrentRow([k for k, *_ in gui.SIDEBAR].index(key))
    QApplication.processEvents()


def open_drg(window: gui.Window) -> gui.SettingsPage:
    tree = window.games.tree
    tree.setCurrentItem(tree.topLevelItem(DRG))
    tree.itemActivated.emit(tree.currentItem(), 0)
    QApplication.processEvents()
    assert window.settings.windowTitle() == "Deep Rock Galactic"
    return window.settings


def open_defaults(window: gui.Window) -> gui.SettingsPage:
    open_page(window, gui.STEAM_DEFAULTS)
    return window.settings


def control(page: gui.SettingsPage, setting: str, kind: type) -> Any:
    return next(w for w in page.findChildren(kind) if w.property("setting") == setting)


def about(page: gui.SettingsPage) -> str:
    return "\n".join(text for _, text in page.about_lines)


def line(window: gui.Window) -> str:
    return window.games.line.text()


# About
def test_about_shows_the_licence_notice(opened) -> None:
    window = opened()
    open_page(window, gui.ABOUT_PAGE)
    assert window.pages.currentWidget() is window.about and window.about.windowTitle() == "About"
    text = window.about.findChild(QLabel).text()
    assert text == gui.wording.ABOUT_REFINE[1] and "WITHOUT ANY WARRANTY" in text


# The game list
def test_it_opens_on_steams_games(opened) -> None:
    window = opened()
    assert games(window) == [["Battle Net", "off"], ["Counter-Strike 2", "off"], ["Deep Rock Galactic", "off"]]
    assert "Steam account: Alex" in line(window)
    assert window.games.tree.hasFocus() and not window.games.apply.isEnabled()


def test_a_game_turns_on_and_off(opened, library) -> None:
    window = opened()
    drg = library.steam_entries()[DRG].game
    click(window, DRG)
    assert games(window)[DRG] == ["Deep Rock Galactic", "launch once to detect"] and checked(window, DRG)
    assert library.steam.current_options(drg).endswith("refine-run %command% -dx12")
    assert window.games.tree.currentItem() is not None and "is on" in window.statusBar().currentMessage()
    window.games.tree.setCurrentItem(window.games.tree.topLevelItem(DRG))
    window.games.toggle_current()                      # as Space
    assert games(window)[DRG] == ["Deep Rock Galactic", "off"] and not checked(window, DRG)
    assert library.steam.current_options(drg) == "-dx12"


def test_a_game_that_sets_refines_variables_asks_first(opened, asked) -> None:
    window = opened()
    click(window, 0)
    assert "ENABLE_VKBASALT, VKBASALT_CONFIG_FILE" in asked.questions[0]
    assert games(window)[0] == ["Battle Net", "off"] and not checked(window, 0)      # no: the box is unticked again
    asked.answer = True
    click(window, 0)
    assert games(window)[0] == ["Battle Net", "launch once to detect"] and checked(window, 0)


def test_with_steam_open_the_change_waits(opened, library) -> None:
    library.steam.running.open = True
    window = opened()
    assert "Steam is open" in line(window)
    click(window, DRG)
    assert games(window)[DRG][1].startswith("Turning on. Steam is open") and checked(window, DRG)
    library.steam.running.open = False
    window.games.watch_steam()
    assert "Apply now" in games(window)[DRG][1] and window.games.apply.isEnabled()
    window.games.apply.click()
    assert games(window)[DRG][1] == "launch once to detect" and not window.games.apply.isEnabled()


def test_waiting_changes_are_made_at_the_start(opened, library) -> None:
    library.steam.running.open = True
    library.turn_on(library.steam_entries()[DRG].game)
    library.steam.running.open = False
    library.look_up_builds = list                      # no network
    window = opened()
    window.start()
    assert games(window)[DRG][1] == "launch once to detect"
    assert "Changes waiting for Steam to close were made" in window.statusBar().currentMessage()


def test_a_launcher_removed_in_steam_offers_to_add_it_back(opened, library, asked) -> None:
    game = library.steam_entries()[DRG].game
    library.turn_on(game)
    library.steam.set_options(game, "")
    window = opened()
    assert "refine-run was removed" in games(window)[DRG][1]
    asked.answer = True
    click(window, DRG)
    assert asked.questions[0].startswith("Add refine-run back") and checked(window, DRG)


def test_the_filter_and_escape(opened) -> None:
    window = opened()
    window.games.filter.setText("deep")
    assert [row[0] for row in games(window)] == ["Deep Rock Galactic"]
    window.games.filter.setText("z")
    assert games(window) == [] and "holds “z”" in line(window)
    window.back()
    assert len(games(window)) == 3 and window.games.tree.hasFocus()


def test_epics_list_and_its_anticheat_warning(opened, library, asked, tmp_path) -> None:
    install(tmp_path)
    window = opened()
    window.games.filter.setText("deep")
    open_page(window, gui.EPIC)
    assert games(window) == [["Fortnite", "off"], ["Plain Game", "off"]] and "Steam" not in line(window)
    click(window, 0)
    assert "Easy Anti-Cheat" in asked.questions[0] and not library.paths.epic_hook.exists()
    asked.answer = True
    click(window, 0)
    assert library.paths.epic_hook.exists() and checked(window, 0)


def test_a_games_settings_and_back_to_its_place_in_the_list(opened) -> None:
    window = opened()
    open_drg(window)
    window.back()
    assert window.pages.currentWidget() is window.games and window.settings is None
    assert window.games.tree.currentItem().text(0) == "Deep Rock Galactic"
    open_drg(window)
    window.sidebar.itemClicked.emit(window.sidebar.item(0))             # the list it came from
    assert window.pages.currentWidget() is window.games
    open_page(window, gui.EPIC_DEFAULTS)
    window.back()
    assert window.pages.currentWidget() is window.games and window.sidebar.currentRow() == 0


# The settings
def test_each_control_saves_at_once(opened, library) -> None:
    page = open_defaults(opened())
    assert not page.names["sharpen.cas"].isEnabled()                    # greyed: Sharpening is off
    control(page, "sharpen.kind", QComboBox).setCurrentIndex(1)
    assert defaults(library) == {"sharpen.kind": "cas"} and page.names["sharpen.cas"].isEnabled()
    assert page.markers["sharpen.kind"].text() == "set"
    slider, box = control(page, "sharpen.cas", QSlider), control(page, "sharpen.cas", QDoubleSpinBox)
    slider.setValue(slider.value() + 1)
    assert defaults(library)["sharpen.cas"] == 0.5 and box.value() == 0.5
    box.setValue(0.45)                                                  # between steps: kept exactly
    assert defaults(library)["sharpen.cas"] == 0.45 and box.value() == 0.45 and slider.value() == 4
    control(page, "texture.clamp_negative_lod", QCheckBox).click()
    assert defaults(library)["texture.clamp_negative_lod"] is True


def test_every_slider_step_is_a_value_the_rules_allow(opened, library) -> None:
    page = open_defaults(opened())
    for rule in (r for r in page.rules.settings if r.control == "slider"):
        slider = control(page, rule.id, QSlider)
        for step in range(slider.maximum() + 1):
            slider.setValue(step)
        assert defaults(library)[rule.id] == rule.max


def test_the_frame_cap_takes_a_number(opened, library) -> None:
    page = open_defaults(opened())
    choice, number = control(page, "pacing.cap", QComboBox), control(page, "pacing.cap", QSpinBox)
    assert number.isHidden()
    choice.setCurrentIndex(2)
    assert defaults(library) == {"pacing.cap": 60} and not number.isHidden()
    number.setValue(144)
    assert defaults(library) == {"pacing.cap": 144}
    choice.setCurrentIndex(1)
    assert defaults(library) == {"pacing.cap": "display"} and number.isHidden()


def test_a_game_goes_back_to_the_default(opened, library) -> None:
    write(library.paths.defaults_file, 'schema = 1\n[values]\n"sharpen.cas" = 0.8\n')
    page = open_drg(opened())
    box = control(page, "sharpen.cas", QDoubleSpinBox)
    assert box.value() == 0.8 and page.markers["sharpen.cas"].text() == "" and page.resets["sharpen.cas"].isHidden()
    box.setValue(0.3)
    assert game_file(library)["values"] == {"sharpen.cas": 0.3} and page.markers["sharpen.cas"].text() == "own"
    page.resets["sharpen.cas"].click()
    assert "values" not in game_file(library) and box.value() == 0.8
    page.use_default("sharpen.cas")
    assert "already uses the default" in page.main.statusBar().currentMessage()


def test_the_help_follows_the_focus(opened) -> None:
    page = open_drg(opened())
    control(page, "aa.kind", QComboBox).setFocus()
    QApplication.processEvents()
    assert page.help.text().startswith("Anti-aliasing")


def test_invalid_and_unknown_values(opened, library, asked) -> None:
    write(library.paths.games_config / "548430.toml",
          "schema = 1\n[values]\n\"sharpen.cas\" = 5\n\"old.thing\" = 1\n")
    page = open_drg(opened())
    assert page.markers["sharpen.cas"].text() == "invalid" and "old.thing" in about(page)
    page.unknown_button.click()
    assert game_file(library)["values"] == {"sharpen.cas": 5, "old.thing": 1}       # said no
    asked.answer = True
    page.unknown_button.click()
    assert game_file(library)["values"] == {"sharpen.cas": 5} and page.unknown_button.isHidden()
    page.use_default("sharpen.cas")
    assert "values" not in game_file(library) and page.markers["sharpen.cas"].text() == ""


def test_a_file_that_cant_be_read_is_never_overwritten(opened, library, monkeypatch) -> None:
    write(library.paths.defaults_file, "this isn't [ toml")
    raised = []
    monkeypatch.setattr(sys, "excepthook", lambda _kind, exc, _trace: raised.append(exc))
    page = open_defaults(opened())
    assert "can't be read" in about(page)
    control(page, "sharpen.kind", QComboBox).setCurrentIndex(1)
    assert ["won't overwrite it" in str(exc) for exc in raised] == [True]           # main() shows what's raised
    assert control(page, "sharpen.kind", QComboBox).currentIndex() == 0
    assert library.paths.defaults_file.read_text() == "this isn't [ toml"


def test_greyed_for_the_games_apis(opened, library) -> None:
    write(library.paths.games_state / "548430.toml", "schema = 1\n[apis.d3d12]\nlast_seen_launch = 1\n")
    page = open_drg(opened())
    assert "Direct3D 12, detected" in about(page)
    assert not page.names["texture.anisotropy"].isEnabled() and page.names["pacing.vsync"].isEnabled()
    assert control(page, "texture.anisotropy", QComboBox).isEnabled()               # can be set ready for later


def in_dialog(act: Callable[[QWidget], Any]) -> None:
    """Do something in the dialog that's about to open."""
    QTimer.singleShot(0, lambda: act(QApplication.activeModalWidget()))


def press(dialog: QWidget, text: str) -> None:
    next(b for b in dialog.findChildren(QDialogButtonBox)[0].buttons() if b.text().replace("&", "") == text).click()


def test_apis_set_by_hand_and_cleared(opened, library) -> None:
    page = open_drg(opened())

    def by_hand(dialog: QWidget) -> None:
        next(b for b in dialog.findChildren(QCheckBox) if b.text() == "Direct3D 11").click()
        press(dialog, "Set by hand")

    in_dialog(by_hand)
    page.choose_apis()
    assert game_file(library)["apis_by_hand"] == ["d3d11"] and "Direct3D 11, set by hand" in about(page)
    in_dialog(lambda dialog: press(dialog, "Cancel"))
    page.choose_apis()
    assert game_file(library)["apis_by_hand"] == ["d3d11"]
    in_dialog(lambda dialog: press(dialog, "Use detection"))
    page.choose_apis()
    assert "apis_by_hand" not in game_file(library)


def test_reports_and_allowing_a_release(opened, library, asked) -> None:
    library.reports.write(Report(game="548430", started="2026-12-06T19:00:00", apis=["d3d12"]))
    library.reports.write(Report(game="548430", started="2026-12-07T20:14:00", apis=["d3d12"], skipped=[
        {"setting": "pacing.cap", "severity": "bad", "layer": "vkd3d",
         "reason": "vkd3d-proton 3.2 isn't a checked release (>=3.1,<3.2); allow it for this game to apply anyway"}]))
    page = open_drg(opened())
    seen = []

    def read(dialog: QWidget) -> None:
        listing = dialog.findChild(QListWidget)
        seen.extend(listing.item(i).text()[:10] for i in range(listing.count()))
        seen.append(dialog.findChild(QPlainTextEdit).toPlainText())
        dialog.reject()

    in_dialog(read)
    page.show_reports()
    assert seen[:2] == ["2026-12-07", "2026-12-06"] and "✗ pacing.cap" in seen[2]
    asked.answer = True
    page.allowances()
    assert "Allow this vkd3d-proton" in asked.questions[0] and game_file(library)["allow"] == {"vkd3d": True}
    page.allowances()
    assert "Stop allowing" in asked.questions[1] and "allow" not in game_file(library)


def test_a_question_answers_no_unless_yes_is_clicked(opened) -> None:
    window = opened()
    boxes = []

    def dismiss(box: QMessageBox) -> None:
        boxes.append((box.defaultButton().text(), {label.textFormat() for label in box.findChildren(QLabel)}))
        box.reject()

    in_dialog(dismiss)
    assert not REAL_ASK(window, "Turn on <b>it</b>?", "Text", "Turn on")
    assert boxes[0][0] == "Cancel" and Qt.TextFormat.RichText not in boxes[0][1]
    in_dialog(lambda box: next(b for b in box.buttons() if b.text() == "Turn on").click())
    assert REAL_ASK(window, "Turn on?", "Text", "Turn on")


