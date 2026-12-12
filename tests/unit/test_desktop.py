# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
import configparser
from pathlib import Path

from refine.adapters import desktop
from refine.adapters.files import Files
from refine.adapters.system import paths_from_env
from refine.core.paths import Paths


def test_the_entry_runs_the_checkouts_opener(tmp_path) -> None:
    paths = Paths(home=tmp_path, checkout=Path("/home/u/refine"))
    assert desktop.install(Files(tmp_path), paths)
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(paths.desktop_entry.read_text())
    main = parser["Desktop Entry"]
    assert main["Exec"] == '"/home/u/refine/open-refine"' and main["Name"] == "Refine"
    assert main["Icon"] == "/home/u/refine/assets/logo/refine.svg"
    assert paths.desktop_entry == tmp_path / ".local/share/applications/refine.desktop"
    assert not desktop.install(Files(tmp_path), paths)                         # unchanged: not rewritten


def test_a_moved_checkout_is_followed_and_odd_paths_are_quoted(tmp_path) -> None:
    files = Files(tmp_path)
    desktop.install(files, Paths(home=tmp_path, checkout=Path("/home/u/refine")))
    assert desktop.install(files, Paths(home=tmp_path, checkout=Path('/home/u/my "games" $x 100%')))
    text = (tmp_path / ".local/share/applications/refine.desktop").read_text()
    assert 'Exec="/home/u/my \\"games\\" \\$x 100%%/open-refine"' in text
    assert 'Icon=/home/u/my "games" $x 100%/assets/logo/refine.svg' in text


def test_xdg_data_home(tmp_path) -> None:
    paths = paths_from_env(tmp_path, {"HOME": str(tmp_path), "XDG_DATA_HOME": str(tmp_path / "data")})
    assert paths.desktop_entry == tmp_path / "data/applications/refine.desktop"


def test_the_icon_exists() -> None:
    assert Paths(home=Path("/home/u"), checkout=Path(__file__).parents[2]).icon.is_file()


def test_the_opener_exists_and_runs_refine() -> None:
    opener = Path(__file__).parents[2] / "open-refine"
    assert opener.stat().st_mode & 0o111 and '"$here/refine"' in opener.read_text()
