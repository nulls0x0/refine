# Refine

Per-game graphics tweaks for Steam and Epic games on Linux (sharpening, anti-aliasing, colour, texture filtering and frame pacing), through vkBasalt, DXVK and vkd3d-proton. For machines set up with [Respec](https://nulls0x0.github.io/respec/), which installs Refine and keeps it up to date.

![Refine's window: a game's texture filtering, frame pacing, sharpening and anti-aliasing settings](docs/screenshots/refine.png)

[The video](https://www.youtube.com/@Gr4ym3r) on the Gr4ym3r Linux gaming channel shows Respec and Refine at work. [The user guide](docs/user-guide.md) goes through the app page by page, with screenshots, and [docs/design.md](docs/design.md) says how Refine is built.

## Installing

Refine needs Ubuntu 26.04 or newer with KDE Plasma and Valve's Steam package, as Respec sets up. As your normal user, on the home network:

```
curl -fsSL https://raw.githubusercontent.com/nulls0x0/refine/main/install.sh | bash
```

[`install.sh`](install.sh) checks the system and installs the Ubuntu packages Refine needs when any is missing: git, python3-venv, python3-pyside6.qtwidgets and python3-tomli-w for the KDE app, and vkbasalt for effects in Valve's Proton and native Vulkan games (GE-Proton games use GE-Proton's own copy). Then it clones Refine into `/opt/refine`, owned by root as Respec's own folder is, at its newest commit on `main`, builds its Python environment there, and starts it; run again, it starts the copy already there. sudo asks for your password for the packages and the folder; Refine itself runs as you and only changes your own files. A copy in `~/refine`, where Refine used to be installed, is moved to `/opt/refine`, with a link left in its place until the games turned on in it name the new place. `REFINE_DIR`, `REFINE_BRANCH`, `REFINE_REPO`, `REFINE_NO_START=1` and `REFINE_NO_PACKAGES=1` change what it does (see the script). By hand, that's:

```
sudo apt install git python3-venv python3-pyside6.qtwidgets python3-tomli-w vkbasalt
sudo git clone https://github.com/nulls0x0/refine.git /opt/refine
sudo /opt/refine/refine --setup-venv
/opt/refine/refine --gui
```

`--setup-venv` builds the Python environment in `/opt/refine/.venv` from the hash-locked requirements, as root. The first run adds **Refine** to the Start menu. After that, open it from the Start menu. Respec keeps Refine up to date, with its own **Respec update**: Refine has no update of its own, as its folder is root's.

Refine is a KDE app, and also a terminal app with the same screens and keys: run `/opt/refine/refine`. The Start menu opens the terminal app instead when the KDE app's packages aren't installed, as on a computer that had Refine before the KDE app; install them with `sudo apt install python3-pyside6.qtwidgets python3-tomli-w`.

## Using it

1. **Close Steam** if you can. Refine changes a game's launch options in Steam's files, which it can do only while Steam is closed. With Steam open, the change waits, and the list says so; it's made when Steam closes and you choose **Apply now**, or the next time Refine opens.
2. **Turn a game on** with Space in the game list, or its checkbox. Refine adds `/opt/refine/refine-run %command%` in front of the game's launch options and changes nothing else. Turning it off puts back the options it found. `/` filters the list by name.
3. **Launch the game once.** Refine records which graphics APIs it really uses (Direct3D 8 to 12, Vulkan, OpenGL). The list shows "launch once to detect" until then, and the settings apply from the next launch.
4. **Choose settings.** **Steam defaults** and **Epic defaults** in the menu set what every game from each uses; Enter on a game sets its own values over those. Each setting has its help beside it. Changes are saved at once and apply at the game's next launch, on the desktop or in Big Picture.
5. **Check the result.** The mark beside each game says whether its last launch applied everything (green), skipped something (amber) or couldn't apply Refine (red), with the reason. **R** on a game's screen shows its last 10 launch reports.

In a game, **Home** (or the key chosen under Effects) turns vkBasalt's effects off and on, to compare.

On a game's screen:

| Key | Does |
| --- | --- |
| U | Use the default for the selected setting |
| P | Set the game's APIs by hand, or go back to detection |
| L | Allow a library release Refine hasn't checked, for this game only (or stop allowing it) |
| R | The launch reports |
| X | Remove setting names Refine doesn't know from the game's file |

**Big Picture** skips sharpening and frame pacing, which Steam's own quick menu handles there; the rest applies.

**Refine never stops a game from starting:** any problem in its launcher starts the game unchanged, and the game turns red with the reason. Turning the game off in Refine takes the launcher out of its launch options.

## Games from Epic's launcher

Windows games installed with Epic's Linux launcher, Fortnite included, have the same settings as Steam's, with their own list (**Epic games** in the menu) and their own defaults. Turning them on works while Steam or Epic's launcher is open. Two things to know:

- **Anti-cheats:** Refine warns you before turning on a game it knows has one (it can't know every anti-cheat), as it may not allow vkBasalt and that could cost you your account. Fortnite's Easy Anti-Cheat allowed it when tested. If it ever complains, turn the game off.
- **Frame cap:** if a game has its own limit, raise it above Refine's, as the lower one wins.

Refine reaches these games through `~/.config/protonfixes/localfixes/default.py`, which it adds and removes.

## Files

| Path | Holds |
| --- | --- |
| `~/.config/refine/defaults.toml` | Your defaults for Steam's games |
| `~/.config/refine/epic-defaults.toml` | Your defaults for Epic's games |
| `~/.config/refine/games/<id>.toml` | A game's own values, its hand-set APIs and allowances |
| `~/.local/state/refine/` | What Refine found: detected APIs, launch reports, the files each launch used, Refine's vkBasalt layer |

The settings files can be edited by hand. A value Refine can't accept is shown as invalid in the app, with what's allowed, and is skipped at launch.

## Removing Refine

Turn every game off in Refine first (Steam closed), so their launch options are put back and the file for Epic's games is removed. Then delete `/opt/refine` (with `sudo rm -rf /opt/refine`), `~/.config/refine`, `~/.local/state/refine` and `~/.local/share/applications/refine.desktop`.

## Checking a machine

- `tools/probe/layer-probe.sh` checks that with the environment Refine sets, the only vkBasalt that loads, on the host and inside the Steam Linux Runtime, is Refine's, from the chosen copy. It takes a few seconds and changes nothing.
- `tools/probe/game-probe` runs a real launch and records how vkBasalt loaded and which APIs were detected. Put `/opt/refine/tools/probe/game-probe %command%` in a game's launch options in place of `refine-run`; each launch writes `~/.local/state/refine/probe/<time>/summary.txt` with the vkBasalt layers the Vulkan loader inserted, the vkBasalt each program mapped, and Refine's report. For Deep Rock Galactic, `PROBE_ALTERNATE="-dx11 -dx12"` in front alternates its API between launches. Turn the game off and on in Refine afterwards to put `refine-run` back.

## Development

```
python3 -m venv .venv
.venv/bin/pip install --require-hashes -r requirements-dev.lock
.venv/bin/pip install --no-deps -e .
.venv/bin/pytest
.venv/bin/ruff check .
.venv/bin/lint-imports
```

The KDE app's tests need `python3-pyside6.qtwidgets` installed, and are skipped without it.

Where Refine is published is set in one place: `src/refine/data/project.toml`. Change it with `tools/set-repo.py` (`--help` shows how), which also changes the copies in `install.sh` and this README: those are read before Refine is downloaded, so they can't read it. A unit test finds a copy out of step.

`tools/build/fetch-shaders.sh` fetches the vendored shaders at their pinned commits and checks their hashes; `tools/build/make-luts.py` makes the colour grades. See `assets/SOURCES.md`.

## Licence

Copyright (C) 2026 nulls0x0

Refine is free software: you can redistribute it and/or modify it under the terms of
the [GNU General Public License](LICENSE) as published by the Free Software Foundation,
either version 3 of the License, or (at your option) any later version. It comes with
no warranty.

If you pass on Refine, changed or not, the licence asks you to pass on its source
under the same terms and to keep its copyright and licence notices: the header at the
top of each source file, and the About page in Refine.

Some of the bundled shaders keep their own licences (MIT and CC0), listed in `assets/SOURCES.md`.
