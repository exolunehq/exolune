// DownwashSim.h - world-space Lagrangian simulation of ship thruster downwash and low-altitude
// aerodynamic wingtip wakes. Emits from each active ship nozzle's exact mouth & exhaust vector
// via conical ray-ground impingement, producing organic asymmetric lobes, true gradual buildup,
// curved trailing flight wakes, and lingering wind-drifted dissipation after throttle cut or climb.
#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <DirectXMath.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <vector>
#include "FlightDynamics.h"

struct DownwashParticleGpu {
    DirectX::XMFLOAT4 posAge;  // xyz: camera-relative face-space position (m), w: age/maxLife [0..1] (<0 = dead)
    DirectX::XMFLOAT4 velSize; // xyz: face-space velocity (m/s), w: billboard radius (m)
    DirectX::XMFLOAT4 style;   // x: role (0 billow puff, 1 sheared sheet, 2 grain/droplet), y: spin (rad), z: opacityGain, w: seed [0..1)
    DirectX::XMFLOAT4 extra;   // x: aspect (>=1), y: noiseScale, z: birthHeightAboveGround (m), w: impactStrength [0..1]
};
static_assert(sizeof(DownwashParticleGpu) == 64, "DownwashParticleGpu must match HLSL 64-byte layout.");

struct DownwashJet {
    Vec3d mouthWorld = {};   // exact nozzle mouth in planet-centered world space (m)
    Vec3d dirWorld = {};     // unit exhaust direction in world space (where gas travels)
    double radius = 0.25;    // physical nozzle exit radius (m)
    double power = 0.0;      // instantaneous normalized jet thrust [0..1]
    double speed = 24.0;     // characteristic wall-jet speed scale (m/s)
    double wingSide = 0.0;   // 0 = thruster nozzle, +1 = left wingtip vortex, -1 = right wingtip vortex
    double weight = 1.0;     // relative emission weight (main engines > trim/vernier ports)
};

class DownwashSim {
public:
    static constexpr uint32_t MaxParticles = 2048;
    static constexpr uint32_t MaxJets = 24;

    DownwashSim() : mParticles(MaxParticles) {}

    void Reset() {
        for (auto& p : mParticles) p.alive = false;
        mEmitAcc.fill(0.0);
        mWriteCursor = 0;
        mAliveCount = 0;
        mSimTime = 0.0;
        mAudioIntensity = 0.0f;
        mImpactCenter = {};
        mHasImpact = false;
        mPrewarmed = false;
        mPrewarmFloor = -1e9;
    }

    uint32_t AliveCount() const { return mAliveCount; }
    float AudioIntensity() const { return mAudioIntensity; }
    bool HasActiveImpact() const { return mHasImpact; }
    Vec3d ImpactCenter() const { return mImpactCenter; }
    bool NeedsPrewarm(double groundFloor) const { return !mPrewarmed || std::abs(groundFloor - mPrewarmFloor) > 1.0; }
    void MarkPrewarmed(double groundFloor) { mPrewarmed = true; mPrewarmFloor = groundFloor; }

    struct StepInput {
        const DownwashJet* jets = nullptr;
        uint32_t jetCount = 0;
        Vec3d shipPos = {};
        Vec3d shipForward = {};
        Vec3d shipVelocity = {};
        Vec3d camPos = {};
        Vec3d localWind = {};
        double planetRadius = 6371000.0;
        double groundElevation = 0.0;   // meters above sea level (<= 0 over ocean)
        bool overWater = false;
        bool overSnow = false;
        bool allowEmit = true;
    };

    void Step(double dt, const StepInput& in) {
        dt = FlightDynamics::Clamp(dt, 0.0, 0.05);
        if (dt <= 1e-6) return;
        mSimTime += dt;

        // 1. Evaluate exact conical ray-ground impingement for each active ship jet.
        const double groundRadius = in.planetRadius + std::max(in.groundElevation, 0.0);
        double totalQ = 0.0;
        Vec3d weightedImpact = {};
        const uint32_t jetCount = std::min(in.jetCount, MaxJets);
        bool spawnedAny = false;

        if (in.allowEmit && in.jets && jetCount > 0) {
            for (uint32_t j = 0; j < jetCount; ++j) {
                const DownwashJet& jet = in.jets[j];
                if (jet.power <= 0.015) {
                    mEmitAcc[j] = 0.0;
                    continue;
                }
                const double mouthR = Length(jet.mouthWorld);
                if (mouthR < 1000.0) continue;
                const Vec3d up = jet.mouthWorld * (1.0 / mouthR);
                const double hNozzle = std::max(mouthR - groundRadius, 0.25);

                Vec3d impactWorld = {};
                Vec3d dirHoriz = {};
                double qImpact = 0.0;
                double obliquity = 0.0;
                double footprintR = 1.0;
                const bool isWing = std::abs(jet.wingSide) > 0.5;

                if (!isWing) {
                    const double downDot = -Dot(jet.dirWorld, up);
                    const Vec3d hRaw = jet.dirWorld - up * Dot(jet.dirWorld, up);
                    const double hLen = Length(hRaw);
                    dirHoriz = hLen > 1e-4 ? hRaw * (1.0 / hLen) : AnyTangent(up);

                    if (downDot > 0.06) {
                        // Direct conical jet impingement along exact nozzle axis.
                        const double dHit = hNozzle / downDot;
                        const double sizeGain = FlightDynamics::Clamp(jet.radius / 0.28, 0.72, 1.85);
                        const double maxReach = (26.0 + 30.0 * std::sqrt(jet.power)) * sizeGain;
                        if (dHit < maxReach) {
                            const double distDecay = 1.0 / (1.0 + std::pow(dHit / 14.0, 1.35));
                            const double reachFade = FlightDynamics::Smooth(maxReach, maxReach * 0.22, dHit);
                            qImpact = jet.power * distDecay * reachFade;
                            const Vec3d rawHit = jet.mouthWorld + jet.dirWorld * dHit;
                            impactWorld = Normalize(rawHit) * (groundRadius + 0.14);
                            obliquity = FlightDynamics::Clamp(1.0 - downDot, 0.0, 0.90);
                            footprintR = std::max(jet.radius * 1.45, 0.45 + 0.17 * dHit);
                        }
                    } else if (downDot > -0.16 && hNozzle < 12.0) {
                        // Horizontal / shallow jet grazing the ground via ~11.5 deg jet cone expansion.
                        const double effDown = downDot + 0.205;
                        if (effDown > 0.025) {
                            const double dHit = hNozzle / effDown;
                            if (dHit < 36.0) {
                                qImpact = jet.power * FlightDynamics::Smooth(12.0, 1.4, hNozzle)
                                        * FlightDynamics::Smooth(36.0, 6.0, dHit) * 0.78;
                                const Vec3d rawHit = jet.mouthWorld + dirHoriz * dHit;
                                impactWorld = Normalize(rawHit) * (groundRadius + 0.14);
                                obliquity = 0.94;
                                footprintR = 0.75 + 0.18 * dHit;
                            }
                        }
                    }
                } else {
                    // Aerodynamic wingtip vortex trailing off the physical wingtips during fast low passes.
                    if (hNozzle < 22.0) {
                        const double shipSpeed = Length(in.shipVelocity);
                        const Vec3d travel = shipSpeed > 1.0 ? in.shipVelocity * (1.0 / shipSpeed) : in.shipForward;
                        const Vec3d backRaw = travel * -1.0 - up * Dot(travel * -1.0, up);
                        const double bLen = Length(backRaw);
                        dirHoriz = bLen > 1e-4 ? backRaw * (1.0 / bLen) : AnyTangent(up);
                        qImpact = jet.power * FlightDynamics::Smooth(22.0, 2.0, hNozzle);
                        const Vec3d rawHit = jet.mouthWorld + dirHoriz * (hNozzle * 0.02);
                        impactWorld = Normalize(rawHit) * (groundRadius + 0.18);
                        obliquity = 0.85;
                        footprintR = 0.70 + 0.10 * hNozzle;
                    }
                }

                if (qImpact <= 0.015) {
                    mEmitAcc[j] = 0.0;
                    continue;
                }

                totalQ += qImpact * jet.weight;
                weightedImpact = weightedImpact + impactWorld * (qImpact * jet.weight);

                // Irregular turbulent surge modulation so dust/spray bursts in organic gusts rather than a flat hose.
                const double jetPhase = double(j) * 1.937 + 0.41;
                const double surge = 0.62
                    + 0.24 * std::sin(mSimTime * 2.13 + jetPhase)
                    + 0.18 * std::sin(mSimTime * 3.87 - jetPhase * 1.3)
                    + 0.14 * std::sin(mSimTime * 6.41 + jetPhase * 0.7);
                const double speedDensity = isWing ? (1.0 + std::min(Length(in.shipVelocity), 80.0) / 18.0) : 1.0;
                const double baseRate = isWing ? 115.0 * speedDensity : 185.0;
                const double rate = baseRate * std::pow(qImpact, 0.78) * FlightDynamics::Clamp(jet.weight, 0.25, 1.5) * std::max(surge, 0.22);
                mEmitAcc[j] = std::min(mEmitAcc[j] + rate * dt, 36.0);

                while (mEmitAcc[j] >= 1.0) {
                    mEmitAcc[j] -= 1.0;
                    SpawnParticle(jet, j, impactWorld, Normalize(impactWorld), dirHoriz,
                                  qImpact, obliquity, footprintR, in.overWater, in.overSnow, in.localWind, in.shipVelocity);
                    spawnedAny = true;
                }
            }
        } else {
            mEmitAcc.fill(0.0);
        }

        // 2. Smooth physical downwash audio intensity directly from real ground-impact dynamic pressure.
        float rawAudio = 0.0f;
        if (totalQ > 0.01) {
            mImpactCenter = weightedImpact * (1.0 / totalQ);
            mHasImpact = true;
            const double listenerDist = Length(mImpactCenter - in.camPos);
            const double distAtten = 1.0 - FlightDynamics::Smooth(18.0, 145.0, listenerDist);
            rawAudio = float(FlightDynamics::Clamp(1.0 - std::exp(-totalQ * 1.15), 0.0, 1.0) * distAtten);
        } else {
            mHasImpact = false;
        }
        const float audioTau = rawAudio > mAudioIntensity ? 0.14f : 0.34f;
        mAudioIntensity += (rawAudio - mAudioIntensity) * (1.0f - std::exp(-float(dt) / audioTau));
        if (mAudioIntensity < 1e-4f && rawAudio == 0.0f) mAudioIntensity = 0.0f;

        // Fast idle exit: zero CPU scan when no particles exist and none were emitted!
        if (mAliveCount == 0 && !spawnedAny) return;

        // 3. Integrate all alive world-space particles independently of the ship's current pose/thrust.
        uint32_t alive = 0;
        for (auto& p : mParticles) {
            if (!p.alive) continue;
            p.age += float(dt);
            if (p.age >= p.maxLife) {
                p.alive = false;
                continue;
            }
            const float f = p.age / p.maxLife;
            const double r = Length(p.pos);
            if (r < 1000.0) {
                p.alive = false;
                continue;
            }
            const Vec3d up = p.pos * (1.0 / r);

            // Air drag pulls fast wall-jet velocity smoothly toward real ambient wind.
            const Vec3d relVel = p.vel - in.localWind;
            const double dragStep = 1.0 - std::exp(-double(p.drag) * dt);
            p.vel = p.vel - relVel * dragStep;

            // Coherent 3D spatial eddy turbulence (neighboring puffs curl together!).
            const Vec3d turb = SampleCurlTurbulence(p.pos - in.camPos, mSimTime, p.seed);
            p.vel = p.vel + turb * (double(p.turbAmp) * dt);

            if (p.role == 2) {
                // Ballistic sand grain / snow crystal / water droplet: real gravity.
                p.vel = p.vel - up * (double(p.gravity) * dt);
            } else if (p.role == 0) {
                // Billowing turbulent vortex puff: rolls upward as wall-jet slows, then settles gently.
                const double rollOn = FlightDynamics::Smooth(0.05, 0.24, f);
                const double rollOff = 1.0 - FlightDynamics::Smooth(0.42, 0.88, f);
                const double liftAcc = double(p.curlLift) * rollOn * rollOff - double(p.settle);
                p.vel = p.vel + up * (liftAcc * dt);
            } else {
                // Ground-hugging sheared wall-jet / radial sea-spray sheet: stays low, falls back quickly.
                p.vel = p.vel - up * (double(p.settle) * dt);
            }

            p.pos = p.pos + p.vel * dt;
            p.spin += p.spinRate * float(dt);

            // Soft spherical floor guard (exact undulating terrain conforming happens per-particle on GPU!).
            const double newR = Length(p.pos);
            const double minR = p.floorRadius + double(p.minAbove);
            if (newR < minR && newR > 1000.0) {
                const Vec3d nUp = p.pos * (1.0 / newR);
                p.pos = nUp * minR;
                const double vn = Dot(p.vel, nUp);
                if (vn < 0.0) {
                    p.vel = p.vel - nUp * (vn * 1.15);
                    if (p.role == 2) {
                        // Sand/water droplet splashes & damps when hitting ground/waves.
                        p.vel = p.vel * 0.55;
                    }
                }
            }
            ++alive;
        }
        mAliveCount = alive;
    }

    // Compact live particles into out[0..written-1] in camera-relative face space.
    // Zero writes to uncached GPU upload RAM when mAliveCount == 0!
    uint32_t Upload(DownwashParticleGpu* out, Vec3d camPos, Vec3d faceX, Vec3d faceY, Vec3d faceZ) const {
        if (mAliveCount == 0) return 0;
        uint32_t written = 0;
        for (uint32_t i = 0; i < MaxParticles && written < mAliveCount; ++i) {
            const Particle& p = mParticles[i];
            if (!p.alive) continue;
            const Vec3d d = p.pos - camPos;
            const float f = float(FlightDynamics::Clamp(double(p.age / p.maxLife), 0.0, 1.0));
            const float radius = p.size0 + (p.size1 - p.size0) * std::pow(f, p.growthExp);
            const float above = float(std::max(Length(p.pos) - p.floorRadius, 0.0));
            DownwashParticleGpu& dst = out[written++];
            dst.posAge = {
                float(Dot(d, faceX)),
                float(Dot(d, faceY)),
                float(Dot(d, faceZ)),
                f
            };
            dst.velSize = {
                float(Dot(p.vel, faceX)),
                float(Dot(p.vel, faceY)),
                float(Dot(p.vel, faceZ)),
                radius
            };
            dst.style = {
                float(p.role),
                p.spin,
                p.opacityGain,
                p.seed
            };
            dst.extra = {
                p.aspect,
                p.noiseScale,
                above,
                p.impactStrength
            };
        }
        return written;
    }

private:
    struct Particle {
        bool alive = false;
        uint8_t role = 0; // 0: billow puff, 1: sheared wall-jet/spray sheet, 2: ballistic grain/droplet
        Vec3d pos = {};
        Vec3d vel = {};
        double floorRadius = 6371000.0;
        float age = 0.0f;
        float maxLife = 2.0f;
        float size0 = 0.8f;
        float size1 = 3.2f;
        float growthExp = 0.65f;
        float drag = 1.2f;
        float curlLift = 2.5f;
        float settle = 0.4f;
        float gravity = 9.8f;
        float turbAmp = 1.6f;
        float minAbove = 0.15f;
        float spin = 0.0f;
        float spinRate = 0.0f;
        float opacityGain = 1.0f;
        float aspect = 1.2f;
        float noiseScale = 1.0f;
        float impactStrength = 1.0f;
        float seed = 0.0f;
    };

    double Rand01() {
        uint64_t x = mRng;
        x ^= x >> 12;
        x ^= x << 25;
        x ^= x >> 27;
        mRng = x;
        return double((x * 0x2545F4914F6CDD1DULL) >> 11) * (1.0 / 9007199254740992.0);
    }

    double RandRange(double a, double b) { return a + (b - a) * Rand01(); }

    static Vec3d AnyTangent(Vec3d up) {
        const Vec3d ref = std::abs(up.y) < 0.85 ? Vec3d{ 0.0, 1.0, 0.0 } : Vec3d{ 1.0, 0.0, 0.0 };
        return Normalize(Cross(up, ref));
    }

    static Vec3d SampleCurlTurbulence(Vec3d rel, double time, float seed) {
        // Multi-scale coherent spatial eddies (~6 m and ~15 m) so nearby puffs billow together organically.
        const double s1 = 0.16;
        const double s2 = 0.41;
        const double ph = double(seed) * 6.2831853;
        const double wx = std::sin(rel.y * s1 + time * 0.83) * std::cos(rel.z * s1 - time * 0.61)
                        + 0.45 * std::sin(rel.z * s2 - time * 1.47 + ph * 0.25);
        const double wy = std::sin(rel.z * s1 + time * 0.77) * std::cos(rel.x * s1 + time * 0.59)
                        + 0.45 * std::cos(rel.x * s2 + time * 1.39 - ph * 0.25);
        const double wz = std::sin(rel.x * s1 - time * 0.71) * std::cos(rel.y * s1 + time * 0.67)
                        + 0.45 * std::sin(rel.y * s2 + time * 1.53 + ph * 0.25);
        return { wx, wy, wz };
    }

    void SpawnParticle(const DownwashJet& jet, uint32_t jetIndex, Vec3d impactWorld, Vec3d up, Vec3d dirHoriz,
                       double qImpact, double obliquity, double footprintR,
                       bool overWater, bool overSnow, Vec3d localWind, Vec3d shipVelocity) {
        Particle& p = mParticles[mWriteCursor];
        mWriteCursor = (mWriteCursor + 1) % MaxParticles;

        const Vec3d tanA = dirHoriz;
        const Vec3d tanB = Normalize(Cross(up, tanA));
        const double qSqrt = std::sqrt(FlightDynamics::Clamp(qImpact, 0.0, 1.0));
        const bool isWing = std::abs(jet.wingSide) > 0.5;
        const double jetPhase = double(jetIndex) * 2.173;

        // Pick particle role tuned to the actual physical surface under impact.
        const double rRole = Rand01();
        uint8_t role = 0;
        if (overWater) {
            // Water produces mostly razor-low radial spray sheets & crisp ballistic droplets, very little billowing mist!
            role = (rRole < 0.20) ? 0u : (rRole < 0.62) ? 1u : 2u;
        } else {
            role = (rRole < 0.42) ? 0u : (rRole < 0.68) ? 1u : 2u;
        }

        // Irregular azimuthal direction: oblique jets focus into a forward-sweeping fan; vertical jets break into shifting lobes.
        double theta = RandRange(0.0, 6.28318530718);
        if (obliquity > 0.05 && !isWing) {
            // Narrow angular spread into a realistic directional horseshoe/fan along dirHoriz.
            const double halfFan = 3.14159265 * (1.0 - 0.76 * obliquity);
            const double uSigned = (Rand01() + Rand01() - 1.0); // triangular distribution biased toward jet axis
            theta = uSigned * halfFan;
        }

        // Shifting irrational-frequency azimuthal turbulent lobes destroy geometric donut uniformity!
        const double lobeRaw = 0.80
            + 0.30 * std::sin(3.0 * theta + mSimTime * 0.58 + jetPhase)
            + 0.24 * std::sin(5.0 * theta - mSimTime * 0.89 + jetPhase * 1.4)
            + 0.16 * std::sin(7.0 * theta + mSimTime * 1.41 - jetPhase * 0.6);
        const double lobe = FlightDynamics::Clamp(lobeRaw, 0.42, 1.58);

        Vec3d outDir;
        if (isWing) {
            // Wingtip vortex sweeps outward laterally (tanB = Cross(up, aft) = shipRight, so -wingSide pushes outward!).
            const double lateralBias = -jet.wingSide * RandRange(0.55, 1.25);
            const double aftBias = RandRange(0.25, 0.95);
            outDir = Normalize(tanB * lateralBias + tanA * aftBias + tanB * RandRange(-0.35, 0.35));
        } else {
            outDir = Normalize(tanA * std::cos(theta) + tanB * std::sin(theta));
        }

        // Initial spawn offset scattered organically across the jet footprint.
        const double rOff = footprintR * RandRange(0.25, 1.25);
        const double latJitter = footprintR * RandRange(-0.45, 0.45);
        const double initH = (role == 1) ? RandRange(0.08, 0.42)
                           : (role == 2) ? RandRange(0.06, 0.38)
                           : RandRange(0.18, 0.72);
        const double floorR = Length(impactWorld) - 0.14;
        const Vec3d basePos = impactWorld + outDir * rOff + Cross(up, outDir) * latJitter;
        p.pos = Normalize(basePos) * (floorR + initH);
        p.floorRadius = floorR;

        // Outward wall-jet speed + oblique momentum + slight natural swirl + airwake slipstream carry on fast flybys.
        const double outSpeed = (isWing ? jet.speed * 0.55 : jet.speed) * (0.34 + 0.66 * qSqrt) * lobe * RandRange(0.68, 1.38);
        const double obliqueBoost = isWing ? 0.0 : (obliquity * jet.speed * 0.36 * RandRange(0.7, 1.25));
        const double tangKick = (isWing ? -jet.wingSide * RandRange(0.8, 2.6) : RandRange(-2.6, 2.6)) * qSqrt;
        const Vec3d slipCarry = isWing ? (shipVelocity * RandRange(0.12, 0.24)) : Vec3d{};
        Vec3d vel = outDir * outSpeed + tanA * obliqueBoost + Cross(up, outDir) * tangKick + slipCarry + localWind * 0.25;

        p.alive = true;
        p.role = role;
        p.age = 0.0f;
        p.seed = float(Rand01());
        p.spin = float(RandRange(0.0, 6.2831853));
        p.impactStrength = float(FlightDynamics::Clamp(qImpact, 0.0, 1.0));

        if (role == 0) {
            // Billowing turbulent vortex eddy (or delicate translucent mist wisp over ocean).
            const double wingRebound = isWing ? (overWater ? RandRange(2.4, 5.0) : RandRange(3.2, 6.8)) : 0.0;
            const double upKick = (overWater ? RandRange(0.4, 1.6) : RandRange(0.7, 2.8)) + wingRebound;
            vel = vel + up * (upKick * qSqrt * lobe);
            p.vel = vel;
            p.maxLife = float(overWater ? RandRange(0.95, 2.25)
                            : overSnow  ? RandRange(2.40, 6.00)
                                        : RandRange(1.90, 5.20));
            const double sizeVariety = RandRange(0.60, 1.45) * (isWing ? 1.35 : 1.0);
            p.size0 = float((overWater ? RandRange(0.60, 1.25) : RandRange(0.65, 1.45)) * sizeVariety);
            p.size1 = float(p.size0 * (overWater ? RandRange(2.1, 3.6) : RandRange(2.4, 4.6)));
            p.growthExp = float(RandRange(0.50, 0.80));
            p.drag = float(overWater ? RandRange(1.45, 2.35) : RandRange(0.82, 1.65));
            p.curlLift = float((overWater ? RandRange(0.9, 2.6) : overSnow ? RandRange(2.6, 7.0) : RandRange(2.0, 5.8))
                               * (0.45 + 0.70 * qSqrt) * lobe);
            p.settle = float(overWater ? RandRange(0.85, 1.60) : overSnow ? RandRange(0.18, 0.45) : RandRange(0.35, 0.90));
            p.gravity = 0.0f;
            p.turbAmp = float(RandRange(1.6, 3.8) * (0.5 + 0.5 * qSqrt));
            p.minAbove = 0.22f;
            p.spinRate = float(RandRange(-1.45, 1.45));
            p.opacityGain = float(RandRange(0.72, 1.30) * (0.50 + 0.50 * qSqrt));
            p.aspect = float(RandRange(1.05, 1.55));
            p.noiseScale = float(RandRange(0.85, 1.55));
        } else if (role == 1) {
            // Fast low-hugging sheared wall-jet streak or radial ocean spray sheet.
            const double wingRebound = isWing ? (overWater ? RandRange(1.6, 3.8) : RandRange(2.0, 4.6)) : 0.0;
            const double upKick = (overWater ? RandRange(0.25, 1.25) : RandRange(0.25, 1.35)) + wingRebound;
            vel = vel * 1.18 + up * (upKick * qSqrt);
            p.vel = vel;
            p.maxLife = float(overWater ? RandRange(0.55, 1.45) : RandRange(0.70, 1.95));
            const double wingScale = isWing ? 1.45 : 1.0;
            p.size0 = float((overWater ? RandRange(0.55, 1.15) : RandRange(0.48, 1.05)) * wingScale);
            p.size1 = float(p.size0 * RandRange(2.0, 3.4));
            p.growthExp = 0.65f;
            p.drag = float(RandRange(1.25, 2.20));
            p.curlLift = 0.0f;
            p.settle = float(overWater ? RandRange(1.4, 2.8) : RandRange(0.9, 1.8));
            p.gravity = 0.0f;
            p.turbAmp = float(RandRange(0.9, 2.2));
            p.minAbove = 0.08f;
            p.spinRate = 0.0f;
            p.opacityGain = float(RandRange(0.68, 1.25) * (0.50 + 0.50 * qSqrt));
            p.aspect = float(overWater ? RandRange(2.3, 4.2) : RandRange(1.8, 3.2));
            p.noiseScale = float(RandRange(1.30, 2.15));
        } else {
            // Crisp ballistic sand grain, snow crystal, or sparkling ocean water droplet.
            const double upKick = overWater ? RandRange(1.4, 5.2) : overSnow ? RandRange(1.8, 5.8) : RandRange(1.6, 6.2);
            vel = vel * RandRange(0.85, 1.35) + up * (upKick * qSqrt * lobe);
            p.vel = vel;
            p.maxLife = float(overSnow ? RandRange(1.2, 3.2) : RandRange(0.65, 1.90));
            p.size0 = float(overWater ? RandRange(0.009, 0.022) : RandRange(0.0035, 0.0095));
            p.size1 = p.size0;
            p.growthExp = 1.0f;
            p.drag = float(overSnow ? RandRange(1.1, 2.2) : RandRange(0.45, 1.15));
            p.curlLift = 0.0f;
            p.settle = 0.0f;
            p.gravity = float(overSnow ? RandRange(1.8, 3.4) : RandRange(7.8, 10.6));
            p.turbAmp = float(overSnow ? RandRange(2.4, 4.8) : RandRange(0.8, 2.2));
            p.minAbove = 0.04f;
            p.spinRate = 0.0f;
            p.opacityGain = float(RandRange(0.65, 1.25) * (0.50 + 0.50 * qSqrt));
            p.aspect = 1.0f;
            p.noiseScale = 1.0f;
        }
    }

    std::vector<Particle> mParticles;
    std::array<double, MaxJets> mEmitAcc = {};
    uint32_t mWriteCursor = 0;
    uint32_t mAliveCount = 0;
    double mSimTime = 0.0;
    float mAudioIntensity = 0.0f;
    Vec3d mImpactCenter = {};
    bool mHasImpact = false;
    bool mPrewarmed = false;
    double mPrewarmFloor = -1e9;
    uint64_t mRng = 0x9E3779B97F4A7C15ULL;
};
