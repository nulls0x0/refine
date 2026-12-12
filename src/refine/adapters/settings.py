# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""A game's settings as the launcher and the app read them."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from refine.adapters.store import Store
from refine.core.paths import EPIC, Paths
from refine.core.rules import Rules
from refine.core.validate import Problem, validate, validate_values

KNOWN_APIS = ("d3d8", "d3d9", "d3d10", "d3d11", "d3d12", "vulkan", "opengl")


@dataclass
class GameSettings:
    values: dict[str, Any] = field(default_factory=dict)        # valid: the game's over the defaults
    problems: list[Problem] = field(default_factory=list)
    detected: frozenset[str] = frozenset()
    by_hand: frozenset[str] | None = None                        # None: detection decides
    allowed: frozenset[str] = frozenset()
    bits: frozenset[int] = frozenset()                           # the game's programs, from detection

    @property
    def apis(self) -> frozenset[str]:
        return self.detected if self.by_hand is None else self.by_hand


def _values(table: dict[str, Any]) -> dict[str, Any]:
    values = table.get("values", {})
    return values if isinstance(values, dict) else {}


def load(store: Store, paths: Paths, rules: Rules, game_id: str) -> GameSettings:
    out = GameSettings()
    merged: dict[str, Any] = {}
    game: dict[str, Any] = {}
    for path in (paths.defaults_for(game_id), paths.games_config / f"{game_id}.toml"):
        loaded = store.read(path)
        if loaded.problem:
            out.problems.append(Problem(path.name, loaded.problem))
        merged.update(_values(loaded.data))
        game = loaded.data
    out.values, problems = validate_values(rules.by_id(), merged)
    out.problems += problems
    by_hand = game.get("apis_by_hand")
    if isinstance(by_hand, list):
        out.by_hand = frozenset(a for a in by_hand if a in KNOWN_APIS)
    allow = game.get("allow", {})
    out.allowed = frozenset(k for k, v in allow.items() if v is True) if isinstance(allow, dict) else frozenset()
    state = store.read(paths.games_state / f"{game_id}.toml").data
    apis = state.get("apis", {})
    out.detected = frozenset(a for a in apis if a in KNOWN_APIS) if isinstance(apis, dict) else frozenset()
    programs = state.get("programs", [])
    out.bits = frozenset(b for p in programs if isinstance(p, dict) for b in p.get("bits", []) if b in (32, 64)) \
        if isinstance(programs, list) else frozenset()
    return out


def set_allowed(store: Store, paths: Paths, game_id: str, layer: str, allowed: bool) -> None:
    """Allow (or stop allowing) a game to use a library release outside its checked range."""
    path = paths.games_config / f"{game_id}.toml"
    data = store.read(path).data
    allow = dict(data.get("allow", {})) if isinstance(data.get("allow"), dict) else {}
    if allowed:
        allow[layer] = True
    else:
        allow.pop(layer, None)
    if allow:
        data["allow"] = allow
    else:
        data.pop("allow", None)
    store.write(path, data)


@dataclass
class Scope:
    """One settings file as the form edits it: a game's, or the defaults for Steam's games
    (``game`` None) or Epic's (``EPIC``)."""
    game: str | None
    own: dict[str, Any] = field(default_factory=dict)      # [values] as found, invalid ones included
    data: dict[str, Any] = field(default_factory=dict)     # the whole file
    problem: str = ""                                      # the file can't be read


def scope_path(paths: Paths, game: str | None) -> Path:
    return paths.defaults_for(game) if game in (None, EPIC) else paths.games_config / f"{game}.toml"


def read_scope(store: Store, paths: Paths, game: str | None) -> Scope:
    loaded = store.read(scope_path(paths, game))
    return Scope(game, dict(_values(loaded.data)), loaded.data, loaded.problem)


def defaults_values(store: Store, paths: Paths, rules: Rules, game: str) -> dict[str, Any]:
    """The valid values a game inherits from its launcher's defaults."""
    good, _ = validate_values(rules.by_id(), _values(store.read(paths.defaults_for(game)).data))
    return good


class InvalidValue(ValueError):
    pass


def save_value(store: Store, paths: Paths, rules: Rules, game: str | None, setting: str, value: Any) -> None:
    """Set one value, checked first: no route around the form can save a bad value.
    Other entries, even invalid or unknown ones, are kept as they are until the user acts on them."""
    rule = rules.by_id().get(setting)
    if rule is None:
        raise InvalidValue(f"{setting} isn't a setting Refine knows")
    problem = validate(rule, value)
    if problem is not None:
        raise InvalidValue(f"{value!r} isn't allowed for {rule.title}: {problem}")
    path = scope_path(paths, game)
    data = store.read(path).data
    values = dict(_values(data))
    values[setting] = value
    data["values"] = values
    store.write(path, data)


def use_default(store: Store, paths: Paths, game: str | None, settings: list[str]) -> None:
    """Take values out of the file, so the default applies (also how unknown names are removed)."""
    path = scope_path(paths, game)
    data = store.read(path).data
    values = {k: v for k, v in _values(data).items() if k not in settings}
    if values:
        data["values"] = values
    else:
        data.pop("values", None)
    store.write(path, data)


def set_apis_by_hand(store: Store, paths: Paths, game: str, apis: list[str] | None) -> None:
    """Hand-set APIs replace detection until cleared (None)."""
    path = scope_path(paths, game)
    data = store.read(path).data
    if apis is None:
        data.pop("apis_by_hand", None)
    else:
        data["apis_by_hand"] = [a for a in KNOWN_APIS if a in apis]
    store.write(path, data)
