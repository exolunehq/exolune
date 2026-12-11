#ifndef WOODLAND_TERRAIN_HANDOFF_HLSLI
#define WOODLAND_TERRAIN_HANDOFF_HLSLI
#include "Vegetation.hlsli"

// The individual tree/shrub lists retain their donor's visibility and detail budget.
// Return that donor's view and cover while sampling the displaced canopy only once.
void WoodlandTerrainHandoff(float3 q, float pixel, Materials m, float height, float grade, float3 viewPoint,
                            float3 localUp, inout Vegetation v, inout float3 sourceView, out float layoutStrength)
{
    float density=1.0;
    float3 offset=0.0;
    layoutStrength=0.0;
    [branch] if (((uint)detailAnchor.w & WOODLAND_LAYOUT_FLAG) != 0u && GeneratedVegetationBank()) {
        layoutStrength=WoodlandLayoutStrength(DrylandCrownHabitat(m,v),m,v,grade);
        [branch] if (abs(layoutStrength)>=0.002) {
            const float3 up=normalize((float3)detailAnchor.xyz*detailOrigin.w+q);
            offset=WoodlandTransport(q-up*height,up,layoutStrength,pixel,true,density);
        }
    }
    WoodsAt(q+offset,pixel,v);
    sourceView.z=TreesHere(v); // the donor's original crown cover controls its drawing distance
    ApplyTropicalTreeLight(TropicalFormationClimate(m,v),v);
    v.layoutDensity=density;   // full transported optical depth for the undrawn crown layers
    if (any(offset!=0.0)) {
        const float3 source=viewPoint+float3(dot(offset,faceX.xyz),dot(offset,faceY.xyz),dot(offset,faceZ.xyz));
        sourceView.x=length(source);
        sourceView.y=saturate(-dot(source,localUp)/max(sourceView.x,1e-4));
    }
}

void WoodlandTerrainHandoff(float3 q, float pixel, Materials m, float height, float grade, float3 viewPoint,
                            float3 localUp, inout Vegetation v, inout float3 sourceView)
{
    float unusedStrength;
    WoodlandTerrainHandoff(q,pixel,m,height,grade,viewPoint,localUp,v,sourceView,unusedStrength);
}

// A displaced stand sets the mean number of stems, not the local shade on soil between
// individual crowns. Their solar shadows already follow their actual positions. Let only
// the undrawn share alter the floor's light, litter and grass, by at most eight cover points.
// The optical depth of the distant crown layers and columns keeps the complete density.
float WoodlandFloorCover(inout Vegetation v, float donorTrees, float trees, float treesDrawn)
{
    if (v.layoutDensity==1.0) return trees;
    const float unresolved=1.0-saturate(treesDrawn);
    const float2 original=float2(v.lightTrees,v.lightShrubs);
    const float2 transported=float2(WoodlandCover(original.x,v.layoutDensity),WoodlandCover(original.y,v.layoutDensity));
    const float2 floorLight=original+unresolved*clamp(transported-original,-0.08,0.08);
    v.lightTrees=floorLight.x;
    v.lightShrubs=floorLight.y;
    const float shapedDonor=WoodlandCover(donorTrees,TropicalTreeArea(v));
    return shapedDonor+unresolved*clamp(trees-shapedDonor,-0.08,0.08);
}
#endif
