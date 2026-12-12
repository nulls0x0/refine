# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""What each layer receives for one launch, and every skip with its reason.

Pure: the launcher gathers the inputs (values, APIs, library releases,
allowances, session, refresh rate) and writes out the result.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from refine.core import ranges
from refine.core.rules import Rule, Rules
from refine.core.validate import Problem

INFO, WARN, BAD = "info", "warn", "bad"   # a skip that's expected / turns the game amber / red
NO_API = "no graphics API recorded yet"

API_NAMES = {"d3d8": "Direct3D 8", "d3d9": "Direct3D 9", "d3d10": "Direct3D 10", "d3d11": "Direct3D 11",
             "d3d12": "Direct3D 12", "vulkan": "Vulkan", "opengl": "OpenGL"}


@dataclass(frozen=True)
class Library:
    """One layer's library in the game's Proton."""
    release: ranges.Release | None     # None: not known (``why`` says why)
    why: str = ""
    severity: str = WARN                # how a missing release counts
    outside: bool = False               # unknown, and counts as outside the range (an allowance lets it through)
    present: frozenset[str] | None = None   # option names the build lists; None: not checked


@dataclass(frozen=True)
class Inputs:
    values: dict[str, Any]                       # valid values: the game's over the defaults
    problems: list[Problem] = field(default_factory=list)   # invalid values and unknown names
    apis: frozenset[str] = frozenset()
    libraries: dict[str, Library] = field(default_factory=dict)   # layer -> library
    allowed: frozenset[str] = frozenset()        # layers this game may use outside their range
    big_picture: bool = False
    refresh: int | None = None                    # the display's refresh rate, if read
    bits: frozenset[int] = frozenset()           # the game's programs' bitness (from detection)
    vkbasalt_32: bool = False                     # the chosen vkBasalt copy has a 32-bit library
    assets: str = ""                              # the checkout's assets folder: shaders and LUTs


@dataclass(frozen=True)
class Applied:
    setting: str
    layer: str
    value: Any
    written: dict[str, str]          # mechanism -> text written


@dataclass(frozen=True)
class Skip:
    setting: str
    reason: str
    severity: str
    layer: str = ""


@dataclass
class Plan:
    dxvk_conf: dict[str, str] = field(default_factory=dict)
    env: dict[str, str] = field(default_factory=dict)
    vkbasalt_conf: dict[str, str] = field(default_factory=dict)
    applied: list[Applied] = field(default_factory=list)
    skipped: list[Skip] = field(default_factory=list)

    @property
    def worst(self) -> str:
        severities = {s.severity for s in self.skipped}
        return BAD if BAD in severities else WARN if WARN in severities else INFO


def text(value: Any) -> str:
    """A value as DXVK's config and the environment take it."""
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, float):
        return f"{value:.6f}".rstrip("0").rstrip(".") if value != int(value) else str(int(value))
    return str(value)


def api_list(apis: frozenset[str] | set[str]) -> str:
    order = list(API_NAMES)
    return ", ".join(API_NAMES.get(a, a) for a in sorted(apis, key=lambda a: (order.index(a) if a in order
                                                                              else len(order), a)))


def _library_skip(rule: Rule, layer: str, title: str, library: Library | None, allowed: bool) -> Skip | None:
    if library is None:
        return Skip(rule.id, f"this game has no {title}", INFO, layer)
    if library.release is None:
        if library.outside and allowed:
            return None
        return Skip(rule.id, library.why or f"{title}'s release isn't known", library.severity, layer)
    checked = rule.range[layer]
    if not ranges.contains(checked, library.release) and not allowed:
        return Skip(rule.id, f"{title} {ranges.show(library.release)} isn't a checked release ({checked}); "
                             "allow it for this game to apply anyway", BAD, layer)
    return None


def build(rules: Rules, inputs: Inputs) -> Plan:
    plan = Plan()
    for problem in inputs.problems:
        plan.skipped.append(Skip(problem.setting, f"invalid value skipped: {problem.message}", WARN))
    for rule in rules.settings:
        if rule.layer == "vkbasalt":
            continue
        value = inputs.values.get(rule.id, rule.default)
        if value == rule.unset_when:      # validated, so 0 is never False here
            continue
        if inputs.big_picture and rule.big_picture == "skip":
            plan.skipped.append(Skip(rule.id, "Big Picture: Steam's quick menu and gamescope handle this", INFO))
            continue
        if not inputs.apis:
            plan.skipped.append(Skip(rule.id, f"{NO_API}: launch the game once to detect it", WARN))
            continue
        covered = [api for api in sorted(inputs.apis) if api in rule.mechanism]
        if not covered:
            plan.skipped.append(Skip(rule.id, f"applies to {api_list(set(rule.mechanism))} only; this game used "
                                              f"{api_list(inputs.apis)}", INFO))
            continue
        if value == "display":
            if inputs.refresh is None:
                plan.skipped.append(Skip(rule.id, "the display's refresh rate couldn't be read, so no cap was set",
                                         WARN))
                continue
            value = inputs.refresh
        by_layer: dict[str, list[str]] = {}
        for api in covered:
            layer = rules.layer_of(api)
            if layer is not None:
                by_layer.setdefault(layer, []).append(api)
        for layer, apis in by_layer.items():
            title = rules.layers[layer]["title"]
            skip = _library_skip(rule, layer, title, inputs.libraries.get(layer), layer in inputs.allowed)
            if skip is not None:
                plan.skipped.append(skip)
                continue
            written: dict[str, str] = {}
            present = inputs.libraries[layer].present
            for mechanism in dict.fromkeys(rule.mechanism[api] for api in apis):   # D3D8 and D3D9 share keys
                if present is not None and mechanism not in present:
                    plan.skipped.append(Skip(rule.id, f"{mechanism} isn't in this {title} build any more", WARN,
                                             layer))
                    continue
                written[mechanism] = text(rule.encoded(mechanism, value))
            if not written:
                continue
            target = plan.dxvk_conf if layer == "dxvk" else plan.env
            target.update(written)
            plan.applied.append(Applied(rule.id, layer, value, written))
    _vkbasalt(rules, inputs, plan)
    return plan


def _vkbasalt_skip(rule: Rule, inputs: Inputs, title: str) -> Skip | None:
    """Why a vkBasalt setting can't apply to this launch, if it can't."""
    if inputs.big_picture and rule.big_picture == "skip":
        return Skip(rule.id, "Big Picture: Steam's quick menu and gamescope handle this", INFO)
    if not inputs.apis:
        return Skip(rule.id, f"{NO_API}: launch the game once to detect it", WARN)
    if not set(rule.apis) & inputs.apis:
        return Skip(rule.id, f"vkBasalt works on Proton games and native Vulkan games; this game used "
                             f"{api_list(inputs.apis)}", INFO)
    skip = _library_skip(rule, "vkbasalt", title, inputs.libraries.get("vkbasalt"), "vkbasalt" in inputs.allowed)
    if skip is not None:
        return skip
    if inputs.bits == {32} and not inputs.vkbasalt_32:
        return Skip(rule.id, "this game is 32-bit, and the vkBasalt it would use has no 32-bit library "
                             "(Ubuntu's vkbasalt is 64-bit only)", WARN, "vkbasalt")
    return None


def quoted(value: str) -> str | None:
    """A value as vkBasalt's config reads it: quoted, so spaces and # survive. None if it can't be."""
    return None if '"' in value or "\n" in value else f'"{value}"'


def _vkbasalt(rules: Rules, inputs: Inputs, plan: Plan) -> None:
    """vkBasalt's config: effects in Refine's fixed order (colour, anti-aliasing, sharpening), and their keys."""
    layer = rules.layers.get("vkbasalt")
    if layer is None:
        return
    title = layer["title"]
    settings = [r for r in rules.settings if r.layer == "vkbasalt"]
    unquotable = quoted(inputs.assets) is None
    on: dict[str, Rule] = {}
    for rule in settings:
        if not (rule.selects or rule.enables):
            continue
        value = inputs.values.get(rule.id, rule.default)
        if value == rule.unset_when:
            continue
        skip = _vkbasalt_skip(rule, inputs, title)
        if skip is None and unquotable:
            skip = Skip(rule.id, "Refine's folder path holds a quote mark, which vkBasalt's config can't hold",
                        WARN, "vkbasalt")
        if skip is not None:
            plan.skipped.append(skip)
            continue
        on.setdefault(rule.selects[value] if rule.selects else rule.effect, rule)
    if not on:
        return
    effects = [e for e in layer["order"] if e in on]
    conf: dict[str, str] = {"effects": ":".join(effects)}
    assets = inputs.assets.rstrip("/")
    for effect in effects:
        if effect in layer.get("reshade", {}):
            conf[effect] = quoted(f"{assets}/{layer['reshade'][effect]}") or ""
    if any(e in layer.get("reshade", {}) for e in effects):
        include = quoted(f"{assets}/{layer['include']}") or ""
        conf["reshadeIncludePath"] = include
        conf["reshadeTexturePath"] = include
    for rule in settings:
        if rule.selects:
            value = inputs.values.get(rule.id, rule.default)
            if on.get(rule.selects.get(value, "")) is rule:
                plan.applied.append(Applied(rule.id, "vkbasalt", value, {"effects": rule.selects[value]}))
            continue
        if rule.effect and rule.effect not in on:
            continue
        value = inputs.values.get(rule.id, rule.default)
        if rule.enables and value == rule.unset_when:
            continue
        if not rule.enables and rule.big_picture == "skip" and inputs.big_picture:
            continue        # its effect is off in Big Picture too, already reported
        written = quoted(f"{assets}/{rule.files[value]}") or "" if rule.files else text(value)
        conf[rule.key] = written
        plan.applied.append(Applied(rule.id, "vkbasalt", value, {rule.key: written}))
    conf["enableOnLaunch"] = "True"
    plan.vkbasalt_conf = conf


def vkbasalt_conf_text(plan: Plan) -> str:
    lines = ["# Written by Refine for this launch. Changes here are replaced at the next launch."]
    lines += [f"{key} = {value}" for key, value in plan.vkbasalt_conf.items()]
    return "\n".join(lines) + "\n"


def dxvk_conf_text(plan: Plan) -> str:
    lines = ["# Written by Refine for this launch. Changes here are replaced at the next launch."]
    lines += [f"{key} = {value}" for key, value in plan.dxvk_conf.items()]
    return "\n".join(lines) + "\n"
