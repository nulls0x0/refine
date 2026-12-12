# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
import os

import pytest

from refine.adapters.files import Files, LinkedPath


def test_write_is_atomic_and_reports_changes(tmp_path) -> None:
    files = Files(tmp_path)
    target = tmp_path / ".config/refine/defaults.toml"
    assert files.write(target, "a = 1\n") is True
    assert files.write(target, "a = 1\n") is False
    assert target.read_text() == "a = 1\n"
    assert [p.name for p in target.parent.iterdir()] == ["defaults.toml"]  # no temporary file left
    assert oct(target.stat().st_mode & 0o777) == "0o644"


def test_never_writes_through_a_link(tmp_path) -> None:
    home, elsewhere = tmp_path / "home", tmp_path / "elsewhere"
    home.mkdir()
    elsewhere.mkdir()
    (home / ".config").symlink_to(elsewhere)
    files = Files(home)
    with pytest.raises(LinkedPath):
        files.write(home / ".config/refine/defaults.toml", "x")
    assert list(elsewhere.iterdir()) == []
    (home / "file.toml").symlink_to(elsewhere / "target")
    with pytest.raises(LinkedPath):
        files.write(home / "file.toml", "x")
    assert not (elsewhere / "target").exists()


def test_the_home_folder_itself_may_be_a_link(tmp_path) -> None:
    real = tmp_path / "real-home"
    real.mkdir()
    link = tmp_path / "home"
    link.symlink_to(real)
    Files(link).write(link / ".config/refine/x.toml", "ok")
    assert (real / ".config/refine/x.toml").read_text() == "ok"


def test_read_missing_is_none(tmp_path) -> None:
    files = Files(tmp_path)
    assert files.read(tmp_path / "nope") is None and files.read_bytes(tmp_path / "nope") is None
    files.remove(tmp_path / "nope")  # no error
    assert not os.path.exists(tmp_path / "nope")
