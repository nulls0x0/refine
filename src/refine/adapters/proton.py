# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""A game's Proton: its library releases and the options its builds list."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from refine.adapters import github
from refine.adapters.store import Store
from refine.core import ranges, versions
from refine.core.plan import BAD, INFO, WARN, Library

RETRY_AFTER = timedelta(hours=1)
LAYER_FOLDERS = {"dxvk": "dxvk", "vkd3d": "vkd3d-proton"}
# An option name as it sits in a DLL: a NUL-terminated string.
_OPTION = re.compile(rb"(?<![A-Za-z0-9_.])((?:d3d8|d3d9|d3d11|dxgi|dxvk)\.[A-Za-z0-9]+|VKD3D_[A-Z0-9_]+)\0")


@dataclass(frozen=True)
class ProtonInfo:
    folder: Path
    release: str                       # "GE-Proton11-16", "experimental-11.0-…"
    dxvk: versions.Build | None
    vkd3d: versions.Build | None


def read(folder: Path) -> ProtonInfo:
    def text(path: Path) -> str:
        try:
            return path.read_text(errors="replace")
        except OSError:
            return ""

    lib = folder / "files/lib/wine"
    return ProtonInfo(folder, versions.proton_release(text(folder / "version")),
                      versions.build(text(lib / "dxvk/version")), versions.build(text(lib / "vkd3d-proton/version")))


def installed(steam_root: Path, libraries: Iterable[str] = ()) -> list[Path]:
    """Every Proton folder: Steam's tools in each library, and compatibilitytools.d."""
    places = [steam_root / "compatibilitytools.d"] + [Path(lib) / "steamapps/common" for lib in
                                                      [str(steam_root), *libraries]]
    found = []
    for place in places:
        if place.is_dir():
            found += [p for p in sorted(place.iterdir())
                      if (p / "proton").is_file() and (p / "files/lib/wine").is_dir()]
    return list(dict.fromkeys(found))


def now() -> datetime:
    return datetime.now(UTC)


class Releases:
    """vkd3d-proton releases by build commit, kept in ``vkd3d-releases.toml``.

    Each entry is ``release = "3.1"``, ``missing = true`` (not in vkd3d-proton's
    history), or ``failed_at`` and ``error`` (looked up again after an hour)."""

    def __init__(self, store: Store, path: Path, get: github.Fetch | None = None) -> None:
        self.store = store
        self.path = path
        self.get = get or github.fetch

    def entry(self, commit: str) -> dict:
        entry = self.store.read(self.path).data.get("build", {}).get(commit, {})
        return entry if isinstance(entry, dict) else {}

    def _save(self, commit: str, entry: dict) -> None:
        data = self.store.read(self.path).data
        data.setdefault("build", {})[commit] = entry
        self.store.write(self.path, data)

    def known(self, commit: str) -> ranges.Release | None:
        value = self.entry(commit).get("release")
        return ranges.release(value) if isinstance(value, str) and value else None

    def missing(self, commit: str) -> bool:
        return self.entry(commit).get("missing") is True

    def remember(self, commit: str, release: ranges.Release, source: str) -> None:
        self._save(commit, {"release": ranges.show(release), "source": source})

    def needs_lookup(self, commit: str) -> bool:
        entry = self.entry(commit)
        if "release" in entry or entry.get("missing") is True:
            return False
        failed = entry.get("failed_at")
        return not (isinstance(failed, datetime) and now() - failed < RETRY_AFTER)

    def look_up(self, commit: str) -> github.Answer:
        """Ask GitHub and keep the answer (a failure for an hour)."""
        answer = github.lookup(commit, self.get)
        if answer.release is not None:
            self._save(commit, {"release": ranges.show(answer.release), "source": f"GitHub: {answer.detail}"})
        elif answer.missing:
            self._save(commit, {"missing": True, "source": f"GitHub: {answer.detail}"})
        else:
            self._save(commit, {**self.entry(commit), "failed_at": now(), "error": answer.error})
        return answer

    def vkd3d(self, info: ProtonInfo) -> ranges.Release | None:
        """The release, if known without the network: cached, or named in GE-Proton's d3d12core.dll."""
        if info.vkd3d is None:
            return None
        release = self.known(info.vkd3d.commit)
        if release is not None or self.missing(info.vkd3d.commit):
            return release
        dll = info.folder / "files/lib/wine/vkd3d-proton/x86_64-windows/d3d12core.dll"
        if self.entry(info.vkd3d.commit).get("scanned") is True:
            return None
        try:
            data = dll.read_bytes()
        except OSError:
            return None
        release = versions.embedded_release(data, info.vkd3d.commit)
        if release is not None:
            self.remember(info.vkd3d.commit, release, "named in d3d12core.dll")
        else:
            self._save(info.vkd3d.commit, {**self.entry(info.vkd3d.commit), "scanned": True})
        return release


class Options:
    """The option names each library's DLLs list, cached per file in ``option-scan.toml``."""

    def __init__(self, store: Store, path: Path) -> None:
        self.store = store
        self.path = path

    @staticmethod
    def scan(data: bytes) -> set[str]:
        return {m.group(1).decode() for m in _OPTION.finditer(data)}

    def present(self, info: ProtonInfo, layer: str) -> frozenset[str] | None:
        folder = info.folder / "files/lib/wine" / LAYER_FOLDERS[layer] / "x86_64-windows"
        if not folder.is_dir():
            return None
        data = self.store.read(self.path).data
        files = data.setdefault("file", {})
        names: set[str] = set()
        changed = False
        for dll in sorted(folder.glob("*.dll")):
            try:
                st = dll.stat()
            except OSError:
                continue
            key = str(dll)
            stamp = f"{st.st_size}:{st.st_mtime_ns}:{st.st_ino}"
            cached = files.get(key)
            if not (isinstance(cached, dict) and cached.get("stamp") == stamp):
                try:
                    cached = {"stamp": stamp, "names": sorted(self.scan(dll.read_bytes()))}
                except OSError:
                    continue
                files[key] = cached
                changed = True
            names.update(cached.get("names", []))
        if changed:
            self.store.write(self.path, data)
        return frozenset(names)


def libraries(info: ProtonInfo | None, releases: Releases, options: Options | None = None) -> dict[str, Library]:
    """Each layer's library for the plan. A native game has neither."""
    if info is None:
        return {}

    def present(layer: str) -> frozenset[str] | None:
        return options.present(info, layer) if options is not None else None

    out: dict[str, Library] = {}
    if info.dxvk is None:
        out["dxvk"] = Library(None, f"{info.release or 'this Proton'} has no DXVK version file", WARN)
    else:
        release = versions.dxvk_release(info.dxvk.describe)
        out["dxvk"] = Library(release, "" if release else f"DXVK's version {info.dxvk.describe!r} isn't one "
                                                            "Refine can read", WARN, present=present("dxvk"))
    if info.vkd3d is None:
        out["vkd3d"] = Library(None, f"{info.release or 'this Proton'} has no vkd3d-proton version file", INFO)
    else:
        commit = info.vkd3d.commit
        release = releases.vkd3d(info)
        if release is not None:
            out["vkd3d"] = Library(release, present=present("vkd3d"))
        elif releases.missing(commit):
            out["vkd3d"] = Library(None, f"vkd3d-proton build {commit[:9]} isn't in vkd3d-proton's history, so it "
                                         "counts as unchecked; allow it for this game to apply anyway", BAD,
                                   outside=True, present=present("vkd3d"))
        else:
            out["vkd3d"] = Library(None, f"waiting to find vkd3d-proton's release for build {commit[:9]}", WARN)
    return out
