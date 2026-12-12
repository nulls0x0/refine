# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
from refine.core.gamestatus import BAD, OK, WARN, status

ON = "/r/refine-run %command%"


def line(last: dict | None) -> tuple[str, str]:
    result = status(ON, True, "", False, last)
    return result.mark, result.text


def test_an_on_game_by_its_last_launch() -> None:
    assert line(None) == (WARN, "launch once to detect")
    assert line({"outcome": "detect"}) == (WARN, "launch once to detect")
    assert line({"outcome": "detected", "detected": {"d3d12": "x"}}) == \
        (WARN, "detected Direct3D 12: settings apply from the next launch")
    assert line({"outcome": "applied", "skipped": [{"setting": "pacing.cap", "reason": "Big Picture",
                                                    "severity": "info"}]}) == (OK, "applied")
    assert line({"outcome": "without-refine", "error": "RuntimeError: boom"}) == \
        (BAD, "the last launch ran without Refine: RuntimeError: boom")


def test_the_worst_skip_leads() -> None:
    skipped = [{"setting": "a", "reason": "invalid", "severity": "warn"},
               {"setting": "b", "reason": "DXVK 4.0 isn't a checked release", "severity": "bad"},
               {"setting": "c", "reason": "Big Picture", "severity": "info"}]
    assert line({"outcome": "skipped", "skipped": skipped}) == (BAD, "b: DXVK 4.0 isn't a checked release (and 1 more)")


def test_off_and_removed() -> None:
    assert status("", False, "", False).text == "off"
    assert status("-dx12", True, "", False).mark == BAD
