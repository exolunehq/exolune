// Directional incident light at the wearer's position, before eye adaptation, visor optics and HUD.
#include "Planet.hlsli"
#include "Atmosphere.hlsli"
#include "CanopyLighting.hlsli"
#include "WeatherVisuals.hlsli"

Texture2D<float4> scene : register(t0);
Texture2D<float4> overlay : register(t5);
Texture2D<float4> skyTransmission : register(t6);
Texture2D<float4> lastEnvironment : register(t11);
cbuffer VisorCapture : register(b2) { float2 blendRate, mapSize; }

float4 IncidentSample(float2 uv) {
    const float4 world = scene.SampleLevel(linearClamp,uv,0);
    const float4 layer = overlay.SampleLevel(linearClamp,uv,0);
    const float3 light = world.rgb*saturate(layer.a) + layer.rgb;
    const float4 skyPath = skyTransmission.SampleLevel(linearClamp,uv,0);
    const float visible = max(dot(skyPath.rgb,CELESTIAL_LUMA),skyPath.a)*saturate(layer.a);
    // Narrow solar highlights are evaluated at display resolution, with the measured directional visibility.
    return float4(clamp(light,0.0,4.0),saturate(visible));
}

float4 UnseenLight(float3 ray) {
    const bool lunar = erosionMode.w != 0;
    const uint body = max(erosionMode.w,1u)-1u;
    const float3 up = lunar ? -normalize(celestialPosition[body].xyz) : camVertical.xyz;
    const float3 sun = lunar ? celestialLight[body].xyz : lightDir.xyz;
    const float mu = dot(ray,up), muS = dot(up,sun);
    float3 sky = 0, irradiance;
    float visibility;
    if (lunar) {
        irradiance = SUN_ILLUMINANCE*(celestialLight[body].w*saturate(muS)
                    + PlanetShine(-camVertical.xyz*(PLANET_RADIUS_KM+camVertical.w),up));
        visibility = 1.0;
    } else {
        const float h = max(camVertical.w,0.001);
        const float cloud = saturate(max(airborne.x,cloudExtinction*0.15));
        const CanopyTransport shelter = CanopyLight(camPlane.w,0,muS);
        const float3 diffuse = SkyIrradiance(h,muS,0);
        irradiance = diffuse*shelter.sky + SUN_ILLUMINANCE*SunTransmittance(h,muS,0)*saturate(muS)*shelter.direct*(1.0-cloud);
        ShadowRay unshadowed = (ShadowRay)0;
        float3 transmission;
        bool groundHit;
        sky = IntegrateScattering(h,max(mu,0.01),muS,dot(ray,sun),1.e7,5,true,unshadowed,transmission,groundHit);
        sky = lerp(sky+NIGHT_IRRADIANCE/PI,diffuse/PI,cloud)*shelter.sky;
        visibility = dot(transmission,CELESTIAL_LUMA)*(1.0-cloud)*shelter.direct;
    }
    // The lower hemisphere takes its colour from nearby surfaces the wearer can actually see.
    float3 ground = 0.13*irradiance/PI;
    float weight = 1.0;
    [unroll] for (int i=0; i<3; ++i) {
        const float4 sample = scene.SampleLevel(linearClamp,float2(0.20+0.30*i,0.83),0);
        if (sample.a != 0) { ground += max(sample.rgb,0); weight += 1.0; }
    }
    const float above = smoothstep(-0.15,0.18,mu);
    return float4(lerp(ground/weight,sky,above),above*visibility);
}

float4 PSMain(float4 pixel : SV_Position) : SV_Target {
    const float lon = ((pixel.x-1.0)/(mapSize.x-2.0)-0.5)*(2.0*PI);
    const float lat = (0.5-pixel.y/mapSize.y)*PI;
    float sl,cl,sp,cp;
    sincos(lon,sl,cl); sincos(lat,sp,cp);
    const float3 geographic = float3(cp*cl,sp,cp*sl);
    const float3 ray = float3(dot(geographic,faceX.xyz),dot(geographic,faceY.xyz),dot(geographic,faceZ.xyz));
    const float forward = dot(ray,camForward.xyz);
    const float2 uv = 0.5+0.5*float2(dot(ray,camRight.xyz)/camRight.w,-dot(ray,camUp.xyz)/camUp.w)/max(forward,0.1);
    const float2 margin = min(uv,1.0-uv);
    const float observed = forward > 0 ? smoothstep(0.005,0.075,min(margin.x,margin.y)) : 0;
    const float2 du = 0.25*ddx(uv), dv = 0.25*ddy(uv);
    float4 light = 0;
    if (observed < 1.0) light = UnseenLight(ray);
    if (observed > 0.0) {
        const float4 measured = 0.25*(IncidentSample(uv-du-dv)+IncidentSample(uv+du-dv)
                                    +IncidentSample(uv-du+dv)+IncidentSample(uv+du+dv));
        light = lerp(light,measured,observed);
    }
    if (blendRate.y >= 1.0) return light;
    const float4 previous = lastEnvironment.Load(int3(pixel.xy,0));
    return lerp(previous,light,lerp(blendRate.y,blendRate.x,observed));
}
