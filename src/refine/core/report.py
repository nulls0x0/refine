# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""The launch report: what one launch found, applied and skipped."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from typing import Any

from refine.core.plan import BAD, INFO, NO_API, WARN, Plan

OUTCOMES = ("applied", "skipped", "detect", "detected", "without-refine")


@dataclass
class Report:
    game: str
    started: str                         # ISO time
    session: str = "desktop"             # "desktop" or "big-picture"
    proton: str = ""                     # the Proton's release, "" for a native game
    libraries: dict[str, dict[str, Any]] = field(default_factory=dict)
    apis: list[str] = field(default_factory=list)
    apis_by_hand: bool = False
    applied: list[dict[str, Any]] = field(default_factory=list)
    skipped: list[dict[str, Any]] = field(default_factory=list)
    replaced: list[str] = field(default_factory=list)       # variables from the user's launch options replaced
    vkbasalt: dict[str, Any] = field(default_factory=dict)  # the copy planned: title, libraries, release
    detected: dict[str, str] = field(default_factory=dict)  # API -> evidence, from this launch
    programs: list[dict[str, Any]] = field(default_factory=list)
    dxvk_used: str = ""                  # the DXVK build named in its logs
    vkd3d_used: str = ""
    notes: list[str] = field(default_factory=list)
    error: str = ""                      # set when the game started without Refine
    exit_status: int | None = None
    ended: str = ""
    process: dict[str, Any] = field(default_factory=dict)   # an Epic launch's Proton, until its logs are read

    @property
    def outcome(self) -> str:
        if self.error:
            return "without-refine"
        severities = {s["severity"] for s in self.skipped}
        waiting = any(s["reason"].startswith(NO_API) for s in self.skipped)
        if waiting:
            return "detected" if self.detected else "detect"
        return "skipped" if severities & {WARN, BAD} else "applied"

    def worst(self) -> str:
        if self.error:
            return BAD
        severities = {s["severity"] for s in self.skipped}
        return BAD if BAD in severities else WARN if WARN in severities else INFO

    @classmethod
    def from_toml(cls, data: dict[str, Any]) -> Report:
        return cls(**{"game": "", "started": ""} | {f.name: data[f.name] for f in fields(cls) if f.name in data})

    def to_toml(self) -> dict[str, Any]:
        data = {k: v for k, v in asdict(self).items() if v not in ("", None, [], {})}
        data["outcome"] = self.outcome
        data["worst"] = self.worst()
        return data


def add_plan(report: Report, plan: Plan) -> None:
    report.applied = [{"setting": a.setting, "layer": a.layer, "value": a.value, "written": a.written}
                      for a in plan.applied]
    report.skipped = [{"setting": s.setting, "reason": s.reason, "severity": s.severity,
                       **({"layer": s.layer} if s.layer else {})} for s in plan.skipped]
