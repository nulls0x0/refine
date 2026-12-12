# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""The rules table, ``data/rules.toml``, loaded into checked objects."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from refine.core import datafiles, ranges

CONTROLS = ("slider", "choice", "switch")
ALL_APIS = ("d3d8", "d3d9", "d3d10", "d3d11", "d3d12")
VKBASALT_APIS = (*ALL_APIS, "vulkan")


class RulesError(ValueError):
    """The table itself is wrong: a bug in Refine's data, caught by the tests."""


@dataclass(frozen=True)
class Rule:
    id: str
    group: str
    title: str
    control: str
    default: Any
    big_picture: str                     # "apply" or "skip"
    range: dict[str, str]                # layer -> range text
    mechanism: dict[str, str] = field(default_factory=dict)   # api -> DXVK key or vkd3d-proton variable
    unset_when: Any = None               # the value that writes nothing (None: always written when it applies)
    # vkBasalt settings: one config key, written while its effect is on
    layer: str = ""                      # "vkbasalt"; empty: per API, from the mechanism
    apis: tuple[str, ...] = ()           # vkBasalt: the APIs it works with
    key: str = ""                        # vkBasalt.conf key
    effect: str = ""                     # the effect this value belongs to ("" with a key: always written)
    enables: bool = False                # a value other than unset_when turns the effect on
    selects: dict[str, str] = field(default_factory=dict)   # a choice that picks an effect: value -> effect
    files: dict[str, str] = field(default_factory=dict)     # value -> file under assets/
    encode: dict[str, dict[str, Any]] = field(default_factory=dict)
    choices: tuple[Any, ...] = ()
    labels: tuple[str, ...] = ()
    number: dict[str, Any] | None = None
    min: float | None = None
    max: float | None = None
    step: float | None = None
    precision: int = 0
    help: dict[str, str] = field(default_factory=dict)

    def encoded(self, mechanism: str, value: Any) -> Any:
        table = self.encode.get(mechanism, {})
        key = str(value).lower() if isinstance(value, bool) else str(value)
        return table.get(key, value)


@dataclass(frozen=True)
class Rules:
    settings: tuple[Rule, ...]
    layers: dict[str, dict[str, Any]]

    def by_id(self) -> dict[str, Rule]:
        return {rule.id: rule for rule in self.settings}

    def layer_of(self, api: str) -> str | None:
        return next((name for name, layer in self.layers.items() if api in layer["apis"]), None)


def build(table: dict[str, Any]) -> Rules:
    layers = table.get("layers", {})
    seen: set[str] = set()
    out = []
    for raw in table.get("setting", []):
        raw = dict(raw)
        rid = raw.get("id", "?")
        if rid in seen:
            raise RulesError(f"{rid} appears twice")
        seen.add(rid)
        if raw.get("control") not in CONTROLS:
            raise RulesError(f"{rid}: control must be one of {CONTROLS}")
        if raw.get("big_picture") not in ("apply", "skip"):
            raise RulesError(f"{rid}: big_picture must be apply or skip")
        for api in raw.get("mechanism", {}):
            if api not in ALL_APIS:
                raise RulesError(f"{rid}: unknown API {api}")
            layer = next((n for n, lay in layers.items() if api in lay["apis"]), None)
            if layer is None or layer not in raw.get("range", {}):
                raise RulesError(f"{rid}: no checked range for {api}'s layer")
        for text in raw.get("range", {}).values():
            ranges.parse(text)
        if raw.get("layer", "") not in ("", "vkbasalt"):
            raise RulesError(f"{rid}: layer must be vkbasalt or left out")
        if raw.get("layer") == "vkbasalt":
            if raw.get("mechanism") or not raw.get("apis") or "vkbasalt" not in raw.get("range", {}):
                raise RulesError(f"{rid}: a vkBasalt setting has apis and a vkbasalt range, and no mechanism")
            if any(a not in VKBASALT_APIS for a in raw["apis"]):
                raise RulesError(f"{rid}: unknown API in apis")
            if not (raw.get("key") or raw.get("selects")):
                raise RulesError(f"{rid}: a vkBasalt setting writes a key or selects an effect")
            order = layers.get("vkbasalt", {}).get("order", [])
            for effect in [raw.get("effect", ""), *raw.get("selects", {}).values()]:
                if effect and effect not in order:
                    raise RulesError(f"{rid}: effect {effect} isn't in the vkBasalt order")
        elif not raw.get("mechanism"):
            raise RulesError(f"{rid}: no mechanism")
        for key in ("choices", "labels", "apis"):
            raw[key] = tuple(raw.get(key, ()))
        if raw["control"] == "choice" and len(raw["labels"]) != len(raw["choices"]):
            raise RulesError(f"{rid}: one label per choice")
        try:
            out.append(Rule(**raw))
        except TypeError as exc:
            raise RulesError(f"{rid}: {exc}") from exc
    return Rules(tuple(out), layers)


def load() -> Rules:
    return build(datafiles.load("rules"))
