// A moving deck uses the same pedestrian contacts as the parked hull.
// Keep motion in VSX metres. Only convert to planetary space for the scene.
#pragma once
#include "PlayerBody.h"
#include "V9Cabin.h"

namespace V9Deck {
struct Frame {
    Vec3d origin, forward, up;
    Vec3d Local(Vec3d v) const {
        return {Dot(v,Cross(forward,up)), -Dot(v,forward), Dot(v,up)};
    }
    Vec3d Vector(Vec3d v) const {
        return Cross(forward,up)*v.x-forward*v.y+up*v.z;
    }
    Vec3d Point(Vec3d v) const { return origin+Vector(v); }
};

// Rotate planted feet, heading and the previous animation sample together.
// The two frame origins denote the same point on the moving support.
inline void Carry(PlayerMotion& body,const Frame& from,const Frame& to) {
    if (!body.valid || body.piloting) return;
    body.heading=to.Vector(from.Local(body.heading));
    body.travel=to.Vector(from.Local(body.travel));
    auto point=[&](Vec3d p){return to.Point(from.Local(p-from.origin));};
    body.previousFoot=point(body.previousFoot);
    for (auto& foot:body.feet) if (foot.fixed) foot.point=point(foot.point);
}

// The terrain stencil only spans four metres. Re-centre it each frame,
// retaining the walker's local velocity, gait and vertical motion.
inline void Bind(WalkTerrain& patch,Walker& walker,Vec3d foot,double open) {
    walker.x=walker.y=0;
    patch.fixture=[foot,open](double x,double y,double) {
        const auto c=V9Cabin::Sample(foot.x+x,foot.y+y,V9Cabin::Ground,false,open);
        WalkTerrain::Fixture hit;
        hit.blocked=c.blocked || !c.inside || !c.support;
        hit.support=c.support;
        hit.floor=c.floor;
        hit.ceiling=c.ceiling;
        hit.nx=c.normal.x; hit.ny=c.normal.y;
        hit.penetration=c.penetration;
        return hit;
    };
}

inline void Start(WalkTerrain& patch,Walker& walker,Vec3d foot) {
    patch={};
    patch.heights.fill(float(V9Cabin::Ground));
    walker={};
    walker.elevation=foot.z;
    walker.waterFloor=-1e10;
}
}
