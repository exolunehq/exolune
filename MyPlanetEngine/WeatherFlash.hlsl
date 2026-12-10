#include "Planet.hlsli"
#include "SceneExposure.hlsli"
#include "WeatherVisuals.hlsli"
Texture2D<float4> worldImage : register(t0);

float4 PSMain(float4 pixel : SV_Position) : SV_Target {
    uint width,height;
    worldImage.GetDimensions(width,height);
    const float2 ndc = pixel.xy/float2(width,height)*float2(2,-2) + float2(-1,1);
    const float3 ray = normalize(camForward.xyz + camRight.xyz*camRight.w*ndc.x + camUp.xyz*camUp.w*ndc.y);
    const float4 scene = worldImage.Load(int3(pixel.xy,0));
    const float metres = abs(scene.a)*1000.0, range = length(lightning.xyz);
    const float3 hit = ray*metres;
    if (metres > 0.0 && shipSphere.w > 0.0 && length(hit-shipSphere.xyz) < shipSphere.w) return float4(0,0,0,1);
    const float vertical = dot(ray,camVertical.xyz);
    float transmission = 1.0;
    float3 rainLight = 0.0;
    if (airborne.x > 0.015 || snowState.x > 0.015) {
        // Nearby precipitation veils a distant ridge more than a tree in front of the observer.
        // Stop at the cloud base along an upward ray. In-cloud extinction already belongs to the cloud pass.
        const float layer = max(120.0,2000.0-camVertical.w*1000.0);
        const float travel = min(scene.a == 0 ? 2400.0 : metres, min(2400.0,layer/max(vertical,0.01)));
        const float3 worldRay = faceX.xyz*ray.x + faceY.xyz*ray.y + faceZ.xyz*ray.z;
        const float3 site = detailAnchor.xyz*detailOrigin.w + detailOrigin.xyz + 0.62*travel*worldRay;
        const float sunHeight = dot(camVertical.xyz,lightDir.xyz);
        const float3 skylight = SkyIrradiance(max(camVertical.w,0),sunHeight,0)/PI;
        const float3 forwardSun = SunTransmittance(max(camVertical.w,0),sunHeight,0)*smoothstep(-0.015,0.12,sunHeight)
                                * (0.035+0.13*pow(saturate(dot(ray,lightDir.xyz)),6.0));
        float depthRain = 0.0, depthSnow = 0.0;
        float3 rainScat = 0.0, snowScat = 0.0;
        if (airborne.x > 0.015) {
            const float bands = 0.74 + 0.17*sin(dot(site,float3(0.0025,0.0011,-0.0022))+airborne.w*0.09817477)
                                     + 0.09*sin(dot(site,float3(-0.0051,0.0027,0.0019))-airborne.w*0.19634954);
            depthRain = airborne.x*airborne.x*travel*0.00059*bands/(1.0+0.12*cloudExtinction);
            rainScat = (skylight*0.78+forwardSun)*float3(0.88,0.94,1.0);
        }
        if (snowState.x > 0.015) {
            const float3 windWorld = faceX.xyz*foliageWind.x + faceY.xyz*foliageWind.y + faceZ.xyz*foliageWind.z;
            const float3 snowSite = site - windWorld*(airborne.w*0.75);
            const float squall = 0.72 + 0.18*sin(dot(snowSite,float3(0.0038,0.0017,-0.0031)))
                                      + 0.10*sin(dot(snowSite,float3(-0.0079,0.0033,0.0042))+airborne.w*0.09817477);
            // Snow falls far slower than rain for the same mass flux, giving stronger visibility reduction and brighter scatter.
            const float snowK = lerp(0.00105, 0.00150, snowState.y);
            depthSnow = snowState.x*snowState.x*travel*snowK*squall/(1.0+0.10*cloudExtinction);
            snowScat = (skylight*0.94+forwardSun*1.25)*float3(0.95,0.97,1.0);
        }
        const float depthTotal = depthRain + depthSnow;
        transmission = exp(-depthTotal);
        const float3 veilScat = depthTotal > 1.e-6 ? (rainScat*depthRain + snowScat*depthSnow)/depthTotal : 0.0;
        rainLight = (1.0-transmission)*veilScat;
    }
    if (lightning.w <= 0.001) return float4(rainLight,transmission);
    const float forward = saturate(dot(ray,lightning.xyz/max(range,1.0)));
    const float sky = scene.a == 0 ? 1.0 : smoothstep(range*0.55,range*1.25,metres);
    const float inAir = scene.a == 0 ? 1.0 : smoothstep(2.0,85.0,metres);
    const float diffuse = saturate(cloudExtinction*0.14);
    const float beam = 0.15*pow(forward,5.0) + lerp(0.68,0.39,diffuse)*pow(forward,lerp(22.0,5.0,diffuse));
    const float ceiling = smoothstep(-0.12,0.32,dot(ray,camVertical.xyz));
    const float pulse = lightning.w * min(0.95,0.75/max(Exposure(),1.e-4));
    // Illuminate the cloud around the discharge and scatter through the intervening shower.
    const float glow = (0.018 + beam) * inAir * lerp(0.18,1.0,sky) * lerp(0.22,1.0,ceiling);
    const float3 n = cross(ddx(hit),ddy(hit));
    const float3 normal = n*(sign(-dot(n,ray))*rsqrt(max(dot(n,n),1.e-12)));
    const float3 toLight = lightning.xyz-hit;
    const float diffuseLit = saturate(dot(normal,toLight)*rsqrt(max(dot(toLight,toLight),0.01)));
    const float3 bounce = (0.013 + min(scene.rgb,0.7)*0.17)*(1.0-sky)*(0.12+diffuseLit)*smoothstep(1.5,8,metres);
    return float4(rainLight+STROKE_TINT*pulse*(glow+bounce),transmission);
}
