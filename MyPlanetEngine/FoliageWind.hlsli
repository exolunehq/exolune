#ifndef FOLIAGE_WIND_HLSLI
#define FOLIAGE_WIND_HLSLI
#include "TreeLeafSeason.hlsli"
#include "WindGust.hlsli"

float WindWave(float x) {
    float a = abs(frac(x + 0.5) * 2.0 - 1.0);
    return 2.0 * a * a * (3.0 - 2.0 * a) - 1.0;
}

float3 WindRotateAroundAxis(float3 v, float3 axis, float angle) {
    float s, c;
    sincos(angle, s, c);
    return v * c + cross(axis, v) * s + axis * (dot(axis, v) * (1.0 - c));
}

// Travelling wind waves + per-blade asynchronous flexibility + circular-arc bend for instanced grass.
void AnimateGrassTuft(float3 instancePos, float3 upFace, float canopy, uint seed, uint bladeSeed, float rise,
                      float physHeight, float3 localVertPos, inout float3 pos, inout float3 normal,
                      inout float3 macroAxisY, out float windCrest) {
    windCrest = 0.0;
    const float dist = length(instancePos);
    const float distFade = 1.0 - smoothstep(48.0, 82.0, dist);
    if (distFade <= 0.0 || rise <= 1e-4)
        return;
    const WindField wf = EvaluateWindField(instancePos, upFace, foliageWind.w);
    // Dense forest canopies shelter the woodland floor strongly (~4.5x calmer than open meadows).
    const float shelter = lerp(1.0, 0.22, saturate(canopy));
    const float effForce = wf.force * shelter * distFade;
    if (effForce <= 1e-4)
        return;

    uint hTuft = seed * 0x9e3779b9u;
    hTuft ^= hTuft >> 16;
    const float tuftPhase = (hTuft & 65535u) / 65536.0;

    uint hBlade = bladeSeed * 0x85ebca6bu;
    hBlade ^= hBlade >> 13;
    hBlade *= 0xc2b2ae35u;
    hBlade ^= hBlade >> 16;
    const float bladePhase = (hBlade & 65535u) / 65536.0;
    // Individual blades vary in stiffness so neighboring stalks sway organically rather than uniformly.
    const float stiffness = lerp(0.74, 1.28, ((hBlade >> 16) & 255u) / 255.0);
    const float tf = foliageWind.w * wf.freq;

    const float bend = rise * rise;
    const float tipFlex = rise * rise * rise;
    const float flutter = (0.70 * WindWave(tf * 1.55 + bladePhase * 9.0 + tuftPhase * 3.0)
                         + 0.30 * WindWave(tf * 2.85 + bladePhase * 15.0 + localVertPos.x * 2.2))
                        * (0.04 + 0.16 * wf.gust);
    const float push = effForce * stiffness * (0.30 * wf.gust + 0.15 * wf.ripple + 0.11 * wf.shortWave + flutter * (0.50 + 0.65 * rise));
    const float lateral = effForce * stiffness * (0.13 * wf.curl + 0.07 * wf.gust * WindWave(tf * 1.20 + bladePhase * 7.0 + tuftPhase * 4.0));

    // Arc-length preserving deflection: horizontal lean smoothly lowers tip along circular arc with zero root drift.
    const float3 horiz = (wf.dir * push + wf.crossDir * lateral) * physHeight * (0.76 * bend + 0.24 * tipFlex);
    const float horizLen = length(horiz);
    const float maxHoriz = 0.84 * physHeight * bend;
    const float3 clampedHoriz = horizLen > maxHoriz ? horiz * (maxHoriz / horizLen) : horiz;
    const float drop = min(dot(clampedHoriz, clampedHoriz) / max(1.80 * physHeight, 0.08), 0.48 * physHeight * bend);
    pos += clampedHoriz - upFace * drop;

    // Wave-aligned normal & macro-axis tilt creates luminous sunlit wave bands when gusts roll across open fields.
    const float3 tiltDir = wf.dir * (push * 0.82) + wf.crossDir * (lateral * 0.70);
    normal = normalize(normal - upFace * (rise * dot(normal, tiltDir) * 0.82) + tiltDir * (0.36 * rise));
    macroAxisY = normalize(macroAxisY + tiltDir * (0.52 * rise));
    windCrest = saturate(wf.crest * min(effForce * 1.15, 1.35));
}

// Fast path consuming per-tuft precomputed WindField from TuftPrep.hlsl (zero EvaluateWindField per vertex).
void AnimateGrassTuftPrepared(float4 windDirForce, float4 windCrossTf, float4 windScalars,
                              float3 upFace, uint seed, uint bladeSeed, float rise,
                              float physHeight, float3 localVertPos, inout float3 pos, inout float3 normal,
                              inout float3 macroAxisY, out float windCrest) {
    windCrest = 0.0;
    const float effForce = windDirForce.w;
    if (effForce <= 1e-4 || rise <= 1e-4)
        return;

    uint hTuft = seed * 0x9e3779b9u;
    hTuft ^= hTuft >> 16;
    const float tuftPhase = (hTuft & 65535u) / 65536.0;

    uint hBlade = bladeSeed * 0x85ebca6bu;
    hBlade ^= hBlade >> 13;
    hBlade *= 0xc2b2ae35u;
    hBlade ^= hBlade >> 16;
    const float bladePhase = (hBlade & 65535u) / 65536.0;
    const float stiffness = lerp(0.74, 1.28, ((hBlade >> 16) & 255u) / 255.0);
    const float tf = windCrossTf.w;
    const float gust = windScalars.x;
    const float basePush = windScalars.y;
    const float curl = windScalars.z;

    const float bend = rise * rise;
    const float tipFlex = rise * rise * rise;
    const float flutter = (0.70 * WindWave(tf * 1.55 + bladePhase * 9.0 + tuftPhase * 3.0)
                         + 0.30 * WindWave(tf * 2.85 + bladePhase * 15.0 + localVertPos.x * 2.2))
                        * (0.04 + 0.16 * gust);
    const float push = effForce * stiffness * (basePush + flutter * (0.50 + 0.65 * rise));
    const float lateral = effForce * stiffness * (0.13 * curl + 0.07 * gust * WindWave(tf * 1.20 + bladePhase * 7.0 + tuftPhase * 4.0));

    const float3 dir = windDirForce.xyz;
    const float3 crossDir = windCrossTf.xyz;
    const float3 horiz = (dir * push + crossDir * lateral) * physHeight * (0.76 * bend + 0.24 * tipFlex);
    const float horizLen = length(horiz);
    const float maxHoriz = 0.84 * physHeight * bend;
    const float3 clampedHoriz = horizLen > maxHoriz ? horiz * (maxHoriz / horizLen) : horiz;
    const float drop = min(dot(clampedHoriz, clampedHoriz) / max(1.80 * physHeight, 0.08), 0.48 * physHeight * bend);
    pos += clampedHoriz - upFace * drop;

    const float3 tiltDir = dir * (push * 0.82) + crossDir * (lateral * 0.70);
    normal = normalize(normal - upFace * (rise * dot(normal, tiltDir) * 0.82) + tiltDir * (0.36 * rise));
    macroAxisY = normalize(macroAxisY + tiltDir * (0.52 * rise));
    windCrest = windScalars.w;
}

#ifdef PLANET_FOLIAGE_LOD_HLSLI
// Three-tier hierarchical skeletal wind for near foliage meshes (and synchronized shadow casters):
//   Tier 3: Individual leaf-card petiole flutter & torsional shimmer around authored _LEAF_PIVOT (extra.leaf.xyz)
//   Tier 2: Independent branch/shoot rotational sway around authored _WIND_PIVOT (extra.shoot.xyz)
//   Tier 1: Arc-length trunk & crown heave driven by quadratic aerodynamic drag from Exolune's climate wind.
// Both mesh and shadow passes execute identical math; all motion reaches zero before the mesh/impostor relay.
struct FoliageMeshWind {
    float4 dirForce;  // xyz: wf.dir, w: wf.force
    float4 crossFreq; // xyz: wf.crossDir, w: wf.freq
    float4 waves;     // x: wf.gust, y: wf.ripple, z: wf.curl, w: reserved
};

void AnimateFoliageWithField(ObjectInstance o, WindField wf, float localHeight, bool leaf,
                             float3 shootPivotLocal, float shootWeight,
                             float3 leafPivotLocal, float leafWeight,
                             float sourcePhase, inout float3 position, inout float3 normal) {
    const uint kind = (o.seed >> 3) & 3u;
    const float visible = PlanetFoliageStoredWindShare(o);
    if (visible <= 0.0) return;
    const float3 up = PlantUp(o);
    const bool isGroundHerb = GameVegetation() && GroundPlant(o);
    // Ground herbs and understory shrubs benefit from canopy shelter just like procedural grass.
    const float canopyShelter = (isGroundHerb || kind == SHRUB) ? lerp(1.0, 0.28, saturate(DrawTreeCover(o.axisY.z))) : 1.0;
    const float force = wf.force * canopyShelter * visible;
    if (force <= 1e-4) return;

    uint hash = o.seed * 0x9e3779b9u; hash ^= hash >> 16;
    const float phase = (hash & 65535u) / 65536.0;
    const float tf = foliageWind.w * wf.freq;
    const float height = saturate(localHeight);
    const float physicalHeight = Scale(o).y;
    const float ownWave = 0.75 + 0.18 * WindWave(tf * 0.15 + phase) + 0.07 * WindWave(tf * 0.36 + phase);
    const float gust = wf.gust * lerp(0.82, 1.18, saturate(ownWave));
    // Strong lull contrast in light breeze, brisk continuous agitation in strong gales.
    const float gustEnergy = 0.12 + 0.96 * gust;

    // Tier 3: Individual leaf-card flutter & torsional sun-glint around authored petiole pivot (_LEAF_PIVOT).
    // At leafWeight == 0 (petiole attachment on shoot), angle == 0 so leaves never detach from their twig.
    if (leaf && leafWeight > 1e-4) {
        const float3 leafPivotW = ToWorld(leafPivotLocal, o);
        float3 relLeaf = position - leafPivotW;
        const float relL2 = dot(relLeaf, relLeaf);
        if (relL2 > 1e-7 && relL2 < 4.0) {
            const float leafHash = frac(dot(leafPivotLocal, float3(127.1, 311.7, 74.7)) + sourcePhase * 0.15915494);
            const float fA = WindWave(tf * 2.15 + leafHash * 13.0 + sourcePhase * 0.9 + phase * 5.0);
            const float fB = WindWave(tf * 3.75 + leafHash * 23.0 + sourcePhase * 1.7);
            const float flapAngle = clamp((0.68 * fA + 0.32 * fB) * (0.18 + 0.16 * wf.ripple) * leafWeight * force * gustEnergy, -0.48, 0.48);
            const float twistAngle = clamp((0.62 * fB - 0.38 * fA) * 0.14 * leafWeight * force * gustEnergy, -0.34, 0.34);
            relLeaf = WindRotateAroundAxis(relLeaf, wf.crossDir, flapAngle);
            normal  = WindRotateAroundAxis(normal,  wf.crossDir, flapAngle);
            relLeaf = WindRotateAroundAxis(relLeaf, wf.dir,      twistAngle);
            normal  = WindRotateAroundAxis(normal,  wf.dir,      twistAngle);
            position = leafPivotW + relLeaf;
        }
    }

    // Tier 2: Independent secondary branch/shoot rotational sway around authored wood junction (_WIND_PIVOT).
    // Both shoot stems and attached leaf bases share shootPivotLocal, shootWeight & sourcePhase -> rigid lockstep.
    if (shootWeight > 1e-4) {
        const float3 shootPivotW = ToWorld(shootPivotLocal, o);
        float3 relShoot = position - shootPivotW;
        const float relS2 = dot(relShoot, relShoot);
        if (relS2 > 1e-7 && relS2 < 64.0) {
            const float sA = WindWave(tf * 0.88 + sourcePhase * 0.65 + phase * 4.0);
            const float sB = WindWave(tf * 1.65 + sourcePhase * 1.35 + phase * 7.0);
            const float shootScale = isGroundHerb ? 0.26 : (kind == SHRUB ? 0.21 : 0.15);
            const float bendAngle = clamp((0.46 * gust + 0.26 * gustEnergy * sA + 0.20 * wf.ripple + 0.08 * gustEnergy * sB)
                                          * shootScale * shootWeight * force, -0.46, 0.46);
            const float curlAngle = clamp((0.55 * wf.curl + 0.45 * gustEnergy * sB)
                                          * (0.50 * shootScale) * shootWeight * force, -0.30, 0.30);
            relShoot = WindRotateAroundAxis(relShoot, wf.crossDir, bendAngle);
            normal   = WindRotateAroundAxis(normal,   wf.crossDir, bendAngle);
            relShoot = WindRotateAroundAxis(relShoot, wf.dir,      curlAngle);
            normal   = WindRotateAroundAxis(normal,   wf.dir,      curlAngle);
            position = shootPivotW + relShoot;
        }
    } else if (leaf) {
        // Fallback secondary canopy bough & leaf ripple for legacy models lacking authored _WIND_PIVOT attributes.
        const float3 relCrown = position - o.pos;
        const float crownHash = frac(dot(relCrown, float3(0.37, 0.61, 0.43)) + phase * 5.0);
        const float boughWave = WindWave(tf * 0.96 + crownHash * 6.0 + phase * 3.0) * (0.048 * min(physicalHeight, 12.0)) * height * force * gustEnergy;
        const float leafBuzz  = WindWave(tf * 2.45 + crownHash * 17.0) * min(0.036, 0.018 * physicalHeight) * height * force * gustEnergy;
        position += (wf.dir * 0.78 + wf.crossDir * (0.45 * wf.curl)) * boughWave + normal * leafBuzz;
        normal = normalize(normal + (wf.dir * boughWave + wf.crossDir * leafBuzz) * 0.38);
    }

    // Tier 1: Trunk & crown sway driven by real climate aerodynamic drag (strictly 0 at ground roots).
    const float flexibility = isGroundHerb ? 0.095 : (kind == SHRUB ? 0.055 : 0.016);
    const float amplitude = force * flexibility * gust;
    const float3 bendVec = (wf.dir * (1.0 + 0.20 * wf.ripple) + wf.crossDir * (0.28 * wf.curl))
                         * (physicalHeight * height * height * amplitude);
    const float drop = min(dot(bendVec, bendVec) / max(2.0 * physicalHeight, 0.25), 0.26 * physicalHeight * height * height);
    position += bendVec - up * drop;
    normal = normalize(normal - up * (1.85 * height * amplitude * dot(normal, wf.dir)));
}

void AnimateFoliageWeightedPrepared(ObjectInstance o, FoliageMeshWind mw, float localHeight, bool leaf,
                                    float3 shootPivotLocal, float shootWeight,
                                    float3 leafPivotLocal, float leafWeight,
                                    float sourcePhase, inout float3 position, inout float3 normal) {
    WindField wf = (WindField)0;
    wf.dir = mw.dirForce.xyz;
    wf.force = mw.dirForce.w;
    wf.crossDir = mw.crossFreq.xyz;
    wf.freq = mw.crossFreq.w;
    wf.gust = mw.waves.x;
    wf.ripple = mw.waves.y;
    wf.curl = mw.waves.z;
    AnimateFoliageWithField(o, wf, localHeight, leaf, shootPivotLocal, shootWeight, leafPivotLocal, leafWeight, sourcePhase, position, normal);
}

void AnimateFoliagePrepared(ObjectInstance o, FoliageMeshWind mw, float localHeight, bool leaf, inout float3 position, inout float3 normal) {
    AnimateFoliageWeightedPrepared(o, mw, localHeight, leaf, float3(0, 0, 0), 0.0, float3(0, 0, 0), 0.0, 0.0, position, normal);
}

void AnimateFoliageWeighted(ObjectInstance o, float localHeight, bool leaf,
                            float3 shootPivotLocal, float shootWeight,
                            float3 leafPivotLocal, float leafWeight,
                            float sourcePhase, inout float3 position, inout float3 normal) {
    if (PlanetFoliageStoredWindShare(o) <= 0.0) return;
    const WindField wf = EvaluateWindField(o.pos, PlantUp(o), foliageWind.w);
    AnimateFoliageWithField(o, wf, localHeight, leaf, shootPivotLocal, shootWeight, leafPivotLocal, leafWeight, sourcePhase, position, normal);
}

void AnimateFoliage(ObjectInstance o, float localHeight, bool leaf, inout float3 position, inout float3 normal) {
    AnimateFoliageWeighted(o, localHeight, leaf, float3(0, 0, 0), 0.0, float3(0, 0, 0), 0.0, 0.0, position, normal);
}
#endif
#endif
