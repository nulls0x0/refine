# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
import pytest

from refine.core import ranges
from refine.core.rules import load
from refine.core.validate import decimals, validate, validate_values

RULES = load().by_id()


@pytest.mark.parametrize(("setting", "value"), [
    ("texture.lod_bias", -3.0), ("texture.lod_bias", 3), ("texture.lod_bias", 0.25), ("texture.lod_bias", -0.45),
    ("texture.anisotropy", 16), ("texture.clamp_negative_lod", True), ("pacing.cap", "off"),
    ("pacing.cap", "display"), ("pacing.cap", 20), ("pacing.cap", 500), ("pacing.cap", 144),
    ("pacing.vsync", "off"), ("pacing.latency", 1),
])
def test_valid(setting: str, value: object) -> None:
    assert validate(RULES[setting], value) is None


@pytest.mark.parametrize(("setting", "value", "message"), [
    ("texture.lod_bias", -3.25, "-3.00 to 3.00, two decimal places"),
    ("texture.lod_bias", 0.125, "two decimal places"),
    ("texture.lod_bias", "0.5", "-3.00 to 3.00"),
    ("texture.lod_bias", True, "-3.00 to 3.00"),
    ("texture.anisotropy", 3, "Game's choice, 2x, 4x, 8x, 16x"),
    ("texture.anisotropy", True, "one of"),
    ("texture.clamp_negative_lod", 1, "on or off"),
    ("pacing.cap", 19, "20 to 500, whole numbers"),
    ("pacing.cap", 60.5, "whole numbers"),
    ("pacing.cap", 60.0, "whole numbers"),
    ("pacing.cap", "60", "one of"),
    ("pacing.latency", 2, "Game's choice, One frame queued"),
])
def test_invalid(setting: str, value: object, message: str) -> None:
    assert message in (validate(RULES[setting], value) or "")


def test_decimals_count_as_written() -> None:
    assert (decimals(0.1), decimals(0.45), decimals(1.0), decimals(3), decimals(-0.125)) == (1, 2, 0, 0, 3)


def test_validate_values_keeps_the_good_and_names_the_rest() -> None:
    good, problems = validate_values(RULES, {"texture.anisotropy": 16, "pacing.cap": 9000, "sharpness": 1})
    assert good == {"texture.anisotropy": 16}
    assert [p.setting for p in problems] == ["pacing.cap", "sharpness"]
    assert "not a setting Refine knows" in problems[1].message


@pytest.mark.parametrize(("text", "value", "inside"), [
    (">=3.0,<4.0", (3, 2), True), (">=3.0,<4.0", (3, 1, 1), True), (">=3.0,<4.0", (3,), True),
    (">=3.0,<4.0", (4, 0), False), (">=3.0,<4.0", (2, 7), False), (">=3.1,<4.0", (3, 0, 9), False),
    ("==3.1", (3, 1, 0), True),
])
def test_ranges(text: str, value: tuple, inside: bool) -> None:
    assert ranges.contains(text, value) is inside


def test_bad_ranges_and_releases() -> None:
    for bad in ("3.0", ">=3.x", ""):
        with pytest.raises(ValueError):
            ranges.parse(bad)
    with pytest.raises(ValueError):
        ranges.release("v3.2")
    assert ranges.show((3, 1, 1)) == "3.1.1"
