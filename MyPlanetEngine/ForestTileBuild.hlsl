#include "ObjectPlacement.hlsl"
#include "ForestTiles.h"

// Partition vertical optical depth among four terrain-relative voxels. Use the same height
// distribution and crown base as the distant terrain and the individual placement octaves.
uint PackCrownLayers(float height,float cover,float2 tropical) {
    if (cover<=0.0) return 0u;
    float4 share=0.0;
    [loop] for (int k=PLANT_OCTAVES.x;k<=PLANT_OCTAVES.y;++k) {
        const float weight=0.25*OctaveShare(k,height);
        [unroll] for (uint j=0;j<4;++j) {
            const float sourceTop=exp2(k+(j+0.5)*0.25);
            const float top=sourceTop*TropicalTreeHeight(tropical,sourceTop/max(height,0.01));
            const float4 below=saturate((ForestLayerTop-CROWN_BASE*top)/((1.0-CROWN_BASE)*top));
            share+=weight*(below-float4(0,below.xyz));
        }
    }
    const float opticalDepth=-log(max(1.0-cover,1e-4));
    const uint4 bytes=(uint4)round(min(255.0,85.0*opticalDepth*share/max(dot(share,1.0),1e-6)));
    return bytes.x|(bytes.y<<8)|(bytes.z<<16)|(bytes.w<<24);
}

// A forward border supplies the tangent slope at every column, including the last row and column.
// Adjacent columns share one exact terrain evaluation per support point.
#define FOREST_SUPPORT_SIDE (FOREST_PAGE_CELLS+1)
groupshared float supportHeight[FOREST_SUPPORT_SIDE][FOREST_SUPPORT_SIDE];
[numthreads(FOREST_SUPPORT_SIDE,FOREST_SUPPORT_SIDE,1)]
void BuildForestPage(uint3 group : SV_GroupID, uint3 lane : SV_GroupThreadID, uint threadInGroup : SV_GroupIndex)
{
    LoadGradients(threadInGroup,FOREST_SUPPORT_SIDE*FOREST_SUPPORT_SIDE);
    const int4 pair = forestBuildPages[group.x/2u];
    const int2 cell = ((group.x&1u)!=0u ? pair.zw : pair.xy)*FOREST_PAGE_CELLS + int2(lane.xy);
    const double2 xy = (double2(cell)+0.5L)*FOREST_CELL_METRES;
    const double r = (double)faceParams.y;
    const double squared = r*r-xy.x*xy.x-xy.y*xy.y;
    const double estimate = (double)sqrt((float)squared);
    const double z = forestChart.y*0.5L*(estimate+squared/estimate);
    const double3 foot = forestChart.x==0 ? double3(z,xy.x,xy.y)
                       : forestChart.x==1 ? double3(xy.y,z,xy.x) : double3(xy.x,xy.y,z);
    const double3 u = foot/r;
    const float3 up = (float3)u;
    const float3 east = normalize(cross(up,Axis((forestChart.x+1)%3)));
    const float3 north = cross(up,east);
    const float ground = ExactElevation(u);
    const float water = gWaterLevel, mobileBank = gBarMobility;
    supportHeight[lane.y][lane.x]=ground;
    GroupMemoryBarrierWithGroupSync();
    if (lane.x>=FOREST_PAGE_CELLS || lane.y>=FOREST_PAGE_CELLS) return;
    const float3 pos = FaceLocal((float3)(foot + u*(double)ground - Double3(camX,camY,camZ)));
    float cover=0.0, height=0.0;
    float2 tropical=0.0;
    [branch] if (ground>0.0 && ground>=water-0.02 && !CityOccupied(pos) && !CityCorridor(pos)) {
        const float2 slope=(float2(supportHeight[lane.y][lane.x+1],supportHeight[lane.y+1][lane.x])-ground)/FOREST_CELL_METRES;
        const float3 gradient=Axis((forestChart.x+1)%3)*slope.x+Axis((forestChart.x+2)%3)*slope.y;
        const float3 tangentGradient=gradient-up*dot(up,gradient);
        const float3 normal = FaceLocal(normalize(up-tangentGradient));
        const float3 localUp = FaceLocal(up);
        const float3 q = (float3)(foot + u*(double)ground - (double3)detailAnchor.xyz*(double)detailOrigin.w);
        const float3 pole = FaceLocal(float3(0,1,0))-up.y*localUp;
        const float3 poleward = (up.y<0.0?-1.0:1.0)*pole*rsqrt(max(dot(pole,pole),1e-12));
        gMaterialTextures=0.0; gHeightBlend=0.0; gBedLens=0.0; gCellSize=FOREST_CELL_METRES;
        const float pixel=log2((float)FOREST_CELL_METRES);
        Materials m=GroundMaterials(q,ground,localUp,normal,normal,up.y,poleward,pixel,
                                          east*FOREST_CELL_METRES,north*FOREST_CELL_METRES,0.0,0.0,0.0);
        const float grade = length(tangentGradient);
        [branch] if (ShoreVegetationEnabled() && ground < 6.1 && grade < BEACH_SLOPE.y && m.sandyShore.z < 1.0)
            m.sandyShore = WoodyShoreSupport(m, BeachSeaAccess(u, east, north), grade);
        Vegetation v=VegetationAt(m.temperature,m.humidity,m.coldSigma,m.amplitude,Exposure(up,ground));
        v.able=PlantGround(m) * EstablishedShoreCover(ShoreAt(m, ground, grade, mobileBank, up));
        [branch] if (v.able*v.trees*v.cold > 0.0) {
            [branch] if (!OnActiveBeachScarp(m, ground, water, u, east, north)) {
                v.shrubs=0.0;
                PlacedWoodsAt(q,pixel,m,ground,grade,v);
                GardenCover(CityGarden(pos),v);
                cover=TreesHere(v);
                height=v.height;
                tropical=v.tropical*(1.0-v.conifer);
            }
        }
    }
    candidateList.Store4(ForestCellIndex(cell)*16u,uint4(asuint(ground),
        PackCrownLayers(height,cover,tropical),ForestPageKey(cell),forestClock.x));
}
