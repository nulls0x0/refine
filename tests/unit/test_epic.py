# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Games from Epic's launcher: the hook, a launch, and its report."""

import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from refine.adapters import epic
from refine.adapters.files import Files
from refine.adapters.library import Library
from refine.adapters.reports import Reports
from refine.adapters.steam import Steam
from refine.adapters.store import Store
from refine.core.errors import RefineError
from refine.core.gamestatus import BAD, OK, WARN
from refine.core.paths import Paths
from refine.launch import epic as launch
from tests.unit.test_prepare import LOGS, fake_proton, write

GAME = "epic-Fortnite"
CHECKOUT = Path(__file__).resolve().parents[2]
D3D12 = {"apis": {"d3d12": {"last_seen_launch": 1}}, "launches": 1, "on": True}


def install(home: Path) -> None:
    folder = home / "Games/FN"
    (folder / "Bin/EasyAntiCheat").mkdir(parents=True)
    (folder / "Bin/game.exe").write_bytes(b"MZ")
    plain = home / "Games/Plain Game"
    plain.mkdir()
    (plain / "plain.exe").write_bytes(b"MZ")

    def entry(artifact: str, where: Path, **more: str) -> str:
        return json.dumps({"artifactId": artifact, "dir": str(where), "platform": "Windows", "itemId": artifact} | more)

    root = home / ".local/share/com.epicgames.eglv2"
    root.mkdir(parents=True)
    (root / "installations.jsonl").write_text(
        "\n".join(['{"version": 1}', "not json", entry("Fortnite", Path("/gone"), launchExecutable="Bin/game.exe"),
                   entry("Fortnite", folder, launchExecutable="Bin/game.exe"), entry("AddOn", folder),
                   entry("Gone", plain, launchExecutable="gone.exe"),
                   entry("Native", plain, launchExecutable="plain.exe", platform="Linux"),
                   entry("../x", plain, launchExecutable="plain.exe"),
                   entry("ab12", plain, launchExecutable="plain.exe")]) + "\n")
    (root / "cache/prod").mkdir(parents=True)
    (root / "cache/prod/catalog-cache.json").write_text(json.dumps({"items": {
        "Fortnite": {"item": {"title": "Fortnite"}}, "UE": {"item": {}}}}))


@pytest.fixture
def home(tmp_path) -> Path:
    home = tmp_path / "home"
    install(home)
    return home


@pytest.fixture
def lib(home) -> Library:
    files = Files(home)
    return Library(Paths(home=home, checkout=CHECKOUT), Steam(home / "steam", files, running=lambda: False),
                   Store(files))


def state(home: Path) -> dict:
    return tomllib.loads((home / f".local/state/refine/games/{GAME}.toml").read_text())


def reports(home: Path) -> list[dict]:
    return [tomllib.loads(p.read_text()) for p in sorted((home / f".local/state/refine/reports/{GAME}").glob("*"))]


def start(home: Path, proton: Path, pid: int = 0, **extra: str) -> dict:
    return launch.changes(str(proton), pid, {"HOME": str(home), "PATH": "/usr/bin",
                                             "STEAM_COMPAT_INSTALL_PATH": str(home / "Games/FN")} | extra)


def test_the_installed_games_are_listed(lib) -> None:
    entry, plain = lib.entries()
    assert (plain.game.id, plain.game.name) == ("epic-ab12", "Plain Game")       # no title known: its folder's name
    assert lib.epic.anticheat("epic-ab12") == ""
    assert (entry.game.id, entry.game.name, entry.account.name) == (GAME, "Fortnite", "Epic Games")
    assert (entry.status.mark, entry.status.text) == (OK, "off")
    assert lib.epic.anticheat(GAME) == "Easy Anti-Cheat"


def test_on_and_off(lib) -> None:
    entry = lib.entries()[0]
    lib.turn_on(entry.game)
    entry = lib.entries()[0]
    assert entry.status.on and entry.status.text == "launch once to detect"
    lib.paths.epic_hook.unlink()
    entry = lib.entries()[0]
    assert (entry.status.mark, entry.status.on) == (BAD, False) and "hook" in entry.status.text
    lib.turn_on(entry.game)
    lib.turn_off(entry.game)
    assert not lib.paths.epic_hook.exists() and lib.entries()[0].status.text == "off"


def test_the_users_own_protonfixes_file_is_never_touched(lib) -> None:
    entry = lib.entries()[0]
    hook = lib.paths.epic_hook
    hook.parent.mkdir(parents=True)
    hook.write_text("def main(): pass\n")
    with pytest.raises(RefineError):
        lib.turn_on(entry.game)
    assert not lib.epic.is_on(GAME)
    lib.epic.turn_off(GAME)
    lib.epic.refresh()
    assert hook.read_text() == "def main(): pass\n"


def test_an_update_refreshes_the_hook_only_while_on(lib) -> None:
    hook = lib.paths.epic_hook
    hook.parent.mkdir(parents=True)
    hook.write_text(epic.MARKER + 'older."""\n')
    lib.epic.refresh()
    assert "older" in hook.read_text()
    lib.epic.turn_on(GAME)
    hook.write_text(epic.MARKER + 'older."""\n')
    lib.epic.refresh()
    assert hook.read_text() == lib.epic.hook_text()


def test_a_game_thats_off_or_unknown_gets_nothing(home, tmp_path) -> None:
    none = {"set": {}, "unset": []}
    assert start(home, fake_proton(tmp_path)) == none
    assert start(home, Path("/p"), STEAM_COMPAT_INSTALL_PATH="/elsewhere") == none


def test_a_launch_is_known_by_its_install_folder(home, lib) -> None:
    def found(**environ: str) -> str | None:
        install = lib.epic.started_by(environ)
        return install.id if install else None

    assert found(STEAM_COMPAT_INSTALL_PATH=f"{home}/Games/FN/") == GAME
    assert found(STEAM_COMPAT_DATA_PATH="/x/compatdata/Fortnite") == GAME
    assert found(STEAM_COMPAT_DATA_PATH="/x/compatdata/Plain Game") == "epic-ab12"
    assert found(STEAM_COMPAT_DATA_PATH="/x/compatdata/Else") is None and found() is None


def test_an_uninstalled_game_thats_on_can_still_be_turned_off(home, lib) -> None:
    lib.epic.turn_on("epic-ab12")
    lib.epic.turn_on(GAME)
    (home / "Games/Plain Game/plain.exe").unlink()
    plain = lib.entries()[1]
    assert plain.game.name == "Plain Game" and plain.status.on
    lib.turn_off(plain.game)
    assert [e.game.id for e in lib.entries()] == [GAME] and lib.paths.epic_hook.exists()    # Fortnite needs it


def test_a_game_without_an_anticheat_is_watched(home, tmp_path, lib, monkeypatch) -> None:
    """A Proton stand-in runs while the watcher does; when it exits, the watcher writes the report."""
    proton = fake_proton(tmp_path, "GE-Proton11-14")
    lib.epic.turn_on("epic-ab12")
    started: list[int] = []
    monkeypatch.setattr(launch, "watch_apart", lambda game, pid, environ, lookup: started.append(pid) or os.getpid())
    with subprocess.Popen(["sleep", "0.5"]) as game:
        environ = {"HOME": str(home), "STEAM_COMPAT_DATA_PATH": "/x/compatdata/Plain Game"}
        launch.changes(str(proton), game.pid, environ)
        run = home / ".local/state/refine/run/epic-ab12"
        (run / "vkd3d.log").write_bytes((LOGS / "drg-d3d12/vkd3d.log").read_bytes())
        lib.entries()
        launch.watch("epic-ab12", game.pid, environ, "", 0.05, 0.05)
    assert started == [game.pid]
    assert list(Reports(lib.paths, lib.store).latest("epic-ab12")["detected"]) == ["d3d12"]


def test_a_game_with_an_anticheat_is_never_looked_at(home, tmp_path, lib, monkeypatch) -> None:
    def scan(_self: object) -> None:
        raise AssertionError("looked")

    monkeypatch.setattr("refine.adapters.proc.Scanner.scan", scan)
    monkeypatch.setattr(launch, "watch_apart", lambda *_args: os.getpid())
    lib.epic.turn_on(GAME)
    write(home / f".config/refine/games/{GAME}.toml", {"values": {"pacing.cap": 130}})
    with subprocess.Popen(["sleep", "0.3"]) as game:
        start(home, fake_proton(tmp_path), game.pid)
        launch.watch(GAME, game.pid, {"HOME": str(home)}, "", 0.05, 0.05)
    entry = lib.entries()[0]
    assert "P in its settings" in entry.status.text          # over, and its logs showed no API


def test_a_relaunch_keeps_the_last_launchs_detection(home, tmp_path, lib, monkeypatch) -> None:
    """Closing a game and starting it again at once, while the first launch's watcher still sleeps."""
    monkeypatch.setattr(launch, "watch_apart", lambda *_args: os.getpid())
    lib.epic.turn_on(GAME)
    with subprocess.Popen(["sleep", "60"]) as game:
        start(home, fake_proton(tmp_path / "a"), game.pid)
        (home / f".local/state/refine/run/{GAME}/vkd3d.log").write_bytes((LOGS / "drg-d3d12/vkd3d.log").read_bytes())
        game.kill()
    start(home, fake_proton(tmp_path / "b"), os.getpid())
    assert list(state(home)["apis"]) == ["d3d12"]
    launch.watch(GAME, game.pid, {"HOME": str(home)}, "", 0.05, 0.05)     # the first's watcher wakes: nothing to do
    assert "process" in reports(home)[-1] and state(home)["launches"] == 1


def test_damaged_files_never_crash_the_list(lib) -> None:
    hook = lib.paths.epic_hook
    hook.parent.mkdir(parents=True)
    hook.write_bytes(b"# caf\xe9\n")
    with pytest.raises(RefineError):
        lib.turn_on(lib.entries()[0].game)
    (lib.paths.epic_root / "installations.jsonl").write_bytes(b"\xff")
    assert lib.entries() == []


def test_names_ignore_case_as_wine_does(tmp_path) -> None:
    (tmp_path / "Bin").mkdir()
    (tmp_path / "Bin/Game.exe").touch()
    assert epic.has_file(tmp_path, "bin\\GAME.EXE") and not epic.has_file(tmp_path, "bin/other.exe")


def test_an_epic_game_isnt_watched_through_steam(tmp_path) -> None:
    from refine.adapters.proc import Scanner

    (tmp_path / "7").mkdir()
    (tmp_path / "7/environ").write_bytes(
        b"SteamGameId=5\0STEAM_COMPAT_DATA_PATH=/h/com.epicgames.eglv2/compat/compatdata/Fortnite\0")
    assert not Scanner(b"SteamGameId=5", tmp_path)._ours("7")



def test_first_launch_detects_and_the_next_applies_everything(home, tmp_path, lib) -> None:
    proton = fake_proton(tmp_path, "GE-Proton11-14")
    lib.epic.turn_on(GAME)
    write(home / f".config/refine/games/{GAME}.toml", {"values": {
        "pacing.cap": 130, "sharpen.kind": "dls", "sharpen.dls": 0.7, "aa.kind": "smaa", "colour.vibrance": 0.7,
        "colour.contrast": 0.2, "colour.lut": "warm", "effects.toggle_key": "End"}})
    first = start(home, proton, os.getpid())
    run = home / f".local/state/refine/run/{GAME}"
    assert first["set"]["VKD3D_LOG_FILE"] == str(run / "vkd3d.log") and "VKD3D_FRAME_RATE" not in first["set"]
    assert reports(home)[-1]["outcome"] == "detect"

    (run / "vkd3d.log").write_bytes((LOGS / "drg-d3d12/vkd3d.log").read_bytes())
    assert lib.entries()[0].status.text == "launch once to detect"       # Proton (this process) is still running
    path, data = Reports(lib.paths, lib.store).newest(GAME)
    lib.store.write(path, {**data, "process": {"pid": os.getpid(), "started": "1"}})     # its PID was reused: ended
    entry = lib.entries()[0]
    assert entry.status.mark == WARN and "detected Direct3D 12" in entry.status.text
    lib.entries()
    assert state(home)["launches"] == 1 and state(home)["on"] is True

    second = start(home, proton)["set"]
    assert second["VKD3D_FRAME_RATE"] == "130" and second["REFINE_VKBASALT"] == "1"
    conf = Path(second["VKBASALT_CONFIG_FILE"]).read_text()
    assert "effects = vibrance:curves:lut:smaa:dls" in conf and "toggleKey = End" in conf
    assert (home / ".local/state/refine/layers/ge-proton11-14/refine_vkbasalt.json").is_file()
    assert reports(home)[-1]["outcome"] == "applied"

    # The layers' logs show vkBasalt never loaded: amber
    (run / "vkd3d.log").write_bytes((LOGS / "drg-d3d12/vkd3d.log").read_bytes())
    assert "didn't load" in lib.entries()[0].status.text


def test_a_failure_starts_the_game_unchanged_and_says_so(home, tmp_path, lib, monkeypatch) -> None:
    def broken(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("broken")

    lib.epic.turn_on(GAME)
    monkeypatch.setattr("refine.launch.prepare.prepare", broken)
    assert start(home, fake_proton(tmp_path), DXVK_CONFIG="x") == {"set": {}, "unset": []}
    assert lib.entries()[0].status.mark == BAD and reports(home)[-1]["error"] == "RuntimeError: broken"


STAND_IN = """
import json, os, sys, types
sys.path.insert(0, sys.argv[1])
class S: pass
g_session, g_proton = S(), S()
g_session.env, g_proton.base_dir = {"KEEP": "1", "DXVK_CONFIG": "y"}, sys.argv[2] + "/"
pf, util, fix = [types.ModuleType(n) for n in ("protonfixes", "protonfixes.util", "protonfixes.fix")]
ran = []
def set_environment(k, v): os.environ[k] = v; g_session.env[k] = v
util.set_environment = set_environment
fix.config = S(); fix.config.main = S(); fix.config.main.enable_global_fixes = True
fix.get_game_id = lambda: "2"
def run_fix(game_id, stage, default=False, local=False): ran.append((game_id, stage, default, local))
fix._run_fix = run_fix
if "OLD" in os.environ:
    fix._run_fix = lambda game_id, default, local: ran.append((game_id, default, local))
pf.util, pf.fix = util, fix
sys.modules.update({"protonfixes": pf, "protonfixes.util": util, "protonfixes.fix": fix})
import default
default.main()
print(json.dumps({"env": g_session.env, "ran": ran}))
"""


def run_hook(home: Path, proton: Path, data: Path, **extra: str) -> dict:
    env = {"HOME": str(home), "PATH": os.environ["PATH"], "STEAM_COMPAT_DATA_PATH": str(data),
           "LD_PRELOAD": "", "PYTHONHOME": "/nowhere"} | extra
    done = subprocess.run([sys.executable, "-I", "-B", "-c", STAND_IN,
                           str(home / ".config/protonfixes/localfixes"), str(proton)],
                          env=env, capture_output=True, text=True, check=True)
    return json.loads(done.stdout) | {"err": done.stderr}


def test_the_hook(home, tmp_path, lib) -> None:
    proton = fake_proton(tmp_path, "GE-Proton11-14")
    lib.epic.turn_on(GAME)
    Store(Files(home)).write(home / f".local/state/refine/games/{GAME}.toml", D3D12)
    write(home / f".config/refine/games/{GAME}.toml", {"values": {"pacing.cap": 130}})
    compat = home / ".local/share/com.epicgames.eglv2/compat/compatdata"
    hook = lib.paths.epic_hook
    hook.write_text(hook.read_text().replace(lib.epic.hook_text().split("PYTHON = ")[1].splitlines()[0],
                                             repr(sys.executable), 1))
    got = run_hook(home, proton, compat / "Fortnite", STEAM_COMPAT_INSTALL_PATH=str(home / "Games/FN"))
    assert got["env"]["VKD3D_FRAME_RATE"] == "130" and got["env"]["KEEP"] == "1" and not got["err"]
    assert got["ran"] == [["2", "main", True, False]]              # GE-Proton's own defaults still run
    assert run_hook(home, proton, compat / "Other", OLD="1")["ran"] == [["2", True, False]]    # an older GE-Proton's
    for other in (compat / "Other", home / ".local/share/Steam/steamapps/compatdata/548430"):
        got = run_hook(home, proton, other, STEAM_COMPAT_INSTALL_PATH=str(home / 'elsewhere'))
        assert got["env"] == {"KEEP": "1", "DXVK_CONFIG": "y"} and got["ran"] and not got["err"]


def test_a_hook_whose_refine_is_gone_leaves_the_game_alone(home, tmp_path, lib) -> None:
    lib.epic.turn_on(GAME)
    hook = lib.paths.epic_hook
    hook.write_text(epic.HOOK.format(python="/gone/python", failed=str(lib.paths.epic_failed)))
    got = run_hook(home, fake_proton(tmp_path),
                   home / ".local/share/com.epicgames.eglv2/compat/compatdata/Fortnite",
                   STEAM_COMPAT_INSTALL_PATH=str(home / "Games/FN"))
    assert got["env"] == {"KEEP": "1", "DXVK_CONFIG": "y"} and "FileNotFoundError" in got["err"]
    status = lib.entries()[0].status
    assert status.mark == BAD and "FileNotFoundError" in status.text and not lib.paths.epic_failed.exists()
