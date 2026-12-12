# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
import os
import time
from pathlib import Path

from refine.adapters.proc import Scanner, ancestors, marker
from refine.launch.watch import Watcher

WINE64 = "/x/GE-Proton11-16-x86_64/files/lib/wine/i386-unix/wine64-preloader"


def fake(proc: Path, pid: int, ppid: int, environ: dict[str, str], exe: str, cmdline: list[str],
         maps: list[str]) -> None:
    folder = proc / str(pid)
    folder.mkdir(parents=True)
    (folder / "stat").write_text(f"{pid} (x y) S {ppid} 1 1\n")
    (folder / "environ").write_bytes(b"\0".join(f"{k}={v}".encode() for k, v in environ.items()) + b"\0")
    (folder / "exe").symlink_to(exe)
    (folder / "cmdline").write_bytes(b"\0".join(a.encode() for a in cmdline) + b"\0")
    (folder / "maps").write_text("".join(f"7f00-7f01 r-xp 00000000 08:02 1 {m}\n" for m in maps))


def tree(proc: Path) -> None:
    game = {"SteamGameId": "548430", "SteamAppId": "548430"}
    fake(proc, 10, 1, game, "/usr/bin/dash", ["/bin/sh", "-c", "refine-run"], [])
    fake(proc, 11, 10, game, "/home/u/refine/.venv/bin/python", ["python", "-m", "refine.launch"],
         ["/usr/lib/x86_64-linux-gnu/libvulkan.so.1"])
    fake(proc, 20, 11, game, WINE64, ["S:\\g\\FSD-Win64-Shipping.exe"],
         ["/run/host/usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2", "/x/libvkbasalt.so"])
    fake(proc, 30, 1, {"SteamGameId": "730"}, WINE64, ["S:\\g\\cs2.exe"], [])
    fake(proc, 40, 1, game | {"SteamGameId": "5484300"}, WINE64, ["S:\\g\\other.exe"], [])


def test_finds_the_games_programs_but_not_itself_or_others(tmp_path) -> None:
    proc = tmp_path / "proc"
    tree(proc)
    assert ancestors(proc, 11) == {11, 10}
    scanner = Scanner(marker({"SteamGameId": "548430"}), proc, me=11)
    scanner.scan()
    assert list(scanner.programs) == ["FSD-Win64-Shipping.exe"]
    program = scanner.programs["FSD-Win64-Shipping.exe"]
    assert program.bits == {64} and program.vkbasalt == {"/x/libvkbasalt.so"}


def test_marker() -> None:
    assert marker({"SteamGameId": "9876543210", "SteamAppId": "0"}) == b"SteamGameId=9876543210"
    assert marker({"SteamAppId": "548430"}) == b"SteamAppId=548430"
    assert marker({"SteamAppId": "0"}) is None


def test_unreadable_and_vanished_processes_are_passed_over(tmp_path) -> None:
    proc = tmp_path / "proc"
    tree(proc)
    (proc / "20" / "maps").unlink()
    (proc / "99").mkdir()                       # no environ: another user's, or gone
    scanner = Scanner(b"SteamGameId=548430", proc, me=11)
    scanner.scan()
    assert scanner.programs == {}


def test_the_watcher_scans_until_stopped(tmp_path) -> None:
    proc = tmp_path / "proc"
    tree(proc)
    watcher = Watcher(Scanner(b"SteamGameId=548430", proc, me=11), first=0.01, every=0.01)
    watcher.start()
    deadline = time.monotonic() + 5
    while not watcher.scanner.programs and time.monotonic() < deadline:
        time.sleep(0.01)
    watcher.stop()
    assert "FSD-Win64-Shipping.exe" in watcher.scanner.programs and not watcher.thread.is_alive()


def test_a_failing_scan_stops_watching_quietly(tmp_path) -> None:
    class Broken:
        programs: dict = {}

        def scan(self) -> None:
            raise RuntimeError("boom")

    watcher = Watcher(Broken(), first=0.0, every=0.01)   # type: ignore[arg-type]
    watcher.start()
    watcher.thread.join(timeout=5)
    assert watcher.failure == "RuntimeError: boom"


def test_the_real_proc_can_be_scanned() -> None:
    scanner = Scanner(b"SteamGameId=no-such-game", me=os.getpid())
    scanner.scan()
    assert scanner.programs == {}
