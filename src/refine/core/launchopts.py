# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Steam launch options and Refine's launcher in them.

Steam runs a game's launch options through a shell, with ``%command%`` standing
for the game's own command. Without ``%command%``, Steam passes the options to
the game as arguments. Refine adds its launcher in front of ``%command%``:

    ""                      ->  "<run> %command%"
    "FOO=1 %command% -dx12" ->  "FOO=1 <run> %command% -dx12"
    "-dx12"                 ->  "<run> %command% -dx12"

``<run>`` is the checkout's ``refine-run``, quoted for the shell if its path
needs it. Any ``…/refine-run`` in front of ``%command%`` counts as Refine's,
so a launcher from a checkout that moved is still found and removed.
"""

from __future__ import annotations

import re
import shlex

COMMAND = "%command%"

# A refine-run path (bare, or quoted for the shell) followed by %command%.
_RUN = re.compile(r"""(?:'[^']*/refine-run'|"[^"]*/refine-run"|[^\s'"]*/refine-run)[ \t]+(?=%command%)""")

# Variables Refine sets at launch: any of these in the user's options is
# replaced while Refine applies that layer.
MANAGED = frozenset({
    "ENABLE_VKBASALT", "DISABLE_VKBASALT", "VKBASALT_CONFIG_FILE", "VKBASALT_LOG_FILE", "VKBASALT_LOG_LEVEL",
    "DXVK_CONFIG_FILE", "DXVK_CONFIG", "DXVK_LOG_LEVEL", "DXVK_LOG_PATH",
    "VKD3D_FRAME_RATE", "VKD3D_SWAPCHAIN_PRESENT_MODE", "VKD3D_SWAPCHAIN_LATENCY_FRAMES",
    "VKD3D_DEBUG", "VKD3D_LOG_FILE",
})

_ASSIGNMENT = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=")


def token(run_script: str) -> str:
    return shlex.quote(run_script)


def contains(options: str) -> bool:
    """Whether the options already start the game through a Refine launcher."""
    return _RUN.search(options) is not None


def add(options: str, run_script: str) -> str:
    """The options with Refine's launcher added. Unchanged if one is there already."""
    if contains(options):
        return options
    run = token(run_script)
    if not options.strip():
        return f"{run} {COMMAND}"
    if COMMAND in options:
        return options.replace(COMMAND, f"{run} {COMMAND}", 1)
    return f"{run} {COMMAND} {options}"


def runner(options: str) -> str | None:
    """The path of the Refine launcher in the options, unquoted, or None."""
    found = _RUN.search(options)
    if found is None:
        return None
    try:
        return shlex.split(found.group(0))[0]
    except (ValueError, IndexError):
        return found.group(0).strip()


def repoint(options: str, run_script: str) -> str:
    """The options with their Refine launcher named ``run_script`` instead, after the
    checkout moved; nothing else changes. Unchanged without one."""
    return _RUN.sub(lambda _: f"{token(run_script)} ", options, count=1)


def remove(options: str) -> str:
    """The options without Refine's launcher, taking out only its own text."""
    return _RUN.sub("", options, count=1)


def restore(current: str, original: str | None, run_script: str) -> tuple[str, bool]:
    """The options for turning a game off: ``(options, exact)``.

    ``exact`` is True when the original options come back byte for byte (they
    weren't changed in Steam since Refine added its launcher); otherwise only
    Refine's launcher is taken out of what's there now."""
    if original is not None and current == add(original, run_script):
        return original, True
    return remove(current), False


def managed_variables(options: str) -> list[str]:
    """Names of variables Refine manages that the options assign before ``%command%``."""
    head = options.split(COMMAND, 1)[0] if COMMAND in options else ""
    try:
        words = shlex.split(head)
    except ValueError:
        words = head.split()
    found = []
    for word in words:
        match = _ASSIGNMENT.match(word)
        if match and match.group(1) in MANAGED and match.group(1) not in found:
            found.append(match.group(1))
    return found
