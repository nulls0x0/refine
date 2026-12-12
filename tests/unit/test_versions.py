# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
from refine.adapters.display import refresh_from_kscreen
from refine.core import command, versions


def test_proton_and_library_versions() -> None:
    assert versions.proton_release("1796087067 GE-Proton11-16\n") == "GE-Proton11-16"
    ge = versions.build(" a541938e36e05871764eba77c324accfb864d2e1 dxvk (v3.2-11-ga541938e3)\n")
    assert ge == versions.Build("a541938e36e05871764eba77c324accfb864d2e1", "v3.2-11-ga541938e3")
    assert versions.dxvk_release(ge.describe) == (3, 2)
    assert versions.dxvk_release("v3.1.1-240-g9e57fa0b2") == (3, 1, 1)
    assert versions.dxvk_release("v3.2") == (3, 2)
    assert versions.dxvk_release("vkd3d-1.1-5788-g020fc9441") is None
    assert versions.build("garbage") is None


def test_the_release_vkd3d_proton_names_inside_its_library() -> None:
    commit = "020fc9441762f67a4176b702f47bfbf7a1972bb4"
    data = b"\0junk v2.9-1-gdeadbee\0v3.1-102-g020fc9441-GE-Proton(dirty)+\0more"
    assert versions.embedded_release(data, commit) == (3, 1)
    assert versions.embedded_release(data, "0959f0e49d67d28d02f3dcc529435dfbeefb5d1c") is None   # Valve's: none
    assert versions.embedded_release(b"v3.1.2-5-g020fc94417", commit) == (3, 1, 2)


def test_game_id() -> None:
    assert command.game_id({"SteamAppId": "548430", "SteamGameId": "548430"}) == "548430"
    shortcut = (2308241162 << 32) | 0x02000000
    assert command.game_id({"SteamAppId": "0", "SteamGameId": str(shortcut)}) == "2308241162"
    assert command.game_id({"STEAM_COMPAT_APP_ID": "730"}) == "730"
    assert command.game_id({"SteamAppId": "0"}) is None
    assert command.game_id({}) is None


def test_proton_dir_from_steams_command() -> None:
    argv = ["/s/ubuntu12_32/steam-launch-wrapper", "--", "/s/ubuntu12_32/reaper", "SteamLaunch", "AppId=548430",
            "--", "/s/common/SteamLinuxRuntime_4/_v2-entry-point", "--verb=waitforexitandrun", "--",
            "/s/compatibilitytools.d/GE-Proton11-16-x86_64/proton", "waitforexitandrun", "/g/FSD.exe", "-dx12"]
    assert str(command.proton_dir(argv)) == "/s/compatibilitytools.d/GE-Proton11-16-x86_64"
    assert command.proton_dir(["/g/native-game", "proton"]) is None


def test_refresh_rate_from_kscreen_doctor() -> None:
    data = {"outputs": [
        {"name": "HDMI-A-1", "enabled": True, "currentModeId": "17",
         "modes": [{"id": "16", "refreshRate": 60.0}, {"id": "17", "refreshRate": 143.998}]},
        {"name": "DP-1", "enabled": False, "currentModeId": "1", "modes": [{"id": "1", "refreshRate": 240.0}]}]}
    assert refresh_from_kscreen(data) == 143
    assert refresh_from_kscreen({"outputs": []}) is None
