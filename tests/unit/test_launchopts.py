# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
import pytest

from refine.core import launchopts as lo

RUN = "/home/u/refine/refine-run"


@pytest.mark.parametrize(("before", "after"), [
    ("", f"{RUN} %command%"),
    ("   ", f"{RUN} %command%"),
    ("%command%", f"{RUN} %command%"),
    ("FOO=1 %command% -dx12", f"FOO=1 {RUN} %command% -dx12"),
    ("-dx12", f"{RUN} %command% -dx12"),
    ("gamemoderun %command%", f"gamemoderun {RUN} %command%"),
])
def test_add(before: str, after: str) -> None:
    assert lo.add(before, RUN) == after
    assert lo.contains(after) and not lo.contains(before)
    assert lo.add(after, RUN) == after        # once only


def test_a_path_with_spaces_is_quoted() -> None:
    options = lo.add("", "/home/u/my games/refine/refine-run")
    assert options == "'/home/u/my games/refine/refine-run' %command%"
    assert lo.contains(options) and lo.remove(options) == "%command%"


@pytest.mark.parametrize("original", ["", "-dx12", "FOO=1 %command% -dx12", "%command%",
                                      "ENABLE_VKBASALT=1 VKBASALT_CONFIG_FILE=/w.conf %command%"])
def test_restore_is_exact_when_unchanged(original: str) -> None:
    assert lo.restore(lo.add(original, RUN), original, RUN) == (original, True)


def test_restore_after_a_change_in_steam_takes_out_only_refine() -> None:
    added = lo.add("FOO=1 %command%", RUN)
    changed = added + " -windowed"
    assert lo.restore(changed, "FOO=1 %command%", RUN) == ("FOO=1 %command% -windowed", False)
    assert lo.restore(added, None, RUN) == ("FOO=1 %command%", False)


def test_a_launcher_from_a_moved_checkout_is_still_refines() -> None:
    old = "/old/place/refine-run %command% -dx12"
    assert lo.contains(old) and lo.remove(old) == "%command% -dx12"
    assert lo.add(old, RUN) == old


def test_other_refine_run_text_is_not_mistaken() -> None:
    assert not lo.contains("echo refine-run %command%")
    assert not lo.contains("/x/refine-run-old %command%")
    assert not lo.contains("/x/refine-run")


def test_managed_variables_before_the_command() -> None:
    assert lo.managed_variables("ENABLE_VKBASALT=1 VKBASALT_CONFIG_FILE=/w.conf %command%") == \
        ["ENABLE_VKBASALT", "VKBASALT_CONFIG_FILE"]
    assert lo.managed_variables("MANGOHUD=1 DXVK_CONFIG='a = 1' %command% DXVK_LOG_LEVEL=x") == ["DXVK_CONFIG"]
    assert lo.managed_variables("-dx12") == []
    assert lo.managed_variables('BROKEN="unclosed %command%') == []


def test_the_launcher_named_in_the_options() -> None:
    assert lo.runner("FOO=1 /home/u/refine/refine-run %command% -dx12") == "/home/u/refine/refine-run"
    assert lo.runner("'/home/u/my games/refine-run' %command%") == "/home/u/my games/refine-run"
    assert lo.runner("-dx12") is None


def test_repointing_names_the_new_place_and_keeps_the_rest() -> None:
    assert lo.repoint("FOO=1 /home/u/refine/refine-run %command% -dx12", "/opt/refine/refine-run") == \
        "FOO=1 /opt/refine/refine-run %command% -dx12"
    assert lo.repoint("'/home/u/my games/refine-run' %command%", "/opt/my refine/refine-run") == \
        "'/opt/my refine/refine-run' %command%"
    assert lo.repoint("-dx12", "/opt/refine/refine-run") == "-dx12"
