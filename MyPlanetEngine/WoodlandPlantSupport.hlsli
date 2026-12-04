#ifndef WOODLAND_PLANT_SUPPORT_HLSLI
#define WOODLAND_PLANT_SUPPORT_HLSLI
#include "PlanetFoliageLod.hlsli"

// One accepted plant keeps its original model, seed, height, source visibility and both
// LOD measures. An unsupported move returns the original instance and spends its original quota.
void TransportWoodlandPlant(Candidate k, uint species, float strength, float placementQuantile,
                            uint3 plantKey, float3 t1, float3 t2, inout ObjectInstance o, inout float gap)
{
    const float3 seaQ = (float3)(k.p - (double3)detailAnchor.xyz * (double)detailOrigin.w);
    float density;
    const float3 delta = WoodlandTransport(seaQ,k.up,strength,-16.0,false,density);
    if (dot(delta,delta) < 0.0001) return;
    const double3 target = k.p + (double3)delta;
    const double3 at = target * INV_R;
    const float3 up = normalize((float3)at), localUp = FaceLocal(up);
    const double3 cam = Double3(camX,camY,camZ);
    const float3 sea = FaceLocal((float3)(target-cam));
    const float3 centred = sea + float3(camPlane.xy,faceParams.y+faceParams.z);
    const float2 xy = faceParams.y * centred.xy / centred.z;
    float drawn,horizon,water; float3 normal;
    if (!MeshElevationAt(xy,drawn,horizon,normal,water)) return;
    const float grade = SlopeOf(dot(normal,localUp));
    if (drawn <= 0.0 || drawn < water-0.02 || grade > 1.10) return;
    const float3 drawnPos = sea + localUp * drawn;
    if (CityOccupied(drawnPos) || (k.size > 3.0 && CityCorridor(drawnPos))) return;

    // Separate cache entry from the immutable source and its four root contacts.
    // The target key includes the plant's source cell; geometry is refitted at its endpoint.
    const uint3 key = plantKey | uint3(0u,0u,1u<<17u);
    float4 site;
    if (!GroundCached(key,site)) {
        const float h = ExactElevation(at);
        const float wet = gWaterLevel, bar = gBarMobility;
        site = float4(h,wet,0.0,0.0);
        if (h > 0.0 && h >= wet-0.02) {
            const float3 q = seaQ + delta + up*h;
            const float3 north = float3(faceX.y,faceY.y,faceZ.y);
            const float sinLat = up.y;
            const float3 pole = north - sinLat * localUp;
            const float3 poleward = (sinLat<0.0 ? -1.0 : 1.0) * pole * rsqrt(max(dot(pole,pole),1e-12));
            Materials mat = GroundMaterials(q,h,localUp,normal,normal,sinLat,poleward,log2(k.d),t1*k.d,t2*k.d,0,0,0);
            float cover = PlantGround(mat);
            [branch] if (ShoreVegetationEnabled()) {
                const float3 east = normalize(cross(up,abs(up.y)<0.95 ? float3(0,1,0) : float3(1,0,0)));
                const float3 northAt = cross(east,up);
                if (h<BEACH_ROOT_LIMIT && grade<BEACH_SLOPE.y)
                    mat.sandyShore = WoodyShoreSupport(mat,BeachSeaAccess(at,east,northAt),grade);
                cover *= EstablishedShoreCover(ShoreAt(mat,h,grade,bar,up));
                if (h<BEACH_ROOT_LIMIT && OnActiveBeachScarp(mat,h,wet,at,east,northAt)) cover=0.0;
            }
            site.w=cover;
        }
    }
    if (placementQuantile >= site.w) {
        KeepGround(key,site);
        return;
    }
    const float span = k.size / max(length(drawnPos)*pixelAngle,1e-5);
    const float h = lerp(drawn,site.x,smoothstep(PLANT_LOD_PIXELS.y,PLANT_LOD_PIXELS.x,span));
    float3 pos = sea + localUp*h;
#if TERRAIN_FOLD_REVIEW && !defined(AIRLESS_SURFACE)
    float foldWeight=0.0; float3 foldNormal=localUp;
    FoldDeltaAt(at,localUp,h,pos,foldWeight,foldNormal);
    if (foldWeight>0.0) {
        KeepGround(key,site);
        return;
    }
#endif
    // The destination frame's slope is sampled on the rendered terrain, then on the four exact
    // contacts for near trunks as in the original placement. Roots never inherit the source slope.
    if (species<SHRUB) {
        float3 east=cross(up,float3(0,1,0));
        if (dot(east,east)<1e-10) east=cross(up,float3(1,0,0));
        east=normalize(east);
        const float3 north=cross(east,up);
        const float radius=PlantRootRadius(o.size,species==BROADLEAF?o.axisY.y:1.0,o.seed);
        const float scale=-radius/max(0.1,dot(normal,localUp));
        const float de=scale*dot(normal,FaceLocal(east)), dn=scale*dot(normal,FaceLocal(north));
        float4 contacts=float4(de,-de,dn,-dn);
        if (span>192.0) {
            if (site.z==0.0) {
                const double step=(double)radius*INV_R;
                const double3 offsets[4]={(double3)east*step,-(double3)east*step,(double3)north*step,-(double3)north*step};
                float rc[4];
                [loop] for (uint j=0u;j<4u;++j) rc[j]=ExactElevation(at+offsets[j])-site.x;
                site.z=asfloat(PackRootContacts(rc[0],rc[1],rc[2],rc[3],radius));
            }
            const uint bits=asuint(site.z);
            const float4 detailed=float4(RootContactValue(bits,0u,radius),RootContactValue(bits,7u,radius),
                                         RootContactValue(bits,14u,radius),RootContactValue(bits,21u,radius));
            contacts=lerp(contacts,detailed,smoothstep(192.0,384.0,span));
        }
        o.albedo.z=asfloat(PackRootContacts(contacts.x,contacts.y,contacts.z,contacts.w,radius));
    }
    KeepGround(key,site);
    const float pixels=PlanetFoliagePixels(o,species), geometry=PlanetFoliageGeometryPixels(o,species);
    o.axisX=float3(asfloat(0x40000000u|(k.looks.y>>8u)),pixels,geometry);
    o.pos=pos;
    o.elevation=h;
    o.burial=max(0.15*k.size,0.25*MeshCell(xy));
    gap=(h-drawn-o.burial-0.03*k.size)/max(length(pos)*pixelAngle,1e-5);
    o.axisY.x=SunAboveHorizon(dot(localUp,lightDir.xyz),horizon,0.0);
    o.axisY.z=WoodlandCover(o.axisY.z,density);
}
#endif
