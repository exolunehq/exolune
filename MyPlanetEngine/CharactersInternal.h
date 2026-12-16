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
    struct Arm { int upper=-1, forearm=-1, hand=-1; } playerArms[2];
    int pilotSpine[3]={-1,-1,-1};
    std::vector<RestVertex> playerSoles[2];
    struct ContactFit {
        DirectX::XMFLOAT3 offset;
        DirectX::XMFLOAT4X4 orientation;
        void Place(const PilotContact&,const DirectX::XMFLOAT3&,DirectX::XMFLOAT3&,ozz::math::SimdQuaternion&) const;
        void Reach(const PilotContact&,const DirectX::XMFLOAT3&,int,double,
                   DirectX::XMFLOAT3&,ozz::math::SimdQuaternion&) const;
        void Transfer(const DirectX::XMFLOAT3&,int,double,DirectX::XMFLOAT3&,ozz::math::SimdQuaternion&) const;
    } grips[2],pedals[2];
    struct FingerPose {
        int joint,hand,finger,segment;
        DirectX::XMFLOAT4 relaxed,open,closed;
        ozz::math::SimdQuaternion Sample(double grasp) const;
    };
    std::vector<FingerPose> pilotFingers;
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

} // namespace CharactersDetail
