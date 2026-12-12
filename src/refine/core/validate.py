# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""One validator for every value, wherever it comes from."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from refine.core.rules import Rule


@dataclass(frozen=True)
class Problem:
    setting: str
    message: str


def decimals(value: float | int) -> int:
    """Decimal places as written (so 0.1 is one place, not float noise)."""
    try:
        exponent = Decimal(repr(value)).normalize().as_tuple().exponent
    except InvalidOperation:
        return 99
    return max(0, -exponent) if isinstance(exponent, int) else 99


def describe(lo: float, hi: float, precision: int) -> str:
    places = {0: "whole numbers", 1: "one decimal place", 2: "two decimal places", 3: "three decimal places"}
    return f"{lo:.{precision}f} to {hi:.{precision}f}, {places.get(precision, f'{precision} decimal places')}"


def is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def validate(rule: Rule, value: Any) -> str | None:
    """None when ``value`` is valid for ``rule``, else a message saying what's allowed."""
    if rule.control == "switch":
        return None if isinstance(value, bool) else "on or off"
    if rule.control == "slider":
        assert rule.min is not None and rule.max is not None
        allowed = describe(rule.min, rule.max, rule.precision)
        if not is_number(value) or not rule.min <= value <= rule.max or decimals(value) > rule.precision:
            return allowed
        return None
    if value in rule.choices and type(value) in {type(c) for c in rule.choices}:
        return None
    if rule.number and is_number(value):
        lo, hi, precision = rule.number["min"], rule.number["max"], rule.number.get("precision", 0)
        if lo <= value <= hi and decimals(value) <= precision and (precision or isinstance(value, int)):
            return None
    allowed = ", ".join(rule.labels)
    if rule.number:
        allowed += f", or {describe(rule.number['min'], rule.number['max'], rule.number.get('precision', 0))}"
    return f"one of: {allowed}"


def validate_values(rules: dict[str, Rule], values: dict[str, Any]) -> tuple[dict[str, Any], list[Problem]]:
    """The valid values, and a problem for each invalid value or unknown name."""
    good, problems = {}, []
    for name, value in values.items():
        rule = rules.get(name)
        if rule is None:
            problems.append(Problem(name, "not a setting Refine knows"))
            continue
        message = validate(rule, value)
        if message is None:
            good[name] = value
        else:
            problems.append(Problem(name, f"{value!r} isn't allowed: {message}"))
    return good, problems
