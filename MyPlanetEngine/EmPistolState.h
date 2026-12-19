// Pure-math electromagnetic pistol state, procedural recoil/ADS dynamics, and anchor contract.
// Zero DirectX or Windows dependencies so headless CPU checks, Characters, Weapon, EmBallistics,
// EmVfx and D3DApp share one authoritative frame contract.
//
// Coordinate conventions (metric metres):
// - Weapon-local space: +X left, +Y up, +Z forward (muzzle), origin at grip_right palm centre.
//   Identical handedness to crew_lead actor space (+X left, +Y up, +Z forward).
// - Camera space:       +X right, +Y up, +Z forward (look), origin at camera eye.
// - Mat4f:              Row-major 4x4 in DirectXMath row-vector order (rows 0..2 = X/Y/Z basis,
//                       row 3 = translation (tx, ty, tz, 1); transform p' = p * M).
#pragma once
#include "FlightFrame.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>

namespace EmPistol {

constexpr int MaxAmmo = 12;
constexpr int PartCount = 4; // 0 = frame, 1 = slide, 2 = trigger, 3 = magazine
enum PartId : uint32_t { PartFrame = 0, PartSlide = 1, PartTrigger = 2, PartMagazine = 3 };

constexpr double CycleSeconds = 0.155;
constexpr double DrawSeconds = 0.36;
constexpr double HolsterSeconds = 0.28;
constexpr double ReloadSeconds = 1.25;
constexpr double AdsSeconds = 0.16;
constexpr double AdsFovOffsetDeg = -10.0;
constexpr double AdsSwayScale = 0.30;
constexpr double AdsRearSightZ = 0.365; // 365 mm eye relief: crisp sight picture without bloated close cuffs

// Foley milestones during ReloadSeconds (synced to assets/audio/weapon/em_reload.wav).
constexpr double ReloadLatchTime = 0.00;
constexpr double ReloadEjectTime = 0.15;
constexpr double ReloadSeatTime = 0.58;
constexpr double ReloadRackTime = 0.85;

// Mechanical travel and visual decay constants (metres / seconds / radians).
constexpr double SlideBlowbackM = 0.026;
constexpr double SlideEmptyLockM = 0.018;
constexpr double TriggerPullRad = 32.0 * 3.14159265358979323846 / 180.0;
constexpr double CoilHeatDecayS = 0.160;
constexpr double MuzzleFlashDecayS = 0.045;
constexpr double ChargeDipSeconds = 0.155;
constexpr double MagEjectDistanceM = 0.145;

// Spring-damper recoil tuning (angular frequency rad/s, damping ratio zeta).
constexpr double RecoilZOmega = 28.0, RecoilZZeta = 0.78;
constexpr double RecoilPitchOmega = 24.0, RecoilPitchZeta = 0.72;
constexpr double RecoilAuxOmega = 26.0, RecoilAuxZeta = 0.75;
constexpr double CamRecoilOmega = 22.0, CamRecoilZeta = 0.85;
constexpr double CamRecoilRecoveryFraction = 0.80;

constexpr double HipRecoilZM = -0.024, AdsRecoilZM = -0.014;
constexpr double HipRecoilPitchRad = 7.5 * 3.14159265358979323846 / 180.0;
constexpr double AdsRecoilPitchRad = 4.2 * 3.14159265358979323846 / 180.0;
constexpr double HipCamKickRad = 0.55 * 3.14159265358979323846 / 180.0;
constexpr double AdsCamKickRad = 0.32 * 3.14159265358979323846 / 180.0;

inline double Clamp(double v, double lo, double hi) {
    return std::min(std::max(v, lo), hi);
}
inline double Smoothstep(double t) {
    t = Clamp(t, 0.0, 1.0);
    return t * t * (3.0 - 2.0 * t);
}
inline double SmoothRange(double x, double a, double b) {
    return Smoothstep((x - a) / std::max(1e-9, b - a));
}

struct Mat4f {
    float m[16] = {
        1, 0, 0, 0,
        0, 1, 0, 0,
        0, 0, 1, 0,
        0, 0, 0, 1
    };

    static Mat4f Identity() { return Mat4f{}; }

    static Mat4f Translation(double x, double y, double z) {
        Mat4f r;
        r.m[12] = float(x); r.m[13] = float(y); r.m[14] = float(z);
        return r;
    }

    static Mat4f RotationX(double a) {
        const float c = float(std::cos(a)), s = float(std::sin(a));
        Mat4f r;
        r.m[5] = c;  r.m[6] = s;
        r.m[9] = -s; r.m[10] = c;
        return r;
    }

    static Mat4f RotationY(double a) {
        const float c = float(std::cos(a)), s = float(std::sin(a));
        Mat4f r;
        r.m[0] = c; r.m[2] = -s;
        r.m[8] = s; r.m[10] = c;
        return r;
    }

    static Mat4f RotationZ(double a) {
        const float c = float(std::cos(a)), s = float(std::sin(a));
        Mat4f r;
        r.m[0] = c;  r.m[1] = s;
        r.m[4] = -s; r.m[5] = c;
        return r;
    }

    static Mat4f FromBasis(const Vec3d& axisX, const Vec3d& axisY, const Vec3d& axisZ, const Vec3d& origin) {
        Mat4f r;
        r.m[0] = float(axisX.x); r.m[1] = float(axisX.y); r.m[2] = float(axisX.z); r.m[3] = 0.f;
        r.m[4] = float(axisY.x); r.m[5] = float(axisY.y); r.m[6] = float(axisY.z); r.m[7] = 0.f;
        r.m[8] = float(axisZ.x); r.m[9] = float(axisZ.y); r.m[10] = float(axisZ.z); r.m[11] = 0.f;
        r.m[12] = float(origin.x); r.m[13] = float(origin.y); r.m[14] = float(origin.z); r.m[15] = 1.f;
        return r;
    }

    static Mat4f Multiply(const Mat4f& a, const Mat4f& b) {
        Mat4f r;
        for (int row = 0; row < 4; ++row) {
            for (int col = 0; col < 4; ++col) {
                float sum = 0.f;
                for (int k = 0; k < 4; ++k) sum += a.m[row * 4 + k] * b.m[k * 4 + col];
                r.m[row * 4 + col] = sum;
            }
        }
        return r;
    }

    Vec3d TransformPoint(const Vec3d& p) const {
        return {
            p.x * m[0] + p.y * m[4] + p.z * m[8] + m[12],
            p.x * m[1] + p.y * m[5] + p.z * m[9] + m[13],
            p.x * m[2] + p.y * m[6] + p.z * m[10] + m[14]
        };
    }

    Vec3d TransformDir(const Vec3d& d) const {
        return {
            d.x * m[0] + d.y * m[4] + d.z * m[8],
            d.x * m[1] + d.y * m[5] + d.z * m[9],
            d.x * m[2] + d.y * m[6] + d.z * m[10]
        };
    }
};

struct EmGripAnchor {
    Vec3d centre{}; // weapon-local metres
    Vec3d reach{};  // unit vector from wrist toward knuckles along palm
    Vec3d inward{}; // unit vector from palm into grip surface
};

struct EmCapsule {
    Vec3d a{}, b{};
    float radius = 0.016f;
};

// Default anchors match the verified crew_lead ergonomic fit (#148) and pistol_em.wpn WPN1 contract.
struct EmPistolAnchors {
    EmGripAnchor gripRight = {
        { 0.0, 0.0, 0.0 },
        { 0.0, -0.30901699, 0.95105652 },
        { 1.0, 0.0, 0.0 }
    };
    EmGripAnchor gripLeft = {
        { 0.0212, -0.0251, 0.0066 },
        { -0.2079, -0.5470, 0.8109 },
        { -0.9781, 0.1163, -0.1724 }
    };
    Vec3d muzzlePos = { 0.0, 0.0700, 0.1940 };
    Vec3d muzzleFwd = { 0.0, 0.0, 1.0 };
    Vec3d muzzleUp = { 0.0, 1.0, 0.0 };
    Vec3d sightRear = { 0.0, 0.0895, -0.0240 };
    Vec3d sightFront = { 0.0, 0.0895, 0.1620 };
    Vec3d triggerPivot = { 0.0, 0.0460, 0.0580 };
    Vec3d magAxis = { 0.0, -0.95105652, -0.30901699 };
    // Analytical hand-occlusion capsules (grip + slide/frame) for CharacterPixel.hlsl charGrips[4].
    EmCapsule gripCapsule = { { 0.0, -0.056, -0.016 }, { 0.0, 0.036, 0.014 }, 0.017f };
    EmCapsule slideCapsule = { { 0.0, 0.066, -0.020 }, { 0.0, 0.066, 0.178 }, 0.016f };
};

enum class EmPistolMode : uint8_t {
    Holstered = 0,
    Drawing,
    Ready,
    Reloading,
    Holstering
};

struct Spring1D {
    double x = 0.0, v = 0.0;

    void Reset() { x = v = 0.0; }

    // Exact closed-form underdamped harmonic oscillator (unconditionally stable, framerate-invariant).
    void Step(double dt, double target, double omega, double zeta) {
        dt = Clamp(dt, 0.0, 0.1);
        if (dt <= 0.0) return;
        const double x0 = x - target, v0 = v;
        const double z = Clamp(zeta, 0.05, 0.999);
        const double wd = omega * std::sqrt(1.0 - z * z);
        const double e = std::exp(-z * omega * dt);
        const double c = std::cos(wd * dt), s = std::sin(wd * dt);
        const double A = x0;
        const double B = (v0 + z * omega * x0) / wd;
        x = target + e * (A * c + B * s);
        v = e * ((B * wd - A * z * omega) * c - (A * wd + B * z * omega) * s);
    }

    // Apply a calibrated velocity impulse whose peak displacement equals `peak` (for 0 < zeta < 1).
    void ImpulseForPeak(double peak, double omega, double zeta) {
        const double z = Clamp(zeta, 0.05, 0.99);
        const double wd = omega * std::sqrt(1.0 - z * z);
        const double tPeak = std::atan2(std::sqrt(1.0 - z * z), z) / wd;
        const double unitPeak = std::exp(-z * omega * tPeak) * std::sin(wd * tPeak) / wd;
        v += peak / std::max(unitPeak, 1e-6);
    }
};

struct EmPistolInput {
    bool toggleEquip = false;       // mouse wheel or key 2 edge
    bool requestHolster = false;    // key X or seat/transfer/ship auto-holster
    bool forceHolsterNow = false;   // immediate stow on view switch / teleport
    bool firePressed = false;       // LMB down edge
    bool fireHeld = false;          // LMB currently held
    bool adsHeld = false;           // RMB currently held
    bool reloadPressed = false;     // key R edge
    bool grounded = true;
    bool crouching = false;
    bool sprinting = false;
    double walkSpeed = 0.0;         // m/s
    double gaitPhase = 0.0;         // Walker::Gait() in [0, 2)
    double mouseDx = 0.0;           // raw mouse delta X this frame
    double mouseDy = 0.0;           // raw mouse delta Y this frame
    double wallObstruction = 0.0;   // [0, 1] from forward clearance raycast
    double clock = 0.0;             // monotonic simulation seconds
};

struct WeaponShotEvent {
    bool fired = false;
    bool dryFired = false;
    bool reloadStarted = false;
    bool reloadCompleted = false;
    bool equipped = false;
    bool stowed = false;
    bool adsEntered = false;
    bool adsExited = false;
    int reloadMilestone = -1; // 0 = latch, 1 = eject, 2 = seat, 3 = rack
};

// Accepted per-frame weapon pose passed into PlayerBodyFrame (Characters::PosePlayer)
// and into Weapon::Update before skinning and drawing.
struct WeaponPose {
    bool active = false;            // true whenever weapon is visible (not fully Holstered)
    EmPistolMode mode = EmPistolMode::Holstered;
    float equipWeight = 0.0f;       // 0 holstered, 1 fully drawn in hand
    float drawProgress = 0.0f;      // 0..1 smooth draw/holster arc parameter
    float adsBlend = 0.0f;          // 0 hip, 1 sights aligned on optical axis
    float sprintBlend = 0.0f;       // 0 normal, 1 tucked low-ready sprint
    float obstructionBlend = 0.0f;  // 0 clear, 1 pulled back from wall
    float reloadProgress = 0.0f;    // 0..1 while mode == Reloading
    float leftHandWeight = 0.0f;    // 0..1 support hand attachment to grip_left
    float leftReloadBlend = 0.0f;   // 0..1 left hand tracking magazine cell during reload
    float triggerCurl = 0.0f;       // 0..1 trigger pull (drives trigger part & right index)
    float indexReady = 0.0f;        // 0 indexed straight on frame, 1 inside guard ready to fire
    float slideOffsetM = 0.0f;      // negative Z travel along slide rail (m)
    float magOffsetM = 0.0f;        // positive displacement along magAxis during reload (m)
    float fovOffsetDeg = 0.0f;      // [-10, 0] for D3DApp::ViewFov()
    double cameraPitchDeltaRad = 0.0; // incremental pitch-up rad to apply to mCamForward
    double cameraYawDeltaRad = 0.0;   // incremental yaw-right rad to apply to mCamForward

    // Desired weapon frame in camera space (+X right, +Y up, +Z forward, metres from eye).
    // Basis vectors are weapon-local (+X left, +Y up, +Z forward) expressed in camera space.
    Vec3d camOrigin{};
    Vec3d camLeft{ -1.0, 0.0, 0.0 };
    Vec3d camUp{ 0.0, 1.0, 0.0 };
    Vec3d camForward{ 0.0, 0.0, 1.0 };

    // Left-hand target offset in weapon-local metres when reloading (follows magazine cell).
    Vec3d leftReloadLocal{};

    // Diegetic & VFX parameters carried cleanly alongside the pose.
    float coilHeat = 0.0f;          // 0..1 (160 ms exponential decay after fire)
    float muzzleFlash = 0.0f;       // 0..1 (45 ms decay after fire)
    float chargeLedLevel = 1.0f;    // 0..1 6-bar fill (includes 155 ms post-shot dip)
    float chargeLedColor[3] = { 0.14f, 0.88f, 1.00f };
    int ammo = MaxAmmo;
    int maxAmmo = MaxAmmo;

    EmPistolAnchors anchors;
};

// Authoritative same-frame render & ballistics packet consumed by Weapon.cpp, EmBallistics, EmVfx.
struct WeaponRenderState {
    bool visible = false;
    Mat4f worldMatrix = Mat4f::Identity();      // weapon-local -> face-local camera-relative (m)
    Mat4f prevWorldMatrix = Mat4f::Identity();  // previous frame worldMatrix (for velocity if needed)
    Mat4f partLocal[PartCount];                 // current articulated rigid part transforms in weapon space
    Mat4f prevPartLocal[PartCount];             // previous articulated rigid part transforms for TAA velocity
    EmPistolAnchors anchors;

    // World-space (planet-frame double) muzzle pose for EmBallistics & WorldAudio.
    Vec3d muzzleWorldPos{};
    Vec3d muzzleWorldFwd{ 0.0, 0.0, 1.0 };
    Vec3d muzzleWorldUp{ 0.0, 1.0, 0.0 };

    // Face-local camera-relative muzzle pose (m) for EmVfx & b0 emLightPos[0].
    Vec3d muzzleFacePos{};
    Vec3d muzzleFaceFwd{ 0.0, 0.0, 1.0 };
    Vec3d muzzleFaceUp{ 0.0, 1.0, 0.0 };

    float coilHeat = 0.0f;
    float muzzleFlash = 0.0f;
    float chargeLedLevel = 1.0f;
    float chargeLedColor[3] = { 0.14f, 0.88f, 1.00f };
    float adsBlend = 0.0f;
    float triggerCurl = 0.0f;
    float leftHandReloadBlend = 0.0f;
    int ammo = MaxAmmo;
    int maxAmmo = MaxAmmo;
    bool historyValid = false;
};

struct EmPistolState {
    EmPistolMode mode = EmPistolMode::Holstered;
    int ammo = MaxAmmo;
    EmPistolAnchors anchors;

    double stateTime = 0.0;
    double cycleTimer = 0.0;
    double shotAge = 10.0;
    double dryFireAge = 10.0;
    double reloadTime = 0.0;
    int lastReloadMilestone = -1;
    uint32_t shotCounter = 0;

    double adsBlend = 0.0;
    double sprintBlend = 0.0;
    double obstructionBlend = 0.0;
    double triggerPull = 0.0;
    double indexReady = 0.0;
    bool wasAds = false;

    Spring1D recoilZ, recoilPitch, recoilRoll, recoilYaw;
    Spring1D swayX, swayY;
    Spring1D camKickPitch, camKickYaw;
    double prevCamPitchApplied = 0.0, prevCamYawApplied = 0.0;

    Mat4f partLocal[PartCount];
    Mat4f prevPartLocal[PartCount];
    bool hasPrevParts = false;

    bool IsEquipped() const { return mode != EmPistolMode::Holstered; }
    bool CanFire() const { return mode == EmPistolMode::Ready && cycleTimer <= 0.0 && sprintBlend < 0.35; }

    void ResetToHolstered() {
        mode = EmPistolMode::Holstered;
        stateTime = cycleTimer = reloadTime = 0.0;
        shotAge = dryFireAge = 10.0;
        lastReloadMilestone = -1;
        adsBlend = sprintBlend = obstructionBlend = triggerPull = indexReady = 0.0;
        wasAds = false;
        recoilZ.Reset(); recoilPitch.Reset(); recoilRoll.Reset(); recoilYaw.Reset();
        swayX.Reset(); swayY.Reset();
        camKickPitch.Reset(); camKickYaw.Reset();
        prevCamPitchApplied = prevCamYawApplied = 0.0;
        for (int i = 0; i < PartCount; ++i) partLocal[i] = prevPartLocal[i] = Mat4f::Identity();
        hasPrevParts = false;
    }

    // Build weapon-local articulated part matrices (0=frame, 1=slide, 2=trigger, 3=magazine).
    void BuildPartMatrices(double slideOffsetM, double triggerVal, double magOffsetM, Mat4f out[PartCount]) const {
        out[PartFrame] = Mat4f::Identity();
        out[PartSlide] = Mat4f::Translation(0.0, 0.0, slideOffsetM);
        // Pivot trigger around anchors.triggerPivot about +X (positive angle pulls blade toward -Z).
        const Vec3d tp = anchors.triggerPivot;
        out[PartTrigger] = Mat4f::Multiply(
            Mat4f::Multiply(Mat4f::Translation(-tp.x, -tp.y, -tp.z), Mat4f::RotationX(triggerVal * TriggerPullRad)),
            Mat4f::Translation(tp.x, tp.y, tp.z));
        out[PartMagazine] = Mat4f::Translation(
            anchors.magAxis.x * magOffsetM,
            anchors.magAxis.y * magOffsetM,
            anchors.magAxis.z * magOffsetM);
    }

    // Populate a complete WeaponRenderState from an accepted face-local weapon worldMatrix and planet frame.
    void BuildRenderState(const WeaponPose& pose, const Mat4f& faceWorldMatrix, bool historyValid,
                          const Vec3d& camPos, const Vec3d& faceX, const Vec3d& faceY, const Vec3d& faceZ,
                          WeaponRenderState& out) const {
        const Mat4f prevWorld = (out.visible && historyValid) ? out.worldMatrix : faceWorldMatrix;
        out.visible = pose.active;
        out.worldMatrix = faceWorldMatrix;
        out.prevWorldMatrix = prevWorld;
        out.anchors = anchors;
        for (int i = 0; i < PartCount; ++i) {
            out.partLocal[i] = partLocal[i];
            out.prevPartLocal[i] = (hasPrevParts && historyValid) ? prevPartLocal[i] : partLocal[i];
        }
        out.muzzleFacePos = faceWorldMatrix.TransformPoint(anchors.muzzlePos);
        out.muzzleFaceFwd = Normalize(faceWorldMatrix.TransformDir(anchors.muzzleFwd));
        out.muzzleFaceUp = Normalize(faceWorldMatrix.TransformDir(anchors.muzzleUp));
        auto toPlanet = [&](const Vec3d& f) {
            return faceX * f.x + faceY * f.y + faceZ * f.z;
        };
        out.muzzleWorldPos = camPos + toPlanet(out.muzzleFacePos);
        out.muzzleWorldFwd = Normalize(toPlanet(out.muzzleFaceFwd));
        out.muzzleWorldUp = Normalize(toPlanet(out.muzzleFaceUp));
        out.coilHeat = pose.coilHeat;
        out.muzzleFlash = pose.muzzleFlash;
        out.chargeLedLevel = pose.chargeLedLevel;
        out.chargeLedColor[0] = pose.chargeLedColor[0];
        out.chargeLedColor[1] = pose.chargeLedColor[1];
        out.chargeLedColor[2] = pose.chargeLedColor[2];
        out.adsBlend = pose.adsBlend;
        out.triggerCurl = pose.triggerCurl;
        out.leftHandReloadBlend = pose.leftReloadBlend;
        out.ammo = pose.ammo;
        out.maxAmmo = pose.maxAmmo;
        out.historyValid = historyValid && hasPrevParts;
    }

    // Helper: build face-local camera-relative weapon Mat4f directly from camera-space WeaponPose
    // (fallback when crew_lead body is absent, or reference before right-hand IK readback lock).
    static Mat4f CameraPoseToFaceMatrix(const WeaponPose& pose, const Vec3d& camRight, const Vec3d& camUp,
                                        const Vec3d& camFwd, const Vec3d& faceX, const Vec3d& faceY, const Vec3d& faceZ) {
        auto camToWorld = [&](const Vec3d& c) { return camRight * c.x + camUp * c.y + camFwd * c.z; };
        auto toFace = [&](const Vec3d& w) { return Vec3d{ Dot(w, faceX), Dot(w, faceY), Dot(w, faceZ) }; };
        return Mat4f::FromBasis(
            Normalize(toFace(camToWorld(pose.camLeft))),
            Normalize(toFace(camToWorld(pose.camUp))),
            Normalize(toFace(camToWorld(pose.camForward))),
            toFace(camToWorld(pose.camOrigin)));
    }

    WeaponPose Advance(double dt, const EmPistolInput& in, WeaponShotEvent& ev) {
        ev = {};
        dt = Clamp(dt, 0.0, 0.1);

        if (hasPrevParts) {
            for (int i = 0; i < PartCount; ++i) prevPartLocal[i] = partLocal[i];
        }

        if (in.forceHolsterNow) {
            const bool wasOut = IsEquipped();
            ResetToHolstered();
            if (wasOut) ev.stowed = true;
            WeaponPose p;
            p.anchors = anchors;
            p.ammo = ammo;
            return p;
        }

        // State transitions.
        if (in.requestHolster && (mode == EmPistolMode::Drawing || mode == EmPistolMode::Ready || mode == EmPistolMode::Reloading)) {
            const double curEquip = (mode == EmPistolMode::Drawing) ? Clamp(stateTime / DrawSeconds, 0.0, 1.0) : 1.0;
            mode = EmPistolMode::Holstering;
            stateTime = (1.0 - curEquip) * HolsterSeconds;
            ev.stowed = true;
        } else if (in.toggleEquip) {
            if (mode == EmPistolMode::Holstered) {
                mode = EmPistolMode::Drawing;
                stateTime = 0.0;
                ev.equipped = true;
            } else if (mode == EmPistolMode::Holstering) {
                const double curEquip = 1.0 - Clamp(stateTime / HolsterSeconds, 0.0, 1.0);
                mode = EmPistolMode::Drawing;
                stateTime = curEquip * DrawSeconds;
                ev.equipped = true;
            } else if (mode == EmPistolMode::Drawing || mode == EmPistolMode::Ready || mode == EmPistolMode::Reloading) {
                const double curEquip = (mode == EmPistolMode::Drawing) ? Clamp(stateTime / DrawSeconds, 0.0, 1.0) : 1.0;
                mode = EmPistolMode::Holstering;
                stateTime = (1.0 - curEquip) * HolsterSeconds;
                ev.stowed = true;
            }
        }

        if (mode == EmPistolMode::Ready && in.reloadPressed && ammo < MaxAmmo) {
            mode = EmPistolMode::Reloading;
            reloadTime = 0.0;
            lastReloadMilestone = -1;
            ev.reloadStarted = true;
        }

        // Advance active state timers.
        cycleTimer = std::max(0.0, cycleTimer - dt);
        shotAge = std::min(10.0, shotAge + dt);
        dryFireAge = std::min(10.0, dryFireAge + dt);

        if (mode == EmPistolMode::Drawing) {
            stateTime += dt;
            if (stateTime >= DrawSeconds) {
                mode = EmPistolMode::Ready;
                stateTime = 0.0;
            }
        } else if (mode == EmPistolMode::Holstering) {
            stateTime += dt;
            if (stateTime >= HolsterSeconds) {
                ResetToHolstered();
                WeaponPose p;
                p.anchors = anchors;
                p.ammo = ammo;
                return p;
            }
        } else if (mode == EmPistolMode::Reloading) {
            reloadTime += dt;
            const double milestones[4] = { ReloadLatchTime, ReloadEjectTime, ReloadSeatTime, ReloadRackTime };
            for (int k = lastReloadMilestone + 1; k < 4; ++k) {
                if (reloadTime >= milestones[k]) {
                    ev.reloadMilestone = k;
                    lastReloadMilestone = k;
                }
            }
            if (reloadTime >= ReloadSeconds) {
                ammo = MaxAmmo;
                mode = EmPistolMode::Ready;
                reloadTime = 0.0;
                lastReloadMilestone = -1;
                ev.reloadCompleted = true;
            }
        }

        // Smooth blend envelopes.
        const bool sprintWanted = (mode == EmPistolMode::Ready) && in.sprinting && in.grounded && in.walkSpeed > 2.2;
        const bool adsWanted = (mode == EmPistolMode::Ready) && in.adsHeld && !sprintWanted && in.wallObstruction < 0.65;
        const double adsStep = dt / std::max(0.02, AdsSeconds);
        adsBlend = Clamp(adsBlend + (adsWanted ? adsStep : -adsStep * 1.25), 0.0, 1.0);
        const bool nowAds = adsBlend > 0.35;
        if (nowAds && !wasAds) ev.adsEntered = true;
        else if (!nowAds && wasAds) ev.adsExited = true;
        wasAds = nowAds;

        const double sprintFollow = 1.0 - std::exp(-dt * (sprintWanted ? 11.0 : 14.0));
        sprintBlend += ((sprintWanted ? 1.0 : 0.0) - sprintBlend) * sprintFollow;
        const double obsFollow = 1.0 - std::exp(-dt * 16.0);
        obstructionBlend += (Clamp(in.wallObstruction, 0.0, 1.0) - obstructionBlend) * obsFollow;

        // Semi-auto fire & dry-fire handling.
        if (in.firePressed && CanFire()) {
            if (ammo > 0) {
                --ammo;
                cycleTimer = CycleSeconds;
                shotAge = 0.0;
                ++shotCounter;
                ev.fired = true;

                const double a = Smoothstep(adsBlend);
                const double crouchScale = in.crouching ? 0.80 : 1.0;
                const double zPeak = (HipRecoilZM + (AdsRecoilZM - HipRecoilZM) * a) * crouchScale;
                const double pPeak = (HipRecoilPitchRad + (AdsRecoilPitchRad - HipRecoilPitchRad) * a) * crouchScale;
                // Deterministic pseudo-random per-shot roll/yaw micro-variance.
                const double hash = std::sin(double(shotCounter) * 12.9898 + 4.1414) * 43758.5453;
                const double u = (hash - std::floor(hash)) * 2.0 - 1.0; // [-1, 1]
                const double rollPeak = (0.018 * u) * (1.0 - 0.55 * a) * crouchScale;
                const double yawPeak = (0.006 * std::sin(double(shotCounter) * 7.31)) * (1.0 - 0.60 * a) * crouchScale;

                recoilZ.ImpulseForPeak(zPeak, RecoilZOmega, RecoilZZeta);
                recoilPitch.ImpulseForPeak(pPeak, RecoilPitchOmega, RecoilPitchZeta);
                recoilRoll.ImpulseForPeak(rollPeak, RecoilAuxOmega, RecoilAuxZeta);
                recoilYaw.ImpulseForPeak(yawPeak, RecoilAuxOmega, RecoilAuxZeta);

                const double camKick = (HipCamKickRad + (AdsCamKickRad - HipCamKickRad) * a) * crouchScale;
                camKickPitch.ImpulseForPeak(camKick, CamRecoilOmega, CamRecoilZeta);
                camKickYaw.ImpulseForPeak(camKick * 0.18 * u, CamRecoilOmega, CamRecoilZeta);
            } else {
                dryFireAge = 0.0;
                cycleTimer = 0.18;
                ev.dryFired = true;
                recoilPitch.ImpulseForPeak(-0.008, RecoilPitchOmega, 0.85); // subtle dry-click dip
            }
        }

        // Step procedural springs.
        recoilZ.Step(dt, 0.0, RecoilZOmega, RecoilZZeta);
        recoilPitch.Step(dt, 0.0, RecoilPitchOmega, RecoilPitchZeta);
        recoilRoll.Step(dt, 0.0, RecoilAuxOmega, RecoilAuxZeta);
        recoilYaw.Step(dt, 0.0, RecoilAuxOmega, RecoilAuxZeta);

        const double prevCamP = camKickPitch.x, prevCamY = camKickYaw.x;
        camKickPitch.Step(dt, 0.0, CamRecoilOmega, CamRecoilZeta);
        camKickYaw.Step(dt, 0.0, CamRecoilOmega, CamRecoilZeta);
        // Keep 20% permanent climb on rise, recover 80% automatically on settle.
        auto camDelta = [](double before, double after) {
            const double d = after - before;
            return d >= 0.0 ? d : d * CamRecoilRecoveryFraction;
        };
        const double camPitchDelta = camDelta(prevCamP, camKickPitch.x);
        const double camYawDelta = camDelta(prevCamY, camKickYaw.x);

        // Mouse inertia sway (clamped so violent turns never leave frame).
        const double swayScale = 1.0 - (1.0 - AdsSwayScale) * Smoothstep(adsBlend);
        const double targetSwayX = Clamp(-in.mouseDx * 0.00055, -0.045, 0.045) * swayScale;
        const double targetSwayY = Clamp(in.mouseDy * 0.00055, -0.040, 0.040) * swayScale;
        swayX.Step(dt, targetSwayX, 16.0, 0.88);
        swayY.Step(dt, targetSwayY, 16.0, 0.88);

        // Trigger finger & blade animation.
        const bool readyForGuard = (mode == EmPistolMode::Ready) && sprintBlend < 0.25 && obstructionBlend < 0.55;
        const double indexTarget = readyForGuard ? (adsBlend > 0.1 || in.fireHeld || shotAge < 0.35 ? 1.0 : 0.45) : 0.0;
        indexReady += (indexTarget - indexReady) * (1.0 - std::exp(-dt * 18.0));

        double triggerTarget = 0.0;
        if (shotAge < 0.065) {
            triggerTarget = (shotAge < 0.022) ? SmoothRange(shotAge, 0.0, 0.022)
                                              : 1.0 - SmoothRange(shotAge, 0.022, 0.065);
        } else if (dryFireAge < 0.08) {
            triggerTarget = (dryFireAge < 0.025) ? SmoothRange(dryFireAge, 0.0, 0.025)
                                                 : 1.0 - SmoothRange(dryFireAge, 0.025, 0.08);
        } else if (in.fireHeld && readyForGuard) {
            triggerTarget = 0.35; // take-up pre-travel
        }
        triggerPull += (triggerTarget - triggerPull) * (1.0 - std::exp(-dt * 55.0));

        // Slide reciprocation (24 ms back / 55 ms return) + empty lock-back (-18 mm) + reload rack.
        double slideOffset = 0.0;
        if (shotAge < 0.079) {
            if (shotAge < 0.024) {
                slideOffset = -SlideBlowbackM * SmoothRange(shotAge, 0.0, 0.024);
            } else {
                const double endStop = (ammo == 0) ? -SlideEmptyLockM : 0.0;
                const double r = SmoothRange(shotAge, 0.024, 0.079);
                slideOffset = -SlideBlowbackM + (endStop + SlideBlowbackM) * r;
            }
        } else if (mode == EmPistolMode::Reloading) {
            if (ammo == 0 && reloadTime < ReloadRackTime) {
                slideOffset = -SlideEmptyLockM;
            } else if (reloadTime >= ReloadRackTime && reloadTime < ReloadRackTime + 0.16) {
                const double u = (reloadTime - ReloadRackTime) / 0.16;
                const double start = (ammo == 0) ? -SlideEmptyLockM : 0.0;
                slideOffset = (u < 0.45) ? (start + (-SlideBlowbackM - start) * Smoothstep(u / 0.45))
                                         : (-SlideBlowbackM * (1.0 - Smoothstep((u - 0.45) / 0.55)));
            }
        } else if (ammo == 0) {
            slideOffset = -SlideEmptyLockM;
        }

        // Magazine eject / insert offset along anchors.magAxis during Reloading.
        double magOffset = 0.0;
        double leftReloadBlend = 0.0;
        if (mode == EmPistolMode::Reloading) {
            if (reloadTime >= ReloadEjectTime && reloadTime < ReloadSeatTime) {
                const double u = (reloadTime - ReloadEjectTime) / (ReloadSeatTime - ReloadEjectTime);
                // Drop out over first 45%, stay clear while fetching fresh cell, then slide up to seat at 0.58 s.
                if (u < 0.40) magOffset = MagEjectDistanceM * Smoothstep(u / 0.40);
                else if (u < 0.65) magOffset = MagEjectDistanceM;
                else magOffset = MagEjectDistanceM * (1.0 - Smoothstep((u - 0.65) / 0.35));
            }
            const double enter = SmoothRange(reloadTime, 0.04, 0.16);
            const double exit = 1.0 - SmoothRange(reloadTime, 0.72, 0.95);
            leftReloadBlend = enter * exit;
        }

        // Draw / Holster envelope.
        double drawProg = 1.0;
        if (mode == EmPistolMode::Drawing) drawProg = SmoothRange(stateTime, 0.0, DrawSeconds);
        else if (mode == EmPistolMode::Holstering) drawProg = 1.0 - SmoothRange(stateTime, 0.0, HolsterSeconds);
        const double equipWeight = (mode == EmPistolMode::Holstered) ? 0.0 : drawProg;

        // Support hand attachment weight (engages mid-draw, releases on holster and reload).
        double leftHandW = SmoothRange(drawProg, 0.42, 0.90);
        if (mode == EmPistolMode::Reloading) {
            leftHandW *= (1.0 - leftReloadBlend);
        }

        // Compute camera-space weapon pose (+X right, +Y up, +Z forward, metres from eye).
        const double a = Smoothstep(adsBlend);
        const double s = Smoothstep(sprintBlend);
        const double o = Smoothstep(obstructionBlend);

        // Analytical ADS placement: align anchors.sightRear directly on optical axis (0, 0, +AdsRearSightZ).
        const Vec3d adsOrigin = {
            anchors.sightRear.x, // weapon +X is camera -X -> +sightRear.x cancels X offset
            -anchors.sightRear.y,
            AdsRearSightZ - anchors.sightRear.z
        };
        const Vec3d hipOrigin = { 0.122, -0.160, 0.365 };

        Vec3d origin = hipOrigin + (adsOrigin - hipOrigin) * a;
        // Draw / holster dip downward and right toward right-hip holster.
        const double holsterDip = 1.0 - drawProg;
        origin = origin + Vec3d{ 0.095 * holsterDip, -0.265 * holsterDip, -0.110 * holsterDip };
        // Sprint low-ready tuck + wall obstruction pullback.
        origin = origin + Vec3d{ -0.055 * s, -0.075 * s, -0.060 * s };
        origin = origin + Vec3d{ -0.015 * o, -0.035 * o, -0.135 * o };

        // Reload cant & lift so magazine well is clearly visible in lower-center view.
        double reloadCant = 0.0;
        if (mode == EmPistolMode::Reloading) {
            reloadCant = SmoothRange(reloadTime, 0.02, 0.18) * (1.0 - SmoothRange(reloadTime, 0.96, 1.22));
            origin = origin + Vec3d{ -0.055 * reloadCant, 0.018 * reloadCant, -0.035 * reloadCant };
        }

        // Locomotion figure-eight bob (synced to accepted Walker::Gait, zero when stopped/airborne) + breathing.
        const double moveNorm = in.grounded ? Clamp(in.walkSpeed / 2.2, 0.0, 1.2) : 0.0;
        const double bobAmp = (1.0 - 0.72 * a) * (in.crouching ? 0.65 : 1.0) * drawProg;
        const double gPhase = in.gaitPhase * 3.14159265358979323846; // 2*pi per full 2-step cycle
        const double bobX = 0.0085 * std::cos(gPhase) * moveNorm * bobAmp;
        const double bobY = -0.0065 * std::abs(std::sin(gPhase)) * moveNorm * bobAmp;
        const double breathY = 0.0014 * std::sin(in.clock * 1.9) * (1.0 - 0.60 * a) * drawProg;
        const double breathX = 0.0007 * std::cos(in.clock * 0.95) * (1.0 - 0.60 * a) * drawProg;

        // Translational recoil + sway + bob.
        origin.x += bobX + breathX + swayX.x * 0.45;
        origin.y += bobY + breathY + swayY.x * 0.35 + recoilPitch.x * 0.040;
        origin.z += recoilZ.x;

        // Weapon orientation in camera space: start aligned with camera (+X_wpn = -X_cam, +Y_wpn = +Y_cam, +Z_wpn = +Z_cam).
        Vec3d wLeft = { -1.0, 0.0, 0.0 };
        Vec3d wUp = { 0.0, 1.0, 0.0 };
        Vec3d wFwd = { 0.0, 0.0, 1.0 };

        // Euler angles in camera frame: pitchUp (+ lifts muzzle), yawRight (+ turns muzzle right), rollCW (+ rolls top right).
        const double pitchUp = recoilPitch.x
            - 0.55 * holsterDip
            - 0.38 * s
            + 0.48 * o
            + 0.24 * reloadCant
            + swayY.x * 0.95;
        const double yawRight = recoilYaw.x
            - 0.042 * (1.0 - a) // slight hip convergence toward 25 m
            - 0.48 * s
            - 0.16 * o
            - 0.22 * reloadCant
            - swayX.x * 1.15;
        const double rollCW = recoilRoll.x
            + 0.035 * (1.0 - a)
            - 0.42 * s
            - 0.25 * o
            - 0.58 * reloadCant
            - swayX.x * 0.85;

        auto rotBasis = [&](const Vec3d& axis, double angle) {
            if (std::abs(angle) < 1e-8) return;
            wLeft = Rotate(wLeft, axis, angle);
            wUp = Rotate(wUp, axis, angle);
            wFwd = Rotate(wFwd, axis, angle);
        };
        // In camera space (+X right, +Y up, +Z forward):
        // Rotate around +Y by +yawRight turns +Z toward +X (Wait: Cross(Y, Z) = +X -> yes, +angle around +Y turns +Z to +X!).
        // Rotate around +X by -pitchUp lifts +Z toward +Y (Cross(X, Z) = -Y -> negative angle around +X lifts +Z to +Y!).
        // Rotate around +Z by -rollCW tilts +Y toward +X (Cross(Z, Y) = -X -> negative angle around +Z rolls +Y to +X!).
        rotBasis({ 0.0, 1.0, 0.0 }, yawRight);
        rotBasis(Normalize(Cross(wUp, wFwd)), -pitchUp);
        rotBasis(Normalize(wFwd), -rollCW);
        wFwd = Normalize(wFwd);
        wUp = Normalize(wUp - wFwd * Dot(wUp, wFwd));
        wLeft = Normalize(Cross(wFwd, wUp)); // Cross(+Z, +Y) = -X_cam = weapon +X left!

        // Diegetic coil heat, muzzle flash, and rear 6-bar micro-LED state.
        const float coilHeat = float(std::exp(-shotAge / CoilHeatDecayS) * (shotAge < 1.0 ? 1.0 : 0.0));
        const float muzzleFlash = float(std::max(0.0, 1.0 - shotAge / MuzzleFlashDecayS));
        const double chargeDip = (shotAge < ChargeDipSeconds)
            ? (0.25 + 0.75 * SmoothRange(shotAge, 0.0, ChargeDipSeconds)) : 1.0;

        float ledLevel = float(double(ammo) / double(MaxAmmo) * chargeDip);
        float ledR = 0.14f, ledG = 0.88f, ledB = 1.00f; // 12..5 cyan
        if (mode == EmPistolMode::Reloading && reloadTime >= ReloadRackTime) {
            const float sweep = float(SmoothRange(reloadTime, ReloadRackTime, ReloadSeconds));
            ledLevel = sweep;
            ledR = 0.14f; ledG = 0.88f; ledB = 1.00f;
        } else if (ammo <= 0) {
            ledLevel = 0.0f;
            ledR = ledG = ledB = 0.0f;
        } else if (ammo == 1) {
            const double pulse = 0.42 + 0.58 * std::pow(std::sin(in.clock * 4.0 * 3.14159265358979323846), 2.0);
            ledR = float(1.00 * pulse); ledG = float(0.18 * pulse); ledB = float(0.14 * pulse);
        } else if (ammo <= 4) {
            ledR = 1.00f; ledG = 0.62f; ledB = 0.12f; // 4..2 amber
        }

        // Update rigid sub-part matrices for current frame.
        BuildPartMatrices(slideOffset, triggerPull, magOffset, partLocal);
        if (!hasPrevParts) {
            for (int i = 0; i < PartCount; ++i) prevPartLocal[i] = partLocal[i];
            hasPrevParts = true;
        }

        WeaponPose pose;
        pose.active = equipWeight > 0.001;
        pose.mode = mode;
        pose.equipWeight = float(equipWeight);
        pose.drawProgress = float(drawProg);
        pose.adsBlend = float(a);
        pose.sprintBlend = float(s);
        pose.obstructionBlend = float(o);
        pose.reloadProgress = (mode == EmPistolMode::Reloading) ? float(Clamp(reloadTime / ReloadSeconds, 0.0, 1.0)) : 0.0f;
        pose.leftHandWeight = float(leftHandW);
        pose.leftReloadBlend = float(leftReloadBlend);
        pose.triggerCurl = float(triggerPull);
        pose.indexReady = float(indexReady);
        pose.slideOffsetM = float(slideOffset);
        pose.magOffsetM = float(magOffset);
        pose.fovOffsetDeg = float(AdsFovOffsetDeg * a * equipWeight);
        pose.cameraPitchDeltaRad = camPitchDelta;
        pose.cameraYawDeltaRad = camYawDelta;
        pose.camOrigin = origin;
        pose.camLeft = wLeft;
        pose.camUp = wUp;
        pose.camForward = wFwd;
        // Left hand tracks the basepad of the moving EM cell during reload.
        pose.leftReloadLocal = Vec3d{ 0.015, -0.068, -0.020 } + anchors.magAxis * magOffset;
        pose.coilHeat = coilHeat;
        pose.muzzleFlash = muzzleFlash;
        pose.chargeLedLevel = ledLevel;
        pose.chargeLedColor[0] = ledR;
        pose.chargeLedColor[1] = ledG;
        pose.chargeLedColor[2] = ledB;
        pose.ammo = ammo;
        pose.maxAmmo = MaxAmmo;
        pose.anchors = anchors;
        return pose;
    }
};

} // namespace EmPistol
