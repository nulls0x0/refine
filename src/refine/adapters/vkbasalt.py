# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Which vkBasalt a game gets, and Refine's layer manifest for it.

GE-Proton games get GE-Proton's own copy; Valve's Proton and native Vulkan games
get Ubuntu's ``vkbasalt`` package. Refine never sets ``ENABLE_VKBASALT``: it sets
``DISABLE_VKBASALT=1`` (switching off both stock manifests) and adds its own
manifest, named ``VK_LAYER_REFINE_vkbasalt`` and enabled by ``REFINE_VKBASALT=1``,
through ``VK_ADD_IMPLICIT_LAYER_PATH``.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from refine.adapters.files import Files
from refine.adapters.proton import ProtonInfo
from refine.core import ranges
from refine.core.plan import BAD, WARN, Library

MANIFEST = "refine_vkbasalt.json"
LAYER_NAME = "VK_LAYER_REFINE_vkbasalt"
UBUNTU_LIB = "/usr/lib/{arch}/vkbasalt/libvkbasalt.so"
GE_LIB = "files/lib/{arch}/libvkbasalt.so"


@dataclass(frozen=True)
class Copy:
    name: str                    # the layer folder: "ubuntu" or "ge-proton11-16"
    title: str                   # "GE-Proton11-16's vkBasalt", "Ubuntu's vkbasalt"
    library_path: str            # for the manifest, with $LIB
    libraries: tuple[str, ...]   # its 64- and 32-bit libraries, resolved, as /proc/<pid>/maps shows them
    has32: bool
    library: Library             # for the plan: its release, or why there's none


def ubuntu_release(version: str) -> ranges.Release | None:
    """``0.3.2.10-1build1`` (dpkg's version) -> (0, 3, 2, 10)."""
    upstream = version.split(":", 1)[-1].rsplit("-", 1)[0]
    match = re.match(r"\d+(?:\.\d+)*", upstream)
    return ranges.release(match.group(0)) if match else None


def dpkg_version(package: str = "vkbasalt") -> str | None:
    try:
        result = subprocess.run(["dpkg-query", "-W", "-f=${Status}\t${Version}", package], capture_output=True,
                                text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    status, _, version = result.stdout.partition("\t")
    return version if result.returncode == 0 and status == "install ok installed" else None


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9.]+", "-", name.lower()).strip("-") or "proton"


def choose(info: ProtonInfo | None, ge_releases: dict[str, str], *, root: Path = Path("/"),
           ubuntu_version: Callable[[], str | None] = dpkg_version) -> Copy:
    """The copy for this game: GE-Proton's when its Proton has one, else Ubuntu's."""
    if info is not None:
        ge64 = info.folder / GE_LIB.format(arch="x86_64-linux-gnu")
        if ge64.is_file():
            ge32 = info.folder / GE_LIB.format(arch="i386-linux-gnu")
            name = info.release or info.folder.name
            known = ge_releases.get(name)
            library = Library(ranges.release(known)) if known else Library(
                None, f"{name}'s vkBasalt hasn't been checked by Refine; allow it for this game to apply anyway",
                BAD, outside=True)
            return Copy(slug(name), f"{name}'s vkBasalt", f"{info.folder}/files/$LIB/libvkbasalt.so",
                        tuple(os.path.realpath(p) for p in (ge64, ge32) if p.is_file()), ge32.is_file(), library)
    lib64 = UBUNTU_LIB.format(arch="x86_64-linux-gnu")
    lib32 = UBUNTU_LIB.format(arch="i386-linux-gnu")
    version = ubuntu_version()
    present = (root / lib64.lstrip("/")).is_file()
    has32 = (root / lib32.lstrip("/")).is_file()
    if version is None or not present:
        why = "vkBasalt isn't installed: run sudo apt install vkbasalt" if version is None else \
            f"Ubuntu's vkbasalt is installed but {lib64} is missing: run sudo apt install --reinstall vkbasalt"
        return Copy("ubuntu", "Ubuntu's vkbasalt", "", (), False, Library(None, why, WARN))
    release = ubuntu_release(version)
    library = Library(release) if release else Library(None, f"Ubuntu's vkbasalt version {version!r} isn't one "
                                                             "Refine can read", WARN)
    return Copy("ubuntu", f"Ubuntu's vkbasalt {version}", "/usr/$LIB/vkbasalt/libvkbasalt.so",
                tuple(p for p in (lib64, lib32) if (root / p.lstrip("/")).is_file()), has32, library)


def manifest(copy: Copy) -> dict[str, Any]:
    return {"file_format_version": "1.2.1", "layer": {
        "name": LAYER_NAME, "type": "GLOBAL", "library_path": copy.library_path, "api_version": "1.3.223",
        "implementation_version": "1", "description": f"vkBasalt, chosen by Refine ({copy.title})",
        "functions": {"vkGetInstanceProcAddr": "vkBasalt_GetInstanceProcAddr",
                      "vkGetDeviceProcAddr": "vkBasalt_GetDeviceProcAddr"},
        "enable_environment": {"REFINE_VKBASALT": "1"},
        "disable_environment": {"REFINE_VKBASALT_OFF": "1"}}}


def install(files: Files, layers: Path, copy: Copy) -> Path:
    """Write the copy's manifest under ``layers/<copy>/`` when missing or different. Returns its folder."""
    folder = layers / copy.name
    text = json.dumps(manifest(copy), indent=2) + "\n"
    if files.read(folder / MANIFEST) != text:
        files.write(folder / MANIFEST, text)
    return folder


def environment(env: dict[str, str], layer_folder: Path, conf: Path, log: Path) -> list[str]:
    """Load only Refine's vkBasalt with this launch's config. Returns the inherited variables it replaced."""
    wanted = {"DISABLE_VKBASALT": "1", "REFINE_VKBASALT": "1", "VKBASALT_CONFIG_FILE": str(conf),
              "VKBASALT_LOG_FILE": str(log), "VKBASALT_LOG_LEVEL": "info"}
    replaced = [n for n, v in wanted.items() if n in env and env[n] != v]
    if env.get("ENABLE_VKBASALT"):
        replaced.append("ENABLE_VKBASALT")        # switched off by DISABLE_VKBASALT
    env.update(wanted)
    paths = [p for p in env.get("VK_ADD_IMPLICIT_LAYER_PATH", "").split(":") if p and p != str(layer_folder)]
    env["VK_ADD_IMPLICIT_LAYER_PATH"] = ":".join([str(layer_folder), *paths])
    return replaced
