#ifndef TREE_CANOPY_SEASON_HLSLI
#define TREE_CANOPY_SEASON_HLSLI
#include "TreeLeafSeason.hlsli"

// x is lost area, y and z are the visible cold- and drought-coloured shares of the original crown.
void AddLeafHabit(inout float3 phase, float share, uint habit, float2 dormancy)
{
    const float state=TreeSeasonResponse(habit,dormancy);
    const float loss=TreeLeafLoss(state);
    const float leaves=0.90*share; // the unresolved crown includes the woody framework
    phase.x+=leaves*loss;
    const float pigment=leaves*(1.0-loss)*smoothstep(0.02,0.82,abs(state));
    if (state>0.0) phase.y+=pigment; else phase.z+=pigment;
}
float3 UnresolvedTreeSeason(Materials m, Vegetation v, float3 upPlanet, float elevation, float footprint)
{
    if (planetSeason.z<=0.0 || !GeneratedVegetationBank() || v.trees<=0.0 || v.conifer>=0.9999) return 0.0;
    const float4 climate=ClimateAt(materialSampler,upPlanet,footprint);
    const float2 dormancy=TreeDormancy(climate.y-0.005*max(elevation,0.0),climate.z,climate.x,climate.w,upPlanet.y);
    if (!any(dormancy>0.0)) return 0.0;
    const ShrubWeights habitat=ShrubClimate(v,m.temperature);
    const float broad=1.0-v.conifer;
    const float temperate=habitat.first.x+habitat.second.x+habitat.second.y;
    const float region=ForestRegionMix(m.regional.z,0.0);
    const float recruitment=ForestRegionRecruitment(v.aridity);
    const float birch=lerp(0.20,lerp(0.79,0.18,region),recruitment);
    const float palms=lerp(0.20,lerp(0.43,0.10,region),recruitment);
    const float2 dryHabitat=DrylandCrownHabitat(m,v);
    const float dryPool=habitat.first.y+habitat.first.z;
    // The dryland pool contains olives and drought-deciduous trees. Summer-dry recruitment favours olives.
    const float exposed=lerp(0.40*habitat.first.y+habitat.first.z,dryHabitat.x>dryHabitat.y ? 0.0 : dryPool,max(dryHabitat.x,dryHabitat.y));
    float3 phase=0.0;
    AddLeafHabit(phase,broad*temperate*birch,WOODY_COLD_DECIDUOUS,dormancy);
    AddLeafHabit(phase,broad*temperate*(1.0-birch),TREE_OAK,dormancy);
    AddLeafHabit(phase,broad*exposed*0.55,TREE_ACACIA,dormancy);
    AddLeafHabit(phase,broad*exposed*0.45,TREE_BUSHWILLOW,dormancy);
    AddLeafHabit(phase,broad*habitat.second.z*(1.0-palms),TREE_KAPOK,dormancy);
    return phase;
}
float3 UnresolvedLeafPigment(float3 albedo,float3 phase,float treeShare)
{
    if (!any(phase.yz>0.0)) return albedo;
    const float2 weight=treeShare*phase.yz/max(1.0-phase.x,0.01);
    return albedo + weight.x*(TreeLeafPigment(albedo,1.0)-albedo)
                  + weight.y*(TreeLeafPigment(albedo,-1.0)-albedo);
}
#endif
