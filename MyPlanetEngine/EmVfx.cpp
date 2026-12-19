#include "EmVfx.h"
#include "GpuHelpers.h"
#include <algorithm>
#include <cmath>
#include <cstring>

using namespace DirectX;

namespace {
    constexpr double kPi = 3.14159265358979323846;
    constexpr float kPiF = 3.14159265f;

    template <typename T>
    T ClampVal(T v, T lo, T hi) {
        return v < lo ? lo : (v > hi ? hi : v);
    }

    Vec3d SafeNormalize(const Vec3d& v, const Vec3d& fallback) {
        const double len = Length(v);
        return len > 1e-9 ? v * (1.0 / len) : fallback;
    }

    void BuildBasis(const Vec3d& n, Vec3d& tX, Vec3d& tY) {
        const Vec3d ref = std::abs(n.y) < 0.85 ? Vec3d{ 0.0, 1.0, 0.0 } : Vec3d{ 1.0, 0.0, 0.0 };
        tX = SafeNormalize(Cross(n, ref), Vec3d{ 1.0, 0.0, 0.0 });
        tY = Cross(n, tX);
    }

    XMFLOAT3 ToFace(const Vec3d& worldPos, const Vec3d& camPos,
                    const Vec3d& faceX, const Vec3d& faceY, const Vec3d& faceZ) {
        const Vec3d rel = worldPos - camPos;
        return { float(Dot(rel, faceX)), float(Dot(rel, faceY)), float(Dot(rel, faceZ)) };
    }

    XMFLOAT3 DirToFace(const Vec3d& dir, const Vec3d& faceX, const Vec3d& faceY, const Vec3d& faceZ) {
        return { float(Dot(dir, faceX)), float(Dot(dir, faceY)), float(Dot(dir, faceZ)) };
    }

    // Matches SceneExposure.hlsli (SUN_ILLUMINANCE = PI, EXPOSURE_COMPENSATION = 1.0) so emissive
    // arcs/sparks/lights stay crisp at Exolune noon and dramatic (never clipped) at lunar/planet night.
    float EstimateIlluminance(float sunElev, bool airless) {
        if (airless) {
            const float sunVis = ClampVal((sunElev + 0.008f) / 0.016f, 0.0f, 1.0f);
            return std::max(kPiF * sunVis * std::max(sunElev, 0.0f) + 0.00045f, 1.5e-4f);
        }
        const float direct = (sunElev > -0.01f)
            ? kPiF * std::pow(std::max(sunElev, 0.0f), 0.72f) * std::exp(-0.26f / std::max(sunElev + 0.08f, 0.08f))
            : 0.0f;
        const float twilight = 0.56f * std::exp(-std::max(0.0f, -sunElev) * 34.0f)
                             * ClampVal((sunElev + 0.14f) / 0.24f, 0.0f, 1.0f);
        const float sky = 0.16f * ClampVal((sunElev + 0.04f) / 0.30f, 0.0f, 1.0f) + twilight * 0.55f;
        return std::max(direct + sky, 1.5e-4f);
    }

    float EstimateExposure(float sunElev, bool airless) {
        const float illum = EstimateIlluminance(sunElev, airless);
        const float adaptLum = illum * (126000.0f / kPiF) * 0.18f / kPiF;
        const float key = std::min((1.03f - 2.0f / (2.0f + std::log10(adaptLum + 1.0f))) / 0.69f, 1.0f);
        return 2.0f * kPiF / illum * key;
    }

    void ComputeLightingTerms(float sunElev, bool airless,
                              XMFLOAT3& outSun, XMFLOAT3& outSky,
                              float& outEmissiveScale, float& outLightScale, float& outNightBoost) {
        const float estExp = EstimateExposure(sunElev, airless);
        const float nightT = ClampVal((-sunElev + 0.03f) / 0.14f, 0.0f, 1.0f);
        outNightBoost = 1.0f + 0.85f * nightT;
        outEmissiveScale = outNightBoost / std::max(estExp, 0.25f);
        // Keep dynamic point lights gently bounded at night so local adaptation never clips hands/cuffs to white.
        const float lightNightBoost = 1.0f + 0.15f * nightT;
        outLightScale = lightNightBoost / std::max(estExp, 0.25f);

        if (airless) {
            const float sunVis = ClampVal((sunElev + 0.008f) / 0.016f, 0.0f, 1.0f);
            const float s = kPiF * sunVis * std::max(sunElev, 0.08f);
            outSun = { s, s * 0.99f, s * 0.97f };
            // Earthshine + subtle bounce ambient so regolith clods remain readable near terminator.
            const float amb = std::max(0.035f * s, 0.00025f);
            outSky = { amb * 0.85f, amb * 0.95f, amb * 1.15f };
            return;
        }

        const float day = ClampVal((sunElev + 0.02f) / 0.22f, 0.0f, 1.0f);
        const float directMag = (sunElev > -0.01f)
            ? kPiF * std::pow(std::max(sunElev, 0.0f), 0.72f) * std::exp(-0.26f / std::max(sunElev + 0.08f, 0.08f))
            : 0.0f;
        const float warm = 1.0f - ClampVal((sunElev - 0.02f) / 0.24f, 0.0f, 1.0f);
        outSun = {
            directMag * (1.00f + 0.08f * warm),
            directMag * (0.98f - 0.24f * warm),
            directMag * (0.94f - 0.48f * warm)
        };
        const float twilight = 0.42f * std::exp(-std::max(0.0f, -sunElev) * 32.0f)
                             * ClampVal((sunElev + 0.14f) / 0.22f, 0.0f, 1.0f);
        const float skyMag = std::max(0.32f * day + twilight * 0.40f, 0.00018f);
        outSky = {
            skyMag * (0.76f + 0.16f * warm),
            skyMag * 0.88f,
            skyMag * (1.12f - 0.12f * warm)
        };
    }
}

EmVfx::~EmVfx() {
    for (UINT i = 0; i < InFlightCount; ++i) {
        if (mOverlayUpload[i] && mOverlayMapped[i]) {
            mOverlayUpload[i]->Unmap(0, nullptr);
            mOverlayMapped[i] = nullptr;
        }
        if (mCompositeUpload[i] && mCompositeMapped[i]) {
            mCompositeUpload[i]->Unmap(0, nullptr);
            mCompositeMapped[i] = nullptr;
        }
    }
}

float EmVfx::NextRand() {
    uint32_t x = mRng;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    mRng = x ? x : 0x5EEDBEEFu;
    return float(mRng & 0x00FFFFFFu) * (1.0f / 16777216.0f);
}

float EmVfx::RandRange(float lo, float hi) {
    return lo + (hi - lo) * NextRand();
}

Vec3d EmVfx::RandomConeDir(const Vec3d& axis, double halfAngleRad) {
    Vec3d tX, tY;
    BuildBasis(axis, tX, tY);
    const double cosMin = std::cos(ClampVal(halfAngleRad, 0.001, kPi * 0.495));
    const double cosTheta = cosMin + (1.0 - cosMin) * double(NextRand());
    const double sinTheta = std::sqrt(std::max(0.0, 1.0 - cosTheta * cosTheta));
    const double phi = 2.0 * kPi * double(NextRand());
    return SafeNormalize(axis * cosTheta + (tX * std::cos(phi) + tY * std::sin(phi)) * sinTheta, axis);
}

void EmVfx::Initialize(ID3D12Device* device,
                       DXGI_FORMAT compositeFormat,
                       DXGI_FORMAT overlayFormat,
                       DXGI_FORMAT depthFormat) {
    if (!device || mInitialized)
        return;

    // 1. Overlay root signature: b0 Frame CBV, b1 EmVfxFrame (16 root constants), t0 StructuredBuffer SRV.
    {
        CD3DX12_ROOT_PARAMETER params[3];
        params[0].InitAsConstantBufferView(0);
        params[1].InitAsConstants(UINT(sizeof(FrameConstantsGpu) / 4), 1);
        params[2].InitAsShaderResourceView(0);
        mOverlayRoot = CreateRootSignature(device, CD3DX12_ROOT_SIGNATURE_DESC(_countof(params), params));
    }

    // 2. Composite root signature: same + t1 descriptor table for SceneDepthSrv.
    {
        CD3DX12_DESCRIPTOR_RANGE depthRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 1);
        CD3DX12_ROOT_PARAMETER params[4];
        params[0].InitAsConstantBufferView(0);
        params[1].InitAsConstants(UINT(sizeof(FrameConstantsGpu) / 4), 1);
        params[2].InitAsShaderResourceView(0);
        params[3].InitAsDescriptorTable(1, &depthRange, D3D12_SHADER_VISIBILITY_PIXEL);
        mCompositeRoot = CreateRootSignature(device, CD3DX12_ROOT_SIGNATURE_DESC(_countof(params), params));
    }

    const auto vs = LoadShader(L"EmVfxVS.cso");
    const auto overlayPs = LoadShader(L"EmVfxPS.cso");
    const auto compositePs = LoadShader(L"EmVfxCompositePS.cso");

    // 3. Overlay PSO (mShip.OverlayTarget(), post-TAA, reversed-Z GREATER, premultiplied transmittance blend).
    {
        D3D12_GRAPHICS_PIPELINE_STATE_DESC desc = {};
        desc.pRootSignature = mOverlayRoot.Get();
        desc.VS = CD3DX12_SHADER_BYTECODE(vs.Get());
        desc.PS = CD3DX12_SHADER_BYTECODE(overlayPs.Get());
        desc.RasterizerState = CD3DX12_RASTERIZER_DESC(D3D12_DEFAULT);
        desc.RasterizerState.CullMode = D3D12_CULL_MODE_NONE;
        desc.BlendState = CD3DX12_BLEND_DESC(D3D12_DEFAULT);
        auto& rt = desc.BlendState.RenderTarget[0];
        rt.BlendEnable = TRUE;
        rt.SrcBlend = D3D12_BLEND_ONE;
        rt.DestBlend = D3D12_BLEND_SRC_ALPHA;
        rt.BlendOp = D3D12_BLEND_OP_ADD;
        rt.SrcBlendAlpha = D3D12_BLEND_ZERO;
        rt.DestBlendAlpha = D3D12_BLEND_SRC_ALPHA;
        rt.BlendOpAlpha = D3D12_BLEND_OP_ADD;
        rt.RenderTargetWriteMask = D3D12_COLOR_WRITE_ENABLE_ALL;
        desc.DepthStencilState = CD3DX12_DEPTH_STENCIL_DESC(D3D12_DEFAULT);
        desc.DepthStencilState.DepthEnable = TRUE;
        desc.DepthStencilState.DepthFunc = D3D12_COMPARISON_FUNC_GREATER;
        desc.DepthStencilState.DepthWriteMask = D3D12_DEPTH_WRITE_MASK_ZERO;
        desc.SampleMask = UINT_MAX;
        desc.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
        desc.NumRenderTargets = 1;
        desc.RTVFormats[0] = overlayFormat;
        desc.DSVFormat = depthFormat;
        desc.SampleDesc.Count = 1;
        Check(device->CreateGraphicsPipelineState(&desc, IID_PPV_ARGS(&mOverlayPso)),
              "EmVfx overlay PSO creation failed.");
    }

    // 4. Composite PSO (mComposite HdrFormat, before mGlare, manual reversed-Z + soft-depth fade, premultiplied alpha).
    {
        D3D12_GRAPHICS_PIPELINE_STATE_DESC desc = {};
        desc.pRootSignature = mCompositeRoot.Get();
        desc.VS = CD3DX12_SHADER_BYTECODE(vs.Get());
        desc.PS = CD3DX12_SHADER_BYTECODE(compositePs.Get());
        desc.RasterizerState = CD3DX12_RASTERIZER_DESC(D3D12_DEFAULT);
        desc.RasterizerState.CullMode = D3D12_CULL_MODE_NONE;
        desc.BlendState = CD3DX12_BLEND_DESC(D3D12_DEFAULT);
        auto& rt = desc.BlendState.RenderTarget[0];
        rt.BlendEnable = TRUE;
        rt.SrcBlend = D3D12_BLEND_ONE;
        rt.DestBlend = D3D12_BLEND_INV_SRC_ALPHA;
        rt.BlendOp = D3D12_BLEND_OP_ADD;
        rt.SrcBlendAlpha = D3D12_BLEND_ZERO;
        rt.DestBlendAlpha = D3D12_BLEND_ONE;
        rt.BlendOpAlpha = D3D12_BLEND_OP_ADD;
        rt.RenderTargetWriteMask = D3D12_COLOR_WRITE_ENABLE_RED | D3D12_COLOR_WRITE_ENABLE_GREEN | D3D12_COLOR_WRITE_ENABLE_BLUE;
        desc.DepthStencilState = CD3DX12_DEPTH_STENCIL_DESC(D3D12_DEFAULT);
        desc.DepthStencilState.DepthEnable = FALSE;
        desc.DepthStencilState.DepthWriteMask = D3D12_DEPTH_WRITE_MASK_ZERO;
        desc.SampleMask = UINT_MAX;
        desc.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
        desc.NumRenderTargets = 1;
        desc.RTVFormats[0] = compositeFormat;
        desc.DSVFormat = DXGI_FORMAT_UNKNOWN;
        desc.SampleDesc.Count = 1;
        Check(device->CreateGraphicsPipelineState(&desc, IID_PPV_ARGS(&mCompositePso)),
              "EmVfx composite PSO creation failed.");
    }

    // 5. Persistent in-flight upload buffers (zero per-shot allocations).
    const CD3DX12_RANGE noRead(0, 0);
    for (UINT i = 0; i < InFlightCount; ++i) {
        mOverlayUpload[i] = CreateBuffer(device, UINT64(MaxOverlayPrims) * sizeof(PrimGpu),
                                         D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
        Check(mOverlayUpload[i]->Map(0, &noRead, reinterpret_cast<void**>(&mOverlayMapped[i])),
              "EmVfx overlay upload map failed.");

        mCompositeUpload[i] = CreateBuffer(device, UINT64(MaxCompositePrims) * sizeof(PrimGpu),
                                           D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
        Check(mCompositeUpload[i]->Map(0, &noRead, reinterpret_cast<void**>(&mCompositeMapped[i])),
              "EmVfx composite upload map failed.");
    }

    mInitialized = true;
    Reset();
}

void EmVfx::Reset() {
    for (auto& a : mArcs) a.active = false;
    for (auto& s : mSparks) s.active = false;
    for (auto& r : mRipples) r.active = false;
    for (auto& d : mDebris) d.active = false;
    for (auto& p : mPuffs) p.active = false;
    for (auto& c : mCores) c.active = false;
    mLights[0].active = false;
    mLights[1].active = false;
    mOverlayCount = 0;
    mCompositeCount = 0;
}

void EmVfx::SpawnArc(const Vec3d& a, const Vec3d& b, float halfW, float life,
                     const XMFLOAT3& color, float intensity) {
    auto& slot = mArcs[mArcCursor++ % mArcs.size()];
    slot.active = true;
    slot.start = a;
    slot.end = b;
    slot.halfWidth = halfW;
    slot.age = 0.0f;
    slot.maxLife = life;
    slot.intensity = intensity;
    slot.seed = NextRand();
    slot.color = color;
}

void EmVfx::SpawnSpark(const Vec3d& pos, const Vec3d& birthPos, const Vec3d& vel, const Vec3d& up,
                       float life, float halfW, float maxStretch, float drag,
                       const XMFLOAT3& tint, float intensity) {
    auto& slot = mSparks[mSparkCursor++ % mSparks.size()];
    slot.active = true;
    slot.pos = pos;
    slot.birthPos = birthPos;
    slot.vel = vel;
    slot.up = up;
    slot.age = 0.0f;
    slot.maxLife = life;
    slot.halfWidth = halfW;
    slot.maxStretch = maxStretch;
    slot.drag = drag;
    slot.intensity = intensity;
    slot.seed = NextRand();
    slot.tint = tint;
}

void EmVfx::SpawnRipple(const Vec3d& pos, const Vec3d& normal, float r0, float r1, float life, float opacity) {
    auto& slot = mRipples[mRippleCursor++ % mRipples.size()];
    slot.active = true;
    slot.pos = pos;
    slot.normal = normal;
    slot.r0 = r0;
    slot.r1 = r1;
    slot.age = 0.0f;
    slot.maxLife = life;
    slot.opacity = opacity;
    slot.seed = NextRand();
}

void EmVfx::SpawnDebris(const Vec3d& pos, const Vec3d& vel, const Vec3d& up,
                        float life, float radius, float drag, float opacity,
                        float subtype, const XMFLOAT3& color) {
    auto& slot = mDebris[mDebrisCursor++ % mDebris.size()];
    slot.active = true;
    slot.pos = pos;
    slot.vel = vel;
    slot.up = up;
    slot.age = 0.0f;
    slot.maxLife = life;
    slot.radius = radius;
    slot.drag = drag;
    slot.spin = RandRange(0.0f, 6.283185f);
    slot.spinRate = RandRange(-14.0f, 14.0f);
    slot.opacity = opacity;
    slot.seed = NextRand();
    slot.subtype = subtype;
    slot.color = color;
}

void EmVfx::SpawnPuff(const Vec3d& pos, const Vec3d& vel, const Vec3d& up,
                      float life, float r0, float r1, float drag, float lift,
                      float opacity, float softDepth, bool ballisticVacuum,
                      const XMFLOAT3& color) {
    auto& slot = mPuffs[mPuffCursor++ % mPuffs.size()];
    slot.active = true;
    slot.pos = pos;
    slot.vel = vel;
    slot.up = up;
    slot.age = 0.0f;
    slot.maxLife = life;
    slot.r0 = r0;
    slot.r1 = r1;
    slot.drag = drag;
    slot.lift = lift;
    slot.spin = RandRange(0.0f, 6.283185f);
    slot.spinRate = RandRange(-2.4f, 2.4f);
    slot.opacity = opacity;
    slot.softDepth = softDepth;
    slot.seed = NextRand();
    slot.ballisticVacuum = ballisticVacuum;
    slot.color = color;
}

void EmVfx::SpawnCore(const Vec3d& pos, float r0, float r1, float life,
                      const XMFLOAT3& color, float intensity, float softDepth) {
    auto& slot = mCores[mCoreCursor++ % mCores.size()];
    slot.active = true;
    slot.pos = pos;
    slot.r0 = r0;
    slot.r1 = r1;
    slot.age = 0.0f;
    slot.maxLife = life;
    slot.intensity = intensity;
    slot.softDepth = softDepth;
    slot.color = color;
}

void EmVfx::OnShotFired(const Vec3d& muzzleWorld, const Vec3d& muzzleDirWorld,
                        const Vec3d& bodyCentre, bool airless) {
    const Vec3d dir = SafeNormalize(muzzleDirWorld, Vec3d{ 0.0, 0.0, 1.0 });
    const Vec3d up = SafeNormalize(muzzleWorld - bodyCentre, Vec3d{ 0.0, 1.0, 0.0 });
    Vec3d side = Cross(dir, up);
    if (Length(side) < 1e-6) {
        Vec3d tX, tY;
        BuildBasis(dir, tX, tY);
        side = tX;
    } else {
        side = Normalize(side);
    }

    const Vec3d crown = muzzleWorld + dir * 0.015;

    // 1. Primary forward ionized rail micro-arc needle (crisp 35-42 ms; tighter & shorter in vacuum).
    const double arcLen = airless ? double(RandRange(0.055f, 0.085f)) : double(RandRange(0.115f, 0.165f));
    const float arcW = airless ? RandRange(0.012f, 0.017f) : RandRange(0.017f, 0.024f);
    const float arcLife = airless ? 0.026f : 0.042f;
    const XMFLOAT3 arcCol = airless ? XMFLOAT3{ 0.72f, 0.86f, 1.00f } : XMFLOAT3{ 0.42f, 0.82f, 1.00f };
    SpawnArc(crown, crown + dir * arcLen, arcW, arcLife, arcCol, airless ? 3.0f : 3.6f);

    // 2. Twin lateral coilgun rail-port micro-vents (sharp electromagnetic discharge signature, NOT powder blast).
    const double ventLen = airless ? 0.032 : 0.058;
    const float ventLife = airless ? 0.022f : 0.030f;
    for (int sgn = -1; sgn <= 1; sgn += 2) {
        const Vec3d vDir = SafeNormalize(dir * 0.48 + side * (0.88 * double(sgn)), side * double(sgn));
        SpawnArc(crown + dir * 0.008, crown + dir * 0.008 + vDir * ventLen,
                 0.010f, ventLife, arcCol, 2.5f);
    }

    // 3. Pinpoint hot glare core (2-3 frames into mComposite before mGlare; compact so no cottony halo).
    SpawnCore(crown + dir * 0.020, 0.013f, 0.022f, 0.028f, { 0.76f, 0.94f, 1.00f }, 2.4f, 0.03f);

    // 4. Tight forward cone of fast tungsten rail-erosion micro-sparks (strictly forward of muzzle crown!).
    const int sparkCount = airless ? 6 : 9;
    for (int i = 0; i < sparkCount; ++i) {
        const Vec3d sDir = RandomConeDir(dir, 0.26);
        const double spd = double(RandRange(9.0f, 22.0f));
        const Vec3d startPos = crown + sDir * double(RandRange(0.018f, 0.048f));
        SpawnSpark(startPos, crown,
                   sDir * spd, up,
                   RandRange(0.11f, 0.24f),
                   RandRange(0.0016f, 0.0028f),
                   0.075f,
                   airless ? 0.0f : 2.8f,
                   { 1.00f, 0.96f, 0.88f },
                   RandRange(1.4f, 2.2f));
    }

    // 5. Faint powderless ionized ozone wisp (atmosphere ONLY; suppressed in airless lunar vacuum).
    if (!airless) {
        const Vec3d wDir = RandomConeDir(dir, 0.30);
        SpawnPuff(crown + dir * 0.040,
                  wDir * double(RandRange(0.65f, 1.25f)) + up * double(RandRange(0.14f, 0.28f)),
                  up,
                  RandRange(0.24f, 0.32f),
                  0.018f, 0.082f,
                  4.5f, 0.20f,
                  0.042f, 0.12f, false,
                  { 0.38f, 0.48f, 0.58f });
    }

    // 6. Slot 0 dynamic point light (cool electric-cyan flash; soft core avoids hand/cuff blowout at night).
    mLights[0].active = true;
    mLights[0].posWorld = muzzleWorld + dir * 0.135;
    mLights[0].age = 0.0f;
    mLights[0].maxLife = 0.048f;
    mLights[0].range = 8.5f;
    mLights[0].softR2 = 0.24f;
    mLights[0].peakPower = airless ? 1.50f : 1.75f;
    mLights[0].color = airless ? XMFLOAT3{ 0.78f, 0.90f, 1.00f } : XMFLOAT3{ 0.64f, 0.88f, 1.00f };
}

void EmVfx::OnImpact(const EmImpactEvent& ev, const Vec3d& bodyCentre) {
    const Vec3d up = SafeNormalize(ev.posWorld - bodyCentre, Vec3d{ 0.0, 1.0, 0.0 });
    const Vec3d n = SafeNormalize(ev.normalWorld, up);
    const Vec3d inDir = SafeNormalize(ev.incomingDir, n * -1.0);
    const Vec3d refl = SafeNormalize(inDir - n * (2.0 * Dot(inDir, n)), n);
    const Vec3d p = ev.posWorld + n * 0.020;
    const bool airless = ev.airless;

    auto setImpactLight = [&](const XMFLOAT3& col, float power, float range) {
        mLights[1].active = true;
        mLights[1].posWorld = ev.posWorld + n * 0.085;
        mLights[1].age = 0.0f;
        mLights[1].maxLife = 0.055f;
        mLights[1].range = range;
        mLights[1].softR2 = 0.08f;
        mLights[1].peakPower = power;
        mLights[1].color = col;
    };

    switch (ev.material) {
    case EmImpactMaterial::Metal: {
        const int count = ev.ricochet ? 28 : 20;
        for (int i = 0; i < count; ++i) {
            const bool alongRefl = (i % 3 != 0);
            const Vec3d axis = alongRefl ? SafeNormalize(refl * 0.75 + n * 0.25, n) : n;
            const Vec3d dir = RandomConeDir(axis, alongRefl ? 0.42 : 1.05);
            const double spd = double(RandRange(alongRefl ? 9.0f : 5.0f, ev.ricochet ? 26.0f : 21.0f));
            SpawnSpark(p + dir * double(RandRange(0.015f, 0.045f)), p, dir * spd, up,
                       RandRange(0.20f, 0.50f),
                       RandRange(0.0022f, 0.0040f),
                       0.17f,
                       airless ? 0.0f : 1.35f,
                       { 1.00f, 0.96f, 0.86f },
                       RandRange(1.8f, 3.0f));
        }
        SpawnArc(p, p + refl * double(RandRange(0.06f, 0.11f)), 0.022f, 0.036f,
                 { 1.00f, 0.84f, 0.52f }, ev.ricochet ? 3.4f : 2.6f);
        SpawnCore(p + n * 0.02, 0.055f, 0.11f, 0.050f, { 1.00f, 0.80f, 0.44f },
                  ev.ricochet ? 3.6f : 2.8f, 0.07f);
        if (!airless) {
            for (int i = 0; i < 2; ++i) {
                SpawnPuff(p, RandomConeDir(n, 0.75) * double(RandRange(0.8f, 2.0f)), up,
                          RandRange(0.30f, 0.45f), 0.05f, 0.22f, 3.8f, 0.30f,
                          0.22f, 0.20f, false, { 0.52f, 0.56f, 0.62f });
            }
        }
        setImpactLight({ 1.00f, 0.72f, 0.36f }, ev.ricochet ? 2.9f : 2.2f, 5.0f);
        break;
    }

    case EmImpactMaterial::Stone: {
        const int sparkCount = ev.ricochet ? 18 : 11;
        for (int i = 0; i < sparkCount; ++i) {
            const Vec3d axis = (i % 2 == 0) ? SafeNormalize(refl * 0.65 + n * 0.35, n) : n;
            const Vec3d sDir = RandomConeDir(axis, 0.75);
            SpawnSpark(p + sDir * double(RandRange(0.015f, 0.040f)), p, sDir * double(RandRange(5.0f, 15.0f)), up,
                       RandRange(0.16f, 0.36f), RandRange(0.0020f, 0.0034f), 0.16f,
                       airless ? 0.0f : 1.7f, { 1.00f, 0.86f, 0.62f }, RandRange(1.4f, 2.3f));
        }
        for (int i = 0; i < 12; ++i) {
            const float tone = RandRange(0.26f, 0.42f);
            SpawnDebris(p, RandomConeDir(n, 0.95) * double(RandRange(3.0f, 11.0f)), up,
                        RandRange(0.45f, 0.95f), RandRange(0.010f, 0.024f),
                        airless ? 0.0f : 0.45f, 0.92f, 0.0f,
                        { tone, tone * 0.97f, tone * 0.93f });
        }
        for (int i = 0; i < 5; ++i) {
            SpawnPuff(p + n * 0.03, RandomConeDir(n, 0.85) * double(RandRange(0.9f, 2.8f)), up,
                      airless ? 0.32f : RandRange(0.55f, 0.85f),
                      0.07f, airless ? 0.28f : 0.44f,
                      airless ? 0.2f : 3.2f, airless ? 0.0f : 0.22f,
                      0.46f, 0.28f, airless, { 0.46f, 0.44f, 0.41f });
        }
        SpawnCore(p + n * 0.02, 0.045f, 0.085f, 0.042f, { 1.00f, 0.78f, 0.46f }, 2.1f, 0.06f);
        setImpactLight({ 1.00f, 0.68f, 0.34f }, 1.6f, 4.4f);
        break;
    }

    case EmImpactMaterial::Wood: {
        for (int i = 0; i < 3; ++i) {
            const Vec3d sDir = RandomConeDir(n, 0.85);
            SpawnSpark(p + sDir * 0.02, p, sDir * double(RandRange(4.0f, 9.0f)), up,
                       RandRange(0.12f, 0.22f), 0.0020f, 0.12f, 2.0f, { 1.00f, 0.82f, 0.50f }, 1.2f);
        }
        for (int i = 0; i < 10; ++i) {
            const float shade = RandRange(0.75f, 1.15f);
            SpawnDebris(p, RandomConeDir(n, 0.95) * double(RandRange(2.8f, 9.8f)), up,
                        RandRange(0.45f, 0.88f), RandRange(0.012f, 0.028f),
                        0.65f, 0.92f, 0.0f, { 0.36f * shade, 0.24f * shade, 0.13f * shade });
        }
        for (int i = 0; i < 4; ++i) {
            SpawnPuff(p + n * 0.02, RandomConeDir(n, 0.85) * double(RandRange(0.8f, 2.2f)), up,
                      RandRange(0.42f, 0.65f), 0.06f, 0.30f, 3.6f, 0.16f,
                      0.36f, 0.22f, false, { 0.48f, 0.37f, 0.24f });
        }
        setImpactLight({ 1.00f, 0.72f, 0.40f }, 0.75f, 3.2f);
        break;
    }

    case EmImpactMaterial::Glass: {
        for (int i = 0; i < 7; ++i) {
            const Vec3d sDir = RandomConeDir(n, 0.80);
            SpawnSpark(p + sDir * 0.02, p, sDir * double(RandRange(5.0f, 13.5f)), up,
                       RandRange(0.14f, 0.28f), 0.0022f, 0.14f, airless ? 0.0f : 1.8f,
                       { 0.85f, 0.95f, 1.00f }, 1.8f);
        }
        for (int i = 0; i < 16; ++i) {
            SpawnDebris(p, RandomConeDir(n, 1.05) * double(RandRange(3.2f, 11.5f)), up,
                        RandRange(0.45f, 0.92f), RandRange(0.010f, 0.024f),
                        airless ? 0.0f : 0.40f, 0.86f, -1.0f, { 0.72f, 0.86f, 0.94f });
        }
        SpawnCore(p + n * 0.015, 0.042f, 0.078f, 0.038f, { 0.82f, 0.95f, 1.00f }, 2.2f, 0.05f);
        setImpactLight({ 0.76f, 0.92f, 1.00f }, 1.45f, 4.2f);
        break;
    }

    case EmImpactMaterial::Dirt: {
        for (int i = 0; i < 12; ++i) {
            const float shade = RandRange(0.75f, 1.15f);
            SpawnDebris(p, RandomConeDir(n, 0.85) * double(RandRange(2.8f, 9.5f)), up,
                        RandRange(0.50f, 0.95f), RandRange(0.012f, 0.028f),
                        0.55f, 0.92f, 0.0f, { 0.24f * shade, 0.18f * shade, 0.12f * shade });
        }
        for (int i = 0; i < 7; ++i) {
            SpawnPuff(p + n * 0.04, RandomConeDir(n, 0.75) * double(RandRange(1.2f, 3.4f)), up,
                      RandRange(0.65f, 0.98f), 0.10f, 0.62f, 2.8f, 0.24f,
                      0.52f, 0.34f, false, { 0.34f, 0.26f, 0.18f });
        }
        setImpactLight({ 1.00f, 0.70f, 0.38f }, 0.55f, 3.0f);
        break;
    }

    case EmImpactMaterial::Grass: {
        for (int i = 0; i < 10; ++i) {
            const bool blade = (i % 2 == 0);
            SpawnDebris(p, RandomConeDir(n, 0.88) * double(RandRange(2.5f, 8.8f)), up,
                        RandRange(0.45f, 0.85f), RandRange(0.011f, 0.024f),
                        0.75f, 0.88f, 0.0f,
                        blade ? XMFLOAT3{ 0.18f, 0.28f, 0.10f } : XMFLOAT3{ 0.26f, 0.20f, 0.13f });
        }
        for (int i = 0; i < 6; ++i) {
            SpawnPuff(p + n * 0.04, RandomConeDir(n, 0.78) * double(RandRange(1.1f, 3.0f)), up,
                      RandRange(0.60f, 0.88f), 0.09f, 0.54f, 3.0f, 0.22f,
                      0.45f, 0.32f, false, { 0.34f, 0.30f, 0.20f });
        }
        break;
    }

    case EmImpactMaterial::Sand: {
        for (int i = 0; i < 14; ++i) {
            const float shade = RandRange(0.85f, 1.12f);
            SpawnDebris(p, RandomConeDir(n, 0.85) * double(RandRange(3.0f, 10.8f)), up,
                        RandRange(0.45f, 0.85f), RandRange(0.009f, 0.020f),
                        0.50f, 0.86f, 0.0f, { 0.54f * shade, 0.45f * shade, 0.30f * shade });
        }
        for (int i = 0; i < 7; ++i) {
            SpawnPuff(p + n * 0.04, RandomConeDir(n, 0.78) * double(RandRange(1.2f, 3.5f)), up,
                      RandRange(0.62f, 0.92f), 0.10f, 0.64f, 2.9f, 0.18f,
                      0.50f, 0.34f, false, { 0.56f, 0.48f, 0.34f });
        }
        break;
    }

    case EmImpactMaterial::Snow: {
        for (int i = 0; i < 14; ++i) {
            SpawnDebris(p, RandomConeDir(n, 0.85) * double(RandRange(2.6f, 10.2f)), up,
                        RandRange(0.45f, 0.88f), RandRange(0.012f, 0.026f),
                        0.65f, 0.90f, 0.0f, { 0.84f, 0.89f, 0.94f });
        }
        for (int i = 0; i < 8; ++i) {
            SpawnPuff(p + n * 0.04, RandomConeDir(n, 0.82) * double(RandRange(1.2f, 3.8f)), up,
                      RandRange(0.70f, 1.05f), 0.11f, 0.72f, 2.7f, 0.14f,
                      0.56f, 0.36f, false, { 0.82f, 0.88f, 0.94f });
        }
        break;
    }

    case EmImpactMaterial::Water: {
        // Two concentric expanding capillary foam ripple rings on the water surface.
        SpawnRipple(ev.posWorld + n * 0.028, n, 0.14f, 1.52f, 0.58f, 0.78f);
        SpawnRipple(ev.posWorld + n * 0.032, n, 0.08f, 0.88f, 0.42f, 0.62f);

        // Crisp vertical geyser splash crown droplets.
        for (int i = 0; i < 18; ++i) {
            const Vec3d dir = RandomConeDir(n, 0.40);
            const double spd = double(RandRange(4.8f, 13.5f));
            SpawnDebris(ev.posWorld + n * 0.04, dir * spd, up,
                        RandRange(0.42f, 0.85f), RandRange(0.014f, 0.030f),
                        0.85f, RandRange(0.48f, 0.76f), 1.0f, { 0.80f, 0.90f, 0.95f });
        }
        for (int i = 0; i < 6; ++i) {
            SpawnPuff(ev.posWorld + n * 0.08, RandomConeDir(n, 0.55) * double(RandRange(1.6f, 4.4f)), up,
                      RandRange(0.50f, 0.78f), 0.13f, 0.74f, 3.0f, 0.16f,
                      0.44f, 0.36f, false, { 0.78f, 0.87f, 0.92f });
        }
        break;
    }

    case EmImpactMaterial::Regolith:
    default: {
        // Airless lunar surface: crisp impact sparks + zero-drag sweeping ballistic basalt ejecta,
        // NO hovering atmospheric dust clouds!
        const int sparkCount = ev.ricochet ? 16 : 10;
        for (int i = 0; i < sparkCount; ++i) {
            const Vec3d axis = (i % 2 == 0) ? SafeNormalize(refl * 0.65 + n * 0.35, n) : n;
            const Vec3d sDir = RandomConeDir(axis, 0.78);
            SpawnSpark(p + sDir * double(RandRange(0.015f, 0.040f)), p, sDir * double(RandRange(6.0f, 18.0f)), up,
                       RandRange(0.18f, 0.42f), RandRange(0.0022f, 0.0036f), 0.16f,
                       0.0f, { 1.00f, 0.88f, 0.66f }, RandRange(1.6f, 2.5f));
        }
        for (int i = 0; i < 18; ++i) {
            const float tone = RandRange(0.14f, 0.28f);
            SpawnDebris(p, RandomConeDir(n, 0.82) * double(RandRange(3.5f, 12.5f)), up,
                        RandRange(0.65f, 1.35f), RandRange(0.011f, 0.026f),
                        0.0f, 0.94f, 0.0f, { tone, tone * 0.99f, tone * 0.98f });
        }
        for (int i = 0; i < 3; ++i) {
            SpawnPuff(p + n * 0.03, RandomConeDir(n, 0.72) * double(RandRange(1.6f, 3.8f)), up,
                      0.34f, 0.08f, 0.32f, 0.0f, 0.0f,
                      0.38f, 0.24f, true, { 0.24f, 0.24f, 0.23f });
        }
        SpawnCore(p + n * 0.02, 0.048f, 0.090f, 0.044f, { 1.00f, 0.80f, 0.48f }, 2.2f, 0.06f);
        setImpactLight({ 1.00f, 0.70f, 0.36f }, 1.65f, 4.6f);
        break;
    }
    }
}

void EmVfx::Update(double dt, const Vec3d& localWind, double gravity, bool airless) {
    if (dt <= 0.0)
        return;
    dt = std::min(dt, 0.05);
    const float dtf = float(dt);
    mClock += dtf;
    if (mClock > 3600.0f) mClock -= 3600.0f;

    const double g = std::max(gravity, 0.0);

    for (auto& a : mArcs) {
        if (!a.active) continue;
        a.age += dtf;
        if (a.age >= a.maxLife) a.active = false;
    }

    for (auto& c : mCores) {
        if (!c.active) continue;
        c.age += dtf;
        if (c.age >= c.maxLife) c.active = false;
    }

    for (auto& r : mRipples) {
        if (!r.active) continue;
        r.age += dtf;
        if (r.age >= r.maxLife) r.active = false;
    }

    for (auto& s : mSparks) {
        if (!s.active) continue;
        s.age += dtf;
        if (s.age >= s.maxLife) { s.active = false; continue; }
        const double dragFactor = airless ? 1.0 : std::exp(-double(s.drag) * dt);
        s.vel = s.vel * dragFactor - s.up * (g * dt);
        if (!airless)
            s.vel = s.vel + localWind * (0.25 * dt);
        s.pos = s.pos + s.vel * dt;
    }

    for (auto& d : mDebris) {
        if (!d.active) continue;
        d.age += dtf;
        if (d.age >= d.maxLife) { d.active = false; continue; }
        const double dragFactor = airless ? 1.0 : std::exp(-double(d.drag) * dt);
        d.vel = d.vel * dragFactor - d.up * (g * dt);
        if (!airless)
            d.vel = d.vel + localWind * (0.30 * dt);
        d.pos = d.pos + d.vel * dt;
        d.spin += d.spinRate * dtf;
    }

    for (auto& p : mPuffs) {
        if (!p.active) continue;
        p.age += dtf;
        if (p.age >= p.maxLife) { p.active = false; continue; }
        if (p.ballisticVacuum || airless) {
            p.vel = p.vel - p.up * (g * dt);
        } else {
            const double dragFactor = std::exp(-double(p.drag) * dt);
            p.vel = localWind * 0.45 + (p.vel - localWind * 0.45) * dragFactor + p.up * (double(p.lift) * dt);
        }
        p.pos = p.pos + p.vel * dt;
        p.spin += p.spinRate * dtf;
    }

    for (auto& l : mLights) {
        if (!l.active) continue;
        l.age += dtf;
        if (l.age >= l.maxLife) l.active = false;
    }
}

void EmVfx::FillDynamicLights(const Vec3d& camPos,
                              const Vec3d& faceX, const Vec3d& faceY, const Vec3d& faceZ,
                              float sunElev, bool airless,
                              XMFLOAT4 outPos[2], XMFLOAT4 outColor[2]) const {
    XMFLOAT3 sunCol, skyCol;
    float emissiveScale = 1.0f, lightScale = 1.0f, nightBoost = 1.0f;
    ComputeLightingTerms(sunElev, airless, sunCol, skyCol, emissiveScale, lightScale, nightBoost);

    for (int i = 0; i < 2; ++i) {
        outPos[i] = { 0.0f, 0.0f, 0.0f, 0.0f };
        outColor[i] = { 0.0f, 0.0f, 0.0f, 0.24f };

        const auto& l = mLights[i];
        if (!l.active || l.age >= l.maxLife)
            continue;

        // Crisp 10 ms peak shoulder followed by fast exponential electric decay.
        const float u = ClampVal(l.age / std::max(l.maxLife, 1e-4f), 0.0f, 1.0f);
        const float env = (u < 0.22f)
            ? 1.0f - 0.10f * (u / 0.22f)
            : 0.90f * std::exp(-5.0f * (u - 0.22f) / 0.78f);
        if (env <= 0.005f)
            continue;

        const XMFLOAT3 fp = ToFace(l.posWorld, camPos, faceX, faceY, faceZ);
        const float invR2 = 1.0f / std::max(l.range * l.range, 0.25f);
        const float gain = l.peakPower * env * lightScale;

        outPos[i] = { fp.x, fp.y, fp.z, invR2 };
        outColor[i] = { l.color.x * gain, l.color.y * gain, l.color.z * gain, std::max(l.softR2, 0.04f) };
    }
}

void EmVfx::PrepareUpload(const Vec3d& camPos,
                          const Vec3d& faceX, const Vec3d& faceY, const Vec3d& faceZ,
                          const Vec3d& sunDirWorld, float sunElev, bool airless,
                          const std::vector<EmSlugTracer>& tracers) {
    mOverlayCount = 0;
    mCompositeCount = 0;
    if (!mInitialized)
        return;

    XMFLOAT3 sunCol, skyCol;
    float emissiveScale = 1.0f, lightScale = 1.0f, nightBoost = 1.0f;
    ComputeLightingTerms(sunElev, airless, sunCol, skyCol, emissiveScale, lightScale, nightBoost);

    const XMFLOAT3 sunFace = DirToFace(SafeNormalize(sunDirWorld, Vec3d{ 0.0, 1.0, 0.0 }), faceX, faceY, faceZ);
    mFrameConstants.emSunColor = { sunCol.x, sunCol.y, sunCol.z, airless ? 1.0f : 0.0f };
    mFrameConstants.emSkyColor = { skyCol.x, skyCol.y, skyCol.z, emissiveScale };
    mFrameConstants.emSunDirFace = { sunFace.x, sunFace.y, sunFace.z, mClock };
    mFrameConstants.emExtra = { nightBoost, 0.0f, 0.0f, 0.0f };

    PrimGpu* ov = mOverlayMapped[mFrameSlot];
    PrimGpu* cp = mCompositeMapped[mFrameSlot];
    UINT ovN = 0;
    UINT cpN = 0;

    auto pushOv = [&](const PrimGpu& p) {
        if (ovN < MaxOverlayPrims) ov[ovN++] = p;
    };
    auto pushCp = [&](const PrimGpu& p) {
        if (cpN < MaxCompositePrims) cp[cpN++] = p;
    };

    // --- OVERLAY PRIMITIVES (Post-TAA, Hardware Reversed-Z) ---

    // 1. Water impact ripple rings (Kind 3) first so splash streaks & sparks sit cleanly over them.
    for (const auto& r : mRipples) {
        if (!r.active) continue;
        const float u = ClampVal(r.age / r.maxLife, 0.0f, 1.0f);
        const float expand = 1.0f - (1.0f - u) * (1.0f - u);
        const float rad = r.r0 + (r.r1 - r.r0) * expand;
        const XMFLOAT3 pf = ToFace(r.pos, camPos, faceX, faceY, faceZ);
        const XMFLOAT3 nf = DirToFace(r.normal, faceX, faceY, faceZ);
        pushOv({
            { pf.x, pf.y, pf.z, 3.0f },
            { nf.x, nf.y, nf.z, rad },
            { 0.86f, 0.91f, 0.94f, r.opacity },
            { u, r.seed, 0.0f, 0.0f }
        });
    }

    // 2. Ballistic debris chips & water splash geyser streaks (Kind 4).
    for (const auto& d : mDebris) {
        if (!d.active) continue;
        const float u = ClampVal(d.age / d.maxLife, 0.0f, 1.0f);
        const XMFLOAT3 head = ToFace(d.pos, camPos, faceX, faceY, faceZ);
        if (d.subtype > 0.5f) {
            const double spd = Length(d.vel);
            const double maxWaterTrail = std::max(0.025, spd * std::max(double(d.age), 0.004));
            const double stretch = std::min(ClampVal(spd * 0.018, 0.025, 0.30), maxWaterTrail);
            const Vec3d dir = spd > 1e-4 ? d.vel * (1.0 / spd) : d.up;
            const XMFLOAT3 tail = ToFace(d.pos - dir * stretch, camPos, faceX, faceY, faceZ);
            pushOv({
                { tail.x, tail.y, tail.z, 4.0f },
                { head.x, head.y, head.z, d.radius },
                { d.color.x, d.color.y, d.color.z, d.opacity },
                { u, d.seed, 1.0f, d.spin }
            });
        } else {
            pushOv({
                { head.x, head.y, head.z, 4.0f },
                { 0.0f, 0.0f, 0.0f, d.radius },
                { d.color.x, d.color.y, d.color.z, d.opacity },
                { u, d.seed, d.subtype, d.spin }
            });
        }
    }

    // 3. Incandescent velocity-stretched metallic/tungsten sparks (Kind 2).
    // Strictly clamped to traveled distance from birthPos so tails NEVER reach behind muzzle/camera or hit wall!
    for (const auto& s : mSparks) {
        if (!s.active) continue;
        const float u = ClampVal(s.age / s.maxLife, 0.0f, 1.0f);
        const double spd = Length(s.vel);
        const Vec3d dir = spd > 1e-4 ? s.vel * (1.0 / spd) : s.up;
        const double traveled = std::max(0.004, Dot(s.pos - s.birthPos, dir));
        const double capLen = std::min(traveled, double(s.maxStretch));
        const double stretch = std::min(std::max(spd * 0.010, 0.008), capLen);
        const XMFLOAT3 tail = ToFace(s.pos - dir * stretch, camPos, faceX, faceY, faceZ);
        const XMFLOAT3 head = ToFace(s.pos, camPos, faceX, faceY, faceZ);
        pushOv({
            { tail.x, tail.y, tail.z, 2.0f },
            { head.x, head.y, head.z, s.halfWidth },
            { s.tint.x, s.tint.y, s.tint.z, s.intensity },
            { u, s.seed, 0.0f, 0.0f }
        });
    }

    // 4. Traveling kinetic tungsten micro-slug tracer streaks (Kind 1).
    for (size_t idx = 0; idx < tracers.size(); ++idx) {
        const auto& tr = tracers[idx];
        const Vec3d seg = tr.headWorld - tr.tailWorld;
        if (Length(seg) < 0.05) continue;
        const XMFLOAT3 tail = ToFace(tr.tailWorld, camPos, faceX, faceY, faceZ);
        const XMFLOAT3 head = ToFace(tr.headWorld, camPos, faceX, faceY, faceZ);
        const float u = ClampVal(tr.age / std::max(tr.maxLife, 1e-4f), 0.0f, 1.0f);
        const float halfW = tr.ricochet ? 0.0045f : 0.0065f;
        const float inten = (tr.ricochet ? 2.9f : 3.9f) * (1.0f - 0.30f * u);
        pushOv({
            { tail.x, tail.y, tail.z, 1.0f },
            { head.x, head.y, head.z, halfW },
            { 1.00f, 0.92f, 0.78f, inten },
            { u, float((idx * 37u + 13u) & 255u) / 255.0f, tr.ricochet ? 1.0f : 0.0f, 0.0f }
        });
    }

    // 5. Muzzle EM micro-arc wedges & impact spark arcs (Kind 0).
    for (const auto& a : mArcs) {
        if (!a.active) continue;
        const float u = ClampVal(a.age / a.maxLife, 0.0f, 1.0f);
        const XMFLOAT3 pf0 = ToFace(a.start, camPos, faceX, faceY, faceZ);
        const XMFLOAT3 pf1 = ToFace(a.end, camPos, faceX, faceY, faceZ);
        pushOv({
            { pf0.x, pf0.y, pf0.z, 0.0f },
            { pf1.x, pf1.y, pf1.z, a.halfWidth * (1.0f + 0.18f * u) },
            { a.color.x, a.color.y, a.color.z, a.intensity },
            { u, a.seed, 0.0f, 0.0f }
        });
    }

    // --- COMPOSITE PRIMITIVES (Pre-Glare, Soft-Depth Fade via SceneDepthSrv) ---

    // 6. Soft-depth impact dust / soil / snow / water mist puffs & muzzle ozone wisps (Kind 5).
    for (const auto& p : mPuffs) {
        if (!p.active) continue;
        const float u = ClampVal(p.age / p.maxLife, 0.0f, 1.0f);
        const float expand = std::sqrt(u);
        const float rad = p.r0 + (p.r1 - p.r0) * expand;
        const XMFLOAT3 pf = ToFace(p.pos, camPos, faceX, faceY, faceZ);
        pushCp({
            { pf.x, pf.y, pf.z, 5.0f },
            { 0.0f, 0.0f, 0.0f, rad },
            { p.color.x, p.color.y, p.color.z, p.opacity },
            { u, p.seed, p.softDepth, p.spin }
        });
    }

    // 7. Compact hot emissive bloom cores feeding physical mGlare (Kind 6).
    for (const auto& c : mCores) {
        if (!c.active) continue;
        const float u = ClampVal(c.age / c.maxLife, 0.0f, 1.0f);
        const float rad = c.r0 + (c.r1 - c.r0) * u;
        const XMFLOAT3 pf = ToFace(c.pos, camPos, faceX, faceY, faceZ);
        pushCp({
            { pf.x, pf.y, pf.z, 6.0f },
            { 0.0f, 0.0f, 0.0f, rad },
            { c.color.x, c.color.y, c.color.z, c.intensity },
            { u, 0.0f, c.softDepth, 0.0f }
        });
    }

    mOverlayCount = ovN;
    mCompositeCount = cpN;
}

void EmVfx::DrawComposite(ID3D12GraphicsCommandList* cmd,
                          D3D12_GPU_VIRTUAL_ADDRESS frameCbv,
                          D3D12_GPU_DESCRIPTOR_HANDLE sceneDepthSrv) const {
    if (!mInitialized || !cmd || mCompositeCount == 0)
        return;

    cmd->SetGraphicsRootSignature(mCompositeRoot.Get());
    cmd->SetPipelineState(mCompositePso.Get());
    cmd->SetGraphicsRootConstantBufferView(0, frameCbv);
    cmd->SetGraphicsRoot32BitConstants(1, UINT(sizeof(FrameConstantsGpu) / 4), &mFrameConstants, 0);
    cmd->SetGraphicsRootShaderResourceView(2, mCompositeUpload[mFrameSlot]->GetGPUVirtualAddress());
    cmd->SetGraphicsRootDescriptorTable(3, sceneDepthSrv);
    cmd->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLESTRIP);
    cmd->DrawInstanced(4, mCompositeCount, 0, 0);
}

void EmVfx::DrawOverlay(ID3D12GraphicsCommandList* cmd,
                        D3D12_GPU_VIRTUAL_ADDRESS frameCbv) const {
    if (!mInitialized || !cmd || mOverlayCount == 0)
        return;

    cmd->SetGraphicsRootSignature(mOverlayRoot.Get());
    cmd->SetPipelineState(mOverlayPso.Get());
    cmd->SetGraphicsRootConstantBufferView(0, frameCbv);
    cmd->SetGraphicsRoot32BitConstants(1, UINT(sizeof(FrameConstantsGpu) / 4), &mFrameConstants, 0);
    cmd->SetGraphicsRootShaderResourceView(2, mOverlayUpload[mFrameSlot]->GetGPUVirtualAddress());
    cmd->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLESTRIP);
    cmd->DrawInstanced(4, mOverlayCount, 0, 0);
}
