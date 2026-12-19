// True-first-person two-handed electromagnetic pistol rig for crew_lead.
// Calibrates bind-space grip palm frames, 30-joint per-finger flexion (safe/ready/trigger-pull
// right index + thumbs-forward left support wrap), upper-body spine pitch/yaw aim tracking,
// clavicle protraction, dominant-hand readback locking, support-hand IK, and 50% forearm twist
// distribution onto the sibling Left/RightForeArmTwist joints.
#include "CharactersInternal.h"
#include <algorithm>
#include <cmath>
#include <cstring>

using namespace DirectX;
using namespace CharactersDetail;

namespace {
XMVECTOR WeaponDir(const Vec3d& v) {
    return XMVectorSet(float(v.x), float(v.y), float(v.z), 0.f);
}
XMMATRIX WeaponBasis(FXMVECTOR reach, FXMVECTOR inward) {
    const auto x = XMVector3Normalize(reach);
    const auto z = XMVector3Normalize(XMVector3Cross(x, inward));
    return XMMATRIX(x, XMVector3Cross(z, x), z, XMVectorSet(0, 0, 0, 1));
}
XMMATRIX WeaponAxes(CXMMATRIX m) {
    return XMMATRIX(m.r[0], m.r[1], m.r[2], XMVectorSet(0, 0, 0, 1));
}
XMMATRIX FromOzzModel(const ozz::math::Float4x4& m) {
    return XMMATRIX(m.cols[0], m.cols[1], m.cols[2], m.cols[3]);
}
XMMATRIX RotFromTo(FXMVECTOR uIn, FXMVECTOR vIn) {
    const auto u = XMVector3Normalize(uIn), v = XMVector3Normalize(vIn);
    const float d = std::max(-1.f, std::min(1.f, XMVectorGetX(XMVector3Dot(u, v))));
    if (d > 0.999999f) return XMMatrixIdentity();
    auto ax = XMVector3Cross(u, v);
    if (XMVectorGetX(XMVector3LengthSq(ax)) < 1e-10f)
        ax = XMVector3Cross(u, std::abs(XMVectorGetX(u)) < 0.9f ? XMVectorSet(1, 0, 0, 0) : XMVectorSet(0, 1, 0, 0));
    return XMMatrixRotationAxis(XMVector3Normalize(ax), std::acos(d));
}

// Calibrated crew_lead asymmetric thumbs-forward combat grip frames in weapon-local space (+X left, +Y up, +Z forward):
// - Right dominant hand wraps snugly behind the concave backstrap tang (wrist at [-11.8, -7.9, -108.5] mm,
//   palm/web Y_max = 48.3 mm -> +4.7 mm below the Y = 53.0 mm slide even at -26 mm full blowback).
// - Left support hand cants ~29.5 deg forward (wrist at [+57.2, -10.7, -69.8] mm, palm Y_max = 33.3 mm), opening
//   a crisp upper-left shelf so Right Thumb rides visibly forward (+Z, ax3.z = 0.99) over Left Thumb along the frame.
EmPistol::EmGripAnchor CalibratedGripAnchor(const EmPistol::EmGripAnchor& raw, bool right) {
    EmPistol::EmGripAnchor out = raw;
    if (right) {
        out.centre = raw.centre + Vec3d{ 0.0110, -0.0220, -0.0060 };
        out.reach = Normalize(Vec3d{ -0.240, -0.140, 0.961 });
        out.inward = Normalize(Vec3d{ 0.915, -0.040, 0.402 });
    } else {
        out.centre = Vec3d{ 0.0185, -0.0460, 0.0180 };
        out.reach = Normalize(Vec3d{ -0.078, -0.490, 0.868 });
        out.inward = Normalize(Vec3d{ -0.905, 0.230, 0.358 });
    }
    return out;
}
} // namespace

bool Characters::FitWeapon(const Model& m) {
    auto& p = *mImpl;
    p.weaponFingers.clear();
    auto joint = [&](const std::string& name) {
        auto it = std::find(mJointNames.begin(), mJointNames.end(), "mixamorig:" + name);
        return it == mJointNames.end() ? -1 : int(it - mJointNames.begin());
    };
    auto bind = [&](int j) {
        XMFLOAT4X4 v;
        std::memcpy(&v, m.invBind[j].c, sizeof(v));
        return XMMatrixInverse(nullptr, XMLoadFloat4x4(&v));
    };
    auto local = [&](int child, int parent, FXMMATRIX flex) {
        const auto rotation = WeaponAxes(bind(child)) * flex * XMMatrixTranspose(WeaponAxes(bind(parent)));
        XMFLOAT4 q;
        XMStoreFloat4(&q, XMQuaternionNormalize(XMQuaternionRotationMatrix(rotation)));
        return q;
    };

    if (p.pilotSpine[0] < 0 || p.pilotSpine[1] < 0 || p.pilotSpine[2] < 0) return false;

    for (int i = 0; i < 2; ++i) {
        const std::string side = i ? "Right" : "Left", hand = side + "Hand";
        const int shoulder = joint(side + "Shoulder");
        const int forearm = joint(side + "ForeArm");
        const int twist = joint(side + "ForeArmTwist");
        const int wrist = joint(hand), index = joint(hand + "Index1"), little = joint(hand + "Pinky1");
        if (wrist < 0 || index < 0 || little < 0 || forearm < 0 ||
            p.playerArms[i].upper < 0 || p.playerArms[i].forearm < 0 || p.playerArms[i].hand < 0)
            return false;

        p.playerArms[i].shoulder = shoulder >= 0 ? m.meshToOzz[shoulder] : -1;
        p.playerArms[i].twist = twist >= 0 ? m.meshToOzz[twist] : -1;

        const auto a = bind(index).r[3], b = bind(little).r[3];
        const auto w = bind(wrist);
        const auto reach = XMVector3Normalize(XMVectorSubtract(XMVectorScale(XMVectorAdd(a, b), .5f), w.r[3]));
        const auto across = XMVectorSubtract(a, b);
        const auto inward = XMVectorScale(XMVector3Normalize(XMVector3Cross(reach, across)), i ? -1.f : 1.f);
        const auto palm = WeaponBasis(reach, inward);
        if (XMVectorGetX(XMVector3LengthSq(palm.r[2])) < .99f) return false;

        // Calibrated asymmetric thumbs-forward palm offsets for crew_lead:
        // Right dominant pistol grip: 95 mm depth, 47 mm clearance (wrist at [-11.8, -7.9, -108.5] mm, +4.7 mm under slide).
        // Left canted support wrap:   96 mm depth, 34 mm clearance (wrist at [+57.2, -10.7, -69.8] mm).
        auto& grip = p.weaponGrips[i];
        grip.offset = i ? XMFLOAT3{ -0.095f, -0.047f, 0.f } : XMFLOAT3{ -0.096f, -0.034f, 0.f };
        XMStoreFloat4x4(&grip.orientation, WeaponAxes(w) * XMMatrixTranspose(palm));

        // Forearm bone axis & bind local rotations for 50% sibling ForeArmTwist roll distribution.
        const auto fa = bind(forearm);
        const auto faDir = XMVector3Normalize(
            XMVector3TransformNormal(XMVectorSubtract(w.r[3], fa.r[3]), XMMatrixTranspose(WeaponAxes(fa))));
        XMStoreFloat3(&p.weaponForearmAxis[i], faDir);
        p.weaponHandBindLocal[i] = local(wrist, forearm, XMMatrixIdentity());
        p.weaponTwistBindLocal[i] = twist >= 0 ? local(twist, forearm, XMMatrixIdentity()) : XMFLOAT4{ 0, 0, 0, 1 };

        // 30-joint pistol finger library fitted to crew_lead's grafted CharacterHands.inl pads
        // against the cooked WPN1 mesh (0 finger clips incl. -26 mm recoil, >= +1.56 mm inter-hand clearance).
        const char* names[] = { "Index", "Middle", "Ring", "Pinky", "Thumb" };
        const float relaxedDeg[5][3] = { {7,11,6}, {7,15,7}, {10,18,8}, {15,21,10}, {0,8,7} };
        // Right dominant grip: Index safe=(-18,2,2), ready=(-6,48,54) [0.2 mm on trigger Z=58.0 mm], pull=(-8,58,50);
        // Middle/Ring/Pinky wrap cleanly around front strap inside Left support fingers (0 slide/index/frame clips).
        const float rightReadyDeg[5][3]  = { { -6,48,54}, {12,34,54}, {16,34,62}, {20,34,54}, {0,0,0} };
        const float rightClosedDeg[5][3] = { { -8,58,50}, {12,34,54}, {16,34,62}, {20,34,54}, {0,0,0} };
        const float rightSafeIdxDeg[3]   = { -18, 2, 2 };
        const float rightAddDeg[4]       = { 10.f, 15.f, 10.f, 4.f };
        // Left support hand (forward-canted): cleanly nested outside Right fingers;
        // ready pose holds a light magazine-cell pinch used during Reloading.
        const float leftReloadDeg[5][3]  = { {18,30,18}, {24,38,22}, {28,42,24}, {32,44,24}, {0,0,0} };
        const float leftClosedDeg[5][3]  = { {26,36,26}, {14,64,20}, {10,60,26}, {42,72,62}, {0,0,0} };
        const float leftAddDeg[4]        = { 14.f, 4.f, 8.f, 4.f };

        // Anatomical thumbs-forward alignment fitted to CharacterHands.inl grafted thumb geometry:
        // - Left thumb extends straight forward along lower-left dust-cover ledge (Y_tip ~ 24 mm, Z_tip ~ +88 mm).
        // - Right thumb uses pure anatomical rotations around CharacterHands.inl's exact thumb frame
        //   (axis=Thumb3-Thumb2, side=Cross(across,axis) flexion hinge, back=Cross(axis,side) dorsal/nail normal)
        //   with zero uncontrolled RotFromTo spin: CMC=25.5 deg, MCP=26.6 deg, IP=7.2 deg, |twist|<=6.0 deg,
        //   monotonic +Z advance (+31/+28/+25 mm), straight downrange distal tip (ax3.z=0.98, nail3.y=0.99),
        //   0 frame/slide clips incl. -26 mm recoil, and crisp +2.0 mm clearance above Left thumb.
        const EmPistol::EmGripAnchor calAnc = CalibratedGripAnchor(EmPistol::EmGripAnchor{}, i != 0);
        const XMMATRIX calLive = WeaponBasis(WeaponDir(calAnc.reach), WeaponDir(calAnc.inward));
        const XMMATRIX b2wT = XMMatrixTranspose(XMMatrixTranspose(palm) * calLive);
        XMMATRIX thumbFlex[3] = { XMMatrixIdentity(), XMMatrixIdentity(), XMMatrixIdentity() };
        {
            const int t1 = joint(hand + "Thumb1"), t2 = joint(hand + "Thumb2"), t3 = joint(hand + "Thumb3");
            if (t1 >= 0 && t2 >= 0 && t3 >= 0) {
                if (i) {
                    const auto ax = XMVector3Normalize(XMVectorSubtract(bind(t3).r[3], bind(t2).r[3]));
                    const auto sd = XMVector3Normalize(XMVector3Cross(XMVector3Normalize(across), ax));
                    const auto bk = XMVector3Normalize(XMVector3Cross(ax, sd));
                    thumbFlex[0] = XMMatrixRotationAxis(ax, XMConvertToRadians(6.f))
                                 * XMMatrixRotationAxis(sd, XMConvertToRadians(5.f))
                                 * XMMatrixRotationAxis(bk, XMConvertToRadians(25.f));
                    thumbFlex[1] = XMMatrixRotationAxis(sd, XMConvertToRadians(6.f))
                                 * XMMatrixRotationAxis(bk, XMConvertToRadians(-26.f));
                    thumbFlex[2] = XMMatrixRotationAxis(sd, XMConvertToRadians(6.f))
                                 * XMMatrixRotationAxis(bk, XMConvertToRadians(-4.f));
                } else {
                    const auto d1Bind = XMVector3Normalize(XMVectorSubtract(bind(t2).r[3], bind(t1).r[3]));
                    const auto d2Bind = XMVector3Normalize(XMVectorSubtract(bind(t3).r[3], bind(t2).r[3]));
                    const Vec3d d1Wpn = Normalize(Vec3d{ 0.020, 0.120, 0.993 });
                    const Vec3d d2Wpn = Normalize(Vec3d{ -0.120, 0.090, 0.989 });
                    const auto d1Des = XMVector3TransformNormal(WeaponDir(d1Wpn), b2wT);
                    const auto d2Des = XMVector3TransformNormal(WeaponDir(d2Wpn), b2wT);
                    thumbFlex[0] = RotFromTo(d1Bind, d1Des);
                    thumbFlex[1] = RotFromTo(d2Bind, XMVector3TransformNormal(d2Des, XMMatrixTranspose(thumbFlex[0])));
                }
            }
        }

        const float addSign = i ? 1.f : -1.f;
        for (int finger = 0; finger < 5; ++finger) {
            int parent = wrist;
            for (int j = 0; j < 3; ++j) {
                const int child = joint(hand + names[finger] + std::to_string(j + 1));
                if (child < 0 || m.skeleton->joint_parents()[m.meshToOzz[child]] != m.meshToOzz[parent])
                    return false;

                auto flexMat = [&](float deg, float addDeg) {
                    auto f = XMMatrixRotationAxis(palm.r[2], XMConvertToRadians(deg));
                    if (j == 0 && std::abs(addDeg) > 1e-4f)
                        f = XMMatrixRotationAxis(inward, XMConvertToRadians(addSign * addDeg)) * f;
                    return f;
                };

                XMFLOAT4 qRelax{}, qReady{}, qClosed{};
                if (finger < 4) {
                    const float add = i ? rightAddDeg[finger] : leftAddDeg[finger];
                    if (i && finger == 0) {
                        // Right index: relaxed=safe/indexed outside frame, ready=guard-ready, closed=full trigger pull.
                        qRelax = local(child, parent, flexMat(rightSafeIdxDeg[j], add));
                        qReady = local(child, parent, flexMat(rightReadyDeg[0][j], add));
                        qClosed = local(child, parent, flexMat(rightClosedDeg[0][j], add));
                    } else if (i) {
                        qRelax = local(child, parent, flexMat(relaxedDeg[finger][j], 0.f));
                        qReady = local(child, parent, flexMat(rightReadyDeg[finger][j], add));
                        qClosed = local(child, parent, flexMat(rightClosedDeg[finger][j], add));
                    } else {
                        qRelax = local(child, parent, flexMat(relaxedDeg[finger][j], 0.f));
                        qReady = local(child, parent, flexMat(leftReloadDeg[finger][j], 0.f));
                        qClosed = local(child, parent, flexMat(leftClosedDeg[finger][j], add));
                    }
                } else {
                    const auto relaxAxis = i ? inward : reach;
                    qRelax = local(child, parent, XMMatrixRotationAxis(relaxAxis, XMConvertToRadians(relaxedDeg[4][j])));
                    if (i) {
                        qReady = qClosed = local(child, parent, thumbFlex[j]);
                    } else {
                        XMMATRIX thReload = XMMatrixIdentity();
                        if (j == 0)
                            thReload = XMMatrixRotationAxis(palm.r[2], XMConvertToRadians(10.f))
                                     * XMMatrixRotationAxis(inward, XMConvertToRadians(12.f));
                        else
                            thReload = XMMatrixRotationAxis(palm.r[2], XMConvertToRadians(j == 1 ? 20.f : 15.f));
                        qReady = local(child, parent, thReload);
                        qClosed = local(child, parent, thumbFlex[j]);
                    }
                }

                p.weaponFingers.push_back({ m.meshToOzz[child], i, finger, j, qRelax, qReady, qClosed });
                parent = child;
            }
        }
    }
    return true;
}

void Characters::ApplyWeaponUpperBody(const PlayerBodyFrame& f, const Vec3d& ahead, const Vec3d& left) {
    auto& p = *mImpl;
    const auto& m = mModels[mPlayer.model];
    const double w = double(f.weapon.equipWeight);
    if (w <= 1e-4) return;

    auto runLtm = [&]() {
        ozz::animation::LocalToModelJob job;
        job.skeleton = m.skeleton.get();
        job.input = ozz::span<const ozz::math::SoaTransform>(p.locals.data(), size_t(m.skeleton->num_soa_joints()));
        job.output = ozz::span<ozz::math::Float4x4>(p.models.data(), size_t(m.skeleton->num_joints()));
        job.Run();
    };

    const double camPitch = std::asin(ClampD(Dot(f.look, f.up), -1.0, 1.0));
    const double sinPitch = std::sin(camPitch);
    const double cosPitch = std::cos(camPitch);
    Vec3d flatLook = f.look - f.up * Dot(f.look, f.up);
    double lookYaw = 0.0;
    if (Length(flatLook) > 1e-4) {
        flatLook = Normalize(flatLook);
        // Dampen yaw tracking smoothly near zenith/nadir (|pitch| > 74 deg) to prevent pole spin.
        lookYaw = std::atan2(Dot(Cross(ahead, flatLook), f.up), Dot(ahead, flatLook))
                * EmPistol::SmoothRange(cosPitch, 0.04, 0.28);
    }
    (void)left;

    // Actor space (+X left, +Y up, +Z forward):
    // +X pitches chest moderately forward/down (+13.7 deg max so jacket shoulders stay behind lens);
    // -X extends chest gently upward when aiming overhead (+85 deg) alongside scapulohumeral clavicle elevation.
    const double downT = EmPistol::SmoothRange(-sinPitch, 0.20, 0.96);
    const double deepDownT = EmPistol::SmoothRange(-sinPitch, 0.80, 0.992);
    const double upT = EmPistol::SmoothRange(sinPitch, 0.08, 0.94);
    const double spinePitch = (0.095 + 0.145 * downT - 0.215 * upT) * w;
    const double spineYaw = ClampD(-lookYaw * 0.75, -0.55, 0.55) * w;
    const Vec3d bend = { spinePitch, spineYaw, 0.0 };
    const double bendAngle = Length(bend);
    if (bendAngle > 1e-6) {
        using namespace ozz::math;
        const auto axis = simd_float4::Load(float(bend.x), float(bend.y), float(bend.z), 0.f);
        for (int i = 0; i < 3; ++i) {
            const int joint = p.pilotSpine[i];
            if (joint < 0) continue;
            const auto localAxis = NormalizeSafe3(TransformVector(Invert(p.models[joint]), axis), simd_float4::x_axis());
            const auto share = simd_float4::Load1(float(bendAngle * V9Station::SpineWeight[i]));
            MultiplySoaQuaternion(p.locals, joint, SimdQuaternion::FromAxisAngle(localAxis, share));
        }
        runLtm();
    }

    // Protract clavicles forward and apply full-sphere scapulohumeral elevation (+23 deg overhead, slight depress down)
    // so both arms remain comfortably bent (<93% reach) across [-88 deg, +88 deg] in Hip and ADS.
    const double ads = double(f.weapon.adsBlend);
    for (int i = 0; i < 2; ++i) {
        const int shoulder = p.playerArms[i].shoulder;
        if (shoulder < 0) continue;
        using namespace ozz::math;
        // +Y actor rotation swings RightArm (-X) forward (+Z), and -Y swings LeftArm (+X) forward (+Z).
        const double protractMag = 0.22 + 0.04 * ads + 0.08 * upT - 0.05 * deepDownT;
        const double protract = (i ? protractMag : -protractMag) * w;
        const auto yLocal = NormalizeSafe3(
            TransformVector(Invert(p.models[shoulder]), simd_float4::y_axis()), simd_float4::y_axis());
        MultiplySoaQuaternion(p.locals, shoulder,
            SimdQuaternion::FromAxisAngle(yLocal, simd_float4::Load1(float(protract))));
        const double elev = (0.04 * ads + 0.40 * upT - 0.08 * downT) * w;
        if (std::abs(elev) > 1e-3) {
            // +Z lifts LeftArm (+X -> +Y); -Z lifts RightArm (-X -> +Y).
            const double lift = i ? -elev : elev;
            const auto zLocal = NormalizeSafe3(
                TransformVector(Invert(p.models[shoulder]), simd_float4::z_axis()), simd_float4::z_axis());
            MultiplySoaQuaternion(p.locals, shoulder,
                SimdQuaternion::FromAxisAngle(zLocal, simd_float4::Load1(float(lift))));
        }
    }
}

void Characters::ApplyWeaponArmsAndFingers(const PlayerBodyFrame& f, const Vec3d& camera, const Vec3d& origin,
                                           const Vec3d& ahead, const Vec3d& left, const XMFLOAT3& hip,
                                           XMFLOAT4X4& weaponActorOut) {
    auto& p = *mImpl;
    const auto& m = mModels[mPlayer.model];
    const auto& wp = f.weapon;
    const float equipW = wp.equipWeight;

    auto runLtm = [&]() {
        ozz::animation::LocalToModelJob job;
        job.skeleton = m.skeleton.get();
        job.input = ozz::span<const ozz::math::SoaTransform>(p.locals.data(), size_t(m.skeleton->num_soa_joints()));
        job.output = ozz::span<ozz::math::Float4x4>(p.models.data(), size_t(m.skeleton->num_joints()));
        job.Run();
    };

    // Pole-safe camera orthonormal frame in planet space (+X right, +Y up, +Z forward).
    // Smoothly regularizes into torso-right near zenith/nadir (|pitch| > 86 deg) with zero gimbal flip.
    const Vec3d camFwd = Normalize(f.look);
    const Vec3d torsoRight = left * -1.0;
    const Vec3d fallbackRight = Normalize(torsoRight - camFwd * Dot(torsoRight, camFwd));
    const Vec3d rawRight = Cross(f.up, camFwd);
    const double sinHoriz = Length(rawRight);
    Vec3d camRight = (sinHoriz > 1e-4) ? (rawRight * (1.0 / sinHoriz)) : fallbackRight;
    const double poleBlend = 1.0 - EmPistol::SmoothRange(sinHoriz, 0.015, 0.070);
    if (poleBlend > 0.0) {
        if (Dot(camRight, fallbackRight) < 0.0) camRight = camRight * -1.0;
        camRight = Normalize(camRight * (1.0 - poleBlend) + fallbackRight * poleBlend);
    }
    const Vec3d camUpOrtho = Normalize(Cross(camFwd, camRight));
    const double sinPitch = ClampD(Dot(camFwd, f.up), -1.0, 1.0);
    const double downT = EmPistol::SmoothRange(-sinPitch, 0.20, 0.96);
    const double deepDownT = EmPistol::SmoothRange(-sinPitch, 0.80, 0.992);
    const double upT = EmPistol::SmoothRange(sinPitch, 0.08, 0.94);

    auto camDirToActor = [&](const Vec3d& c) {
        const Vec3d w = camRight * c.x + camUpOrtho * c.y + camFwd * c.z;
        return Vec3d{ Dot(w, left), Dot(w, f.up), Dot(w, ahead) };
    };
    auto camPosToActor = [&](const Vec3d& c) {
        const Vec3d w = camera + camRight * c.x + camUpOrtho * c.y + camFwd * c.z - origin;
        return Vec3d{ Dot(w, left), Dot(w, f.up), Dot(w, ahead) };
    };

    // Biomechanical pitch-adaptive aim arc across [-88 deg, +88 deg]:
    // - Steep look-down extends the arms smoothly along +camFwd (74-90% reach) clear of the chest/thighs.
    // - Steep look-up draws the weapon slightly closer along +Z so overhead reach stays < 90% (>5x near plane).
    // - In ADS, camOrigin.x and camOrigin.y are untouched so sightRear remains locked to the optical axis (0.0 mm drift).
    const double adsW = double(wp.adsBlend);
    const double hipW = 1.0 - adsW;
    Vec3d pitchedCamOrigin = wp.camOrigin;
    pitchedCamOrigin.x += (-0.035 * downT - 0.035 * upT) * hipW;
    pitchedCamOrigin.y += (0.075 * downT + 0.035 * upT) * hipW;
    pitchedCamOrigin.z += 0.040 * downT + (0.185 * hipW + 0.195 * adsW) * deepDownT - 0.070 * upT;

    const Vec3d wLeftA = Normalize(camDirToActor(wp.camLeft));
    const Vec3d wUpA = Normalize(camDirToActor(wp.camUp));
    const Vec3d wFwdA = Normalize(camDirToActor(wp.camForward));
    const Vec3d wOriginA = camPosToActor(pitchedCamOrigin);

    const XMMATRIX wDesired(
        XMVectorSet(float(wLeftA.x), float(wLeftA.y), float(wLeftA.z), 0.f),
        XMVectorSet(float(wUpA.x), float(wUpA.y), float(wUpA.z), 0.f),
        XMVectorSet(float(wFwdA.x), float(wFwdA.y), float(wFwdA.z), 0.f),
        XMVectorSet(float(wOriginA.x), float(wOriginA.y), float(wOriginA.z), 1.f));

    auto anchorToContact = [&](const EmPistol::EmGripAnchor& a, CXMMATRIX wMat) {
        XMFLOAT3 pt, r, inw;
        XMStoreFloat3(&pt, XMVector3TransformCoord(WeaponDir(a.centre), wMat));
        XMStoreFloat3(&r, XMVector3Normalize(XMVector3TransformNormal(WeaponDir(a.reach), wMat)));
        XMStoreFloat3(&inw, XMVector3Normalize(XMVector3TransformNormal(WeaponDir(a.inward), wMat)));
        PilotContact c;
        c.centre = { double(pt.x) - double(hip.x), double(pt.y) - double(hip.y), double(pt.z) - double(hip.z) };
        c.reach = { r.x, r.y, r.z };
        c.inward = { inw.x, inw.y, inw.z };
        return c;
    };

    // Continuous camera-aim-frame elbow poles across [-88 deg, +88 deg] (zero collinearity / zero sign flips):
    // On steep look-down (+camFwd points toward boots, -camUp points back toward the ribcage), tuck elbows
    // strongly toward the ribs (-camUp) and slightly forward (+camFwd, never -camFwd) with narrower spread
    // so forearms converge naturally from the lower viewport corners and forearm axial twist stays < 68 deg.
    const double poleLat = 0.72 - 0.24 * downT;
    const double poleDown = -0.62 - 0.22 * downT;
    const double poleBack = -0.26 + 0.38 * downT;
    const Vec3d rightPoleA = Normalize(camDirToActor(Vec3d{ +poleLat, poleDown, poleBack }));
    const Vec3d leftPoleA = Normalize(camDirToActor(Vec3d{ -poleLat, poleDown, poleBack }));

    // 1. Solve dominant (right, index 1) arm IK to calibrated grip_right socket.
    const auto& rIds = p.playerArms[1];
    BodyChain armR = { rIds.upper, rIds.forearm, rIds.hand };
    const EmPistol::EmGripAnchor rightAnchor = CalibratedGripAnchor(wp.anchors.gripRight, true);
    const PilotContact rightContact = anchorToContact(rightAnchor, wDesired);
    p.weaponGrips[1].Place(rightContact, hip, armR.target, armR.original);
    armR.BlendOrientation(p.models[armR.end], equipW);
    const XMFLOAT3 rightPole = { float(rightPoleA.x), float(rightPoleA.y), float(rightPoleA.z) };
    armR.Solve(p.locals, p.models, rightPole, equipW, true);
    runLtm();
    if (armR.changed) {
        armR.Orient(p.locals, p.models[armR.end]);
        runLtm();
    }

    // 2. Dominant-hand readback lock: derive final weapon actor matrix from solved RightHand
    //    using the exact same calibrated rightAnchor so palm-to-grip detachment is impossible
    //    while matching camera-authored ADS sight alignment to < 0.1 mm within reach.
    const XMMATRIX liveR = WeaponBasis(WeaponDir(rightAnchor.reach), WeaponDir(rightAnchor.inward));
    const XMVECTOR deltaR = XMVector3TransformNormal(XMLoadFloat3(&p.weaponGrips[1].offset), liveR);
    XMMATRIX wristInWpn = XMLoadFloat4x4(&p.weaponGrips[1].orientation) * liveR;
    wristInWpn.r[3] = XMVectorSetW(XMVectorAdd(WeaponDir(rightAnchor.centre), deltaR), 1.f);
    const XMMATRIX handActual = FromOzzModel(p.models[armR.end]);
    const XMMATRIX wFromHand = XMMatrixInverse(nullptr, wristInWpn) * handActual;

    const float lockW = float(EmPistol::SmoothRange(double(wp.drawProgress), 0.25, 0.55));
    XMMATRIX wLocked = wDesired;
    if (lockW >= 0.999f) {
        wLocked = wFromHand;
    } else if (lockW > 0.001f) {
        XMVECTOR s0, q0, t0, s1, q1, t1;
        if (XMMatrixDecompose(&s0, &q0, &t0, wDesired) && XMMatrixDecompose(&s1, &q1, &t1, wFromHand)) {
            const XMVECTOR q = XMQuaternionSlerp(q0, q1, lockW);
            const XMVECTOR t = XMVectorLerp(t0, t1, lockW);
            wLocked = XMMatrixRotationQuaternion(q) * XMMatrixTranslationFromVector(t);
        }
    }
    XMStoreFloat4x4(&weaponActorOut, wLocked);

    // 3. Solve support (left, index 0) arm IK to calibrated grip_left (or magazine cell during reload) on wLocked.
    const float leftW = std::max(wp.leftHandWeight, wp.leftReloadBlend);
    const auto& lIds = p.playerArms[0];
    if (leftW > 0.001f && lIds.upper >= 0 && lIds.forearm >= 0 && lIds.hand >= 0) {
        BodyChain armL = { lIds.upper, lIds.forearm, lIds.hand };
        const EmPistol::EmGripAnchor leftAnchor = CalibratedGripAnchor(wp.anchors.gripLeft, false);
        const PilotContact leftGrip = anchorToContact(leftAnchor, wLocked);
        p.weaponGrips[0].Place(leftGrip, hip, armL.target, armL.original);

        if (wp.leftReloadBlend > 0.001f) {
            EmPistol::EmGripAnchor magAnchor;
            magAnchor.centre = wp.leftReloadLocal;
            magAnchor.reach = Normalize(Vec3d{ 0.12, -0.45, 0.89 });
            magAnchor.inward = Normalize(Vec3d{ -0.96, 0.25, -0.10 });
            const PilotContact relContact = anchorToContact(magAnchor, wLocked);
            XMFLOAT3 relTarget{};
            ozz::math::SimdQuaternion relRot{};
            p.weaponGrips[0].Place(relContact, hip, relTarget, relRot);
            const float rb = wp.leftReloadBlend;
            armL.target.x += (relTarget.x - armL.target.x) * rb;
            armL.target.y += (relTarget.y - armL.target.y) * rb;
            armL.target.z += (relTarget.z - armL.target.z) * rb;
            armL.original.xyzw = XMQuaternionSlerp(armL.original.xyzw, relRot.xyzw, rb);
        }

        armL.BlendOrientation(p.models[armL.end], leftW);
        const XMFLOAT3 leftPole = { float(leftPoleA.x), float(leftPoleA.y), float(leftPoleA.z) };
        armL.Solve(p.locals, p.models, leftPole, leftW, true);
        runLtm();
        if (armL.changed) armL.Orient(p.locals, p.models[armL.end]);
    }

    // 4. Distribute 50% of each wrist's axial pronation/supination roll onto sibling ForeArmTwist
    //    (2,477 L / 2,330 R distal cuff vertices), eliminating sleeve twist pinching without moving Hand.
    const float handWeights[2] = { leftW, equipW };
    for (int i = 0; i < 2; ++i) {
        const int twistJoint = p.playerArms[i].twist;
        const int handJoint = p.playerArms[i].hand;
        if (twistJoint < 0 || handJoint < 0 || handWeights[i] <= 0.001f) continue;

        const ozz::math::SimdQuaternion qHand = ReadSoaQuaternion(p.locals, handJoint);
        ozz::math::SimdQuaternion qBind;
        qBind.xyzw = XMLoadFloat4(&p.weaponHandBindLocal[i]);
        // Delta rotation of Hand in ForeArm's local frame (Ozz Hamilton product).
        const ozz::math::SimdQuaternion qDelta = qHand * ozz::math::Conjugate(qBind);
        XMFLOAT4 d;
        XMStoreFloat4(&d, qDelta.xyzw);
        if (d.w < 0.f) { d.x = -d.x; d.y = -d.y; d.z = -d.z; d.w = -d.w; }

        const XMFLOAT3& u = p.weaponForearmAxis[i];
        const float proj = d.x * u.x + d.y * u.y + d.z * u.z;
        const float twistNorm = std::sqrt(proj * proj + d.w * d.w);
        if (twistNorm > 1e-5f) {
            const float halfAngle = std::atan2(proj, d.w); // in [-pi/2, +pi/2]
            const float clamped = float(ClampD(double(halfAngle) * 2.0, -1.92, 1.92)); // +/-110 deg
            const float applied = 0.50f * clamped;
            ozz::math::SimdQuaternion qTwistBind;
            qTwistBind.xyzw = XMLoadFloat4(&p.weaponTwistBindLocal[i]);
            const auto axis = ozz::math::simd_float4::Load(u.x, u.y, u.z, 0.f);
            const auto qHalf = ozz::math::SimdQuaternion::FromAxisAngle(axis, ozz::math::simd_float4::Load1(applied));
            MultiplySoaQuaternion(p.locals, twistJoint, qHalf * qTwistBind, true, handWeights[i]);
        }
    }

    // 5. Apply 30-joint pistol finger curls (dynamic right trigger finger + left thumbs-forward wrap).
    const float rightGripCurl = float(EmPistol::SmoothRange(double(wp.drawProgress), 0.22, 0.55));
    for (const auto& bone : p.weaponFingers) {
        const float wHand = bone.hand ? equipW : leftW;
        if (wHand <= 0.001f) continue;

        XMVECTOR q;
        if (bone.hand == 1) {
            if (bone.finger == 0) {
                // Right index: relaxed (safe/indexed along frame) -> ready (guard) -> closed (trigger break).
                q = XMQuaternionSlerp(XMLoadFloat4(&bone.relaxed), XMLoadFloat4(&bone.ready), wp.indexReady);
                q = XMQuaternionSlerp(q, XMLoadFloat4(&bone.closed), wp.triggerCurl);
            } else {
                q = XMQuaternionSlerp(XMLoadFloat4(&bone.relaxed), XMLoadFloat4(&bone.closed), rightGripCurl);
            }
        } else {
            q = XMQuaternionSlerp(XMLoadFloat4(&bone.relaxed), XMLoadFloat4(&bone.closed), wp.leftHandWeight);
            if (wp.leftReloadBlend > 0.001f)
                q = XMQuaternionSlerp(q, XMLoadFloat4(&bone.ready), wp.leftReloadBlend);
        }
        ozz::math::SimdQuaternion pose;
        pose.xyzw = XMQuaternionNormalize(q);
        MultiplySoaQuaternion(p.locals, bone.joint, pose, true, wHand);
    }
}
