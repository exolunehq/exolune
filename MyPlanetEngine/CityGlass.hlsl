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
#include "PortLighting.hlsli"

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

StructuredBuffer<float> cityRoof : register(t42);

// Probe both sides in fixed city space. Winding or the side the viewer is on must not change the wet side.
// Distance taps leave a drying band behind projecting eaves and reject sheltered room partitions.
float SkyAccess(float3 p) {
    const int2 cell = (int2)floor((p.xy-cityRoofGrid.xy)*cityRoofGrid.z);
    if (any(cell<0) || any(cell>=(int)cityRoofGrid.w)) return 0;
    return smoothstep(-.05,.10,p.z-cityRoof[cell.y*(int)cityRoofGrid.w+cell.x]);
}
float PaneExposure(float3 p,float3 direction,float3 wind) {
    const float facing = saturate(.33-dot(direction,wind)*.12+max(direction.z,0)*.62);
    const float3 probe = direction+float3(0,0,.7);
    return facing*(.50*SkyAccess(p+.36*probe)+.34*SkyAccess(p+1.05*probe)+.16*SkyAccess(p+1.85*probe));
}
float3 BeadHash(float2 cell) {
    float3 h=frac(cell.xyx*float3(.1031,.1030,.0973));
    h+=dot(h,h.yxz+33.33);
    return frac((h.xxy+h.yzz)*h.zyx);
}
// Return the two local normal slopes and the fractional wet footprint.
// Pin each small bead to the glass. Sparse rivulets break the still field as rain collects.
float3 PaneWater(float2 uv,float wet,float footprint,float slide) {
    const float2 tile=uv*57;
    const float3 rnd=BeadHash(floor(tile));
    float2 q=(frac(tile)-(.18+.64*rnd.xy))/float2(1,1.13);
    const float r=(.044+.098*rnd.z*rnd.z)*smoothstep(rnd.y*.82,rnd.y*.82+.18,wet);
    const float aa=clamp(footprint*38,.013,.32);
    const float bead=(1-smoothstep(r-aa,r+aa,length(q)))*saturate(r/aa);
    const float2 slope=q/max(r,.01)*bead;
    // The local wind clock wraps at 4096 seconds. Each lane repeats an integer number of turns.
    const float lane=floor(uv.x*10);
    const float3 h=BeadHash(float2(lane,134.2));
    const float t=foliageWind.w*(144+floor(h.x*280))/4096;
    const float y=frac(uv.y*1.35+h.y+t+.03*sin(6.283185*t))-.5;
    const float x=frac(uv.x*10)-.22-.56*h.z+.016*sin(uv.y*31+lane)+.021*sin(uv.y*13);
    const float2 delta=float2(x*0.1,y/1.35);
    const float smear=1-smoothstep(.02,.26,delta.y);
    const float2 head=delta/float2(.0034,.006);
    const float fade=smoothstep(.12,.73,wet)*slide*(1-smoothstep(.28,.5,abs(y)));
    const float moving=(1-smoothstep(.52,1.12,length(head)))*fade;
    const float trail=(1-smoothstep(.00035,.0016+footprint,abs(delta.x)))*smear*fade
                     *smoothstep(-.002,.007,delta.y)*saturate(.0016/max(.0016,footprint));
    return float3(.48*slope+.38*head*moving+float2(delta.x*100*trail,0),
                  saturate(bead+moving+trail*.52));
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
    float3 beam=0,sky=0,ground;
    if(citySun.w<.5){
        beam=SUN_ILLUMINANCE*SunTransmittance(altitude,mu,haze);
        sky=SkyIrradiance(altitude,mu,haze);
    }
    PortLighting((uint)citySun.w,vertical,n,beam,sky,ground);
    const float3 normalLocal = mul(float4(n, 0), transpose(cityModel)).xyz;
    const float shadow = CitySunVisibility(input.local, normalLocal, true);

    // Subtle aerial perspective attenuation on distant glass/water reflection.
    const float aerial = citySun.w>.5?1:exp(-viewDist * 0.000045);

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
    // Glazed door leaves use the same path as fixed panes. Derivatives include the instance scale.
    const float3 surface=input.model*(input.propLight.w>0?input.propLight.w:1);
    const float footprint=max(length(ddx(surface)),length(ddy(surface)));
    const float wetRange=citySun.w>.5?0:cityShadowInfo.w*(1-smoothstep(16,32,viewDist));
    float3 water=0;
    float3 bend=0;
    float film=0;
    [branch] if (wetRange>.002 && cityRoofGrid.z>0) {
        const float3 pane=normalize(CityRotate(input.modelNormal,input.eye.w));
        float3 site=input.local;
        site.xy*=1-site.z/cityCamera.w;
        site.z+=dot(site.xy,site.xy)*(.5/cityCamera.w);
        const float3 wind=mul(float4(foliageWind.xyz,0),transpose(cityModel)).xyz;
        film=wetRange*max(PaneExposure(site,pane,wind),PaneExposure(site,-pane,wind));
        // Metric coordinates inherited from the pane. No screen-space drift when the eye turns.
        const float3 localNormal=normalize(input.modelNormal);
        const float3 lateral=normalize(cross(abs(localNormal.z)<.99?float3(0,0,1):float3(0,1,0),localNormal));
        const float3 verticalPane=cross(localNormal,lateral);
        const float2 chart=float2(dot(surface,lateral),dot(surface,verticalPane));
        const float detail=1-smoothstep(.002,.009,footprint);
        water=PaneWater(chart,sqrt(saturate(film)),footprint,saturate(verticalPane.z))*detail;
        const float3 offset=CityRotate(lateral*water.x+verticalPane*water.y,input.eye.w);
        bend=mul(float4(offset,0),cityModel).xyz;
        n=normalize(n+bend*sign(dot(input.normal,v)));
    }
    // Very slight architectural pane waviness so tall curtain walls catch organic sky reflections.
    const float wave = citySun.w>.5?0:sin(input.model.x * 1.4 + input.model.z * 1.1) * 0.0014;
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
    float3 added = fresnel * (envRefl * tint + sunGlint) * aerial;
    float through = saturate((1.0 - fresnel) * 0.93);
    if(citySun.w>.5){
        // A grazing interference tint on the pressure panes. Keep the
        // vehicle's clear sightline, including when facing into the light.
        float grazing=pow(1-nv,2);
        float3 coating=lerp(float3(.82,.95,1.),float3(.54,.83,1.),grazing);
        added*=coating;
        if(role==41)through=(1-fresnel)*.978;
        else{
            const float shelf=saturate(abs(dot(vertical,n)));
            const float load=.014+.032*shelf;
            const float direct=abs(dot(lightDir.xyz,n))*shadow;
            added+=load*celestialSurface[(uint)citySun.w-1].rgb*(ground+beam*direct)/PI;
            through*=1-load;
        }
    }
    // Replace part of the transmission with the deflected opaque scene. Keep indoor glazing dry.
    [branch] if (water.z>.002) {
        uint width,height;
        citySceneHdr.GetDimensions(width,height);
        const float2 offset=float2(dot(bend,camRight.xyz),-dot(bend,camUp.xyz));
        const float2 uv=(input.position.xy+offset*clamp(29/(1+.55*viewDist),2,25))/float2(width,height);
        const float4 behind=citySceneHdr.SampleLevel(linearClamp,uv,0);
        const float amount=water.z*through*.77*(abs(behind.a)<1e-6 || abs(behind.a)*1000>viewDist-.03);
        added+=behind.rgb*amount+(.016*water.z)*envRefl;
        through-=amount;
    }
    added+=.014*film*envRefl;
    through*=1-.025*film;
    return float4(added, through);
}
