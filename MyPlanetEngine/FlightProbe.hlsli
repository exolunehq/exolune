// Layout shared with FlightContact::Probe, followed by the city earthworks.
#ifndef FLIGHT_PROBE_HLSLI
#define FLIGHT_PROBE_HLSLI
cbuffer FlightPoints : register(b0) {
    double4 probeUp,probeAcross,probeAlong,probeGrid,probeShape;
    float4 movement;
    uint4 probeCount;
    double4 padDirections[3];
    double4 aheadDirections[12];
    double4 cityUp; float4 cityEast,cityNorth,cityGradeGrid;
    float4 cityPads[1800]; uint4 cityGradeCells[256]; uint4 cityGradeIndex[768];
}
#endif
