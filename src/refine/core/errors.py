# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Errors with plain-language text for the user (as Respec's ``RespecError`` family)."""

from __future__ import annotations


class RefineError(Exception):
    """Base error. ``what`` and ``next`` are shown to the user."""

    default_what = "Something went wrong."
    default_next = "Try again. If it keeps failing, report it with what you were doing."

    def __init__(self, what: str | None = None, *, next: str | None = None, detail: str = "") -> None:
        super().__init__(what or self.default_what)
        self.what = what or self.default_what
        self.next = next or self.default_next
        self.detail = detail


class CommandFailed(RefineError):
    def __init__(self, argv: list[str], returncode: int, output: str = "", what: str | None = None,
                 next: str | None = None) -> None:
        self.argv = argv
        self.returncode = returncode
        super().__init__(what or f"The command '{argv[0]}' failed (exit code {returncode}).", next=next,
                         detail=output[-2000:])


class InvalidInput(RefineError):
    default_what = "Some of the values entered are not valid."
    default_next = "Correct the highlighted values and try again."
