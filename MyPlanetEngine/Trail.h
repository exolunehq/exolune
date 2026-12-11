#pragma once
// The exhaust trail of the second shuttle (D3DAppShip.cpp, UpdateShuttleTwin): what shows a launch from kilometres
// away. One parcel leaves the main engines each second; a parcel is a function of its age, nothing is simulated. Drawn
// as one ribbon facing the eye, over the ship's optical overlay, against the scene's depth (TrailVertex.hlsl).
#include <d3d12.h>
#include <DirectXMath.h>
#include <wrl/client.h>
#include "d3dx12.h"
#include "GpuHelpers.h"

class ShuttleTrail {
public:
    static constexpr UINT Points = 96;
    struct Constants {
        DirectX::XMFLOAT4X4 viewProj;
        DirectX::XMFLOAT4 sun;            // xyz to the Sun, face-local; w: its height above the horizon (sine)
        DirectX::XMFLOAT4 up;             // xyz the vertical, face-local; w: the number of points
        DirectX::XMFLOAT4 point[Points];  // xyz face-local from the camera (m), w half-width (m); the youngest first
        DirectX::XMFLOAT4 state[Points];  // x optical depth on the axis, y emission time (s)
    };

    void Initialize(ID3D12Device* device, DXGI_FORMAT overlay, DXGI_FORMAT depth) {
        CD3DX12_ROOT_PARAMETER parameter;
        parameter.InitAsConstantBufferView(0);
        const CD3DX12_ROOT_SIGNATURE_DESC signature(1, &parameter, 0, nullptr, D3D12_ROOT_SIGNATURE_FLAG_NONE);
        Microsoft::WRL::ComPtr<ID3DBlob> blob, error;
        Check(D3D12SerializeRootSignature(&signature, D3D_ROOT_SIGNATURE_VERSION_1, &blob, &error), "Trail signature failed.");
        Check(device->CreateRootSignature(0, blob->GetBufferPointer(), blob->GetBufferSize(), IID_PPV_ARGS(&mSignature)),
              "Trail signature creation failed.");
        const auto vs = LoadShader(L"TrailVertex.cso"), ps = LoadShader(L"TrailPixel.cso");
        D3D12_GRAPHICS_PIPELINE_STATE_DESC desc = {};
        desc.pRootSignature = mSignature.Get();
        desc.VS = { vs->GetBufferPointer(), vs->GetBufferSize() };
        desc.PS = { ps->GetBufferPointer(), ps->GetBufferSize() };
        desc.RasterizerState = CD3DX12_RASTERIZER_DESC(D3D12_DEFAULT);
        desc.RasterizerState.CullMode = D3D12_CULL_MODE_NONE;
        desc.BlendState = CD3DX12_BLEND_DESC(D3D12_DEFAULT);
        D3D12_RENDER_TARGET_BLEND_DESC& blend = desc.BlendState.RenderTarget[0]; // as the canopy's pane (Ship.cpp)
        blend.BlendEnable = TRUE;
        blend.SrcBlend = D3D12_BLEND_ONE; blend.DestBlend = D3D12_BLEND_SRC_ALPHA; blend.BlendOp = D3D12_BLEND_OP_ADD;
        blend.SrcBlendAlpha = D3D12_BLEND_ZERO; blend.DestBlendAlpha = D3D12_BLEND_SRC_ALPHA; blend.BlendOpAlpha = D3D12_BLEND_OP_ADD;
        desc.DepthStencilState = CD3DX12_DEPTH_STENCIL_DESC(D3D12_DEFAULT);
        desc.DepthStencilState.DepthFunc = D3D12_COMPARISON_FUNC_GREATER; // reversed Z, as the scene
        desc.DepthStencilState.DepthWriteMask = D3D12_DEPTH_WRITE_MASK_ZERO;
        desc.SampleMask = UINT_MAX;
        desc.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
        desc.NumRenderTargets = 1;
        desc.RTVFormats[0] = overlay;
        desc.DSVFormat = depth;
        desc.SampleDesc.Count = 1;
        Check(device->CreateGraphicsPipelineState(&desc, IID_PPV_ARGS(&mPSO)), "Trail PSO creation failed.");
        mStride = (sizeof(Constants) + 255) & ~255u;
        mBuffer = CreateBuffer(device, UINT64(mStride) * 2, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
        Check(mBuffer->Map(0, nullptr, reinterpret_cast<void**>(&mBase)), "Trail constants map failed.");
        mConstants = reinterpret_cast<Constants*>(mBase);
    }

    void SetFrameSlot(UINT slot) {
        mFrameSlot = slot & 1u;
        if (mBase) mConstants = reinterpret_cast<Constants*>(mBase + size_t(mFrameSlot) * mStride);
    }
    Constants& Frame() { return *mConstants; }

    // The overlay target and the scene's depth are bound by the caller.
    void Draw(ID3D12GraphicsCommandList* list) const {
        const UINT points = UINT(mConstants->up.w);
        if (points < 2) return;
        list->SetGraphicsRootSignature(mSignature.Get());
        list->SetPipelineState(mPSO.Get());
        list->SetGraphicsRootConstantBufferView(0, mBuffer->GetGPUVirtualAddress() + UINT64(mFrameSlot) * mStride);
        list->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
        list->IASetVertexBuffers(0, 0, nullptr);
        list->DrawInstanced((points - 1) * 6, 1, 0, 0);
    }

private:
    Microsoft::WRL::ComPtr<ID3D12RootSignature> mSignature;
    Microsoft::WRL::ComPtr<ID3D12PipelineState> mPSO;
    Microsoft::WRL::ComPtr<ID3D12Resource> mBuffer;
    char* mBase = nullptr;
    Constants* mConstants = nullptr;
    UINT mStride = 0, mFrameSlot = 0;
};
