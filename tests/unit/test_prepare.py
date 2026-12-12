# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""The launcher end to end: a fake Proton tree, Refine's files, and a child that records what it got."""

import json
import sys
import time
import tomllib
from pathlib import Path

import pytest
import tomli_w

from refine.core.paths import Paths
from refine.launch import main as launcher
from refine.launch.prepare import prepare

GE_DXVK = " a541938e36e05871764eba77c324accfb864d2e1 dxvk (v3.2-11-ga541938e3)\n"
GE_VKD3D = " 020fc9441762f67a4176b702f47bfbf7a1972bb4 vkd3d-proton (vkd3d-1.1-5788-g020fc9441)\n"
VALVE_VKD3D = " 0959f0e49d67d28d02f3dcc529435dfbeefb5d1c vkd3d-proton (vkd3d-1.1-5798-g0959f0e49)\n"
RECORD = "import json, os, sys; json.dump(dict(os.environ), open(sys.argv[1], 'w')); sys.exit(int(sys.argv[2]))"


def fake_proton(root: Path, name: str = "GE-Proton11-16", vkd3d: str = GE_VKD3D, embedded: bool = True,
                drop: tuple[str, ...] = (), vkbasalt: bool = True) -> Path:
    folder = root / name
    wine = folder / "files/lib/wine"
    (wine / "dxvk").mkdir(parents=True)
    (wine / "vkd3d-proton/x86_64-windows").mkdir(parents=True)
    (folder / "version").write_text(f"1796087067 {name}\n")
    (folder / "proton").write_text("#!/bin/sh\n")
    (wine / "dxvk/version").write_text(GE_DXVK)
    (wine / "vkd3d-proton/version").write_text(vkd3d)
    names = [n for n in (Path(__file__).parent.parent / "data/proton/ge-proton11-16.txt").read_text().splitlines()
             if n and not n.startswith("#") and n not in set(drop)]
    strings = b"\0".join(n.encode() for n in names) + b"\0"
    (wine / "dxvk/x86_64-windows").mkdir(parents=True)
    (wine / "dxvk/x86_64-windows/dxgi.dll").write_bytes(b"MZ\0" + strings)
    blob = b"\0" * 64 + (b"v3.1-102-g020fc9441-GE-Proton(dirty)+\0" if embedded else b"build: %015llx\0")
    (wine / "vkd3d-proton/x86_64-windows/d3d12core.dll").write_bytes(blob + strings)
    if vkbasalt:
        for arch in ("x86_64-linux-gnu", "i386-linux-gnu"):
            (folder / "files/lib" / arch).mkdir(parents=True)
            (folder / "files/lib" / arch / "libvkbasalt.so").write_bytes(b"\x7fELF")
    return folder


def write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(tomli_w.dumps({"schema": 1, **data}))


@pytest.fixture
def home(tmp_path) -> Path:
    home = tmp_path / "home"
    write(home / ".config/refine/defaults.toml", {"values": {"texture.anisotropy": 16, "pacing.cap": 141}})
    write(home / ".config/refine/games/548430.toml", {"values": {"pacing.vsync": "off"}})
    write(home / ".local/state/refine/games/548430.toml", {"apis": {"d3d11": {}, "d3d12": {}}})
    return home


def steam_command(proton: Path) -> list[str]:
    return ["/s/steam-launch-wrapper", "--", str(proton / "proton"), "waitforexitandrun", "/g/FSD.exe"]


def env_for(home: Path, **extra: str) -> dict[str, str]:
    return {"HOME": str(home), "SteamAppId": "548430", "SteamGameId": "548430", "PATH": "/usr/bin"} | extra


def test_the_game_gets_each_layers_settings(home, tmp_path) -> None:
    proton = fake_proton(tmp_path)
    launch = prepare(steam_command(proton), env_for(home, DXVK_CONFIG="dxgi.maxFrameRate = 30", KEEP="me"),
                     Paths(home=home), refresh_rate=lambda: None)
    conf = home / ".local/state/refine/run/548430/dxvk.conf"
    assert launch.env["DXVK_CONFIG_FILE"] == str(conf) and "DXVK_CONFIG" not in launch.env
    assert conf.read_text().splitlines()[1:] == ["d3d11.samplerAnisotropy = 16", "dxgi.maxFrameRate = 141",
                                                 "dxgi.syncInterval = 0"]
    assert (launch.env["VKD3D_FRAME_RATE"], launch.env["VKD3D_SWAPCHAIN_PRESENT_MODE"]) == ("141", "IMMEDIATE")
    assert launch.env["KEEP"] == "me"
    report = launch.report
    assert report.replaced == ["DXVK_CONFIG"]
    assert report.proton == "GE-Proton11-16" and report.apis == ["d3d11", "d3d12"]
    assert report.libraries["dxvk"] == {"build": "v3.2-11-ga541938e3", "commit": GE_DXVK.split()[0],
                                        "release": "3.2"}
    assert report.libraries["vkd3d"]["release"] == "3.1"
    assert report.outcome == "applied"
    cache = tomllib.loads((home / ".local/state/refine/vkd3d-releases.toml").read_text())
    assert cache["build"][GE_VKD3D.split()[0]] == {"release": "3.1", "source": "named in d3d12core.dll"}


def test_valves_build_waits_for_its_vkd3d_release(home, tmp_path) -> None:
    proton = fake_proton(tmp_path, "Proton - Experimental", VALVE_VKD3D, embedded=False)
    launch = prepare(steam_command(proton), env_for(home), Paths(home=home), refresh_rate=lambda: None)
    assert "VKD3D_FRAME_RATE" not in launch.env and "DXVK_CONFIG_FILE" in launch.env
    assert launch.report.outcome == "skipped"
    assert "waiting to find vkd3d-proton's release for build 0959f0e49" in launch.report.libraries["vkd3d"]["note"]


def test_an_unidentified_game_starts_unchanged(home, tmp_path) -> None:
    launch = prepare(["/g/game"], {"HOME": str(home)}, Paths(home=home))
    assert launch.env == {"HOME": str(home)} and launch.report is None


def test_the_display_rate_is_read_only_when_wanted(home, tmp_path) -> None:
    proton = fake_proton(tmp_path)
    calls = []
    prepare(steam_command(proton), env_for(home), Paths(home=home), refresh_rate=lambda: calls.append(1) or 60)
    assert calls == []
    write(home / ".config/refine/games/548430.toml", {"values": {"pacing.cap": "display"}})
    launch = prepare(steam_command(proton), env_for(home), Paths(home=home), refresh_rate=lambda: 143)
    assert launch.env["VKD3D_FRAME_RATE"] == "143"
    launch = prepare(steam_command(proton), env_for(home, XDG_CURRENT_DESKTOP="gamescope"), Paths(home=home),
                     refresh_rate=lambda: calls.append(1) or 60)
    assert calls == [] and "VKD3D_FRAME_RATE" not in launch.env and launch.report.session == "big-picture"


def test_the_last_launchs_files_are_cleared(home, tmp_path) -> None:
    proton = fake_proton(tmp_path)
    prepare(steam_command(proton), env_for(home), Paths(home=home), refresh_rate=lambda: None)
    write(home / ".config/refine/defaults.toml", {"values": {}})
    write(home / ".config/refine/games/548430.toml", {})
    launch = prepare(steam_command(proton), env_for(home), Paths(home=home), refresh_rate=lambda: None)
    assert not (home / ".local/state/refine/run/548430/dxvk.conf").exists()
    assert "DXVK_CONFIG_FILE" not in launch.env


def test_preparing_takes_well_under_a_second(home, tmp_path) -> None:
    proton = fake_proton(tmp_path)
    prepare(steam_command(proton), env_for(home), Paths(home=home), refresh_rate=lambda: None)   # warm caches
    start = time.perf_counter()
    prepare(steam_command(proton), env_for(home), Paths(home=home), refresh_rate=lambda: None)
    assert time.perf_counter() - start < 0.2


def run_main(monkeypatch, home: Path, argv: list[str], **extra: str) -> int:
    for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CURRENT_DESKTOP", "GAMESCOPE_WAYLAND_DISPLAY",
                 "DXVK_CONFIG", "DXVK_CONFIG_FILE"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env_for(home, **extra).items():
        monkeypatch.setenv(name, value)
    return launcher.main(argv)


def reports(home: Path) -> list[dict]:
    folder = home / ".local/state/refine/reports/548430"
    return [tomllib.loads(p.read_text()) for p in sorted(folder.glob("*.toml"))]


def test_main_starts_the_game_and_writes_the_report(monkeypatch, home, tmp_path) -> None:
    out = tmp_path / "env.json"
    proton = fake_proton(tmp_path)        # the child ignores the extra argument; it marks a Proton game
    status = run_main(monkeypatch, home, [sys.executable, "-c", RECORD, str(out), "3", str(proton / "proton")])
    assert status == 3
    assert "DXVK_CONFIG_FILE" in json.loads(out.read_text())
    [report] = reports(home)
    assert report["exit_status"] == 3 and report["outcome"] == "applied" and report["worst"] == "info"
    assert report["applied"][0]["written"] == {"d3d11.samplerAnisotropy": "16"}


def test_a_failure_while_preparing_starts_the_game_unchanged_and_says_so(monkeypatch, home, tmp_path) -> None:
    def broken(*_args: object) -> None:
        raise RuntimeError("rules.toml is broken")

    monkeypatch.setattr("refine.launch.prepare.prepare", broken)
    out = tmp_path / "env.json"
    assert run_main(monkeypatch, home, [sys.executable, "-c", RECORD, str(out), "0"], DXVK_CONFIG="x = 1") == 0
    env = json.loads(out.read_text())
    assert env["DXVK_CONFIG"] == "x = 1" and "DXVK_CONFIG_FILE" not in env
    [report] = reports(home)
    assert report["outcome"] == "without-refine" and report["error"] == "RuntimeError: rules.toml is broken"
    assert "rules.toml is broken" in (home / ".local/state/refine/launcher-errors.log").read_text()


def test_only_the_last_ten_reports_are_kept(monkeypatch, home, tmp_path) -> None:
    for _ in range(12):
        run_main(monkeypatch, home, [sys.executable, "-c", "pass"])
    assert len(reports(home)) == 10


LOGS = Path(__file__).parent.parent / "data/logs"
# A stand-in game: writes a recorded run's logs where Refine pointed the layers.
PLAY = ("import os, shutil, sys; src = sys.argv[1]; "
        "[shutil.copy(os.path.join(src, 'dxvk', f), os.environ['DXVK_LOG_PATH']) "
        "for f in os.listdir(os.path.join(src, 'dxvk'))]; "
        "os.path.exists(os.path.join(src, 'vkd3d.log')) and shutil.copy(os.path.join(src, 'vkd3d.log'), "
        "os.environ['VKD3D_LOG_FILE'])")


def test_the_layers_logs_are_turned_on_for_a_proton_game(home, tmp_path) -> None:
    proton = fake_proton(tmp_path)
    launch = prepare(steam_command(proton), env_for(home, DXVK_LOG_LEVEL="none"), Paths(home=home),
                     refresh_rate=lambda: None)
    run = home / ".local/state/refine/run/548430"
    assert {k: launch.env[k] for k in ("DXVK_LOG_LEVEL", "DXVK_LOG_PATH", "VKD3D_DEBUG", "VKD3D_LOG_FILE")} == {
        "DXVK_LOG_LEVEL": "info", "DXVK_LOG_PATH": str(run / "dxvk"), "VKD3D_DEBUG": "info",
        "VKD3D_LOG_FILE": str(run / "vkd3d.log")}
    assert (run / "dxvk").is_dir() and "DXVK_LOG_LEVEL" in launch.report.replaced
    native = prepare(["/g/native"], env_for(home), Paths(home=home), refresh_rate=lambda: None)
    assert "DXVK_LOG_PATH" not in native.env


def test_first_launch_detects_and_the_next_applies(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    write(home / ".config/refine/defaults.toml", {"values": {"texture.anisotropy": 16, "pacing.cap": 141}})
    proton = fake_proton(tmp_path)
    argv = [sys.executable, "-c", PLAY, str(LOGS / "drg-d3d12"), str(proton / "proton")]
    assert run_main(monkeypatch, home, argv) == 0
    [first] = reports(home)
    assert first["outcome"] == "detected" and list(first["detected"]) == ["d3d12"]
    assert first["vkd3d_used"] == "v3.1-102-g020fc9441-GE-Proton(dirty)+"
    assert first["dxvk_used"] == "v3.2-11-ga541938e36e0587-GE-Proton(dirty)"
    state = tomllib.loads((home / ".local/state/refine/games/548430.toml").read_text())
    assert state["launches"] == 1 and list(state["apis"]) == ["d3d12"]

    out = tmp_path / "env.json"
    run_main(monkeypatch, home, [sys.executable, "-c", RECORD, str(out), "0", str(proton / "proton")])
    env = json.loads(out.read_text())
    assert env["VKD3D_FRAME_RATE"] == "141" and "DXVK_CONFIG_FILE" not in env    # D3D12 only: no DXVK file
    second = reports(home)[-1]
    assert second["apis"] == ["d3d12"] and second["outcome"] == "applied"
    assert any(s["setting"] == "texture.anisotropy" and s["severity"] == "info" for s in second["skipped"])


def test_a_switch_of_api_is_noticed(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    write(home / ".local/state/refine/games/548430.toml", {"launches": 1, "apis": {"d3d12": {"last_seen_launch": 1}}})
    proton = fake_proton(tmp_path)
    run_main(monkeypatch, home, [sys.executable, "-c", PLAY, str(LOGS / "drg-d3d11"), str(proton / "proton")])
    report = reports(home)[-1]
    assert list(report["detected"]) == ["d3d11"]
    assert "Direct3D 11 seen for the first time: its settings apply from the next launch." in report["notes"]
    state = tomllib.loads((home / ".local/state/refine/games/548430.toml").read_text())
    assert set(state["apis"]) == {"d3d11", "d3d12"} and state["launches"] == 2


def test_valves_build_is_looked_up_during_the_game_and_applies_next_time(monkeypatch, home, tmp_path) -> None:
    from tests.unit.test_versions_lookup import GitHub

    gh = GitHub()
    monkeypatch.setattr("refine.adapters.github.fetch", gh)
    proton = fake_proton(tmp_path, "Proton - Experimental", VALVE_VKD3D, embedded=False)
    out = tmp_path / "env.json"
    argv = [sys.executable, "-c", RECORD, str(out), "0", str(proton / "proton")]
    run_main(monkeypatch, home, argv)
    assert "VKD3D_FRAME_RATE" not in json.loads(out.read_text())
    first = reports(home)[-1]
    assert any("release was looked up: 3.1 (112 commits after v3.1)" in n for n in first["notes"])
    assert len(gh.urls) == 3
    run_main(monkeypatch, home, argv)
    assert json.loads(out.read_text())["VKD3D_FRAME_RATE"] == "141"
    assert len(gh.urls) == 3                       # answered once, kept
    assert reports(home)[-1]["libraries"]["vkd3d"]["release"] == "3.1"


def test_offline_the_game_still_starts_and_the_lookup_waits_an_hour(monkeypatch, home, tmp_path) -> None:
    from tests.unit.test_versions_lookup import GitHub

    gh = GitHub(raises=OSError("network is unreachable"))
    monkeypatch.setattr("refine.adapters.github.fetch", gh)
    proton = fake_proton(tmp_path, "Proton - Experimental", VALVE_VKD3D, embedded=False)
    argv = [sys.executable, "-c", "pass", str(proton / "proton")]
    assert run_main(monkeypatch, home, argv) == 0
    assert any("tried again in an hour" in n for n in reports(home)[-1]["notes"])
    run_main(monkeypatch, home, argv)
    assert len(gh.urls) == 1


def test_an_option_gone_from_the_build_is_skipped_at_launch(home, tmp_path) -> None:
    proton = fake_proton(tmp_path, drop=("dxgi.syncInterval",))
    write(home / ".config/refine/games/548430.toml", {"values": {"pacing.vsync": "off"}})
    launch = prepare(steam_command(proton), env_for(home), Paths(home=home), refresh_rate=lambda: None)
    conf = (home / ".local/state/refine/run/548430/dxvk.conf").read_text()
    assert "dxgi.syncInterval" not in conf and launch.env["VKD3D_SWAPCHAIN_PRESENT_MODE"] == "IMMEDIATE"
    assert any(s["reason"] == "dxgi.syncInterval isn't in this DXVK build any more" for s in launch.report.skipped)


def test_allowances(tmp_path) -> None:
    from refine.adapters import settings
    from refine.adapters.files import Files
    from refine.adapters.store import Store
    from refine.core.rules import load

    home = tmp_path / "home"
    paths, store = Paths(home=home), Store(Files(home))
    write(paths.games_config / "548430.toml", {"values": {"pacing.cap": 60}})
    settings.set_allowed(store, paths, "548430", "dxvk", True)
    assert settings.load(store, paths, load(), "548430").allowed == {"dxvk"}
    settings.set_allowed(store, paths, "548430", "dxvk", False)
    data = tomllib.loads((paths.games_config / "548430.toml").read_text())
    assert "allow" not in data and data["values"] == {"pacing.cap": 60}
