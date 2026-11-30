// Both walking passes address the same body-fixed 9 m sheet.
#ifndef WALK_PATCH_HLSLI
#define WALK_PATCH_HLSLI
#include "TerrainFoldSettings.h"
cbuffer WalkPoints : register(b0) {
    double4 centre,axisX,axisY; // centre.w is the last certified body altitude and axisX.w the contact radius
#if TERRAIN_FOLD_REVIEW
    double4 cityUp; float4 cityEast,cityNorth,cityGradeGrid;
    float4 cityPads[1800]; uint4 cityGradeCells[256]; uint4 cityGradeIndex[768];
#endif
}
static const uint walkSide=9, tileSide=16, meshCells=72, sourceSide=meshCells+1;
static const float sourceStep=.125f, sheetHalf=4.5f;
struct WalkVertex { float3 position; float height; uint shifted; };
#endif
