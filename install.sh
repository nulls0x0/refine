#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
# Refine installer. On a computer set up with Respec, as your own user:
#
#     curl -fsSL https://raw.githubusercontent.com/nulls0x0/refine/main/install.sh | bash
#
# Installs the Ubuntu packages Refine needs (the PACKAGES below) when any is
# missing, downloads Refine into /opt/refine, owned by root as Respec's own
# folder is, builds its Python environment there, then starts it; Refine adds
# itself to the Start menu on its first start. Refine is a rolling release:
# this takes the newest commit on main, and Respec updates it to main's newest
# commit with itself. A copy already there is just started. A copy in
# ~/refine, where Refine used to be installed, is moved to /opt/refine, with a
# link left in its place until the games turned on in it name the new place.
# sudo asks for your password; Refine itself runs as you. Settings, for
# testing or a mirror:
#
#     REFINE_REPO    the git address  (https://github.com/nulls0x0/refine.git)
#     REFINE_BRANCH  a branch to follow instead of main
#     REFINE_DIR     where it goes    (/opt/refine)
#     REFINE_NO_START=1     download only; don't start Refine
#     REFINE_NO_PACKAGES=1  don't install packages; say what's missing instead
#
# Nothing runs until the last line, so a download cut off part-way runs nothing.

set -euo pipefail

# Keep in step with the launcher (./refine) and min_version in
# src/refine/data/platforms.toml (a unit test checks).
MIN_VERSION="26.04"

# The Ubuntu packages Refine needs, each with why. Keep in step with [packages]
# in src/refine/data/platforms.toml (a unit test checks).
PACKAGES=(
    "git|to download Refine and update it"
    "python3-venv|for Refine's Python environment"
    "python3-pyside6.qtwidgets|for Refine's KDE app"
    "python3-tomli-w|for Refine's KDE app to save your settings"
    "vkbasalt|for vkBasalt's effects in Valve's Proton and native Vulkan games (GE-Proton has its own)"
)

# True when VERSION_ID ("26.10") is MIN_VERSION or newer.
version_ok() {
    local major minor want_major want_minor
    [[ "$1" =~ ^([0-9]+)\.([0-9]+)$ ]] || return 1
    major=$((10#${BASH_REMATCH[1]})) minor=$((10#${BASH_REMATCH[2]}))
    [[ "$MIN_VERSION" =~ ^([0-9]+)\.([0-9]+)$ ]]
    want_major=$((10#${BASH_REMATCH[1]})) want_minor=$((10#${BASH_REMATCH[2]}))
    ((major > want_major || (major == want_major && minor >= want_minor)))
}

refine_install() {
    local repo="${REFINE_REPO:-https://github.com/nulls0x0/refine.git}"
    local branch="${REFINE_BRANCH:-}"
    local dir="${REFINE_DIR:-/opt/refine}"
    local old="$HOME/refine"   # where Refine used to be installed

    say() { printf '%s\n' "$*"; }
    fail() { printf '\n%s\n' "$*" >&2; exit 1; }
    installed() { dpkg-query -W -f='${Status}' "$1" 2>/dev/null | grep -q "install ok installed"; }
    # apt-get as root, waiting while another package tool runs (automatic
    # updates often do): apt-get itself gives up at once. As Respec's installer.
    apt_get() {
        local waited=0
        until sudo apt-get -o DPkg::Lock::Timeout=900 "$@" </dev/null; do
            if ! pgrep -x 'apt|apt-get|dpkg|unattended-upgr|packagekitd' >/dev/null || ((waited >= 900)); then
                return 1
            fi
            ((waited == 0)) && say "Waiting for another package update to finish (for example automatic security updates)..."
            sleep 5
            waited=$((waited + 5))
        done
    }

    # The same check as the launcher's (./refine).
    local id="" version="" pretty="unknown system" arch
    if [[ -r /etc/os-release ]]; then
        # shellcheck disable=SC1091
        id="$(. /etc/os-release && printf '%s' "${ID:-}")"
        version="$(. /etc/os-release && printf '%s' "${VERSION_ID:-}")"
        pretty="$(. /etc/os-release && printf '%s' "${PRETTY_NAME:-unknown system}")"
    fi
    arch="$(uname -m)"
    if [[ "$id" != "ubuntu" || "$arch" != "x86_64" ]] || ! version_ok "$version"; then
        fail "Refine only runs on Ubuntu $MIN_VERSION LTS or newer, on x86_64.
This computer runs: $pretty ($arch). Nothing was changed."
    fi

    if [[ "$(id -u)" -eq 0 ]]; then
        fail "Please run this as your normal user, not as root or with sudo:

    curl -fsSL https://raw.githubusercontent.com/nulls0x0/refine/main/install.sh | bash

Refine asks for sudo itself when it needs it."
    fi

    # Nothing below reads the script's own input: under `curl | bash` that is
    # the rest of this file. Commands that might read get /dev/null. git never
    # asks for a login: the repository needs none, and a prompt would just hang.
    export GIT_TERMINAL_PROMPT=0
    local entry name missing=() why=()
    for entry in "${PACKAGES[@]}"; do
        name="${entry%%|*}"
        if ! installed "$name"; then
            missing+=("$name")
            why+=("  $name: ${entry#*|}")
        fi
    done
    if ((${#missing[@]})); then
        say "Refine needs these Ubuntu packages, which aren't installed:"
        printf '%s\n' "${why[@]}"
        local by_hand="sudo apt install ${missing[*]}"
        if [[ -n "${REFINE_NO_PACKAGES:-}" ]]; then
            say "Install them once with: $by_hand"
        else
            say "Installing them now. sudo asks for your password: type it and press Enter."
            if ! sudo -v </dev/null; then
                say "Your user can't use sudo here, so the packages weren't installed. Install them once with:"
                say "    $by_hand"
            elif ! apt_get update -q || ! apt_get install -y -q "${missing[@]}"; then
                say "Couldn't install the packages. Check the network connection, then run: $by_hand"
            fi
        fi
    fi
    if ! command -v git >/dev/null 2>&1; then
        fail "Refine needs git to download itself, and it isn't installed. Install it with:

    sudo apt install git

then run this again. Refine wasn't downloaded."
    fi

    # Its folder belongs to the system.
    if ! sudo -v </dev/null; then
        fail "Refine is installed in $dir, which belongs to the system, and your user can't use sudo.
Nothing was changed."
    fi
    local moved=""
    if [[ -d "$dir/.git" ]]; then
        # Already here (a second run, or the first was interrupted): Respec
        # updates it to the newest commit.
        say "Refine is already in $dir."
    elif [[ -e "$dir" || -L "$dir" ]]; then
        fail "$dir already exists and isn't a copy of Refine.
Move it aside (sudo mv $dir $dir.old) and run this again. Nothing was changed."
    elif [[ -d "$old/.git" && ! -L "$old" ]]; then
        # Moved as it is, root's now; the games turned on in it name $old.
        say "Refine is in $old, where it used to be installed. Moving it to $dir..."
        sudo mkdir -p "$(dirname "$dir")" </dev/null
        sudo mv -T "$old" "$dir" </dev/null
        sudo chown -R root:root "$dir" </dev/null
        sudo chmod -R u+rwX,go+rX,go-w "$dir" </dev/null
        sudo rm -rf "$dir/.venv" </dev/null   # it names its folder: built again below
        ln -s "$dir" "$old"
        moved=1
    else
        say "Downloading Refine into $dir..."
        # As root, readable by everyone, into a folder of its own first, so one
        # cut short is never taken for a copy of Refine.
        local partial
        partial="$(dirname "$dir")/.refine-download"
        sudo mkdir -p "$(dirname "$dir")" </dev/null
        sudo rm -rf "$partial" </dev/null
        if ! sudo env GIT_TERMINAL_PROMPT=0 sh -c 'umask 022 && exec "$@"' sh \
            git clone -q --branch "${branch:-main}" "$repo" "$partial" </dev/null; then
            sudo rm -rf "$partial" </dev/null
            fail "Couldn't download Refine from $repo. Check the network connection and try again."
        fi
        sudo mv -T "$partial" "$dir" </dev/null
    fi
    sudo "$dir/refine" --setup-venv </dev/null \
        || fail "Refine is in $dir, but its Python environment couldn't be set up.
Check the network connection (pypi.org must be reachable), then run this again."
    if [[ -n "$moved" ]]; then
        # The games' launch options, while Steam is closed; else the app does it.
        "$dir/refine" --repoint </dev/null || true
    fi

    if [[ -n "${REFINE_NO_START:-}" ]]; then
        say "Refine is in $dir. Start it with: $dir/refine"
        return
    fi
    # Refine's screens need the keyboard, which under `curl | bash` is the
    # terminal, not this script's input.
    if ! { true </dev/tty; } 2>/dev/null; then
        say "Refine is in $dir. Start it from a terminal with: $dir/refine"
        return
    fi
    cd "$dir"
    if [[ -n "${WAYLAND_DISPLAY:-}" ]]; then
        say "Starting Refine. Next time, open it from the Start menu."
        exec ./open-refine </dev/tty
    fi
    say "Starting Refine. Next time, open it from the Start menu, or run: $dir/refine"
    exec ./refine </dev/tty
}

refine_install "$@"
