# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
from pathlib import Path

import pytest

from refine.core import rules as rules_mod
from refine.core.rules import RulesError
from refine.core.validate import validate

FIXTURES = Path(__file__).parent.parent / "data/proton"


def names(fixture: Path) -> set[str]:
    return {line for line in fixture.read_text().splitlines() if line and not line.startswith("#")}


def test_the_table_loads_and_every_default_is_valid() -> None:
    table = rules_mod.load()
    assert table.settings
    for rule in table.settings:
        assert validate(rule, rule.default) is None, rule.id
        assert rule.unset_when is None or validate(rule, rule.unset_when) is None, rule.id
        assert set(rule.help) >= {"what", "values", "cost"}, rule.id


@pytest.mark.parametrize("fixture", sorted(FIXTURES.glob("*.txt")), ids=lambda p: p.stem)
def test_every_mechanism_is_in_each_checked_protons_libraries(fixture: Path) -> None:
    present = names(fixture)
    for rule in rules_mod.load().settings:
        for api, mechanism in rule.mechanism.items():
            assert mechanism in present, f"{rule.id} {api}: {mechanism}"


def test_encodings_are_for_valid_values() -> None:
    for rule in rules_mod.load().settings:
        for mechanism, table in rule.encode.items():
            assert mechanism in rule.mechanism.values(), rule.id
            for key in table:
                assert any(str(c).lower() == key for c in (*rule.choices, True, False)), (rule.id, key)


def test_d3d12_never_gets_a_dxvk_key() -> None:
    table = rules_mod.load()
    for rule in table.settings:
        if "d3d12" in rule.mechanism:
            assert table.layer_of("d3d12") == "vkd3d"
            assert rule.mechanism["d3d12"].startswith("VKD3D_"), rule.id


@pytest.mark.parametrize(("change", "message"), [
    ({"control": "dial"}, "control"),
    ({"big_picture": "maybe"}, "big_picture"),
    ({"mechanism": {"d3d7": "x"}}, "unknown API"),
    ({"range": {}}, "no checked range"),
    ({"range": {"dxvk": "about 3"}}, "not a range"),
    ({"labels": ["one"]}, "one label per choice"),
    ({"colour": "red"}, "unexpected keyword"),
])
def test_a_wrong_table_is_refused(change: dict, message: str) -> None:
    setting = {"id": "x", "group": "g", "title": "X", "control": "choice", "choices": [0, 1], "labels": ["a", "b"],
               "default": 0, "unset_when": 0, "big_picture": "apply", "range": {"dxvk": ">=3.0,<4.0"},
               "mechanism": {"d3d11": "d3d11.x"}} | change
    with pytest.raises((RulesError, ValueError), match=message):
        rules_mod.build({"layers": {"dxvk": {"title": "DXVK", "apis": ["d3d11"]}}, "setting": [setting]})


def test_vkbasalt_settings_are_complete() -> None:
    table = rules_mod.load()
    layer = table.layers["vkbasalt"]
    assets = Path(__file__).parents[2] / "assets"
    for path in [*layer["reshade"].values(), layer["include"]]:
        assert (assets / path).exists(), path
    for rule in table.settings:
        if rule.layer != "vkbasalt":
            continue
        for value, path in rule.files.items():
            assert value in rule.choices and (assets / path).is_file(), (rule.id, value)
        assert set(rule.selects) | {rule.unset_when} >= set(rule.choices) or not rule.selects, rule.id
    effects = {r.effect for r in table.settings if r.effect} | {e for r in table.settings for e in r.selects.values()}
    assert effects == set(layer["order"])
    for release in layer["ge"].values():
        assert ranges_contains(">=0.3,<0.4", release)


def ranges_contains(text: str, release: str) -> bool:
    from refine.core import ranges

    return ranges.contains(text, ranges.release(release))


@pytest.mark.parametrize(("change", "message"), [
    ({"mechanism": {"d3d11": "x"}}, "no mechanism|no checked range"),
    ({"apis": ["d3d7"]}, "unknown API"),
    ({"key": "", "selects": {}}, "writes a key"),
    ({"effect": "bloom"}, "isn't in the vkBasalt order"),
    ({"layer": "reshade"}, "layer must be"),
])
def test_a_wrong_vkbasalt_setting_is_refused(change: dict, message: str) -> None:
    setting = {"id": "x", "group": "g", "title": "X", "control": "switch", "default": False, "big_picture": "apply",
               "layer": "vkbasalt", "apis": ["d3d11"], "range": {"vkbasalt": ">=0.3,<0.4"}, "key": "k",
               "effect": "cas"} | change
    with pytest.raises(RulesError, match=message):
        rules_mod.build({"layers": {"vkbasalt": {"title": "vkBasalt", "apis": [], "order": ["cas"]}},
                         "setting": [setting]})
