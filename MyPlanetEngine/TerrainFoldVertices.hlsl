// Apply the same body-fixed surface to the native mesh before horizons and depth.
#include "Planet.hlsli"
#include "TerrainFoldAtlas.hlsli"
#include "TerrainCorniceRange.h"
RWStructuredBuffer<FaceVertex> vertices:register(u0);
[numthreads(64,1,1)]
void CSMain(uint3 group:SV_GroupID,uint lane:SV_GroupIndex) {
    const uint id=(group.x+TERRAIN_FOLD_GROUPS_PER_ROW*group.y)*64+lane;
    const uint n=(uint)faceParams.w, faceCount=(n+1)*(n+1);
    if (id>=faceCount+(uint)ringParams.x*4*n) return;
    const FaceVertex v=vertices[id];
    if ((v.corniceSite&0x8000u)!=0 || (asuint(v.pos.x)&0x7fffffffu)>=0x7f800000u
        || v.elevation<=max(v.water.w,0.0)+2.0 || v.waterCoverage>0 || v.waterDepth>0) return;
    float weight; float3 unusedNormal;
    const float3 change=FoldDelta(v.dir,v.elevation,v.pos,weight,unusedNormal);
    uint mask=0x8000u;
    if (weight>0) {
        vertices[id].pos=v.pos+change;
        vertices[id].corniceOffset=v.elevation; // undeformed source for tessellation
        vertices[id].elevation=v.elevation+dot(v.dir,change);
        mask|=0x80000000u;
    }
    vertices[id].corniceSite=v.corniceSite|mask;
}
