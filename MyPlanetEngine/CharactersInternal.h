// CharactersInternal.h - Shared ozz-animation runtime storage and helpers for Characters modules.
#pragma once
#include "Characters.h"
#include <algorithm>
#include <memory>
#include <vector>

#include "ozz/animation/runtime/animation.h"
#include "ozz/animation/runtime/blending_job.h"
#include "ozz/animation/runtime/ik_aim_job.h"
#include "ozz/animation/runtime/ik_two_bone_job.h"
#include "ozz/animation/runtime/local_to_model_job.h"
#include "ozz/animation/runtime/sampling_job.h"
#include "ozz/animation/runtime/skeleton.h"
#include "ozz/base/containers/vector.h"
#include "ozz/base/maths/simd_math.h"
#include "ozz/base/maths/simd_quaternion.h"
#include "ozz/base/maths/soa_transform.h"

struct Characters::Impl {
    std::vector<std::unique_ptr<ozz::animation::SamplingJob::Context>> contexts;
    std::vector<std::unique_ptr<ozz::animation::SamplingJob::Context>> idleContexts;
    std::unique_ptr<ozz::animation::SamplingJob::Context> playerIdle,playerWalk,playerSit;
    ozz::vector<ozz::math::SoaTransform> playerSeated;
    struct Arm { int upper=-1, forearm=-1, hand=-1, shoulder=-1, twist=-1; } playerArms[2];
    int pilotSpine[3]={-1,-1,-1};
    void LevelBoot(const Model& m,int side,float heading,float pitch,float weight);
    struct ContactFit {
        DirectX::XMFLOAT3 offset;
        DirectX::XMFLOAT4X4 orientation;
        void Place(const PilotContact&,const DirectX::XMFLOAT3&,DirectX::XMFLOAT3&,ozz::math::SimdQuaternion&) const;
        void Reach(const PilotContact&,const DirectX::XMFLOAT3&,int,double,
                   DirectX::XMFLOAT3&,ozz::math::SimdQuaternion&) const;
        void Transfer(const DirectX::XMFLOAT3&,int,double,DirectX::XMFLOAT3&,ozz::math::SimdQuaternion&) const;
    } grips[2],pedals[2],weaponGrips[2];
    struct FingerPose {
        int joint,hand,finger,segment;
        DirectX::XMFLOAT4 relaxed,open,closed;
        ozz::math::SimdQuaternion Sample(double grasp) const;
    };
    std::vector<FingerPose> pilotFingers;
    struct WeaponFingerPose {
        int joint,hand,finger,segment;
        DirectX::XMFLOAT4 relaxed,ready,closed;
    };
    std::vector<WeaponFingerPose> weaponFingers;
    DirectX::XMFLOAT3 weaponForearmAxis[2]{};
    DirectX::XMFLOAT4 weaponHandBindLocal[2]{};
    DirectX::XMFLOAT4 weaponTwistBindLocal[2]{};
    // Centres of the swept finger sections in the owning bone's local frame.
    DirectX::XMFLOAT3 fingerCentres[2][5][4]{};
    bool fittedFingers=false;
    ozz::vector<ozz::math::SoaTransform> locals;
    ozz::vector<ozz::math::SoaTransform> localsA;
    ozz::vector<ozz::math::SoaTransform> localsB;
    ozz::vector<ozz::math::Float4x4> models;
};

namespace CharactersDetail {

inline double ClampD(double v, double lo, double hi) {
    return std::min(std::max(v, lo), hi);
}

inline ozz::math::Float4x4 LoadColumnMajor(const float m[16]) {
    ozz::math::Float4x4 out;
    out.cols[0] = ozz::math::simd_float4::LoadPtrU(m + 0);
    out.cols[1] = ozz::math::simd_float4::LoadPtrU(m + 4);
    out.cols[2] = ozz::math::simd_float4::LoadPtrU(m + 8);
    out.cols[3] = ozz::math::simd_float4::LoadPtrU(m + 12);
    return out;
}

inline void StoreColumnMajor(const ozz::math::Float4x4& in, float out[16]) {
    ozz::math::StorePtrU(in.cols[0], out + 0);
    ozz::math::StorePtrU(in.cols[1], out + 4);
    ozz::math::StorePtrU(in.cols[2], out + 8);
    ozz::math::StorePtrU(in.cols[3], out + 12);
}

inline void MultiplySoaQuaternion(ozz::vector<ozz::math::SoaTransform>& locals, int joint,
                                  const ozz::math::SimdQuaternion& corr,bool absolute=false,float weight=1.f) {
    if (joint < 0) return;
    ozz::math::SoaQuaternion& r = locals[size_t(joint / 4)].rotation;
    const int lane = joint & 3;
    float qx[4], qy[4], qz[4], qw[4];
    ozz::math::StorePtrU(r.x, qx);
    ozz::math::StorePtrU(r.y, qy);
    ozz::math::StorePtrU(r.z, qz);
    ozz::math::StorePtrU(r.w, qw);
    ozz::math::SimdQuaternion cur;
    cur.xyzw = ozz::math::simd_float4::Load(qx[lane], qy[lane], qz[lane], qw[lane]);
    ozz::math::SimdQuaternion next = absolute ? corr : cur * corr;
    if(weight<1.f)next.xyzw=DirectX::XMQuaternionSlerp(cur.xyzw,next.xyzw,weight);
    float out[4];
    ozz::math::StorePtrU(next.xyzw, out);
    qx[lane] = out[0]; qy[lane] = out[1]; qz[lane] = out[2]; qw[lane] = out[3];
    r.x = ozz::math::simd_float4::LoadPtrU(qx);
    r.y = ozz::math::simd_float4::LoadPtrU(qy);
    r.z = ozz::math::simd_float4::LoadPtrU(qz);
    r.w = ozz::math::simd_float4::LoadPtrU(qw);
}

inline ozz::math::SimdQuaternion ReadSoaQuaternion(const ozz::vector<ozz::math::SoaTransform>& locals, int joint) {
    ozz::math::SimdQuaternion out;
    out.xyzw = ozz::math::simd_float4::Load(0.f, 0.f, 0.f, 1.f);
    if (joint < 0) return out;
    const ozz::math::SoaQuaternion& r = locals[size_t(joint / 4)].rotation;
    const int lane = joint & 3;
    float qx[4], qy[4], qz[4], qw[4];
    ozz::math::StorePtrU(r.x, qx);
    ozz::math::StorePtrU(r.y, qy);
    ozz::math::StorePtrU(r.z, qz);
    ozz::math::StorePtrU(r.w, qw);
    out.xyzw = ozz::math::simd_float4::Load(qx[lane], qy[lane], qz[lane], qw[lane]);
    return out;
}

// Keep the original skin shader's branch order, column convention and normalisation.
// The same joint can be referenced by thousands of vertices in both frame palettes.
inline DirectX::XMVECTOR BoneRotation(const float* c) {
    using namespace DirectX;
    const float trace = c[0] + c[5] + c[10];
    auto scale = [](float t) { return 2.f * std::sqrt(std::max(t, 1.e-12f)); };
    XMVECTOR q;
    if (trace > 0.f) {
        const float s = scale(trace + 1.f);
        q = XMVectorSet((c[6]-c[9])/s, (c[8]-c[2])/s, (c[1]-c[4])/s, .25f*s);
    } else if (c[0] > c[5] && c[0] > c[10]) {
        const float s = scale(1.f + c[0] - c[5] - c[10]);
        q = XMVectorSet(.25f*s, (c[4]+c[1])/s, (c[8]+c[2])/s, (c[6]-c[9])/s);
    } else if (c[5] > c[10]) {
        const float s = scale(1.f + c[5] - c[0] - c[10]);
        q = XMVectorSet((c[4]+c[1])/s, .25f*s, (c[9]+c[6])/s, (c[8]-c[2])/s);
    } else {
        const float s = scale(1.f + c[10] - c[0] - c[5]);
        q = XMVectorSet((c[8]+c[2])/s, (c[9]+c[6])/s, .25f*s, (c[1]-c[4])/s);
    }
    return XMVector4Normalize(q);
}

inline DirectX::XMFLOAT3 JointPoint(const ozz::math::Float4x4& m) {
    float v[4];
    ozz::math::StorePtrU(m.cols[3], v);
    return { v[0], v[1], v[2] };
}

// Correct limb reach while retaining the authored world/model orientation of the boot or palm.
struct BodyChain {
    int start = -1, mid = -1, end = -1;
    DirectX::XMFLOAT3 target{};
    ozz::math::SimdQuaternion original{};
    bool changed = false;

    void BlendOrientation(const ozz::math::Float4x4& prior, float weight) {
        using namespace ozz::math;
        SimdFloat4 translation, scale, rotation;
        if (weight < 1.f && ToAffine(prior, &translation, &rotation, &scale))
            original.xyzw = DirectX::XMQuaternionSlerp(rotation, original.xyzw, weight);
    }

    void Solve(ozz::vector<ozz::math::SoaTransform>& locals,
               const ozz::vector<ozz::math::Float4x4>& models, const DirectX::XMFLOAT3& pole,
               float weight = 1.f, bool fixedOrientation = false, float soften = .985f) {
        using namespace ozz::math;
        ozz::animation::IKTwoBoneJob job;
        job.start_joint = &models[start]; job.mid_joint = &models[mid]; job.end_joint = &models[end];
        const auto upper = DirectX::XMVectorSubtract(job.mid_joint->cols[3], job.start_joint->cols[3]);
        const auto lower = DirectX::XMVectorSubtract(job.end_joint->cols[3], job.mid_joint->cols[3]);
        const auto normal = TransformVector(Invert(*job.mid_joint), Cross3(lower, upper));
        job.mid_axis = NormalizeSafe3(normal, simd_float4::x_axis());
        job.pole_vector = simd_float4::Load(pole.x, pole.y, pole.z, 0);
        job.weight = weight;
        job.target = simd_float4::Load(target.x, target.y, target.z, 0);
        job.soften = soften;
        ozz::math::SimdQuaternion first, second;
        job.start_joint_correction = &first; job.mid_joint_correction = &second;
        SimdFloat4 translation, scale;
        if ((!fixedOrientation && !ToAffine(models[end], &translation, &original.xyzw, &scale)) || !job.Run()) return;
        MultiplySoaQuaternion(locals, start, first);
        MultiplySoaQuaternion(locals, mid, second);
        changed = true;
    }

    void Orient(ozz::vector<ozz::math::SoaTransform>& locals, const ozz::math::Float4x4& extremity) const {
        using namespace ozz::math;
        SimdFloat4 translation, scale;
        SimdQuaternion rotated;
        if (changed && ToAffine(extremity, &translation, &rotated.xyzw, &scale))
            MultiplySoaQuaternion(locals, end, Conjugate(rotated) * original);
    }
};

} // namespace CharactersDetail
