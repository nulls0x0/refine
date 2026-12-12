# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
import pytest

from refine.adapters.files import Files
from refine.adapters.library import Library
from refine.adapters.steam import Steam, SteamOpen
from refine.adapters.store import Store
from refine.core import binvdf
from refine.core.gamestatus import BAD, OK, WARN
from refine.core.paths import Paths
from tests import steamtree as tree

BNET_OPTIONS = "ENABLE_VKBASALT=1 VKBASALT_CONFIG_FILE=/w.conf %command%"


class Switch:
    def __init__(self) -> None:
        self.open = False

    def __call__(self) -> bool:
        return self.open


@pytest.fixture
def lib(tmp_path):
    root = tree.build(tmp_path, drg="-dx12", bnet=BNET_OPTIONS)
    paths = Paths(home=tmp_path, checkout=tmp_path / "refine")
    files = Files(tmp_path)
    return Library(paths, Steam(root, files, running=Switch()), Store(files))


def game(lib, name):
    return next(e.game for e in lib.entries() if e.game.name == name)


def entry(lib, name):
    return next(e for e in lib.entries() if e.game.name == name)


def test_every_game_starts_off(lib) -> None:
    assert {e.game.name: (e.status.mark, e.status.text) for e in lib.entries()} == {
        "Battle Net": (OK, "off"), "Counter-Strike 2": (OK, "off"), "Deep Rock Galactic": (OK, "off")}


def test_turning_on_and_off_puts_the_options_back_exactly(lib) -> None:
    drg = game(lib, "Deep Rock Galactic")
    outcome = lib.turn_on(drg)
    assert outcome.done and "is on" in outcome.message
    run = str(lib.paths.run_script)
    assert lib.steam.current_options(drg) == f"{run} %command% -dx12"
    assert entry(lib, "Deep Rock Galactic").status.text == "launch once to detect"
    assert lib.original(drg) == "-dx12"
    outcome = lib.turn_off(drg)
    assert outcome.done and "as they were" in outcome.message
    assert lib.steam.current_options(drg) == "-dx12"
    assert lib.original(drg) is None


def test_a_shortcut_names_the_variables_refine_will_replace(lib) -> None:
    bnet = game(lib, "Battle Net")
    before = lib.steam.shortcuts(tree.ACCOUNT).read_bytes()
    outcome = lib.turn_on(bnet)
    assert outcome.replaced == ["ENABLE_VKBASALT", "VKBASALT_CONFIG_FILE"]
    assert lib.steam.current_options(bnet) == f"ENABLE_VKBASALT=1 VKBASALT_CONFIG_FILE=/w.conf " \
                                              f"{lib.paths.run_script} %command%"
    lib.turn_off(bnet)
    assert lib.steam.shortcuts(tree.ACCOUNT).read_bytes() == before


def test_a_change_made_in_steam_since_is_kept(lib) -> None:
    drg = game(lib, "Deep Rock Galactic")
    lib.turn_on(drg)
    lib.steam.set_options(drg, lib.steam.current_options(drg) + " -nomovies")
    outcome = lib.turn_off(drg)
    assert "took out only its own" in outcome.message
    assert lib.steam.current_options(drg) == "%command% -dx12 -nomovies"


def test_while_steam_is_open_changes_wait(lib) -> None:
    drg = game(lib, "Deep Rock Galactic")
    before = lib.steam.localconfig(tree.ACCOUNT).read_bytes()
    lib.steam.running.open = True
    outcome = lib.turn_on(drg)
    assert not outcome.done and "when Steam closes" in outcome.message
    assert lib.steam.localconfig(tree.ACCOUNT).read_bytes() == before
    status = entry(lib, "Deep Rock Galactic").status
    assert (status.mark, status.pending) == (WARN, "on")
    assert "Steam is open: changes wait until it closes" in status.text
    with pytest.raises(SteamOpen):
        lib.apply_pending()
    lib.steam.running.open = False
    assert "Apply now" in entry(lib, "Deep Rock Galactic").status.text
    [result] = lib.apply_pending()
    assert result.done and lib.steam.current_options(drg).endswith("refine-run %command% -dx12")
    assert lib.pending() == {} and not lib.paths.pending_file.exists()


def test_turning_off_a_waiting_change_cancels_it(lib) -> None:
    drg = game(lib, "Deep Rock Galactic")
    lib.steam.running.open = True
    lib.turn_on(drg)
    lib.turn_off(drg)
    assert lib.pending() == {} and entry(lib, "Deep Rock Galactic").status.text == "off"


def test_a_launcher_removed_in_steam_is_shown_red(lib) -> None:
    drg = game(lib, "Deep Rock Galactic")
    lib.turn_on(drg)
    lib.steam.set_options(drg, "-dx12")      # the user cleared it in Steam's properties
    status = entry(lib, "Deep Rock Galactic").status
    assert status.mark == BAD and "removed" in status.text
    lib.turn_on(game(lib, "Deep Rock Galactic"))    # add it back
    assert entry(lib, "Deep Rock Galactic").status.text == "launch once to detect"
    assert lib.original(drg) == "-dx12"


def test_forgetting_a_removed_launcher(lib) -> None:
    drg = game(lib, "Deep Rock Galactic")
    lib.turn_on(drg)
    lib.steam.set_options(drg, "")
    lib.forget(drg)
    assert entry(lib, "Deep Rock Galactic").status.text == "off"


def test_a_waiting_change_for_a_game_since_removed_is_dropped(lib) -> None:
    bnet = game(lib, "Battle Net")
    lib.steam.running.open = True
    lib.turn_on(bnet)
    lib.steam.shortcuts(tree.ACCOUNT).write_bytes(binvdf.dump({"shortcuts": {}}))
    lib.steam.running.open = False
    [result] = lib.apply_pending()
    assert "no longer in Steam" in str(result)
    assert lib.pending() == {}


def test_the_original_options_are_kept_per_account(tmp_path) -> None:
    root = tree.build(tmp_path, drg="-dx12", second_account=True)
    paths = Paths(home=tmp_path, checkout=tmp_path / "refine")
    files = Files(tmp_path)
    lib = Library(paths, Steam(root, files, running=Switch()), Store(files))
    mine = next(e.game for e in lib.entries() if e.account.id == tree.ACCOUNT and e.game.id == "548430")
    theirs = next(e.game for e in lib.entries() if e.account.id == tree.SECOND and e.game.id == "548430")
    lib.turn_on(mine)
    lib.turn_on(theirs)
    assert (lib.original(mine), lib.original(theirs)) == ("-dx12", "")
    lib.turn_off(theirs)
    assert lib.original(mine) == "-dx12" and lib.steam.current_options(theirs) == ""


def test_the_app_looks_up_each_installed_protons_build_once(lib, monkeypatch) -> None:
    from tests.unit.test_versions_lookup import VALVE, GitHub, fake_proton

    gh = GitHub()
    monkeypatch.setattr("refine.adapters.github.fetch", gh)
    fake_proton(lib.steam.root / "steamapps/common/Proton - Experimental", VALVE, [])
    (lib.steam.root / "steamapps/common/Proton - Experimental/proton").write_text("")
    assert lib.builds_to_look_up() == [VALVE]
    assert lib.look_up_builds() == ["vkd3d-proton build 0959f0e49 is release 3.1"]
    assert lib.builds_to_look_up() == [] and lib.look_up_builds() == [] and len(gh.urls) == 3


@pytest.fixture
def moved(tmp_path):
    """Refine moved from ~/refine to /opt/refine, with a link left in its place, and Deep Rock Galactic
    turned on while it was in ~/refine."""
    root = tree.build(tmp_path, drg="-dx12", bnet=BNET_OPTIONS)
    checkout = tmp_path / "opt/refine"
    checkout.mkdir(parents=True)
    (tmp_path / "refine").symlink_to(checkout)
    files = Files(tmp_path)
    lib = Library(Paths(home=tmp_path, checkout=checkout), Steam(root, files, running=Switch()), Store(files))
    drg = game(lib, "Deep Rock Galactic")
    lib._set_original(drg, "-dx12")   # noqa: SLF001
    lib.steam.set_options(drg, f"{tmp_path}/refine/refine-run %command% -dx12")
    return lib


def test_a_moved_copy_names_its_new_place_then_removes_the_link(moved) -> None:
    lib = moved
    assert not lib.remove_old_link()                      # a game still names it
    assert lib.queue_repoints() == 1 and lib.queue_repoints() == 0
    assert entry(lib, "Deep Rock Galactic").status.on    # still on meanwhile, not "turning off"
    (outcome,) = lib.apply_pending()
    drg = game(lib, "Deep Rock Galactic")
    assert outcome.done and lib.steam.current_options(drg) == f"{lib.run_script} %command% -dx12"
    assert not lib.old_link.exists() and not lib.old_link.is_symlink() and not lib.pending()
    assert "as they were" in lib.turn_off(drg).message   # the options it found are still put back exactly


def test_with_steam_open_the_link_stays_until_it_closes(moved) -> None:
    lib = moved
    lib.steam.running.open = True
    assert lib.follow_move() == []
    assert lib.old_link.is_symlink() and list(lib.pending().values())[0]["want"] == "repoint"
    lib.steam.running.open = False
    (outcome,) = lib.follow_move()
    assert outcome.done and not lib.old_link.is_symlink()


def test_another_copys_launcher_is_left_alone(moved, tmp_path) -> None:
    lib = moved
    drg = game(lib, "Deep Rock Galactic")
    lib.steam.set_options(drg, "/home/dev/refine-work/refine-run %command%")
    assert lib.queue_repoints() == 0 and lib.follow_move() == []
    assert lib.steam.current_options(drg) == "/home/dev/refine-work/refine-run %command%"
    assert not lib.old_link.is_symlink()                  # nothing names it


def test_a_real_folder_where_refine_used_to_be_is_never_removed(lib, tmp_path) -> None:
    (tmp_path / "refine").mkdir(exist_ok=True)
    assert not lib.remove_old_link() and (tmp_path / "refine").is_dir()
