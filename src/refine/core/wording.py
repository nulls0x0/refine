# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""What the two apps, the terminal's and KDE's, say in the same words. Pure."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from refine.core import project, reportview
from refine.core.gamestatus import BAD, OK, WARN, Status
from refine.core.plan import api_list
from refine.core.platform import Problem

# The GPL's "Appropriate Legal Notices" (section 5(d)): a changed Refine that is passed on must keep showing
# them, in both apps.
LICENCE_FILE = Path(__file__).resolve().parents[3] / "LICENSE"   # in Refine's folder, beside README.md
ABOUT_REFINE = ("About Refine",
                "Refine\nCopyright (C) 2026 nulls0x0\n\n"
                "Refine is free software: you can redistribute it and/or modify it under the terms of the GNU "
                "General Public License as published by the Free Software Foundation, either version 3 of the "
                "License, or (at your option) any later version.\n\n"
                "Refine is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even "
                "the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General "
                "Public License for more details.\n\n"
                "Some of the shaders it bundles are under their own licences: see assets/SOURCES.md.\n\n"
                f"The licence: {LICENCE_FILE}, or https://www.gnu.org/licenses/gpl-3.0.html\n"
                f"Source code: {project.web(project.REPO)}")


def problems_text(problems: list[Problem]) -> str:
    lines = []
    for problem in problems:
        lines += [problem.what, f"  {problem.why}", ""]
    lines.append("Refine hasn't changed anything.")
    return "\n".join(lines)


# The game list
def list_line(epic: bool, account: str, any_games: bool, any_shown: bool, name_filter: str, steam_open: bool) -> str:
    """The line above the list. ``account``: the Steam account's name, when there's only one."""
    who = f"Steam account: {account}. " if account and not epic else ""
    if not any_games and epic:
        return "No Epic games found. Install a game with Epic's launcher, then come back."
    if not any_games:
        return "No Steam games found. Install a game in Steam, or add a non-Steam game, then come back."
    if not any_shown:
        return f"No game's name holds “{name_filter}”. Escape clears the filter."
    if steam_open and not epic:
        return who + "Steam is open: turning games on or off waits until it closes."
    return who + "Space turns the selected game on or off; Enter opens its settings."


def replaced_text(name: str, variables: list[str]) -> str:
    return (f"{name}'s launch options set {', '.join(variables)}. While Refine applies settings for that layer, "
            "its own values replace these at launch, and the launch report says so. Your launch options stay as "
            "they are, so turning the game off in Refine brings your own setup back.")


def anticheat_text(name: str, anticheat: str) -> str:
    return (f"{name} is guarded by {anticheat}. Refine doesn't know whether it allows vkBasalt's filters, and that "
            "can change with any update. (They worked in Fortnite, with Easy Anti-Cheat, when tested.) It could "
            "stop the game, kick you from a match, or ban your account. If it ever complains, turn the game "
            "off here.")


def repair_question(name: str, epic: bool) -> tuple[str, str]:
    """Title and text, for a game whose connection to Refine was removed."""
    if epic:
        return (f"Add Refine's hook back for {name}?",
                "The file that connects Refine to games from Epic's launcher was removed or replaced, so Refine's "
                "settings no longer reach the game. Add it back, or leave the game off in Refine.")
    return (f"Add refine-run back to {name}?",
            "Refine's launcher was taken out of this game's launch options in Steam, so Refine's settings no "
            "longer reach it. Add it back, or leave the game off in Refine.")


# A game's settings, or the defaults
def about(launcher: str, problem: str, unknown: list[str], status: Status | None = None, found: Any = None,
          last: dict[str, Any] | None = None) -> list[tuple[str, str]]:
    """The lines above the form, each with OK, WARN or BAD. ``problem`` and ``unknown``: the file's. For a game,
    its ``status``, what ``settings.load`` found, and its last launch report."""
    lines = []
    if problem:
        lines.append((BAD, f"This file can't be read: {problem}. Refine won't change it until it's fixed."))
    if unknown:
        lines.append((WARN, f"The file holds settings Refine doesn't know: {', '.join(unknown)}. "
                            "Press X to remove them."))
    if status is None:
        return [*lines, (OK, f"Each {launcher} game uses these unless it has its own value.")]
    lines.append((OK, f"{status.text[0].upper()}{status.text[1:]}." if status.on else
                  "Refine is off for this game: Space on the game list turns it on."))
    if found.by_hand is not None:
        lines.append((OK, f"APIs: {api_list(found.by_hand) or 'none'}, set by hand (P to change or clear)"))
    elif found.detected:
        lines.append((OK, f"APIs: {api_list(found.detected)}, detected (P to set by hand)"))
    else:
        lines.append((OK, "APIs: not detected yet; launch the game once (P to set by hand)"))
    layers = reportview.LAYERS
    needed = set(reportview.allowances_needed(last)) - set(found.allowed)
    if found.allowed:
        lines.append((OK, "Allowed outside its checked range: "
                          + ", ".join(layers.get(x, x) for x in sorted(found.allowed)) + " (L to undo)"))
    if needed:
        lines.append((BAD, ", ".join(layers.get(x, x) for x in sorted(needed))
                      + " isn't a checked release: L to allow it for this game"))
    if last is not None:
        lines.append((OK, f"Last launch: {reportview.summary(last)} (R for reports)"))
    return lines


def unknown_question(names: list[str]) -> tuple[str, str]:
    return ("Remove settings Refine doesn't know?",
            f"These names in the file aren't settings Refine knows, so they do nothing: {', '.join(names)}.")


def allow_question(game: str, layer: str, reason: str) -> tuple[str, str]:
    return (f"Allow this {reportview.LAYERS.get(layer, layer)} for {game}?",
            f"{reason[0].upper()}{reason[1:]}.\n\nRefine checks each setting against the releases it was "
            "made for. A release outside that range may have renamed or changed an option, so a setting "
            "might do nothing or something different. Allow it only for this game, and only if you're "
            "happy to check the result. You can undo this here at any time.")


def stop_allowing_question(game: str, layer: str) -> tuple[str, str]:
    return (f"Stop allowing {reportview.LAYERS.get(layer, layer)} for {game}?",
            "Settings for it will be skipped again while its release is outside the checked range.")


def apis_text(detected: frozenset[str]) -> str:
    return (f"Detected: {api_list(detected) if detected else 'nothing yet'}. APIs set here replace detection until "
            "you go back to it. Settings apply only to the APIs listed.")
