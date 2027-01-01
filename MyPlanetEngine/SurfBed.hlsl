// The relief under the cells the window uncovers, and still water on it.
#include "Planet.hlsli"
#include "PlanetSettings.hlsli"
#include "Relief.hlsli"
#include "Surf.hlsli"
[numthreads(8,8,1)]
void CSMain(uint3 id : SV_DispatchThreadID, uint lane : SV_GroupIndex) {
    LoadGradients(lane, 64);
    const int2 cell = surfFirst + (int2)id.xy;
    if (any(cell < surfCorner) || any(cell >= surfCorner + SURF_N)) return;
    const float2 rest = surfRest + (float2)(cell - surfCorner);
    const float3 local = waveAxisX.xyz * rest.x + waveAxisY.xyz * rest.y;
    // From the nadir, in double: PixelShader.hlsl reads the coast the same way.
    const float3 up = normalize(float3(camPlane.xy + local.xy, faceParams.y + faceParams.z + local.z));
    const float3 offset = up.x * faceX.xyz + up.y * faceY.xyz - (dot(up.xy, up.xy) / (1.0 + up.z)) * faceZ.xyz;
    gExactLattice = true;
    gMaxFrequency = PLANET_RADIUS_KM * 1000.0 / MESH_BAND_LIMIT;
    gCreaseMaxFrequency = gMaxFrequency;
    const float bed = max(ReliefElevation(nadir.xyz + (double3)offset), -SURF_DEEP);
    const uint t = SurfTexel(cell);
    surfBed[t] = bed;
    surfNow[t] = surfNext[t] = float4(max(-bed, 0.0), 0.0, 0.0, 0.0);
    surfDrift[t] = surfDriftNext[t] = 0.0;
    surfWet[t] = bed < 0.0 ? 1.0 : 0.0;
}
