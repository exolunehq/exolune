// Weapon.cpp - WPN1 v1 loader & DX12 Forward HDR / local shadow renderer.
#include "Weapon.h"
#include "GpuHelpers.h"
#include <wincodec.h>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <fstream>
#include <stdexcept>

using namespace DirectX;
using Microsoft::WRL::ComPtr;

namespace {
struct WpnReader {
    std::ifstream file;
    explicit WpnReader(const std::wstring& path) : file(path, std::ios::binary) {}
    bool ok() const { return bool(file); }
    void bytes(void* p, size_t n) {
        if (n && !file.read(static_cast<char*>(p), n))
            throw std::runtime_error("Weapon pack truncated.");
    }
    template <class T> T read() {
        T v = {};
        bytes(&v, sizeof(v));
        return v;
    }
    void magic(const char* expected) {
        char m[8] = {};
        bytes(m, 8);
        if (std::memcmp(m, expected, 8) != 0)
            throw std::runtime_error("Unsupported weapon pack magic.");
    }
    void end() {
        if (file.peek() != EOF)
            throw std::runtime_error("Unexpected trailing data in weapon pack.");
    }
};

void DecodePng(IWICImagingFactory* factory, const std::vector<uint8_t>& png,
               UINT& width, UINT& height, std::vector<uint8_t>& rgba) {
    ComPtr<IWICStream> stream;
    Check(factory->CreateStream(&stream), "Weapon WIC stream creation failed.");
    Check(stream->InitializeFromMemory(const_cast<BYTE*>(png.data()), DWORD(png.size())), "Weapon WIC stream init failed.");
    ComPtr<IWICBitmapDecoder> decoder;
    Check(factory->CreateDecoderFromStream(stream.Get(), nullptr, WICDecodeMetadataCacheOnDemand, &decoder), "Weapon PNG unreadable.");
    ComPtr<IWICBitmapFrameDecode> frame;
    Check(decoder->GetFrame(0, &frame), "Weapon PNG frame unreadable.");
    ComPtr<IWICFormatConverter> converter;
    Check(factory->CreateFormatConverter(&converter), "Weapon WIC converter failed.");
    Check(converter->Initialize(frame.Get(), GUID_WICPixelFormat32bppRGBA, WICBitmapDitherTypeNone, nullptr, 0.0,
                                WICBitmapPaletteTypeCustom), "Weapon PNG RGBA conversion failed.");
    Check(converter->GetSize(&width, &height), "Weapon PNG dimensions unreadable.");
    rgba.resize(size_t(width) * height * 4);
    Check(converter->CopyPixels(nullptr, width * 4, UINT(rgba.size()), rgba.data()), "Weapon PNG copy failed.");
}

// Precomputed sRGB <-> linear helpers so mipmaps of albedo/emissive preserve energy without darkening.
const std::array<float, 256>& SrgbToLinearLut() {
    static const std::array<float, 256> lut = []() {
        std::array<float, 256> t{};
        for (int i = 0; i < 256; ++i) {
            const float c = float(i) / 255.0f;
            t[size_t(i)] = c <= 0.04045f ? c / 12.92f : std::pow((c + 0.055f) / 1.055f, 2.4f);
        }
        return t;
    }();
    return lut;
}

inline uint8_t LinearToSrgbByte(float lin) {
    const float c = std::min(std::max(lin, 0.0f), 1.0f);
    const float s = c <= 0.0031308f ? c * 12.92f : 1.055f * std::pow(c, 1.0f / 2.4f) - 0.055f;
    return uint8_t(std::min(std::max(int(std::lround(s * 255.0f)), 0), 255));
}

std::vector<uint8_t> DownsampleRgba2x(const std::vector<uint8_t>& src, UINT width, UINT height, bool srgb) {
    const UINT w = std::max(width / 2u, 1u), h = std::max(height / 2u, 1u);
    std::vector<uint8_t> dst(size_t(w) * h * 4);
    const auto& s2l = SrgbToLinearLut();
    for (UINT y = 0; y < h; ++y) {
        const UINT y0 = std::min(2u * y, height - 1u);
        const UINT y1 = std::min(2u * y + 1u, height - 1u);
        for (UINT x = 0; x < w; ++x) {
            const UINT x0 = std::min(2u * x, width - 1u);
            const UINT x1 = std::min(2u * x + 1u, width - 1u);
            const size_t i00 = (size_t(y0) * width + x0) * 4u;
            const size_t i10 = (size_t(y0) * width + x1) * 4u;
            const size_t i01 = (size_t(y1) * width + x0) * 4u;
            const size_t i11 = (size_t(y1) * width + x1) * 4u;
            const size_t o = (size_t(y) * w + x) * 4u;
            for (UINT c = 0; c < 4u; ++c) {
                if (srgb && c < 3u) {
                    const float avg = 0.25f * (s2l[src[i00 + c]] + s2l[src[i10 + c]] + s2l[src[i01 + c]] + s2l[src[i11 + c]]);
                    dst[o + c] = LinearToSrgbByte(avg);
                } else {
                    const UINT sum = UINT(src[i00 + c]) + UINT(src[i10 + c]) + UINT(src[i01 + c]) + UINT(src[i11 + c]);
                    dst[o + c] = uint8_t((sum + 2u) / 4u);
                }
            }
        }
    }
    return dst;
}

inline XMMATRIX LoadMat4f(const EmPistol::Mat4f& mat) {
    XMFLOAT4X4 f;
    std::memcpy(&f, mat.m, sizeof(f));
    return XMLoadFloat4x4(&f);
}

inline Vec3d ToVec3d(const XMFLOAT3& v) {
    return { double(v.x), double(v.y), double(v.z) };
}
} // namespace

const Weapon::Anchor* Weapon::FindAnchor(const char* name) const {
    if (!name) return nullptr;
    for (const auto& a : mAnchors) {
        if (a.name == name) return &a;
    }
    return nullptr;
}

void Weapon::ApplyAnchors(EmPistol::EmPistolAnchors& dst) const {
    if (!mReady) return;
    if (const auto* a = FindAnchor("grip_right")) {
        dst.gripRight.centre = ToVec3d(a->pos);
        dst.gripRight.reach = Normalize(ToVec3d(a->fwd));
        dst.gripRight.inward = Normalize(ToVec3d(a->up));
    }
    if (const auto* a = FindAnchor("grip_left")) {
        dst.gripLeft.centre = ToVec3d(a->pos);
        dst.gripLeft.reach = Normalize(ToVec3d(a->fwd));
        dst.gripLeft.inward = Normalize(ToVec3d(a->up));
    }
    if (const auto* a = FindAnchor("muzzle")) {
        dst.muzzlePos = ToVec3d(a->pos);
        dst.muzzleFwd = Normalize(ToVec3d(a->fwd));
        dst.muzzleUp = Normalize(ToVec3d(a->up));
    }
    if (const auto* a = FindAnchor("sight_rear")) dst.sightRear = ToVec3d(a->pos);
    if (const auto* a = FindAnchor("sight_front")) dst.sightFront = ToVec3d(a->pos);
    if (const auto* a = FindAnchor("trigger_pivot")) dst.triggerPivot = ToVec3d(a->pos);
    if (const auto* a = FindAnchor("mag_axis")) dst.magAxis = Normalize(ToVec3d(a->fwd));
}

void Weapon::Initialize(ID3D12Device* device, ID3D12GraphicsCommandList* cmd,
                        ID3D12DescriptorHeap* heap, UINT baseDescriptor,
                        const std::wstring& wpnPath,
                        DXGI_FORMAT hdrFormat, DXGI_FORMAT sunFormat, DXGI_FORMAT velocityFormat) {
    mReady = false;
    mVisible = false;
    mHasPrev = false;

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
    mTextureTable = gpuAt(0);

    CD3DX12_HEAP_PROPERTIES gpuHeap(D3D12_HEAP_TYPE_DEFAULT);

    // Always bind valid 1x1 white fallback SRVs across all 4 slots so descriptor heap stays valid even if pack is absent.
    {
        auto fbDesc = CD3DX12_RESOURCE_DESC::Tex2D(DXGI_FORMAT_R8G8B8A8_UNORM_SRGB, 1, 1, 1, 1);
        Check(device->CreateCommittedResource(&gpuHeap, D3D12_HEAP_FLAG_NONE, &fbDesc, D3D12_RESOURCE_STATE_COPY_DEST,
                                              nullptr, IID_PPV_ARGS(&mFallbackTex)), "Weapon fallback texture failed.");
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
            device->CreateShaderResourceView(mFallbackTex.Get(), &srv, cpuAt(i));
    }

    if (wpnPath.empty()) return;
    WpnReader r(wpnPath);
    if (!r.ok()) return; // Graceful disable if asset pack is absent.

    // 1. Parse WPN1 v1 header (64 B).
    r.magic("WPN1\0\0\0\0");
    const uint32_t version = r.read<uint32_t>();
    if (version != 1u) throw std::runtime_error("Unsupported WPN1 version.");
    const uint32_t nv = r.read<uint32_t>();
    const uint32_t ni = r.read<uint32_t>();
    const uint32_t nDraws = r.read<uint32_t>();
    const uint32_t nMats = r.read<uint32_t>();
    const uint32_t nTex = r.read<uint32_t>();
    const uint32_t nParts = r.read<uint32_t>();
    const uint32_t nAnchors = r.read<uint32_t>();
    mBoundsLo = r.read<XMFLOAT3>();
    mBoundsHi = r.read<XMFLOAT3>();
    if (!nv || !ni || (ni % 3u) || !nDraws || !nMats || nMats > 32u || nTex > MaxTextures || nParts != PartCount || nAnchors > 64u)
        throw std::runtime_error("WPN1 header budget invalid.");

    // 2. Decode and upload cooked textures (PNG sRGB / BC5 raw mips / PNG linear).
    ComPtr<IWICImagingFactory> wic;
    mTextures.resize(nTex);
    for (uint32_t t = 0; t < nTex; ++t) {
        const uint32_t w = r.read<uint32_t>();
        const uint32_t h = r.read<uint32_t>();
        const uint32_t mips = r.read<uint32_t>();
        const uint32_t fmt = r.read<uint32_t>();
        const uint32_t byteSize = r.read<uint32_t>();
        if (!w || !h || w != h || (w & (w - 1u)) || mips < 1u || mips > 13u || fmt > 2u || !byteSize)
            throw std::runtime_error("WPN1 texture header invalid.");
        std::vector<uint8_t> raw(byteSize);
        r.bytes(raw.data(), byteSize);

        const DXGI_FORMAT dxgiFmt = fmt == 0u ? DXGI_FORMAT_R8G8B8A8_UNORM_SRGB
                                  : fmt == 1u ? DXGI_FORMAT_BC5_UNORM
                                              : DXGI_FORMAT_R8G8B8A8_UNORM;
        auto desc = CD3DX12_RESOURCE_DESC::Tex2D(dxgiFmt, w, h, 1, UINT16(mips));
        Check(device->CreateCommittedResource(&gpuHeap, D3D12_HEAP_FLAG_NONE, &desc, D3D12_RESOURCE_STATE_COPY_DEST,
                                              nullptr, IID_PPV_ARGS(&mTextures[t])), "Weapon texture alloc failed.");
        auto stage = CreateBuffer(device, GetRequiredIntermediateSize(mTextures[t].Get(), 0, mips),
                                  D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);

        std::vector<D3D12_SUBRESOURCE_DATA> subs;
        subs.reserve(mips);
        std::vector<std::vector<uint8_t>> mipBuffers; // keep decoded RGBA mip storage alive through UpdateSubresources

        if (fmt == 1u) {
            size_t offset = 0;
            for (uint32_t m = 0; m < mips; ++m) {
                const uint32_t s = std::max(w >> m, 1u);
                const size_t blocks = std::max((s + 3u) / 4u, 1u);
                const size_t rowPitch = blocks * 16u;
                const size_t slicePitch = blocks * blocks * 16u;
                if (offset + slicePitch > raw.size())
                    throw std::runtime_error("WPN1 BC5 texture truncated.");
                subs.push_back({ raw.data() + offset, LONG_PTR(rowPitch), LONG_PTR(slicePitch) });
                offset += slicePitch;
            }
            if (offset != raw.size())
                throw std::runtime_error("WPN1 BC5 texture byte count mismatch.");
        } else {
            if (!wic) {
                CoInitializeEx(nullptr, COINIT_MULTITHREADED);
                Check(CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&wic)),
                      "Weapon WIC factory failed.");
            }
            UINT dw = 0, dh = 0;
            std::vector<uint8_t> baseRgba;
            DecodePng(wic.Get(), raw, dw, dh, baseRgba);
            if (dw != w || dh != h)
                throw std::runtime_error("WPN1 PNG dimensions mismatch.");
            mipBuffers.reserve(mips);
            mipBuffers.push_back(std::move(baseRgba));
            const bool isSrgb = (fmt == 0u);
            UINT curW = w, curH = h;
            for (uint32_t m = 1u; m < mips; ++m) {
                mipBuffers.push_back(DownsampleRgba2x(mipBuffers.back(), curW, curH, isSrgb));
                curW = std::max(curW / 2u, 1u);
                curH = std::max(curH / 2u, 1u);
            }
            curW = w; curH = h;
            for (uint32_t m = 0; m < mips; ++m) {
                const size_t rowPitch = size_t(curW) * 4u;
                const size_t slicePitch = rowPitch * curH;
                subs.push_back({ mipBuffers[m].data(), LONG_PTR(rowPitch), LONG_PTR(slicePitch) });
                curW = std::max(curW / 2u, 1u);
                curH = std::max(curH / 2u, 1u);
            }
        }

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
        device->CreateShaderResourceView(mTextures[t].Get(), &srv, cpuAt(t));
    }

    // 3. Read materials, draws, anchors, vertices and indices.
    std::vector<MaterialGpu> materials(nMats);
    r.bytes(materials.data(), materials.size() * sizeof(MaterialGpu));

    mDraws.resize(nDraws);
    for (uint32_t i = 0; i < nDraws; ++i) {
        mDraws[i].firstIndex = r.read<uint32_t>();
        mDraws[i].indexCount = r.read<uint32_t>();
        mDraws[i].materialId = r.read<uint32_t>();
        if (mDraws[i].firstIndex + mDraws[i].indexCount > ni || mDraws[i].materialId >= nMats)
            throw std::runtime_error("WPN1 draw range invalid.");
    }

    mAnchors.clear();
    mAnchors.reserve(nAnchors);
    for (uint32_t i = 0; i < nAnchors; ++i) {
        char nameBuf[24] = {};
        r.bytes(nameBuf, 24);
        nameBuf[23] = '\0';
        Anchor a;
        a.name = nameBuf;
        a.pos = r.read<XMFLOAT3>();
        a.fwd = r.read<XMFLOAT3>();
        a.up = r.read<XMFLOAT3>();
        a.extra = r.read<float>();
        mAnchors.push_back(std::move(a));
    }

    std::vector<VertexGpu> vertices(nv);
    std::vector<uint32_t> indices(ni);
    r.bytes(vertices.data(), vertices.size() * sizeof(VertexGpu));
    r.bytes(indices.data(), indices.size() * sizeof(uint32_t));
    r.end();

    // 4. Upload static GPU buffers and allocate per-frame dynamic constants + zeroed CharFrame fallback.
    auto uploadBuf = [&](const void* data, size_t bytes, D3D12_RESOURCE_STATES finalState) {
        auto buf = CreateBuffer(device, bytes, D3D12_HEAP_TYPE_DEFAULT, D3D12_RESOURCE_STATE_COPY_DEST);
        auto stage = CreateBuffer(device, bytes, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
        void* ptr = nullptr;
        CD3DX12_RANGE none(0, 0);
        Check(stage->Map(0, &none, &ptr), "Weapon upload map failed.");
        std::memcpy(ptr, data, bytes);
        stage->Unmap(0, nullptr);
        cmd->CopyBufferRegion(buf.Get(), 0, stage.Get(), 0, bytes);
        auto b = CD3DX12_RESOURCE_BARRIER::Transition(buf.Get(), D3D12_RESOURCE_STATE_COPY_DEST, finalState);
        cmd->ResourceBarrier(1, &b);
        mUploads.push_back(stage);
        return buf;
    };

    mVertices = uploadBuf(vertices.data(), vertices.size() * sizeof(VertexGpu), D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    mIndices = uploadBuf(indices.data(), indices.size() * sizeof(uint32_t), D3D12_RESOURCE_STATE_INDEX_BUFFER);
    mMaterials = uploadBuf(materials.data(), materials.size() * sizeof(MaterialGpu), D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
    mIndexView = { mIndices->GetGPUVirtualAddress(), UINT(indices.size() * sizeof(uint32_t)), DXGI_FORMAT_R32_UINT };

    mConstants = CreateBuffer(device, 2u * FrameSlotBytes, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
    CD3DX12_RANGE noRead(0, 0);
    Check(mConstants->Map(0, &noRead, reinterpret_cast<void**>(&mFrameBase)), "Weapon constants map failed.");
    std::memset(mFrameBase, 0, 2u * FrameSlotBytes);
    SetFrameSlot(0);

    mNullCharFrame = CreateBuffer(device, NullCharFrameBytes, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
    {
        void* ptr = nullptr;
        Check(mNullCharFrame->Map(0, &noRead, &ptr), "Weapon null CharFrame map failed.");
        std::memset(ptr, 0, NullCharFrameBytes);
        mNullCharFrame->Unmap(0, nullptr);
    }

    // 5. Root signature & PSOs (3-RTV reversed-Z color pass + depth-only shadow pass).
    {
        CD3DX12_DESCRIPTOR_RANGE luts(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 3, 1);
        CD3DX12_DESCRIPTOR_RANGE planet(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 29);
        CD3DX12_DESCRIPTOR_RANGE charShad(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 33);
        CD3DX12_DESCRIPTOR_RANGE cityShad(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 34);
        CD3DX12_DESCRIPTOR_RANGE shipShad(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 35);
        CD3DX12_DESCRIPTOR_RANGE texArray(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, MaxTextures, 0, 1);

        CD3DX12_ROOT_PARAMETER p[12];
        p[0].InitAsConstantBufferView(0);                                             // b0: Frame
        p[1].InitAsConstantBufferView(1);                                             // b1: WeaponFrame
        p[2].InitAsConstantBufferView(2);                                             // b2: CharFrame
        p[3].InitAsShaderResourceView(30);                                            // t30: WeaponVertex[]
        p[4].InitAsShaderResourceView(32);                                            // t32: WeaponMaterial[]
        p[5].InitAsDescriptorTable(1, &luts, D3D12_SHADER_VISIBILITY_PIXEL);          // t1..t3
        p[6].InitAsDescriptorTable(1, &planet, D3D12_SHADER_VISIBILITY_PIXEL);        // t29
        p[7].InitAsDescriptorTable(1, &charShad, D3D12_SHADER_VISIBILITY_PIXEL);      // t33
        p[8].InitAsDescriptorTable(1, &cityShad, D3D12_SHADER_VISIBILITY_PIXEL);      // t34
        p[9].InitAsDescriptorTable(1, &shipShad, D3D12_SHADER_VISIBILITY_PIXEL);      // t35
        p[10].InitAsDescriptorTable(1, &texArray, D3D12_SHADER_VISIBILITY_PIXEL);     // t0..t3, space1
        p[11].InitAsConstants(16, 4);                                                 // b4: shadow mat / materialId

        CD3DX12_STATIC_SAMPLER_DESC samplers[3] = {
            CD3DX12_STATIC_SAMPLER_DESC(0, D3D12_FILTER_MIN_MAG_MIP_LINEAR, D3D12_TEXTURE_ADDRESS_MODE_CLAMP,
                                        D3D12_TEXTURE_ADDRESS_MODE_CLAMP, D3D12_TEXTURE_ADDRESS_MODE_CLAMP),
            CD3DX12_STATIC_SAMPLER_DESC(4, D3D12_FILTER_COMPARISON_MIN_MAG_LINEAR_MIP_POINT,
                                        D3D12_TEXTURE_ADDRESS_MODE_BORDER, D3D12_TEXTURE_ADDRESS_MODE_BORDER,
                                        D3D12_TEXTURE_ADDRESS_MODE_BORDER, 0, 1, D3D12_COMPARISON_FUNC_LESS_EQUAL,
                                        D3D12_STATIC_BORDER_COLOR_OPAQUE_WHITE),
            CD3DX12_STATIC_SAMPLER_DESC(5, D3D12_FILTER_ANISOTROPIC, D3D12_TEXTURE_ADDRESS_MODE_WRAP,
                                        D3D12_TEXTURE_ADDRESS_MODE_WRAP, D3D12_TEXTURE_ADDRESS_MODE_WRAP,
                                        0.0f, 16u)
        };
        mRootSignature = CreateRootSignature(device, CD3DX12_ROOT_SIGNATURE_DESC(12, p, 3, samplers));

        auto vs = LoadShader(L"WeaponVertex.cso");
        auto ps = LoadShader(L"WeaponPixel.cso");
        auto sv = LoadShader(L"WeaponShadow.cso");

        D3D12_GRAPHICS_PIPELINE_STATE_DESC pso = {};
        pso.pRootSignature = mRootSignature.Get();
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
        Check(device->CreateGraphicsPipelineState(&pso, IID_PPV_ARGS(&mDrawPso)), "Weapon draw PSO failed.");

        pso.VS = CD3DX12_SHADER_BYTECODE(sv.Get());
        pso.PS = {};
        pso.NumRenderTargets = 0;
        pso.RTVFormats[0] = pso.RTVFormats[1] = pso.RTVFormats[2] = DXGI_FORMAT_UNKNOWN;
        pso.DepthStencilState.DepthFunc = D3D12_COMPARISON_FUNC_LESS;
        pso.RasterizerState.DepthBias = 80;
        pso.RasterizerState.SlopeScaledDepthBias = 1.5f;
        Check(device->CreateGraphicsPipelineState(&pso, IID_PPV_ARGS(&mShadowPso)), "Weapon shadow PSO failed.");
    }

    mReady = true;
}

void Weapon::SetFrameSlot(UINT slot) {
    mFrameSlot = slot & 1u;
    if (mFrameBase)
        mFramePtr = reinterpret_cast<FrameConstants*>(mFrameBase + size_t(mFrameSlot) * FrameSlotBytes);
}

void Weapon::Update(const EmPistol::WeaponRenderState& state, bool historyValid,
                    FXMMATRIX viewProj, UINT screenWidth, UINT screenHeight,
                    UINT charShadowSize, bool hasCharFingers) {
    if (!mReady || !mFramePtr) {
        mVisible = false;
        return;
    }
    mVisible = state.visible;
    if (!mVisible) {
        mHasPrev = false;
        return;
    }

    const XMMATRIX world = LoadMat4f(state.worldMatrix);
    const bool keepHistory = historyValid && state.historyValid && mHasPrev;

    for (UINT p = 0; p < PartCount; ++p) {
        const XMMATRIX currWorld = LoadMat4f(state.partLocal[p]) * world;
        const XMMATRIX currClip = currWorld * viewProj;
        const XMMATRIX prevClip = keepHistory ? XMLoadFloat4x4(&mPrevClip[p]) : currClip;

        XMStoreFloat4x4(&mFramePtr->currWorld[p], XMMatrixTranspose(currWorld));
        XMStoreFloat4x4(&mFramePtr->prevClip[p], XMMatrixTranspose(prevClip));
        XMStoreFloat4x4(&mPrevClip[p], currClip);
    }

    mFramePtr->emissive = {
        state.coilHeat,
        state.chargeLedLevel,
        state.muzzleFlash,
        hasCharFingers ? 1.0f : 0.0f
    };
    mFramePtr->ledColor = {
        state.chargeLedColor[0],
        state.chargeLedColor[1],
        state.chargeLedColor[2],
        keepHistory ? 1.0f : 0.0f
    };
    mFramePtr->screen = {
        float(std::max(screenWidth, 1u)),
        float(std::max(screenHeight, 1u)),
        1.0f / float(std::max(charShadowSize, 1u)),
        0.0f
    };
    mHasPrev = true;
}

void Weapon::DrawShadow(ID3D12GraphicsCommandList* cmd, FXMMATRIX shadowViewProj) {
    if (!mReady || !mVisible) return;
    cmd->SetGraphicsRootSignature(mRootSignature.Get());
    cmd->SetPipelineState(mShadowPso.Get());
    cmd->SetGraphicsRootConstantBufferView(1, mConstants->GetGPUVirtualAddress() + UINT64(mFrameSlot) * FrameSlotBytes);
    cmd->SetGraphicsRootShaderResourceView(3, mVertices->GetGPUVirtualAddress());
    XMFLOAT4X4 shadowT;
    XMStoreFloat4x4(&shadowT, XMMatrixTranspose(shadowViewProj));
    cmd->SetGraphicsRoot32BitConstants(11, 16, &shadowT, 0);
    cmd->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    cmd->IASetIndexBuffer(&mIndexView);
    for (const auto& d : mDraws)
        cmd->DrawIndexedInstanced(d.indexCount, 1, d.firstIndex, 0, 0);
}

void Weapon::Draw(ID3D12GraphicsCommandList* cmd,
                  D3D12_GPU_VIRTUAL_ADDRESS frameCbv,
                  D3D12_GPU_VIRTUAL_ADDRESS charFrameCbv,
                  D3D12_GPU_DESCRIPTOR_HANDLE luts,
                  D3D12_GPU_DESCRIPTOR_HANDLE planetMap,
                  D3D12_GPU_DESCRIPTOR_HANDLE charShadow,
                  D3D12_GPU_DESCRIPTOR_HANDLE cityShadow,
                  D3D12_GPU_DESCRIPTOR_HANDLE shipShadow) {
    if (!mReady || !mVisible) return;
    cmd->SetGraphicsRootSignature(mRootSignature.Get());
    cmd->SetPipelineState(mDrawPso.Get());
    cmd->SetGraphicsRootConstantBufferView(0, frameCbv);
    cmd->SetGraphicsRootConstantBufferView(1, mConstants->GetGPUVirtualAddress() + UINT64(mFrameSlot) * FrameSlotBytes);
    cmd->SetGraphicsRootConstantBufferView(2, charFrameCbv ? charFrameCbv : mNullCharFrame->GetGPUVirtualAddress());
    cmd->SetGraphicsRootShaderResourceView(3, mVertices->GetGPUVirtualAddress());
    cmd->SetGraphicsRootShaderResourceView(4, mMaterials->GetGPUVirtualAddress());
    cmd->SetGraphicsRootDescriptorTable(5, luts);
    cmd->SetGraphicsRootDescriptorTable(6, planetMap);
    cmd->SetGraphicsRootDescriptorTable(7, charShadow);
    cmd->SetGraphicsRootDescriptorTable(8, cityShadow);
    cmd->SetGraphicsRootDescriptorTable(9, shipShadow);
    cmd->SetGraphicsRootDescriptorTable(10, mTextureTable);
    cmd->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    cmd->IASetIndexBuffer(&mIndexView);
    for (const auto& d : mDraws) {
        cmd->SetGraphicsRoot32BitConstants(11, 1, &d.materialId, 0);
        cmd->DrawIndexedInstanced(d.indexCount, 1, d.firstIndex, 0, 0);
    }
}
