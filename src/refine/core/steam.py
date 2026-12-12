# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Steam's accounts, library and games, from the contents of its files.

Pure: ``refine.adapters.steam`` reads the files and hands their parsed
contents here.

Steam games are installed per machine but their launch options are per
account, in each account's ``localconfig.vdf``. Shortcuts belong to one account,
in its ``shortcuts.vdf``. So the game list is per account: every installed
Steam game, plus that account's shortcuts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from refine.core import vdf
from refine.core.binvdf import Int32

STEAMID64_BASE = 76561197960265728   # an account's 64-bit SteamID minus its 32-bit account ID

APPS = ("UserLocalConfigStore", "Software", "Valve", "Steam", "apps")


@dataclass(frozen=True)
class Account:
    id: str        # the userdata folder: the 32-bit account ID
    name: str      # the persona name, else the account name, else the ID


@dataclass(frozen=True)
class Game:
    account: str           # Account.id
    id: str                # Steam app ID, or the shortcut's ID (its compatdata folder)
    name: str
    kind: str              # "steam" or "shortcut"
    launch_options: str
    index: str = ""        # a shortcut's key in shortcuts.vdf ("0", "1", ...)

    @property
    def key(self) -> tuple[str, str]:
        return (self.account, self.id)


def accounts(loginusers: dict[str, Any] | None, folders: list[str]) -> list[Account]:
    """Every userdata folder that has a localconfig.vdf (``folders``), named from loginusers.vdf."""
    names: dict[str, str] = {}
    users = vdf.get(loginusers or {}, "users") or {}
    for steamid, info in users.items():
        if not (isinstance(info, dict) and steamid.isdigit()):
            continue
        account_id = str(int(steamid) - STEAMID64_BASE)
        names[account_id] = vdf.get(info, "PersonaName") or vdf.get(info, "AccountName") or account_id
    return sorted((Account(folder, names.get(folder, folder)) for folder in folders if folder.isdigit()
                   and folder != "0"), key=lambda a: a.name.casefold())


def library_paths(libraryfolders: dict[str, Any] | None) -> list[str]:
    root = vdf.get(libraryfolders or {}, "libraryfolders") or {}
    out = []
    for entry in root.values():
        if isinstance(entry, dict):
            path = vdf.get(entry, "path")
            if path and path not in out:
                out.append(path)
    return out


@dataclass(frozen=True)
class Installed:
    app_id: str
    name: str
    installdir: str


def manifest(text_root: dict[str, Any]) -> Installed | None:
    state = vdf.get(text_root, "AppState")
    if not isinstance(state, dict):
        return None
    app_id, name = vdf.get(state, "appid"), vdf.get(state, "name")
    if not (isinstance(app_id, str) and app_id.isdigit() and isinstance(name, str)):
        return None
    return Installed(app_id, name, vdf.get(state, "installdir") or "")


def is_tool(app_id: str, has_toolmanifest: bool, tool_ids: list[int]) -> bool:
    return has_toolmanifest or int(app_id) in tool_ids


def launch_options(localconfig: dict[str, Any] | None, app_id: str) -> str:
    apps = localconfig or {}
    for key in APPS:
        apps = vdf.get(apps, key) if isinstance(apps, dict) else None
        if apps is None:
            return ""
    entry = vdf.get(apps, app_id) if isinstance(apps, dict) else None
    value = vdf.get(entry, "LaunchOptions") if isinstance(entry, dict) else None
    return value if isinstance(value, str) else ""


def set_launch_options(localconfig: dict[str, Any], app_id: str, options: str) -> None:
    """Set (or, when empty, take out) a Steam game's launch options in a parsed localconfig.vdf."""
    entry = vdf.ensure(localconfig, (*APPS, app_id))
    existing = next((k for k in entry if k.casefold() == "launchoptions"), None)
    if options:
        entry[existing or "LaunchOptions"] = options
    elif existing is not None:
        del entry[existing]


def field(entry: dict[str, Any], name: str) -> Any:
    """A shortcut's field, whatever the case of its key (Steam has written both)."""
    return next((value for key, value in entry.items() if key.casefold() == name.casefold()), None)


def shortcut_id(entry: dict[str, Any]) -> str | None:
    app_id = field(entry, "appid")
    return str(app_id.unsigned) if isinstance(app_id, Int32) else None


def shortcut_games(account: str, shortcuts: dict[str, Any] | None) -> list[Game]:
    out = []
    for index, entry in ((shortcuts or {}).get("shortcuts") or {}).items():
        if not isinstance(entry, dict):
            continue
        sid = shortcut_id(entry)
        if sid is None:
            continue
        name = field(entry, "AppName") or f"Shortcut {sid}"
        options = field(entry, "LaunchOptions")
        out.append(Game(account, sid, str(name), "shortcut", options if isinstance(options, str) else "", index))
    return out


def set_shortcut_options(shortcuts: dict[str, Any], index: str, sid: str, options: str) -> None:
    entry = shortcuts["shortcuts"][index]
    if shortcut_id(entry) != sid:
        raise KeyError(f"shortcut {index} is no longer {sid}")
    existing = next((k for k in entry if k.casefold() == "launchoptions"), None)
    entry[existing or "LaunchOptions"] = options
