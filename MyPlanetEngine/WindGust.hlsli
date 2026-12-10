#ifndef EXOLUNE_WIND_GUST_HLSLI
#define EXOLUNE_WIND_GUST_HLSLI
// Both periods divide the 4096 s local-effects clock. The integral carries a released leaf with the same gust.
float WindGust(float t) {
    return 0.94 + 0.24 * sin(t * 0.78539816) + 0.14 * sin(t * 0.19634954);
}
float WindTravel(float t, float age) {
    return 0.94 * age + 0.3055775 * (cos((t-age)*0.78539816) - cos(t*0.78539816))
                      + 0.7130141 * (cos((t-age)*0.19634954) - cos(t*0.19634954));
}

// Smooth periodic 3D travelling wind wave in [-1, 1], anchor-invariant on any 32 m / 16 m power-of-2 planet grid.
float WindFieldWave3(float3 p) {
    const float3 a = p * 6.2831853;
    const float w0 = sin(a.x + 0.55 * sin(a.z + 0.4) + 0.35 * cos(a.y));
    const float w1 = sin(a.x * 1.0 - a.z * 1.0 + 0.65 * cos(a.x + a.y * 0.5));
    return 0.62 * w0 + 0.38 * w1;
}

// Orographic speed-up over exposed ridges and mild sheltering inside deep valleys relative to regional ground (m).
float WindRidgeExposure(float groundElevM, float regionalGroundM) {
    const float prominence = groundElevM - regionalGroundM;
    const float ridgeBoost = 0.42 * smoothstep(25.0, 280.0, prominence);
    const float valleyShelter = 0.22 * smoothstep(-35.0, -260.0, prominence);
    return 1.0 + ridgeBoost - valleyShelter;
}

#ifdef PLANET_HLSLI
struct WindField {
    float3 dir;      // face-local horizontal wind direction (unit)
    float3 crossDir; // face-local cross-wind horizontal direction (unit)
    float  force;    // quadratic aerodynamic drag force ~ (v / 5)^1.85 [0..2.2]
    float  freq;     // agitation frequency scale [0.72..1.45] (slow lazy breeze -> brisk gale)
    float  gust;     // sustained-to-gust envelope (quiet lulls in light wind, sustained gusts in gales)
    float  crest;    // sharpened travelling wave crest [0..1] for rolling highlights & dust/snow surges
    float  ripple;   // 16 m travelling wave [-1..1]
    float  shortWave;// 8 m close-range rolling wave [-1..1]
    float  curl;     // cross-wind lateral sway [-1..1]
};

// Unified travelling windfield shared by trees, shrubs, grass tufts, and ground-hugging aeolian transport.
WindField EvaluateWindField(float3 facePos, float3 upFace, float t) {
    WindField wf = (WindField)0;
    const float speed = length(foliageWind.xyz);
    // True quadratic aerodynamic drag (F ~ v^1.85): 0..0.5 m/s stays dead calm (~0.00..0.01),
    // 3 m/s is a gentle breeze (~0.39), 5 m/s bends meadows nicely (~1.0), 7 m/s roars (~1.88).
    wf.force = min(pow(max(speed, 0.0) / 5.0, 1.85), 2.2);
    wf.freq = lerp(0.72, 1.48, smoothstep(1.2, 7.2, speed));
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
    if (wf.force <= 1e-4)
        return wf;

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
    const float vMacro = clamp(speed * 1.45, 1.6, 13.5);
    const float3 pMacroA = frac((q - dirP * (vMacro * phiA * T)) / 32.0);
    const float3 pMacroB = frac((q - dirP * (vMacro * phiB * T)) / 32.0);
    const float macroWave = wA * WindFieldWave3(pMacroA) + wB * WindFieldWave3(pMacroB);

    // 16 m medium wave + 8 m crisp close-range rolling wave so passing gusts visibly glide across open ground.
    const float3 pRipA = frac((q - dirP * (vMacro * 1.45 * phiA * T) + crossP * (1.8 * phiA * T)) / 16.0);
    const float3 pRipB = frac((q - dirP * (vMacro * 1.45 * phiB * T) + crossP * (1.8 * phiB * T)) / 16.0);
    const float ripple = wA * WindFieldWave3(pRipA + float3(0.31, 0.17, 0.53))
                       + wB * WindFieldWave3(pRipB + float3(0.31, 0.17, 0.53));
    const float3 pShortA = frac((q - dirP * (vMacro * 1.75 * phiA * T) - crossP * (1.2 * phiA * T)) / 8.0);
    const float3 pShortB = frac((q - dirP * (vMacro * 1.75 * phiB * T) - crossP * (1.2 * phiB * T)) / 8.0);
    const float shortWave = wA * WindFieldWave3(pShortA + float3(0.73, 0.29, 0.11))
                          + wB * WindFieldWave3(pShortB + float3(0.73, 0.29, 0.11));
    const float curl = wA * WindFieldWave3(pMacroA.yzx + float3(0.41, 0.67, 0.13))
                     + wB * WindFieldWave3(pMacroB.yzx + float3(0.41, 0.67, 0.13));

    // Light breezes pause in long quiet lulls (steady ~ 0.06); roaring gales (>= 6 m/s) keep a strong sustained wind
    // baseline (steady ~ 0.58) with violent surging gusts riding on top.
    const float qDrift = dot(frac(q / 64.0), float3(1.1, 0.5, 0.9)) * 6.2831853;
    const float slowA = 0.5 + 0.5 * sin(t * (6.2831853 * 64.0 / 4096.0) + 0.2 + 0.35 * sin(qDrift));
    const float slowB = 0.5 + 0.5 * sin(t * (6.2831853 * 107.0 / 4096.0) - 0.6 + 0.25 * cos(qDrift));
    const float rawLull = pow(saturate(0.55 * slowA + 0.45 * slowB), 1.55);
    const float steady = lerp(0.06, 0.58, smoothstep(2.2, 6.8, speed));
    const float env = lerp(steady, 1.0, rawLull);

    const float rawCrest = saturate(0.48 + 0.36 * macroWave + 0.24 * ripple + 0.18 * shortWave);
    const float sharpCrest = pow(rawCrest, 1.45);
    wf.crest = sharpCrest * env;
    wf.gust = WindGust(t) * lerp(steady * 0.75, 1.32, env * (0.35 + 0.65 * sharpCrest));
    wf.ripple = ripple * env;
    wf.shortWave = shortWave * env;
    wf.curl = curl * (0.25 + 0.75 * env);
    return wf;
}
#endif
#endif
