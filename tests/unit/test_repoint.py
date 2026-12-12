# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""refine --repoint: after Refine moved from ~/refine to /opt/refine, without the app."""

from refine import repoint
from refine.adapters.files import Files
from refine.adapters.library import Library
from refine.adapters.steam import Steam
from refine.adapters.store import Store
from refine.core.paths import Paths
from tests import steamtree as tree


def test_the_games_follow_and_the_link_goes(tmp_path, monkeypatch, capsys) -> None:
    root = tree.build(tmp_path, drg="-dx12")
    checkout = tmp_path / "opt/refine"
    checkout.mkdir(parents=True)
    (tmp_path / "refine").symlink_to(checkout)
    files = Files(tmp_path)
    steam = Steam(root, files, running=lambda: False)
    lib = Library(Paths(home=tmp_path, checkout=checkout), steam, Store(files))
    drg = next(e.game for e in lib.entries() if e.game.name == "Deep Rock Galactic")
    steam.set_options(drg, f"{tmp_path}/refine/refine-run %command% -dx12")
    for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(Steam.__init__, "__defaults__", (lambda: False,))   # not this computer's own Steam
    assert repoint.main(["--checkout", str(checkout)]) == 0
    assert steam.current_options(drg) == f"{checkout}/refine-run %command% -dx12"
    assert not (tmp_path / "refine").is_symlink()
    assert "Deep Rock Galactic starts through" in capsys.readouterr().out
    # The Start menu entry follows it too.
    assert f'Exec="{checkout}/open-refine"' in (tmp_path / ".local/share/applications/refine.desktop").read_text()
