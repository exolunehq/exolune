// One parametric FFT surface for displacement, normal, roughness and foam.
#ifndef OCEAN_SURFACE_HLSLI
#define OCEAN_SURFACE_HLSLI
#include "OceanUniform.hlsli"
Texture2DArray<float4> oceanDisplacement : register(t11);
Texture2DArray<float4> oceanDerivatives : register(t12);
Texture2DArray<float4> oceanMoments : register(t13);
Texture2DArray<float4> oceanPores : register(t14);
Texture2DArray<float4> oceanFoam0 : register(t15);
Texture2DArray<float4> oceanFoam1 : register(t16);
SamplerState oceanSampler : register(s2);
float OceanDepthFade(uint c,float elevation) {
    // Waves keep their height until the bed breaks them, near the depth they are high.
    return smoothstep(0.0,max(1.0,min(0.05*oceanLengths[c],2.5*surfSea.x)),max(-elevation,0.0));
}
#ifdef SURF_ZONE
#include "SurfFoam.hlsli"
// 0: height over the sea level, share against the long waves, foam, wet film. 1: how far the water carried each web of foam (m).
Texture2DArray<float4> surfZone : register(t98);
float SurfWindow(float2 rest) { return surfOrigin.w*(1.0-smoothstep(200.0,240.0,max(abs(rest.x),abs(rest.y)))); }
float4 SurfAt(float2 rest) { return surfZone.SampleLevel(oceanSampler,float3(rest*surfOrigin.z+surfOrigin.xy,0),0.0); }
// The same through a cubic B-spline: the pixels must not show the cells' squares.
float4 SurfSmooth(float2 rest) {
    const float2 p=(rest*surfOrigin.z+surfOrigin.xy)*SURF_N-0.5,i=floor(p),f=p-i,g=1.0-f;
    const float2 w0=g*g*g/6.0,w1=(4.0-3.0*f*f*(2.0-f))/6.0,w3=f*f*f/6.0,w2=1.0-w0-w1-w3;
    const float2 a=(i+w1/(w0+w1)-0.5)/SURF_N,b=(i+1.5+w3/(w2+w3))/SURF_N,s=w2+w3;
    return lerp(lerp(surfZone.SampleLevel(oceanSampler,float3(a,0),0.0),surfZone.SampleLevel(oceanSampler,float3(b.x,a.y,0),0.0),s.x),
                lerp(surfZone.SampleLevel(oceanSampler,float3(a.x,b.y,0),0.0),surfZone.SampleLevel(oceanSampler,float3(b,0),0.0),s.x),s.y);
}
// The share of white in a pixel, for the foam the surf holds there; lumps: broken water's lit and shaded heaps.
float SurfLace(float2 rest,float cover,float footprint,float time,out float lumps) {
    const float2 uv=rest*surfOrigin.z+surfOrigin.xy;
    const float4 drift=surfZone.SampleLevel(oceanSampler,float3(uv,1),0.0);
    const float2 weight=SurfDriftWeights(time);
    // Uneven over tens of metres, whole where it is fresh.
    const float2 patch=SurfNoise(uv*SURF_N/32.0,SURF_N/32,21u)+SurfNoise(uv*SURF_N/8.0,SURF_N/8,23u)*0.6;
    cover=saturate(cover*(1.0+0.6*patch.x*(1.0-cover)));
    float open=1.0;lumps=1.0;
    // One web thins out as the other thickens; both together keep the cover.
    [unroll]for(uint k=0;k<2;++k) {
        const float share=1.0-pow(1.0-0.998*cover,weight[k]);
        [branch]if(share>0.01) {
            float lost;
            const float h=SurfWeb(uv*SURF_N-(k==0?drift.xy:drift.zw),40u*k,footprint,lost);
            const float soft=0.03+0.06*footprint+1.6*lost,level=SurfLevel(share);
            open*=1.0-smoothstep(-soft,soft,level-h)*smoothstep(0.0,0.04,share);
            lumps-=weight[k]*0.9*(h-0.24)*(1.0-smoothstep(0.12,0.8,footprint));
        }
    }
    lumps=clamp(lumps,0.7,1.15);
    return 1.0-open;
}
#endif
float3 OceanGeometry(float2 rest,float cell,float elevation,float longWaves=1.0) {
    float3 displacement=0.0;
    [unroll]for(uint c=0;c<OCEAN_CASCADES;++c) {
        float lod=log2(max(cell/(oceanLengths[c]/OCEAN_N),1.0))+0.5;
        if(lod<8.0) displacement+=(c<2?longWaves:1.0)*OceanDepthFade(c,elevation)
            *oceanDisplacement.SampleLevel(oceanSampler,float3(rest/oceanLengths[c]+oceanOrigin[c].xy,c),lod).xyz;
    }
    return displacement;
}
// The sea over a vertex, from its own height or the sea level where it is lower. The surf climbs the shore and bares the bed.
float3 SeaDisplacement(float2 rest,float cell,float elevation) {
#ifdef SURF_ZONE
    const float window=SurfWindow(rest);
    [branch]if(window>0.0 && elevation<SURF_TOP) {
        const float4 s=SurfAt(rest);const float share=window*s.y;
        float3 d=0.0;
        if(elevation<0.0) d=OceanGeometry(rest,cell,elevation,1.0-share);
        d.y=max(d.y+share*s.x,elevation)-max(elevation,0.0);
        return d;
    }
#endif
    if(elevation<0.0) return OceanGeometry(rest,cell,elevation);
    return 0.0;
}
struct OceanSurfaceData {
    float2 slope;float3 jacobian;float3 lost;float3 whole;
    float incidentHeight, heightLost, heightWhole; // before shoaling damping; shared FFT means and moments
};
OceanSurfaceData OceanRead(float2 rest,float2 dx,float2 dy,float elevation) {
    OceanSurfaceData r=(OceanSurfaceData)0;
    const float fp = max(length(dx), length(dy));
    float longWaves=1.0;
#ifdef SURF_ZONE
    const float window=SurfWindow(rest);
    [branch]if(window>0.0) {
        const float share=window*SurfAt(rest).y;
        longWaves=1.0-share;
        r.slope=share*clamp(0.5*float2(SurfAt(rest+float2(1,0)).x-SurfAt(rest-float2(1,0)).x,
                                       SurfAt(rest+float2(0,1)).x-SurfAt(rest-float2(0,1)).x),-1.2,1.2);
    }
#endif
    [unroll]for(uint c=0;c<OCEAN_CASCADES;++c) {
        float inv=1.0/oceanLengths[c], fade=OceanDepthFade(c,elevation)*(c<2?longWaves:1.0);
        float4 total=oceanMoments.SampleLevel(oceanSampler,float3(0.5,0.5,c),8.0);
        // Past 2x cascade tile size, mips collapse identically to mip-8 total moment: skip 3 SampleGrad fetches.
        [branch] if (fp > 2.0 * oceanLengths[c]) {
            float3 m = total.xyz * fade * fade;
            r.lost += m;
            r.whole += m;
            r.heightLost += total.w;
            r.heightWhole += total.w;
            continue;
        }
        float3 uv=float3(rest*inv+oceanOrigin[c].xy,c);
        float4 d=oceanDerivatives.SampleGrad(oceanSampler,uv,dx*inv,dy*inv)*fade;
        float4 incident=oceanDisplacement.SampleGrad(oceanSampler,uv,dx*inv,dy*inv), a=incident*fade;
        float4 moments=oceanMoments.SampleGrad(oceanSampler,uv,dx*inv,dy*inv);
        float3 m=moments.xyz*fade*fade;
        r.slope+=d.xy;r.jacobian+=float3(d.z,a.w,d.w);
        r.lost+=float3(max(m.x-d.x*d.x,0.0),max(m.y-d.y*d.y,0.0),m.z-d.x*d.y);
        r.whole+=total.xyz*fade*fade;
        r.incidentHeight+=incident.y;
        r.heightLost+=max(moments.w-incident.y*incident.y,0.0);
        r.heightWhole+=total.w;
    }
    return r;
}
float4 OceanStoredFoam(float2 rest,float2 dx,float2 dy,uint level) {
    float inv=1.0/oceanFoamOrigin[level].w;
    float3 uv=float3(rest*inv+oceanFoamOrigin[level].xy,level);
    if(oceanRender.x<0.5) return oceanFoam0.SampleGrad(oceanSampler,uv,dx*inv,dy*inv);
    return oceanFoam1.SampleGrad(oceanSampler,uv,dx*inv,dy*inv);
}
float3 TransformCovariance(float3 c,float3 inverseJ) {
    float a=inverseJ.x,b=inverseJ.y,d=inverseJ.z;
    return float3(a*a*c.x+b*b*c.y+2*a*b*c.z,
                  b*b*c.x+d*d*c.y+2*b*d*c.z,
                  a*b*c.x+b*d*c.y+(a*d+b*b)*c.z);
}
#endif
