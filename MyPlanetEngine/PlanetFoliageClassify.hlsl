#include "Planet.hlsli"
#include "Objects.hlsli"
#include "PlanetFoliageLod.hlsli"
#include "CrownAdmission.hlsli"
#include "DrylandCrowns.hlsli"
#include "HabitatReview.hlsli"
#include "PlanetFoliageReflection.hlsli"
#ifdef FOLIAGE_SCATTER
#define TERRAIN_BELOW_ATMOSPHERE
#include "Atmosphere.hlsli"
#include "ForestColumns.hlsli"
#include "Climate.hlsli"
#include "TreeLeafSeason.hlsli"
#include "GroundFlower.hlsli"
#include "WindGust.hlsli"
#endif
StructuredBuffer<ObjectInstance> finePlants:register(t0);
StructuredBuffer<ObjectInstance> coarsePlants:register(t1);
ByteAddressBuffer sourceCounts:register(t2);
StructuredBuffer<uint> modelLevels:register(t3);
RWStructuredBuffer<ObjectInstance> outputPlants:register(u0);
RWByteAddressBuffer arguments:register(u1);
RWStructuredBuffer<uint> meshOrder:register(u2);
#ifdef FOLIAGE_SCATTER
struct FoliageMeshWind { float4 dirForce; float4 crossFreq; float4 waves; };
RWStructuredBuffer<FoliageMeshWind> meshWind:register(u3);
#endif
cbuffer ClassifySettings:register(b1) { uint queueBaseLow,queueBaseHigh,orderBaseLow,orderBaseHigh; };
static const uint SOURCE_CAPACITY=262144,QUEUE_CAPACITY=524288,ORDER_CAPACITY=2*QUEUE_CAPACITY,STRIDE=28;
void Place(ObjectInstance plant,uint species,uint model,uint level,uint sourceId) {
    uint command=model*FOLIAGE_REPRESENTATIONS+level;
#ifdef FOLIAGE_SCATTER
    uint slot;arguments.InterlockedAdd(FOLIAGE_MODEL_CURSORS+command*4,1,slot);
    uint count=arguments.Load(command*STRIDE+12),first=arguments.Load(command*STRIDE+24);
    if (slot<count) {
        if (level==FOLIAGE_MESH_LODS) outputPlants[(species*2+1)*QUEUE_CAPACITY+first+slot]=plant;
        else meshOrder[species*ORDER_CAPACITY+first+slot]=sourceId;
    }
#else
    uint ignored;arguments.InterlockedAdd(FOLIAGE_MODEL_COUNTS+command*4,1,ignored);
#endif
}
[numthreads(64,1,1)]
void CSMain(uint thread:SV_DispatchThreadID) {
    if (PlantsDisabled()) return;
    const uint fineCount = min(sourceCounts.Load(23*4), SOURCE_CAPACITY);
    const bool coarse = thread >= fineCount;
    const uint index = coarse ? thread - fineCount : thread;
    if (coarse && index >= min(sourceCounts.Load(31*4), SOURCE_CAPACITY)) return;
    // Keep the original source address used by the two mesh-level order lists.
    const uint id = coarse ? SOURCE_CAPACITY + index : index;
    ObjectInstance plant;
    if (coarse) plant=coarsePlants[index];else plant=finePlants[index];
    uint species=(plant.seed>>3)&3u;
    if (species>2 || plant.size<=0) return;
    uint model=FoliageModel(plant);
#ifdef FOLIAGE_SCATTER
    if (CanopyHandoffEnabled()) plant.burial=PackCrownBurial(plant.burial,CrownAdmissionByte(plant.albedo.x));
#endif
    const bool budgetedModels = SeasonalCrownsEnabled() || ((uint)detailAnchor.w & BIOME_DIVERSITY_FLAG) != 0u;
    const uint referenceTag = budgetedModels && GeneratedVegetationBank()
        ? (uint)round(frac(plant.albedo.x) * 128.0) : 0u;
    const uint reference = referenceTag == 0u ? model : referenceTag - 1u;
    uint levelMap = 0;
    [branch] if (referenceTag != 0u) {
        levelMap = modelLevels[FOLIAGE_MAX_MODELS + reference * FOLIAGE_MAX_MODELS + model];
        // An unaffordable master at every mesh level retains its original model at every distance.
        if ((levelMap & 7u) == FOLIAGE_MESH_LODS) {
            model = reference;
            plant.albedo.x = float(model + 1u);
        }
    }
    // A transported plant keeps the source's exact two screen extents. Only the placement
    // stream uses this temporary orientation representation. Both draw queues get a unit frame.
    const bool transported = plant.axisX.x >= 2.0;
    precise float sourcePixels = transported ? plant.axisX.y : PlanetFoliagePixels(plant,species);
    precise float threshold = PlanetFoliageThreshold(plant);
    const float sourceGeometry = transported ? plant.axisX.z : 0.0;
    if (transported) {
        const float turn = 6.2831853 * float(asuint(plant.axisX.x) & 0x00ffffffu) / 16777216.0;
        const float3 up = normalize(plant.pos + float3(camPlane.xy,faceParams.y+faceParams.z));
        const float3 side = normalize(cross(up,abs(up.z)<0.9 ? float3(0,0,1) : float3(1,0,0)));
        plant.axisX = cos(turn)*side + sin(turn)*cross(up,side);
    }
    float share=FoliageFadeEnabled()?smoothstep(0.8*threshold,1.25*threshold,sourcePixels):(sourcePixels>=threshold?1:0);
    uint a=0, b=0;
    float blend=0.0;
    if (share > 0.0) {
        const float geometryPixels=transported ? sourceGeometry : PlanetFoliageGeometryPixels(plant,species);
        PlanetFoliageMeshLevelsAtPixels(geometryPixels,threshold,max(modelLevels[reference]&0xffffu,1u),a,b,blend);
        [branch] if (model != reference) {
            // Each side of the existing fade fits the corresponding annual crown level.
            // Coincident levels draw once. At the end of the chain reuse the ordinary
            // complementary mesh/impostor coverage of the selected crown.
            a = (levelMap >> (3u * a)) & 7u;
            b = (levelMap >> (3u * b)) & 7u;
            if (a == FOLIAGE_MESH_LODS) share = 0.0;
            else if (b == FOLIAGE_MESH_LODS) {
                share *= 1.0 - blend;
                b = a;
            }
            if (a == b) blend = 0.0;
        }
    }
    // The scattered fraction carries the final mesh/proxy and wind coverages.
    uint meshCoverage=(uint)round(share*255.0);
    uint windCoverage=(uint)round(smoothstep(160.0,320.0,PlanetFoliagePixels(plant,species))*255.0);
    const uint shadowFlags = model != reference ? CROWN_SHADOW_COVERAGE_BIT : 0u;
    plant.albedo.x=floor(plant.albedo.x)+float(meshCoverage|(windCoverage<<8u)|shadowFlags)/131072.0;
#ifdef FOLIAGE_SCATTER
    // Root climate belongs to the final draw model. Classification counts and annual placement stay independent of the date.
    const uint phenology=modelLevels[model];
    const uint leafHabit=(phenology & ~GROUND_FLOWER_LEVEL_BIT)>>16u;
    const bool flower=(phenology&GROUND_FLOWER_LEVEL_BIT)!=0u && planetSeason.w>0.0;
    const bool woody=planetSeason.z>0.0 && leafHabit!=0u && (species==BROADLEAF || (species==SHRUB && !GroundPlant(plant)));
    if (flower || woody) {
        const float3 localUp=normalize(plant.pos+float3(camPlane.xy,faceParams.y+faceParams.z));
        const float3 planetUp=PlanetDirection(localUp);
        const float4 climate=ClimateAt(linearClamp,planetUp,0.0);
        const float annualC=climate.y-0.005*max(plant.elevation,0.0);
        if (flower) {
            const float bloom=FloweringShare(annualC,climate.z,planetUp.y,planetSeason.x,planetSeason.w-2.0);
            // A stable independent cohort rank opens progressively more colonies as conditions improve.
            uint rank=plant.seed^0xb3a9c5e1u; rank^=rank>>16; rank*=0x7feb352du; rank^=rank>>15;
            if (((rank&0xffffu)+0.5)/65536.0>=bloom) plant.axisY.y+=0.5;
        } else {
            const float2 dormancy=TreeDormancy(annualC,climate.z,climate.x,climate.w,planetUp.y);
            plant.axisY.z=PackTreeSeason(plant.axisY.z,TreeSeasonResponse(leafHabit,dormancy));
        }
    }
    const float distance=length(plant.pos);
    if (forestChart.y!=0 && plant.axisY.x>0.0 && distance>85.0 && distance<1350.0) {
        const float3 up=normalize(plant.pos+float3(camPlane.xy,faceParams.y+faceParams.z));
        const float mu=dot(up,lightDir.xyz);
        if (mu>0.015 && mu<0.78) {
            const float height=plant.size*PlanetFoliageOwn(plant).y*PlantHeightFactor(plant,species);
            const float lower=ForestEdgeVisibility(distance,plant.elevation+0.2*height,up,lightDir.xyz,mu);
            const float upper=ForestEdgeVisibility(distance,plant.elevation+0.8*height,up,lightDir.xyz,mu);
            plant.axisY.x=PackFoliageSun(plant.axisY.x,float2(lower,upper));
        }
    }
#endif
    if (share>0) {
#ifdef FOLIAGE_SCATTER
        // One object per source even when two neighbouring mesh levels draw it.
        outputPlants[(species*2)*QUEUE_CAPACITY+id]=plant;
        const float3 windUp=normalize(plant.pos+float3(camPlane.xy,faceParams.y+faceParams.z));
        const WindField wf=EvaluateWindField(plant.pos,windUp,foliageWind.w);
        FoliageMeshWind mw;
        mw.dirForce=float4(wf.dir,wf.force);
        mw.crossFreq=float4(wf.crossDir,wf.freq);
        mw.waves=float4(wf.gust,wf.ripple,wf.curl,0.0);
        meshWind[id]=mw;
#else
        uint ignored;arguments.InterlockedAdd(FOLIAGE_UNIQUE_COUNTS+model*4,1,ignored);
#endif
        uint coverage=(uint)round(blend*511.0);
        if (a==b || blend<1) Place(plant,species,model,a,id|(coverage<<19u));
        if (a!=b && blend>0) Place(plant,species,model,b,id|(coverage<<19u)|(1u<<28u));
    }
    if (share<1) Place(plant,species,model,FOLIAGE_MESH_LODS,id);
    else if (camForward.w>0.0) {
        // Hybrid relays already have their normal proxy. Only a fully meshed
        // plant needs a copy, and exactly one source record is read per plant.
        uint slot;
        arguments.InterlockedAdd(FOLIAGE_REFLECTION_CURSORS+model*4u,1u,slot);
#ifdef FOLIAGE_SCATTER
        uint cmd=FOLIAGE_REFLECTION_ARGS+model*FOLIAGE_REFLECTION_STRIDE;
        uint normalCount=arguments.Load(cmd+4u), total=arguments.Load(cmd+16u);
        if (slot<total-normalCount) {
            uint first=arguments.Load(cmd+8u);
            outputPlants[(species*2u+1u)*QUEUE_CAPACITY+first+slot]=plant;
        }
#endif
    }
}
