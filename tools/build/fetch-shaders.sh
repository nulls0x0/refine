#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
# Fetch the vendored shaders at their pinned commits and check each file's hash
# (bundled, never downloaded at run time).
# Run from the checkout: tools/build/fetch-shaders.sh. assets/SOURCES.md records the same pins.
set -euo pipefail
cd "$(dirname "$0")/../.."

SWEETFX=93ddf39b357f5da534ed6d34ba4ec8cc7dcfa361     # CeeJayDK/SweetFX, MIT
RESHADE=fd0022170615ce0d8162d219bff07232fa6dd84f     # crosire/reshade-shaders (slim), ReShade.fxh is CC0

fetch() {   # url, destination, sha256
    local tmp
    tmp=$(mktemp)
    curl -fsSL --retry 2 -o "$tmp" "$1"
    if ! echo "$3  $tmp" | sha256sum -c --status; then
        echo "fetch-shaders: $1 doesn't match its pinned hash" >&2
        rm -f "$tmp"
        exit 1
    fi
    mkdir -p "$(dirname "$2")"
    mv "$tmp" "$2"
    chmod 644 "$2"
    echo "fetched $2"
}

base=https://raw.githubusercontent.com
fetch "$base/CeeJayDK/SweetFX/$SWEETFX/Shaders/SweetFX/Vibrance.fx" assets/shaders/sweetfx/Vibrance.fx \
    b9189a28ca4a645a0e188f8396c81889d217e3c706e8900dfe6594d43e7c33eb
fetch "$base/CeeJayDK/SweetFX/$SWEETFX/Shaders/SweetFX/Curves.fx" assets/shaders/sweetfx/Curves.fx \
    8368029d2254856505abf7dd789342024465403da49434dd776c6d1af4079a98
fetch "$base/CeeJayDK/SweetFX/$SWEETFX/LICENSE" assets/shaders/sweetfx/LICENSE \
    9b2e0b3ff53493f211e39390947716cd16ee559303dac0713ad4b12228dbce51
fetch "$base/crosire/reshade-shaders/$RESHADE/Shaders/ReShade.fxh" assets/shaders/include/ReShade.fxh \
    6dabfbbaf968c3871905d2ea17f96572ff7b1cec01310b5d0e5252b66b30174f
