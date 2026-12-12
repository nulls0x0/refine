# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Steam's text KeyValues files (``config.vdf``): read, change one value, write back.

Steam treats keys without regard to case, and so does this module. Only what
Steam writes in ``config.vdf``: quoted keys and values, nested
blocks, ``//`` comments and the escapes ``\\\\``, ``\\"``, ``\\n`` and ``\\t``.
Anything else (conditionals such as ``[$WIN32]``, ``#include``, a key used
twice in one block) raises ``VdfError``, so Refine leaves such a file alone
instead of losing part of it.
"""

from __future__ import annotations

from typing import Any

Node = dict[str, Any]   # values are str or Node

_ESCAPES = {"\\": "\\", '"': '"', "n": "\n", "t": "\t"}


class VdfError(ValueError):
    pass


OPEN: Any = object()
CLOSE: Any = object()


def _tokens(text: str) -> list[Any]:
    """The text's strings, with braces as the markers OPEN and CLOSE (a quoted
    "{" is a string, so braces can't be strings too)."""
    out: list[Any] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in " \t\r\n\ufeff":
            i += 1
        elif text.startswith("//", i):
            end = text.find("\n", i)
            i = n if end < 0 else end + 1
        elif c in "{}":
            out.append(OPEN if c == "{" else CLOSE)
            i += 1
        elif c == '"':
            i += 1
            chars = []
            while True:
                if i >= n:
                    raise VdfError("a quoted string never ends")
                c = text[i]
                if c == "\\" and i + 1 < n and text[i + 1] in _ESCAPES:
                    chars.append(_ESCAPES[text[i + 1]])
                    i += 2
                elif c == '"':
                    i += 1
                    break
                else:
                    chars.append(c)
                    i += 1
            out.append("".join(chars))
        elif c in "[#":
            raise VdfError(f"unsupported syntax {text[i:i + 12]!r}")
        else:
            start = i
            while i < n and text[i] not in ' \t\r\n{}"':
                i += 1
            out.append(text[start:i])
    return out


def parse(text: str) -> Node:
    tokens = _tokens(text)
    pos = 0

    def block(top: bool) -> Node:
        nonlocal pos
        node: Node = {}
        while pos < len(tokens):
            key = tokens[pos]
            if key is CLOSE:
                if top:
                    raise VdfError("a } without its {")
                pos += 1
                return node
            if key is OPEN:
                raise VdfError("a block without a name")
            pos += 1
            if pos >= len(tokens):
                raise VdfError(f"{key!r} has no value")
            value = tokens[pos]
            if value is CLOSE:
                raise VdfError(f"{key!r} has no value")
            if _find(node, key) is not None:
                raise VdfError(f"{key!r} appears twice in one block")
            pos += 1
            node[key] = block(False) if value is OPEN else value
        if not top:
            raise VdfError("a { without its }")
        return node

    return block(True)


def _quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t") + '"'


def dump(node: Node) -> str:
    """Steam's own layout: tabs, braces on their own lines."""
    lines: list[str] = []

    def write(block: Node, depth: int) -> None:
        indent = "\t" * depth
        for key, value in block.items():
            if isinstance(value, dict):
                lines.append(f"{indent}{_quote(key)}")
                lines.append(f"{indent}{{")
                write(value, depth + 1)
                lines.append(f"{indent}}}")
            else:
                lines.append(f"{indent}{_quote(key)}\t\t{_quote(value)}")

    write(node, 0)
    return "\n".join(lines) + "\n"


def _find(node: Node, key: str) -> str | None:
    """The spelling ``node`` uses for ``key``, matched without regard to case."""
    wanted = key.casefold()
    return next((k for k in node if k.casefold() == wanted), None)


def get(node: Node, key: str) -> Any:
    found = _find(node, key)
    return None if found is None else node[found]


def ensure(root: Node, path: tuple[str, ...]) -> Node:
    """The block at ``path`` (keys matched without regard to case, as Steam does,
    keeping the file's own spelling), made if missing. VdfError if a value is in the way."""
    node = root
    for key in path:
        found = _find(node, key)
        if found is None:
            node[key] = {}
            found = key
        child = node[found]
        if not isinstance(child, dict):
            raise VdfError(f"{key!r} is a value, not a block")
        node = child
    return node
