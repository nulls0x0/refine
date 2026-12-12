# Refine: Design

How Refine is built, at a high level. The code is the detailed reference; each module's docstring says what it does.

## 1. Overview

Refine gives each game its own graphics settings by configuring the layers the game already runs through: **vkBasalt** for image effects (sharpening, anti-aliasing, colour), **DXVK** for Direct3D 8–11 and **vkd3d-proton** for Direct3D 12 (texture filtering, frame pacing). It never touches the graphics driver, and it writes only in the user's home folder.

Refine is made of two programs that share one Python package:

- **The app**, run as the user, in two front ends with the same screens and keys: a KDE app (`src/refine/gui.py`, Qt Widgets) and a terminal app (`src/refine/ui/`, Textual). It lists the games, edits Refine's settings and turns games on and off.
- **The launcher**, `refine-run`, which Steam starts in place of the game, through the game's launch options (`refine-run %command%`). It works out what applies to this launch, writes the layers' config, starts the game, watches it and records a report. It's the only part that touches a running game.

Games from Epic's Linux launcher have no launch options. For them, a hook in GE-Proton's protonfixes (`~/.config/protonfixes/localfixes/default.py`) calls the same preparation code as the launcher.

```
              ┌──────────── app (KDE or terminal) ────────────┐
  user ──────▶│ settings form · game list · reports           │
              └───┬────────────────────────┬──────────────────┘
                  │ writes                 │ writes (Steam closed)
                  ▼                        ▼
       ~/.config/refine            Steam launch options
       ~/.local/state/refine       (refine-run %command%)
                  ▲                        │
                  │ reads, records         │ Steam starts
              ┌───┴────────────────────────▼──────────────────┐
              │ launcher: plan → config + environment → game  │
              └───────────────────────────────────────────────┘
```

## 2. Principles

- **Rules are data.** Every setting is one entry in `src/refine/data/rules.toml`. The entry holds the setting's control, values, default, help, Big Picture behaviour, and for each layer its mechanism (config key or variable) and the library releases it has been checked for. The form, the saved files and the launcher all read the same entries. Adding a setting, or widening a range after checking a new release, is a data change.
- **One validator.** `core/validate.py` checks a value against its rule. The form calls it as you type, the store before every save and after every read, and the launcher before it applies anything.
- **The launcher fails open.** Everything it does before the game starts runs inside a guard. On any exception it starts Steam's command unchanged and records why.
- **Each layer gets only its own settings,** through that layer's own config file or variables, and only for a graphics API the game has been seen to use. Refine never relies on a library ignoring an option meant for another one.
- **Steam's files are written only while Steam is closed.** Steam rewrites them when it exits. Changes made while Steam is open are queued.
- **Pure core, thin adapters.** Decisions are pure functions over plain data. I/O sits at the edges.

## 3. Package structure

```
src/refine/
  core/       pure logic, no I/O: rules, validate, plan, detect, versions, ranges,
              vdf, binvdf, launchopts, steam, gamestatus, form, report, reportview,
              session, command, paths, platform, wording
  adapters/   I/O: files (atomic writes), store, settings, steam, library, proton,
              github, proc, detection, reports, vkbasalt, display, desktop, epic, system
  launch/     the launcher: main (guard, start, wait), prepare, watch, epic
  ui/         the terminal app: Textual app, screens, widgets (slider, dialogs)
  gui.py      the KDE app, in one file
  repoint.py  refine --repoint: launch options follow the checkout to /opt/refine
  data/       rules.toml, platforms.toml
```

Import-linter enforces the boundaries (`pyproject.toml`):

- `core` imports nothing from `adapters`, `launch`, `ui` or `gui`.
- `ui` never imports `launch`.
- `launch` never imports `ui`, `gui`, Textual or PySide6, so the launcher starts quickly.
- `gui` never imports `launch`, `ui` or Textual.

Outside the package:

| Path | Role |
| --- | --- |
| `refine` | Bash entry point for the app: platform check, builds the hash-locked venv, starts the app |
| `refine-run` | Bash entry point Steam calls: runs `python -I -m refine.launch` from the venv, or the game unchanged if the venv is missing |
| `open-refine` | The Start menu's command: the KDE app, or the terminal app in Konsole without PySide6 |
| `install.sh` | `curl \| bash` installer: packages, clone into `/opt/refine`, venv, first start |
| `assets/` | Pinned SweetFX shaders, Refine's own shaders, LUT presets, the logo; `SOURCES.md` records each source |
| `tools/build/` | Fetching the pinned shaders, making the LUTs |
| `tools/probe/` | Re-runnable checks of vkBasalt loading and of a real launch |

## 4. The app

Both front ends are thin. What they show comes from `core` (`form.py` for the settings rows and greying, `gamestatus.py` for each game's mark and status line, `reportview.py` for reports, `wording.py` for shared text). What they do goes through `adapters` (`library.py` to turn games on and off, `settings.py` to read and save values). A change to a screen is made in both front ends.

Screens: the **game list** (Steam's or Epic's, with marks, a filter and the menu), the **settings form** (for the Steam or Epic defaults, or one game's overrides, with a help pane), **APIs by hand**, **launch reports** and **allowances** for unchecked library releases.

Each change is validated and saved at once. A value read back from disk that fails validation is shown as invalid and is never rewritten silently.

The KDE app runs on Ubuntu's own Python and PySide6, not the venv, so it uses the desktop's Qt and theme. It sets no style, palette or fonts of its own.

## 5. Steam

- **Discovery** (`core/steam.py`, `adapters/steam.py`): accounts from `userdata/` and `loginusers.vdf`; library folders from `libraryfolders.vdf`; games from each library's `appmanifest_*.acf`; non-Steam shortcuts from each account's binary `shortcuts.vdf`. Steam's own tools are filtered out (`data/platforms.toml`).
- **VDF**: `core/vdf.py` reads and writes text VDF, and `core/binvdf.py` binary VDF. Both preserve order and types, so a file Refine rewrites changes only where Refine changed it.
- **Launch options** (`core/launchopts.py`): `add` puts `refine-run` in front of `%command%`, `remove` takes out exactly that token, and `scan` finds variables in the user's options that Refine manages. The options found when a game is turned on are kept in state, so turning it off can restore them byte for byte. A game counts as on for an account when that account's launch options contain `refine-run`.
- **Writes**: only while no `steam` process of the user's is running. Otherwise the change goes into `pending.toml` and is applied when the app starts or on "Apply now".

## 6. The launcher

`launch/main.py` runs one launch in these steps:

1. **Identify** the game from `SteamAppId` / `SteamGameId`, and its Proton from the `proton` argument in Steam's command (`core/command.py`). No `proton` argument means a native game.
2. **Prepare** (`launch/prepare.py`): read the defaults and the game's settings, the detected APIs, allowances, library versions (section 7) and the session (Steam desktop or Big Picture, `core/session.py`); validate every value; build the **plan** (`core/plan.py`).
3. **Write** this launch's files into the run folder (`dxvk.conf`, `vkBasalt.conf`) and build the environment. It adds to the inherited environment, so variables from Respec's hybrid-graphics wrapper and the user's own options still reach the game. Variables Refine manages that the user also set are replaced, and the report says which.
4. **Start** Steam's command as a child, forward signals to it, and **watch** it (`launch/watch.py`) until it and every program of the game have exited.
5. **Record**: read the layers' logs, update the game's record of APIs and programs (`adapters/detection.py`), write the report (`adapters/reports.py`), and exit with the child's status.

Steps 1–3 run inside the fail-open guard.

`core/plan.py` is pure. From the rules, values, APIs, versions, allowances and session it produces what each layer receives, plus every setting skipped and the reason. The skips feed both the report and the game's mark in the list.

**Epic** (`adapters/epic.py`, `launch/epic.py`): the protonfixes hook acts only for games in Epic's compatdata. It runs `python -m refine.launch.epic`, which calls the same `prepare` and prints the variables to set. Since the hook can't wait for the game, a detached watcher collects the logs and writes the report once Proton exits. For games with a known anti-cheat, Refine doesn't watch the processes and reads only the logs afterwards.

## 7. Key mechanisms

**Library versions and checked ranges.** `core/versions.py` reads each library's release from the version files in the Proton folder. GE-Proton's vkd3d-proton names its release inside `d3d12core.dll`. For Valve's builds, `adapters/github.py` asks vkd3d-proton's public repository which release tag the commit follows. Answers are cached in state. The launcher never waits for that lookup: it plans without vkd3d-proton and looks the build up while the game runs. `core/ranges.py` checks each release against the rule's range. A release out of range stops that layer's settings for the game unless the user has allowed it. Separately, `adapters/proton.py` confirms that each option still appears in the build's DLLs (cached per file), so an option that has been removed is skipped on its own.

**Loading only the intended vkBasalt.** Ubuntu's package and GE-Proton each ship a vkBasalt layer under the same name, and the Vulkan loader keeps whichever it finds first. For a game with effects, Refine:

1. sets `DISABLE_VKBASALT=1` to switch off both stock manifests;
2. writes a manifest of its own (`VK_LAYER_REFINE_vkbasalt`, in `layers/<copy>/` in state) that points at the chosen copy's library: GE-Proton's for GE-Proton games, Ubuntu's otherwise;
3. adds that manifest through `VK_ADD_IMPLICIT_LAYER_PATH` and enables it with `REFINE_VKBASALT=1`.

After the launch, the watcher's record of which `libvkbasalt.so` each program mapped confirms that the intended copy loaded (`adapters/vkbasalt.py`, `adapters/detection.py`). A 32-bit program without a 32-bit copy gets no effects.

**Detecting APIs.** Games load several graphics DLLs only to probe what's available, so a mapped library doesn't decide the API. The launcher turns on the layers' own logs (DXVK and vkd3d-proton at `info` level, into the run folder) and, after the game exits, `core/detect.py` reads device creation from them. The `/proc` watcher (`adapters/proc.py`) finds the game's programs by their environment and records each one's bitness and the vkBasalt it mapped. Wine's and the runtime's helper programs are left out. APIs not seen for three launches are dropped. The user can instead set a game's APIs by hand.

**Big Picture.** Detected from the inherited environment (gamescope's variables). There, rules marked `big_picture = "skip"` are skipped, since Steam's quick menu handles them.

## 8. Files and state

`Paths` (`core/paths.py`) names every location, with a root override for tests.

- **`~/.config/refine/`**: settings, in TOML with a schema version. `defaults.toml` and `epic-defaults.toml`, plus `games/<id>.toml` holding a game's overrides, hand-set APIs and allowances.
- **`~/.local/state/refine/`**: what Refine found and did. That's the game records (`games/<id>.toml`: APIs, programs, original launch options), `pending.toml`, the version caches, Refine's vkBasalt manifests (`layers/`), the last launch's files and logs (`run/<id>/`), the last 10 reports per game (`reports/<id>/`) and `launcher-errors.log`.

All writes go through `adapters/files.py`. Each one is atomic (temp file and `os.replace`), refuses symlinks and stays inside the home folder. The Epic hook is the one file Refine writes outside its own folders, and it's there only while an Epic game is on.

## 9. Installing and running

Refine is a git checkout in `/opt/refine`, owned by root. `install.sh` (or Respec) clones it and installs the Ubuntu packages it needs. `refine --setup-venv` builds `.venv` from `requirements.lock` with `--require-hashes`, and the `refine` script rebuilds it when the lock changes. The checkout's path is fixed, so launch options can name `/opt/refine/refine-run`. Respec updates the checkout from `main`. Everything Refine itself does runs as the user. `refine --repoint` moves games' launch options from an old `~/refine` checkout to `/opt/refine`.

## 10. Code from Respec

Refine copies parts of Respec rather than depending on it, so the two apps stay independent and Refine runs without Respec installed. The copies are the VDF reader and writer, paths and data loading, atomic file writes, the Textual app shell and dialogs, the `refine` launcher script and the tooling settings. [RESPEC-ORIGIN.md](../RESPEC-ORIGIN.md) records each copied file and the Respec commit it came from, so a fix can be carried across by hand.

## 11. Testing

`tests/unit/` covers the pure core and the adapters: VDF and binary VDF round trips, launch options, versions and ranges, the vkd3d-proton lookup against recorded answers, the validator, the rules table's schema against the option strings of real builds (`tests/data/proton/`), the plan for each API mix, detection from real layer logs (`tests/data/logs/`), and the launcher against a fake Proton tree and a fake `/proc`, including fail-open behaviour. `tests/ui/` drives the terminal app through Textual's pilot and the KDE app on Qt's offscreen platform (skipped without Ubuntu's PySide6). Ruff and import-linter run alongside.
