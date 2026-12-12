# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
from pathlib import Path

import pytest

from refine.core import detect

LOGS = Path(__file__).parent.parent / "data/logs"
GE = "/home/user/.local/share/Steam/compatibilitytools.d/GE-Proton11-16-x86_64"
WINE64 = f"{GE}/files/lib/wine/i386-unix/wine64-preloader"
LD64 = "/run/host/usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2"
GE_VKBASALT = f"{GE}/files/lib/x86_64-linux-gnu/libvkbasalt.so"


def logs(run: str) -> tuple[dict[str, str], str | None]:
    folder = LOGS / run
    dxvk = {p.name: p.read_text() for p in (folder / "dxvk").glob("*.log")}
    vkd3d = folder / "vkd3d.log"
    return dxvk, vkd3d.read_text() if vkd3d.exists() else None


def test_deep_rock_galactic_in_d3d11() -> None:
    found = detect.Detection()
    detect.from_logs(*logs("drg-d3d11"), found)
    assert found.apis == {"d3d11": "FSD-Win64-Shipping_d3d11.log: feature level 11_0"}
    assert found.dxvk_build == "v3.2-11-ga541938e36e0587-GE-Proton(dirty)"
    assert found.vkd3d_build == ""


def test_deep_rock_galactic_in_d3d12() -> None:
    found = detect.Detection()
    detect.from_logs(*logs("drg-d3d12"), found)
    assert list(found.apis) == ["d3d12"]          # DXVK's DXGI was active too, but made no D3D11 device
    assert found.apis["d3d12"].startswith("vkd3d.log: Creating swapchain (2560 x 1440)")
    assert found.vkd3d_build == "v3.1-102-g020fc9441-GE-Proton(dirty)+"


def test_feature_level_10_is_d3d10_and_helpers_dont_count() -> None:
    found = detect.Detection()
    level10 = "info:  D3D11InternalCreateDevice: Using feature level D3D_FEATURE_LEVEL_10_1\n"
    detect.from_logs({"old_d3d11.log": level10, "xalia_d3d11.log": level10.replace("10_1", "11_0"),
                      "explorer_d3d9.log": "x"}, None, found)
    assert found.apis == {"d3d10": "old_d3d11.log: feature level 10_1"}


def test_d3d9_and_d3d8() -> None:
    found = detect.Detection()
    detect.from_logs({"a_d3d9.log": "info:  Game: a.exe\n", "b_d3d9.log": "x", "b_d3d8.log": "x"}, None, found)
    assert set(found.apis) == {"d3d9", "d3d8"}
    found = detect.Detection()
    detect.from_logs({"b_d3d9.log": "x", "b_d3d8.log": "x"}, None, found)
    assert set(found.apis) == {"d3d8"}


def test_a_d3d12_device_without_a_swapchain_isnt_counted() -> None:
    found = detect.Detection()
    detect.from_logs({}, "018c:info:d3d12_device_caps_init_shader_model: Enabling support for SM 6.6.\n", found)
    assert found.apis == {}


# The processes of the D3D11 probe run, as /proc showed them (paths scrubbed).
PROCESSES = [
    ("/usr/bin/steam-runtime-launch-client", ["steam-runtime-launch-client", "--alongside-steam"], [LD64]),
    ("/usr/bin/dash", ["/bin/sh", "-c", "refine-run ..."], ["/usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2"]),
    ("/home/user/.local/share/Steam/steamrt64/reaper", ["reaper", "SteamLaunch"],
     ["/usr/lib/i386-linux-gnu/ld-linux.so.2"]),
    ("/usr/bin/python3.13", ["python3", f"{GE}/proton", "waitforexitandrun"],
     [LD64, "/usr/lib/x86_64-linux-gnu/libvulkan.so.1", "/usr/lib/x86_64-linux-gnu/libGLX_nvidia.so.0"]),
    (f"{GE}/files/bin/wineserver", [f"{GE}/files/bin/wineserver"], [LD64]),
    (f"{GE}/files/lib/wine/x86_64-unix/wine-preloader", ["c:\\windows\\system32\\steam.exe", "/x/FSD.exe"], [LD64]),
    (WINE64, ["C:\\windows\\system32\\explorer.exe", "/desktop"], [LD64, GE_VKBASALT]),
    (WINE64, ["\\\\?\\S:\\compatibilitytools.d\\GE-Proton11-16-x86_64\\files\\share\\wine/../xalia/xalia.exe"],
     [LD64, GE_VKBASALT]),
    (WINE64, ["S:\\steamapps\\common\\Deep Rock Galactic\\FSD.exe", "-nohmd", "-dx11"], [LD64]),
    (WINE64, ["S:\\steamapps\\common\\Deep Rock Galactic\\FSD\\Binaries\\Win64\\FSD-Win64-Shipping.exe", "FSD"],
     [LD64, GE_VKBASALT, "/usr/lib/x86_64-linux-gnu/libvulkan.so.1"]),
]


def programs() -> dict[str, detect.Program]:
    out: dict[str, detect.Program] = {}
    for exe, cmdline, mapped in PROCESSES:
        program = detect.sample(exe, cmdline, mapped)
        if program is not None:
            detect.merge(out, program)
    return out


def test_only_the_games_own_programs_are_kept() -> None:
    found = programs()
    assert sorted(found) == ["FSD-Win64-Shipping.exe", "FSD.exe"]
    shipping = found["FSD-Win64-Shipping.exe"]
    assert shipping.bits == {64} and shipping.wine
    assert shipping.vkbasalt == {GE_VKBASALT}
    assert detect.sample("/x/ubuntu/game", ["game"], ["/run/host/usr/lib/x86_64-linux-gnu/libvkbasalt.so"]) \
        .vkbasalt == {"/usr/lib/x86_64-linux-gnu/libvkbasalt.so"}


def test_a_proton_game_never_counts_as_native() -> None:
    found = detect.finish(detect.Detection(), programs(), proton=True, any_dxvk_log=True)
    assert found.apis == {} and found.notes == []      # Proton's own python maps libvulkan: ignored


def test_a_proton_games_programs_are_its_windows_ones() -> None:
    """Seen in Deep Rock Galactic's second launch: the runtime's ldconfig ran in the game's environment."""
    progs = programs()
    detect.merge(progs, detect.Program("helper", False, {32}))
    found = detect.finish(detect.Detection(), progs, proton=True, any_dxvk_log=True)
    assert [p.name for p in found.programs] == ["FSD-Win64-Shipping.exe", "FSD.exe"]
    assert detect.sample("/usr/sbin/ldconfig", ["/sbin/ldconfig", "-C", "/tmp/x"], []) is None
    native = detect.finish(detect.Detection(), {"thing": detect.Program("thing", False, {64})}, proton=False,
                           any_dxvk_log=False)
    assert [p.name for p in native.programs] == ["thing"]


def test_windows_vulkan_and_winedsd() -> None:
    progs = {"game.exe": detect.Program("game.exe", True, {64}, vulkan_dll=True)}
    found = detect.finish(detect.Detection(), progs, proton=True, any_dxvk_log=False)
    assert found.apis == {"vulkan": "game.exe loaded the Windows Vulkan loader"}
    assert "WineD3D" in found.notes[0]


@pytest.mark.parametrize(("mapped", "api"), [
    (["/usr/lib/x86_64-linux-gnu/libvulkan.so.1", "/usr/lib/x86_64-linux-gnu/libGLX_nvidia.so.0"], "vulkan"),
    (["/usr/lib/x86_64-linux-gnu/libGLX_mesa.so.0"], "opengl"),
    (["/usr/lib/x86_64-linux-gnu/libGLX_indirect.so.0"], None),
])
def test_native_games(mapped: list[str], api: str | None) -> None:
    progs: dict[str, detect.Program] = {}
    detect.merge(progs, detect.sample("/games/thing/thing.x86_64", ["./thing.x86_64"], mapped))
    found = detect.finish(detect.Detection(), progs, proton=False, any_dxvk_log=False)
    assert list(found.apis) == ([api] if api else [])


def test_apis_unseen_for_three_launches_are_dropped() -> None:
    state: dict = {}
    both = detect.Detection(apis={"d3d11": "a", "d3d12": "b"})
    only12 = detect.Detection(apis={"d3d12": "b"})
    state, dropped = detect.update_record(state, both)
    assert set(state["apis"]) == {"d3d11", "d3d12"} and state["launches"] == 1
    for launch in (2, 3):
        state, dropped = detect.update_record(state, only12)
        assert "d3d11" in state["apis"] and dropped == [], launch
    state, dropped = detect.update_record(state, only12)
    assert set(state["apis"]) == {"d3d12"} and dropped == ["d3d11"]


def test_a_launch_that_showed_nothing_isnt_counted() -> None:
    state, _ = detect.update_record({}, detect.Detection(apis={"d3d11": "a"}))
    after, dropped = detect.update_record(state, detect.Detection())
    assert after == state and dropped == []


def test_programs_are_kept_in_the_record() -> None:
    found = detect.finish(detect.Detection(apis={"d3d11": "a"}), programs(), proton=True, any_dxvk_log=True)
    state, _ = detect.update_record({}, found)
    assert state["programs"][0] == {"name": "FSD-Win64-Shipping.exe", "bits": [64], "vkbasalt": [GE_VKBASALT]}
