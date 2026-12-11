#include "Celestial.hlsli"
Texture2D<float4> skyScene : register(t0);
Texture2D<float4> skyTransport : register(t4);
TextureCube<float4> galaxyCube : register(t5);
SamplerState celestialSampler : register(s0);

// Two remote stellar systems, inclined 3D ellipsoids with a thin dusty plane and central bulge.
float3 RemoteGalaxy(float3 ray,float3 centre,float scale,float tilt) {
    centre=normalize(centre);
    const float forward=dot(ray,centre);
    if(forward<=0.0) return 0.0;
    const float3 right=normalize(cross(float3(0,1,0),centre)), up=cross(centre,right);
    const float2 q=float2(dot(ray,right),dot(ray,up))/forward/scale;
    if(dot(q,q)>16.0) return 0.0;
    float3 light=0.0,transmission=1.0;
    [unroll] for(uint k=0;k<16;++k) {
        const float depth=-3.0+(k+.5)*.375;
        const float3 p=float3(q.x,q.y*cos(tilt)+depth*sin(tilt),depth*cos(tilt)-q.y*sin(tilt));
        const float r=length(p.xy),angle=atan2(p.y,p.x);
        const float arms=pow(.5+.5*cos(2.0*angle-5.0*log(max(r,.12))),4.0);
        const float disk=exp(-r*1.6)*exp(-abs(p.z)*12.0);
        const float bulge=exp(-length(p*float3(3,3,5))*2.0);
        const float dust=disk*(.3+2.0*arms)*1.5;
        const float3 emit=disk*(.35+arms)*float3(.65,.8,1.0)+bulge*float3(1.0,.8,.55);
        light+=transmission*emit*.375*8e-8;
        transmission*=exp(-dust*.375*float3(.7,1.0,1.4));
    }
    return light;
}
float4 PSMain(float4 position:SV_POSITION):SV_TARGET {
    float2 size; skyScene.GetDimensions(size.x,size.y);
    const int3 pixel=int3(position.xy,0);
    const float3 transport=skyTransport.Load(pixel).rgb;
    // An extended source adds radiance through the air. Its final contrast is
    // set by the visible foreground in ToneMap. Skip the volume under bright skies.
    const float background=dot(skyScene.Load(pixel).rgb,CELESTIAL_LUMA);
    const float visibility=1.0-smoothstep(0.18/32.0,0.18/8.0,background);
    if(taa.y>.5 || dot(transport,1.0/3.0)<.002 || visibility<.001) return 0.0;
    const float3 world=CelestialWorld(CelestialRay(position.xy,size));
    float3 radiance=galaxyCube.SampleLevel(celestialSampler,world,0.0).rgb*1.0e-8;
    radiance+=RemoteGalaxy(world,float3(-.82,.42,.39),.023,1.04);
    radiance+=RemoteGalaxy(world,float3(.25,-.58,-.77),.007,.48);
    // Unresolved stellar background; no artificial parallax within a solar system.
    radiance+=float3(.75,.83,1.0)*1.2e-9;
    return float4(radiance*transport*visibility,0);
}
