# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
import pytest

from refine.adapters.files import Files
from refine.adapters.library import Library
from refine.adapters.steam import Steam
from refine.adapters.store import Store
from refine.core.paths import Paths
from tests import steamtree as tree
from tests.ui.test_app import Switch


@pytest.fixture
def library(tmp_path) -> Library:
    root = tree.build(tmp_path, drg="-dx12")
    files = Files(tmp_path)
    return Library(Paths(home=tmp_path, checkout=tmp_path / "refine"), Steam(root, files, running=Switch()),
                   Store(files))
