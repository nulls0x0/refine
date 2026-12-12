# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
import pytest

from refine.core import plan as P
from refine.core.rules import load
from refine.core.validate import Problem

RULES = load()
GE = {"dxvk": P.Library((3, 2)), "vkd3d": P.Library((3, 1))}
CHOSEN = {"texture.anisotropy": 16, "texture.lod_bias": -0.5, "texture.clamp_negative_lod": True,
          "pacing.cap": 141, "pacing.vsync": "off", "pacing.latency": 1}


def build(apis: set[str], values: dict | None = None, **kw: object) -> P.Plan:
    inputs = {"values": CHOSEN if values is None else values, "apis": frozenset(apis), "libraries": GE} | kw
    return P.build(RULES, P.Inputs(**inputs))


def skipped(plan: P.Plan) -> dict[str, tuple[str, str]]:
    return {f"{s.setting}/{s.layer}" if s.layer else s.setting: (s.severity, s.reason) for s in plan.skipped}


def test_nothing_chosen_writes_nothing() -> None:
    plan = build({"d3d11", "d3d12"}, values={})
    assert (plan.dxvk_conf, plan.env, plan.applied, plan.skipped) == ({}, {}, [], [])


def test_d3d11() -> None:
    plan = build({"d3d11"})
    assert plan.dxvk_conf == {"d3d11.samplerAnisotropy": "16", "d3d11.samplerLodBias": "-0.5",
                              "d3d11.clampNegativeLodBias": "True", "dxgi.maxFrameRate": "141",
                              "dxgi.syncInterval": "0", "dxgi.maxFrameLatency": "1"}
    assert plan.env == {} and plan.skipped == []


def test_d3d12_gets_no_dxvk_file_and_no_texture_settings() -> None:
    plan = build({"d3d12"})
    assert plan.dxvk_conf == {}
    assert plan.env == {"VKD3D_FRAME_RATE": "141", "VKD3D_SWAPCHAIN_PRESENT_MODE": "IMMEDIATE",
                        "VKD3D_SWAPCHAIN_LATENCY_FRAMES": "1"}
    reasons = skipped(plan)
    assert reasons["texture.anisotropy"] == (P.INFO, "applies to Direct3D 8, Direct3D 9, Direct3D 10, Direct3D 11 "
                                                     "only; this game used Direct3D 12")
    assert plan.worst == P.INFO


def test_d3d11_and_d3d12_get_the_same_pacing_in_each_layer() -> None:
    plan = build({"d3d11", "d3d12"})
    assert plan.dxvk_conf["dxgi.maxFrameRate"] == plan.env["VKD3D_FRAME_RATE"] == "141"
    assert {(a.setting, a.layer) for a in plan.applied if a.setting.startswith("pacing")} == {
        (s, layer) for s in ("pacing.cap", "pacing.vsync", "pacing.latency") for layer in ("dxvk", "vkd3d")}


@pytest.mark.parametrize("apis", [{"d3d8"}, {"d3d9"}, {"d3d8", "d3d9"}])
def test_d3d8_and_d3d9_use_dxvks_d3d9_keys(apis: set[str]) -> None:
    plan = build(apis)
    assert plan.dxvk_conf == {"d3d9.samplerAnisotropy": "16", "d3d9.samplerLodBias": "-0.5",
                              "d3d9.clampNegativeLodBias": "True", "d3d9.maxFrameRate": "141",
                              "d3d9.presentInterval": "0", "d3d9.maxFrameLatency": "1"}


def test_d3d10_uses_d3d11_keys() -> None:
    assert build({"d3d10"}).dxvk_conf["d3d11.samplerAnisotropy"] == "16"


def test_vulkan_and_opengl_get_nothing_from_these_layers() -> None:
    plan = build({"vulkan"})
    assert (plan.dxvk_conf, plan.env) == ({}, {}) and plan.worst == P.INFO


def test_until_an_api_is_recorded_nothing_applies() -> None:
    plan = build(set())
    assert (plan.dxvk_conf, plan.env) == ({}, {})
    assert {s.reason for s in plan.skipped} == {"no graphics API recorded yet: launch the game once to detect it"}
    assert plan.worst == P.WARN


def test_big_picture_skips_pacing_but_keeps_texture_filtering() -> None:
    plan = build({"d3d11", "d3d12"}, big_picture=True)
    assert plan.dxvk_conf == {"d3d11.samplerAnisotropy": "16", "d3d11.samplerLodBias": "-0.5",
                              "d3d11.clampNegativeLodBias": "True"}
    assert plan.env == {}
    assert skipped(plan)["pacing.cap"][0] == P.INFO and plan.worst == P.INFO


def test_a_release_outside_the_range_stops_that_layer_until_allowed() -> None:
    libraries = {"dxvk": P.Library((4, 0)), "vkd3d": P.Library((3, 1))}
    plan = build({"d3d11", "d3d12"}, libraries=libraries)
    assert plan.dxvk_conf == {} and plan.env["VKD3D_FRAME_RATE"] == "141"
    severity, reason = skipped(plan)["texture.anisotropy/dxvk"]
    assert severity == P.BAD and "DXVK 4.0 isn't a checked release (>=3.0,<4.0)" in reason
    allowed = build({"d3d11", "d3d12"}, libraries=libraries, allowed=frozenset({"dxvk"}))
    assert allowed.dxvk_conf["d3d11.samplerAnisotropy"] == "16" and allowed.worst == P.INFO


def test_an_unknown_vkd3d_release_waits() -> None:
    libraries = {"dxvk": P.Library((3, 1, 1)), "vkd3d": P.Library(None, "waiting to find vkd3d-proton's release")}
    plan = build({"d3d12"}, libraries=libraries)
    assert plan.env == {}
    assert skipped(plan)["pacing.cap/vkd3d"] == (P.WARN, "waiting to find vkd3d-proton's release")


def test_a_native_game_has_no_layers() -> None:
    plan = build({"d3d11"}, libraries={})
    assert plan.dxvk_conf == {} and skipped(plan)["pacing.cap/dxvk"] == (P.INFO, "this game has no DXVK")


def test_the_display_rate() -> None:
    values = {"pacing.cap": "display"}
    assert build({"d3d11"}, values, refresh=143).dxvk_conf == {"dxgi.maxFrameRate": "143"}
    plan = build({"d3d11"}, values, refresh=None)
    assert plan.dxvk_conf == {} and skipped(plan)["pacing.cap"][0] == P.WARN


def test_invalid_values_are_reported() -> None:
    plan = build({"d3d11"}, values={}, problems=[Problem("pacing.cap", "9000 isn't allowed: 20 to 500")])
    assert skipped(plan)["pacing.cap"] == (P.WARN, "invalid value skipped: 9000 isn't allowed: 20 to 500")


def test_vsync_on() -> None:
    plan = build({"d3d9", "d3d11", "d3d12"}, values={"pacing.vsync": "on"})
    assert (plan.dxvk_conf, plan.env) == ({"d3d9.presentInterval": "1", "dxgi.syncInterval": "1"},
                                          {"VKD3D_SWAPCHAIN_PRESENT_MODE": "FIFO"})


def test_dxvk_conf_text() -> None:
    text = P.dxvk_conf_text(build({"d3d11"}, values={"texture.anisotropy": 8}))
    assert text.splitlines()[1:] == ["d3d11.samplerAnisotropy = 8"] and text.startswith("# Written by Refine")


def test_numbers_as_written() -> None:
    assert [P.text(v) for v in (True, False, -0.5, 0.25, 2.0, 16, "FIFO")] == \
        ["True", "False", "-0.5", "0.25", "2", "16", "FIFO"]
