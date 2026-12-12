# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""install.sh, the curl | bash installer: the launcher's system check, and a run against a local repository."""

import re
import subprocess
from pathlib import Path

import pytest

from refine.core import datafiles
from tests.unit.test_platform import TABLE

CHECKOUT = Path(__file__).parents[2]
INSTALLER = CHECKOUT / "install.sh"
APT_COMMAND = "sudo apt install python3-venv python3-pyside6.qtwidgets python3-tomli-w vkbasalt"
ALL = list(datafiles.load("platforms")["packages"])


def function(script: Path, name: str) -> str:
    return re.search(rf"^{name}\(\) \{{.*?^\}}$", script.read_text(), re.M | re.S).group(0)


def test_it_checks_the_system_as_the_launcher_does() -> None:
    text = INSTALLER.read_text()
    assert re.search(r'^MIN_VERSION="([0-9.]+)"$', text, re.M).group(1) == TABLE["min_version"]
    assert function(INSTALLER, "version_ok") == function(CHECKOUT / "refine", "version_ok")


def test_it_installs_the_packages_platforms_toml_lists() -> None:
    listed = re.search(r"^PACKAGES=\((.*?)^\)$", INSTALLER.read_text(), re.M | re.S).group(1)
    pairs = dict(line.strip().strip('"').split("|", 1) for line in listed.strip().splitlines())
    assert pairs == datafiles.load("platforms")["packages"]


def run(tmp_path: Path, **env: str) -> subprocess.CompletedProcess[str]:
    base = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "REFINE_NO_START": "1",
            "REFINE_DIR": str(tmp_path / "opt/refine")}
    return subprocess.run(["bash", str(INSTALLER)], env=base | env, capture_output=True, text=True, timeout=60,
                          stdin=subprocess.DEVNULL, check=False)


def supported_host() -> bool:
    return run(Path("/nonexistent"), REFINE_REPO="/nonexistent", REFINE_DIR="/nonexistent/x").stderr.find(
        "only runs on Ubuntu") < 0


def fake_system(tmp_path: Path, installed: list[str] = ALL, sudo_works: bool = True,
                downloaded: bool = True) -> dict[str, str]:
    """Stand-ins for dpkg-query, sudo, chown and apt-get: apt-get logs its arguments instead of installing,
    sudo runs the command as the test's user, and logs the Python environment it would build."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    scripts = {
        "dpkg-query": f'case " {" ".join(installed)} " in *" ${{@: -1}} "*) printf "install ok installed";; '
                      '*) exit 1;; esac',
        "sudo": 'if [ "$1" = -v ]; then exit ' + ("0" if sudo_works else "1") + '; fi; '
                f'if [ "$2" = --setup-venv ]; then echo "$*" >> {tmp_path / "venv.log"}; exit 0; fi; exec "$@"',
        "chown": "exit 0",
        "apt-get": f'echo "$*" >> {tmp_path / "apt.log"}',
    }
    for name, body in scripts.items():
        (bin_dir / name).write_text(f"#!/bin/bash\n{body}\n")
        (bin_dir / name).chmod(0o755)
    if downloaded:
        (tmp_path / "opt/refine/.git").mkdir(parents=True)          # already downloaded: no clone
    return {"PATH": f"{bin_dir}:/usr/bin:/bin"}


@pytest.mark.skipif(not supported_host(), reason="the installer checks the machine it runs on")
def test_a_run_downloads_once_and_refuses_a_stranger_folder(tmp_path) -> None:
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(CHECKOUT), str(origin)], check=True)
    system = fake_system(tmp_path, downloaded=False)
    first = run(tmp_path, REFINE_REPO=str(origin), **system)
    assert first.returncode == 0, first.stderr
    assert "Downloading Refine into" in first.stdout and (tmp_path / "opt/refine/refine").is_file()
    assert not (tmp_path / "opt/.refine-download").exists()
    assert (tmp_path / "venv.log").read_text() == f"{tmp_path}/opt/refine/refine --setup-venv\n"
    again = run(tmp_path, REFINE_REPO=str(origin), **system)
    assert again.returncode == 0 and "already in" in again.stdout
    (tmp_path / "other").mkdir()
    stranger = run(tmp_path, REFINE_REPO=str(origin), REFINE_DIR=str(tmp_path / "other"), **system)
    assert stranger.returncode == 1 and "isn't a copy of Refine" in stranger.stderr


@pytest.mark.skipif(not supported_host(), reason="the installer checks the machine it runs on")
def test_a_copy_where_refine_used_to_be_moves(tmp_path) -> None:
    old = tmp_path / "refine"
    (old / ".git").mkdir(parents=True)
    (old / ".venv").mkdir()
    (old / "refine").write_text("#!/bin/bash\necho \"repoint $*\"\n")
    (old / "refine").chmod(0o755)
    result = run(tmp_path, **fake_system(tmp_path, downloaded=False))
    assert result.returncode == 0, result.stderr
    moved = tmp_path / "opt/refine"
    assert "Moving it to" in result.stdout and (moved / ".git").is_dir() and not (moved / ".venv").exists()
    assert old.is_symlink() and old.readlink() == moved   # for the games turned on in it
    assert (tmp_path / "venv.log").read_text() == f"{moved}/refine --setup-venv\n"
    assert "repoint --repoint" in result.stdout


@pytest.mark.skipif(not supported_host(), reason="the installer checks the machine it runs on")
def test_without_sudo_nothing_is_downloaded(tmp_path) -> None:
    result = run(tmp_path, **fake_system(tmp_path, sudo_works=False, downloaded=False))
    assert result.returncode == 1 and "can't use sudo" in result.stderr
    assert not (tmp_path / "opt").exists()


@pytest.mark.skipif(not supported_host(), reason="the installer checks the machine it runs on")
def test_only_the_missing_packages_are_installed(tmp_path) -> None:
    result = run(tmp_path, **fake_system(tmp_path, [n for n in ALL if n != "vkbasalt"]))
    assert result.returncode == 0, result.stderr
    assert "  vkbasalt: for vkBasalt's effects" in result.stdout and "git:" not in result.stdout
    assert (tmp_path / "apt.log").read_text().splitlines() == [
        "-o DPkg::Lock::Timeout=900 update -q", "-o DPkg::Lock::Timeout=900 install -y -q vkbasalt"]


@pytest.mark.skipif(not supported_host(), reason="the installer checks the machine it runs on")
def test_nothing_missing_installs_nothing(tmp_path) -> None:
    result = run(tmp_path, **fake_system(tmp_path, ALL))
    assert result.returncode == 0 and "Ubuntu packages" not in result.stdout
    assert not (tmp_path / "apt.log").exists()


@pytest.mark.skipif(not supported_host(), reason="the installer checks the machine it runs on")
def test_when_asked_not_to_it_names_the_command(tmp_path) -> None:
    result = run(tmp_path, REFINE_NO_PACKAGES="1", **fake_system(tmp_path, ["git"]))
    assert result.returncode == 0, result.stderr
    assert f"Install them once with: {APT_COMMAND}" in result.stdout
    assert not (tmp_path / "apt.log").exists()


def test_the_launcher_builds_its_environment_only_as_the_folders_owner() -> None:
    launcher = (CHECKOUT / "refine").read_text()
    assert 'sudo "$SELF" --setup-venv' in launcher and "--root-user-action=ignore" in launcher
