# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Which vkd3d-proton release a build follows, from vkd3d-proton's public GitHub repository.

Valve's builds embed only a commit hash. The repository's ``vX.Y[.Z]`` tags,
newest first, are compared with that commit until one says ``ahead`` or
``identical``: that tag's release is the build's. A tag on a side branch says
``diverged`` and is passed over. A 404 or 422 means the commit isn't in
vkd3d-proton's history. Only the commit hash is sent.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from refine.core.ranges import Release

API = "https://api.github.com/repos/HansKristian-Work/vkd3d-proton"
TAG = re.compile(r"^v(\d+)\.(\d+)(?:\.(\d+))?$")
TIMEOUT = 10.0
MAX_TAGS = 8           # compare at most this many release tags, newest first

Fetch = Callable[[str], tuple[int, Any]]     # url -> (HTTP status, parsed JSON or None)


def fetch(url: str) -> tuple[int, Any]:
    request = urllib.request.Request(url, headers={  # noqa: S310  (a fixed https URL)
        "Accept": "application/vnd.github+json", "User-Agent": "refine", "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:  # noqa: S310
            return response.status, json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, None


@dataclass(frozen=True)
class Answer:
    release: Release | None     # the release the build follows
    missing: bool = False       # the commit isn't in vkd3d-proton's history
    error: str = ""             # the lookup failed (offline, rate limit): try again later
    detail: str = ""            # e.g. "102 commits after v3.1"


def release_tags(tags: list[dict[str, Any]]) -> list[tuple[Release, str]]:
    out = []
    for tag in tags:
        match = TAG.match(str(tag.get("name", "")))
        if match:
            out.append((tuple(int(p) for p in match.groups() if p is not None), tag["name"]))
    return sorted(out, reverse=True)


def lookup(commit: str, get: Fetch = fetch) -> Answer:
    if not re.fullmatch(r"[0-9a-f]{7,40}", commit):
        return Answer(None, error=f"{commit!r} isn't a commit hash")
    try:
        status, tags = get(f"{API}/tags?per_page=100")
        if status != 200 or not isinstance(tags, list):
            return Answer(None, error=f"GitHub answered {status} for the tag list")
        for release, name in release_tags(tags)[:MAX_TAGS]:
            status, data = get(f"{API}/compare/{name}...{commit}?per_page=1")
            if status in (404, 422):
                return Answer(None, missing=True, detail=f"GitHub doesn't know commit {commit[:9]}")
            if status != 200 or not isinstance(data, dict):
                return Answer(None, error=f"GitHub answered {status} comparing with {name}")
            state = data.get("status")
            if state == "identical":
                return Answer(release, detail=f"tagged {name}")
            if state == "ahead":
                return Answer(release, detail=f"{data.get('ahead_by', '?')} commits after {name}")
        return Answer(None, missing=True, detail=f"no release tag is an ancestor of {commit[:9]}")
    except (OSError, ValueError) as exc:
        return Answer(None, error=f"{type(exc).__name__}: {exc}")
