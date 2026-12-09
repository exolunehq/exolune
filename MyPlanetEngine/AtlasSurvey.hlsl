// Refine regional chart candidates against the same natural ground used by the flight deck.
// One bounded batch runs when a seed's survey is first built.
#define CITY_NATURAL_RELIEF
#include "Relief.hlsli"
#include "SurfaceProbe.hlsli"

struct Transect { float4 land; float4 sea; };
struct Reading { float4 site; float4 surface; };
StructuredBuffer<Transect> lines : register(t96);
RWStructuredBuffer<Reading> readings : register(u0);

[numthreads(64,1,1)]
void CSMain(uint3 id : SV_DispatchThreadID, uint lane : SV_GroupIndex) {
    LoadGradients(lane,64);
    Transect candidate=lines[id.x];
    Reading result=(Reading)0;
    if(candidate.land.w<0) return; // padding of the final group
    gExactLattice=true; gMaxFrequency=NO_LIMIT;
    gCreaseMaxFrequency=PLANET_RADIUS_KM*1000.0/(MESH_BAND_LIMIT*CREASE_MIN_CELL);
    double3 dry=candidate.land.xyz, wet=candidate.sea.xyz;
    double3 east=0, north=0, offshore=0;
    const double metre=1.0l/(PLANET_RADIUS_KM*1000.0l);
    float4 slopes=0;
    float seawardHeight=0;
    [loop] for(uint step=0; step<=22; ++step) {
        double3 d=dry;
        if(step==1) d=wet;
        else if(step>=2 && step<=15) d=(dry+wet)*0.5l;
        else if(step==17 || step==18) d+=east*(step==17 ? -12 : 12)*metre;
        else if(step==19 || step==20) d+=north*(step==19 ? -12 : 12)*metre;
        else if(step==21) d+=offshore*160*metre;
        else if(step==22) d-=offshore*24*metre;
        d=SurfaceProbeDirection(d);
        const float h=ReliefElevation(d);
        if(step==0 && candidate.land.w>0) {
            if(h>0) { result.site=float4((float3)d,h); result.surface.w=1; }
            break;
        }
        if((step==0 && h<0.7) || (step==1 && h>=-2)) break;
        if(step>=2 && step<=15) {
            if(h>=0.7) dry=d; else wet=d;
        } else if(step==16) {
            result.site=float4((float3)d,h);
            result.surface.w=1; // a measured land/sea crossing
            const float3 up=(float3)d;
            east=normalize(cross(abs(up.y)<0.95 ? float3(0,1,0) : float3(1,0,0),up));
            north=cross(up,(float3)east);
            offshore=normalize(candidate.sea.xyz-up*dot(candidate.sea.xyz,up));
        } else if(step>=17 && step<=20) slopes[step-17]=h;
        else if(step==21) seawardHeight=h;
        else if(step==22) {
            const float slope=length(float2(slopes.y-slopes.x,slopes.w-slopes.z)/24);
            result.surface.x=slope;
            // A low dry foreshore, gentle in both axes, with dry ground inland and seawater offshore.
            if(result.site.w<=2.25 && slope<BEACH_SLOPE.x && h>0 && h<5 && seawardHeight<-0.35)
                result.surface.w=2;
        }
    }
    readings[id.x]=result;
}
