# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""Steam's text KeyValues files. The first two tests are Respec's own (tests/ops/test_gaming.py)."""

from refine.core import vdf


def test_vdf_round_trips_and_refuses_what_it_cant_keep() -> None:
    text = '"a"\n{\n\t"b"\t\t"C:\\\\x \\"q\\""\t// note\n\t"c" { "d" "{" }\n}\n'
    root = vdf.parse(text)
    assert root == {"a": {"b": 'C:\\x "q"', "c": {"d": "{"}}}
    assert vdf.parse(vdf.dump(root)) == root
    for bad in ('"a" { "b" "c"', '"a" "b" "a" "c"', '"a" { [$WIN32] }', '"a"', "}", '"a" "b'):
        try:
            vdf.parse(bad)
        except vdf.VdfError:
            continue
        raise AssertionError(f"parsed {bad!r}")


def test_vdf_keys_ignore_case() -> None:
    root = vdf.parse('"A" { "b" "1" }')
    assert vdf.get(root, "a") == {"b": "1"} and vdf.ensure(root, ("a", "C")) == {}
    assert list(root) == ["A"] and "C" in root["A"]
    try:
        vdf.parse('"a" "1" "A" "2"')
    except vdf.VdfError:
        return
    raise AssertionError("keys differing only in case are one key to Steam")


# The shape of a real localconfig.vdf, in Steam's own layout (tabs, braces on
# their own lines), cut down and with the account's values replaced.
LOCALCONFIG = (
    '"UserLocalConfigStore"\n{\n'
    '\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n\t\t\t{\n'
    '\t\t\t\t"apps"\n\t\t\t\t{\n'
    '\t\t\t\t\t"548430"\n\t\t\t\t\t{\n'
    '\t\t\t\t\t\t"LastPlayed"\t\t"1796687667"\n'
    '\t\t\t\t\t\t"Playtime"\t\t"1618"\n'
    '\t\t\t\t\t}\n'
    '\t\t\t\t}\n'
    '\t\t\t}\n\t\t}\n\t}\n'
    '\t"UIStoreLocalSteamUIState"\t\t"{\\"nVersion\\":1,\\"bGroupedByCollection\\":true}"\n'
    '}\n')


def test_localconfig_round_trips_byte_for_byte() -> None:
    assert vdf.dump(vdf.parse(LOCALCONFIG)) == LOCALCONFIG


def test_setting_launch_options_changes_one_line() -> None:
    root = vdf.parse(LOCALCONFIG)
    app = vdf.ensure(root, ("UserLocalConfigStore", "Software", "Valve", "Steam", "apps", "548430"))
    app["LaunchOptions"] = "/home/u/refine/refine-run %command%"
    before, after = LOCALCONFIG.splitlines(), vdf.dump(root).splitlines()
    added = [line for line in after if line not in before]
    assert added == ['\t\t\t\t\t\t"LaunchOptions"\t\t"/home/u/refine/refine-run %command%"']
    assert len(after) == len(before) + 1
