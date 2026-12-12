// Real transparent architectural glass (role 28) and catch-pond / waterfall water (role 29).
// Drawn into mComposite with reversed-Z depth test (no depth write), premultiplied-transmittance blend
// (Src=ONE, Dest=SRC_ALPHA) before mGlare.Draw so interior rooms, trees, mountains and sky show right
// through the panes while live SSR + physical sky + sun glints reflect cleanly on the glass and water.
#include "Planet.hlsli"
#include "Atmosphere.hlsli"
#include "PlanetMap.hlsli"
#include "City.hlsli"
#include "FoliageSequence.hlsli"
#include "OpticalSurface.hlsli"
#include "Materials.hlsli"
#include "BeachSediment.hlsli"
#include "Sea.hlsli"

Texture2D<float4> citySceneHdr : register(t0);

bool GlassSsrProject(float3 p, out float2 uv, out float z)
{
    z = dot(p, camForward.xyz);
    uv = float2(dot(p, camRight.xyz) / camRight.w, -dot(p, camUp.xyz) / camUp.w) / max(z, 0.001) * 0.5 + 0.5;
    return z > 0.08 && all(uv >= 0.0) && all(uv < 1.0);
}

// Screen-space reflection against opaque mHdrTarget (radial depth km in .a).
// Keep depth point sampled, fade silhouette jumps and filter radiance separately.
float4 GlassTraceSsr(float3 p, float3 r, float viewDist)
{
    const float backFade = 1.0 - smoothstep(.70, .96, dot(r, -normalize(p)));
    if (viewDist > 160.0 || backFade <= 0.0) return 0.0;
    uint w, h;
    citySceneHdr.GetDimensions(w, h);
    const int2 dims = int2(w, h);
    float travel = max(0.045, 0.003 * viewDist);
    float stepLen = max(0.070, 0.006 * viewDist);
    float prevTravel = 0.0;
    [loop] for (uint i = 0u; i < 22u; ++i)
    {
        const float3 q = p + r * travel;
        float2 uv;
        float z;
        if (!GlassSsrProject(q, uv, z)) break;
        const int2 px = clamp(int2(uv * dims), int2(0, 0), dims - 1);
        const float4 sampleHdr = citySceneHdr.Load(int3(px, 0));
        const float sceneDist = abs(sampleHdr.a) * 1000.0;
        const float rayDist = length(q);
        const float thickness = max(.13 + .005 * sceneDist, stepLen * 1.45);
        if (sceneDist > 0.1 && rayDist > sceneDist && rayDist < sceneDist + thickness)
        {
            float lo = prevTravel, hi = travel;
            float2 bestUv = uv;
            float4 best = sampleHdr;
            [unroll] for (uint b = 0u; b < 5u; ++b)
            {
                const float mid = 0.5 * (lo + hi);
                const float3 mq = p + r * mid;
                float2 muv;
                float mz;
                if (GlassSsrProject(mq, muv, mz))
                {
                    const float4 ms = citySceneHdr.Load(int3(clamp(int2(muv * dims), int2(0, 0), dims - 1), 0));
                    const float md = abs(ms.a) * 1000.0;
                    if (md > 0.1 && length(mq) > md) { hi = mid; bestUv = muv; best = ms; }
                    else lo = mid;
                }
            }
            const float2 edge = min(bestUv, 1.0 - bestUv);
            const float edgeFade = smoothstep(0.0, 0.08, min(edge.x, edge.y));
            const float distFade = 1.0 - smoothstep(95.0, 160.0, viewDist);
            const float accuracy = abs(length(p + hi*r) - abs(best.a)*1000.0);
            const float tolerance = .028 + .006*viewDist + stepLen*.14;
            const float confidence = 1.0 - smoothstep(.25*tolerance, tolerance, accuracy);
            const float4 filtered = citySceneHdr.SampleLevel(linearClamp,bestUv,0);
            const float sameSurface = 1.0 - smoothstep(.01,.08,abs(filtered.a-best.a)*1000.0);
            return float4(lerp(best.rgb, filtered.rgb, sameSurface), edgeFade * distFade * backFade * confidence);
        }
        prevTravel = travel;
        travel += stepLen;
        stepLen *= 1.24;
    }
    return 0.0;
}

// Wavelength filtering keeps unresolved capillary waves in the facet
// variance. Model-space axes follow each building's rotation on the planet.
float3 GardenWaterNormal(CityPixel input,float3 plane,float3 axisX,float3 axisY,
                         out float foam,out float variance,out bool sheet)
{
    const float t=foliageWind.w;
    const float3 dx=ddx(input.pos),dy=ddy(input.pos);
    const float2 du=ddx(input.uv),dv=ddy(input.uv);
    const float width=max(length(dx),length(dy));
    const float fine=1-smoothstep(.005,.030,width);
    const float coarse=1-smoothstep(.030,.120,width);
    // UV0 carries metres from the actual impact. A second chart on the
    // spout measures travel along the stream. Older banks use box UVs.
    const bool metric=input.uv.x>90;
    const float2 chart=float2(input.uv.x-100,1-input.uv.y);
    sheet=metric?chart.y< -8:abs(input.modelNormal.z)<.80;
    float2 slope;
    if(sheet){
        const float2 q=metric?float2(chart.x,-chart.y-10):float2(input.model.x,-input.model.z);
        // Use the surface Jacobian so a turn in the spout carries the
        // narrow streaks along its tangent, even through the vertical drop.
        const float det=du.x*dv.y-du.y*dv.x;
        if(metric&&abs(det)>1e-12){
            axisX=normalize((dx*dv.y-dy*du.y)*sign(det));
            axisY=normalize((dy*du.x-dx*dv.x)*sign(det));
        }
        float2 flow=q*float2(65,13)-float2(0,20*t);
        const float streak=sin(flow.x+1.6*sin(.61*flow.y+flow.x*.39));
        slope=float2(.055*streak+.022*sin(2.6*flow.x-flow.y),
                     .034*sin(flow.y+1.2*streak))*fine;
        const float fall=1-abs(input.modelNormal.z);
        foam=(.045+.32*saturate(fall))*(.85+fine*(.35*streak+.24*sin(2*flow.y)));
        variance=.00045+.003*(1-fine);
    }else{
        const float2 q=metric?chart:input.model.xy;
        const float radius=length(q);
        const float atten=metric?exp(-1.32*radius):0;
        const float2 radial=q/max(.001,radius);
        // Dispersion of outward gravity waves, omega = sqrt(g k).
        const float phase=31.0*radius-sqrt(9.81*31.0)*t;
        const float ring=.060*sin(phase)+.017*fine*sin(59.0*radius-sqrt(9.81*59.0)*t);
        const float a=16*q.x+8*q.y-5.3*t,b=19*q.y-12*q.x-4.1*t;
        slope=coarse*(radial*atten*ring+.010*float2(sin(a),cos(b)))
             +.005*fine*float2(sin(2.6*a-b),cos(3.2*b+a));
        const float turbulence=lerp(.5,GlassNoise(q*37+radial*(.2*phase)),fine);
        foam=metric?(1-smoothstep(.06,.43,radius))*(.17+.55*turbulence+.095*coarse*sin(phase)):0;
        variance=.00013+.00022*(1-coarse)+.00085*atten;
    }
    return normalize(plane-axisX*slope.x-axisY*slope.y);
}

float4 PSMain(CityPixel input) : SV_TARGET
{
    uint2 pixel = uint2(input.position.xy);
    uint hash = pixel.x * 0x8da6b343u ^ pixel.y * 0xd8163841u;
    hash ^= hash >> 16; hash *= 0x7feb352du; hash ^= hash >> 15; hash *= 0x846ca68bu; hash ^= hash >> 16;
    uint flags = (uint)(taa.z + 0.5);
    uint phase = (flags & 4096u) != 0 ? ((flags >> 3) & 63u) : 0;
    const float noise = FoliageSequence(phase, 1, hash);
    if (input.detail.z > 0.5) { if (noise < abs(input.detail.y)) discard; }
    else if (noise >= input.detail.y) discard;

    const CityMaterial m = cityMaterials[input.material];
    const uint role = (uint)m.properties.w;
    const float viewDist = length(input.pos);
    const float3 v = -input.pos / max(viewDist, 1e-4);
    const float3 up = camVertical.xyz;
    const float3 vertical = normalize(mul(float4(0, 0, 1, 0), cityModel).xyz);
    float3 n = normalize(input.normal);
    if (dot(n, v) < 0.0) n = -n;

    const float altitude = max(camVertical.w, 0.0);
    const float mu = dot(up, lightDir.xyz);
    const float haze = RegionalGround(PlanetDirection(up));
    const float3 beam = SUN_ILLUMINANCE * SunTransmittance(altitude, mu, haze);
    const float3 sky = SkyIrradiance(altitude, mu, haze);
    const float3 ground = (sky + beam * max(dot(vertical, lightDir.xyz), 0.0)) * 0.16;
    const float3 normalLocal = mul(float4(n, 0), transpose(cityModel)).xyz;
    const float shadow = CitySunVisibility(input.local, normalLocal, true);

    // Subtle aerial perspective attenuation on distant glass/water reflection.
    const float aerial = exp(-viewDist * 0.000045);

    if (role == 29)
    {
        const float3 axisX=normalize(mul(float4(CityRotate(float3(1,0,0),input.eye.w),0),cityModel).xyz);
        const float3 axisY=cross(vertical,axisX);
        float foam,variance;
        bool sheet;
        n=GardenWaterNormal(input,n,axisX,axisY,foam,variance,sheet);
        // Use the same sky integration and source glint as inland water.
        // A screen-space hit replaces only the sky part of reflection.
        gReflectionSteps=3u;
        const WaterReflection water=ReflectOnWater(vertical,n,v,lightDir.xyz,axisX,
                                                    variance.xx,(variance+.001).xx,altitude,beam*shadow);
        const float3 r = reflect(-v, n);
        const float4 ssr=GlassTraceSsr(input.pos+n*.014,r,viewDist);
        const float3 reflected=lerp(water.radiance,water.sunRadiance+water.fresnel*ssr.rgb,ssr.a);
        // Near a rock or stone lip the view path is short. Fade attenuation
        // continuously using opaque radial depth, with a thin sheet at the lip.
        const float bed=abs(citySceneHdr.Load(int3(pixel,0)).a)*1000;
        const float path=sheet?.12:clamp(bed-viewDist,0,1.25);
        const float transmission=exp(-2.7*path);
        const float3 incident=(sky+beam*saturate(dot(n,lightDir.xyz))*shadow)/PI;
        const float3 scatter=m.color.rgb*incident*.52*(1-transmission);
        const float3 added=lerp(reflected+(1-water.fresnel)*scatter,incident*.68,foam)*aerial;
        const float through=saturate((1-water.fresnel)*transmission*(1-foam));
        return float4(added, through);
    }

    // Role 28: Physically based double-pane low-iron architectural glass.
    // Very slight architectural pane waviness so tall curtain walls catch organic sky reflections.
    const float wave = sin(input.model.x * 1.4 + input.model.z * 1.1) * 0.0014;
    const float3 tAxis = normalize(cross(abs(n.z) < 0.9 ? float3(0, 0, 1) : float3(1, 0, 0), n));
    n = normalize(n + tAxis * wave);

    const float nv = saturate(dot(n, v));
    const float single = GlassFresnel(nv);
    const float fresnel = 2.0 * single / (1.0 + single); // exact double-pane internal reflection series
    const float3 r = reflect(-v, n);
    const float ru = dot(r, vertical);

    // The local visibility of the opaque frame reduces the open-sky fallback.
    float3 envRefl = lerp(ground / PI, sky / PI * (1.30 - 0.60 * saturate(ru)), smoothstep(-0.08, 0.10, ru));
    envRefl *= lerp(.35,1,saturate(input.ambient));
    const float4 ssr = GlassTraceSsr(input.pos + n * 0.03, r, viewDist);
    envRefl = lerp(envRefl, ssr.rgb, ssr.a * 0.88);

    // Broaden the solar glint as the projected pane becomes subpixel.
    const float rs = saturate(dot(r, lightDir.xyz));
    const float spread=max(dot(ddx(r),ddx(r)),dot(ddy(r),ddy(r)));
    const float power=rcp(1.0/2200.0+.25*spread);
    const float3 sunGlint = beam * shadow * (pow(rs,power)*(.025*power) + pow(rs, 160.0) * 0.55);

    // Low-iron glazing reflects a slightly cool tint and transmits most light head-on.
    const float3 tint = lerp(float3(0.92, 0.98, 0.98), m.color.rgb, 0.20);
    const float3 added = fresnel * (envRefl * tint + sunGlint) * aerial;
    const float through = saturate((1.0 - fresnel) * 0.93);
    return float4(added, through);
}
