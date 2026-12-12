# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""A launch report as the report screen shows it. Pure."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from refine.core.plan import API_NAMES

OUTCOMES = {"applied": "applied", "skipped": "some settings skipped", "detect": "launch to detect",
            "detected": "detected its APIs", "without-refine": "ran without Refine"}
LAYERS = {"dxvk": "DXVK", "vkd3d": "vkd3d-proton", "vkbasalt": "vkBasalt"}


def when(stamp: str) -> str:
    try:
        return datetime.fromisoformat(stamp).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return str(stamp)


def summary(report: dict[str, Any]) -> str:
    """One line for the list: when, session, outcome."""
    session = "Big Picture" if report.get("session") == "big-picture" else "desktop"
    return f"{when(report.get('started', ''))}  {session}  {OUTCOMES.get(report.get('outcome', ''), '?')}"


def _value(value: Any) -> str:
    if isinstance(value, bool):
        return "on" if value else "off"
    return str(value)


def details(report: dict[str, Any]) -> str:
    lines = [summary(report)]
    if report.get("error"):
        lines += ["", f"The game started without Refine: {report['error']}"]
    lines += ["", f"Proton: {report.get('proton') or 'none (a native game)'}"]
    for layer, info in sorted(report.get("libraries", {}).items()):
        if not isinstance(info, dict):
            continue
        release = info.get("release") or "release not known"
        build = f" ({info['build']})" if info.get("build") else ""
        note = f": {info['note']}" if info.get("note") else ""
        lines.append(f"{LAYERS.get(layer, layer)}: {release}{build}{note}")
    for name, key in (("DXVK used", "dxvk_used"), ("vkd3d-proton used", "vkd3d_used")):
        if report.get(key):
            lines.append(f"{name}: {report[key]}")
    apis = ", ".join(API_NAMES.get(a, a) for a in report.get("apis", [])) or "not known yet"
    lines += ["", f"APIs: {apis}" + (" (set by hand)" if report.get("apis_by_hand") else "")]
    for api, evidence in sorted(report.get("detected", {}).items()):
        lines.append(f"  found {API_NAMES.get(api, api)}: {evidence}")
    if report.get("vkbasalt"):
        lines.append(f"vkBasalt planned: {report['vkbasalt'].get('copy', '')}")
    for program in report.get("programs", []):
        if isinstance(program, dict):
            bits = "/".join(f"{b}-bit" for b in program.get("bits", [])) or "bitness not seen"
            loaded = ", ".join(program.get("vkbasalt", [])) or "no vkBasalt"
            lines.append(f"  {program.get('name', '?')}: {bits}, {loaded}")
    applied = [a for a in report.get("applied", []) if isinstance(a, dict)]
    lines += ["", f"Applied ({len(applied)}):" if applied else "Applied: nothing"]
    lines += [f"  {a.get('setting')} = {_value(a.get('value'))} ({LAYERS.get(a.get('layer', ''), a.get('layer'))})"
              for a in applied]
    skipped = [s for s in report.get("skipped", []) if isinstance(s, dict)]
    if skipped:
        lines += ["", f"Skipped ({len(skipped)}):"]
        marks = {"bad": "✗", "warn": "!", "info": "·"}
        lines += [f"  {marks.get(s.get('severity', ''), '·')} {s.get('setting')}: {s.get('reason')}" for s in skipped]
    if report.get("replaced"):
        lines += ["", "Replaced from your launch options: " + ", ".join(report["replaced"])]
    if report.get("notes"):
        lines += ["", *report["notes"]]
    return "\n".join(lines)


def allowances_needed(report: dict[str, Any] | None) -> dict[str, str]:
    """Layers the last launch refused as outside their checked range: layer -> the reason."""
    out: dict[str, str] = {}
    for skip in (report or {}).get("skipped", []):
        if isinstance(skip, dict) and skip.get("severity") == "bad" and skip.get("layer") \
                and "allow it for this game" in str(skip.get("reason", "")):
            out.setdefault(skip["layer"], str(skip["reason"]))
    return out
