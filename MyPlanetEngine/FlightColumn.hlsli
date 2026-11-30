// Per-triangle contributions to an air column. The interval is the intersection
// of a radial line with the triangle inflated by the body's contact radius.
// Inputs use the local metre frame of FlightSweep, with a unit radial axis.
#ifndef FLIGHT_COLUMN_HLSLI
#define FLIGHT_COLUMN_HLSLI
#include "FlightSweep.hlsli"

struct FlightColumnBand {
    float lower, upper;
    float crossing, orientation;
};

// Half-open projected edges assign a ray on a diagonal or vertex to exactly
// one triangle of a sheet. The dot of cross(a,b) with up gives its signed edge.
bool FlightColumnSide(float3 a, float3 b, float3 up, float3 across, float3 along) {
    const float area=dot(cross(a,b),up);
    if (area!=0.0f) return area>0.0f;
    const float3 edge=b-a;
    const float dy=dot(edge,along);
    return dy>0.0f || (dy==0.0f && dot(edge,across)<0.0f);
}

FlightColumnBand FlightColumnTriangle(float3 a, float3 b, float3 c, float3 up,
                                      float bottom, float top, float radius) {
    FlightColumnBand band;
    band.lower=1.0f; band.upper=0.0f; band.crossing=0.0f; band.orientation=0.0f;
    const float3 face=cross(b-a,c-a);
    const float facing=dot(face,up);
    if (abs(facing)>1e-10f) {
        const float height=dot(face,a)/facing;
        const float3 across=cross(abs(up.z)>.9f ? float3(1,0,0) : float3(0,0,1),up);
        const float3 along=cross(up,across);
        const float3 q=facing>0 ? b : c, r=facing>0 ? c : b;
        if (FlightColumnSide(a,q,up,across,along) && FlightColumnSide(q,r,up,across,along)
            && FlightColumnSide(r,a,up,across,along)) {
            band.crossing=height;
            band.orientation=facing>0 ? 1.0f : -1.0f;
        }
    }
    // A triangle dilated by a sphere is convex. Opposed sweeps from outside
    // its envelope give both ends, including oblique faces, edges and corners.
    const float3 lo=up*bottom, hi=up*top, motion=hi-lo;
    const FlightHit enter=FlightTriangle(a-lo,b-lo,c-lo,motion,radius);
    if (enter.fraction>1.0f) return band;
    const FlightHit leave=FlightTriangle(a-hi,b-hi,c-hi,-motion,radius);
    if (leave.fraction>1.0f) return band;
    band.lower=bottom+(top-bottom)*enter.fraction;
    band.upper=top-(top-bottom)*leave.fraction;
    return band;
}

// Bounds of the connected air interval around a single certified radial
// centre. All fields combine associatively across GPU lanes and triangles.
struct FlightAirProbe { float floor, ceiling, exterior; int winding; uint overlap; };

FlightAirProbe FlightAirEmpty() {
    FlightAirProbe p;
    p.floor=-1e20f; p.ceiling=1e20f; p.exterior=-1e20f; p.winding=0; p.overlap=0;
    return p;
}

FlightAirProbe FlightAirBand(FlightColumnBand b, float anchor) {
    FlightAirProbe p=FlightAirEmpty();
    if (b.crossing>anchor) p.winding=(int)b.orientation;
    if (b.lower<=b.upper) {
        p.exterior=b.upper;
        if (b.upper<=anchor) p.floor=b.upper;
        else if (b.lower>=anchor) p.ceiling=b.lower;
        else p.overlap=1u;
    }
    return p;
}

FlightAirProbe FlightAirMerge(FlightAirProbe a, FlightAirProbe b) {
    a.floor=max(a.floor,b.floor); a.ceiling=min(a.ceiling,b.ceiling);
    a.exterior=max(a.exterior,b.exterior); a.winding+=b.winding; a.overlap|=b.overlap;
    return a;
}

bool FlightAirAccessible(FlightAirProbe p) { return p.winding==0 && p.overlap==0u; }
#endif
