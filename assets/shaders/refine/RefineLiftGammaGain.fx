/*
 * Lift, gamma and gain for Refine, as single values so vkBasalt can set them from
 * its config by name (it sets only scalar uniforms). The math is SweetFX's
 * LiftGammaGain.fx 1.1 by 3an and CeeJay.dk (MIT, see ../sweetfx/LICENSE), applied
 * equally to red, green and blue.
 */

#include "ReShadeUI.fxh"

uniform float RefineLift < __UNIFORM_SLIDER_FLOAT1
	ui_min = 0.0; ui_max = 2.0;
	ui_tooltip = "Brightens (above 1) or darkens (below 1) the shadows.";
> = 1.0;
uniform float RefineGamma < __UNIFORM_SLIDER_FLOAT1
	ui_min = 0.1; ui_max = 2.0;
	ui_tooltip = "Brightens (above 1) or darkens (below 1) the midtones.";
> = 1.0;
uniform float RefineGain < __UNIFORM_SLIDER_FLOAT1
	ui_min = 0.0; ui_max = 2.0;
	ui_tooltip = "Brightens (above 1) or darkens (below 1) the highlights.";
> = 1.0;

#include "ReShade.fxh"

float3 RefineLiftGammaGainPass(float4 position : SV_Position, float2 texcoord : TexCoord) : SV_Target
{
	float3 color = tex2D(ReShade::BackBuffer, texcoord).rgb;
	color = color * (1.5 - 0.5 * RefineLift) + 0.5 * RefineLift - 0.5;
	color = saturate(color);
	color *= RefineGain;
	color = pow(abs(color), 1.0 / RefineGamma);
	return saturate(color);
}

technique RefineLiftGammaGain
{
	pass
	{
		VertexShader = PostProcessVS;
		PixelShader = RefineLiftGammaGainPass;
	}
}
