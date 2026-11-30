// A body-fixed, inward fold of the physical dry rock sheet. Metres throughout.
#ifndef TERRAIN_FOLD_HLSLI
#define TERRAIN_FOLD_HLSLI
// Only the three folded-surface source passes need both the natural and graded heights.
#define RELIEF_FOLD_TAPS
#include "Relief.hlsli"
#undef RELIEF_FOLD_TAPS
#include "SurfaceProbe.hlsli"

struct TerrainFoldSample {
    float height, natural, waterLevel, waterDepth, waterCoverage;
    float3 offset; // global planet axes, added to direction*(radius+height)
};

void TerrainFoldAxes(double3 direction, out float3 east, out float3 north) {
    east=float3(-(float)direction.z,0,(float)direction.x);
    east=dot(east,east)>1e-16f ? normalize(east) : float3(0,0,1);
    north=cross(east,(float3)direction);
}

float3 TerrainFoldLayerOffset(double3 direction, float height, float waterLevel, float bank, float gradeWeight,
                              float2 gradient, float curvature, float layer) {
    const float slope=length(gradient);
    [branch] if (slope<=.65f || gradeWeight<=0.0f) return 0;
    const float travel=gradeWeight*CorniceBedTravel(height,waterLevel,bank,slope,curvature,layer);
    float3 east,north;
    TerrainFoldAxes(direction,east,north);
    return -travel*normalize((float3)direction-gradient.x*east-gradient.y*north);
}

float TerrainFoldLayer(double3 direction,float height) {
    const CorniceBed bed=CorniceBedAt(direction);
    return CorniceSoftLayer(height-bed.shift,bed.lens);
}

// One physical relief query per GPU lane. Tap 0 is the material centre at a
// 0.125 m footprint. Taps 1..7 are centre, E-/E+, N-/N+ and EN-/EN+ at 2 m.
struct TerrainFoldTap {
    float height, natural, waterLevel, waterDepth, waterCoverage, bank, grade, layer;
#ifdef TERRAIN_FOLD_ATLAS_SOURCE
    float shift, lens;
#endif
};

TerrainFoldTap TerrainFoldRead(double3 direction, uint tap) {
    const float savedMax=gMaxFrequency, savedCrease=gCreaseMaxFrequency, savedRiver=gRiverCellKm;
    const bool savedExact=gExactLattice;
#ifdef LATTICE_PAIRS
    const bool savedPairs=gLatticePairs; gLatticePairs=false;
#endif
    const float radius=1000.0f*PLANET_RADIUS_KM, step=2.0f;
    const float cell=tap==0 ? .125f : step;
    double3 sampleDirection=direction;
    if (tap>0) {
        float3 east,north;
        TerrainFoldAxes(direction,east,north);
        const float3 axis=tap<=3 ? east : (tap<=5 ? north : (east+north)*.7071067812f);
        const float distance=tap==1 ? 0.0f : ((tap&1) ? step : -step);
        sampleDirection=SurfaceProbeDirection(direction+(double3)axis*((double)distance/(double)radius));
    }
    gExactLattice=true; gRiverCellKm=0;
    gMaxFrequency=radius/(MESH_BAND_LIMIT*cell);
    gCreaseMaxFrequency=radius/(MESH_BAND_LIMIT*CREASE_MIN_CELL);
    const bool valleys=ErosionMode()>0;
    const ReliefGround ground=ReliefSampleGround(sampleDirection,valleys,true);
    TerrainFoldTap value=(TerrainFoldTap)0;
    value.height=ReliefFinishGround(sampleDirection,ground,valleys,true,value.natural);
    if (tap==0) {
        value.waterLevel=gWaterLevel; value.waterDepth=gWaterDepth;
        value.waterCoverage=gWaterCoverage; value.bank=gRiverBank;
        [branch] if (value.height-max(gWaterLevel,0.0f)>2.0f && gWaterDepth<=0 && gWaterCoverage==0 && gRiverBank<1.0f) {
            value.grade=(1.0f-CityBank((float3)direction,value.natural))*
                (1.0f-smoothstep(0.0f,.03f,abs(CityGrade(direction,value.natural)-value.natural)));
#ifdef TERRAIN_FOLD_ATLAS_SOURCE
            const CorniceBed bed=CorniceBedAt(direction);
            value.shift=bed.shift;
            value.lens=bed.lens;
            value.layer=1.0; // the draw evaluates the bed phase on the reconstructed substrate
#else
            value.layer=TerrainFoldLayer(direction,value.height);
#endif
        }
    }
    gMaxFrequency=savedMax; gCreaseMaxFrequency=savedCrease; gRiverCellKm=savedRiver; gExactLattice=savedExact;
#ifdef LATTICE_PAIRS
    gLatticePairs=savedPairs;
#endif
    return value;
}

TerrainFoldSample TerrainFoldFinish(double3 direction,TerrainFoldTap centre,float parent,
                                    float2 east,float2 north,float2 diagonal) {
    TerrainFoldSample result;
    result.height=centre.height; result.natural=centre.natural; result.waterLevel=centre.waterLevel;
    result.waterDepth=centre.waterDepth; result.waterCoverage=centre.waterCoverage; result.offset=0;
    [branch] if (centre.grade>0 && centre.layer>0) {
        const float2 slope=float2(east.y-east.x,north.y-north.x)*.25f;
        const float xx=(east.x+east.y-2.0f*parent)*.25f, yy=(north.x+north.y-2.0f*parent)*.25f;
        const float xy=(diagonal.x+diagonal.y-2.0f*parent)*.25f-.5f*(xx+yy);
        const float curvature=sqrt((xx*xx+2.0f*xy*xy+yy*yy)/(1.0f+dot(slope,slope)));
        result.offset=TerrainFoldLayerOffset(direction,result.height,result.waterLevel,centre.bank,centre.grade,slope,curvature,centre.layer);
    }
    return result;
}

#endif
