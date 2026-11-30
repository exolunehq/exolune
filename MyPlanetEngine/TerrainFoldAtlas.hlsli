// Body-fixed source lattice. Absolute gnomonic indices stay integral through the conversion to metres.
#ifndef TERRAIN_FOLD_ATLAS_HLSLI
#define TERRAIN_FOLD_ATLAS_HLSLI
#include "TerrainFoldGrid.h"
#include "TerrainBedProfile.hlsli"
cbuffer FoldGrid : register(b3) {
    int4 foldChart;             // dominant axis, sign, enabled, reserved
    int4 foldOrigin[TERRAIN_FOLD_GRID_LEVELS];
    double4 foldEye;            // xy: continuous gnomonic metres; z: smooth clearance fade [0..1]
};
static const float TERRAIN_FOLD_FULL_RANGE=320.0;
static const float TERRAIN_FOLD_MAX_RANGE=640.0;
struct FoldNode { float3 envelope; float height; float shift; };
static const uint FoldSide=TERRAIN_FOLD_GRID_CELLS+1;
uint FoldIndex(uint level,int2 ij) {
    const int2 wrapped=(ij%(int)FoldSide+(int)FoldSide)%(int)FoldSide;
    return (level*FoldSide+(uint)wrapped.y)*FoldSide+(uint)wrapped.x;
}
double FoldPitch(uint level) { return double(1u<<level)*0.0625l; }
double3 FoldChartDirection(int2 ij,uint level) {
    double3 v=0;
    const uint a=(uint)foldChart.x;
    v[a]=(double)foldChart.y*(double)faceParams.y;
    v[(a+1)%3]=(double)ij.x*FoldPitch(level);
    v[(a+2)%3]=(double)ij.y*FoldPitch(level);
    const double squared=v.x*v.x+v.y*v.y+v.z*v.z;
    double inv=(double)rsqrt((float)squared);
    inv*=1.5l-0.5l*squared*inv*inv;
    return v*inv;
}
double2 FoldCoordinateDir(double3 dir) {
    const uint a=(uint)foldChart.x;
    return double2(dir[(a+1)%3],dir[(a+2)%3])*((double)faceParams.y/((double)foldChart.y*dir[a]));
}
double2 FoldCoordinate(float3 local) {
    const float xy2=dot(local.xy,local.xy), dz=-xy2/(1.0+sqrt(max(0.0,1.0-xy2)));
    const double3 dir=nadir.xyz+(double3)(local.x*faceX.xyz+local.y*faceY.xyz+dz*faceZ.xyz);
    return FoldCoordinateDir(dir);
}
#ifndef TERRAIN_FOLD_ATLAS_SOURCE
StructuredBuffer<FoldNode> foldAtlas : register(t96);
FoldNode FoldBlend(FoldNode a,FoldNode b,float f) {
    FoldNode v;
    v.envelope=lerp(a.envelope,b.envelope,f);
    v.height=lerp(a.height,b.height,f); v.shift=lerp(a.shift,b.shift,f);
    return v;
}
FoldNode FoldDifference(FoldNode b,FoldNode a,float scale) {
    FoldNode v;
    v.envelope=(b.envelope-a.envelope)*scale;
    v.height=(b.height-a.height)*scale; v.shift=(b.shift-a.shift)*scale;
    return v;
}
FoldNode FoldQuad(double2 xy,uint level,out FoldNode dx,out FoldNode dy) {
    const float2 uv=clamp((float2)(xy/FoldPitch(level)-(double2)foldOrigin[level].xy),0.0,(float)TERRAIN_FOLD_GRID_CELLS);
    const uint2 ij=min((uint2)uv,TERRAIN_FOLD_GRID_CELLS-1u);
    const float2 f=uv-(float2)ij;
    const int2 key=foldOrigin[level].xy+(int2)ij;
    const FoldNode a=foldAtlas[FoldIndex(level,key)],b=foldAtlas[FoldIndex(level,key+int2(1,0))];
    const FoldNode c=foldAtlas[FoldIndex(level,key+int2(0,1))],d=foldAtlas[FoldIndex(level,key+1)];
    const float rate=rcp((float)FoldPitch(level));
    dx=FoldBlend(FoldDifference(b,a,rate),FoldDifference(d,c,rate),f.y);
    dy=FoldBlend(FoldDifference(c,a,rate),FoldDifference(d,b,rate),f.x);
    return FoldBlend(FoldBlend(a,b,f.x),FoldBlend(c,d,f.x),f.y);
}
FoldNode FoldAt(double2 xy,out FoldNode dx,out FoldNode dy) {
    const float2 delta=abs((float2)(xy-foldEye.xy));
    const float window=max(delta.x,delta.y)/(0.5*TERRAIN_FOLD_GRID_CELLS*0.0625);
    const uint level=min((uint)floor(log2(max(1.0,window/0.55))),TERRAIN_FOLD_GRID_LEVELS-1u);
    const FoldNode fine=FoldQuad(xy,level,dx,dy);
    const float transition=smoothstep(.55,.95,window/float(1u<<level));
    if (level+1>=TERRAIN_FOLD_GRID_LEVELS || transition<=0) return fine;
    FoldNode cx,cy;
    const FoldNode coarse=FoldQuad(xy,level+1,cx,cy);
    dx=FoldBlend(dx,cx,transition); dy=FoldBlend(dy,cy,transition);
    return FoldBlend(fine,coarse,transition);
}
float3 FoldLocal(float3 p) { return float3(dot(p,faceX.xyz),dot(p,faceY.xyz),dot(p,faceZ.xyz)); }
float3 FoldDeltaXY(double2 xy,float3 dir,float height,float3 baseline,out float weight,out float3 normal) {
    weight=0; normal=dir;
    const float distance=length(baseline);
    const float clearanceFade=(float)foldEye.z;
    if (foldChart.z==0 || clearanceFade<=0.0 || distance>=TERRAIN_FOLD_MAX_RANGE) return 0;
    const float2 edge=abs((float2)(xy-foldEye.xy));
    const float outer=0.5*TERRAIN_FOLD_GRID_CELLS*(float)FoldPitch(TERRAIN_FOLD_GRID_LEVELS-1);
    const float fade=clearanceFade*(1.0-smoothstep(TERRAIN_FOLD_FULL_RANGE,TERRAIN_FOLD_MAX_RANGE,distance))
                    *(1.0-smoothstep(.84*outer,.95*outer,max(edge.x,edge.y)));
    if (fade<=0.0) return 0;
    FoldNode dx,dy;
    const FoldNode source=FoldAt(xy,dx,dy);
    weight=fade*smoothstep(.004,.10,length(source.envelope));
    float derivative;
    const float soft=CorniceBedSoft(source.height-source.shift,derivative);
    const float3 up=dir.x*faceX.xyz+dir.y*faceY.xyz+dir.z*faceZ.xyz;
    const uint a=(uint)foldChart.x, b=(a+1)%3, c=(a+2)%3;
    float3 ex=0,ey=0; ex[b]=1; ey[c]=1;
    const float metric=abs(up[a])*(1.0+source.height/faceParams.y);
    const float3 du=metric*(ex-up*up[b])+dx.height*up+fade*(soft*dx.envelope+source.envelope*(derivative*(dx.height-dx.shift)));
    const float3 dv=metric*(ey-up*up[c])+dy.height*up+fade*(soft*dy.envelope+source.envelope*(derivative*(dy.height-dy.shift)));
    const float3 oriented=cross(du,dv)*(float)foldChart.y;
    if(dot(oriented,oriented)>1e-15) normal=FoldLocal(normalize(oriented));
    return weight*dir*(source.height-height)+fade*FoldLocal(source.envelope)*soft;
}
float3 FoldDelta(float3 dir,float height,float3 baseline,out float weight,out float3 normal) {
    weight=0; normal=dir;
    if (foldChart.z==0 || (float)foldEye.z<=0.0 || length(baseline)>=TERRAIN_FOLD_MAX_RANGE) return 0;
    return FoldDeltaXY(FoldCoordinate(dir),dir,height,baseline,weight,normal);
}
float3 FoldDeltaAt(double3 planetDir,float3 localDir,float height,float3 baseline,out float weight,out float3 normal) {
    weight=0; normal=localDir;
    if (foldChart.z==0 || (float)foldEye.z<=0.0 || length(baseline)>=TERRAIN_FOLD_MAX_RANGE) return 0;
    return FoldDeltaXY(FoldCoordinateDir(planetDir),localDir,height,baseline,weight,normal);
}
#endif
#endif
