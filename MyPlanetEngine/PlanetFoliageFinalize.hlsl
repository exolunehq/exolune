#include "Planet.hlsli"
#include "PlanetFoliageReflection.hlsli"
RWByteAddressBuffer arguments:register(u1);
cbuffer ClassifySettings:register(b1) { uint queueBaseLow,queueBaseHigh,orderBaseLow,orderBaseHigh; };
static const uint STRIDE=28,CAPACITY=524288,ORDER_CAPACITY=2*CAPACITY;
[numthreads(1,1,1)]
void CSMain(uint id:SV_DispatchThreadID) {
    uint groups = 0;
    for (uint species=0;species<3;++species) {
        uint meshTotal=0,proxyTotal=0,uniqueTotal=0;
        for (uint model=0;model<FOLIAGE_MAX_MODELS;++model) {
            if (FoliageModelSpecies(model)!=species) continue;
            uniqueTotal+=arguments.Load(FOLIAGE_UNIQUE_COUNTS+model*4);
            for (uint level=0;level<FOLIAGE_REPRESENTATIONS;++level) {
                bool proxy=level==FOLIAGE_MESH_LODS;
                uint command=model*FOLIAGE_REPRESENTATIONS+level;
                uint n=arguments.Load(FOLIAGE_MODEL_COUNTS+command*4),limit=proxy?CAPACITY:ORDER_CAPACITY;
                uint start=min(proxy?proxyTotal:meshTotal,limit),accepted=min(n,limit-start);
                uint offset=proxy?((species*2+1)*CAPACITY+min(start,CAPACITY-1))*64:(species*ORDER_CAPACITY+min(start,ORDER_CAPACITY-1))*4;
                uint base=proxy?queueBaseLow:orderBaseLow,address=base+offset;
                arguments.Store(command*STRIDE,address);
                arguments.Store(command*STRIDE+4,(proxy?queueBaseHigh:orderBaseHigh)+(address<base?1u:0u));
                arguments.Store(command*STRIDE+12,accepted);arguments.Store(command*STRIDE+24,start);
                if (proxy) proxyTotal+=n;else meshTotal+=n;
            }
        }
        arguments.Store(FOLIAGE_AGGREGATE_COUNTS+(species*2)*4,min(uniqueTotal,CAPACITY));
        arguments.Store(FOLIAGE_AGGREGATE_COUNTS+(species*2+1)*4,min(proxyTotal,CAPACITY));
        groups += (min(proxyTotal,CAPACITY)+63u)/64u;
        if (species<2) arguments.Store(FOLIAGE_HIZ_GROUP_ENDS+species*4u,groups);
        arguments.Store(FOLIAGE_OVERFLOW+(species*2)*4,meshTotal>ORDER_CAPACITY?meshTotal-ORDER_CAPACITY:0);
        arguments.Store(FOLIAGE_OVERFLOW+(species*2+1)*4,proxyTotal>CAPACITY?proxyTotal-CAPACITY:0);
        if (camForward.w>0.0) {
            // Keep the contiguous prefix visible to the main HiZ and its counters.
            uint tail=min(proxyTotal,CAPACITY);
            for (uint model=0;model<FOLIAGE_MAX_MODELS;++model) {
                if (FoliageModelSpecies(model)!=species) continue;
                uint primary=(model*FOLIAGE_REPRESENTATIONS+FOLIAGE_MESH_LODS)*STRIDE;
                uint normalCount=arguments.Load(primary+12u);
                uint cursor=FOLIAGE_REFLECTION_CURSORS+model*4u;
                uint appended=min(arguments.Load(cursor),CAPACITY-tail);
                uint cmd=FOLIAGE_REFLECTION_ARGS+model*FOLIAGE_REFLECTION_STRIDE;
                arguments.Store3(cmd,uint3(arguments.Load(primary+24u),normalCount,tail));
                arguments.Store2(cmd+12u,uint2(6u,normalCount+appended));
                arguments.Store(cursor,0u);
                tail+=appended;
            }
        }
    }
    arguments.Store3(FOLIAGE_HIZ_DISPATCH,uint3(groups,1,1));
}
