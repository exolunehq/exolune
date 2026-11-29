// The second shuttle's exhaust trail (Trail.h): one ribbon facing the eye, through the parcels its engines left.
static const uint TRAIL_POINTS = 96;
cbuffer TrailFrame : register(b0)
{
    float4x4 viewProj;
    float4   sun;                  // xyz to the Sun, face-local; w: its height above the horizon (sine)
    float4   up;                   // xyz the vertical, face-local; w: the number of points
    float4   point4[TRAIL_POINTS]; // xyz face-local from the camera (m), w half-width (m); the youngest first
    float4   state[TRAIL_POINTS];  // x optical depth on the axis, y emission time (s)
};

struct TrailPoint
{
    float4 position : SV_POSITION;
    float3 pos      : POSITION0;
    float3 side     : NORMAL0;   // across the ribbon, unit
    float4 uv       : TEXCOORD0; // x across, in half-widths, -2 to 2; y emission time (s); z optical depth; w half-width (m)
};
