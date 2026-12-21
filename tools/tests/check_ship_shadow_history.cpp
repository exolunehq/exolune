// From the repository root in an x64 Developer Command Prompt:
// cl /EHsc /std:c++14 tools\tests\check_ship_shadow_history.cpp d3d11.lib d3dcompiler.lib
// Exercise the real shadow receiver test on the Windows software driver.
#include <d3d11.h>
#include <d3dcompiler.h>
#include <DirectXMath.h>
#include <wrl/client.h>
#include <cstdio>
#include <cstdlib>

using namespace DirectX;
using Microsoft::WRL::ComPtr;

static void Check(HRESULT hr){
    if(FAILED(hr)){
        std::fprintf(stderr,"D3D error %08lx\n",hr);
        std::exit(1);
    }
}

int main(){
    const char shader[]=R"(
#define SHIP_SHADOW_REGION_ONLY
#include "MyPlanetEngine/TerrainShipShadow.hlsli"
cbuffer Maps : register(b0) { float4x4 current; float4x4 previous; };
RWStructuredBuffer<uint> seen : register(u0);
[numthreads(8,1,1)]
void main(uint i:SV_GroupIndex) {
    // Moved 50 m across the ground while the observer turned 90 degrees.
    // First four samples cover both footprints, untouched soil and the filter edge.
    static const float4 points[8]={
        float4(50,0,20,1),float4(0,0,20,1),float4(25,0,20,1),float4(57,0,20,1),
        float4(62,0,1500,1),float4(50,0,3100,1),float4(50,0,-25,1),float4(70,0,1500,1)
    };
    float4 now=mul(points[i],current),old=mul(points[i],previous);
    seen[i]=(ShipShadowRegion(now,0.)?1u:0u) | (ShipShadowRegion(old,0.)?2u:0u)
          | (ShipShadowRegion(now,.5)?4u:0u);
}
)";
    ComPtr<ID3DBlob> code,errors;
    const auto hr=D3DCompile(shader,sizeof(shader)-1,"shadow_check.hlsl",nullptr,D3D_COMPILE_STANDARD_FILE_INCLUDE,
        "main","cs_5_0",D3DCOMPILE_ENABLE_STRICTNESS,0,&code,&errors);
    if(errors)std::fwrite(errors->GetBufferPointer(),1,errors->GetBufferSize(),stderr);
    Check(hr);
    ComPtr<ID3D11Device> device;
    ComPtr<ID3D11DeviceContext> context;
    Check(D3D11CreateDevice(nullptr,D3D_DRIVER_TYPE_WARP,nullptr,0,nullptr,0,D3D11_SDK_VERSION,&device,nullptr,&context));
    ComPtr<ID3D11ComputeShader> cs;
    Check(device->CreateComputeShader(code->GetBufferPointer(),code->GetBufferSize(),nullptr,&cs));
    const auto map=XMMatrixTranslation(0,0,19.9f)*XMMatrixScaling(1.f/6.7f,1.f/6.7f,1.f/39.9f);
    const auto face=XMMatrixRotationZ(XM_PIDIV2)*XMMatrixTranslation(14,32,1);
    const XMMATRIX stored=XMMatrixTranspose(XMMatrixInverse(nullptr,face)*map);
    const XMMATRIX matrices[2]={XMMatrixTranspose(XMMatrixTranslation(-50,0,0)*map),
                                XMMatrixTranspose(face*XMMatrixTranspose(stored))};
    D3D11_BUFFER_DESC b={};
    b.ByteWidth=sizeof(matrices);
    b.BindFlags=D3D11_BIND_CONSTANT_BUFFER;
    D3D11_SUBRESOURCE_DATA init={matrices};
    ComPtr<ID3D11Buffer> constants,result,readback;
    Check(device->CreateBuffer(&b,&init,&constants));
    b.ByteWidth=8*sizeof(UINT);
    b.BindFlags=D3D11_BIND_UNORDERED_ACCESS;
    b.MiscFlags=D3D11_RESOURCE_MISC_BUFFER_STRUCTURED;
    b.StructureByteStride=sizeof(UINT);
    Check(device->CreateBuffer(&b,nullptr,&result));
    ComPtr<ID3D11UnorderedAccessView> uav;
    Check(device->CreateUnorderedAccessView(result.Get(),nullptr,&uav));
    b.Usage=D3D11_USAGE_STAGING;
    b.CPUAccessFlags=D3D11_CPU_ACCESS_READ;
    b.BindFlags=b.MiscFlags=b.StructureByteStride=0;
    Check(device->CreateBuffer(&b,nullptr,&readback));
    context->CSSetShader(cs.Get(),nullptr,0);
    context->CSSetConstantBuffers(0,1,constants.GetAddressOf());
    context->CSSetUnorderedAccessViews(0,1,uav.GetAddressOf(),nullptr);
    context->Dispatch(1,1,1);
    context->CopyResource(readback.Get(),result.Get());
    D3D11_MAPPED_SUBRESOURCE mapped={};
    Check(context->Map(readback.Get(),0,D3D11_MAP_READ,0,&mapped));
    const UINT expected[]={5,2,0,4,5,0,0,0};
    for(size_t i=0;i<8;++i){
        const UINT mask=static_cast<const UINT*>(mapped.pData)[i];
        if(mask!=expected[i]){
            std::fprintf(stderr,"Shadow sample %zu: expected %u, received %u\n",i,expected[i],mask);
            return 1;
        }
    }
    context->Unmap(readback.Get(),0);
    std::puts("PASS: current and prior shadow, turn, translation, clear soil, margin, penumbra, depth bounds.");
}
