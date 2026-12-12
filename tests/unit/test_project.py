# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Where Refine is published: one place, data/project.toml, and the copies tools/set-repo.py keeps in step."""

import importlib.util
import shutil
from pathlib import Path

from refine.core import project, wording

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("set_repo", ROOT / "tools/set-repo.py")
set_repo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(set_repo)


def test_every_copy_has_the_addresses() -> None:
    assert set_repo.check(ROOT) == []


def test_the_code_reads_the_one_place() -> None:
    assert f"Source code: {project.web(project.REPO)}" in wording.ABOUT_REFINE[1]
    assert project.web("https://example.org/me/refine.git") == "https://example.org/me/refine"


def copy_tree(tmp_path: Path) -> Path:
    for name in (set_repo.DATA, *set_repo.COPIES):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / name, tmp_path / name)
    return tmp_path


def test_changing_an_address_changes_every_copy(tmp_path, capsys) -> None:  # noqa: ANN001
    root = copy_tree(tmp_path)
    old = set_repo.current(root)
    assert set_repo.main(["--root", str(root), "--repo", "https://git.example.org/me/refine.git",
                          "--raw", "https://git.example.org/me/refine/raw/branch/main/"]) == 0
    assert set_repo.current(root) == {"repo": "https://git.example.org/me/refine.git",
                                      "raw": "https://git.example.org/me/refine/raw/branch/main"}
    for name in set_repo.COPIES:
        text = (root / name).read_text()
        assert old["repo"] not in text and old["raw"] not in text, name
    assert set_repo.check(root) == []
    assert "changed install.sh" in capsys.readouterr().out


def test_a_copy_changed_by_hand_is_found(tmp_path, capsys) -> None:  # noqa: ANN001
    root = copy_tree(tmp_path)
    data = root / set_repo.DATA
    data.write_text(data.read_text().replace(project.RAW, "https://elsewhere.example.org/raw"))
    assert set_repo.main(["--root", str(root), "--check"]) == 1
    err = capsys.readouterr().err
    assert "install.sh doesn't have the raw address, https://elsewhere.example.org/raw" in err
    assert "not by hand" in err
