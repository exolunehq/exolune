#pragma once
// The lunar pad's pressurised clamshell dome: passengers board in air from the covered pier, the shells
// depressurise and telescope down once the shuttle is sealed, then it lifts. Generated procedurally in the
// vertex shader (Dome.hlsli): Direction B dark brushed titanium arches, bolted foot ring seated flush on the
// pad's parapet, multi-stage armored hydraulic trunnion drums with dual warning strobes, sapphire-coated
// geodesic glazing with diagrid deck shadows, and an animated apex depressurisation vapor plume.
#include <d3d12.h>
#include <DirectXMath.h>
#include <wrl/client.h>
#include "d3dx12.h"
#include "GpuHelpers.h"

class Dome {
public:
    struct Constants {
        DirectX::XMFLOAT4X4 viewProj;
        DirectX::XMFLOAT4 centre; // xyz foot-plane centre face-local from camera (m), w radius (m)
        DirectX::XMFLOAT4 up;     // xyz pad vertical face-local, w eased opening [0..1]
        DirectX::XMFLOAT4 axis;   // xyz shells' axis face-local, w clock (s)
        DirectX::XMFLOAT4 sun;    // xyz to the Sun face-local, w deck depth under foot plane (m)
        DirectX::XMFLOAT4 irradiance; // x visible solar flux, y planetshine
        DirectX::XMFLOAT4 state;  // x motion dir (-1..+1), y pressurisation [0..1], z raw open [0..1], w vent plume [0..1]
    };
    static constexpr double OpenSeconds = 7.0;

    void Initialize(ID3D12Device* device, DXGI_FORMAT hdr, DXGI_FORMAT sunPart, DXGI_FORMAT overlay, DXGI_FORMAT depth) {
        CD3DX12_ROOT_PARAMETER parameters[2];
        parameters[0].InitAsConstantBufferView(0);
        parameters[1].InitAsConstants(1, 1);
        const CD3DX12_ROOT_SIGNATURE_DESC signature(2, parameters, 0, nullptr, D3D12_ROOT_SIGNATURE_FLAG_NONE);
        Microsoft::WRL::ComPtr<ID3DBlob> blob, error;
        Check(D3D12SerializeRootSignature(&signature, D3D_ROOT_SIGNATURE_VERSION_1, &blob, &error), "Dome signature failed.");
        Check(device->CreateRootSignature(0, blob->GetBufferPointer(), blob->GetBufferSize(), IID_PPV_ARGS(&mSignature)),
              "Dome signature creation failed.");
        const auto vs = LoadShader(L"DomeVertex.cso"), steel = LoadShader(L"DomeOpaquePixel.cso"), glass = LoadShader(L"DomeGlassPixel.cso");
        D3D12_GRAPHICS_PIPELINE_STATE_DESC desc = {};
        desc.pRootSignature = mSignature.Get();
        desc.VS = { vs->GetBufferPointer(), vs->GetBufferSize() };
        desc.PS = { steel->GetBufferPointer(), steel->GetBufferSize() };
        desc.RasterizerState = CD3DX12_RASTERIZER_DESC(D3D12_DEFAULT);
        desc.RasterizerState.CullMode = D3D12_CULL_MODE_NONE; // seen from inside and from outside
        desc.BlendState = CD3DX12_BLEND_DESC(D3D12_DEFAULT);
        desc.DepthStencilState = CD3DX12_DEPTH_STENCIL_DESC(D3D12_DEFAULT);
        desc.DepthStencilState.DepthFunc = D3D12_COMPARISON_FUNC_GREATER; // reversed Z, as the scene
        desc.SampleMask = UINT_MAX;
        desc.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
        desc.NumRenderTargets = 2;
        desc.RTVFormats[0] = hdr;
        desc.RTVFormats[1] = sunPart;
        desc.DSVFormat = depth;
        desc.SampleDesc.Count = 1;
        Check(device->CreateGraphicsPipelineState(&desc, IID_PPV_ARGS(&mSteelPSO)), "Dome steel PSO creation failed.");

        desc.PS = { glass->GetBufferPointer(), glass->GetBufferSize() };
        D3D12_RENDER_TARGET_BLEND_DESC& blend = desc.BlendState.RenderTarget[0]; // as the canopy's pane (Ship.cpp)
        blend.BlendEnable = TRUE;
        blend.SrcBlend = D3D12_BLEND_ONE; blend.DestBlend = D3D12_BLEND_SRC_ALPHA; blend.BlendOp = D3D12_BLEND_OP_ADD;
        blend.SrcBlendAlpha = D3D12_BLEND_ZERO; blend.DestBlendAlpha = D3D12_BLEND_SRC_ALPHA; blend.BlendOpAlpha = D3D12_BLEND_OP_ADD;
        desc.DepthStencilState.DepthWriteMask = D3D12_DEPTH_WRITE_MASK_ZERO;
        desc.NumRenderTargets = 1;
        desc.RTVFormats[0] = overlay;
        desc.RTVFormats[1] = DXGI_FORMAT_UNKNOWN;
        Check(device->CreateGraphicsPipelineState(&desc, IID_PPV_ARGS(&mGlassPSO)), "Dome glass PSO creation failed.");
        static_assert(sizeof(Constants) <= 256, "One constant buffer view per dome.");
        mBuffer = CreateBuffer(device, 256 * Count * 2, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
        Check(mBuffer->Map(0, nullptr, reinterpret_cast<void**>(&mConstants)), "Dome constants map failed.");
    }

    static constexpr UINT Count = 4;
    void SetFrameSlot(UINT slot) { mFrameSlot = slot & 1u; }
    Constants& Frame(UINT dome) { return *reinterpret_cast<Constants*>(reinterpret_cast<char*>(mConstants) + 256 * (mFrameSlot * Count + dome)); }

    // Into the scene's two targets and its depth, bound by the caller.
    void DrawSteel(ID3D12GraphicsCommandList* list, UINT dome) const {
        Bind(list, mSteelPSO.Get(), dome);
        Part(list, 1, Shells * 2 * Along * 24);                // 4-sided titanium edge beams
        Part(list, 2, Shells * (Along / 2 + 1) * Across * 24); // 4-sided titanium cross ribs
        Part(list, 3, 96 * 42);                                // 7-profile armored foot ring
        Part(list, 4, 2 * DrumVertices);                       // multi-stage armored hydraulic bearing drums + strobes
    }
    // Into the overlay against the scene's depth, bound by the caller, before the ship's own glass.
    void DrawGlass(ID3D12GraphicsCommandList* list, UINT dome) const {
        Bind(list, mGlassPSO.Get(), dome);
        Part(list, 5, 48 * 3);                                 // the frame's shadow on the deck
        Part(list, 0, Shells * Along * Across * 6);            // sapphire-coated geodesic panes
        Part(list, 6, 4 * Along * 6);                          // animated depressurisation apex vapor plume
    }

private:
    static constexpr UINT Shells = 8, Along = 28, Across = 4; // 2 * DOME_SHELLS, DOME_ALONG, DOME_ACROSS (Dome.hlsli)
    static constexpr UINT DrumVertices = 2112;                // per drum in DomeVertex.hlsl
    void Bind(ID3D12GraphicsCommandList* list, ID3D12PipelineState* pso, UINT dome) const {
        list->SetGraphicsRootSignature(mSignature.Get());
        list->SetPipelineState(pso);
        list->SetGraphicsRootConstantBufferView(0, mBuffer->GetGPUVirtualAddress() + 256 * (mFrameSlot * Count + dome));
        list->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
        list->IASetVertexBuffers(0, 0, nullptr);
    }
    static void Part(ID3D12GraphicsCommandList* list, UINT part, UINT vertices) {
        list->SetGraphicsRoot32BitConstant(1, part, 0);
        list->DrawInstanced(vertices, 1, 0, 0);
    }
    Microsoft::WRL::ComPtr<ID3D12RootSignature> mSignature;
    Microsoft::WRL::ComPtr<ID3D12PipelineState> mSteelPSO, mGlassPSO;
    Microsoft::WRL::ComPtr<ID3D12Resource> mBuffer;
    Constants* mConstants = nullptr;
    UINT mFrameSlot = 0;
};
