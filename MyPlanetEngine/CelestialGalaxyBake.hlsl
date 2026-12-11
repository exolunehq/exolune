#include "Celestial.hlsli"

RWTexture2DArray<float4> outGalaxy : register(u0);

static const float GALAXY_CUBE_SCALE = 1.0e8;

float3 CubeFaceDirection(uint face, float2 uv) {
    const float u = uv.x * 2.0 - 1.0;
    const float v = uv.y * 2.0 - 1.0;
    float3 d;
    if (face == 0u)      d = float3( 1.0, -v, -u);
    else if (face == 1u) d = float3(-1.0, -v,  u);
    else if (face == 2u) d = float3(   u,  1.0,  v);
    else if (face == 3u) d = float3(   u, -1.0, -v);
    else if (face == 4u) d = float3(   u, -v,  1.0);
    else                 d = float3(  -u, -v, -1.0);
    return normalize(d);
}

// Kiloparsecs: the observer sits inside a stellar disk, behind nearer absorbing dust.
// Fixed quadrature through a 3D density field, baked once at startup into a 512x512x6 cubemap.
float3 GalacticRadiance(float3 world) {
    const float3 ray=GalaxyFrame(world), origin=float3(8.2,0,.025);
    float3 light=0.0, transmission=1.0;
    [loop] for(uint k=0;k<40;++k) {
        const float a=float(k)/40.0,b=float(k+1)/40.0;
        const float start=32.0*a*a,end=32.0*b*b,ds=end-start;
        const float3 p=origin+ray*(.5*(start+end));
        const float r=length(p.xy), theta=atan2(p.y,p.x);
        const float broad=CelestialNoise(p*.75);
        const float warp=.06*sin(p.x*.7)+.04*sin(p.y*.9)+.16*(broad-.5);
        const float z=p.z-warp;
        const float arms=pow(.5+.5*cos(4.0*theta-7.5*log(max(r,.4))),5.0);
        const float n=CelestialNoise(p*2.1), fine=CelestialNoise(p*6.8);
        const float disk=exp(-r/5.2)*exp(-abs(z)/.29);
        const float thick=exp(-r/4.2)*exp(-abs(z)/.85);
        const float bulge=exp(-length(p/float3(1.8,1.05,.8))*1.5);
        const float dust=exp(-abs(z)/(.065+.065*broad))*exp(-r/7.0)*(.2+2.5*arms)
            *(.08+pow(1.8*n,4.0))*(.5+fine)*2.1;
        const float3 optical=dust*float3(.72,1.0,1.38)*ds;
        const float3 stepT=exp(-optical);
        const float3 emission=(disk*(.32+2.1*arms)*(.25+1.3*n*n+.5*fine*fine)*float3(.78,.86,1.0)
            +.22*thick*float3(.85,.86,.90)+1.6*bulge*float3(1.0,.78,.50))*4.0e-8;
        const float3 integral=lerp(1.0-.5*optical,(1.0-stepT)/max(optical,1e-8),step(.001,optical));
        light+=transmission*emission*ds*integral;
        transmission*=stepT;
    }
    return light;
}

[numthreads(8, 8, 1)]
void CSMain(uint3 tid : SV_DispatchThreadID) {
    uint w, h, slices;
    outGalaxy.GetDimensions(w, h, slices);
    if (tid.x >= w || tid.y >= h || tid.z >= slices) return;
    const float2 uv = (float2(tid.xy) + 0.5) / float2(w, h);
    const float3 world = CubeFaceDirection(tid.z, uv);
    outGalaxy[tid] = float4(GalacticRadiance(world) * GALAXY_CUBE_SCALE, 0.0);
}
