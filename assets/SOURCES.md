# Bundled assets

Refine bundles everything vkBasalt needs, so nothing is downloaded at run time.
`tools/build/fetch-shaders.sh` fetches the upstream files at these commits and checks each one's hash.

| Path | Upstream | Commit | Licence |
| --- | --- | --- | --- |
| `shaders/sweetfx/Vibrance.fx`, `shaders/sweetfx/Curves.fx` | [CeeJayDK/SweetFX](https://github.com/CeeJayDK/SweetFX) `Shaders/SweetFX/` | `93ddf39b357f5da534ed6d34ba4ec8cc7dcfa361` | MIT (`shaders/sweetfx/LICENSE`) |
| `shaders/include/ReShade.fxh` | [crosire/reshade-shaders](https://github.com/crosire/reshade-shaders) `slim` branch, `Shaders/ReShade.fxh` | `fd0022170615ce0d8162d219bff07232fa6dd84f` | CC0-1.0 (in the file) |
| `shaders/include/ReShadeUI.fxh` | Refine's own: only the UI annotation macros SweetFX uses (ReShade's own file carries no licence) | | Refine's |
| `shaders/refine/RefineLiftGammaGain.fx` | Refine's own, with the math of SweetFX's `LiftGammaGain.fx` 1.1 (3an and CeeJay.dk) as single values, which vkBasalt can set from its config | | MIT, as SweetFX |
| `logo/refine.svg` | Respec's logo (`assets/logo/respec.svg`) in green, `#76b900` instead of `#0078d7` | `417dd441cce408fce326d1b240b933e9c5b548b2` | Refine's |
| `luts/*.cube` | Made by `tools/build/make-luts.py` | | Refine's |

vkBasalt sets a ReShade shader's values from its config by the uniform's name, but only single values
(bool, int, uint, float): it compiles uniforms with defaults to specialization constants
(`src/effect_reshade.cpp` at vkBasalt `v0.3.2.10`). That's why lift, gamma and gain are Refine's own shader.
