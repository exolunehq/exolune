// EmBallistics.cpp - Hybrid CPU + 1-frame async GPU EM kinetic slug ballistics.
#include "EmBallistics.h"
#include "City.h"
#include "WalkController.h"
#include "V9Cabin.h"
#include "AirlessTerrain.h"
#include "GpuHelpers.h"
#include <algorithm>
#include <cmath>
#include <cstring>

using namespace DirectX;

namespace {
    constexpr double kPi = 3.14159265358979323846;

    struct CityBasis { Vec3d up, east, north; };
    CityBasis MakeCityBasis(const City& city) {
        const double lat = city.Latitude() * kPi / 180.0;
        const double lon = city.Longitude() * kPi / 180.0;
        return {
            { std::cos(lat) * std::cos(lon), std::sin(lat), std::cos(lat) * std::sin(lon) },
            { -std::sin(lon), 0.0, std::cos(lon) },
            { -std::sin(lat) * std::cos(lon), std::cos(lat), -std::sin(lat) * std::sin(lon) }
        };
    }

    XMFLOAT3 WorldToCityUnbent(const Vec3d& world, const Vec3d& bodyCentre, const CityBasis& k, double radius) {
        const Vec3d rel = world - bodyCentre;
        const Vec3d origin = k.up * radius;
        const Vec3d d = rel - origin;
        const double x = Dot(d, k.east);
        const double y = Dot(d, k.north);
        const double bend = (x * x + y * y) / (2.0 * radius);
        const double z = Dot(d, k.up) + bend;
        return { float(x), float(y), float(z) };
    }

    Vec3d CityUnbentToWorld(const XMFLOAT3& p, const Vec3d& bodyCentre, const CityBasis& k, double radius) {
        const double bend = (double(p.x) * p.x + double(p.y) * p.y) / (2.0 * radius);
        return bodyCentre + k.up * (radius + double(p.z) - bend) + k.east * double(p.x) + k.north * double(p.y);
    }

    bool RaySphere(const Vec3d& o, const Vec3d& d, const Vec3d& c, double r, double maxT, double& outT, Vec3d& outN) {
        const Vec3d m = o - c;
        const double b = Dot(m, d);
        const double cv = Dot(m, m) - r * r;
        if (cv > 0.0 && b > 0.0) return false;
        const double disc = b * b - cv;
        if (disc < 0.0) return false;
        const double s = std::sqrt(disc);
        double t = -b - s;
        if (t <= 1e-4) t = -b + s;
        if (t <= 1e-4 || t >= maxT) return false;
        outT = t;
        outN = Normalize(o + d * t - c);
        if (Dot(outN, d) > 0.0) outN = outN * -1.0;
        return true;
    }

    bool RayBox(const Vec3d& o, const Vec3d& d, const Vec3d& lo, const Vec3d& hi, double maxT, double& outT, Vec3d& outN) {
        double t0 = 0.0, t1 = maxT;
        int hitAxis = -1;
        double hitSign = 1.0;
        const double oa[3] = { o.x, o.y, o.z };
        const double da[3] = { d.x, d.y, d.z };
        const double la[3] = { lo.x, lo.y, lo.z };
        const double ha[3] = { hi.x, hi.y, hi.z };
        for (int a = 0; a < 3; ++a) {
            if (std::abs(da[a]) < 1e-12) {
                if (oa[a] < la[a] || oa[a] > ha[a]) return false;
                continue;
            }
            const double inv = 1.0 / da[a];
            double tNear = (la[a] - oa[a]) * inv;
            double tFar = (ha[a] - oa[a]) * inv;
            double sgn = -1.0;
            if (tNear > tFar) { std::swap(tNear, tFar); sgn = 1.0; }
            if (tNear > t0) { t0 = tNear; hitAxis = a; hitSign = sgn; }
            t1 = std::min(t1, tFar);
            if (t0 > t1) return false;
        }
        if (t0 <= 1e-4 || t0 >= maxT || hitAxis < 0) return false;
        outT = t0;
        outN = { hitAxis == 0 ? hitSign : 0.0, hitAxis == 1 ? hitSign : 0.0, hitAxis == 2 ? hitSign : 0.0 };
        return true;
    }

    // Raycast against the V9 transport shuttle in ship-local VSX coordinates (+X left, +Y aft, +Z up).
    bool RayTestV9Ship(const Vec3d& oLocal, const Vec3d& dLocal, bool stairsOpen, double doorOpen,
                       double maxT, double& outT, Vec3d& outN) {
        // Broad bounding box covering fuselage + wings + landing gear.
        double bT = 0; Vec3d bN;
        const Vec3d broadLo = { -7.6, -6.8, -2.8 }, broadHi = { 7.6, 6.2, 1.4 };
        const bool startsInsideBroad =
            oLocal.x >= broadLo.x && oLocal.x <= broadHi.x &&
            oLocal.y >= broadLo.y && oLocal.y <= broadHi.y &&
            oLocal.z >= broadLo.z && oLocal.z <= broadHi.z;
        if (!startsInsideBroad && !RayBox(oLocal, dLocal, broadLo, broadHi, maxT, bT, bN))
            return false;

        double bestT = maxT;
        Vec3d bestN = { 0, 0, 1 };
        bool hit = false;

        // 1. Wing & tail planes (symmetric outboard airfoils).
        for (double side : { -1.0, 1.0 }) {
            double wt = 0; Vec3d wn;
            const Vec3d wLo = { side < 0 ? -7.3 : 2.1, -0.8, -0.95 };
            const Vec3d wHi = { side < 0 ? -2.1 : 7.3,  4.4,  0.15 };
            if (RayBox(oLocal, dLocal, wLo, wHi, bestT, wt, wn)) {
                bestT = wt; bestN = wn; hit = true;
            }
        }

        // 2. Stepped fine raymarch through the exact V9Cabin exterior silhouette, cabin floor/roof, and sliding door.
        double tEnter = startsInsideBroad ? 0.0 : std::max(0.0, bT - 0.05);
        double tExit = std::min(bestT, tEnter + 18.0);
        auto isSolid = [&](const Vec3d& p) -> bool {
            const double u = std::abs(p.x);
            if (u > 2.55 || p.y < -6.55 || p.y > 5.85 || p.z < V9Cabin::Ground - 0.12 || p.z > 0.98)
                return false;
            const auto c = V9Cabin::Sample(p.x, p.y, V9Cabin::Ground, stairsOpen, doorOpen);
            if (c.support && p.z >= c.floor && p.z <= c.ceiling) {
                // Inside walkable cabin/stair throat: solid only if blocked by wall/door/seat.
                return c.blocked;
            }
            // Outside the walkable throat but within fuselage envelope: check V9 hull cross-section.
            const auto& hull = V9Cabin::Detail::hull;
            for (unsigned i = 1; i < sizeof(hull) / sizeof(*hull); ++i) {
                if (p.y >= hull[i - 1].y && p.y <= hull[i].y && hull[i].y > hull[i - 1].y) {
                    const double f = (p.y - hull[i - 1].y) / (hull[i].y - hull[i - 1].y);
                    const double w = hull[i - 1].span + f * (hull[i].span - hull[i - 1].span);
                    const double topZ = V9Cabin::Detail::Roof(p.y) + 0.14;
                    const double botZ = (u < w * 0.72) ? V9Cabin::Deck - 0.35 : -0.95;
                    if (u <= w && p.z >= botZ && p.z <= topZ) return true;
                    break;
                }
            }
            return false;
        };

        const double step = 0.06;
        const int steps = std::min(320, std::max(1, int(std::ceil((tExit - tEnter) / step))));
        const double dt = (tExit - tEnter) / steps;
        bool prevSolid = isSolid(oLocal + dLocal * tEnter);
        for (int k = 1; k <= steps; ++k) {
            const double t = tEnter + k * dt;
            if (t >= bestT) break;
            const bool curSolid = isSolid(oLocal + dLocal * t);
            if (!prevSolid && curSolid) {
                double lo = t - dt, hi = t;
                for (int it = 0; it < 6; ++it) {
                    const double mid = 0.5 * (lo + hi);
                    if (isSolid(oLocal + dLocal * mid)) hi = mid; else lo = mid;
                }
                const Vec3d hp = oLocal + dLocal * hi;
                // Finite-difference normal over the solid field.
                const double e = 0.04;
                const double gx = (isSolid({ hp.x + e, hp.y, hp.z }) ? 1.0 : 0.0) - (isSolid({ hp.x - e, hp.y, hp.z }) ? 1.0 : 0.0);
                const double gy = (isSolid({ hp.x, hp.y + e, hp.z }) ? 1.0 : 0.0) - (isSolid({ hp.x, hp.y - e, hp.z }) ? 1.0 : 0.0);
                const double gz = (isSolid({ hp.x, hp.y, hp.z + e }) ? 1.0 : 0.0) - (isSolid({ hp.x, hp.y, hp.z - e }) ? 1.0 : 0.0);
                Vec3d n = { -gx, -gy, -gz };
                if (Length(n) < 1e-4) n = dLocal * -1.0;
                else n = Normalize(n);
                if (Dot(n, dLocal) > 0.0) n = n * -1.0;
                bestT = hi;
                bestN = n;
                hit = true;
                break;
            }
            prevSolid = curSolid;
        }
        if (!hit) return false;
        outT = bestT;
        outN = bestN;
        return true;
    }
}

void EmBallistics::Initialize(ID3D12Device* device) {
    if (mGpuReady || !device) return;
    const CD3DX12_DESCRIPTOR_RANGE tectonicRanges[2] = {
        CD3DX12_DESCRIPTOR_RANGE(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 6, 18),
        CD3DX12_DESCRIPTOR_RANGE(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 2, 60)
    };
    const CD3DX12_DESCRIPTOR_RANGE depthRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 53);
    CD3DX12_ROOT_PARAMETER params[5];
    params[0].InitAsConstantBufferView(0); // FrameConstants b0
    params[1].InitAsConstantBufferView(1); // EmRayBatch b1
    params[2].InitAsUnorderedAccessView(0); // rayResults u0
    params[3].InitAsDescriptorTable(2, tectonicRanges);
    params[4].InitAsDescriptorTable(1, &depthRange);
    const CD3DX12_STATIC_SAMPLER_DESC samplers[] = {
        CD3DX12_STATIC_SAMPLER_DESC(0, D3D12_FILTER_MIN_MAG_MIP_LINEAR,
            D3D12_TEXTURE_ADDRESS_MODE_CLAMP, D3D12_TEXTURE_ADDRESS_MODE_CLAMP, D3D12_TEXTURE_ADDRESS_MODE_CLAMP),
        CD3DX12_STATIC_SAMPLER_DESC(1, D3D12_FILTER_ANISOTROPIC),
        CD3DX12_STATIC_SAMPLER_DESC(2, D3D12_FILTER_MIN_MAG_MIP_LINEAR),
        CD3DX12_STATIC_SAMPLER_DESC(3, D3D12_FILTER_MIN_MAG_MIP_LINEAR,
            D3D12_TEXTURE_ADDRESS_MODE_WRAP, D3D12_TEXTURE_ADDRESS_MODE_CLAMP, D3D12_TEXTURE_ADDRESS_MODE_CLAMP),
        CD3DX12_STATIC_SAMPLER_DESC(4, D3D12_FILTER_MIN_MAG_MIP_LINEAR,
            D3D12_TEXTURE_ADDRESS_MODE_CLAMP, D3D12_TEXTURE_ADDRESS_MODE_CLAMP, D3D12_TEXTURE_ADDRESS_MODE_CLAMP)
    };
    mRayRoot = CreateRootSignature(device, CD3DX12_ROOT_SIGNATURE_DESC(_countof(params), params, _countof(samplers), samplers));
    const auto shader = LoadShader(L"EmBallisticRay.cso");
    D3D12_COMPUTE_PIPELINE_STATE_DESC desc = {};
    desc.pRootSignature = mRayRoot.Get();
    desc.CS = CD3DX12_SHADER_BYTECODE(shader.Get());
    Check(device->CreateComputePipelineState(&desc, IID_PPV_ARGS(&mRayPso)), "EM ballistic ray PSO failed.");
    const UINT reqBytes = (sizeof(GpuRayBatch) + 255u) & ~255u;
    const UINT resBytes = MaxGpuRaysPerFrame * sizeof(GpuRayResult);
    for (UINT s = 0; s < InFlightCount; ++s) {
        mRequestBuffers[s] = CreateBuffer(device, reqBytes, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
        mResultBuffers[s] = CreateBuffer(device, resBytes, D3D12_HEAP_TYPE_DEFAULT,
            D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
        mReadbackBuffers[s] = CreateBuffer(device, resBytes, D3D12_HEAP_TYPE_READBACK, D3D12_RESOURCE_STATE_COPY_DEST);
    }
    mGpuReady = true;
}

void EmBallistics::Reset() {
    for (auto& s : mSlugs) s = {};
    mQueuedRays.clear();
    for (UINT i = 0; i < InFlightCount; ++i) {
        mInFlightRays[i].clear();
        mSlotPending[i] = false;
    }
}

double EmBallistics::NextJitter() {
    uint64_t x = mRng;
    x ^= x >> 12; x ^= x << 25; x ^= x >> 27;
    mRng = x;
    return double((x * 0x2545F4914F6CDD1DULL) >> 11) * (1.0 / 9007199254740992.0) * 2.0 - 1.0;
}

Vec3d EmBallistics::EvalParabolic(const Vec3d& origin, const Vec3d& vel, const Vec3d& up0,
                                  double gravity, double dragCoeff, double dist) {
    const double speed = std::max(Length(vel), 1.0);
    const double t = dist / speed;
    const double tEff = t * std::max(0.25, 1.0 - 0.5 * dragCoeff * speed * t);
    return origin + vel * tEff - up0 * (0.5 * gravity * t * t);
}

EmBallistics::CpuHit EmBallistics::RayTestCpu(const FireContext& ctx, const Vec3d& origin, const Vec3d& dir,
                                              double maxDist, bool includeOcean) const {
    CpuHit best;
    best.distance = maxDist;
    const Vec3d unitDir = Normalize(dir);

    // 1. City (buildings, streets, walls, live doors, furniture solids).
    if (ctx.city && ctx.city->Ready()) {
        const CityBasis k = MakeCityBasis(*ctx.city);
        const Vec3d upHere = Normalize(origin - ctx.cityCentre);
        if (Dot(upHere, k.up) > 0.9985) {
            const double r = double(ctx.city->Radius());
            const XMFLOAT3 c0 = WorldToCityUnbent(origin, ctx.cityCentre, k, r);
            const XMFLOAT3 c1 = WorldToCityUnbent(origin + unitDir * std::min(maxDist, 250.0), ctx.cityCentre, k, r);
            const XMFLOAT3 cd = { c1.x - c0.x, c1.y - c0.y, c1.z - c0.z };
            City::RayHit cHit;
            if (ctx.city->Raycast(c0, cd, float(best.distance), cHit) && double(cHit.distance) < best.distance) {
                best.hit = true;
                best.distance = double(cHit.distance);
                best.pos = CityUnbentToWorld(cHit.point, ctx.cityCentre, k, r);
                best.normal = Normalize(k.east * double(cHit.normal.x) + k.north * double(cHit.normal.y) + k.up * double(cHit.normal.z));
                best.material = cHit.material;
            }
        }
    }

    // 2. Player ship (V9 shuttle exact hull/cabin/door or Fighter/Classic/Navigator envelope).
    if (ctx.shipValid && Length(origin - ctx.shipPos) < maxDist + ctx.shipEnvelopeRadius + 8.0) {
        const Vec3d left = Normalize(Cross(ctx.shipForward, ctx.shipUp));
        auto toShip = [&](const Vec3d& v) -> Vec3d {
            return { Dot(v, left), -Dot(v, ctx.shipForward), Dot(v, ctx.shipUp) };
        };
        auto fromShipDir = [&](const Vec3d& v) -> Vec3d {
            return Normalize(left * v.x - ctx.shipForward * v.y + ctx.shipUp * v.z);
        };
        const Vec3d oL = toShip(origin - ctx.shipPos);
        const Vec3d dL = Normalize(toShip(unitDir));
        double sT = 0; Vec3d sN;
        bool sHit = false;
        if (ctx.shipHasTransportRig) {
            sHit = RayTestV9Ship(oL, dL, ctx.shipStairsOpen, ctx.shipCabinDoorOpen, best.distance, sT, sN);
        } else {
            sHit = RaySphere(oL, dL, { 0, 0, 0 }, ctx.shipEnvelopeRadius * 0.72, best.distance, sT, sN);
        }
        if (sHit && sT < best.distance) {
            best.hit = true;
            best.distance = sT;
            best.pos = origin + unitDir * sT;
            best.normal = fromShipDir(sN);
            best.material = EmImpactMaterial::Metal;
        }
    }

    // 3. Parked twin shuttle.
    if (ctx.twinValid && Length(origin - ctx.twinPos) < maxDist + ctx.twinRadius + 4.0) {
        double tT = 0; Vec3d tN;
        if (RaySphere(origin, unitDir, ctx.twinPos, ctx.twinRadius * 0.65, best.distance, tT, tN)) {
            best.hit = true;
            best.distance = tT;
            best.pos = origin + unitDir * tT;
            best.normal = tN;
            best.material = EmImpactMaterial::Metal;
        }
    }

    // 4. Pressurized lunar domes.
    if (ctx.domes && ctx.domeCount > 0) {
        for (uint32_t i = 0; i < ctx.domeCount; ++i) {
            const auto& dm = ctx.domes[i];
            if (dm.radius <= 0.1 || dm.open > 0.85) continue;
            double dT = 0; Vec3d dN;
            if (RaySphere(origin, unitDir, dm.center, dm.radius, best.distance, dT, dN)) {
                best.hit = true;
                best.distance = dT;
                best.pos = origin + unitDir * dT;
                best.normal = dN;
                best.material = EmImpactMaterial::Glass;
            }
        }
    }

    // 5. Airless moon analytical terrain (exact CPU parabolic march + 8-step bisection, includes lunar City::Grade).
    if (ctx.activeMoon >= 0) {
        const auto surface = Airless::MoonSurface(unsigned(ctx.activeMoon));
        const Vec3d up0 = Normalize(origin - ctx.bodyCentre);
        const Vec3d v0 = unitDir * DefaultMuzzleSpeed;
        auto clearanceAt = [&](double dist) {
            const Vec3d p = EvalParabolic(origin, v0, up0, ctx.gravity, 0.0, dist) - ctx.bodyCentre;
            const double r = Length(p);
            const double h = surface.Height({ p.x, p.y, p.z });
            return r - surface.radius - h;
        };
        const int steps = 64;
        double prevS = 0.20, prevC = clearanceAt(prevS);
        for (int k = 1; k <= steps; ++k) {
            const double u = double(k) / steps;
            const double s = std::max(0.25, best.distance * u * u);
            if (s >= best.distance) break;
            const double c = clearanceAt(s);
            if (c <= 0.0 && prevC > 0.0) {
                double lo = prevS, hi = s;
                for (int it = 0; it < 8; ++it) {
                    const double mid = 0.5 * (lo + hi);
                    if (clearanceAt(mid) <= 0.0) hi = mid; else lo = mid;
                }
                const Vec3d hp = EvalParabolic(origin, v0, up0, ctx.gravity, 0.0, hi);
                const Vec3d rel = hp - ctx.bodyCentre;
                const auto n = surface.Normal({ rel.x, rel.y, rel.z });
                best.hit = true;
                best.distance = hi;
                best.pos = hp;
                best.normal = Normalize(Vec3d{ n.x, n.y, n.z });
                best.material = EmImpactMaterial::Regolith;
                break;
            }
            prevS = s; prevC = c;
        }
        return best;
    }

    // 6. Exolune local walking patch (0..2.2 m around feet for immediate close-ground shots).
    if (ctx.walkPatchValid && ctx.walkTerrain) {
        const double maxLocal = std::min(best.distance, 2.5);
        for (double s = 0.15; s <= maxLocal; s += 0.12) {
            const Vec3d p = origin + unitDir * s;
            const Vec3d rel = p - ctx.bodyCentre;
            const double r = Length(rel);
            const Vec3d up = rel * (1.0 / std::max(r, 1.0));
            const Vec3d patchDelta = up * ctx.bodyRadius - (ctx.walkPatchCentre - ctx.bodyCentre);
            const double px = Dot(patchDelta, ctx.walkPatchX);
            const double py = Dot(patchDelta, ctx.walkPatchY);
            double h = 0, sx = 0, sy = 0;
            if (!ctx.walkTerrain->Sample(px, py, h, sx, sy)) break;
            const double alt = r - ctx.bodyRadius;
            if (alt <= h) {
                const double lo = std::max(0.05, s - 0.12);
                const double tHit = 0.5 * (lo + s);
                best.hit = true;
                best.distance = tHit;
                best.pos = origin + unitDir * tHit;
                best.normal = Normalize(up - ctx.walkPatchX * sx - ctx.walkPatchY * sy);
                best.material = h <= 0.15 ? EmImpactMaterial::Water : EmImpactMaterial::Dirt;
                break;
            }
        }
    }

    // 7. Exolune ocean sphere (r = PlanetRadius). Overridden if GPU terrain ray finds closer dry land.
    if (includeOcean) {
        const Vec3d m = origin - ctx.bodyCentre;
        const double alt = Length(m) - ctx.bodyRadius;
        if (alt > 0.05) {
            double oT = 0; Vec3d oN;
            if (RaySphere(origin, unitDir, ctx.bodyCentre, ctx.bodyRadius, best.distance, oT, oN)) {
                best.hit = true;
                best.distance = oT;
                best.pos = origin + unitDir * oT;
                best.normal = Normalize(best.pos - ctx.bodyCentre);
                best.material = EmImpactMaterial::Water;
            }
        }
    }

    return best;
}

double EmBallistics::WallObstruction(const FireContext& ctx, double probeLength) const {
    if (probeLength <= 0.20) return 0.0;
    const CpuHit h = RayTestCpu(ctx, ctx.aimOriginWorld, ctx.aimDirWorld, probeLength, false);
    if (!h.hit) return 0.0;
    const double t = (probeLength - h.distance) / std::max(probeLength - 0.20, 0.05);
    return FlightDynamics::Clamp(t, 0.0, 1.0);
}

Vec3d EmBallistics::Fire(const FireContext& ctx, double muzzleSpeed) {
    // Converge muzzle line onto camera crosshair target (min 2.5 m, default 80 m) so iron sights hit dead-center.
    const CpuHit aimHit = RayTestCpu(ctx, ctx.aimOriginWorld, ctx.aimDirWorld, 160.0, true);
    const double convergeDist = aimHit.hit ? std::max(2.5, aimHit.distance) : 80.0;
    const Vec3d aimPoint = ctx.aimOriginWorld + Normalize(ctx.aimDirWorld) * convergeDist;
    Vec3d launchDir = aimPoint - ctx.muzzleWorld;
    launchDir = Length(launchDir) > 1e-4 ? Normalize(launchDir) : Normalize(ctx.aimDirWorld);

    const double speed = muzzleSpeed + NextJitter() * 11.0;
    const double drag = ctx.activeMoon >= 0 ? 0.0 : 0.00055 * FlightDynamics::Clamp(ctx.airDensity, 0.0, 1.0);
    const Vec3d up0 = Normalize(ctx.muzzleWorld - ctx.bodyCentre);

    const CpuHit cpuHit = RayTestCpu(ctx, ctx.muzzleWorld, launchDir, MaxRange, true);

    Slug& s = mSlugs[mWriteCursor];
    mWriteCursor = (mWriteCursor + 1u) % MaxSlugs;
    s = {};
    s.active = true;
    s.ricochet = false;
    s.airless = ctx.activeMoon >= 0 || ctx.airDensity < 0.02;
    s.shotId = mNextShotId++;
    s.origin = ctx.muzzleWorld;
    s.pos = ctx.muzzleWorld;
    s.prevPos = ctx.muzzleWorld;
    s.vel = launchDir * speed;
    s.launchVel = s.vel;
    s.bodyCentre = ctx.bodyCentre;
    s.up0 = up0;
    s.gravity = ctx.gravity;
    s.dragCoeff = drag;
    s.speed0 = speed;
    s.traveled = 0.0;
    s.age = 0.0f;
    s.maxLife = float(MaxRange / std::max(speed, 100.0)) + 0.08f;

    if (cpuHit.hit) {
        s.hasHit = true;
        s.hitDist = cpuHit.distance;
        s.hitPos = cpuHit.pos;
        s.hitNormal = cpuHit.normal;
        s.hitMat = cpuHit.material;
    }

    // On Exolune, enqueue 1-frame async GPU relief + water + SceneDepth raycast clamped to cpuHit.distance.
    if (ctx.activeMoon < 0 && mGpuReady && mQueuedRays.size() < MaxGpuRaysPerFrame) {
        PendingGpuRay req;
        req.shotId = s.shotId;
        req.origin = s.origin;
        req.vel = s.launchVel;
        req.camPos = ctx.aimOriginWorld;
        req.up0 = up0;
        req.maxDist = cpuHit.hit ? std::min(MaxRange, cpuHit.distance + 0.25) : MaxRange;
        req.gravity = ctx.gravity;
        req.dragCoeff = drag;
        mQueuedRays.push_back(req);
    }

    return launchDir;
}

void EmBallistics::QueueGpuRays(ID3D12GraphicsCommandList* cmd,
                                D3D12_GPU_VIRTUAL_ADDRESS frameCbv,
                                D3D12_GPU_DESCRIPTOR_HANDLE tectonicsSrv,
                                D3D12_GPU_DESCRIPTOR_HANDLE sceneDepthSrv,
                                UINT screenWidth, UINT screenHeight) {
    const UINT slot = mFrameSlot;
    mSlotPending[slot] = false;
    mInFlightRays[slot].clear();
    if (!mGpuReady || mQueuedRays.empty() || !cmd) return;

    const UINT count = UINT(std::min<size_t>(mQueuedRays.size(), MaxGpuRaysPerFrame));
    GpuRayBatch batch = {};
    batch.rayBatchInfo[0] = count;
    for (UINT i = 0; i < count; ++i) {
        const auto& r = mQueuedRays[i];
        auto& dst = batch.requests[i];
        dst.originWorld[0] = r.origin.x; dst.originWorld[1] = r.origin.y; dst.originWorld[2] = r.origin.z; dst.originWorld[3] = r.maxDist;
        dst.velWorld[0] = r.vel.x; dst.velWorld[1] = r.vel.y; dst.velWorld[2] = r.vel.z; dst.velWorld[3] = r.gravity;
        dst.camPosWorld[0] = r.camPos.x; dst.camPosWorld[1] = r.camPos.y; dst.camPosWorld[2] = r.camPos.z; dst.camPosWorld[3] = r.dragCoeff;
        dst.meta[0] = r.shotId;
        dst.meta[1] = (screenWidth > 4 && screenHeight > 4) ? 1u : 0u;
        dst.meta[2] = screenWidth;
        dst.meta[3] = screenHeight;
        mInFlightRays[slot].push_back(r);
    }
    mQueuedRays.erase(mQueuedRays.begin(), mQueuedRays.begin() + count);

    void* mapped = nullptr;
    CD3DX12_RANGE noRead(0, 0);
    Check(mRequestBuffers[slot]->Map(0, &noRead, &mapped), "EM ballistic ray upload map failed.");
    std::memcpy(mapped, &batch, sizeof(batch));
    mRequestBuffers[slot]->Unmap(0, nullptr);

    cmd->SetComputeRootSignature(mRayRoot.Get());
    cmd->SetPipelineState(mRayPso.Get());
    cmd->SetComputeRootConstantBufferView(0, frameCbv);
    cmd->SetComputeRootConstantBufferView(1, mRequestBuffers[slot]->GetGPUVirtualAddress());
    cmd->SetComputeRootUnorderedAccessView(2, mResultBuffers[slot]->GetGPUVirtualAddress());
    cmd->SetComputeRootDescriptorTable(3, tectonicsSrv);
    cmd->SetComputeRootDescriptorTable(4, sceneDepthSrv);
    cmd->Dispatch(count, 1, 1);

    auto toCopy = CD3DX12_RESOURCE_BARRIER::Transition(
        mResultBuffers[slot].Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_COPY_SOURCE);
    cmd->ResourceBarrier(1, &toCopy);
    cmd->CopyResource(mReadbackBuffers[slot].Get(), mResultBuffers[slot].Get());
    auto toUav = CD3DX12_RESOURCE_BARRIER::Transition(
        mResultBuffers[slot].Get(), D3D12_RESOURCE_STATE_COPY_SOURCE, D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
    cmd->ResourceBarrier(1, &toUav);
    mSlotPending[slot] = true;
}

void EmBallistics::ReadGpuRays(UINT completedSlot, std::vector<EmImpactEvent>& outImmediateImpacts) {
    completedSlot &= 1u;
    if (!mGpuReady || !mSlotPending[completedSlot]) return;
    mSlotPending[completedSlot] = false;

    const auto& reqs = mInFlightRays[completedSlot];
    if (reqs.empty()) return;

    const GpuRayResult* results = nullptr;
    CD3DX12_RANGE readRange(0, reqs.size() * sizeof(GpuRayResult));
    CD3DX12_RANGE noWrite(0, 0);
    Check(mReadbackBuffers[completedSlot]->Map(0, &readRange, reinterpret_cast<void**>(const_cast<GpuRayResult**>(&results))),
          "EM ballistic ray readback map failed.");

    for (size_t i = 0; i < reqs.size(); ++i) {
        const auto& res = results[i];
        const auto& req = reqs[i];
        if (!res.hit || !std::isfinite(res.hitDistance) || res.hitDistance <= 0.05f) continue;
        const EmImpactMaterial mat = res.material < uint32_t(EmImpactMaterial::Count)
            ? EmImpactMaterial(res.material) : EmImpactMaterial::Stone;
        Vec3d normal = { res.hitNormal[0], res.hitNormal[1], res.hitNormal[2] };
        normal = Length(normal) > 1e-4 ? Normalize(normal) : req.up0;
        const Vec3d hitPos = EvalParabolic(req.origin, req.vel, req.up0, req.gravity, req.dragCoeff, double(res.hitDistance));

        for (auto& s : mSlugs) {
            if (!s.active || s.shotId != res.shotId) continue;
            if (!s.hasHit || double(res.hitDistance) < s.hitDist) {
                s.hasHit = true;
                s.hitDist = double(res.hitDistance);
                s.hitPos = hitPos;
                s.hitNormal = normal;
                s.hitMat = mat;
                // If the fast slug already flew past a close terrain/boulder hit during the 16 ms GPU turnaround,
                // snap the impact right now and terminate cleanly!
                if (s.traveled >= s.hitDist) {
                    EmitImpact(s, outImmediateImpacts);
                    s.active = false;
                }
            }
            break;
        }
    }

    mReadbackBuffers[completedSlot]->Unmap(0, &noWrite);
    mInFlightRays[completedSlot].clear();
}

void EmBallistics::SpawnRicochet(const Slug& parent, const Vec3d& hitPos, const Vec3d& hitNormal) {
    const Vec3d inDir = Normalize(parent.vel);
    Vec3d refl = inDir - hitNormal * (2.0 * Dot(inDir, hitNormal));
    // Slight realistic deflection scatter (~3 deg)
    const Vec3d refAxis = std::abs(hitNormal.y) < 0.85 ? Vec3d{ 0, 1, 0 } : Vec3d{ 1, 0, 0 };
    const Vec3d t1 = Normalize(Cross(hitNormal, refAxis));
    const Vec3d t2 = Cross(hitNormal, t1);
    refl = Normalize(refl + t1 * (0.045 * NextJitter()) + t2 * (0.045 * NextJitter()) + hitNormal * 0.06);

    Slug& r = mSlugs[mWriteCursor];
    mWriteCursor = (mWriteCursor + 1u) % MaxSlugs;
    r = {};
    r.active = true;
    r.ricochet = true;
    r.airless = parent.airless;
    r.shotId = 0; // purely visual deflected spark-slug
    r.origin = hitPos + hitNormal * 0.03;
    r.pos = r.origin;
    r.prevPos = r.origin;
    r.speed0 = std::max(260.0, Length(parent.vel) * 0.52);
    r.vel = refl * r.speed0;
    r.launchVel = r.vel;
    r.bodyCentre = parent.bodyCentre;
    r.up0 = parent.up0;
    r.gravity = parent.gravity * 1.4;
    r.dragCoeff = parent.dragCoeff * 2.5;
    r.age = 0.0f;
    r.maxLife = 0.16f;
}

void EmBallistics::EmitImpact(const Slug& s, std::vector<EmImpactEvent>& outImpacts) {
    const Vec3d inDir = Length(s.vel) > 1e-4 ? Normalize(s.vel) : Normalize(s.launchVel);
    const double grazingCos = std::abs(Dot(inDir, s.hitNormal));
    const bool hardSurface = s.hitMat == EmImpactMaterial::Metal ||
                             s.hitMat == EmImpactMaterial::Stone ||
                             s.hitMat == EmImpactMaterial::Regolith;
    // Grazing angle < 17 deg (cos < 0.292) on hard surface deflects a ricochet spark-slug!
    const bool isRicochet = !s.ricochet && hardSurface && grazingCos < 0.295;

    EmImpactEvent ev;
    ev.posWorld = s.hitPos;
    ev.normalWorld = s.hitNormal;
    ev.incomingDir = inDir;
    ev.speed = Length(s.vel);
    ev.material = s.hitMat;
    ev.ricochet = isRicochet;
    ev.airless = s.airless;
    outImpacts.push_back(ev);

    if (isRicochet) {
        SpawnRicochet(s, s.hitPos, s.hitNormal);
    }
}

void EmBallistics::Update(double dt, std::vector<EmImpactEvent>& outImpacts) {
    dt = FlightDynamics::Clamp(dt, 0.0, 0.05);
    if (dt <= 1e-6) return;

    for (auto& s : mSlugs) {
        if (!s.active) continue;
        s.prevPos = s.pos;
        s.age += float(dt);

        const double spd = Length(s.vel);
        const Vec3d accel = s.up0 * (-s.gravity) - s.vel * (s.dragCoeff * spd);
        s.vel = s.vel + accel * dt;
        const Vec3d step = s.vel * dt;
        const double stepLen = Length(step);
        const double nextTraveled = s.traveled + stepLen;

        if (s.hasHit && nextTraveled >= s.hitDist) {
            s.pos = s.hitPos;
            EmitImpact(s, outImpacts);
            s.active = false;
            continue;
        }

        s.pos = s.pos + step;
        s.traveled = nextTraveled;

        if (s.age >= s.maxLife || s.traveled >= MaxRange) {
            s.active = false;
        }
    }
}

void EmBallistics::CollectTracers(std::vector<EmSlugTracer>& outTracers) const {
    outTracers.clear();
    for (const auto& s : mSlugs) {
        if (!s.active) continue;
        const double spd = std::max(Length(s.vel), 1.0);
        const Vec3d dir = s.vel * (1.0 / spd);
        // Fast traveling kinetic streak (~10-12 m shutter span, NEVER anchored back to muzzle once slug leaves!).
        const double shutterSec = s.ricochet ? 0.0085 : 0.0115;
        const double streakLen = std::min(s.traveled, spd * shutterSec);
        if (streakLen < 0.08) continue;
        EmSlugTracer tr;
        tr.headWorld = s.pos;
        tr.tailWorld = s.pos - dir * streakLen;
        tr.velWorld = s.vel;
        tr.age = s.age;
        tr.maxLife = s.maxLife;
        tr.ricochet = s.ricochet;
        outTracers.push_back(tr);
    }
}

uint32_t EmBallistics::ActiveSlugCount() const {
    uint32_t count = 0;
    for (const auto& s : mSlugs) if (s.active) ++count;
    return count;
}
