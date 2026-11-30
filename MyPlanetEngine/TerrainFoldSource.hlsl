// One cooperative set of eight physical queries per newly exposed body-fixed sample.
#include "Planet.hlsli"
#define TERRAIN_FOLD_ATLAS_SOURCE
#include "TerrainFold.hlsli"
#include "TerrainFoldAtlas.hlsli"
RWStructuredBuffer<FoldNode> field : register(u0);
groupshared float heights[64];
[numthreads(64,1,1)]
void CSMain(uint3 group:SV_GroupID,uint lane:SV_GroupIndex) {
    const uint level=group.z, first=group.x*8;
    const int2 origin=foldOrigin[level].xy, old=foldOrigin[level].zw;
    const int y=origin.y+(int)group.y;
    const bool sameRow=foldChart.w!=0 && y>=old.y && y<=old.y+TERRAIN_FOLD_GRID_CELLS;
    if (sameRow && origin.x+(int)first>=old.x
        && origin.x+(int)min(first+7u,FoldSide-1)<=old.x+TERRAIN_FOLD_GRID_CELLS) return;
    LoadGradients(lane,64);
    const uint x=first+lane/8, tap=lane%8;
    const int2 key=int2(origin.x+(int)x,y);
    const bool needed=x<FoldSide && !(sameRow && key.x>=old.x && key.x<=old.x+TERRAIN_FOLD_GRID_CELLS);
    const double3 dir=FoldChartDirection(key,level);
    TerrainFoldTap sample=(TerrainFoldTap)0;
    if(needed) sample=TerrainFoldRead(dir,tap);
    heights[lane]=sample.height;
    GroupMemoryBarrierWithGroupSync();
    if(tap!=0 || !needed) return;
    const TerrainFoldSample surface=TerrainFoldFinish(dir,sample,heights[lane+1],
        float2(heights[lane+2],heights[lane+3]),float2(heights[lane+4],heights[lane+5]),float2(heights[lane+6],heights[lane+7]));
    FoldNode node;
    node.envelope=surface.offset*sample.lens; node.height=surface.height; node.shift=sample.shift;
    field[FoldIndex(level,key)]=node;
}
