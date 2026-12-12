# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
import tomllib
from pathlib import Path
from typing import Any

from textual.widgets import Input, Select, SelectionList, Static

from refine.core.report import Report
from refine.ui.app import RefineApp
from refine.ui.screens.apis import ApisScreen
from refine.ui.screens.reports import ReportsScreen
from refine.ui.screens.settings import NUMBER, SettingsScreen
from refine.ui.widgets.dialogs import ConfirmScreen
from refine.ui.widgets.slider import Slider, SliderField
from tests.ui.test_app import SIZE, FakeSystem, open_menu_item


def toml(path: Path) -> dict[str, Any]:
    return tomllib.loads(path.read_text()) if path.exists() else {}


def defaults(lib: Any) -> dict[str, Any]:
    return toml(lib.paths.defaults_file).get("values", {})


def game_file(lib: Any, game: str = "548430") -> dict[str, Any]:
    return toml(lib.paths.games_config / f"{game}.toml")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def row(app: RefineApp, setting: str) -> Any:
    return app.screen.query_one("#row-" + setting.replace(".", "-"))


def help_text(app: RefineApp) -> str:
    return str(app.screen.query_one("#help-text", Static).render())


def about(app: RefineApp) -> str:
    return str(app.screen.query_one("#about", Static).render())


async def open_defaults(pilot: Any, app: RefineApp) -> None:
    await pilot.pause()
    await open_menu_item(pilot, app, "steam-defaults")
    assert isinstance(app.screen, SettingsScreen) and app.screen.entry is None


async def open_drg(pilot: Any, app: RefineApp) -> None:
    await pilot.pause()
    await pilot.press("down", "down", "enter")
    await pilot.pause()
    assert isinstance(app.screen, SettingsScreen) and app.screen.entry.game.name == "Deep Rock Galactic"


async def test_a_choice_is_saved_at_once_and_ungreys_its_parameters(library) -> None:
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await open_defaults(pilot, app)
        assert row(app, "sharpen.cas").has_class("-greyed")
        row(app, "sharpen.kind").query_one(Select).value = 1          # CAS
        await pilot.pause()
        assert defaults(library) == {"sharpen.kind": "cas"}
        assert not row(app, "sharpen.cas").has_class("-greyed") and row(app, "sharpen.dls").has_class("-greyed")


async def test_the_slider_steps_and_its_box_takes_exact_values(library) -> None:
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await open_defaults(pilot, app)
        field = row(app, "sharpen.cas").query_one(SliderField)
        field.query_one(Slider).focus()
        await pilot.press("right")
        await pilot.pause()
        assert defaults(library) == {"sharpen.cas": 0.5} and field.box.value == "0.50"     # steps of 0.1
        assert "CAS strength" in help_text(app)
        await pilot.press("pageup")
        await pilot.pause()
        assert defaults(library)["sharpen.cas"] == 1.0                                  # five steps, to the end
        field.box.focus()
        field.box.value = "0.43"
        await pilot.pause()
        assert defaults(library)["sharpen.cas"] == 0.43 and field.slider.value == 0.43
        field.box.value = "0.437"
        await pilot.pause()
        assert defaults(library)["sharpen.cas"] == 0.43 and field.box.has_class("-refused")
        assert "Allowed: 0.00 to 1.00, two decimal places" in help_text(app)
        field.slider.focus()                                         # leaving the box puts the value back
        await pilot.pause()
        assert field.box.value == "0.43" and not field.box.has_class("-refused")
        await pilot.press("left")
        await pilot.pause()
        assert defaults(library)["sharpen.cas"] == 0.4


async def test_the_frame_cap_takes_a_number(library) -> None:
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await open_defaults(pilot, app)
        cap = row(app, "pacing.cap")
        cap.query_one(Select).value = NUMBER
        await pilot.pause()
        box = cap.query_one("Input.number", Input)
        assert box.display and box.value == "60" and defaults(library) == {"pacing.cap": 60}
        box.value = "144"
        await pilot.pause()
        assert defaults(library) == {"pacing.cap": 144}
        box.value = "5"
        await pilot.pause()
        assert defaults(library) == {"pacing.cap": 144} and "20 to 500" in help_text(app)
        cap.query_one(Select).value = 1
        await pilot.pause()
        assert defaults(library) == {"pacing.cap": "display"} and not box.display


async def test_a_game_shows_its_own_values_and_uses_the_default_again(library) -> None:
    write(library.paths.defaults_file, "schema = 1\n[values]\n\"sharpen.kind\" = \"cas\"\n")
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await open_drg(pilot, app)
        kind = row(app, "sharpen.kind")
        assert kind.query_one(Select).value == 1 and str(kind.query_one(".source", Static).render()) == ""
        kind.query_one(Select).value = 2                               # DLS, this game's own
        await pilot.pause()
        assert game_file(library)["values"] == {"sharpen.kind": "dls"}
        assert str(kind.query_one(".source", Static).render()) == "own"
        kind.query_one(Select).focus()
        await pilot.press("u")
        await pilot.pause()
        assert "values" not in game_file(library) and kind.query_one(Select).value == 1
        assert defaults(library) == {"sharpen.kind": "cas"}


async def test_invalid_and_unknown_values_are_shown_and_removed_only_when_asked(library) -> None:
    write(library.paths.games_config / "548430.toml",
          "schema = 1\n[values]\n\"sharpen.cas\" = 5\n\"old.thing\" = 1\n")
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await open_drg(pilot, app)
        cas = row(app, "sharpen.cas")
        assert cas.has_class("-invalid") and "old.thing" in about(app)
        cas.query_one(Slider).focus()
        await pilot.pause()
        assert "The file holds 5" in help_text(app)
        await pilot.press("x")
        await pilot.pause()
        assert isinstance(app.screen, ConfirmScreen)
        app.screen.query_one("#confirm").press()
        await pilot.pause()
        assert game_file(library)["values"] == {"sharpen.cas": 5}
        cas.query_one(Slider).focus()
        await pilot.press("u")
        await pilot.pause()
        assert "values" not in game_file(library) and not cas.has_class("-invalid")


async def test_greyed_rows_for_the_games_apis(library) -> None:
    write(library.paths.games_state / "548430.toml", "schema = 1\n[apis.d3d12]\nlast_seen_launch = 1\n")
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await open_drg(pilot, app)
        assert "Direct3D 12, detected" in about(app)
        assert row(app, "texture.anisotropy").has_class("-greyed")
        assert not row(app, "pacing.vsync").has_class("-greyed")
        row(app, "texture.anisotropy").query_one(Select).focus()
        await pilot.pause()
        assert "vkd3d-proton has no texture filtering" in help_text(app)


async def test_apis_set_by_hand_and_cleared(library) -> None:
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await open_drg(pilot, app)
        await pilot.press("p")
        await pilot.pause()
        assert isinstance(app.screen, ApisScreen)
        app.screen.query_one(SelectionList).select("d3d11")
        app.screen.query_one("#save").press()
        await pilot.pause()
        assert game_file(library)["apis_by_hand"] == ["d3d11"]
        assert "Direct3D 11, set by hand" in about(app)
        await pilot.press("p")
        await pilot.pause()
        app.screen.query_one("#detect").press()
        await pilot.pause()
        assert "apis_by_hand" not in game_file(library) and "not detected yet" in about(app)


async def test_reports_newest_first_and_allowing_a_release(library) -> None:
    older = Report(game="548430", started="2026-12-06T19:00:00", apis=["d3d12"])
    newer = Report(game="548430", started="2026-12-07T20:14:00", apis=["d3d12"], skipped=[
        {"setting": "pacing.cap", "severity": "bad", "layer": "vkd3d",
         "reason": "vkd3d-proton 3.2 isn't a checked release (>=3.1,<3.2); allow it for this game to apply anyway"}])
    library.reports.write(older)
    library.reports.write(newer)
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await open_drg(pilot, app)
        assert "vkd3d-proton isn't a checked release: L to allow" in about(app)
        await pilot.press("r")
        await pilot.pause()
        assert isinstance(app.screen, ReportsScreen)
        assert [r["started"][:10] for r in app.screen.reports] == ["2026-12-07", "2026-12-06"]
        assert "✗ pacing.cap" in str(app.screen.query_one("#report-text", Static).render())
        await pilot.press("escape")
        await pilot.press("l")
        await pilot.pause()
        assert isinstance(app.screen, ConfirmScreen) and "Allow this vkd3d-proton" in app.screen.title_text
        assert app.screen.focused.id == "cancel"
        app.screen.query_one("#confirm").press()
        await pilot.pause()
        assert game_file(library)["allow"] == {"vkd3d": True}
        assert "Allowed outside its checked range: vkd3d-proton (L to undo)" in about(app)
        await pilot.press("l")
        await pilot.pause()
        app.screen.query_one("#confirm").press()
        await pilot.pause()
        assert "allow" not in game_file(library)


async def test_the_defaults_hide_the_games_keys(library) -> None:
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await open_defaults(pilot, app)
        assert app.screen.check_action("apis", ()) is False and app.screen.check_action("remove_unknown", ()) is False
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, SettingsScreen)


async def test_a_click_on_the_slider_sets_the_nearest_step(library) -> None:
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await open_defaults(pilot, app)
        slider = row(app, "sharpen.cas").query_one(Slider)
        await pilot.click(slider, offset=(slider.size.width - 1, 0))
        await pilot.pause()
        assert defaults(library) == {"sharpen.cas": 1.0} and slider.has_focus
        await pilot.click(slider, offset=(0, 0))
        await pilot.pause()
        assert defaults(library) == {"sharpen.cas": 0.0}


async def test_a_file_that_cant_be_read_is_never_overwritten(library) -> None:
    write(library.paths.defaults_file, "this isn't [ toml")
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await open_defaults(pilot, app)
        assert "can't be read" in about(app)
        row(app, "sharpen.kind").query_one(Select).value = 1
        await pilot.pause()
        assert app.screen.title_text == "That value wasn't saved" and "won't overwrite it" in app.screen.message
        assert library.paths.defaults_file.read_text() == "this isn't [ toml"


async def test_epic_games_have_their_own_defaults(library, tmp_path) -> None:
    from tests.unit.test_epic import install

    install(tmp_path)
    write(library.paths.defaults_file, "schema = 1\n[values]\n\"pacing.cap\" = 60\n")
    app = RefineApp(FakeSystem(), library)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await open_menu_item(pilot, app, "epic-defaults")
        screen = app.screen
        assert screen.title == "Your Epic defaults" and not screen.rows["pacing.cap"].own
        screen.save(screen.rows["sharpen.kind"], "dls")
        await pilot.press("escape")
        await pilot.pause()
        assert toml(library.paths.epic_defaults_file)["values"] == {"sharpen.kind": "dls"}
        assert defaults(library) == {"pacing.cap": 60}
        await open_menu_item(pilot, app, "epic")
        await pilot.press("enter")                  # Fortnite starts from Epic's defaults, not Steam's
        await pilot.pause()
        rows = app.screen.rows
        assert (rows["sharpen.kind"].value, rows["sharpen.kind"].source) == ("dls", "defaults")
        assert rows["pacing.cap"].source == "builtin"
