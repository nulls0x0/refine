# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""The bundled shaders and LUTs: present, pinned, and in the shape vkBasalt reads."""

import hashlib
import re
import runpy
from pathlib import Path

from refine.core.rules import load

ROOT = Path(__file__).parents[2]
ASSETS = ROOT / "assets"


def test_the_luts_are_what_the_script_makes(tmp_path) -> None:
    script = runpy.run_path(str(ROOT / "tools/build/make-luts.py"))
    script["write"](tmp_path)
    made = sorted(p.name for p in tmp_path.iterdir())
    assert made == sorted(p.name for p in (ASSETS / "luts").glob("*.cube"))
    for name in made:
        assert (tmp_path / name).read_text() == (ASSETS / "luts" / name).read_text(), name


def test_each_lut_reads_as_vkbasalt_reads_it() -> None:
    for path in (ASSETS / "luts").glob("*.cube"):
        lines = path.read_text().splitlines()
        size = int(next(line for line in lines if line.startswith("LUT_3D_SIZE")).split()[1])
        data = [line for line in lines if line[:1].isdigit()]      # vkBasalt reads only lines starting with a digit
        assert len(data) == size**3, path.name
        for line in data:
            values = [float(v) for v in line.split()]
            assert len(values) == 3 and all(0.0 <= v <= 1.0 for v in values), (path.name, line)


def test_every_include_and_ui_macro_resolves() -> None:
    include = ASSETS / "shaders/include"
    defined = set(re.findall(r"#define (__UNIFORM_\w+)", (include / "ReShadeUI.fxh").read_text()))
    for shader in (ASSETS / "shaders").rglob("*.fx"):
        text = shader.read_text()
        for name in re.findall(r'#include "([^"]+)"', text):
            assert (include / name).is_file(), (shader.name, name)
        assert set(re.findall(r"__UNIFORM_\w+", text)) <= defined, shader.name


def test_every_value_the_rules_set_is_a_single_uniform_with_a_default() -> None:
    table = load()
    reshade = table.layers["vkbasalt"]["reshade"]
    for rule in table.settings:
        if rule.layer == "vkbasalt" and rule.effect in reshade:
            text = (ASSETS / reshade[rule.effect]).read_text()
            declared = re.search(rf"^uniform (float|int|uint|bool) {rule.key}\b(?:(?!^uniform).)*?>\s*=\s*-?[\d.]+;",
                                 text, re.MULTILINE | re.DOTALL)
            assert declared, f"{rule.id}: {rule.key} isn't a scalar uniform with a default in {reshade[rule.effect]}"


def test_the_vendored_files_match_their_pinned_hashes() -> None:
    script = (ROOT / "tools/build/fetch-shaders.sh").read_text()
    pins = re.findall(r"fetch \S+ (assets/\S+) \\\n\s+([0-9a-f]{64})", script)
    assert len(pins) == 4
    for path, digest in pins:
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest, path
    sources = (ASSETS / "SOURCES.md").read_text()
    for commit in re.findall(r"^(\w+)=([0-9a-f]{40})", script, re.MULTILINE):
        assert commit[1] in sources
