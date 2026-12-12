# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
import pytest

from refine.adapters import settings
from refine.adapters.files import Files
from refine.adapters.store import Store
from refine.core import form, reportview
from refine.core.paths import Paths
from refine.core.rules import load
from refine.ui.widgets.slider import snap, step_from

RULES = load()


def by_id(rows: list[form.Row]) -> dict[str, form.Row]:
    return {r.rule.id: r for r in rows}


def test_a_game_inherits_the_defaults_and_marks_its_own() -> None:
    rows = by_id(form.rows(RULES, {"sharpen.cas": 0.6}, {"sharpen.cas": 0.5, "sharpen.kind": "cas"}, None, True))
    assert (rows["sharpen.cas"].value, rows["sharpen.cas"].source) == (0.6, form.OWN)
    assert (rows["sharpen.kind"].value, rows["sharpen.kind"].source) == ("cas", form.DEFAULTS)
    assert (rows["aa.kind"].value, rows["aa.kind"].source) == ("off", form.BUILTIN)


def test_an_invalid_value_is_shown_not_used() -> None:
    row = by_id(form.rows(RULES, {"sharpen.cas": 5}, {}, None, True))["sharpen.cas"]
    assert (row.value, row.source, row.stored) == (0.4, form.BUILTIN, 5)
    assert row.problem == "0.00 to 1.00, two decimal places"
    assert "The file holds 5" in form.help_text(RULES, row, True)


def test_greyed_rows_say_why() -> None:
    rows = by_id(form.rows(RULES, {}, {}, frozenset({"d3d12"}), True))
    assert rows["texture.anisotropy"].greyed == "Direct3D 12: vkd3d-proton has no texture filtering"
    assert rows["sharpen.cas"].greyed == "used when Sharpening is CAS"
    assert rows["pacing.cap"].greyed == ""
    rows = by_id(form.rows(RULES, {"sharpen.kind": "cas"}, {}, frozenset({"opengl"}), True))
    assert rows["sharpen.cas"].greyed == "OpenGL: vkBasalt works on Vulkan output only"
    defaults = by_id(form.rows(RULES, {}, None, None, False))
    assert defaults["texture.anisotropy"].greyed == "" and defaults["sharpen.cas"].greyed != ""


def test_unknown_names() -> None:
    assert form.unknown(RULES, {"sharpen.cas": 0.5, "old.thing": 1}) == ["old.thing"]


@pytest.mark.parametrize(("rule", "value", "text"), [("pacing.cap", "display", "The display's refresh rate"),
                                                     ("pacing.cap", 144, "144 fps"), ("sharpen.cas", 0.4, "0.40"),
                                                     ("texture.clamp_negative_lod", True, "On")])
def test_labels(rule: str, value: object, text: str) -> None:
    assert form.label(RULES.by_id()[rule], value) == text


def test_help_names_where_it_applies() -> None:
    row = by_id(form.rows(RULES, {}, None, None, False))["pacing.cap"]
    text = form.help_text(RULES, row, False)
    assert "through DXVK" in text and "Direct3D 12 through vkd3d-proton" in text and "Big Picture" in text


@pytest.mark.parametrize(("value", "steps", "after"), [(0.4, 1, 0.45), (0.4, -1, 0.35), (0.43, 1, 0.45),
                                                       (0.43, -1, 0.4), (0.43, 5, 0.65), (0.98, 5, 1.0),
                                                       (0.02, -1, 0.0)])
def test_slider_steps(value: float, steps: int, after: float) -> None:
    assert step_from(value, 0.0, 1.0, 0.05, steps) == after


def test_snap() -> None:
    assert snap(0.1 + 0.2, 0.0, 0.05) == 0.3 and snap(-0.62, -2.0, 0.25) == -0.5


def test_saving_checks_every_value(tmp_path) -> None:
    paths, store = Paths(home=tmp_path), Store(Files(tmp_path))
    settings.save_value(store, paths, RULES, "548430", "sharpen.cas", 0.45)
    with pytest.raises(settings.InvalidValue, match="0.00 to 1.00"):
        settings.save_value(store, paths, RULES, "548430", "sharpen.cas", 1.5)
    with pytest.raises(settings.InvalidValue, match="isn't a setting"):
        settings.save_value(store, paths, RULES, None, "nope", 1)
    assert settings.read_scope(store, paths, "548430").own == {"sharpen.cas": 0.45}
    settings.use_default(store, paths, "548430", ["sharpen.cas"])
    assert "values" not in settings.read_scope(store, paths, "548430").data


def test_report_view() -> None:
    report = {"started": "2026-12-07T20:14:05", "session": "desktop", "outcome": "skipped",
              "proton": "GE-Proton11-16", "libraries": {"vkd3d": {"build": "v3.1-102-gabc", "release": "3.1"}},
              "apis": ["d3d12"], "detected": {"d3d12": "vkd3d.log: swap chain"},
              "applied": [{"setting": "pacing.vsync", "layer": "vkd3d", "value": "on"}],
              "skipped": [{"setting": "pacing.cap", "reason": "vkd3d-proton 3.2 isn't a checked release (>=3.1,<3.2); "
                           "allow it for this game to apply anyway", "severity": "bad", "layer": "vkd3d"}]}
    assert reportview.summary(report) == "2026-12-07 20:14  desktop  some settings skipped"
    text = reportview.details(report)
    assert "vkd3d-proton: 3.1 (v3.1-102-gabc)" in text and "pacing.vsync = on (vkd3d-proton)" in text
    assert "✗ pacing.cap" in text
    assert list(reportview.allowances_needed(report)) == ["vkd3d"]
