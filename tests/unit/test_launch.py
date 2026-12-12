# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""The launcher never keeps a game from starting."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from refine.launch import main as launch

CHECKOUT = Path(__file__).resolve().parents[2]


@pytest.fixture
def state(tmp_path, monkeypatch) -> Path:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    return tmp_path / "state/refine"


def test_the_games_exit_status_is_passed_on(state) -> None:
    assert launch.main(["sh", "-c", "exit 3"]) == 3
    assert launch.main(["true"]) == 0


def test_a_game_killed_by_a_signal_reports_it_as_a_shell_would(state) -> None:
    assert launch.main(["sh", "-c", "kill -TERM $$"]) == 128 + 15


def test_the_game_gets_steams_environment(state, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("SteamAppId", "548430")
    out = tmp_path / "env"
    assert launch.main(["sh", "-c", f'printf %s "$SteamAppId" > {out}']) == 0
    assert out.read_text() == "548430"


def test_a_failure_while_preparing_still_starts_the_game(state, tmp_path, monkeypatch) -> None:
    def broken(argv, environ):
        raise RuntimeError("a bug in Refine")

    monkeypatch.setattr(launch, "prepare", broken)
    marker = tmp_path / "started"
    assert launch.main(["touch", str(marker)]) == 0
    assert marker.exists()
    log = (state / "launcher-errors.log").read_text()
    assert "started the game without Refine" in log and "a bug in Refine" in log


def test_a_command_that_cant_start_is_reported(state) -> None:
    assert launch.main(["/nonexistent/game"]) == 127
    assert "could not start" in (state / "launcher-errors.log").read_text()


def test_no_command(state) -> None:
    assert launch.main([]) == 64


def checkout_copy(tmp_path: Path) -> Path:
    copy = tmp_path / "refine"
    copy.mkdir()
    shutil.copy2(CHECKOUT / "refine-run", copy / "refine-run")
    return copy


def run_script(copy: Path, tmp_path: Path, *argv: str) -> subprocess.CompletedProcess[str]:
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "XDG_STATE_HOME": str(tmp_path / "state")}
    return subprocess.run([str(copy / "refine-run"), *argv], env=env, capture_output=True, text=True,
                          timeout=30, check=False)


def test_refine_run_without_an_environment_starts_the_game(tmp_path) -> None:
    copy = checkout_copy(tmp_path)
    result = run_script(copy, tmp_path, "sh", "-c", "echo started; exit 5")
    assert result.returncode == 5 and result.stdout == "started\n"
    assert "no Python environment" in (tmp_path / "state/refine/launcher-errors.log").read_text()


def test_refine_run_with_a_broken_environment_starts_the_game(tmp_path) -> None:
    copy = checkout_copy(tmp_path)
    (copy / ".venv/bin").mkdir(parents=True)
    # Ubuntu's own python3 has no Refine installed: the import fails.
    (copy / ".venv/bin/python").symlink_to(shutil.which("python3", path="/usr/bin:/bin"))
    result = run_script(copy, tmp_path, "sh", "-c", "echo started; exit 6")
    assert result.returncode == 6 and result.stdout == "started\n"
    assert "could not be imported" in (tmp_path / "state/refine/launcher-errors.log").read_text()


def test_refine_run_through_refine(tmp_path) -> None:
    copy = checkout_copy(tmp_path)
    # The test's own environment, where Refine is installed.
    (copy / ".venv").symlink_to(Path(sys.prefix))
    result = run_script(copy, tmp_path, "sh", "-c", "echo started; exit 7")
    assert result.returncode == 7 and result.stdout == "started\n"
    assert not (tmp_path / "state/refine/launcher-errors.log").exists()


def test_refine_run_needs_a_command(tmp_path) -> None:
    result = run_script(checkout_copy(tmp_path), tmp_path)
    assert result.returncode == 64 and "%command%" in result.stderr
