# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
from refine.core import plan as P
from refine.core.rules import load

RULES = load()
ASSETS = "/home/u/refine/assets"
VK = P.Library((0, 3, 2, 10))
LIBS = {"dxvk": P.Library((3, 2)), "vkd3d": P.Library((3, 1)), "vkbasalt": VK}


def build(values: dict, apis: set[str] | None = None, **kw: object) -> P.Plan:
    inputs = {"values": values, "apis": frozenset({"d3d12"} if apis is None else apis), "libraries": LIBS,
              "assets": ASSETS, "bits": frozenset({64})} | kw
    return P.build(RULES, P.Inputs(**inputs))


def skips(plan: P.Plan) -> dict[str, tuple[str, str]]:
    return {s.setting: (s.severity, s.reason) for s in plan.skipped}


def test_no_effect_means_no_vkbasalt() -> None:
    assert build({"effects.toggle_key": "F12", "sharpen.cas": 0.9}).vkbasalt_conf == {}


def test_cas() -> None:
    plan = build({"sharpen.kind": "cas"})
    assert plan.vkbasalt_conf == {"effects": "cas", "casSharpness": "0.4", "toggleKey": "Home",
                                  "enableOnLaunch": "True"}
    assert plan.skipped == []


def test_only_the_chosen_effects_keys_are_written() -> None:
    plan = build({"sharpen.kind": "dls", "sharpen.cas": 0.9, "sharpen.dls": 0.6, "aa.kind": "fxaa"})
    assert plan.vkbasalt_conf == {"effects": "fxaa:dls", "fxaaQualitySubpix": "0.75", "dlsSharpness": "0.6",
                                  "dlsDenoise": "0.17", "toggleKey": "Home", "enableOnLaunch": "True"}


def test_effects_run_colour_then_anti_aliasing_then_sharpening() -> None:
    plan = build({"sharpen.kind": "cas", "aa.kind": "smaa", "colour.lut": "warm", "colour.vibrance": 0.2,
                  "colour.gain": 1.1, "effects.toggle_key": "F12"})
    conf = plan.vkbasalt_conf
    assert conf["effects"] == "vibrance:refinelgg:lut:smaa:cas"
    assert conf["vibrance"] == f'"{ASSETS}/shaders/sweetfx/Vibrance.fx"'
    assert conf["refinelgg"] == f'"{ASSETS}/shaders/refine/RefineLiftGammaGain.fx"'
    assert conf["reshadeIncludePath"] == conf["reshadeTexturePath"] == f'"{ASSETS}/shaders/include"'
    assert conf["lutFile"] == f'"{ASSETS}/luts/warm.cube"'
    assert (conf["Vibrance"], conf["RefineGain"], conf["toggleKey"]) == ("0.2", "1.1", "F12")
    assert "RefineLift" not in conf and "curves" not in conf
    assert (conf["smaaEdgeDetection"], conf["smaaThreshold"], conf["smaaMaxSearchSteps"]) == ("luma", "0.05", "32")
    text = P.vkbasalt_conf_text(plan)
    assert 'lutFile = "/home/u/refine/assets/luts/warm.cube"' in text.splitlines()


def test_big_picture_keeps_colour_and_anti_aliasing_but_not_sharpening() -> None:
    plan = build({"sharpen.kind": "cas", "aa.kind": "fxaa"}, big_picture=True)
    assert plan.vkbasalt_conf["effects"] == "fxaa" and "casSharpness" not in plan.vkbasalt_conf
    assert skips(plan)["sharpen.kind"][0] == P.INFO and plan.worst == P.INFO


def test_opengl_and_unknown_apis() -> None:
    plan = build({"sharpen.kind": "cas"}, apis={"opengl"})
    assert plan.vkbasalt_conf == {} and skips(plan)["sharpen.kind"][0] == P.INFO
    plan = build({"sharpen.kind": "cas"}, apis=set())
    assert plan.vkbasalt_conf == {} and skips(plan)["sharpen.kind"][0] == P.WARN


def test_native_vulkan_gets_effects() -> None:
    assert build({"aa.kind": "smaa"}, apis={"vulkan"}, libraries={"vkbasalt": VK}).vkbasalt_conf["effects"] == "smaa"


def test_without_vkbasalt() -> None:
    missing = P.Library(None, "vkBasalt isn't installed: sudo apt install vkbasalt", P.WARN)
    plan = build({"sharpen.kind": "cas"}, libraries={**LIBS, "vkbasalt": missing})
    assert plan.vkbasalt_conf == {}
    assert skips(plan)["sharpen.kind"] == (P.WARN, "vkBasalt isn't installed: sudo apt install vkbasalt")


def test_an_unchecked_ge_proton_vkbasalt_until_allowed() -> None:
    unchecked = P.Library(None, "GE-Proton11-17's vkBasalt hasn't been checked", P.BAD, outside=True)
    libraries = {**LIBS, "vkbasalt": unchecked}
    assert build({"sharpen.kind": "cas"}, libraries=libraries).worst == P.BAD
    allowed = build({"sharpen.kind": "cas"}, libraries=libraries, allowed=frozenset({"vkbasalt"}))
    assert allowed.vkbasalt_conf["effects"] == "cas"


def test_32_bit_games_need_a_32_bit_library() -> None:
    plan = build({"sharpen.kind": "cas"}, bits=frozenset({32}))
    assert plan.vkbasalt_conf == {} and "32-bit" in skips(plan)["sharpen.kind"][1]
    assert build({"sharpen.kind": "cas"}, bits=frozenset({32}), vkbasalt_32=True).vkbasalt_conf
    assert build({"sharpen.kind": "cas"}, bits=frozenset({32, 64})).vkbasalt_conf     # its 64-bit program


def test_a_path_vkbasalt_cant_hold() -> None:
    plan = build({"colour.lut": "warm"}, assets='/home/u/my "games"/refine/assets')
    assert plan.vkbasalt_conf == {} and "quote mark" in skips(plan)["colour.lut"][1]


def test_dxvk_and_vkbasalt_together() -> None:
    plan = build({"sharpen.kind": "cas", "texture.anisotropy": 16}, apis={"d3d11"})
    assert plan.dxvk_conf == {"d3d11.samplerAnisotropy": "16"} and plan.vkbasalt_conf["effects"] == "cas"
