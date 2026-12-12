# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
import json
import sys
import tomllib
from pathlib import Path

import pytest

from refine.adapters import proton, vkbasalt
from refine.adapters.detection import check_vkbasalt
from refine.adapters.files import Files
from refine.core.detect import Program
from refine.core.paths import Paths
from refine.core.plan import BAD, WARN
from refine.core.report import Report
from refine.launch.prepare import prepare
from tests.unit.test_prepare import env_for, fake_proton, reports, run_main, steam_command, write

GE = {"GE-Proton11-16": "0.3.2.10"}


def ubuntu_root(tmp_path: Path, has32: bool = False) -> Path:
    root = tmp_path / "root"
    for arch in ("x86_64-linux-gnu", *(["i386-linux-gnu"] if has32 else [])):
        lib = root / "usr/lib" / arch / "vkbasalt"
        lib.mkdir(parents=True)
        (lib / "libvkbasalt.so").write_bytes(b"\x7fELF")
    return root


def test_ge_proton_games_get_ge_protons_copy(tmp_path) -> None:
    info = proton.read(fake_proton(tmp_path))
    copy = vkbasalt.choose(info, GE, ubuntu_version=lambda: pytest.fail("Ubuntu's isn't asked about"))
    assert (copy.name, copy.title, copy.has32, copy.library.release) == \
        ("ge-proton11-16", "GE-Proton11-16's vkBasalt", True, (0, 3, 2, 10))
    assert copy.library_path == f"{info.folder}/files/$LIB/libvkbasalt.so"
    assert copy.libraries == (f"{info.folder}/files/lib/x86_64-linux-gnu/libvkbasalt.so",
                              f"{info.folder}/files/lib/i386-linux-gnu/libvkbasalt.so")


def test_a_proton_reached_through_a_symlink_is_named_as_programs_map_it(tmp_path) -> None:
    real = fake_proton(tmp_path / "drive")
    (tmp_path / "steam").mkdir()
    (tmp_path / "steam/GE-Proton11-16").symlink_to(real)
    copy = vkbasalt.choose(proton.read(tmp_path / "steam/GE-Proton11-16"), GE)
    assert copy.libraries[0] == f"{real.resolve()}/files/lib/x86_64-linux-gnu/libvkbasalt.so"


def test_an_unchecked_ge_proton(tmp_path) -> None:
    copy = vkbasalt.choose(proton.read(fake_proton(tmp_path, "GE-Proton11-17")), GE)
    assert copy.library.release is None and copy.library.outside and copy.library.severity == BAD
    assert "GE-Proton11-17's vkBasalt hasn't been checked" in copy.library.why


def test_valves_proton_and_native_games_get_ubuntus(tmp_path) -> None:
    info = proton.read(fake_proton(tmp_path, "Proton - Experimental", vkbasalt=False))
    root = ubuntu_root(tmp_path)
    for game in (info, None):
        copy = vkbasalt.choose(game, GE, root=root, ubuntu_version=lambda: "0.3.2.10-1build1")
        assert (copy.name, copy.library.release, copy.has32) == ("ubuntu", (0, 3, 2, 10), False)
        assert copy.library_path == "/usr/$LIB/vkbasalt/libvkbasalt.so"
        assert copy.libraries == ("/usr/lib/x86_64-linux-gnu/vkbasalt/libvkbasalt.so",)


def test_without_ubuntus_package(tmp_path) -> None:
    copy = vkbasalt.choose(None, GE, root=tmp_path, ubuntu_version=lambda: None)
    assert copy.library.why == "vkBasalt isn't installed: run sudo apt install vkbasalt"
    assert copy.library.severity == WARN
    copy = vkbasalt.choose(None, GE, root=tmp_path, ubuntu_version=lambda: "0.3.2.10-1build1")
    assert "reinstall" in copy.library.why


@pytest.mark.parametrize(("version", "release"), [("0.3.2.10-1build1", (0, 3, 2, 10)), ("1:0.4-2", (0, 4)),
                                                   ("0.3.2.10", (0, 3, 2, 10)), ("git", None)])
def test_ubuntu_release(version: str, release: tuple | None) -> None:
    assert vkbasalt.ubuntu_release(version) == release


def test_the_manifest_is_design_9s_and_written_only_when_different(tmp_path) -> None:
    copy = vkbasalt.choose(proton.read(fake_proton(tmp_path)), GE)
    files = Files(tmp_path)
    folder = vkbasalt.install(files, tmp_path / "layers", copy)
    data = json.loads((folder / "refine_vkbasalt.json").read_text())
    layer = data["layer"]
    assert (layer["name"], layer["enable_environment"], layer["disable_environment"]) == \
        ("VK_LAYER_REFINE_vkbasalt", {"REFINE_VKBASALT": "1"}, {"REFINE_VKBASALT_OFF": "1"})
    assert layer["functions"] == {"vkGetInstanceProcAddr": "vkBasalt_GetInstanceProcAddr",
                                  "vkGetDeviceProcAddr": "vkBasalt_GetDeviceProcAddr"}
    stamp = (folder / "refine_vkbasalt.json").stat().st_mtime_ns
    vkbasalt.install(files, tmp_path / "layers", copy)
    assert (folder / "refine_vkbasalt.json").stat().st_mtime_ns == stamp


def test_the_environment_loads_only_refines_layer() -> None:
    env = {"ENABLE_VKBASALT": "1", "VKBASALT_CONFIG_FILE": "/w.conf", "VK_ADD_IMPLICIT_LAYER_PATH": "/mine"}
    replaced = vkbasalt.environment(env, Path("/s/layers/ubuntu"), Path("/s/run/vkBasalt.conf"), Path("/s/run/l"))
    assert env["DISABLE_VKBASALT"] == env["REFINE_VKBASALT"] == "1" and env["ENABLE_VKBASALT"] == "1"
    assert env["VK_ADD_IMPLICIT_LAYER_PATH"] == "/s/layers/ubuntu:/mine"
    assert env["VKBASALT_CONFIG_FILE"] == "/s/run/vkBasalt.conf"
    assert replaced == ["VKBASALT_CONFIG_FILE", "ENABLE_VKBASALT"]


def test_a_launch_with_effects(tmp_path) -> None:
    home = tmp_path / "home"
    write(home / ".config/refine/defaults.toml", {"values": {"sharpen.kind": "cas", "colour.lut": "warm"}})
    write(home / ".local/state/refine/games/548430.toml",
          {"apis": {"d3d12": {}}, "programs": [{"name": "FSD-Win64-Shipping.exe", "bits": [64]}]})
    folder = fake_proton(tmp_path)
    paths = Paths(home=home, checkout=Path("/home/u/refine"))
    launch = prepare(steam_command(folder), env_for(home, ENABLE_VKBASALT="1"), paths, refresh_rate=lambda: None)
    run = home / ".local/state/refine/run/548430"
    layers = home / ".local/state/refine/layers/ge-proton11-16"
    env = launch.env
    assert (env["DISABLE_VKBASALT"], env["REFINE_VKBASALT"], env["VK_ADD_IMPLICIT_LAYER_PATH"]) == \
        ("1", "1", str(layers))
    assert env["VKBASALT_CONFIG_FILE"] == str(run / "vkBasalt.conf")
    conf = (run / "vkBasalt.conf").read_text().splitlines()
    assert "effects = lut:cas" in conf and 'lutFile = "/home/u/refine/assets/luts/warm.cube"' in conf
    assert json.loads((layers / "refine_vkbasalt.json").read_text())["layer"]["library_path"] == \
        f"{folder}/files/$LIB/libvkbasalt.so"
    assert launch.report.vkbasalt["copy"] == "GE-Proton11-16's vkBasalt" and launch.report.vkbasalt["release"] == \
        "0.3.2.10"
    assert "ENABLE_VKBASALT" in launch.report.replaced
    write(home / ".config/refine/defaults.toml", {"values": {}})
    launch = prepare(steam_command(folder), env_for(home, ENABLE_VKBASALT="1"), paths, refresh_rate=lambda: None)
    assert not (run / "vkBasalt.conf").exists() and "DISABLE_VKBASALT" not in launch.env
    assert launch.env["ENABLE_VKBASALT"] == "1"          # the user's own setup is left alone


def test_no_copy_is_looked_for_without_effects(home, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(vkbasalt, "choose", lambda *a, **k: pytest.fail("not needed"))
    prepare(steam_command(fake_proton(tmp_path)), env_for(home), Paths(home=home), refresh_rate=lambda: None)


INTENDED = "/p/files/lib/x86_64-linux-gnu/libvkbasalt.so"


@pytest.mark.parametrize(("loaded", "reason"), [
    ([INTENDED], None),
    (["/usr/lib/x86_64-linux-gnu/vkbasalt/libvkbasalt.so"], "loaded a vkBasalt Refine didn't choose"),
    ([], "didn't load in any of the game's programs"),
])
def test_the_check_after_a_launch(loaded: list[str], reason: str | None) -> None:
    report = Report(game="1", started="now", vkbasalt={"copy": "GE", "libraries": [INTENDED]})
    check_vkbasalt(report, [Program("game.exe", True, {64}, set(loaded)), Program("launcher.exe", True, {64})])
    reasons = [s["reason"] for s in report.skipped]
    if reason is None:
        assert reasons == []
    else:
        assert len(reasons) == 1 and reason in reasons[0]


def test_without_refines_effects_the_users_vkbasalt_isnt_flagged() -> None:
    report = Report(game="1", started="now")
    check_vkbasalt(report, [Program("wow.exe", True, {64}, {"/usr/lib/x86_64-linux-gnu/vkbasalt/libvkbasalt.so"})])
    assert report.skipped == []


def test_end_to_end_the_wrong_copy_turns_the_game_amber(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    write(home / ".config/refine/defaults.toml", {"values": {"sharpen.kind": "cas"}})
    write(home / ".local/state/refine/games/548430.toml", {"launches": 1, "apis": {"d3d11": {"last_seen_launch": 1}}})
    folder = fake_proton(tmp_path)
    monkeypatch.setattr("refine.adapters.proc.Scanner.scan", lambda self: self.programs.update(
        {"game.exe": Program("game.exe", True, {64}, {"/usr/lib/x86_64-linux-gnu/vkbasalt/libvkbasalt.so"})}))
    run_main(monkeypatch, home, [sys.executable, "-c", "pass", str(folder / "proton")])
    report = reports(home)[-1]
    assert report["worst"] == "warn" and "didn't choose" in report["skipped"][-1]["reason"]
    state = tomllib.loads((home / ".local/state/refine/games/548430.toml").read_text())
    assert state["programs"][0]["vkbasalt"] == ["/usr/lib/x86_64-linux-gnu/vkbasalt/libvkbasalt.so"]


@pytest.fixture
def home(tmp_path) -> Path:
    home = tmp_path / "home"
    write(home / ".local/state/refine/games/548430.toml", {"apis": {"d3d11": {}}})
    return home
