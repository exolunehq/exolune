#ifndef WOODLAND_PLANT_SUPPORT_HLSLI
#define WOODLAND_PLANT_SUPPORT_HLSLI
#include "PlanetFoliageLod.hlsli"

// One accepted plant keeps its original model, seed, height, source visibility and both
// LOD measures. An unsupported move returns the original instance and spends its original quota.
// Returns true when PLANT_DEFER_EXACT_GROUND emits a Mode 2 probe job and defers this tile to Pass 2.
bool TransportWoodlandPlant(Candidate k, uint species, float strength, float placementQuantile,
                            uint slice, uint plane, int2 tile, uint first, uint cellI,
                            uint3 plantKey, float3 t1, float3 t2, bool isPass2,
                            inout ObjectInstance o, inout float gap)
{
    const float3 seaQ = (float3)(k.p - (double3)detailAnchor.xyz * (double)detailOrigin.w);
    float density;
    const float3 delta = WoodlandTransport(seaQ,k.up,strength,-16.0,false,density);
    if (dot(delta,delta) < 0.0001) return false;
    const double3 target = k.p + (double3)delta;
    const double3 at = target * INV_R;
    const float3 up = normalize((float3)at), localUp = FaceLocal(up);
    const double3 cam = Double3(camX,camY,camZ);
    const float3 sea = FaceLocal((float3)(target-cam));
    const float3 centred = sea + float3(camPlane.xy,faceParams.y+faceParams.z);
    const float2 xy = faceParams.y * centred.xy / centred.z;
    float drawn,horizon,water; float3 normal;
    if (!MeshElevationAt(xy,drawn,horizon,normal,water)) return false;
    const float grade = SlopeOf(dot(normal,localUp));
    if (drawn <= 0.0 || drawn < water-0.02 || grade > 1.10) return false;
    const float3 drawnPos = sea + localUp * drawn;
    if (CityOccupied(drawnPos) || (k.size > 3.0 && CityCorridor(drawnPos))) return false;

    const float span = k.size / max(length(drawnPos)*pixelAngle,1e-5);
    const float radius = species < SHRUB ? PlantRootRadius(o.size, species == BROADLEAF ? o.axisY.y : 1.0, o.seed) : 0.0;
    const bool needRoots = species < SHRUB && span > 192.0;

    // Separate cache entry from the immutable source and its four root contacts.
    const uint3 key = plantKey | uint3(0u,0u,1u<<17u);
    const uint writeTag = isPass2 ? 3u : 1u;
    float4 site;
    const bool fromKept = isPass2 && (GroundKept(key, site) || GroundKeptTag(key, 1u, site));
    const bool fromCache = !fromKept && GroundCached(key, site);
    if (!fromKept && !fromCache) {
#ifdef PLANT_DEFER_EXACT_GROUND
        if (!isPass2) {
            const uint hdr = (slice * 4u + plane) | (first << 8u) | (cellI << 16u)
                           | (needRoots ? (1u << 20u) : 0u) | (2u << 24u);
            EmitPlantProbeJob(uint4(hdr, (uint)tile.x, (uint)tile.y, asuint(radius)),
                              uint4(asuint(strength), asuint(normal.x), asuint(normal.y), asuint(normal.z)));
            return true;
        }
        return false; // ultra-rare hash collision fallback: keep original instance
#else
        return false;
#endif
    }
    if (placementQuantile >= site.w) {
        if (!fromKept) KeepGroundTag(key, site, writeTag);
        return false;
    }
    const float h = lerp(drawn,site.x,smoothstep(PLANT_LOD_PIXELS.y,PLANT_LOD_PIXELS.x,span));
    float3 pos = sea + localUp*h;
#if TERRAIN_FOLD_REVIEW && !defined(AIRLESS_SURFACE)
    float foldWeight=0.0; float3 foldNormal=localUp;
    FoldDeltaAt(at,localUp,h,pos,foldWeight,foldNormal);
    if (foldWeight>0.0) {
        if (!fromKept) KeepGroundTag(key, site, writeTag);
        return false;
    }
#endif
    // The destination frame's slope is sampled on the rendered terrain, then on the four exact
    // contacts for near trunks as in the original placement. Roots never inherit the source slope.
    if (species<SHRUB) {
        float3 east=cross(up,float3(0,1,0));
        if (dot(east,east)<1e-10) east=cross(up,float3(1,0,0));
        east=normalize(east);
        const float3 north=cross(east,up);
        const float scale=-radius/max(0.1,dot(normal,localUp));
        const float de=scale*dot(normal,FaceLocal(east)), dn=scale*dot(normal,FaceLocal(north));
        float4 contacts=float4(de,-de,dn,-dn);
        if (needRoots) {
            if (site.z==0.0) {
#ifdef PLANT_DEFER_EXACT_GROUND
                if (!isPass2) {
                    const uint hdr = (slice * 4u + plane) | (first << 8u) | (cellI << 16u)
                                   | (1u << 20u) | (1u << 21u) | (2u << 24u); // hasBaseSite = bit 21
                    EmitPlantProbeJob(uint4(hdr, (uint)tile.x, (uint)tile.y, asuint(radius)),
                                      uint4(asuint(strength), asuint(normal.x), asuint(normal.y), asuint(normal.z)));
                    return true;
                }
#endif
            }
            if (site.z != 0.0) {
                const uint bits=asuint(site.z);
                const float4 detailed=float4(RootContactValue(bits,0u,radius),RootContactValue(bits,7u,radius),
                                             RootContactValue(bits,14u,radius),RootContactValue(bits,21u,radius));
                contacts=lerp(contacts,detailed,smoothstep(192.0,384.0,span));
            }
        }
        o.albedo.z=asfloat(PackRootContacts(contacts.x,contacts.y,contacts.z,contacts.w,radius));
    }
    if (!fromKept) KeepGroundTag(key, site, writeTag);
    const float pixels=PlanetFoliagePixels(o,species), geometry=PlanetFoliageGeometryPixels(o,species);
    o.axisX=float3(asfloat(0x40000000u|(k.looks.y>>8u)),pixels,geometry);
    o.pos=pos;
    o.elevation=h;
    o.burial=max(0.15*k.size,0.25*MeshCell(xy));
    gap=(h-drawn-o.burial-0.03*k.size)/max(length(pos)*pixelAngle,1e-5);
    o.axisY.x=SunAboveHorizon(dot(localUp,lightDir.xyz),horizon,0.0);
    o.axisY.z=WoodlandCover(o.axisY.z,density);
    return false;
}
#endif
