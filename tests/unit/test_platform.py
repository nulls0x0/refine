# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
import re
import subprocess
from pathlib import Path

from refine.core import datafiles
from refine.core.platform import Facts, check, parse_os_release, release_ok

CHECKOUT = Path(__file__).resolve().parents[2]
TABLE = datafiles.platform()

UBUNTU_2604 = '''PRETTY_NAME="Ubuntu 26.04 LTS"
NAME="Ubuntu"
VERSION_ID="26.04"
ID=ubuntu
ID_LIKE=debian
'''


def facts(release: str = UBUNTU_2604, machine: str = "x86_64", steam: bool = True, plasma: bool = True) -> Facts:
    return Facts(parse_os_release(release), machine, steam, plasma)


def test_os_release_quotes_and_comments() -> None:
    parsed = parse_os_release(UBUNTU_2604 + "# a comment\nEMPTY=\nSINGLE='x y'\n")
    assert parsed["PRETTY_NAME"] == "Ubuntu 26.04 LTS" and parsed["ID"] == "ubuntu"
    assert parsed["EMPTY"] == "" and parsed["SINGLE"] == "x y"


def test_releases_from_2604_on_are_supported() -> None:
    assert release_ok({"ID": "ubuntu", "VERSION_ID": "26.04"}, TABLE)
    assert release_ok({"ID": "ubuntu", "VERSION_ID": "26.10"}, TABLE)
    assert release_ok({"ID": "ubuntu", "VERSION_ID": "28.04"}, TABLE)
    assert not release_ok({"ID": "ubuntu", "VERSION_ID": "25.10"}, TABLE)
    assert not release_ok({"ID": "debian", "VERSION_ID": "26.04"}, TABLE)
    assert not release_ok({"ID": "ubuntu", "VERSION_ID": "rolling"}, TABLE)
    assert not release_ok({}, TABLE)


def test_a_respec_machine_passes() -> None:
    assert check(facts(), TABLE) == []


def test_each_missing_piece_is_named() -> None:
    problems = check(facts(machine="aarch64", steam=False, plasma=False), TABLE)
    assert len(problems) == 3
    assert "Ubuntu 26.04 LTS (aarch64)" in problems[0].what
    assert "steam-launcher" in problems[1].what
    assert "Plasma" in problems[2].what


def test_launcher_keeps_the_same_minimum_version() -> None:
    script = (CHECKOUT / "refine").read_text()
    match = re.search(r'^MIN_VERSION="([0-9.]+)"$', script, re.M)
    assert match and match.group(1) == TABLE["min_version"]


def test_launcher_version_comparison() -> None:
    script = (CHECKOUT / "refine").read_text()
    body = re.search(r"^version_ok\(\) \{.*?^\}$", script, re.M | re.S).group(0)
    for version, ok in [("26.04", True), ("26.10", True), ("27.04", True), ("26.03", False), ("25.10", False),
                        ("26", False), ("26.04.1", False), ("", False), ("26.08", True)]:
        result = subprocess.run(["bash", "-c", f'MIN_VERSION="26.04"\n{body}\nversion_ok "$1"', "x", version],
                                check=False)
        assert (result.returncode == 0) == ok, version
