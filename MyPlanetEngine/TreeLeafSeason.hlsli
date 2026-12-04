// Phenology of woody plant sources. The draw queues carry this month's state independently of stored roots.
#ifndef TREE_LEAF_SEASON_HLSLI
#define TREE_LEAF_SEASON_HLSLI
#include "TreeSeasonKernels.hlsli"
#ifdef __cplusplus
#include <cwchar>
#include <string>

namespace TreeKernel {
// Source variants inherit their parent's leaf habit in both draw queues and measured canopy optics.
inline unsigned WoodyLeafHabit(const std::wstring& source) {
    struct Entry { const wchar_t* parent; unsigned habit; };
    static const Entry sources[] = {
        {L"savanna_acacia", TREE_ACACIA}, {L"savanna_bushwillow", TREE_BUSHWILLOW},
        {L"oak_spreading", TREE_OAK}, {L"oak_compact", TREE_OAK}, {L"oak_windshaped", TREE_OAK},
        {L"tropical_kapok_radial", TREE_KAPOK}, {L"temperate_birch", WOODY_COLD_DECIDUOUS},
        {L"temperate_shrub_hazel", WOODY_COLD_DECIDUOUS}, {L"temperate_shrub_dogwood", WOODY_COLD_DECIDUOUS},
        {L"boreal_dwarf_birch", WOODY_COLD_DECIDUOUS}, {L"boreal_bilberry_shrub", WOODY_COLD_DECIDUOUS},
        {L"montane_willow", WOODY_COLD_DECIDUOUS}, {L"steppe_caragana", WOODY_COLD_DECIDUOUS},
    };
    for (const Entry& entry : sources) {
        const size_t n = std::wcslen(entry.parent);
        if (source.compare(0, n, entry.parent) == 0 && (source.size() == n || source[n] == L'_'))
            return entry.habit;
    }
    return 0u;
}
}
#else
// x is cold dormancy, y is dry-season dormancy. The water supply retains the annual climate total.
// Trees bridge short dry spells through stored water. A persistently moist warm forest keeps its foliage.
float2 TreeDormancy(float annualC, float amplitude, float rain, float warmHalfRain, float sinLat)
{
    const float hemisphere = clamp(sinLat / 0.07, -1.0, 1.0);
    const float warmth = hemisphere * planetSeason.x;
    const float cold = (1.0 - smoothstep(2.0, 12.0, annualC + amplitude * warmth))
                     * smoothstep(1.0, 4.5, amplitude) * (1.0 - smoothstep(0.0, 0.72, warmth));
    const float skew = 2.0 * warmHalfRain - 1.0;
    const float supply = 1.0 - abs(skew * hemisphere) + 3.14159265 * max(0.0, skew * hemisphere * planetSeason.y);
    const float water = rain / (58.93 * max(annualC, 5.0));
    const float dry = smoothstep(12.0, 19.0, annualC) * smoothstep(0.12, 0.55, abs(skew * hemisphere))
                    * (1.0 - smoothstep(0.19, 0.76, water * (0.18 + 0.82 * supply)));
    return float2(cold, dry);
}

// Positive is cold, negative is drought. Semi-deciduous acacia retains more leaves than bushwillow.
float TreeSeasonResponse(uint habit, float2 dormancy)
{
    return TreeHabitState(habit,dormancy.x,dormancy.y);
}

float3 TreeLeafPigment(float3 albedo, float state)
{
    const float3 dry = float3(TreePigmentRatio(state,0u),TreePigmentRatio(state,1u),TreePigmentRatio(state,2u));
    return lerp(albedo, dot(albedo, float3(0.2126,0.7152,0.0722)) * dry, TreePigmentAmount(state));
}

// Only the scattered draw copy is packed. Positive values retain the ordinary canopy-cover representation.
// 15 cover bits + 8 magnitude bits + one habit-sign bit are exact in a binary32 integer.
float PackTreeSeason(float cover, float state)
{
    const uint amount = (uint)round(saturate(abs(state))*255.0);
    if (amount == 0u) return cover;
    const uint bits = (uint)round(saturate(cover)*32767.0) | (amount<<15u) | (state<0.0 ? 0x800000u : 0u);
    return -float(bits);
}
float DrawTreeSeason(float packed)
{
    if (packed >= 0.0) return 0.0;
    const uint bits = (uint)(-packed);
    return float((bits>>15u)&255u) * ((bits&0x800000u) ? -1.0/255.0 : 1.0/255.0);
}
float DrawTreeCover(float packed)
{
    return packed >= 0.0 ? packed : float(((uint)(-packed))&32767u) / 32767.0;
}

// A coherent pattern in the model's rest frame keeps the same groups of leaves on each branch during flight.
float TreeLeafKeep(float3 relative, uint seed, float loss)
{
    const uint h = seed * 747796405u + 2891336453u;
    const float3 phase = float3(h&255u,(h>>8u)&255u,(h>>16u)&255u) * (6.2831853/256.0);
    const float patch = sin(dot(relative,float3(13.0,8.0,-6.0))+phase.x)
                      + 0.65*sin(dot(relative,float3(-18.0,11.0,17.0))+phase.y)
                      + 0.35*sin(dot(relative,float3(26.0,-31.0,12.0))+phase.z);
    const float rank = smoothstep(-1.77,1.77,patch);
    return lerp(1.0, smoothstep(loss-0.085,loss+0.085,rank), saturate(loss/0.085));
}
#endif
#endif
