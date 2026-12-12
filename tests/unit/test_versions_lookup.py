# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""The vkd3d-proton release lookup, against GitHub's answers as recorded on 2026-12-07, and the caches."""

from datetime import timedelta
from pathlib import Path

import pytest

from refine.adapters import github, proton
from refine.adapters.files import Files
from refine.adapters.store import Store
from refine.core import plan as P
from refine.core.rules import load

VALVE = "0959f0e49d67d28d02f3dcc529435dfbeefb5d1c"
GE = "020fc9441762f67a4176b702f47bfbf7a1972bb4"
TAGS = [{"name": n} for n in ("vkd3d-1.2", "vkd3d-1.1", "vkd3d-1.0", "vkd3d-0.0.1", "v3.2", "v3.1", "v3.0.1", "v3.0",
                              "v3.0b", "v3.0a", "v2.14.1", "v2.14")]
COMPARE = {("v3.2", VALVE): {"status": "behind", "ahead_by": 0, "behind_by": 1},
           ("v3.1", VALVE): {"status": "ahead", "ahead_by": 112, "behind_by": 0},
           ("v3.2", GE): {"status": "behind", "ahead_by": 0, "behind_by": 11},
           ("v3.1", GE): {"status": "ahead", "ahead_by": 102, "behind_by": 0}}


class GitHub:
    """GitHub's recorded answers; anything else is a 404, as for an unknown commit."""

    def __init__(self, fail: int | None = None, raises: Exception | None = None) -> None:
        self.urls: list[str] = []
        self.fail = fail
        self.raises = raises

    def __call__(self, url: str) -> tuple[int, object]:
        self.urls.append(url)
        if self.raises:
            raise self.raises
        if self.fail:
            return self.fail, None
        if url.endswith("/tags?per_page=100"):
            return 200, TAGS
        tail = url.split("/compare/")[1].split("?")[0]
        tag, commit = tail.split("...")
        answer = COMPARE.get((tag, commit))
        if answer is None and commit == "1111111111111111111111111111111111111111":
            answer = {"status": "identical", "ahead_by": 0} if tag == "v3.1" else {"status": "behind"}
        if answer is None and commit == "2222222222222222222222222222222222222222":
            answer = {"status": "diverged"} if tag == "v3.2" else {"status": "ahead", "ahead_by": 3}
        return (200, answer) if answer else (404, None)


@pytest.mark.parametrize(("commit", "release", "detail"), [
    (VALVE, (3, 1), "112 commits after v3.1"), (GE, (3, 1), "102 commits after v3.1"),
    ("1111111111111111111111111111111111111111", (3, 1), "tagged v3.1"),
    ("2222222222222222222222222222222222222222", (3, 1), "3 commits after v3.1"),    # v3.2 diverged: passed over
])
def test_the_release_a_build_follows(commit: str, release: tuple, detail: str) -> None:
    answer = github.lookup(commit, GitHub())
    assert (answer.release, answer.detail, answer.missing, answer.error) == (release, detail, False, "")


def test_only_the_hash_is_sent() -> None:
    gh = GitHub()
    github.lookup(VALVE, gh)
    assert gh.urls == [f"{github.API}/tags?per_page=100", f"{github.API}/compare/v3.2...{VALVE}?per_page=1",
                       f"{github.API}/compare/v3.1...{VALVE}?per_page=1"]


def test_a_commit_not_in_the_history() -> None:
    answer = github.lookup("deadbeefdeadbeefdeadbeefdeadbeefdeadbeef", GitHub())
    assert answer.missing and answer.release is None


@pytest.mark.parametrize("gh", [GitHub(fail=403), GitHub(raises=OSError("network is unreachable"))])
def test_a_failed_lookup_is_an_error_not_an_answer(gh: GitHub) -> None:
    answer = github.lookup(VALVE, gh)
    assert answer.error and not answer.missing and answer.release is None


def test_nothing_is_sent_for_something_that_isnt_a_hash() -> None:
    gh = GitHub()
    assert github.lookup("v3.1; rm -rf", gh).error and gh.urls == []


def releases(tmp_path: Path, gh: GitHub) -> proton.Releases:
    return proton.Releases(Store(Files(tmp_path)), tmp_path / "vkd3d-releases.toml", get=gh)


def test_answers_are_kept_and_failures_retried_after_an_hour(tmp_path, monkeypatch) -> None:
    gh = GitHub(raises=OSError("offline"))
    cache = releases(tmp_path, gh)
    assert cache.needs_lookup(VALVE)
    cache.look_up(VALVE)
    assert not cache.needs_lookup(VALVE) and cache.known(VALVE) is None
    later = proton.now() + timedelta(hours=1, minutes=1)
    monkeypatch.setattr(proton, "now", lambda: later)
    assert cache.needs_lookup(VALVE)
    cache.get = GitHub()
    cache.look_up(VALVE)
    assert cache.known(VALVE) == (3, 1) and not cache.needs_lookup(VALVE)
    assert "112 commits after v3.1" in (tmp_path / "vkd3d-releases.toml").read_text()


def fake_proton(root: Path, commit: str, names: list[str], embedded: bool = False) -> proton.ProtonInfo:
    wine = root / "files/lib/wine"
    for folder in ("dxvk/x86_64-windows", "vkd3d-proton/x86_64-windows"):
        (wine / folder).mkdir(parents=True)
    (root / "version").write_text("1 experimental-11.0\n")
    (wine / "dxvk/version").write_text(" a541938e36e05871764eba77c324accfb864d2e1 dxvk (v3.2-11-ga541938e3)\n")
    (wine / "vkd3d-proton/version").write_text(f" {commit} vkd3d-proton (vkd3d-1.1-5798-g{commit[:9]})\n")
    strings = b"\0".join(n.encode() for n in names) + b"\0"
    (wine / "dxvk/x86_64-windows/dxgi.dll").write_bytes(b"MZ\0junk.d3d11.x\0" + strings)
    tag = f"v3.1-102-g{commit[:9]}-GE\0".encode() if embedded else b""
    (wine / "vkd3d-proton/x86_64-windows/d3d12core.dll").write_bytes(b"MZ\0" + tag + strings)
    return proton.read(root)


def test_a_build_not_in_the_history_is_red_until_allowed(tmp_path) -> None:
    info = fake_proton(tmp_path / "p", "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef", ["VKD3D_FRAME_RATE"])
    cache = releases(tmp_path, GitHub())
    cache.look_up(info.vkd3d.commit)
    libraries = proton.libraries(info, cache)
    assert libraries["vkd3d"].outside and libraries["vkd3d"].severity == P.BAD
    inputs = P.Inputs(values={"pacing.cap": 60}, apis=frozenset({"d3d12"}), libraries=libraries)
    plan = P.build(load(), inputs)
    assert plan.env == {} and plan.worst == P.BAD and "isn't in vkd3d-proton's history" in plan.skipped[0].reason
    allowed = P.build(load(), P.Inputs(**{**inputs.__dict__, "allowed": frozenset({"vkd3d"})}))
    assert allowed.env == {"VKD3D_FRAME_RATE": "60"}


def test_ge_protons_release_is_read_once_and_valves_dll_scanned_once(tmp_path) -> None:
    ge = fake_proton(tmp_path / "ge", GE, [], embedded=True)
    valve = fake_proton(tmp_path / "valve", VALVE, [])
    cache = releases(tmp_path, GitHub())
    assert cache.vkd3d(ge) == (3, 1) and cache.vkd3d(valve) is None
    (valve.folder / "files/lib/wine/vkd3d-proton/x86_64-windows/d3d12core.dll").unlink()
    (ge.folder / "files/lib/wine/vkd3d-proton/x86_64-windows/d3d12core.dll").unlink()
    assert cache.vkd3d(ge) == (3, 1) and cache.vkd3d(valve) is None and cache.needs_lookup(VALVE)


def test_options_are_scanned_once_per_file(tmp_path, monkeypatch) -> None:
    info = fake_proton(tmp_path / "p", VALVE, ["dxgi.maxFrameRate", "d3d11.samplerAnisotropy", "VKD3D_FRAME_RATE"])
    options = proton.Options(Store(Files(tmp_path)), tmp_path / "option-scan.toml")
    # "junk.d3d11.x" holds an option-shaped name inside a longer string: it doesn't count.
    assert options.present(info, "dxvk") == {"dxgi.maxFrameRate", "d3d11.samplerAnisotropy", "VKD3D_FRAME_RATE"}
    dll = info.folder / "files/lib/wine/dxvk/x86_64-windows/dxgi.dll"
    calls = []
    original = proton.Options.scan
    monkeypatch.setattr(proton.Options, "scan", staticmethod(lambda data: calls.append(1) or original(data)))
    options.present(info, "dxvk")
    assert calls == []
    dll.write_bytes(b"MZ\0dxgi.maxFrameRate\0")
    assert options.present(info, "dxvk") == {"dxgi.maxFrameRate"} and calls == [1]


def test_an_option_gone_from_the_build_is_skipped() -> None:
    libraries = {"dxvk": P.Library((3, 2), present=frozenset({"d3d11.samplerAnisotropy"})), "vkd3d": P.Library((3, 1))}
    plan = P.build(load(), P.Inputs(values={"texture.anisotropy": 16, "pacing.cap": 60}, apis=frozenset({"d3d11"}),
                                    libraries=libraries))
    assert plan.dxvk_conf == {"d3d11.samplerAnisotropy": "16"}
    [skip] = plan.skipped
    assert (skip.setting, skip.severity, skip.reason) == ("pacing.cap", P.WARN,
                                                         "dxgi.maxFrameRate isn't in this DXVK build any more")


def test_installed_protons(tmp_path) -> None:
    root = tmp_path / "Steam"
    for folder in (root / "compatibilitytools.d/GE-Proton11-16", root / "steamapps/common/Proton - Experimental",
                   tmp_path / "lib2/steamapps/common/Proton 10.0"):
        (folder / "files/lib/wine").mkdir(parents=True)
        (folder / "proton").write_text("")
    (root / "steamapps/common/Deep Rock Galactic").mkdir()
    assert [p.name for p in proton.installed(root, [str(root), str(tmp_path / "lib2")])] == \
        ["GE-Proton11-16", "Proton - Experimental", "Proton 10.0"]
