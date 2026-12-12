# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Everything the launcher does before the game starts.

``prepare`` returns the environment to start the game with and the report so
far. ``main`` runs it inside the guard, so any exception here starts the game
unchanged.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from refine.adapters import display, proton, settings, vkbasalt
from refine.adapters.files import Files
from refine.adapters.reports import Reports
from refine.adapters.store import Store
from refine.core import command, plan, ranges, rules, session
from refine.core.paths import Paths
from refine.core.report import Report, add_plan

DXVK_VARIABLES = ("DXVK_CONFIG_FILE", "DXVK_CONFIG")


@dataclass
class Launch:
    env: dict[str, str]
    report: Report | None              # None when the game couldn't be identified
    reports: Reports | None = None
    run: Path | None = None            # this launch's folder: config files and the layers' logs
    proton: bool = False
    state: Path | None = None          # the game's state file (detected APIs)
    store: Store | None = None
    lookup: tuple[proton.Releases, str] | None = None   # a vkd3d-proton build to look up while the game runs


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def wants_effects(table: rules.Rules, values: dict) -> bool:
    """Whether any vkBasalt effect is chosen (only then is a copy looked for)."""
    return any((r.selects or r.enables) and values.get(r.id, r.default) != r.unset_when
               for r in table.settings if r.layer == "vkbasalt")


def wants_display_rate(values: dict, big_picture: bool) -> bool:
    return values.get("pacing.cap") == "display" and not big_picture


def environment(environ: Mapping[str, str], built: plan.Plan, dxvk_conf: Path | None) -> tuple[dict[str, str],
                                                                                                list[str]]:
    """The game's environment: what it inherited, with this plan's variables set.
    Returns it and the inherited variables Refine replaced."""
    env = dict(environ)
    replaced = []
    if dxvk_conf is not None:
        for name in DXVK_VARIABLES:
            if name in env and not (name == "DXVK_CONFIG_FILE" and env[name] == str(dxvk_conf)):
                replaced.append(name)
            env.pop(name, None)
        env["DXVK_CONFIG_FILE"] = str(dxvk_conf)
    for name, value in built.env.items():
        if name in env and env[name] != value:
            replaced.append(name)
        env[name] = value
    return env, replaced


def prepare(argv: list[str], environ: Mapping[str, str], paths: Paths, *, game: str | None = None,
            refresh_rate: Callable[[], int | None] = display.refresh_rate) -> Launch:
    game = game or command.game_id(environ)
    if game is None:
        return Launch(dict(environ), None)
    files = Files(paths.home)
    store = Store(files)
    reports = Reports(paths, store)
    report = Report(game=game, started=now())
    launch = Launch(dict(environ), report, reports)

    table = rules.load()
    found = settings.load(store, paths, table, game)
    big_picture = session.big_picture(environ)
    report.session = "big-picture" if big_picture else "desktop"
    report.apis = sorted(found.apis)
    report.apis_by_hand = found.by_hand is not None

    folder = command.proton_dir(argv)
    info = proton.read(Path(folder)) if folder is not None else None
    releases = proton.Releases(store, paths.state / "vkd3d-releases.toml")
    options = proton.Options(store, paths.state / "option-scan.toml")
    libraries = proton.libraries(info, releases, options)
    if info is not None and info.vkd3d is not None and libraries["vkd3d"].release is None \
            and releases.needs_lookup(info.vkd3d.commit):
        launch.lookup = (releases, info.vkd3d.commit)
    if info is not None:
        report.proton = info.release or str(info.folder)
        for layer, build in (("dxvk", info.dxvk), ("vkd3d", info.vkd3d)):
            library = libraries[layer]
            report.libraries[layer] = {
                **({"build": build.describe, "commit": build.commit} if build else {}),
                **({"release": ".".join(map(str, library.release))} if library.release else {}),
                **({"note": library.why} if library.why and not library.release else {})}

    copy = None
    if wants_effects(table, found.values):
        copy = vkbasalt.choose(info, table.layers["vkbasalt"].get("ge", {}))
        libraries["vkbasalt"] = copy.library
    refresh = refresh_rate() if wants_display_rate(found.values, big_picture) else None
    built = plan.build(table, plan.Inputs(values=found.values, problems=found.problems, apis=found.apis,
                                          libraries=libraries, allowed=found.allowed, big_picture=big_picture,
                                          refresh=refresh, bits=found.bits, vkbasalt_32=bool(copy and copy.has32),
                                          assets=str(paths.assets)))
    add_plan(report, built)

    run = paths.run_dir / game
    clear(files, run)
    conf = None
    if built.dxvk_conf:
        conf = run / "dxvk.conf"
        files.write(conf, plan.dxvk_conf_text(built))
    launch.env, report.replaced = environment(environ, built, conf)
    if built.vkbasalt_conf and copy is not None:
        files.write(run / "vkBasalt.conf", plan.vkbasalt_conf_text(built))
        folder = vkbasalt.install(files, paths.layers, copy)
        report.replaced += vkbasalt.environment(launch.env, folder, run / "vkBasalt.conf", run / "vkbasalt.log")
        report.vkbasalt = {"copy": copy.title, "libraries": list(copy.libraries),
                           **({"release": ranges.show(copy.library.release)} if copy.library.release else {})}
    launch.run, launch.proton = run, info is not None
    launch.state, launch.store = paths.games_state / f"{game}.toml", store
    if info is not None:
        files.mkdir(run / "dxvk")
        report.replaced += log_variables(launch.env, run)
    return launch


def clear(files: Files, run: Path) -> None:
    """Empty the last launch's folder (its files and its dxvk/ logs), never following a link."""
    files.mkdir(run)
    for folder in (run, run / "dxvk"):
        if not folder.is_dir() or folder.is_symlink():
            continue
        for old in folder.iterdir():
            if old.is_file() and not old.is_symlink():
                files.remove(old)


def log_variables(env: dict[str, str], run: Path) -> list[str]:
    """Turn on the layers' logs, which detection reads. Returns those replaced."""
    wanted = {"DXVK_LOG_LEVEL": "info", "DXVK_LOG_PATH": str(run / "dxvk"), "VKD3D_DEBUG": "info",
              "VKD3D_LOG_FILE": str(run / "vkd3d.log")}
    replaced = [name for name, value in wanted.items() if name in env and env[name] != value]
    env.update(wanted)
    return replaced
