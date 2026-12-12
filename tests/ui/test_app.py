# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
from pathlib import Path
from typing import Any

from textual.widgets import Button, DataTable, OptionList, Static

from refine.adapters.files import Files
from refine.adapters.library import Library
from refine.adapters.steam import Steam
from refine.adapters.store import Store
from refine.core import project, wording
from refine.core.paths import Paths
from refine.core.platform import Facts
from refine.ui.app import RefineApp
from refine.ui.screens.home import HomeScreen
from refine.ui.widgets.dialogs import ConfirmScreen, MessageScreen

SIZE = (80, 24)
UBUNTU = {"ID": "ubuntu", "VERSION_ID": "26.04", "PRETTY_NAME": "Ubuntu 26.04 LTS"}


class FakeSystem:
    def __init__(self, **changes: Any) -> None:
        values = {"release": UBUNTU, "machine": "x86_64", "steam_package": True, "plasma": True} | changes
        self._facts = Facts(**values)

    def facts(self) -> Facts:
        return self._facts


class Switch:
    def __init__(self) -> None:
        self.open = False

    def __call__(self) -> bool:
        return self.open


def rows(app: RefineApp) -> list[list[str]]:
    table = app.screen.query_one("#games", DataTable)
    return [[str(cell) for cell in table.get_row_at(i)] for i in range(table.row_count)]


async def open_menu_item(pilot: Any, app: RefineApp, key: str) -> None:
    menu = app.screen.query_one("#menu", OptionList)
    menu.focus()
    menu.highlighted = menu.get_option_index(key)
    await pilot.press("enter")
    await pilot.pause()


async def test_a_supported_machine_opens_on_the_game_list(library) -> None:
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        assert isinstance(app.screen, HomeScreen)
        assert app.screen.query_one("#games", DataTable).has_focus
        assert [row[1:] for row in rows(app)] == [["Battle Net", "off"], ["Counter-Strike 2", "off"],
                                                  ["Deep Rock Galactic", "off"]]
        assert "Steam account: Alex" in str(app.screen.query_one("#steam-line", Static).render())
        assert app.screen.query_one("#menu", OptionList).get_option("apply").disabled


async def test_space_turns_a_game_on_and_off(library) -> None:
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await pilot.press("down", "down", "space")      # Deep Rock Galactic
        await pilot.pause()
        assert rows(app)[2][1:] == ["Deep Rock Galactic", "launch once to detect"]
        drg = app.screen.entries[2].game
        assert library.steam.current_options(drg).endswith("refine-run %command% -dx12")
        await pilot.press("space")
        await pilot.pause()
        assert rows(app)[2][1:] == ["Deep Rock Galactic", "off"]
        assert library.steam.current_options(drg) == "-dx12"


async def test_turning_on_a_game_that_sets_refines_variables_asks_first(library) -> None:
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await pilot.press("space")                     # Battle Net sets ENABLE_VKBASALT
        await pilot.pause()
        assert isinstance(app.screen, ConfirmScreen)
        assert "ENABLE_VKBASALT, VKBASALT_CONFIG_FILE" in app.screen.message
        await pilot.press("escape")
        await pilot.pause()
        assert rows(app)[0][1:] == ["Battle Net", "off"]
        await pilot.press("space")
        await pilot.pause()
        app.screen.query_one("#confirm", Button).press()
        await pilot.pause()
        assert rows(app)[0][1:] == ["Battle Net", "launch once to detect"]


async def test_while_steam_is_open_the_change_waits_and_applies_later(library) -> None:
    library.steam.running.open = True
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        assert "Steam is open" in str(app.screen.query_one("#steam-line", Static).render())
        await pilot.press("down", "down", "space")
        await pilot.pause()
        assert rows(app)[2][2].startswith("Turning on. Steam is open")
        library.steam.running.open = False
        app.screen.watch_steam()
        await pilot.pause()
        assert "Apply now" in rows(app)[2][2]
        assert not app.screen.query_one("#menu", OptionList).get_option("apply").disabled
        await open_menu_item(pilot, app, "apply")
        assert rows(app)[2][1:] == ["Deep Rock Galactic", "launch once to detect"]


async def test_waiting_changes_are_made_when_the_app_starts_with_steam_closed(library) -> None:
    library.steam.running.open = True
    drg = next(e.game for e in library.entries() if e.game.id == "548430")
    library.turn_on(drg)
    library.steam.running.open = False
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        assert rows(app)[2][1:] == ["Deep Rock Galactic", "launch once to detect"]
        assert library.pending() == {}


async def test_a_launcher_removed_in_steam_offers_to_add_it_back(library) -> None:
    drg = next(e.game for e in library.entries() if e.game.id == "548430")
    library.turn_on(drg)
    library.steam.set_options(drg, "-dx12")
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        assert "removed" in rows(app)[2][2]
        await pilot.press("down", "down", "space")
        await pilot.pause()
        assert isinstance(app.screen, ConfirmScreen)
        app.screen.query_one("#confirm", Button).press()
        await pilot.pause()
        assert rows(app)[2][1:] == ["Deep Rock Galactic", "launch once to detect"]


async def test_no_games_says_what_to_do(tmp_path) -> None:
    files = Files(tmp_path)
    library = Library(Paths(home=tmp_path), Steam(tmp_path / "nowhere", files, running=Switch()), Store(files))
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        assert "No Steam games found" in str(app.screen.query_one("#steam-line", Static).render())


async def test_an_unsupported_machine_explains_and_quits(library) -> None:
    app = RefineApp(FakeSystem(steam_package=False, plasma=False), library)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        assert isinstance(app.screen, MessageScreen)
        assert "steam-launcher" in app.screen.message and "Plasma" in app.screen.message
        await pilot.press("enter")
        await pilot.pause()
    assert app.return_value == 1
    assert "hasn't changed anything" in app.exit_message


async def test_about_shows_the_licence_notice(library) -> None:
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await open_menu_item(pilot, app, "about")
        assert isinstance(app.screen, MessageScreen)
        assert (app.screen.title_text, app.screen.message) == wording.ABOUT_REFINE
        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.screen, HomeScreen)


def test_the_about_text_gives_the_gpl_notices() -> None:
    title, text = wording.ABOUT_REFINE
    assert title == "About Refine" and "Copyright (C) 2026 nulls0x0" in text
    assert "version 3 of the" in text and "(at your option) any later version" in text
    licence = text.split("The licence: ")[1].split(",")[0]
    assert licence.endswith("/LICENSE") and "GNU GENERAL PUBLIC LICENSE" in Path(licence).read_text()
    assert f"Source code: {project.web(project.REPO)}" in text


async def test_ctrl_q_asks_before_quitting(library) -> None:
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await pilot.press("ctrl+q")
        await pilot.pause()
        assert isinstance(app.screen, ConfirmScreen)
        await pilot.press("enter")          # focus starts on Stay
        await pilot.pause()
        assert isinstance(app.screen, HomeScreen)


async def test_the_filter_narrows_the_list(library) -> None:
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await pilot.press("slash", "d", "e", "e", "p")
        await pilot.pause()
        assert [row[1] for row in rows(app)] == ["Deep Rock Galactic"]
        await pilot.press("enter", "space")                   # back to the list; the one game shown
        await pilot.pause()
        assert rows(app)[0][1:] == ["Deep Rock Galactic", "launch once to detect"]
        await pilot.press("slash", "z")                       # the text is selected, so this replaces it
        await pilot.pause()
        assert rows(app) == [] and "holds “z”" in str(app.screen.query_one("#steam-line", Static).render())
        await pilot.press("escape")
        await pilot.pause()
        assert len(rows(app)) == 3 and app.screen.query_one("#games", DataTable).has_focus


async def test_turning_on_an_epic_game_warns_about_its_anticheat(library, tmp_path) -> None:
    from tests.unit.test_epic import install

    install(tmp_path)
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        assert len(rows(app)) == 3                     # Steam's list first, without Epic's games
        await open_menu_item(pilot, app, "epic")
        assert [r[1:] for r in rows(app)] == [["Fortnite", "off"], ["Plain Game", "off"]]
        assert app.screen.query_one("#games", DataTable).has_focus
        line = str(app.screen.query_one("#steam-line", Static).render())
        assert "Steam" not in line and "Space turns" in line
        await pilot.press("space")
        await pilot.pause()
        assert isinstance(app.screen, ConfirmScreen) and "Easy Anti-Cheat" in app.screen.message
        await pilot.press("escape")
        await pilot.pause()
        assert rows(app)[0][1:] == ["Fortnite", "off"] and not library.paths.epic_hook.exists()
        await pilot.press("space")
        await pilot.pause()
        app.screen.query_one("#confirm", Button).press()
        await pilot.pause()
        assert rows(app)[0][1:] == ["Fortnite", "launch once to detect"]
        await pilot.press("enter")           # the same settings form as a Steam game's
        await pilot.pause()
        assert app.screen.game == "epic-Fortnite" and app.screen.query("#row-sharpen-kind")
        await pilot.press("escape")
        await pilot.pause()
        await pilot.press("space")
        await pilot.pause()
        assert rows(app)[0][1:] == ["Fortnite", "off"] and not library.paths.epic_hook.exists()


async def test_a_game_whose_hook_is_gone_offers_it_back(library, tmp_path) -> None:
    from tests.unit.test_epic import install

    install(tmp_path)
    library.epic.turn_on("epic-Fortnite")
    library.paths.epic_hook.unlink()
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await open_menu_item(pilot, app, "epic")
        await pilot.press("space")
        await pilot.pause()
        assert "Refine's hook" in app.screen.title_text
        app.screen.query_one("#confirm", Button).press()
        await pilot.pause()
        assert library.paths.epic_hook.exists()


async def test_the_two_lists(library) -> None:
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        app.screen.query_one("#filter").value = "deep"
        await pilot.pause()
        await open_menu_item(pilot, app, "epic")
        assert rows(app) == [] and "No Epic games" in str(app.screen.query_one("#steam-line", Static).render())
        await open_menu_item(pilot, app, "steam")
        assert len(rows(app)) == 3 and app.screen.query_one("#filter").value == ""
