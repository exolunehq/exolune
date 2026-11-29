#ifndef FOLIAGE_WIND_HLSLI
#define FOLIAGE_WIND_HLSLI

float WindWave(float x) {
    float a=abs(frac(x+0.5)*2.0-1.0);
    return 2.0*a*a*(3.0-2.0*a)-1.0;
}

// Smooth periodic 3D travelling wind wave in [-1, 1], anchor-invariant on any 32 m / 16 m power-of-2 planet grid.
float WindFieldWave3(float3 p) {
    const float3 a = p * 6.2831853;
    const float w0 = sin(a.x + 0.55 * sin(a.z + 0.4) + 0.35 * cos(a.y));
    const float w1 = sin(a.x * 1.0 - a.z * 1.0 + 0.65 * cos(a.x + a.y * 0.5));
    return 0.62 * w0 + 0.38 * w1;
}

struct WindField {
    float3 dir;      // face-local horizontal wind direction (unit)
    float3 crossDir; // face-local cross-wind horizontal direction (unit)
    float  force;    // wind strength [0..2]
    float  gust;     // travelling macro gust envelope [0.35..1.65]
    float  ripple;   // higher-frequency travelling wave [-1..1]
    float  curl;     // cross-wind lateral sway [-1..1]
};

// Unified travelling windfield shared by trees, shrubs, and grass tufts (anchor-invariant & dual-phase seamless).
WindField EvaluateWindField(float3 facePos, float3 upFace, float t) {
    WindField wf = (WindField)0;
    const float speed = length(foliageWind.xyz);
    wf.force = min(speed / 6.0, 2.0);
    float3 dir = foliageWind.xyz - upFace * dot(upFace, foliageWind.xyz);
    const float d2 = dot(dir, dir);
    if (d2 > 1e-8) {
        dir *= rsqrt(d2);
    } else {
        dir = abs(upFace.z) < 0.9 ? float3(0.0, 0.0, 1.0) : float3(1.0, 0.0, 0.0);
        dir = normalize(dir - upFace * dot(upFace, dir));
    }
    wf.dir = dir;
    wf.crossDir = normalize(cross(upFace, dir));
    if (wf.force <= 1e-5) {
        wf.gust = 0.65;
        return wf;
    }

    // Planet-frame anchor-relative position (m): detailOrigin.w is a large power-of-2 multiple of 32 m.
    const float3 q = detailOrigin.xyz + facePos.x * faceX.xyz + facePos.y * faceY.xyz + facePos.z * faceZ.xyz;
    const float3 dirP = dir.x * faceX.xyz + dir.y * faceY.xyz + dir.z * faceZ.xyz;
    const float3 crossP = wf.crossDir.x * faceX.xyz + wf.crossDir.y * faceY.xyz + wf.crossDir.z * faceZ.xyz;

    // Dual-phase seamless advection (period T = 16 s; wA^2 + wB^2 = 1 preserves zero-mean wave variance everywhere).
    const float T = 16.0;
    const float phiA = frac(t / T);
    const float phiB = frac(t / T + 0.5);
    const float wA = sin(3.14159265 * phiA);
    const float wB = sin(3.14159265 * phiB);
    const float vMacro = clamp(speed * 1.15, 2.5, 14.0);
    const float3 pMacroA = frac((q - dirP * (vMacro * phiA * T)) / 32.0);
    const float3 pMacroB = frac((q - dirP * (vMacro * phiB * T)) / 32.0);
    const float macroWave = wA * WindFieldWave3(pMacroA) + wB * WindFieldWave3(pMacroB);

    // Faster 16 m travelling ripple & cross-wind curl for lively meadow shimmer and canopy waves.
    const float3 pRipA = frac((q - dirP * (vMacro * 1.45 * phiA * T) + crossP * (1.8 * phiA * T)) / 16.0);
    const float3 pRipB = frac((q - dirP * (vMacro * 1.45 * phiB * T) + crossP * (1.8 * phiB * T)) / 16.0);
    const float ripple = wA * WindFieldWave3(pRipA + float3(0.31, 0.17, 0.53))
                       + wB * WindFieldWave3(pRipB + float3(0.31, 0.17, 0.53));
    const float curl = wA * WindFieldWave3(pMacroA.yzx + float3(0.41, 0.67, 0.13))
                     + wB * WindFieldWave3(pMacroB.yzx + float3(0.41, 0.67, 0.13));

    wf.gust = saturate(0.72 + 0.44 * macroWave + 0.16 * ripple) * 1.35 + 0.25;
    wf.ripple = ripple;
    wf.curl = curl;
    return wf;
}

// Travelling wind wave + arc-length bend + tip flutter for instanced grass tufts (ObjectVertex.hlsl / TuftVertex.hlsl).
void AnimateGrassTuft(float3 instancePos, float3 upFace, float canopy, uint seed, float rise, float physHeight,
                      float3 localVertPos, inout float3 pos, inout float3 normal, inout float3 macroAxisY) {
    const float dist = length(instancePos);
    const float distFade = 1.0 - smoothstep(48.0, 82.0, dist);
    if (distFade <= 0.0 || rise <= 1e-4)
        return;
    const WindField wf = EvaluateWindField(instancePos, upFace, foliageWind.w);
    const float shelter = lerp(1.0, 0.34, saturate(canopy));
    const float effForce = max(wf.force, 0.18) * shelter * distFade;
    uint hash = seed * 0x9e3779b9u;
    hash ^= hash >> 16;
    const float phase = (hash & 65535u) / 65536.0;
    const float t = foliageWind.w;

    const float bend = rise * rise;
    const float flutter = WindWave(t * 2.15 + phase * 7.0 + localVertPos.x * 1.9 + localVertPos.z * 1.3)
                        * (0.12 + 0.10 * wf.gust);
    const float push = effForce * (0.20 * wf.gust + 0.12 * wf.ripple + flutter);
    const float lateral = effForce * (0.10 * wf.curl + 0.06 * WindWave(t * 1.65 + phase * 5.0));

    const float3 horiz = (wf.dir * push + wf.crossDir * lateral) * physHeight * bend;
    const float horiz2 = dot(horiz, horiz);
    const float drop = min(horiz2 / max(2.0 * physHeight, 0.10), 0.36 * physHeight * bend);
    pos += horiz - upFace * drop;

    // Tilt both blade normal and macro tuft axis so sunlight highlights ripple smoothly across waving meadows.
    const float3 tiltDir = wf.dir * (push * 0.72) + wf.crossDir * (lateral * 0.72);
    normal = normalize(normal - upFace * (rise * dot(normal, tiltDir)) + tiltDir * (0.28 * rise));
    macroAxisY = normalize(macroAxisY + tiltDir * (0.38 * rise));
}

#ifdef PLANET_FOLIAGE_LOD_HLSLI
// Near meshes only: both wind layers reach zero before the mesh/impostor relay.
// The two material passes receive identical time, seed and vertices. No simulation state or CPU work per plant.
void AnimateFoliageWeighted(ObjectInstance o,float localHeight,bool leaf,float shootWeight,float leafWeight,float sourcePhase,inout float3 position,inout float3 normal) {
    const uint kind=(o.seed>>3)&3u;
    float visible=PlanetFoliageStoredWindShare(o);
    if (visible<=0.0) return;
    const float3 up=PlantUp(o);
    const WindField wf=EvaluateWindField(o.pos,up,foliageWind.w);
    const float force=wf.force*visible;
    if (force<=0.0) return;
    uint hash=o.seed*0x9e3779b9u; hash^=hash>>16;
    float phase=(hash&65535u)/65536.0, t=foliageWind.w;
    float ownWave=0.72+0.20*WindWave(t*0.145+phase)+0.08*WindWave(t*0.39+phase);
    float gust=lerp(ownWave,wf.gust,0.62);
    float height=saturate(localHeight), flexibility=kind==SHRUB ? 0.052 : 0.0135;
    float amplitude=force*flexibility*gust;
    const float physicalHeight=Scale(o).y;
    const float3 bendVec=(wf.dir+wf.crossDir*(0.24*wf.curl))*(physicalHeight*height*height*amplitude);
    const float drop=min(dot(bendVec,bendVec)/max(2.0*physicalHeight,0.35),0.18*physicalHeight*height*height);
    position+=bendVec-up*drop;
    normal=normalize(normal-up*(2.0*height*amplitude*dot(normal,wf.dir)));
    if (leaf) {
        const float gustEnergy=0.55+0.55*wf.gust;
        float flutter=WindWave(t*1.875+phase*7.0+height*0.5+sourcePhase)*min(0.020,0.013*physicalHeight)*height*force*gustEnergy;
        position+=normal*(flutter*shootWeight);
        position+=up*(WindWave(t*2.625+phase*5.0+sourcePhase)*min(0.009,0.0045*physicalHeight)*height*force*gustEnergy*leafWeight);
    }
}
void AnimateFoliage(ObjectInstance o,float localHeight,bool leaf,inout float3 position,inout float3 normal) {
    AnimateFoliageWeighted(o,localHeight,leaf,1.0,0.0,0.0,position,normal);
}
#endif
#endif
