# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Steam's binary KeyValues files (``shortcuts.vdf``): read, change a value, write back.

Every value is a type byte, a NUL-terminated key, then the value:

    0x00 map (values until 0x08)   0x01 string (NUL-terminated UTF-8)
    0x02 int32 (little-endian)     0x03 float32   0x07 uint64   0x08 end of map

The file is one map's contents followed by 0x08. Parsing keeps the order and
the type of every value (ints come back as ``Int32`` or ``UInt64``, floats as
``Float32``), so ``dump(parse(data)) == data`` for every file Steam writes.
Anything else (an unknown type, a cut-off file, a key used twice in one map)
raises ``BinVdfError``, so Refine leaves such a file alone instead of losing
part of it.
"""

from __future__ import annotations

import struct
from typing import Any

Node = dict[str, Any]   # values are str, Int32, UInt64, Float32 or Node

MAP, STRING, INT32, FLOAT32, UINT64, END = 0x00, 0x01, 0x02, 0x03, 0x07, 0x08


class BinVdfError(ValueError):
    pass


class Int32(int):
    """A value Steam stores as a signed 32-bit integer."""

    def __new__(cls, value: int) -> Int32:
        if not -(2**31) <= value < 2**31:
            raise BinVdfError(f"{value} doesn't fit a signed 32-bit integer")
        return super().__new__(cls, value)

    @property
    def unsigned(self) -> int:
        return self & 0xFFFFFFFF


class UInt64(int):
    def __new__(cls, value: int) -> UInt64:
        if not 0 <= value < 2**64:
            raise BinVdfError(f"{value} doesn't fit an unsigned 64-bit integer")
        return super().__new__(cls, value)


class Float32(float):
    pass


def parse(data: bytes) -> Node:
    pos = 0

    def need(count: int) -> bytes:
        nonlocal pos
        if pos + count > len(data):
            raise BinVdfError("the file ends in the middle of a value")
        chunk = data[pos:pos + count]
        pos += count
        return chunk

    def cstring() -> str:
        nonlocal pos
        end = data.find(b"\0", pos)
        if end < 0:
            raise BinVdfError("a string never ends")
        raw = data[pos:end]
        pos = end + 1
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise BinVdfError(f"a string isn't UTF-8: {raw[:20]!r}") from exc

    def block() -> Node:
        node: Node = {}
        while True:
            kind = need(1)[0]
            if kind == END:
                return node
            key = cstring()
            if key in node:
                raise BinVdfError(f"{key!r} appears twice in one map")
            if kind == MAP:
                node[key] = block()
            elif kind == STRING:
                node[key] = cstring()
            elif kind == INT32:
                node[key] = Int32(struct.unpack("<i", need(4))[0])
            elif kind == FLOAT32:
                node[key] = Float32(struct.unpack("<f", need(4))[0])
            elif kind == UINT64:
                node[key] = UInt64(struct.unpack("<Q", need(8))[0])
            else:
                raise BinVdfError(f"unknown value type 0x{kind:02x} for {key!r}")

    root = block()
    if pos != len(data):
        raise BinVdfError(f"{len(data) - pos} bytes follow the end of the file")
    return root


def dump(node: Node) -> bytes:
    out = bytearray()

    def key(name: str) -> None:
        out.extend(name.encode("utf-8"))
        out.append(0)

    def write(block: Node) -> None:
        for name, value in block.items():
            if isinstance(value, dict):
                out.append(MAP)
                key(name)
                write(value)
            elif isinstance(value, str):
                if "\0" in value:
                    raise BinVdfError(f"{name!r} holds a NUL character")
                out.append(STRING)
                key(name)
                out.extend(value.encode("utf-8"))
                out.append(0)
            elif isinstance(value, Int32):
                out.append(INT32)
                key(name)
                out.extend(struct.pack("<i", value))
            elif isinstance(value, UInt64):
                out.append(UINT64)
                key(name)
                out.extend(struct.pack("<Q", value))
            elif isinstance(value, Float32):
                out.append(FLOAT32)
                key(name)
                out.extend(struct.pack("<f", value))
            else:
                raise BinVdfError(f"{name!r} has a value of type {type(value).__name__}, which the file can't hold")
        out.append(END)

    write(node)
    return bytes(out)
