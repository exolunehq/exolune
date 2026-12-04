#ifndef DRYLAND_CROWNS_HLSLI
#define DRYLAND_CROWNS_HLSLI

static const unsigned int BIOME_CROWN_FLAG = 1u << 20;
#ifndef __cplusplus
static const uint CROWN_SHADOW_COVERAGE_BIT = 1u << 16;
bool SeasonalCrownsEnabled() { return ((uint)(taa.z + 0.5) & BIOME_CROWN_FLAG) != 0u; }

// The source buffer keeps the seasonal role and its annual triangle allowance.
// Classification consumes this fraction before storing ordinary mesh/wind coverage there.
float StoreCrownModel(uint model, uint annualModel)
{
    return float(model + 1u) + (model == annualModel ? 0.0 : float(annualModel + 1u) / 128.0);
}
#endif
#endif
