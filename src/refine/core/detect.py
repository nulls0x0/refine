# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Which graphics APIs a launch used, and each program's bitness and vkBasalt. Pure.

Loaded is not used: engines map every D3D DLL to test the system, so the API
comes from the layers' own logs, which record device creation. Mapped files
decide only a program's bitness, which vkBasalt it loaded, and for a native
game whether it uses Vulkan or OpenGL.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

# Programs Wine and Proton run in every prefix: their logs and libraries are not the game's.
HELPERS = frozenset({
    "explorer", "services", "winedevice", "plugplay", "svchost", "lsass", "rpcss", "tabtip", "steam", "xalia",
    "nvngx_update", "conhost", "start", "winemenubuilder", "rundll32", "wineboot", "cmd",
})
# Linux programs between Steam and the game.
INFRASTRUCTURE = frozenset({
    "sh", "dash", "bash", "reaper", "steam-launch-wrapper", "steam-runtime-launch-client", "srt-bwrap", "bwrap",
    "pv-adverb", "pressure-vessel-wrap", "wineserver", "python", "python3", "gameoverlayui", "steam", "steamwebhelper",
    "ldconfig", "ldconfig.real",       # the Steam Linux Runtime refreshes its library cache in the game's environment
})
WINE_LOADERS = frozenset({"wine", "wine64", "wine-preloader", "wine64-preloader"})
DROP_AFTER = 3          # launches without an API before it's dropped

_D3D11_LEVEL = re.compile(r"D3D11InternalCreateDevice: Using feature level D3D_FEATURE_LEVEL_(\d+)_(\d+)")
_DXVK_BUILD = re.compile(r"^info:\s+DXVK: (\S+)", re.MULTILINE)
_VKD3D_BUILD = re.compile(r"vkd3d-proton - build: (\S+)(?: \((.*)\))?\.?$", re.MULTILINE)
_SWAPCHAIN = re.compile(r"dxgi_vk_swap_chain_init: (Creating swapchain[^\n]*)")
_LOG_NAME = re.compile(r"^(.+)_(d3d8|d3d9|d3d11|dxgi)\.log$")


def stem(name: str) -> str:
    """``C:\\Games\\FSD-Win64-Shipping.exe`` or ``FSD-Win64-Shipping`` -> ``fsd-win64-shipping``."""
    base = re.split(r"[\\/]", name.strip())[-1]
    return re.sub(r"\.exe$", "", base, flags=re.IGNORECASE).lower()


def is_helper(name: str) -> bool:
    return stem(name) in HELPERS or "\\windows\\" in name.lower()


@dataclass
class Program:
    name: str
    wine: bool
    bits: set[int] = field(default_factory=set)
    vkbasalt: set[str] = field(default_factory=set)
    vulkan_dll: bool = False        # the Windows Vulkan loader
    libvulkan: bool = False
    gl_vendor: bool = False         # a GL vendor library (libGLX_<vendor>, libEGL_<vendor>)

    def to_toml(self) -> dict[str, Any]:
        out: dict[str, Any] = {"name": self.name, "bits": sorted(self.bits)}
        if self.vkbasalt:
            out["vkbasalt"] = sorted(self.vkbasalt)
        return out


def host_path(path: str) -> str:
    """A path as the host sees it: pressure-vessel shows the host's /usr as /run/host/usr."""
    return path[len("/run/host"):] if path.startswith("/run/host/") else path


def sample(exe: str, cmdline: list[str], mapped: Iterable[str]) -> Program | None:
    """One process as a program of the game, or None when it's Steam's, the runtime's or Wine's own."""
    exe_name = PurePosixPath(exe).name
    wine = exe_name in WINE_LOADERS or "/lib/wine/" in exe
    if wine:
        name = cmdline[0] if cmdline else exe
        if is_helper(name) or "\\compatibilitytools.d\\" in name.lower():
            return None
        name = re.split(r"[\\/]", name)[-1]
    else:
        if re.sub(r"[\d.]+$", "", exe_name) in INFRASTRUCTURE or exe_name in INFRASTRUCTURE:
            return None
        name = exe_name
    program = Program(name, wine)
    for path in mapped:
        base = PurePosixPath(path).name
        if base == "ld-linux.so.2":
            program.bits.add(32)
        elif base == "ld-linux-x86-64.so.2":
            program.bits.add(64)
        elif base == "libvkbasalt.so":
            program.vkbasalt.add(host_path(path))
        elif base.lower() == "vulkan-1.dll":
            program.vulkan_dll = True
        elif base.startswith("libvulkan.so"):
            program.libvulkan = True
        elif re.match(r"lib(GLX|EGL)_[a-z]+\.so", base) and not base.startswith(("libGLX_indirect",)):
            program.gl_vendor = True
    return program


def merge(programs: dict[str, Program], new: Program) -> None:
    known = programs.setdefault(new.name, Program(new.name, new.wine))
    known.bits |= new.bits
    known.vkbasalt |= new.vkbasalt
    known.vulkan_dll |= new.vulkan_dll
    known.libvulkan |= new.libvulkan
    known.gl_vendor |= new.gl_vendor


@dataclass
class Detection:
    apis: dict[str, str] = field(default_factory=dict)    # api -> evidence
    programs: list[Program] = field(default_factory=list)
    dxvk_build: str = ""
    vkd3d_build: str = ""
    notes: list[str] = field(default_factory=list)


def from_logs(dxvk_logs: dict[str, str], vkd3d_log: str | None, detection: Detection) -> None:
    """Add the APIs the layers' logs show. ``dxvk_logs``: file name -> text."""
    by_program: dict[str, dict[str, str]] = {}
    for name, text in dxvk_logs.items():
        match = _LOG_NAME.match(name)
        if not match or is_helper(match.group(1)):
            continue
        by_program.setdefault(match.group(1), {})[match.group(2)] = text
        build = _DXVK_BUILD.search(text)
        if build and not detection.dxvk_build:
            detection.dxvk_build = build.group(1)
    for program, logs in sorted(by_program.items()):
        level = _D3D11_LEVEL.search(logs.get("d3d11", ""))
        if level:
            api = "d3d10" if level.group(1) == "10" else "d3d11"
            detection.apis.setdefault(api, f"{program}_d3d11.log: feature level {level.group(1)}_{level.group(2)}")
        if "d3d8" in logs:
            detection.apis.setdefault("d3d8", f"{program}_d3d8.log written (device line to confirm)")
        elif "d3d9" in logs:
            detection.apis.setdefault("d3d9", f"{program}_d3d9.log written (device line to confirm)")
    if vkd3d_log:
        build = _VKD3D_BUILD.search(vkd3d_log)
        if build:
            detection.vkd3d_build = build.group(2) or build.group(1)
        swapchain = _SWAPCHAIN.search(vkd3d_log)
        if swapchain:
            detection.apis.setdefault("d3d12", f"vkd3d.log: {swapchain.group(1).strip()}")


def finish(detection: Detection, programs: dict[str, Program], proton: bool, any_dxvk_log: bool) -> Detection:
    """Add what the programs show, once the logs are read. A Proton game's programs are its Windows
    ones: native processes in its environment are the runtime's (ldconfig, say), whose bitness
    would only mislead the 32-bit vkBasalt check."""
    kept = [p for p in programs.values() if p.wine or not proton]
    detection.programs = sorted(kept, key=lambda p: p.name.lower())
    if proton:
        if not detection.apis:
            users = [p.name for p in detection.programs if p.wine and p.vulkan_dll]
            if users:
                detection.apis["vulkan"] = f"{users[0]} loaded the Windows Vulkan loader"
        if not any_dxvk_log and detection.programs:
            detection.notes.append("No DXVK log was written, so the game ran on WineD3D "
                                   "(PROTON_USE_WINED3D=1?): DXVK settings don't reach it.")
    else:
        native = [p for p in detection.programs if not p.wine]
        vulkan = [p.name for p in native if p.libvulkan]
        gl = [p.name for p in native if p.gl_vendor and not p.libvulkan]
        if vulkan:
            detection.apis["vulkan"] = f"{vulkan[0]} loaded libvulkan (native; to confirm)"
        elif gl:
            detection.apis["opengl"] = f"{gl[0]} loaded a GL vendor library (native; to confirm)"
    return detection


def update_record(state: dict[str, Any], detection: Detection) -> tuple[dict[str, Any], list[str]]:
    """The game's state after this launch: APIs seen, dropped after ``DROP_AFTER`` launches unseen.
    Returns the new state and the APIs dropped. A launch that showed nothing isn't counted, so a
    game that fails to start doesn't lose its record."""
    if not detection.apis and not detection.programs:
        return state, []
    state = dict(state)
    launch = int(state.get("launches", 0)) + 1
    state["launches"] = launch
    apis = {k: dict(v) for k, v in state.get("apis", {}).items() if isinstance(v, dict)}
    for api, evidence in detection.apis.items():
        apis[api] = {"last_seen_launch": launch, "evidence": evidence}
    dropped = [api for api, v in apis.items() if launch - int(v.get("last_seen_launch", 0)) >= DROP_AFTER]
    for api in dropped:
        del apis[api]
    state["apis"] = apis
    if detection.programs:
        state["programs"] = [p.to_toml() for p in detection.programs]
    return state, sorted(dropped)
