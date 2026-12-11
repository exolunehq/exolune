// The clouds' temporal pass, PSCloudResolve (CloudsTemporal.hlsli), lean version without CloudTracePixel.
// Rare fallback pixels are compacted into cloudFallbackList and resolved via POINTLIST ExecuteIndirect.
#define CLOUD_RESOLVE_DEFER_FALLBACK
#include "AtmospherePass.hlsl"
