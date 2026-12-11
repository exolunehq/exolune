// Lightweight wireframe pixel shader for mWirePSO (avoids compiling the full terrain pixel shader for wireframe).
#include "Planet.hlsli"

float3 SrgbToLinear(float3 c)
{
    return c <= 0.04045 ? c / 12.92 : pow((c + 0.055) / 1.055, 2.4);
}

float4 PSMain(PSInput input, out float4 sunOut : SV_TARGET1) : SV_TARGET
{
    sunOut = 0.0;
    return float4(SrgbToLinear(input.elevation < 0.0 ? float3(0.3, 0.6, 1.0) : float3(0.6, 1.0, 0.5)), 1e-3);
}
