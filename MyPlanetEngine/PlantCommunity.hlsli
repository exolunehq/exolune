#ifndef PLANT_COMMUNITY_HLSLI
#define PLANT_COMMUNITY_HLSLI
#include "DrylandCrowns.hlsli"
// Architectural communities, not a botanical simulation. Climate admits the pool; slow spatial fields give it a
// dominant form and a few companions. Nothing depends on camera distance, weather time or GPU execution order.
float CommunityRandom(uint seed,uint salt) {
    uint h=seed^salt; h^=h>>16; h*=0x7feb352du; h^=h>>15; h*=0x846ca68bu; h^=h>>16;
    return ((h&0xffffffu)+0.5)/16777216.0;
}
uint CommunityChoice(float field,uint seed,uint count) {
    float phase=frac(0.5+field*0.65)*count;
    uint first=min((uint)phase,count-1u), second=(first+1u)%count;
    float choose=CommunityRandom(seed,0x695ec4d1u);
    // 88% follows the two local dominants; 12% supplies compatible minority forms.
    if (choose<0.12) return min((uint)(choose/0.12*count),count-1u);
    return (choose-0.12)/0.88<smoothstep(0.15,0.85,frac(phase)) ? second : first;
}
#include "ForestAssociation.hlsli"

uint DrylandCrownModel(uint source, uint seed, float2 habitat, float2 regional, float2 stand)
{
    // FOLBIO03 dryland broadleaves: two olives, acacia and two bushwillows.
    const bool dryTree = (source >= 41u && source <= 45u) || (source >= 51u && source <= 55u);
    if (!dryTree) return source;
    const float recruitment = CommunityRandom(seed, 0xac38db71u);
    if (recruitment >= max(habitat.x, habitat.y)) return source;
    // The existing 200–3,000 km field groups basins; the 512–2,048 m field varies local stands.
    const float local = smoothstep(-0.18, 0.18, regional.x + 0.80 * stand.x);
    const float companion = CommunityRandom(seed, 0x7f3b284du);
    if (habitat.x > habitat.y)
        return companion < OliveShare(local) ? 42u : 41u;
    if (companion < AcaciaShare(local)) return 51u;
    const float exposedForm = smoothstep(-0.16, 0.20, regional.y + stand.y);
    return CommunityRandom(seed, 0x3c8ea591u) < 0.55 * exposedForm ? 54u : 53u;
}

// Recruit within the source family and layer. Each end member names distinct cooked sources;
// aliases in the five role slots do not give a single crown four votes.
uint RegionalForestModel(uint source, uint seed, Vegetation v, float regional, float stand)
{
    // Legacy roles include ground flora. The dryland roles, and the two snag roles, keep their source model.
    if (source < 31u || (source >= 41u && source < 61u) || source == 35u || source == 65u)
        return source;
    if (CommunityRandom(seed, 0xa39d5f17u) >= ForestRegionRecruitment(v.aridity))
        return source;

    const float mix = ForestRegionMix(regional, stand);
    const float pick = CommunityRandom(seed, 0x826b90c5u);
    if (source <= 34u || (source >= 61u && source <= 64u)) {
        const uint base = source <= 34u ? 31u : 61u;
        if (pick < PineShare(mix)) return base + 3u; // Scots pine
        return base + CommunityChoice(stand, seed, 3u);     // three spruce forms
    }
    if (source <= 40u) return pick < DwarfBirchShare(mix) ? 36u : 37u; // dwarf birch / bilberry
    if (source <= 70u) return pick < WillowShare(mix) ? 66u : 67u; // willow / juniper
    if (source <= 75u) {
        if (pick < BirchShare(mix)) return 71u; // silver birch
        return 72u + CommunityChoice(stand, seed, 3u); // compact, spreading or wind-shaped oak
    }
    if (source <= 80u) {
        if (pick < DogwoodShare(mix)) return 78u; // dogwood
        return 76u + CommunityChoice(stand, seed, 2u); // two hazel forms
    }
    if (source <= 85u) return pick < PalmShare(mix) ? 84u : 81u; // palm / kapok
    if (pick < PiperFernShare(mix)) return CommunityRandom(seed, 0x811ce137u) < 0.667 ? 87u : 89u; // piper / tree fern
    return CommunityChoice(stand, seed, 2u) == 0u ? 86u : 88u; // two psychotria forms
}

float HerbFootprint(Vegetation v,int octave) {
    return -log(max(1.0-HerbCover(v),1e-4))*OctaveShare(octave,0.65);
}
uint CommunityModel(Vegetation v,uint species,uint family,uint seed,float2 fields,float flowerPatches,bool herb) {
    if (GeneratedVegetationBank() && !herb) {
        uint bank=family;
        if (species==CONIFER) bank=(family==3u || v.exposure>.35)?3u:0u;
        else if (species==BROADLEAF && (bank==0u || bank==3u)) bank=4u;
        // The tall Scots pine and silver birch have open lower boles in the generated bank.
        // Recruitment favours those existing forms in mature sheltered stands.
        if (species!=SHRUB && (bank==0u || bank==4u)) {
            const float mature = smoothstep(10.0,22.0,v.height) * smoothstep(0.52,0.82,TreesHere(v))
                               * (1.0-smoothstep(0.10,0.35,v.exposure));
            if (CommunityRandom(seed,0x2d953a1fu)<0.48*mature)
                return 31u+bank*10u+(bank==0u?3u:0u);
        }
        return 31u+bank*10u+(species==SHRUB?5u:0u)+CommunityChoice(species==SHRUB?fields.y:fields.x,seed,5u);
    }
    if (species==CONIFER) {
        const uint models[3]={0,14,15};
        return models[CommunityChoice(fields.x,seed,3)];
    }
    if (species==BROADLEAF) {
        const uint models[5]={1,16,17,18,19};
        return models[CommunityChoice(fields.x,seed,5)];
    }
    if (herb) {
        float sun=1.0-smoothstep(0.15,0.55,TreesHere(v));
        const float colony=smoothstep(0.045,0.21,flowerPatches);
        const float bloom=colony*smoothstep(6.5,10.0,v.season)*smoothstep(0.35,0.85,v.aridity)
                         *lerp(0.65,1.0,sun);
        if (CommunityRandom(seed,0xd49726a1u)<0.30*bloom) {
            const float underwood=smoothstep(0.18,0.52,TreesHere(v));
            return CommunityRandom(seed,0x8fb3540du)<lerp(0.18,0.88,underwood) ? 27u : 28u;
        }
        if (sun<0.6 && v.season>10.0 && v.aridity>0.7)
            return GameVegetation() && CommunityRandom(seed,0x372ca184u)<0.72
                ? 29u+CommunityChoice(fields.y,seed,2) : 23u+CommunityChoice(fields.y,seed,2);
        return 25u+CommunityChoice(fields.y,seed,2);
    }
    // Upright leafy companions stay on temperate/tropical edges; arid scrub keeps its sparse grey-green forms.
    if (family>=4u && v.season>8.0 && CommunityRandom(seed,0x64dce837u)<0.30)
        return 20u+CommunityChoice(fields.y,seed,2);
    if (family!=3u && v.aridity>0.30 && v.season>14.0 && CommunityRandom(seed,0x1e739c45u)<0.22) return 22;
    return 2u+2u*family+CommunityChoice(fields.y,seed,2);
}
#endif
