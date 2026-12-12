# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
import pytest

from refine.adapters.files import Files, LinkedPath
from refine.adapters.steam import Steam, SteamFileError, SteamOpen, steam_running
from refine.core import binvdf, vdf
from tests import steamtree as tree


class Switch:
    def __init__(self) -> None:
        self.open = False

    def __call__(self) -> bool:
        return self.open


@pytest.fixture
def steam(tmp_path):
    root = tree.build(tmp_path, drg="-dx12", second_account=True, extra_library=True)
    return Steam(root, Files(tmp_path), running=Switch())


def test_accounts_are_named_and_steams_empty_folder_left_out(steam) -> None:
    assert [(a.id, a.name) for a in steam.accounts()] == [(tree.ACCOUNT, "Alex"), (tree.SECOND, "Sam")]


def test_games_from_every_library_without_steams_tools(steam) -> None:
    assert [a.name for a in steam.installed()] == ["Counter-Strike 2", "Deep Rock Galactic", "Risk of Rain 2"]


def test_each_account_has_the_installed_games_and_its_own_shortcuts(steam) -> None:
    mine = {g.name: g for g in steam.games(tree.ACCOUNT)}
    assert sorted(mine) == ["Battle Net", "Counter-Strike 2", "Deep Rock Galactic", "Risk of Rain 2"]
    assert mine["Deep Rock Galactic"].launch_options == "-dx12"
    bnet = mine["Battle Net"]
    assert (bnet.kind, bnet.id, bnet.index) == ("shortcut", str(tree.BNET), "0")
    assert bnet.launch_options.startswith("ENABLE_VKBASALT=1")
    theirs = [g.name for g in steam.games(tree.SECOND)]
    assert "Battle Net" not in theirs and "Deep Rock Galactic" in theirs


def test_setting_a_steam_games_options_changes_only_that(steam, tmp_path) -> None:
    path = steam.localconfig(tree.ACCOUNT)
    before = path.read_text()
    drg = next(g for g in steam.games(tree.ACCOUNT) if g.id == "548430")
    steam.set_options(drg, "/r/refine-run %command% -dx12")
    after = path.read_text()
    assert [line for line in after.splitlines() if line not in before.splitlines()] == \
        ['\t\t\t\t\t\t"LaunchOptions"\t\t"/r/refine-run %command% -dx12"']
    assert steam.current_options(drg) == "/r/refine-run %command% -dx12"
    steam.set_options(drg, "")
    assert "LaunchOptions" not in vdf.parse(path.read_text())["UserLocalConfigStore"]["Software"]["Valve"][
        "Steam"]["apps"]["548430"]


def test_a_game_without_an_entry_gets_one(steam) -> None:
    cs2 = next(g for g in steam.games(tree.ACCOUNT) if g.id == "730")
    steam.set_options(cs2, "x %command%")
    assert steam.current_options(cs2) == "x %command%"


def test_setting_a_shortcuts_options_keeps_every_other_byte(steam) -> None:
    path = steam.shortcuts(tree.ACCOUNT)
    before = binvdf.parse(path.read_bytes())
    bnet = next(g for g in steam.games(tree.ACCOUNT) if g.kind == "shortcut")
    steam.set_options(bnet, "/r/refine-run %command%")
    after = binvdf.parse(path.read_bytes())
    before["shortcuts"]["0"]["LaunchOptions"] = "/r/refine-run %command%"
    assert binvdf.dump(after) == binvdf.dump(before)


def test_nothing_is_written_while_steam_is_open(steam) -> None:
    steam.running.open = True
    drg = next(g for g in steam.games(tree.ACCOUNT) if g.id == "548430")
    before = steam.localconfig(tree.ACCOUNT).read_bytes()
    with pytest.raises(SteamOpen):
        steam.set_options(drg, "x %command%")
    assert steam.localconfig(tree.ACCOUNT).read_bytes() == before


def test_steams_files_are_never_written_through_a_link(tmp_path) -> None:
    root = tree.build(tmp_path / "home")
    elsewhere = tmp_path / "elsewhere"
    (root / "userdata" / tree.ACCOUNT / "config").rename(elsewhere)
    (root / "userdata" / tree.ACCOUNT / "config").symlink_to(elsewhere)
    steam = Steam(root, Files(tmp_path / "home"), running=Switch())
    drg = next(g for g in steam.games(tree.ACCOUNT) if g.id == "548430")
    before = (elsewhere / "localconfig.vdf").read_bytes()
    with pytest.raises(LinkedPath):
        steam.set_options(drg, "x %command%")
    assert (elsewhere / "localconfig.vdf").read_bytes() == before


def test_a_file_refine_cant_keep_is_left_alone(steam) -> None:
    path = steam.localconfig(tree.ACCOUNT)
    path.write_text('"UserLocalConfigStore" { [$WIN32] "x" "y" }\n')
    with pytest.raises(SteamFileError):
        steam.games(tree.ACCOUNT)
    assert path.read_text() == '"UserLocalConfigStore" { [$WIN32] "x" "y" }\n'


def test_steam_running_finds_this_users_steam(tmp_path) -> None:
    proc = tmp_path / "proc"
    for pid, comm in (("1", "systemd"), ("42", "steam"), ("self", "x")):
        (proc / pid).mkdir(parents=True)
        (proc / pid / "comm").write_text(comm + "\n")
    import os

    assert steam_running(proc, os.getuid())
    assert not steam_running(proc, os.getuid() + 1)
    (proc / "42" / "comm").write_text("steamwebhelper\n")
    assert not steam_running(proc, os.getuid())
