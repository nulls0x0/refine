# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""A fake Steam folder for tests, laid out as Valve's package keeps it."""

from pathlib import Path

from refine.core import binvdf, vdf
from refine.core.binvdf import Int32

ACCOUNT = "123456789"
STEAMID = str(76561197960265728 + int(ACCOUNT))
SECOND = "1234"
BNET = 2308241162            # the Battle.net shortcut's ID (its compatdata folder)


def shortcut(app_id: int, name: str, options: str) -> dict:
    """A shortcuts.vdf entry with the fields and types Steam writes."""
    return {"appid": Int32(app_id - 2**32 if app_id >= 2**31 else app_id), "AppName": name,
            "Exe": f'"/games/{name}.exe"', "StartDir": '"/games"', "icon": "", "ShortcutPath": "",
            "LaunchOptions": options, "IsHidden": Int32(0), "AllowDesktopConfig": Int32(1),
            "AllowOverlay": Int32(1), "OpenVR": Int32(0), "Devkit": Int32(0), "DevkitGameID": "",
            "DevkitOverrideAppID": Int32(0), "LastPlayTime": Int32(1796658759), "FlatpakAppID": "",
            "sortas": "", "tags": {}}


def localconfig(options: dict[str, str]) -> str:
    apps = {app: ({"LastPlayed": "1796687667", "LaunchOptions": opts} if opts else {"LastPlayed": "1"})
            for app, opts in options.items()}
    return vdf.dump({"UserLocalConfigStore": {"Software": {"Valve": {"Steam": {"apps": apps}}},
                                              "WebStorage": {"x": "1"}}})


def build(home: Path, *, drg: str = "", bnet: str = "ENABLE_VKBASALT=1 VKBASALT_CONFIG_FILE=/w.conf %command%",
          second_account: bool = False, extra_library: bool = False) -> Path:
    root = home / ".local/share/Steam"
    (root / "config").mkdir(parents=True)
    users = {STEAMID: {"AccountName": "alex_plays", "PersonaName": "Alex", "MostRecent": "1"}}
    if second_account:
        users[str(76561197960265728 + int(SECOND))] = {"AccountName": "sam_plays", "PersonaName": "Sam"}
    (root / "config/loginusers.vdf").write_text(vdf.dump({"users": users}))
    libraries = {"0": {"path": str(root), "label": ""}}
    if extra_library:
        libraries["1"] = {"path": str(home / "games2"), "label": ""}
    (root / "steamapps").mkdir()
    (root / "steamapps/libraryfolders.vdf").write_text(vdf.dump({"libraryfolders": libraries}))
    manifest(root, "548430", "Deep Rock Galactic", "Deep Rock Galactic")
    manifest(root, "730", "Counter-Strike 2", "Counter-Strike Global Offensive")
    manifest(root, "1493710", "Proton Experimental", "Proton - Experimental", tool=True)
    manifest(root, "228980", "Steamworks Common Redistributables", "Steamworks Shared")
    if extra_library:
        manifest(home / "games2", "632360", "Risk of Rain 2", "Risk of Rain 2")
    accounts = [ACCOUNT] + ([SECOND] if second_account else [])
    for account in accounts:
        config = root / "userdata" / account / "config"
        config.mkdir(parents=True)
        (config / "localconfig.vdf").write_text(localconfig({"548430": drg if account == ACCOUNT else ""}))
        if account == ACCOUNT:
            (config / "shortcuts.vdf").write_bytes(binvdf.dump({"shortcuts": {"0": shortcut(BNET, "Battle Net",
                                                                                           bnet)}}))
    (root / "userdata/0").mkdir()     # Steam keeps an empty one
    return root


def manifest(library: Path, app_id: str, name: str, installdir: str, tool: bool = False) -> None:
    steamapps = library / "steamapps"
    steamapps.mkdir(parents=True, exist_ok=True)
    (steamapps / f"appmanifest_{app_id}.acf").write_text(vdf.dump(
        {"AppState": {"appid": app_id, "name": name, "StateFlags": "4", "installdir": installdir}}))
    folder = steamapps / "common" / installdir
    folder.mkdir(parents=True)
    if tool:
        (folder / "toolmanifest.vdf").write_text('"manifest" { "version" "2" }\n')
