# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
import pytest

from refine.core import binvdf
from refine.core.binvdf import BinVdfError, Float32, Int32, UInt64
from tests.steamtree import BNET, shortcut

# The structure of the development machine's real shortcuts.vdf (one Battle.net
# entry), as bytes: the header and the four closing 0x08s are Steam's.
REAL_HEAD = b"\x00shortcuts\x00\x000\x00\x02appid\x00"


def test_a_shortcuts_file_round_trips_byte_for_byte() -> None:
    data = binvdf.dump({"shortcuts": {"0": shortcut(BNET, "Battle Net", "%command%")}})
    assert data.startswith(REAL_HEAD) and data.endswith(b"\x08\x08\x08\x08")
    assert binvdf.dump(binvdf.parse(data)) == data


def test_types_survive() -> None:
    root = binvdf.parse(binvdf.dump({"a": Int32(-5), "b": UInt64(2**63), "c": Float32(0.5), "d": "é", "e": {}}))
    assert isinstance(root["a"], Int32) and root["a"] == -5 and root["a"].unsigned == 2**32 - 5
    assert isinstance(root["b"], UInt64) and isinstance(root["c"], Float32) and root["d"] == "é"
    assert root["e"] == {}


def test_the_shortcut_id_is_the_unsigned_appid() -> None:
    root = binvdf.parse(binvdf.dump({"shortcuts": {"0": shortcut(BNET, "Battle Net", "")}}))
    assert root["shortcuts"]["0"]["appid"] == -1986726134
    assert root["shortcuts"]["0"]["appid"].unsigned == BNET


@pytest.mark.parametrize("bad", [
    b"", b"\x00short", b"\x00a\x00\x08", b"\x09a\x00\x08", b"\x02a\x00\x01\x02\x08",
    b"\x01a\x00b\x00\x01a\x00c\x00\x08", b"\x08\x08", b"\x01a\x00\xff\xfe\x00\x08",
])
def test_refuses_what_it_cant_keep(bad: bytes) -> None:
    with pytest.raises(BinVdfError):
        binvdf.parse(bad)


def test_refuses_to_write_untyped_values() -> None:
    for bad in ({"a": 1}, {"a": True}, {"a": "x\0y"}):
        with pytest.raises(BinVdfError):
            binvdf.dump(bad)
    with pytest.raises(BinVdfError):
        Int32(2**31)
