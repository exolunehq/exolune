#include "Planet.hlsli"
#include "SceneExposure.hlsli"
#include "WeatherVisuals.hlsli"

Texture2D<float4> exterior : register(t0);

float4 PSMain(WeatherParticle i) : SV_Target {
    const float2 uv = i.uv;
    if (weatherKind == 2) {
        const float t = 0.5+0.5*uv.x;
        const float width = lerp(1.0,0.38,t);
        const float profile = exp2(-2.8*uv.y*uv.y/(width*width))
                            * smoothstep(0.0,0.09,t)*(1.0-smoothstep(0.26,1.0,t));
        const float alpha = profile*i.material.x*lerp(0.38,0.74,i.material.y);
        const float3 scene = exterior.Load(int3(i.position.xy,0)).rgb;
        const float exposure = max(Exposure(),0.001);
        const float brightSky = smoothstep(0.26,0.90,dot(scene,CELESTIAL_LUMA)*exposure);
        const float inAir = erosionMode.w == 0u ? exp(-max(camVertical.w,0.0)/8.0) : 0.0;
        const float3 tint = lerp(float3(0.80,0.89,1.0),float3(1.0,0.94,0.83),inAir);
        const float glint = exp2(-90.0*(t-0.15)*(t-0.15));
        // Backlit grains attenuate a bright sky. A small lit tip also reads against dark terrain or space.
        const float3 light = lerp(tint*(0.45+0.45*i.material.y)/exposure,0.43*scene,brightSky)
                           + tint*(0.24*glint/exposure);
        return float4(light*alpha,1.0-alpha);
    }
    if (weatherKind == 3) {
        const float core = exp2(-36.0*uv.y*uv.y), halo = exp2(-4.0*uv.y*uv.y);
        const float gain = min(3.5, 4.0/max(Exposure(),1.e-4));
        const float transmission = exp(-min(7.0, cloudExtinction*length(lightning.xyz)*0.001));
        return float4((core + 0.22*halo)*STROKE_TINT*gain*i.material.x*transmission, 1.0);
    }
    float pulse = 0.0;
    if (lightning.w > 0.001) pulse = lightning.w * min(1.0, 0.85/max(Exposure(),1.e-4));
    const float sunHeight = dot(camVertical.xyz,lightDir.xyz);
    const float height = max(camVertical.w,0);
    const float3 sky = SkyIrradiance(height,sunHeight,0)/PI;
    const float3 beam = SunTransmittance(height,sunHeight,0)*smoothstep(-0.02,0.12,sunHeight)*(1.0-0.76*max(airborne.x,snowState.x));
    const float x = abs(uv.x);
    float alpha;
    float3 light;
    if (weatherKind == 1) {
        const float width = pow(saturate(1.0-x*x),0.84)*(0.80-0.17*uv.x);
        const float midrib = 0.12*(1.0-uv.x*uv.x)*sin(2.6*uv.x + i.material.y*3.0);
        const float cut = width-abs(uv.y-midrib);
        alpha = i.material.x*saturate(0.5+cut/max(fwidth(cut),0.015));
        const float rib = 1.0-smoothstep(0.02,0.11+fwidth(uv.y),abs(uv.y-midrib));
        const float3 top = lerp(float3(0.12,0.18,0.035),float3(0.39,0.18,0.045),i.material.y*i.material.y);
        const float3 pigment = lerp(top,top*0.76+float3(0.14,0.15,0.075),smoothstep(-0.15,0.15,-i.material.w));
        light = (pigment + rib*float3(0.09,0.07,0.02)) * (sky + beam*(0.23+0.72*abs(i.material.z)) + 0.3*pulse);
    } else if (weatherKind == 4) {
        // Soft organic snowflake aggregate; stretches cleanly into a soft flight streak when speed is high.
        const float angle = atan2(uv.y, uv.x);
        const float clump = 1.0 + 0.14 * sin(angle * 3.0 + i.material.y * 12.566) * sin(angle * 2.0 - i.material.y * 7.5);
        const float r2 = dot(uv, uv) * (clump * clump);
        if (r2 > 1.0) discard;
        const float profile = exp2(-2.2 * r2) * (1.0 - smoothstep(0.55, 1.0, r2));
        alpha = i.material.x * i.material.w * profile * lerp(0.54, 0.88, i.material.y);
        const float fwd = pow(i.material.z, 5.0);
        const float glint = snowState.y * pow(i.material.z, 18.0)
                          * smoothstep(0.72, 0.98, sin(airborne.w * 7.5 + i.material.y * 40.0));
        // 3D snowflakes collect full-hemisphere sky scatter, reading brighter than the shadowed cloud base behind them.
        light = (1.18 * sky + beam * (0.34 + 0.80 * fwd + 0.70 * glint)) * float3(0.96, 0.98, 1.0)
              + STROKE_TINT * pulse * 0.70;
    } else {
        const float film = saturate(1.0-uv.y*uv.y)*(1.0-smoothstep(0.40,1.0,x));
        alpha = i.material.x*i.material.w*film*lerp(0.28,0.58,i.material.y);
        // A drop transmits skylight and catches directional glints. Its contrast can reverse against a bright sky.
        light = (0.72*sky + beam*(0.18+0.85*pow(i.material.z,7.0))) * float3(0.87,0.95,1.0)
              + STROKE_TINT*pulse*0.85;
    }
    return float4(alpha*light, 1.0-alpha);
}
