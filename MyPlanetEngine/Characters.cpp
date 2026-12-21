// Characters.cpp - ozz-animation runtime evaluation + DX12 compute skinning and Forward HDR rendering.
#include "CharactersInternal.h"
#include "RoverMeshLayout.h"
#include "City.h"
#include "GpuHelpers.h"
#include <algorithm>
#include <cmath>
#include <cfloat>
#include <cstring>
#include <fstream>
#include <map>
#include <stdexcept>
#include <unordered_map>

#include "ozz/base/io/archive.h"
#include "ozz/base/io/stream.h"

using namespace DirectX;
using namespace CharactersDetail;
using Microsoft::WRL::ComPtr;

namespace {
struct Reader {
    std::ifstream file;
    explicit Reader(const std::wstring& path) : file(path, std::ios::binary) {
        if (!file) throw std::runtime_error("Character bank file missing.");
    }
    void bytes(void* p, size_t n) {
        if (n && !file.read(static_cast<char*>(p), n))
            throw std::runtime_error("Character bank file truncated.");
    }
    template <class T> T read() { T v = {}; bytes(&v, sizeof(v)); return v; }
    void magic(const char* expected) {
        char m[8]; bytes(m, 8);
        if (memcmp(m, expected, 8) != 0) throw std::runtime_error("Unsupported character bank format.");
    }
    void end() { if (file.peek() != EOF) throw std::runtime_error("Unexpected character bank trailing data."); }
};

std::string WideToUtf8(const std::wstring& w) {
    if (w.empty()) return {};
    const int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), int(w.size()), nullptr, 0, nullptr, nullptr);
    std::string s(size_t(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.c_str(), int(w.size()), &s[0], n, nullptr, nullptr);
    return s;
}

template <class T>
std::unique_ptr<T> LoadOzz(const std::wstring& path) {
    const std::string u8 = WideToUtf8(path);
    ozz::io::File file(u8.c_str(), "rb");
    if (!file.opened()) throw std::runtime_error("Missing ozz file: " + u8);
    ozz::io::IArchive archive(&file);
    if (!archive.TestTag<T>()) throw std::runtime_error("Invalid ozz archive tag: " + u8);
    auto obj = std::make_unique<T>();
    archive >> *obj;
    return obj;
}

inline float ClampF(float v, float lo, float hi) { return std::min(std::max(v, lo), hi); }

// Keep the original skin shader's branch order, column convention and normalisation.
// The same joint can be referenced by thousands of vertices in both frame palettes.
inline XMVECTOR BoneRotation(const float* c) {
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

inline Vec3d CityBendDouble(double x, double y, double z) {
    const double R = Characters::PlanetRadiusM;
    const double u = (x * x + y * y) / (R * R);
    return { x * (1.0 + z / R - 0.5 * u), y * (1.0 + z / R - 0.5 * u), z - 0.5 * u * (R + z) };
}

void AddSoaTranslation(ozz::vector<ozz::math::SoaTransform>& locals, int joint, float dx, float dy, float dz) {
    if (joint < 0) return;
    ozz::math::SoaFloat3& t = locals[size_t(joint / 4)].translation;
    const int lane = joint & 3;
    float tx[4], ty[4], tz[4];
    ozz::math::StorePtrU(t.x, tx);
    ozz::math::StorePtrU(t.y, ty);
    ozz::math::StorePtrU(t.z, tz);
    tx[lane] += dx;
    ty[lane] += dy;
    tz[lane] += dz;
    t.x = ozz::math::simd_float4::LoadPtrU(tx);
    t.y = ozz::math::simd_float4::LoadPtrU(ty);
    t.z = ozz::math::simd_float4::LoadPtrU(tz);
}
} // namespace

#include "CharacterTailor.inl"
#include "CharacterSuit.inl"

Characters::Characters() : mImpl(std::make_unique<Impl>()) {}
Characters::~Characters() = default;

XMMATRIX Characters::Shadow() const {
    return mFramePtr ? XMMatrixTranspose(XMLoadFloat4x4(&mFramePtr->shadow)) : XMMatrixIdentity();
}

XMFLOAT4 Characters::ShadowInfo() const {
    constexpr float texel = 1.f / ShadowSize;
    if (!HasShadow()) return { 0.f, texel, 0.f, 0.f };
    // The transposed orthographic map gives clip units per metre on each axis.
    // Cover a 10 cm reconstruction guard and two texels around the 3x3 filter.
    const XMMATRIX map = XMLoadFloat4x4(&mFramePtr->shadow);
    const float xy = XMVectorGetX(XMVector3Length(map.r[0]));
    const float z = XMVectorGetX(XMVector3Length(map.r[2]));
    return { 1.f, texel, .10f * xy + 4.f * texel, .10f * z };
}

void Characters::Initialize(ID3D12Device* device, ID3D12GraphicsCommandList* cmd, ID3D12DescriptorHeap* heap,
                            UINT baseDescriptor, const std::wstring& folder, DXGI_FORMAT hdrFormat,
                            DXGI_FORMAT sunFormat, DXGI_FORMAT velocityFormat, City& city) {
    const UINT stride = device->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);
    auto cpuAt = [&](UINT offset) {
        auto h = heap->GetCPUDescriptorHandleForHeapStart();
        h.ptr += SIZE_T(baseDescriptor + offset) * stride;
        return h;
    };
    auto gpuAt = [&](UINT offset) {
        auto h = heap->GetGPUDescriptorHandleForHeapStart();
        h.ptr += UINT64(baseDescriptor + offset) * stride;
        return h;
    };
    mShadowSrv = gpuAt(0);
    mTextureTable = gpuAt(1);

    // Always allocate and clear the shadow map and fallback texture so SRV descriptors stay valid even without a bank.
    CD3DX12_HEAP_PROPERTIES gpuHeap(D3D12_HEAP_TYPE_DEFAULT);
    D3D12_DESCRIPTOR_HEAP_DESC dsvDesc = { D3D12_DESCRIPTOR_HEAP_TYPE_DSV, 1, D3D12_DESCRIPTOR_HEAP_FLAG_NONE, 0 };
    Check(device->CreateDescriptorHeap(&dsvDesc, IID_PPV_ARGS(&mDsvHeap)), "Character DSV heap failed.");
    CD3DX12_CLEAR_VALUE shadowClear(DXGI_FORMAT_D32_FLOAT, 1.0f, 0);
    auto shadowDesc = CD3DX12_RESOURCE_DESC::Tex2D(DXGI_FORMAT_R32_TYPELESS, ShadowSize, ShadowSize, 1, 1, 1, 0,
                                                   D3D12_RESOURCE_FLAG_ALLOW_DEPTH_STENCIL);
    Check(device->CreateCommittedResource(&gpuHeap, D3D12_HEAP_FLAG_NONE, &shadowDesc, D3D12_RESOURCE_STATE_DEPTH_WRITE,
                                          &shadowClear, IID_PPV_ARGS(&mShadow)), "Character shadow map failed.");
    D3D12_DEPTH_STENCIL_VIEW_DESC dsvView = {};
    dsvView.Format = DXGI_FORMAT_D32_FLOAT;
    dsvView.ViewDimension = D3D12_DSV_DIMENSION_TEXTURE2D;
    device->CreateDepthStencilView(mShadow.Get(), &dsvView, mDsvHeap->GetCPUDescriptorHandleForHeapStart());
    cmd->ClearDepthStencilView(mDsvHeap->GetCPUDescriptorHandleForHeapStart(), D3D12_CLEAR_FLAG_DEPTH, 1.0f, 0, 0, nullptr);
    auto shadowBarrier = CD3DX12_RESOURCE_BARRIER::Transition(mShadow.Get(), D3D12_RESOURCE_STATE_DEPTH_WRITE,
                                                              D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
    cmd->ResourceBarrier(1, &shadowBarrier);
    mShadowReadable = true;

    D3D12_SHADER_RESOURCE_VIEW_DESC shadowSrvDesc = {};
    shadowSrvDesc.Format = DXGI_FORMAT_R32_FLOAT;
    shadowSrvDesc.ViewDimension = D3D12_SRV_DIMENSION_TEXTURE2D;
    shadowSrvDesc.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
    shadowSrvDesc.Texture2D.MipLevels = 1;
    device->CreateShaderResourceView(mShadow.Get(), &shadowSrvDesc, cpuAt(0));

    // 1x1 white fallback texture for unused descriptor table slots.
    {
        auto fbDesc = CD3DX12_RESOURCE_DESC::Tex2D(DXGI_FORMAT_R8G8B8A8_UNORM_SRGB, 1, 1, 1, 1);
        Check(device->CreateCommittedResource(&gpuHeap, D3D12_HEAP_FLAG_NONE, &fbDesc, D3D12_RESOURCE_STATE_COPY_DEST,
                                              nullptr, IID_PPV_ARGS(&mFallbackTex)), "Character fallback tex failed.");
        const uint8_t white[4] = { 255, 255, 255, 255 };
        auto stage = CreateBuffer(device, GetRequiredIntermediateSize(mFallbackTex.Get(), 0, 1),
                                  D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
        D3D12_SUBRESOURCE_DATA sub = { white, 4, 4 };
        UpdateSubresources(cmd, mFallbackTex.Get(), stage.Get(), 0, 0, 1, &sub);
        mUploads.push_back(stage);
        auto b = CD3DX12_RESOURCE_BARRIER::Transition(mFallbackTex.Get(), D3D12_RESOURCE_STATE_COPY_DEST,
                                                      D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
        cmd->ResourceBarrier(1, &b);
        D3D12_SHADER_RESOURCE_VIEW_DESC srv = {};
        srv.Format = DXGI_FORMAT_R8G8B8A8_UNORM_SRGB;
        srv.ViewDimension = D3D12_SRV_DIMENSION_TEXTURE2D;
        srv.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
        srv.Texture2D.MipLevels = 1;
        for (UINT i = 0; i < MaxTextures; ++i)
            device->CreateShaderResourceView(mFallbackTex.Get(), &srv, cpuAt(1 + i));
    }

    if (folder.empty()) return;

    // 1. Read CHR1 binary bank.
    Reader chr(folder + L"\\characters.bin");
    chr.magic("CHR1\0\0\0\0");
    const uint32_t version = chr.read<uint32_t>();
    if (version != 1) throw std::runtime_error("Unsupported CHR1 version.");
    const uint32_t modelCount = chr.read<uint32_t>();
    const uint32_t matCount = chr.read<uint32_t>();
    const uint32_t texCount = chr.read<uint32_t>();
    const uint32_t totalVerts = chr.read<uint32_t>();
    const uint32_t totalIndices = chr.read<uint32_t>();
    mJointCount = chr.read<uint32_t>();
    if (!modelCount || modelCount > 64 || !matCount || matCount > 512 || texCount > MaxTextures
        || !totalVerts || !totalIndices || (totalIndices % 3) || !mJointCount || mJointCount > 256)
        throw std::runtime_error("CHR1 header budget invalid.");

    mJointNames.resize(mJointCount);
    for (uint32_t j = 0; j < mJointCount; ++j) {
        char buf[64]; chr.bytes(buf, 64);
        if (!memchr(buf, 0, 64)) throw std::runtime_error("CHR1 joint name not null-terminated.");
        mJointNames[j] = buf;
    }

    // Upload cooked textures.
    mTextures.resize(texCount);
    for (uint32_t t = 0; t < texCount; ++t) {
        const uint32_t w = chr.read<uint32_t>(), h = chr.read<uint32_t>();
        const uint32_t mips = chr.read<uint32_t>(), fmt = chr.read<uint32_t>(), byteSize = chr.read<uint32_t>();
        if (!w || !h || w != h || (w & (w - 1)) || mips < 1 || mips > 12 || fmt > 2 || !byteSize)
            throw std::runtime_error("CHR1 texture header invalid.");
        std::vector<uint8_t> data(byteSize);
        chr.bytes(data.data(), byteSize);

        const DXGI_FORMAT dxgiFmt = fmt == 0 ? DXGI_FORMAT_R8G8B8A8_UNORM_SRGB
                                  : fmt == 1 ? DXGI_FORMAT_BC5_UNORM
                                             : DXGI_FORMAT_R8G8B8A8_UNORM;
        auto desc = CD3DX12_RESOURCE_DESC::Tex2D(dxgiFmt, w, h, 1, UINT16(mips));
        Check(device->CreateCommittedResource(&gpuHeap, D3D12_HEAP_FLAG_NONE, &desc, D3D12_RESOURCE_STATE_COPY_DEST,
                                              nullptr, IID_PPV_ARGS(&mTextures[t])), "Character texture alloc failed.");
        auto stage = CreateBuffer(device, GetRequiredIntermediateSize(mTextures[t].Get(), 0, mips),
                                  D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
        std::vector<D3D12_SUBRESOURCE_DATA> subs;
        size_t offset = 0;
        for (uint32_t m = 0; m < mips; ++m) {
            const uint32_t s = std::max(w >> m, 1u);
            if (fmt == 1) {
                const size_t blocks = std::max((s + 3u) / 4u, 1u);
                const size_t rowPitch = blocks * 16;
                const size_t slicePitch = blocks * blocks * 16;
                subs.push_back({ data.data() + offset, LONG_PTR(rowPitch), LONG_PTR(slicePitch) });
                offset += slicePitch;
            } else {
                const size_t rowPitch = size_t(s) * 4;
                const size_t slicePitch = rowPitch * s;
                subs.push_back({ data.data() + offset, LONG_PTR(rowPitch), LONG_PTR(slicePitch) });
                offset += slicePitch;
            }
        }
        if (offset != byteSize) throw std::runtime_error("CHR1 texture byte count mismatch.");
        UpdateSubresources(cmd, mTextures[t].Get(), stage.Get(), 0, 0, mips, subs.data());
        mUploads.push_back(stage);
        auto b = CD3DX12_RESOURCE_BARRIER::Transition(mTextures[t].Get(), D3D12_RESOURCE_STATE_COPY_DEST,
                                                      D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
        cmd->ResourceBarrier(1, &b);

        D3D12_SHADER_RESOURCE_VIEW_DESC srv = {};
        srv.Format = dxgiFmt;
        srv.ViewDimension = D3D12_SRV_DIMENSION_TEXTURE2D;
        srv.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
        srv.Texture2D.MipLevels = mips;
        device->CreateShaderResourceView(mTextures[t].Get(), &srv, cpuAt(1 + t));
    }

    std::vector<MaterialGpu> materials(matCount);
    chr.bytes(materials.data(), materials.size() * sizeof(MaterialGpu));

    mModels.resize(modelCount);
    const wchar_t* clipNames[ClipCount] = { L"idle", L"walk", L"talk", L"sit_idle", L"sit_talk", L"interact" };
    int maxOzzJoints = 0, maxOzzSoa = 0;
    for (uint32_t i = 0; i < modelCount; ++i) {
        Model& m = mModels[i];
        char nameBuf[64]; chr.bytes(nameBuf, 64);
        m.name = nameBuf;
        m.lo = chr.read<XMFLOAT3>();
        m.hi = chr.read<XMFLOAT3>();
        m.firstVertex = chr.read<uint32_t>();
        m.vertexCount = chr.read<uint32_t>();
        m.firstIndex = chr.read<uint32_t>();
        m.indexCount = chr.read<uint32_t>();
        m.invBind.resize(mJointCount);
        chr.bytes(m.invBind.data(), size_t(mJointCount) * sizeof(BoneMatrix));

        // Load per-archetype ozz skeleton and clips (slots 0..2 required; 3..5 optional furniture clips).
        m.skeleton = LoadOzz<ozz::animation::Skeleton>(folder + L"\\skel_" + std::to_wstring(i) + L".ozz");
        for (int c = 0; c < ClipCount; ++c) {
            const std::wstring clipPath = folder + L"\\anim_" + std::to_wstring(i) + L"_" + clipNames[c] + L".ozz";
            if (c < 3 || GetFileAttributesW(clipPath.c_str()) != INVALID_FILE_ATTRIBUTES)
                m.clips[c] = LoadOzz<ozz::animation::Animation>(clipPath);
        }

        std::unordered_map<std::string, int> ozzMap;
        const auto names = m.skeleton->joint_names();
        for (size_t j = 0; j < names.size(); ++j) ozzMap[names[j]] = int(j);
        m.meshToOzz.resize(mJointCount);
        for (uint32_t j = 0; j < mJointCount; ++j) {
            auto it = ozzMap.find(mJointNames[j]);
            if (it == ozzMap.end())
                throw std::runtime_error("Canonical joint missing in ozz skeleton: " + mJointNames[j]);
            m.meshToOzz[j] = it->second;
        }
        auto findOzz = [&](const char* name) {
            auto it = ozzMap.find(name);
            return it != ozzMap.end() ? it->second : -1;
        };
        m.ik.root   = findOzz("Root");
        m.ik.pelvis = findOzz("pelvis");
        m.ik.neck   = findOzz("neck_01");
        m.ik.head   = findOzz("head");
        m.ik.thighL = findOzz("thigh_l");
        m.ik.calfL  = findOzz("calf_l");
        m.ik.footL  = findOzz("foot_l");
        m.ik.thighR  = findOzz("thigh_r");
        m.ik.calfR   = findOzz("calf_r");
        m.ik.footR   = findOzz("foot_r");
        m.ik.eyelidL = findOzz("eyelid_upper_l");
        m.ik.eyelidR = findOzz("eyelid_upper_r");

        // The seated crowd and locomotion masters can have different rigs.
        m.seatedLegs = m.ik;
        if (m.seatedLegs.pelvis < 0) {
            auto& legs = m.seatedLegs;
            legs.pelvis = findOzz("mixamorig:Hips");
            legs.thighL = findOzz("mixamorig:LeftUpLeg");
            legs.calfL = findOzz("mixamorig:LeftLeg");
            legs.footL = findOzz("mixamorig:LeftFoot");
            legs.thighR = findOzz("mixamorig:RightUpLeg");
            legs.calfR = findOzz("mixamorig:RightLeg");
            legs.footR = findOzz("mixamorig:RightFoot");
        }

        maxOzzJoints = std::max(maxOzzJoints, m.skeleton->num_joints());
        maxOzzSoa = std::max(maxOzzSoa, m.skeleton->num_soa_joints());
    }

    mImpl->locals.resize(size_t(maxOzzSoa));
    mImpl->localsA.resize(size_t(maxOzzSoa));
    mImpl->localsB.resize(size_t(maxOzzSoa));
    mImpl->models.resize(size_t(maxOzzJoints));

    std::vector<RestVertex> restVerts(totalVerts);
    std::vector<uint32_t> indices(totalIndices);
    chr.bytes(restVerts.data(), restVerts.size() * sizeof(RestVertex));
    chr.bytes(indices.data(), indices.size() * sizeof(uint32_t));
    chr.end();

    // Convert global vertex indices to model-local (0..vertexCount-1) so DrawIndexedInstanced BaseVertexLocation is exact.
    for (auto& m : mModels) {
        float radiusSq = 0.f;
        if (m.firstVertex > totalVerts || m.vertexCount > totalVerts - m.firstVertex)
            throw std::runtime_error("CHR1 model vertex range invalid.");
        // Vertices with the same dominant joint and active neighbours share a rest sphere.
        // Sort only the key. The shader receives the original joint order and weights.
        struct Range {
            XMFLOAT3 lo{FLT_MAX,FLT_MAX,FLT_MAX}, hi{-FLT_MAX,-FLT_MAX,-FLT_MAX};
            float ratio = 0.f;
        };
        std::map<std::array<uint16_t,4>,Range> ranges;
        for (uint32_t j = 0; j < m.vertexCount; ++j) {
            const auto& v = restVerts[m.firstVertex + j];
            const auto& p = v.pos;
            radiusSq = std::max(radiusSq, p[0]*p[0] + p[1]*p[1] + p[2]*p[2]);
            const int lead = int(std::max_element(v.weights, v.weights+4) - v.weights);
            std::array<uint16_t,4> key{{v.joints[lead], UINT16_MAX, UINT16_MAX, UINT16_MAX}};
            if (!(v.weights[lead] > 0.f)) throw std::runtime_error("CHR1 missing joint weights.");
            int count = 1;
            float other = 0.f;
            for (int k = 0; k < 4; ++k) {
                if (!std::isfinite(v.weights[k]) || v.weights[k] < 0.f || (v.weights[k] > 0.f && v.joints[k] >= mJointCount))
                    throw std::runtime_error("CHR1 skin influence invalid.");
                if (k == lead || v.weights[k] == 0.f) continue;
                key[count++] = v.joints[k];
                other += v.weights[k];
            }
            std::sort(key.begin()+1, key.end());
            auto& g = ranges[key];
            const XMVECTOR point = XMVectorSet(p[0],p[1],p[2],1.f);
            XMStoreFloat3(&g.lo, XMVectorMin(XMLoadFloat3(&g.lo), point));
            XMStoreFloat3(&g.hi, XMVectorMax(XMLoadFloat3(&g.hi), point));
            g.ratio = std::max(g.ratio, other / v.weights[lead]);
        }
        for (const auto& entry : ranges) {
            const auto& g = entry.second;
            const XMVECTOR lo = XMLoadFloat3(&g.lo), hi = XMLoadFloat3(&g.hi);
            XMFLOAT3 centre;
            XMStoreFloat3(&centre, XMVectorScale(XMVectorAdd(lo,hi), .5f));
            m.groups.push_back({entry.first, centre, .5f * XMVectorGetX(XMVector3Length(XMVectorSubtract(hi,lo))), g.ratio});
        }
        m.restRadius = std::sqrt(radiusSq);
        for (uint32_t k = 0; k < m.indexCount; ++k) {
            uint32_t& idx = indices[m.firstIndex + k];
            if (idx < m.firstVertex || idx >= m.firstVertex + m.vertexCount)
                throw std::runtime_error("CHR1 index out of model vertex range.");
            idx -= m.firstVertex;
        }
    }

    // 2. Read CHRPLC1 spaceport placements (v1 legacy default stride, v2 per-archetype measured MoCap strides).
    Reader plc(folder + L"\\placements.bin");
    plc.magic("CHRPLC1\0");
    const uint32_t plcVer = plc.read<uint32_t>();
    if (plcVer != 1 && plcVer != 2) throw std::runtime_error("Unsupported CHRPLC1 version.");
    mAnchorLat = plc.read<double>();
    mAnchorLon = plc.read<double>();
    mStrideMeters = std::max(plc.read<float>(), 0.25f);
    const uint32_t actorCount = plc.read<uint32_t>();
    if (!actorCount || actorCount > 128) throw std::runtime_error("CHRPLC1 actor count invalid.");

    for (uint32_t i = 0; i < modelCount; ++i)
        mModels[i].strideMeters = mStrideMeters;
    if (plcVer == 2) {
        const uint32_t strideCount = plc.read<uint32_t>();
        if (strideCount != modelCount) throw std::runtime_error("CHRPLC1 stride table count mismatch.");
        for (uint32_t i = 0; i < strideCount; ++i)
            mModels[i].strideMeters = std::max(plc.read<float>(), 0.35f);
    }

    mActors.reserve(actorCount);
    std::vector<Actor> requests;
    const bool sameCity = city.Ready() && std::abs(mAnchorLat-city.Latitude()) < 1e-7
                                      && std::abs(mAnchorLon-city.Longitude()) < 1e-7;
    mTotalSkinnedVerts = 0;
    mTotalBones = 0;
    for (uint32_t record = 0; record < actorCount; ++record) {
        Actor a;
        a.model = plc.read<uint32_t>();
        a.clip = plc.read<uint32_t>();
        a.speed = plc.read<float>();
        a.phase = plc.read<float>();
        a.tint = plc.read<XMFLOAT4>();
        const uint32_t wpCount = plc.read<uint32_t>();
        a.yaw = plc.read<float>();
        if (a.model >= modelCount || a.clip >= ClipCount || wpCount == 0 || wpCount > 256)
            throw std::runtime_error("CHRPLC1 actor record invalid.");
        a.waypoints.resize(wpCount);
        plc.bytes(a.waypoints.data(), size_t(wpCount) * sizeof(XMFLOAT3));
        // Only static sit clips from CHRPLC1 request a public seat. Boarding
        // passengers are loaded separately in the moving vessel's own frame.
        if (a.clip == 3 || a.clip == 4) {
            if (!sameCity || wpCount != 1 || !mModels[a.model].clips[a.clip]) continue;
            const auto pose = city.ReserveBench(a.waypoints.front());
            if (!pose.found) continue;
            a.waypoints.front() = {pose.contact.x, pose.contact.y, pose.ground};
            a.cushionHeight = pose.contact.z - pose.ground;
            a.yaw = std::atan2(pose.forward.y, pose.forward.x);
        }
        requests.push_back(std::move(a));
    }
    plc.end();

    for (auto& a : requests) {
        if (sameCity && !a.cushionHeight) {
            if (!city.FitCrowdPath(a.waypoints)) continue;
            if (a.clip == 5 && !city.InReachOfFurniture(a.waypoints.front(), a.yaw)) a.clip = 0;
        }
        const size_t i = mActors.size();
        const size_t wpCount = a.waypoints.size();
        a.pathLength = 0.0;
        const double idleDur = std::max<double>(mModels[a.model].clips[0]->duration(), 1e-4);
        a.idleTime = std::fmod(std::max(0.0, double(a.phase)) * 3.17, idleDur);
        if (wpCount >= 2) {
            for (uint32_t w = 0; w < wpCount; ++w) {
                const auto& p0 = a.waypoints[w];
                const auto& p1 = a.waypoints[(w + 1) % wpCount];
                a.pathLength += std::hypot(double(p1.x) - p0.x, double(p1.y) - p0.y);
            }
            a.pathDist = std::fmod(std::max(0.0, double(a.phase)) * a.pathLength, std::max(a.pathLength, 1e-4));
            const double effStride = double(mModels[a.model].strideMeters) * std::max(double(a.tint.w), 0.5);
            a.walkCycle = std::fmod(a.pathDist / effStride, 1.0);
            a.walkWeight = 1.0f;
            a.curSpeed = a.speed;
        } else {
            a.walkWeight = 0.0f;
            a.curSpeed = 0.0f;
        }
        const auto& initAnim = *(mModels[a.model].clips[a.clip] ? mModels[a.model].clips[a.clip] : mModels[a.model].clips[0]);
        a.clipTime = double(a.phase) * double(initAnim.duration());
        a.dstVertexOffset = mTotalSkinnedVerts;
        a.boneBaseOffset = mTotalBones;
        mTotalSkinnedVerts += mModels[a.model].vertexCount;
        mTotalBones += mJointCount;
        a.prevBones.resize(mJointCount);
        a.blinkTimer = 1.4f + std::fmod(float(i) * 1.37f + a.phase * 4.2f, 3.8f);
        a.blinkPhase = -1.0f;
        const int joints = mModels[a.model].skeleton->num_joints();
        mImpl->contexts.push_back(std::make_unique<ozz::animation::SamplingJob::Context>(joints));
        mImpl->idleContexts.push_back(std::make_unique<ozz::animation::SamplingJob::Context>(joints));
        mActors.push_back(std::move(a));
    }
    // 2b. Optional scripted character sequence manifests (sequences/*.txt).
    LoadSequences(folder, modelCount);
    PreparePlayer(restVerts,indices);
    if (mLocalCount) {
        TailorPlayer(restVerts,indices);
        DressPlayer(restVerts,indices);
    }
    if (mActors.empty() && !mLocalCount) return;

    const uint32_t totalActors = uint32_t(mActors.size());
    // Auto-pair nearby stationary/talking city actors (<= 3.6 m apart) for natural eye-contact Aim IK.
    for (uint32_t i = 0; i < totalActors; ++i) {
        if (mActors[i].isSequence || mActors[i].waypoints.size() != 1) continue;
        double bestD = 3.6;
        int bestJ = -1;
        for (uint32_t j = 0; j < totalActors; ++j) {
            if (i == j || mActors[j].isSequence || mActors[j].waypoints.size() != 1) continue;
            const double d = std::hypot(double(mActors[j].waypoints[0].x) - mActors[i].waypoints[0].x,
                                        double(mActors[j].waypoints[0].y) - mActors[i].waypoints[0].y);
            if (d < bestD) { bestD = d; bestJ = int(j); }
        }
        mActors[i].partnerIndex = bestJ;
    }

    // 3. Upload static GPU buffers and allocate per-frame dynamic buffers.
    auto uploadBuf = [&](const void* data, size_t bytes, D3D12_RESOURCE_STATES finalState) {
        auto buf = CreateBuffer(device, bytes, D3D12_HEAP_TYPE_DEFAULT, D3D12_RESOURCE_STATE_COPY_DEST);
        auto stage = CreateBuffer(device, bytes, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
        void* ptr = nullptr; CD3DX12_RANGE none(0, 0);
        Check(stage->Map(0, &none, &ptr), "Character upload map failed.");
        memcpy(ptr, data, bytes);
        stage->Unmap(0, nullptr);
        cmd->CopyBufferRegion(buf.Get(), 0, stage.Get(), 0, bytes);
        auto b = CD3DX12_RESOURCE_BARRIER::Transition(buf.Get(), D3D12_RESOURCE_STATE_COPY_DEST, finalState);
        cmd->ResourceBarrier(1, &b);
        mUploads.push_back(stage);
        return buf;
    };

    mRestVertices = uploadBuf(restVerts.data(), restVerts.size() * sizeof(RestVertex), D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    mIndices = uploadBuf(indices.data(), indices.size() * sizeof(uint32_t), D3D12_RESOURCE_STATE_INDEX_BUFFER);
    mMaterials = uploadBuf(materials.data(), materials.size() * sizeof(MaterialGpu), D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
    mIndexView = { mIndices->GetGPUVirtualAddress(), UINT(indices.size() * sizeof(uint32_t)), DXGI_FORMAT_R32_UINT };

    const size_t skinnedStride = 144; // CharSkinnedVertex = 9 * float4
    mSkinnedVertices = CreateBuffer(device, size_t(mTotalSkinnedVerts) * skinnedStride, D3D12_HEAP_TYPE_DEFAULT,
                                    D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mSkinnedReadable = false;

    mBoneSlotBytes = (std::max<size_t>(size_t(mTotalBones) * sizeof(BonePose), 256) + 255) & ~size_t(255);
    mInstanceSlotBytes = (std::max<size_t>((totalActors + (mLocalCount?1:0)) * sizeof(InstanceGpu), 256) + 255) & ~size_t(255);
    mBonesCurr = CreateBuffer(device, mBoneSlotBytes * 2, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
    mBonesPrev = CreateBuffer(device, mBoneSlotBytes * 2, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
    mInstances = CreateBuffer(device, mInstanceSlotBytes * 2,
                              D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
    mConstants = CreateBuffer(device, 2 * FrameSlotBytes, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
    CD3DX12_RANGE noRead(0, 0);
    Check(mBonesCurr->Map(0, &noRead, reinterpret_cast<void**>(&mBonesCurrBase)), "BonesCurr map failed.");
    Check(mBonesPrev->Map(0, &noRead, reinterpret_cast<void**>(&mBonesPrevBase)), "BonesPrev map failed.");
    Check(mInstances->Map(0, &noRead, reinterpret_cast<void**>(&mInstanceBase)), "CharInstances map failed.");
    Check(mConstants->Map(0, &noRead, reinterpret_cast<void**>(&mFrameBase)), "CharConstants map failed.");
    SetFrameSlot(0);
    *reinterpret_cast<FrameConstants*>(mFrameBase) = {};
    *reinterpret_cast<FrameConstants*>(mFrameBase + FrameSlotBytes) = {};

    // 4. Root signatures and PSOs.
    {
        CD3DX12_ROOT_PARAMETER p[6];
        p[0].InitAsConstants(4, 0);
        p[1].InitAsShaderResourceView(0);
        p[2].InitAsShaderResourceView(1);
        p[3].InitAsShaderResourceView(2);
        p[4].InitAsShaderResourceView(3);
        p[5].InitAsUnorderedAccessView(0);
        mSkinRoot = CreateRootSignature(device, CD3DX12_ROOT_SIGNATURE_DESC(6, p));
        auto cs = LoadShader(L"CharacterSkin.cso");
        D3D12_COMPUTE_PIPELINE_STATE_DESC desc = {};
        desc.pRootSignature = mSkinRoot.Get();
        desc.CS = CD3DX12_SHADER_BYTECODE(cs.Get());
        Check(device->CreateComputePipelineState(&desc, IID_PPV_ARGS(&mSkinPso)), "Character skin PSO failed.");
    }
    {
        CD3DX12_DESCRIPTOR_RANGE luts(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 3, 1);
        CD3DX12_DESCRIPTOR_RANGE planet(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 29);
        CD3DX12_DESCRIPTOR_RANGE charShad(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 33);
        CD3DX12_DESCRIPTOR_RANGE cityShad(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 34);
        CD3DX12_DESCRIPTOR_RANGE shipShad(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 35);
        CD3DX12_DESCRIPTOR_RANGE texArray(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, MaxTextures, 0, 1);

        CD3DX12_ROOT_PARAMETER p[12];
        p[0].InitAsConstantBufferView(0);
        p[1].InitAsConstantBufferView(2);
        p[2].InitAsShaderResourceView(30);
        p[3].InitAsShaderResourceView(31);
        p[4].InitAsShaderResourceView(32);
        p[5].InitAsDescriptorTable(1, &luts, D3D12_SHADER_VISIBILITY_PIXEL);
        p[6].InitAsDescriptorTable(1, &planet, D3D12_SHADER_VISIBILITY_PIXEL);
        p[7].InitAsDescriptorTable(1, &charShad, D3D12_SHADER_VISIBILITY_PIXEL);
        p[8].InitAsDescriptorTable(1, &cityShad, D3D12_SHADER_VISIBILITY_PIXEL);
        p[9].InitAsDescriptorTable(1, &shipShad, D3D12_SHADER_VISIBILITY_PIXEL);
        p[10].InitAsDescriptorTable(1, &texArray, D3D12_SHADER_VISIBILITY_PIXEL);
        p[11].InitAsConstants(4, 3);

        CD3DX12_STATIC_SAMPLER_DESC samplers[3] = {
            CD3DX12_STATIC_SAMPLER_DESC(0, D3D12_FILTER_MIN_MAG_MIP_LINEAR, D3D12_TEXTURE_ADDRESS_MODE_CLAMP,
                                        D3D12_TEXTURE_ADDRESS_MODE_CLAMP, D3D12_TEXTURE_ADDRESS_MODE_CLAMP),
            CD3DX12_STATIC_SAMPLER_DESC(4, D3D12_FILTER_COMPARISON_MIN_MAG_LINEAR_MIP_POINT,
                                        D3D12_TEXTURE_ADDRESS_MODE_BORDER, D3D12_TEXTURE_ADDRESS_MODE_BORDER,
                                        D3D12_TEXTURE_ADDRESS_MODE_BORDER, 0, 1, D3D12_COMPARISON_FUNC_LESS_EQUAL,
                                        D3D12_STATIC_BORDER_COLOR_OPAQUE_WHITE),
            CD3DX12_STATIC_SAMPLER_DESC(5, D3D12_FILTER_ANISOTROPIC)
        };
        mDrawRoot = CreateRootSignature(device, CD3DX12_ROOT_SIGNATURE_DESC(12, p, 3, samplers));

        auto vs = LoadShader(L"CharacterVertex.cso");
        auto ps = LoadShader(L"CharacterPixel.cso");
        auto sv = LoadShader(L"CharacterShadow.cso");

        D3D12_GRAPHICS_PIPELINE_STATE_DESC pso = {};
        pso.pRootSignature = mDrawRoot.Get();
        pso.VS = CD3DX12_SHADER_BYTECODE(vs.Get());
        pso.PS = CD3DX12_SHADER_BYTECODE(ps.Get());
        pso.RasterizerState = CD3DX12_RASTERIZER_DESC(D3D12_DEFAULT);
        pso.RasterizerState.CullMode = D3D12_CULL_MODE_NONE;
        pso.BlendState = CD3DX12_BLEND_DESC(D3D12_DEFAULT);
        pso.DepthStencilState = CD3DX12_DEPTH_STENCIL_DESC(D3D12_DEFAULT);
        pso.DepthStencilState.DepthFunc = D3D12_COMPARISON_FUNC_GREATER; // reversed Z
        pso.SampleMask = UINT_MAX;
        pso.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
        pso.NumRenderTargets = 3;
        pso.RTVFormats[0] = hdrFormat;
        pso.RTVFormats[1] = sunFormat;
        pso.RTVFormats[2] = velocityFormat;
        pso.DSVFormat = DXGI_FORMAT_D32_FLOAT;
        pso.SampleDesc.Count = 1;
        Check(device->CreateGraphicsPipelineState(&pso, IID_PPV_ARGS(&mDrawPso)), "Character draw PSO failed.");

        pso.VS = CD3DX12_SHADER_BYTECODE(sv.Get());
        pso.PS = {};
        pso.NumRenderTargets = 0;
        pso.RTVFormats[0] = pso.RTVFormats[1] = pso.RTVFormats[2] = DXGI_FORMAT_UNKNOWN;
        pso.DepthStencilState.DepthFunc = D3D12_COMPARISON_FUNC_LESS;
        pso.RasterizerState.DepthBias = 80;
        pso.RasterizerState.SlopeScaledDepthBias = 1.5f;
        Check(device->CreateGraphicsPipelineState(&pso, IID_PPV_ARGS(&mShadowPso)), "Character shadow PSO failed.");
    }

    mReady = true;
}

void Characters::UploadPose(Actor& a,size_t i,bool historyValid,FXMMATRIX currModel,CXMMATRIX viewProj) {
    const auto& m=mModels[a.model];
    // Build current bone palette (modelMatrix * invBindMatrix) and upload curr + prev palettes.
    float maxTranslationSq = 0.f;
    BonePose* dstCurr = mBonesCurrPtr + a.boneBaseOffset;
    BonePose* dstPrev = mBonesPrevPtr + a.boneBaseOffset;
    for (uint32_t j = 0; j < mJointCount; ++j) {
        const ozz::math::Float4x4 ibm = LoadColumnMajor(m.invBind[j].c);
        const ozz::math::Float4x4 skinMat = mImpl->models[size_t(m.meshToOzz[j])] * ibm;
        BoneMatrix bm;
        StoreColumnMajor(skinMat, bm.c);
        const float* t = bm.c + 12;
        maxTranslationSq = std::max(maxTranslationSq, t[0]*t[0] + t[1]*t[1] + t[2]*t[2]);
        const XMVECTOR q = BoneRotation(bm.c);
        const XMVECTOR translation = XMVectorSet(t[0], t[1], t[2], 0.f);
        BonePose pose;
        XMStoreFloat4(&pose.real, q);
        // XMQuaternionMultiply(a,b) returns b*a. The dual part is 0.5 * (t,0) * q.
        XMStoreFloat4(&pose.dual, XMVectorScale(XMQuaternionMultiply(q, translation), .5f));
        dstCurr[j] = pose;
        dstPrev[j] = (a.hasPrev && historyValid) ? a.prevBones[j] : pose;
        a.prevBones[j] = pose;
    }

    const XMMATRIX currClip = currModel * viewProj;
    const XMMATRIX prevClip = (a.hasPrev && historyValid) ? XMLoadFloat4x4(&a.prevClipModel) : currClip;

    XMStoreFloat4x4(&mInstancePtr[i].currModel, XMMatrixTranspose(currModel));
    XMStoreFloat4x4(&mInstancePtr[i].prevClipModel, XMMatrixTranspose(prevClip));
    mInstancePtr[i].tint = a.tint;
    const bool owner = &a == &mPlayer;
    if (!owner) {
        // CharBlendDualQuats aligns all four rotations with the largest weight.
        // The real part's length is at least that weight (>= 1/4 of the sum).
        // Normalisation can therefore amplify translation by at most four.
        // Rotation preserves the rest radius. Pad for rounding at clip edges.
        a.poseRadius = m.restRadius + 4.f * std::sqrt(maxTranslationSq) + .1f;
        XMStoreFloat4x4(&a.modelToFace, currModel);
    }
    mInstancePtr[i].meta = { owner ? mLocalVertex : m.firstVertex, owner ? mLocalVertices : m.vertexCount,
                             a.dstVertexOffset, a.boneBaseOffset };

    // Each close finger occludes its neighbours. Use final posed joints,
    // including the thumb's independent opposition and distal rotation.
    if(owner && mPilotFit){
        for(const auto& bone:mImpl->pilotFingers){
            if(bone.finger<0)continue; // toe lock
            const auto& fit=PlayerHands::fit[bone.hand][bone.finger];
            const auto& joint=mImpl->models[bone.joint];
            auto& chain=mFramePtr->fingers[bone.hand][bone.finger];
            const float radius=float(.00088*fit.radius);
            auto emit=[&](int k,FXMVECTOR p,float r){
                XMStoreFloat4(&chain[k],XMVectorSetW(XMVector3TransformCoord(p,currModel),r));
            };
            const auto& centres=mImpl->fingerCentres[bone.hand][bone.finger];
            auto centre=[&](int k){
                return ozz::math::TransformPoint(joint,XMLoadFloat3(&centres[k]));
            };
            emit(bone.segment,centre(bone.segment),radius);
            if(bone.segment==2){
                // Unmodified hands fall back to the original bone axis.
                const float along=float(.001*fit.tipLength)-.72f*radius;
                const auto tip=mImpl->fittedFingers ? centre(3)
                    : XMVectorAdd(joint.cols[3],XMVectorScale(joint.cols[1],along));
                emit(3,tip,.80f*radius);
            }
        }
    }

    XMStoreFloat4x4(&a.prevClipModel, currClip);
    a.hasPrev = true;
}

void Characters::Update(double dt, bool historyValid, const Vec3d& camPos, const Vec3d& faceX, const Vec3d& faceY,
                        const Vec3d& faceZ, FXMMATRIX viewProj, const XMFLOAT3& sunFace,
                        UINT screenWidth, UINT screenHeight, const City& city, const SequenceFrame& sequence,
                        const PlayerBodyFrame& player) {
    if (!mReady) return;
    dt = std::min(std::max(dt, 0.0), 0.1);

    const double lat = mAnchorLat * XM_PI / 180.0, lon = mAnchorLon * XM_PI / 180.0;
    const Vec3d up = { std::cos(lat) * std::cos(lon), std::sin(lat), std::cos(lat) * std::sin(lon) };
    const Vec3d east = { -std::sin(lon), 0.0, std::cos(lon) };
    const Vec3d north = { -std::sin(lat) * std::cos(lon), std::cos(lat), -std::sin(lat) * std::sin(lon) };
    const Vec3d anchorOrigin = up * PlanetRadiusM;

    auto toFace = [&](const Vec3d& v) {
        return XMVectorSet(float(Dot(v, faceX)), float(Dot(v, faceY)), float(Dot(v, faceZ)), 0.0f);
    };

    // Quick visibility check against the spaceport cluster.
    double minDist2 = 1e30;
    XMFLOAT3 clusterSum = { 0, 0, 0 };
    UINT nearCount = 0;

    for (size_t i = 0; i < mActors.size(); ++i) {
        Actor& a = mActors[i];
        const Model& m = mModels[a.model];
        const ozz::animation::Animation& anim = *(m.clips[a.clip] ? m.clips[a.clip] : m.clips[0]);
        const ozz::animation::Animation& idleAnim = *m.clips[0];
        const double duration = std::max<double>(anim.duration(), 1e-4);
        const double idleDur = std::max<double>(idleAnim.duration(), 1e-4);
        const size_t soaCount = size_t(m.skeleton->num_soa_joints());

        auto sampleClip = [&](uint32_t clipIdx, ozz::animation::SamplingJob::Context* ctx, double tSec,
                              ozz::vector<ozz::math::SoaTransform>& dst) {
            const ozz::animation::Animation& cAnim = *(m.clips[clipIdx] ? m.clips[clipIdx] : m.clips[0]);
            const double cDur = std::max<double>(cAnim.duration(), 1e-4);
            ozz::animation::SamplingJob sj;
            sj.animation = &cAnim;
            sj.context = ctx;
            sj.ratio = float(std::fmod(std::max(0.0, tSec), cDur) / cDur);
            sj.output = ozz::span<ozz::math::SoaTransform>(dst.data(), soaCount);
            sj.Run();
        };
        auto blendLocals = [&](float weightB) {
            ozz::animation::BlendingJob::Layer layers[2];
            layers[0].transform = ozz::span<const ozz::math::SoaTransform>(mImpl->localsA.data(), soaCount);
            layers[0].weight = 1.0f - weightB;
            layers[1].transform = ozz::span<const ozz::math::SoaTransform>(mImpl->localsB.data(), soaCount);
            layers[1].weight = weightB;
            ozz::animation::BlendingJob blend;
            blend.threshold = 0.1f;
            blend.layers = ozz::make_span(layers);
            blend.rest_pose = m.skeleton->joint_rest_poses();
            blend.output = ozz::span<ozz::math::SoaTransform>(mImpl->locals.data(), soaCount);
            blend.Run();
        };
        auto runLtm = [&]() {
            ozz::animation::LocalToModelJob ltmJob;
            ltmJob.skeleton = m.skeleton.get();
            ltmJob.input = ozz::span<const ozz::math::SoaTransform>(mImpl->locals.data(), size_t(m.skeleton->num_soa_joints()));
            ltmJob.output = ozz::span<ozz::math::Float4x4>(mImpl->models.data(), size_t(m.skeleton->num_joints()));
            ltmJob.Run();
        };

        if (a.isSequence) {
            UpdateSequenceActor(i, dt, historyValid, camPos, faceX, faceY, faceZ, viewProj, sequence,
                                minDist2, clusterSum, nearCount);
            continue;
        }

        const bool isWalker = (a.waypoints.size() >= 2 && a.speed > 1e-3f && a.pathLength > 1e-3);

        double cx = a.waypoints[0].x, cy = a.waypoints[0].y, cz = a.waypoints[0].z;
        float walkEase = 0.0f;
        if (isWalker) {
            if (a.hasPrev) {
                if (a.pauseTimer > 0.0f) {
                    a.pauseTimer = std::max(0.0f, a.pauseTimer - float(dt));
                    a.walkWeight = std::max(0.0f, a.walkWeight - float(dt) * 1.65f);
                } else {
                    a.walkWeight = std::min(1.0f, a.walkWeight + float(dt) * 1.50f);
                }
            }
            walkEase = a.walkWeight * a.walkWeight * (3.0f - 2.0f * a.walkWeight);
            a.curSpeed = a.speed * walkEase;
            const double stepM = double(a.curSpeed) * dt;
            a.pathDist = std::fmod(a.pathDist + stepM, a.pathLength);
            // Lock walk cycle increment strictly to world step / (modelStride * actorScale) for 0% foot sliding.
            const double effStride = double(m.strideMeters) * std::max(double(a.tint.w), 0.5);
            a.walkCycle = std::fmod(a.walkCycle + stepM / effStride, 1.0);
            a.idleTime = std::fmod(a.idleTime + dt, idleDur);

            double rem = a.pathDist;
            int curWp = 0;
            for (size_t w = 0; w < a.waypoints.size(); ++w) {
                const auto& p0 = a.waypoints[w];
                const auto& p1 = a.waypoints[(w + 1) % a.waypoints.size()];
                const double dx = double(p1.x) - p0.x, dy = double(p1.y) - p0.y, dz = double(p1.z) - p0.z;
                const double seg = std::hypot(dx, dy);
                if (rem <= seg || w + 1 == a.waypoints.size()) {
                    curWp = int(w);
                    const double t = seg > 1e-6 ? ClampD(rem / seg, 0.0, 1.0) : 0.0;
                    cx = p0.x + dx * t;
                    cy = p0.y + dy * t;
                    cz = p0.z + dz * t;
                    const double targetYaw = std::atan2(dy, dx);
                    double diff = targetYaw - double(a.yaw);
                    while (diff > XM_PI) diff -= 2.0 * XM_PI;
                    while (diff < -XM_PI) diff += 2.0 * XM_PI;
                    if (!a.hasPrev) a.yaw = float(targetYaw);
                    else if (walkEase > 0.05f) a.yaw = float(double(a.yaw) + diff * (1.0 - std::exp(-dt * 7.5 * double(walkEase))));
                    break;
                }
                rem -= seg;
            }
            if (!a.hasPrev) {
                a.lastWaypoint = curWp;
            } else if (curWp != a.lastWaypoint) {
                // Natural staggered 3-4.5 s concourse stops using ozz BlendingJob walk <-> idle cross-fade.
                if (a.pauseTimer <= 0.0f && a.walkWeight > 0.9f && ((curWp + int(i)) % 2 == 0))
                    a.pauseTimer = 3.2f + 0.45f * float(i % 4);
                a.lastWaypoint = curWp;
            }
        } else {
            a.clipTime = std::fmod(a.clipTime + dt, duration);
        }

        // Snap Z to exact cooked city walkable surface if present beneath the actor.
        const bool seated = a.cushionHeight > 0;
        if (!seated && city.Ready()) {
            double surfaceZ = cz;
            if (city.Surface(cx, cy, cz, surfaceZ) && std::abs(surfaceZ - cz) < 1.5)
                cz = surfaceZ;
        }

        // Evaluate ozz skeleton for this actor (with smooth BlendingJob walk <-> idle cross-fade for walkers).
        if (isWalker && walkEase < 0.999f) {
            if (walkEase <= 0.001f) {
                ozz::animation::SamplingJob sj;
                sj.animation = &idleAnim;
                sj.context = mImpl->idleContexts[i].get();
                sj.ratio = float(a.idleTime / idleDur);
                sj.output = ozz::span<ozz::math::SoaTransform>(mImpl->locals.data(), soaCount);
                sj.Run();
            } else {
                ozz::animation::SamplingJob sjIdle;
                sjIdle.animation = &idleAnim;
                sjIdle.context = mImpl->idleContexts[i].get();
                sjIdle.ratio = float(a.idleTime / idleDur);
                sjIdle.output = ozz::span<ozz::math::SoaTransform>(mImpl->localsA.data(), soaCount);
                sjIdle.Run();

                ozz::animation::SamplingJob sjWalk;
                sjWalk.animation = &anim;
                sjWalk.context = mImpl->contexts[i].get();
                sjWalk.ratio = float(a.walkCycle);
                sjWalk.output = ozz::span<ozz::math::SoaTransform>(mImpl->localsB.data(), soaCount);
                sjWalk.Run();

                ozz::animation::BlendingJob::Layer layers[2];
                layers[0].transform = ozz::span<const ozz::math::SoaTransform>(mImpl->localsA.data(), soaCount);
                layers[0].weight = 1.0f - walkEase;
                layers[1].transform = ozz::span<const ozz::math::SoaTransform>(mImpl->localsB.data(), soaCount);
                layers[1].weight = walkEase;

                ozz::animation::BlendingJob blend;
                blend.threshold = 0.1f;
                blend.layers = ozz::make_span(layers);
                blend.rest_pose = m.skeleton->joint_rest_poses();
                blend.output = ozz::span<ozz::math::SoaTransform>(mImpl->locals.data(), soaCount);
                blend.Run();
            }
        } else {
            ozz::animation::SamplingJob sampleJob;
            sampleJob.animation = &anim;
            sampleJob.context = mImpl->contexts[i].get();
            sampleJob.ratio = isWalker ? float(a.walkCycle) : float(a.clipTime / duration);
            sampleJob.output = ozz::span<ozz::math::SoaTransform>(mImpl->locals.data(), soaCount);
            sampleJob.Run();
        }

        runLtm();

        const double cYaw = std::cos(double(a.yaw)), sYaw = std::sin(double(a.yaw));
        const Vec3d fwd = east * cYaw + north * sYaw;
        const Vec3d left = north * cYaw - east * sYaw;
        const float sc = a.tint.w;
        const double baseGroundZ = a.waypoints[0].z;

        const auto& legs = seated ? m.seatedLegs : m.ik;
        if (seated && legs.pelvis >= 0) {
            // Centre the actual animated hips above the slats. Scale anatomical
            // offsets with the actor only. The support is in city metres.
            float hip[4];
            ozz::math::StorePtrU(mImpl->models[size_t(legs.pelvis)].cols[3], hip);
            cx -= (hip[2] * cYaw - hip[0] * sYaw) * sc;
            cy -= (hip[2] * sYaw + hip[0] * cYaw) * sc;
            cz += a.cushionHeight - (hip[1] - .105f) * sc;
        }

        if (city.Ready() && legs.pelvis >= 0 && legs.thighL >= 0 && legs.calfL >= 0 && legs.footL >= 0
            && legs.thighR >= 0 && legs.calfR >= 0 && legs.footR >= 0) {
            auto footWorldDelta = [&](int footJoint, float& outLocalX, float& outLocalY, float& outLocalZ) -> float {
                float col3[4];
                ozz::math::StorePtrU(mImpl->models[size_t(footJoint)].cols[3], col3);
                outLocalX = col3[0]; outLocalY = col3[1]; outLocalZ = col3[2];
                // glTF +X = left, +Z = fwd -> city (cx, cy) offset.
                const double fx = cx + (-sYaw * double(col3[0]) + cYaw * double(col3[2])) * double(sc);
                const double fy = cy + ( cYaw * double(col3[0]) + sYaw * double(col3[2])) * double(sc);
                double surfZ = baseGroundZ;
                if (!city.Surface(fx, fy, baseGroundZ, surfZ)) surfZ = baseGroundZ;
                // The soles of the seated clips extend just below their origin.
                const float sole = seated ? -.025f : 0.f;
                return float(ClampD((surfZ - cz) / std::max(double(sc), 0.1) - sole, -0.24, 0.24));
            };

            float lxL, lyL, lzL, lxR, lyR, lzR;
            const float dyL = footWorldDelta(legs.footL, lxL, lyL, lzL);
            const float dyR = footWorldDelta(legs.footR, lxR, lyR, lzR);
            const float targetPelvis = seated ? 0.f : std::min(0.0f, std::min(dyL, dyR));
            a.smoothPelvisY = !a.hasPrev ? targetPelvis
                : a.smoothPelvisY + (targetPelvis - a.smoothPelvisY) * float(1.0 - std::exp(-dt * 12.0));

            if (std::fabs(a.smoothPelvisY) > 0.003f || std::fabs(dyL) > 0.003f || std::fabs(dyR) > 0.003f) {
                if (std::fabs(a.smoothPelvisY) > 0.001f && m.ik.root >= 0) {
                    // Transform model-space vertical pelvis shift (0, smoothPelvisY, 0) into Root's local frame.
                    float r0[4], r1[4], r2[4];
                    ozz::math::StorePtrU(mImpl->models[size_t(m.ik.root)].cols[0], r0);
                    ozz::math::StorePtrU(mImpl->models[size_t(m.ik.root)].cols[1], r1);
                    ozz::math::StorePtrU(mImpl->models[size_t(m.ik.root)].cols[2], r2);
                    AddSoaTranslation(mImpl->locals, m.ik.pelvis,
                                      r0[1] * a.smoothPelvisY, r1[1] * a.smoothPelvisY, r2[1] * a.smoothPelvisY);
                    runLtm();
                }

                auto solveLeg = [&](int thigh, int calf, int foot, float fx, float fy, float fz, float dy) {
                    // Only lock foot strongly while near stance phase (low ankle height); ease off during swing lift.
                    const float stanceWeight = ClampF(1.0f - (fy - 0.14f) / 0.14f, 0.0f, 1.0f);
                    if (stanceWeight < 0.02f || std::fabs(dy - a.smoothPelvisY) < 0.003f) return;
                    ozz::animation::IKTwoBoneJob ik;
                    ik.target = ozz::math::simd_float4::Load(fx, fy + dy, fz, 0.0f);
                    ik.mid_axis = ozz::math::simd_float4::Load(-1.0f, 0.0f, 0.0f, 0.0f);
                    ik.pole_vector = ozz::math::simd_float4::z_axis();
                    ik.soften = 0.97f;
                    ik.weight = stanceWeight;
                    ik.start_joint = &mImpl->models[size_t(thigh)];
                    ik.mid_joint = &mImpl->models[size_t(calf)];
                    ik.end_joint = &mImpl->models[size_t(foot)];
                    if (seated) {
                        // Follow the authored knee plane across different rigs.
                        using namespace ozz::math;
                        const auto thighAxis = XMVectorSubtract(ik.mid_joint->cols[3], ik.start_joint->cols[3]);
                        const auto shinAxis = XMVectorSubtract(ik.end_joint->cols[3], ik.mid_joint->cols[3]);
                        const auto axis = TransformVector(Invert(*ik.mid_joint), Cross3(shinAxis, thighAxis));
                        ik.mid_axis = NormalizeSafe3(axis, ik.mid_axis);
                        ik.pole_vector = thighAxis;
                    }
                    ozz::math::SimdQuaternion startCorr, midCorr;
                    ik.start_joint_correction = &startCorr;
                    ik.mid_joint_correction = &midCorr;
                    if (ik.Run()) {
                        MultiplySoaQuaternion(mImpl->locals, thigh, startCorr);
                        MultiplySoaQuaternion(mImpl->locals, calf, midCorr);
                    }
                };
                solveLeg(legs.thighL, legs.calfL, legs.footL, lxL, lyL, lzL, dyL);
                solveLeg(legs.thighR, legs.calfR, legs.footR, lxR, lyR, lzR, dyR);
                runLtm();
            }
        }

        // Map glTF (+X left, +Y up, +Z forward) into planet space at exact curved CityBend position.
        const Vec3d bent = CityBendDouble(cx, cy, cz);
        const Vec3d worldPos = anchorOrigin + east * bent.x + north * bent.y + up * bent.z;
        const Vec3d rel = worldPos - camPos;
        const double d2 = Dot(rel, rel);
        minDist2 = std::min(minDist2, d2);

        // Milestone 2: Natural Head & Neck Aim IK toward conversation partner or nearby observer
        // (active on stationary actors and smoothly enabled when walkers pause in idle).
        const float aimAllow = isWalker ? ClampF(1.0f - walkEase * 1.4f, 0.0f, 1.0f) : 1.0f;
        if (m.ik.neck >= 0 && m.ik.head >= 0 && (aimAllow > 0.01f || a.aimBlend > 0.01f)) {
            float headPos[4];
            ozz::math::StorePtrU(mImpl->models[size_t(m.ik.head)].cols[3], headPos);
            XMFLOAT3 targetLocal = { 0.0f, headPos[1], 3.0f };
            float desiredBlend = 0.0f;

            // 1. Prefer eye-contact with nearby player camera (0.8 - 7.5 m, inside front +/-62 deg cone).
            const Vec3d toCam = (camPos - worldPos);
            const double camDist = std::sqrt(Dot(toCam, toCam));
            if (aimAllow > 0.01f && camDist > 0.8 && camDist < 7.5) {
                const double localZ = Dot(toCam, fwd) / double(sc);
                const double localX = Dot(toCam, left) / double(sc);
                const double localY = Dot(toCam, up) / double(sc);
                const double horiz = std::hypot(localX, localZ);
                if (localZ > 0.25 && std::atan2(std::fabs(localX), localZ) < 1.08 && horiz > 0.5) {
                    const float clampedY = float(ClampD(localY, double(headPos[1]) - horiz * 0.40,
                                                        double(headPos[1]) + horiz * 0.40));
                    targetLocal = { float(localX), clampedY, float(localZ) };
                    desiredBlend = float(ClampD((7.5 - camDist) / 2.5, 0.0, 1.0)) * 0.85f * aimAllow;
                }
            }
            // 2. Otherwise keep conversational eye contact with paired partner.
            if (desiredBlend < 0.05f && a.partnerIndex >= 0 && aimAllow > 0.5f) {
                const auto& p = mActors[size_t(a.partnerIndex)];
                const double pdx = double(p.waypoints[0].x) - cx;
                const double pdy = double(p.waypoints[0].y) - cy;
                const double localZ = (pdx * cYaw + pdy * sYaw) / double(sc);
                const double localX = (pdy * cYaw - pdx * sYaw) / double(sc);
                const double partnerEye = double(mModels[p.model].hi.y) - 0.12;
                if (localZ > 0.2 && std::atan2(std::fabs(localX), localZ) < 1.15) {
                    targetLocal = { float(localX), float(partnerEye), float(localZ) };
                    desiredBlend = 0.80f;
                }
            }

            const float alpha = !a.hasPrev ? 1.0f : float(1.0 - std::exp(-dt * 4.5));
            a.aimBlend += (desiredBlend - a.aimBlend) * alpha;
            if (desiredBlend > 0.01f) {
                a.smoothAimLocal.x += (targetLocal.x - a.smoothAimLocal.x) * alpha;
                a.smoothAimLocal.y += (targetLocal.y - a.smoothAimLocal.y) * alpha;
                a.smoothAimLocal.z += (targetLocal.z - a.smoothAimLocal.z) * alpha;
            }
            if (a.aimBlend > 0.01f) {
                const ozz::math::SimdFloat4 aimTarget =
                    ozz::math::simd_float4::Load(a.smoothAimLocal.x, a.smoothAimLocal.y, a.smoothAimLocal.z, 0.0f);
                const int chain[2] = { m.ik.neck, m.ik.head };
                const float weights[2] = { 0.35f * a.aimBlend, 0.65f * a.aimBlend };
                for (int k = 0; k < 2; ++k) {
                    ozz::animation::IKAimJob aim;
                    aim.target = aimTarget;
                    aim.forward = ozz::math::simd_float4::z_axis();
                    aim.up = ozz::math::simd_float4::y_axis();
                    aim.pole_vector = ozz::math::simd_float4::y_axis();
                    aim.offset = (k == 1) ? ozz::math::simd_float4::Load(0.0f, 0.05f, 0.08f, 0.0f)
                                          : ozz::math::simd_float4::zero();
                    aim.weight = weights[k];
                    aim.joint = &mImpl->models[size_t(chain[k])];
                    ozz::math::SimdQuaternion corr;
                    aim.joint_correction = &corr;
                    if (aim.Run()) {
                        MultiplySoaQuaternion(mImpl->locals, chain[k], corr);
                        runLtm();
                    }
                }
            }
        }

        // Natural asynchronous human eye blink (fast 70ms close, 115ms open every 3.0-5.4s per actor).
        if (m.ik.eyelidL >= 0 && m.ik.eyelidR >= 0 && a.hasPrev) {
            if (a.blinkPhase >= 0.0f) {
                a.blinkPhase += float(dt);
                const float closeDur = 0.070f, holdDur = 0.025f, openDur = 0.115f;
                const float totalDur = closeDur + holdDur + openDur;
                float bAmt = 0.0f;
                if (a.blinkPhase < closeDur) {
                    const float u = a.blinkPhase / closeDur;
                    bAmt = u * u * (3.0f - 2.0f * u);
                } else if (a.blinkPhase < closeDur + holdDur) {
                    bAmt = 1.0f;
                } else if (a.blinkPhase < totalDur) {
                    const float u = 1.0f - (a.blinkPhase - closeDur - holdDur) / openDur;
                    bAmt = u * u * (3.0f - 2.0f * u);
                } else {
                    a.blinkPhase = -1.0f;
                    a.blinkTimer = 3.0f + std::fmod(float(a.idleTime * 1.7 + double(i) * 0.83), 2.6f);
                }
                if (bAmt > 0.005f) {
                    // Local +Y points out of eye and local +Z points up -> negative X rotation closes eyelid smoothly down.
                    const ozz::math::SimdQuaternion blinkQ = ozz::math::SimdQuaternion::FromAxisAngle(
                        ozz::math::simd_float4::x_axis(), ozz::math::simd_float4::Load1(-0.56f * bAmt));
                    MultiplySoaQuaternion(mImpl->locals, m.ik.eyelidL, blinkQ);
                    MultiplySoaQuaternion(mImpl->locals, m.ik.eyelidR, blinkQ);
                    runLtm();
                }
            } else {
                a.blinkTimer -= float(dt);
                if (a.blinkTimer <= 0.0f) a.blinkPhase = 0.0f;
            }
        }

        const XMMATRIX currModel(
            XMVectorScale(toFace(left), sc),
            XMVectorScale(toFace(up), sc),
            XMVectorScale(toFace(fwd), sc),
            XMVectorSetW(toFace(rel), 1.0f));
        UploadPose(a,i,historyValid,currModel,viewProj);

        if (d2 < 80.0 * 80.0) {
            XMFLOAT3 relF;
            XMStoreFloat3(&relF, toFace(rel));
            clusterSum.x += relF.x;
            clusterSum.y += relF.y;
            clusterSum.z += relF.z;
            ++nearCount;
        }
    }

    mCrowdVisible = minDist2 < 600.0 * 600.0;
    mExteriorCamera=player.exteriorCamera;
    mEva=player.eva;
    mHelmetOn=player.helmetWorn;
    mPlayerVisible = PosePlayer(player,dt,historyValid,camPos,faceX,faceY,faceZ,viewProj);
    mFramePtr->pilotPanel = {};
    for(int i=0;i<2;++i)for(int j=0;j<2;++j)mFramePtr->grips[i][j]={};
    if(mPlayerVisible && player.rover){
        using namespace RoverMesh;
        const auto left=Cross(player.seatForward,player.up);
        const auto local=[&](double x,double y,double z){
            return player.seatForward*x+left*y+player.up*z;
        };
        const auto origin=player.seatBase-camPos-local(SeatBase[0],SeatBase[1],SeatBase[2]);
        XMStoreFloat4(&mFramePtr->pilotPanel,XMVectorSetW(toFace(origin+local(2.38,-.028,1.69)),1.f));
        const auto axis=Normalize(local(SteeringAxis[0],SteeringAxis[1],SteeringAxis[2]));
        // The rover's forward/port/up frame is mirrored in world space.
        const auto port=Rotate(left,axis,-player.roverSteer*SteeringTurn);
        const auto top=Cross(axis,port);
        const auto shaft=top*std::cos(GripPitch)+axis*std::sin(GripPitch);
        const auto centre=origin+local(SteeringCentre[0],SteeringCentre[1],SteeringCentre[2])+top*GripOffset;
        for(int i=0;i<2;++i)for(int j=0;j<2;++j){
            const auto p=centre+port*(i?-SteeringRadius:SteeringRadius)+shaft*(j?.08:-.08);
            XMStoreFloat4(&mFramePtr->grips[i][j],XMVectorSetW(toFace(p),GripRadius));
        }
    } else if (mPlayerVisible && player.pilot.active) {
        const auto display = player.seatBase - camPos + player.seatForward * .56 + player.up * .36;
        XMStoreFloat4(&mFramePtr->pilotPanel, XMVectorSetW(toFace(display), 1.f));
        const auto left=Cross(player.seatForward,player.up);
        for(int i=0;i<2;++i){
            const auto& contact=player.pilot.hands[i];
            const auto axis=Cross(contact.reach,contact.inward);
            for(int j=0;j<2;++j){
                const auto p=contact.centre+axis*((j?1.:-1.)*(i?.050:.047));
                const auto at=player.seatBase-camPos+left*p.x+player.up*p.y+player.seatForward*p.z;
                XMStoreFloat4(&mFramePtr->grips[i][j],XMVectorSetW(toFace(at),.015f));
            }
        }
    } else if (mPlayerVisible && mPlayerWeaponValid) {
        const auto emitCap = [&](int slot, const EmPistol::EmCapsule& cap) {
            const Vec3d a = mPlayerWeaponWorld.TransformPoint(cap.a);
            const Vec3d b = mPlayerWeaponWorld.TransformPoint(cap.b);
            mFramePtr->grips[slot][0] = { float(a.x), float(a.y), float(a.z), cap.radius };
            mFramePtr->grips[slot][1] = { float(b.x), float(b.y), float(b.z), cap.radius };
        };
        emitCap(0, player.weapon.anchors.gripCapsule);
        emitCap(1, player.weapon.anchors.slideCapsule);
    }
    mVisible = mCrowdVisible || mPlayerVisible;
    mFramePtr->screen = { float(screenWidth), float(screenHeight), 1.0f / float(ShadowSize), float(DrawEnd()) };
    if (mPlayerVisible) ++nearCount; // Local origin is the eye, in camera-relative metres.

    if (mVisible && nearCount > 0) {
        // A lone player in first person only occupies a few metres in
        // light space, even with a long shadow on the ground. Keep the
        // wide footprint when other actors or the chase camera need it.
        const float span=mPlayerVisible && nearCount==1 && !mExteriorCamera ? 8.f : ShadowSpanM;
        XMFLOAT3 centre = { clusterSum.x / nearCount, clusterSum.y / nearCount, clusterSum.z / nearCount };
        const float distToCluster = std::sqrt(centre.x * centre.x + centre.y * centre.y + centre.z * centre.z);
        if (distToCluster > ShadowCentreLimitM) {
            // Pull shadow centre closer to camera when standing inside the spaceport so nearby actors stay sharp.
            const float pull = ShadowCentreLimitM / distToCluster;
            centre.x *= pull; centre.y *= pull; centre.z *= pull;
        }
        const XMVECTOR cVec = XMLoadFloat3(&centre);
        const XMVECTOR sunV = XMVector3Normalize(XMLoadFloat3(&sunFace));
        const XMVECTOR sUp = std::fabs(sunFace.y) < 0.95f ? XMVectorSet(0, 1, 0, 0) : XMVectorSet(1, 0, 0, 0);
        const XMMATRIX lightView = XMMatrixLookToLH(XMVectorAdd(cVec, XMVectorScale(sunV, ShadowEyeM)),
                                                    XMVectorNegate(sunV), sUp);
        const XMMATRIX lightProj = XMMatrixOrthographicLH(span, span, 1.0f, ShadowFarM);
        XMMATRIX shadowMat = lightView * lightProj;
        XMFLOAT4X4 stable;
        XMStoreFloat4x4(&stable, shadowMat);
        stable._41 += (std::round(stable._41 * ShadowSize * 0.5f) - stable._41 * ShadowSize * 0.5f) * 2.0f / ShadowSize;
        stable._42 += (std::round(stable._42 * ShadowSize * 0.5f) - stable._42 * ShadowSize * 0.5f) * 2.0f / ShadowSize;
        XMStoreFloat4x4(&mFramePtr->shadow, XMMatrixTranspose(XMLoadFloat4x4(&stable)));
        mFramePtr->shadowBox = { centre.x, centre.y, centre.z, 1.0f };
    } else {
        XMStoreFloat4x4(&mFramePtr->shadow, XMMatrixIdentity());
        mFramePtr->shadowBox = { 0, 0, 0, 0.0f };
    }
    // Keep CPU animation, boarding clocks and previous poses advancing even
    // off screen. Only the GPU work depends on the two independent frusta.
    SelectActors(viewProj);
}

void Characters::PoseBounds(const Actor& actor, XMVECTOR& lo, XMVECTOR& hi) const {
    // UploadPose has already advanced this CPU palette to the current frame.
    // Invert the dual encoding so the bounds follow exactly the rotations used for skinning.
    XMMATRIX bones[256]; // CHR1 joint limit
    for (uint32_t j = 0; j < mJointCount; ++j) {
        const auto& pose = actor.prevBones[j];
        const XMVECTOR q = XMLoadFloat4(&pose.real);
        const XMVECTOR t = XMQuaternionMultiply(XMQuaternionConjugate(q), XMLoadFloat4(&pose.dual));
        bones[j] = XMMatrixRotationQuaternion(q);
        bones[j].r[3] = XMVectorSetW(XMVectorScale(t, 2.f), 1.f);
    }

    lo = XMVectorReplicate(FLT_MAX);
    hi = XMVectorReplicate(-FLT_MAX);
    for (const auto& group : mModels[actor.model].groups) {
        const auto& ids = group.joints;
        const XMVECTOR p = XMLoadFloat3(&group.centre);
        const XMVECTOR anchor = XMVector3Transform(p, bones[ids[0]]);
        float spreadSq = 0.f;
        for (size_t k = 1; k < ids.size() && ids[k] != UINT16_MAX; ++k) {
            const XMVECTOR delta = XMVectorSubtract(XMVector3Transform(p, bones[ids[k]]), anchor);
            spreadSq = std::max(spreadSq, XMVectorGetX(XMVector3LengthSq(delta)));
        }
        // In coordinates centred on p and its dominant transformed position, that joint's
        // translation is zero. The other translations are bounded by the spread above.
        // Hemisphere alignment keeps |sum(w*q)| >= dominant weight. The resulting offset
        // is at most spread * sum(other weights) / dominant weight. Rotation preserves radius.
        const float radius = group.radius + group.blendRatio * std::sqrt(spreadSq) + .025f;
        const XMVECTOR pad = XMVectorReplicate(radius);
        lo = XMVectorMin(lo, XMVectorSubtract(anchor,pad));
        hi = XMVectorMax(hi, XMVectorAdd(anchor,pad));
    }
}

void Characters::SelectActors(FXMMATRIX viewProj) {
    mSkinActors.clear();
    mCameraActors.clear();
    mShadowActors.clear();
    const bool shadows = HasShadow();
    const XMMATRIX light = Shadow();
    // The light map is orthographic. A caster can reach any receiver along the direction
    // of increasing map depth, up to the entire depth span. Never clip to a ground plane.
    XMFLOAT4 ray = {};
    if (shadows) {
        const XMVECTOR axis = XMVector3Normalize(XMMatrixTranspose(light).r[2]);
        const XMVECTOR travel = XMVectorSetW(XMVectorScale(axis,ShadowFarM),0.f);
        XMStoreFloat4(&ray, XMVector4Transform(travel,viewProj));
    }
    // Keep an actor unless a single clip plane excludes the box at both ends of the sweep.
    auto overlaps = [&ray](FXMMATRIX modelToClip, FXMVECTOR lo, FXMVECTOR hi, bool sweep) {
        const XMMATRIX t = XMMatrixTranspose(modelToClip);
        auto outside = [&](FXMVECTOR plane, float motion) {
            const XMVECTOR corner = XMVectorSelect(lo,hi,XMVectorGreater(plane,XMVectorZero()));
            const float distance = XMVectorGetX(XMVector4Dot(plane,XMVectorSetW(corner,1.f)));
            return distance + (sweep ? std::max(0.f,motion) : 0.f) < 0.f;
        };
        return !outside(XMVectorAdd(t.r[3],t.r[0]),ray.w+ray.x) && !outside(XMVectorSubtract(t.r[3],t.r[0]),ray.w-ray.x)
            && !outside(XMVectorAdd(t.r[3],t.r[1]),ray.w+ray.y) && !outside(XMVectorSubtract(t.r[3],t.r[1]),ray.w-ray.y)
            && !outside(t.r[2],ray.z) && !outside(XMVectorSubtract(t.r[3],t.r[2]),ray.w-ray.z);
    };
    for (uint32_t i = DrawBegin(); i < DrawEnd(); ++i) {
        // Keep the entire owner, including tailored hands, helmet and held gear.
        bool camera = true, caster = shadows;
        if (i < mActors.size()) {
            const auto& actor = mActors[i];
            if (!actor.hasPrev || actor.poseRadius == 0.f) continue; // inactive or hidden sequence
            const XMMATRIX model = XMLoadFloat4x4(&actor.modelToFace);
            const XMMATRIX eye = model * viewProj, sun = model * light;
            // The coarse bound is cheap for distant actors. Only refine possible contributors.
            XMVECTOR hi = XMVectorReplicate(actor.poseRadius), lo = XMVectorNegate(hi);
            camera = overlaps(eye,lo,hi,false);
            caster = shadows && overlaps(sun,lo,hi,false);
            if (!camera && !caster) continue;
            PoseBounds(actor,lo,hi);
            camera = camera && overlaps(eye,lo,hi,false);
            caster = caster && overlaps(sun,lo,hi,false);
            if (caster && !camera) {
                // Include receiver reconstruction, normal bias and the full 3x3 PCF footprint.
                const XMVECTOR pad = XMVectorReplicate(.25f / std::max(std::fabs(actor.tint.w),1.e-6f));
                caster = overlaps(eye,XMVectorSubtract(lo,pad),XMVectorAdd(hi,pad),true);
            }
        }
        if (camera) mCameraActors.push_back(i);
        if (caster) mShadowActors.push_back(i);
        if (camera || caster) mSkinActors.push_back({i, camera ? 0u : 1u});
    }
    if (mShadowActors.empty()) mFramePtr->shadowBox.w = 0.f;
    mVisible = !mSkinActors.empty();
}

void Characters::SetFrameSlot(UINT slot) {
    mFrameSlot = slot & 1u;
    if (mBonesCurrBase) mBonesCurrPtr = reinterpret_cast<BonePose*>(mBonesCurrBase + size_t(mFrameSlot) * mBoneSlotBytes);
    if (mBonesPrevBase) mBonesPrevPtr = reinterpret_cast<BonePose*>(mBonesPrevBase + size_t(mFrameSlot) * mBoneSlotBytes);
    if (mInstanceBase) mInstancePtr = reinterpret_cast<InstanceGpu*>(mInstanceBase + size_t(mFrameSlot) * mInstanceSlotBytes);
    if (mFrameBase) mFramePtr = reinterpret_cast<FrameConstants*>(mFrameBase + size_t(mFrameSlot) * FrameSlotBytes);
}

void Characters::Skin(ID3D12GraphicsCommandList* cmd) {
    if (!mReady || !mVisible) return;
    if (mSkinnedReadable) {
        auto b = CD3DX12_RESOURCE_BARRIER::Transition(mSkinnedVertices.Get(),
            D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
        cmd->ResourceBarrier(1, &b);
        mSkinnedReadable = false;
    }
    cmd->SetComputeRootSignature(mSkinRoot.Get());
    cmd->SetPipelineState(mSkinPso.Get());
    cmd->SetComputeRootShaderResourceView(1, mRestVertices->GetGPUVirtualAddress());
    cmd->SetComputeRootShaderResourceView(2, mBonesCurr->GetGPUVirtualAddress() + UINT64(mFrameSlot) * mBoneSlotBytes);
    cmd->SetComputeRootShaderResourceView(3, mBonesPrev->GetGPUVirtualAddress() + UINT64(mFrameSlot) * mBoneSlotBytes);
    cmd->SetComputeRootShaderResourceView(4, mInstances->GetGPUVirtualAddress() + UINT64(mFrameSlot) * mInstanceSlotBytes);
    cmd->SetComputeRootUnorderedAccessView(5, mSkinnedVertices->GetGPUVirtualAddress());
    for (const auto& job : mSkinActors) {
        const uint32_t i = job.actor;
        const uint32_t vc = i == mActors.size() ? mLocalVertices : mModels[RenderActor(i).model].vertexCount;
        const uint32_t c[4] = { i, vc, job.positionOnly, 0u };
        cmd->SetComputeRoot32BitConstants(0, 4, c, 0);
        cmd->Dispatch((vc + 63u) / 64u, 1, 1);
    }
    auto b = CD3DX12_RESOURCE_BARRIER::Transition(mSkinnedVertices.Get(),
        D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    cmd->ResourceBarrier(1, &b);
    mSkinnedReadable = true;
}

void Characters::DrawShadows(ID3D12GraphicsCommandList* cmd,
                             const std::function<void(ID3D12GraphicsCommandList*, DirectX::FXMMATRIX)>& extra) {
    if (!HasShadow()) return;
    if (mShadowReadable) {
        auto b = CD3DX12_RESOURCE_BARRIER::Transition(mShadow.Get(),
            D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_DEPTH_WRITE);
        cmd->ResourceBarrier(1, &b);
        mShadowReadable = false;
    }
    auto dsv = mDsvHeap->GetCPUDescriptorHandleForHeapStart();
    cmd->OMSetRenderTargets(0, nullptr, FALSE, &dsv);
    cmd->ClearDepthStencilView(dsv, D3D12_CLEAR_FLAG_DEPTH, 1.0f, 0, 0, nullptr);
    CD3DX12_VIEWPORT vp(0.0f, 0.0f, float(ShadowSize), float(ShadowSize));
    CD3DX12_RECT rc(0, 0, ShadowSize, ShadowSize);
    cmd->RSSetViewports(1, &vp);
    cmd->RSSetScissorRects(1, &rc);
    cmd->SetGraphicsRootSignature(mDrawRoot.Get());
    cmd->SetPipelineState(mShadowPso.Get());
    cmd->SetGraphicsRootConstantBufferView(1, mConstants->GetGPUVirtualAddress() + UINT64(mFrameSlot) * FrameSlotBytes);
    cmd->SetGraphicsRootShaderResourceView(2, mSkinnedVertices->GetGPUVirtualAddress());
    cmd->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    cmd->IASetIndexBuffer(&mIndexView);
    for (uint32_t i : mShadowActors) {
        const auto& a = RenderActor(i);
        const auto& m = mModels[a.model];
        const uint32_t c[4] = { a.dstVertexOffset, i, 0u, 0u };
        cmd->SetGraphicsRoot32BitConstants(11, 4, c, 0);
        if (i == mActors.size()) {
            cmd->DrawIndexedInstanced(mLocalShadowCount, 1, mLocalFirst, 0, 0);
            auto cast=[&](GearRange range){
                if(range.count)cmd->DrawIndexedInstanced(range.count,1,range.first,0,0);
            };
            cast(mSleeves);
            if(mEva)cast(mPressureGear);
            if(mHelmetOn)cast(mHelmet);
        }
        else cmd->DrawIndexedInstanced(m.indexCount, 1, m.firstIndex, 0, 0);
    }
    if (extra) extra(cmd, Shadow());
    auto b = CD3DX12_RESOURCE_BARRIER::Transition(mShadow.Get(),
        D3D12_RESOURCE_STATE_DEPTH_WRITE, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
    cmd->ResourceBarrier(1, &b);
    mShadowReadable = true;
}

void Characters::Draw(ID3D12GraphicsCommandList* cmd, D3D12_GPU_VIRTUAL_ADDRESS frameCbv,
                      D3D12_GPU_DESCRIPTOR_HANDLE luts, D3D12_GPU_DESCRIPTOR_HANDLE planetMap,
                      D3D12_GPU_DESCRIPTOR_HANDLE cityShadow, D3D12_GPU_DESCRIPTOR_HANDLE shipShadow) {
    if (!mReady || !mVisible) return;
    cmd->SetGraphicsRootSignature(mDrawRoot.Get());
    cmd->SetPipelineState(mDrawPso.Get());
    cmd->SetGraphicsRootConstantBufferView(0, frameCbv);
    cmd->SetGraphicsRootConstantBufferView(1, mConstants->GetGPUVirtualAddress() + UINT64(mFrameSlot) * FrameSlotBytes);
    cmd->SetGraphicsRootShaderResourceView(2, mSkinnedVertices->GetGPUVirtualAddress());
    cmd->SetGraphicsRootShaderResourceView(3, mInstances->GetGPUVirtualAddress() + UINT64(mFrameSlot) * mInstanceSlotBytes);
    cmd->SetGraphicsRootShaderResourceView(4, mMaterials->GetGPUVirtualAddress());
    cmd->SetGraphicsRootDescriptorTable(5, luts);
    cmd->SetGraphicsRootDescriptorTable(6, planetMap);
    cmd->SetGraphicsRootDescriptorTable(7, mShadowSrv);
    cmd->SetGraphicsRootDescriptorTable(8, cityShadow);
    cmd->SetGraphicsRootDescriptorTable(9, shipShadow);
    cmd->SetGraphicsRootDescriptorTable(10, mTextureTable);
    cmd->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    cmd->IASetIndexBuffer(&mIndexView);
    for (uint32_t i : mCameraActors) {
        const auto& a = RenderActor(i);
        const auto& m = mModels[a.model];
        const bool local = i == mActors.size();
        uint32_t c[4] = { a.dstVertexOffset, i, local ? 1u : 0u, local && mEva ? 1u : 0u };
        cmd->SetGraphicsRoot32BitConstants(11, 4, c, 0);
        if (local) {
            cmd->DrawIndexedInstanced(mLocalCount,1,mLocalFirst,0,0);
            if(mExteriorCamera){
                // Continue the neck into the shell. Without the helmet
                // the face keeps the original character skin.
                const uint32_t head[4]={a.dstVertexOffset,i,0u,0u};
                cmd->SetGraphicsRoot32BitConstants(11,4,head,0);
                cmd->DrawIndexedInstanced(mLocalShadowCount-mLocalCount,1,mLocalFirst+mLocalCount,0,0);
            }
            c[3]|=2u;
            cmd->SetGraphicsRoot32BitConstants(11,4,c,0);
            auto draw=[&](GearRange range){
                if(range.count)cmd->DrawIndexedInstanced(range.count,1,range.first,0,0);
            };
            draw(mSleeves);
            if(mEva)draw(mPressureGear);
            // The camera is inside the helmet. Keep the shell in exterior
            // views and the shadow, and use the visor pass for first person.
            if(mHelmetOn && mExteriorCamera)draw(mHelmet);
        }
        else cmd->DrawIndexedInstanced(m.indexCount, 1, m.firstIndex, 0, 0);
    }
}
