#ifndef PLANET_FOLIAGE_VISIBILITY_HLSLI
#define PLANET_FOLIAGE_VISIBILITY_HLSLI
#include "FoliageCatalog.hlsli"
// The header maps each indirect draw to its first proxy. The remaining
// words contain one conservative reversed depth per normal queue slot.
// Zero means occluded. One is the safe fallback at the near plane.
static const uint PROXY_QUEUE_CAPACITY = 524288u;
uint ProxyDepthAddress(uint family, uint slot) {
    return (FOLIAGE_MAX_MODELS + family * PROXY_QUEUE_CAPACITY + slot) * 4u;
}
#endif
