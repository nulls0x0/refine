# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""The settings form's rows. Pure.

The same form edits the defaults and a game. Each row knows its value and where
it comes from, a problem with what the file holds, why it's greyed (it can't
work for this game, or it only matters with another choice), and its help.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from refine.core.plan import API_NAMES, api_list
from refine.core.rules import Rule, Rules
from refine.core.validate import validate

GROUPS = {"sharpen": "Sharpening", "aa": "Anti-aliasing", "colour": "Colour", "effects": "Effects",
          "texture": "Texture filtering", "pacing": "Frame pacing"}
OWN, DEFAULTS, BUILTIN = "own", "defaults", "builtin"


@dataclass(frozen=True)
class Row:
    rule: Rule
    value: Any                   # what applies: the scope's own valid value, else the inherited one
    source: str                  # OWN, DEFAULTS (a game inheriting your default) or BUILTIN (Refine's)
    problem: str = ""            # the file holds an invalid value: what's allowed
    stored: Any = None           # the invalid value as found
    greyed: str = ""             # why it doesn't apply here

    @property
    def own(self) -> bool:
        return self.source == OWN


def label(rule: Rule, value: Any) -> str:
    """A value as the form shows it."""
    if rule.control == "switch":
        return "On" if value else "Off"
    if rule.control == "choice":
        if value in rule.choices and type(value) in {type(c) for c in rule.choices}:
            return rule.labels[rule.choices.index(value)]
        return f"{value} fps" if rule.number and isinstance(value, int) else str(value)
    return f"{value:.{rule.precision}f}" if isinstance(value, int | float) else str(value)


def applies_to(rules: Rules, rule: Rule) -> str:
    if rule.layer == "vkbasalt":
        return "Proton games and native Vulkan games (vkBasalt)"
    by_layer: dict[str, list[str]] = {}
    for api in rule.mechanism:
        by_layer.setdefault(rules.layer_of(api) or "", []).append(api)
    parts = [f"{api_list(set(apis))} through {rules.layers[layer]['title']}" for layer, apis in by_layer.items()
             if layer]
    return "; ".join(parts)


def why_greyed(rules: Rules, rule: Rule, apis: frozenset[str] | None, values: dict[str, Any]) -> str:
    """Why a row doesn't apply: the game's APIs (when known), or a choice it depends on."""
    if apis:
        works = set(rule.apis) if rule.layer == "vkbasalt" else set(rule.mechanism)
        if not works & apis:
            if rule.layer == "vkbasalt":
                return f"{api_list(apis)}: vkBasalt works on Vulkan output only"
            if apis == {"d3d12"} and rule.group == "texture":
                return "Direct3D 12: vkd3d-proton has no texture filtering"
            return f"{api_list(apis)}: this setting is for {api_list(works)}"
    if rule.layer == "vkbasalt" and rule.effect and not rule.enables:
        chooser = next((r for r in rules.settings if rule.effect in r.selects.values()), None)
        if chooser is not None and chooser.selects.get(values.get(chooser.id, chooser.default)) != rule.effect:
            name = next(label(chooser, v) for v, e in chooser.selects.items() if e == rule.effect)
            return f"used when {chooser.title} is {name}"
    return ""


def rows(rules: Rules, own: dict[str, Any], inherited: dict[str, Any] | None, apis: frozenset[str] | None,
         game: bool) -> list[Row]:
    """The form for one scope. ``own``: the scope's file as read (invalid values included).
    ``inherited``: for a game, the defaults' valid values."""
    effective: dict[str, Any] = {}
    out = []
    pending = []
    for rule in rules.settings:
        stored = own.get(rule.id)
        problem = validate(rule, stored) if rule.id in own else None
        if rule.id in own and problem is None:
            value, source = stored, OWN
        elif inherited is not None and rule.id in inherited:
            value, source = inherited[rule.id], DEFAULTS
        else:
            value, source = rule.default, BUILTIN
        effective[rule.id] = value
        pending.append((rule, value, source, problem or "", stored if problem else None))
    for rule, value, source, problem, stored in pending:
        out.append(Row(rule, value, source, problem, stored, why_greyed(rules, rule, apis if game else None,
                                                                       effective)))
    return out


def unknown(rules: Rules, own: dict[str, Any]) -> list[str]:
    known = {r.id for r in rules.settings}
    return sorted(k for k in own if k not in known)


def help_text(rules: Rules, row: Row, game: bool) -> str:
    rule = row.rule
    lines = [rule.title, "", rule.help.get("what", "")]
    if rule.help.get("values"):
        lines += ["", rule.help["values"]]
    if rule.help.get("cost"):
        lines += ["", f"Cost: {rule.help['cost']}"]
    lines += ["", f"Refine's default: {label(rule, rule.default)}.", f"Applies to {applies_to(rules, rule)}."]
    if rule.big_picture == "skip":
        lines.append("Skipped in Big Picture, where Steam's quick menu handles it.")
    source = {OWN: "This game's own value." if game else "Your default.",
              DEFAULTS: "From your defaults.", BUILTIN: "Refine's default."}[row.source]
    lines += ["", source]
    if row.own:
        lines.append("Press U to use the default instead.")
    if row.problem:
        lines += ["", f"The file holds {row.stored!r}, which isn't allowed ({row.problem}). It's ignored until "
                      "you change it; press U to use the default."]
    if row.greyed:
        lines += ["", f"Greyed: {row.greyed}."]
    return "\n".join(lines)


def api_choices() -> list[tuple[str, str]]:
    return [(api, name) for api, name in API_NAMES.items()]
