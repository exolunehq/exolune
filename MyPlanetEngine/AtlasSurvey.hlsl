// On-demand cross sections of the same natural ground used by the flight deck.
#define CITY_NATURAL_RELIEF
#include "Relief.hlsli"
#include "SurfaceProbe.hlsli"

struct Transect { float4 land; float4 sea; };
struct Reading { float4 site; float4 surface; float4 rise; float4 high; };
StructuredBuffer<Transect> lines : register(t96);
RWStructuredBuffer<Reading> readings : register(u0);

// Extend the crossing inland over five bearings. Each ray stops at its
// first submerged sample so a ridge across a bay cannot win that ray.
static const float2 Fan[5]={float2(1,0),float2(.8660254,.5),float2(.8660254,-.5),
                            float2(.5,.8660254),float2(.5,-.8660254)};
static const float Range[9]={64,125,250,500,1000,2000,3000,5000,8000};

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
    float3 ray=0;
    bool connected=false;
    [loop] for(uint step=0; step<23+5*9; ++step) {
        double3 d=dry;
        float distanceMetres=0;
        if(step==1) d=wet;
        else if(step>=2 && step<=15) d=(dry+wet)*0.5l;
        else if(step==17 || step==18) d+=east*(step==17 ? -12 : 12)*metre;
        else if(step==19 || step==20) d+=north*(step==19 ? -12 : 12)*metre;
        else if(step==21) d+=offshore*160*metre;
        else if(step==22) d-=offshore*24*metre;
        else if(step>=23) {
            const uint sampleIndex=(step-23)%9;
            if(sampleIndex==0) {
                const float2 turn=Fan[(step-23)/9];
                ray=-(float3)offshore*turn.x+cross(result.site.xyz,(float3)offshore)*turn.y;
                connected=true;
            }
            if(!connected) continue;
            distanceMetres=Range[sampleIndex];
            d+=(double3)ray*distanceMetres*metre;
        }
        d=SurfaceProbeDirection(d);
        const float h=ReliefElevation(d);
        if(step==0 && candidate.land.w>0) {
            if(h>0) { result.site=float4((float3)d,h); result.surface.w=1; }
            break;
        }
        if(step==0) result.site.w=h;
        if(step==1) {
            if(h>=0.7 && result.site.w<=-0.35) {
                double3 swap=dry; dry=wet; wet=swap;
            } else if(result.site.w<0.7 || h>-0.35) break;
        }
        if(step>=2 && step<=15) {
            if(h>=0.7) dry=d; else wet=d;
        } else if(step==16) {
            result.site=float4((float3)d,h);
            result.surface.w=1; // a measured land/sea crossing
            const float3 up=(float3)d;
            east=normalize(cross(abs(up.y)<0.95 ? float3(0,1,0) : float3(1,0,0),up));
            north=cross(up,(float3)east);
            const float3 edge=(float3)(wet-dry);
            offshore=normalize(edge-up*dot(edge,up));
        } else if(step>=17 && step<=20) slopes[step-17]=h;
        else if(step==21) result.surface.y=max(0,-h);
        else if(step==22) {
            const float slope=length(float2(slopes.y-slopes.x,slopes.w-slopes.z)/24);
            result.surface.x=slope;
            result.surface.z=h;
            // A low dry foreshore, gentle in both axes, with dry ground inland and seawater offshore.
            if(result.site.w<=2.25 && slope<BEACH_SLOPE.x && h>0 && h<5 && result.surface.y>0.35)
                result.surface.w=2;
        } else if(step>=23) {
            connected=h>0;
            if(!connected) continue;
            const float rise=h-result.site.w;
            if(distanceMetres<=1000) result.rise.x=max(result.rise.x,rise);
            if(distanceMetres<=3000) result.rise.y=max(result.rise.y,rise);
            if(rise>result.rise.z) {
                result.rise.z=rise;
                result.high=float4(ray,distanceMetres);
            }
            if(distanceMetres>=250) result.rise.w=max(result.rise.w,rise/distanceMetres);
        }
    }
    readings[id.x]=result;
}
