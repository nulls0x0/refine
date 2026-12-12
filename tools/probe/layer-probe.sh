#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
# The vkBasalt loading checks, re-runnable on any machine.
#
#   tools/probe/layer-probe.sh [GE-Proton folder] [Steam Linux Runtime folder]
#
# Runs vulkaninfo with the loader's layer log, inside the Steam Linux Runtime
# Proton uses and on the host, with the environment Refine sets, and checks that
# the only vkBasalt inserted is VK_LAYER_REFINE_vkbasalt from the chosen copy.
# Changes nothing on the system: manifests and logs go in a temporary folder,
# kept when a check fails. Exit status: 0 when every check that could run passed.
set -u
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
python="$root/.venv/bin/python"
steam="$HOME/.steam/steam"

ge=${1:-$(ls -d "$steam"/compatibilitytools.d/GE-Proton* 2>/dev/null | sort -V | tail -1)}
[ -n "$ge" ] && ge=$(realpath "$ge")    # the runtime and the kernel show resolved paths
runtime=${2:-$(ls -d "$steam"/steamapps/common/SteamLinuxRuntime_4 2>/dev/null | head -1)}
work=$(mktemp -d "${TMPDIR:-/tmp}/refine-layer-probe.XXXXXX")
failed=0 passed=0 skipped=0

command -v vulkaninfo >/dev/null || { echo "vulkaninfo is missing: sudo apt install vulkan-tools"; exit 2; }
[ -x "$python" ] || { echo "Run ./refine once first, to build Refine's .venv."; exit 2; }

result() {  # name, PASS/FAIL/SKIP, detail
    printf '%-4s  %s%s\n' "$2" "$1" "${3:+: $3}"
    case $2 in PASS) passed=$((passed + 1)) ;; FAIL) failed=$((failed + 1)) ;; *) skipped=$((skipped + 1)) ;; esac
}

inserted() {  # the vkBasalt layers the loader inserted, one "name (library)" a line
    grep -E 'Insert instance layer' "$1" | grep -iE 'basalt|refine' | sed -E 's/.*layer "([^"]+)" \((.*)\).*/\1 (\2)/' | sort -u
}

expect_only_refine() {  # name, log, a pattern the library path must match
    local found
    found=$(inserted "$2")
    if [ "$(printf '%s\n' "$found" | grep -c .)" = 1 ] && printf '%s' "$found" | grep -qE "^VK_LAYER_REFINE_vkbasalt \($3"; then
        result "$1" PASS "$found"
    else
        result "$1" FAIL "${found:-no vkBasalt inserted} (log: $2)"
    fi
}

run_in() {  # log, then the environment and command; in the runtime
    local log=$1; shift
    timeout 180 env VK_LOADER_DEBUG=layer "$@" > "$log" 2>&1
}

echo "Refine layer probe: ${ge:-no GE-Proton}, ${runtime:-no Steam Linux Runtime}"
echo

if "$python" -I "$here/manifest.py" ubuntu - "$work/ubuntu" > "$work/ubuntu.txt"; then ubuntu=1; else ubuntu=0; fi
if [ -n "$ge" ] && "$python" -I "$here/manifest.py" ge "$ge" "$work/ge" > "$work/ge.txt"; then has_ge=1; else has_ge=0; fi
base=(DISABLE_VKBASALT=1 REFINE_VKBASALT=1)

# On the host, as for a native Vulkan game.
if [ $ubuntu = 1 ]; then
    run_in "$work/host-ubuntu.log" "${base[@]}" VK_ADD_IMPLICIT_LAYER_PATH="$work/ubuntu" vulkaninfo --summary
    expect_only_refine "host, Ubuntu's copy" "$work/host-ubuntu.log" "/usr/lib/x86_64-linux-gnu/vkbasalt/"
else
    result "host, Ubuntu's copy" SKIP "$(cat "$work/ubuntu.txt")"
fi

if [ -z "$runtime" ] || [ ! -x "$runtime/run" ]; then
    result "in the Steam Linux Runtime" SKIP "no SteamLinuxRuntime_4 (install a Proton game to get it)"
else
    run=("$runtime/run" --)
    # Without Refine: which copy the stock manifests give (for the record; not a check).
    run_in "$work/stock.log" ENABLE_VKBASALT=1 "${run[@]}" vulkaninfo --summary
    echo "info  stock ENABLE_VKBASALT=1 in the runtime: $(inserted "$work/stock.log" | tr '\n' ' ')"
    if [ $ubuntu = 1 ]; then
        run_in "$work/runtime-ubuntu.log" "${base[@]}" VK_ADD_IMPLICIT_LAYER_PATH="$work/ubuntu" "${run[@]}" vulkaninfo --summary
        expect_only_refine "runtime, Ubuntu's copy (Proton Experimental)" "$work/runtime-ubuntu.log" "/run/host/usr/lib/x86_64-linux-gnu/vkbasalt/"
    else
        result "runtime, Ubuntu's copy" SKIP "$(cat "$work/ubuntu.txt")"
    fi
    if [ $has_ge = 1 ]; then
        run_in "$work/runtime-ge.log" "${base[@]}" VK_ADD_IMPLICIT_LAYER_PATH="$work/ge" "${run[@]}" vulkaninfo --summary
        expect_only_refine "runtime, GE-Proton's copy" "$work/runtime-ge.log" "$ge/files/lib/x86_64-linux-gnu/"
        # The user's own ENABLE_VKBASALT=1, and GE-Proton's own layer path, as GE-Proton adds it.
        run_in "$work/runtime-ge-user.log" ENABLE_VKBASALT=1 "${base[@]}" VK_ADD_IMPLICIT_LAYER_PATH="$work/ge" GE="$ge/files" \
            "${run[@]}" sh -c 'export VK_IMPLICIT_LAYER_PATH="$VK_IMPLICIT_LAYER_PATH:$GE/share/vkbasalt/implicit_layer.d"; exec vulkaninfo --summary'
        expect_only_refine "runtime, GE-Proton's copy over the user's ENABLE_VKBASALT=1" "$work/runtime-ge-user.log" "$ge/files/lib/x86_64-linux-gnu/"
    else
        result "runtime, GE-Proton's copy" SKIP "${ge:+$(cat "$work/ge.txt")}${ge:-no GE-Proton installed}"
    fi
fi

echo
echo "$passed passed, $failed failed, $skipped skipped"
if [ $failed = 0 ]; then rm -rf "$work"; else echo "Logs kept in $work"; fi
[ $failed = 0 ]
