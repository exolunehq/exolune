#include "D3DApp.h"
#include "GpuHelpers.h"
#include "PlanetMap.h"
#include <algorithm>
#include <cstring>
#include <limits>

namespace {
enum class Feature { Coast, Mountain, Volcano };
struct Candidate {
    Feature feature;
    uint32_t index;
    XMFLOAT4 land, sea;
    float relief;
};
struct Transect { XMFLOAT4 land, sea; };
struct Reading { XMFLOAT4 site, surface; };
static_assert(sizeof(Transect)==32 && sizeof(Reading)==32, "AtlasSurvey.hlsl layout");

XMFLOAT4 Direction(uint32_t cell, float kind) {
    double d[3];
    PlanetMap::CellDirection(cell,d);
    return {float(d[0]),float(d[1]),float(d[2]),kind};
}

std::vector<Candidate> Regions(const std::vector<float>& e, const Tectonics::Map& tectonics) {
    using namespace PlanetMap;
    constexpr uint32_t tile=64;
    static_assert(Size%tile==0, "Whole chart sectors");
    const int steps[4][2]={{1,0},{-1,0},{0,1},{0,-1}};
    std::vector<Candidate> sites;
    for (uint32_t face=0; face<6; ++face)
        for (uint32_t y=0; y<Size; y+=tile) for (uint32_t x=0; x<Size; x+=tile) {
            uint32_t peak=(face*Size+y)*Size+x, land=None, sea=None;
            float best=std::numeric_limits<float>::max();
            for (uint32_t j=0; j<tile; ++j) for (uint32_t i=0; i<tile; ++i) {
                const uint32_t c=(face*Size+y+j)*Size+x+i;
                if (e[c]>e[peak]) peak=c;
                if (e[c]<2 || e[c]>500) continue;
                for (const auto& step : steps) {
                    const uint32_t water=OffsetCell(c,step[0],step[1]);
                    if (e[water]>=-2) continue;
                    // Seek open water beyond the crossing, and gentle shores before cliffs.
                    const uint32_t outer=OffsetCell(c,step[0]*3,step[1]*3);
                    if (e[outer]>-25) continue;
                    const float score=std::abs(e[c]-18)+std::abs(e[water]+25);
                    if (score<best) { best=score; land=c; sea=water; }
                }
            }
            if (land!=None) sites.push_back({Feature::Coast,land,Direction(land,0),Direction(sea,0),0});
            if (e[peak]>=1200) {
                float foot=e[peak];
                for (const auto& step : steps)
                    foot=std::min(foot,e[OffsetCell(peak,step[0]*4,step[1]*4)]);
                const float relief=e[peak]-foot;
                if (relief>=500) sites.push_back({Feature::Mountain,peak,Direction(peak,1),{},relief});
            }
        }
    for (uint32_t i=0; i<tectonics.volcanoes.size(); ++i) {
        const auto& v=tectonics.volcanoes[i];
        if (v.height>=650) sites.push_back({Feature::Volcano,i,{v.at[0],v.at[1],v.at[2],1},{},v.height});
    }
    return sites;
}
}

void D3DApp::CreateComputerAtlas(const std::vector<float>& elevation, const Tectonics::Map& tectonics,
                                 ID3DBlob* planetShader, D3D12_GPU_DESCRIPTOR_HANDLE terrain) {
    const auto shader=LoadShader(L"AtlasSurvey.cso");
    uint64_t key=mComputerTerrainKey;
    for (ID3DBlob* blob : {planetShader,shader.Get()}) {
        const auto* data=static_cast<const uint8_t*>(blob->GetBufferPointer());
        for (size_t i=0; i<blob->GetBufferSize(); ++i) key=(key^data[i])*0x100000001b3ull;
    }
    const std::string chart=std::to_string(mSettings.seed)+"-"+std::to_string(key);
    if (FlightComputer::ChartExists(chart)) { mComputerChart=chart; return; }
    const auto candidates=Regions(elevation,tectonics);
    if (candidates.empty()) return;

    const UINT groups=UINT((candidates.size()+63)/64);
    std::vector<Transect> lines(groups*64,{{0,0,0,-1},{}});
    for (size_t i=0; i<candidates.size(); ++i) lines[i]={candidates[i].land,candidates[i].sea};
    const UINT64 bytes=lines.size()*sizeof(Transect);
    auto input=CreateBuffer(md3dDevice.Get(),bytes,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
    auto output=CreateBuffer(md3dDevice.Get(),bytes,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
                             D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    auto readback=CreateBuffer(md3dDevice.Get(),bytes,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
    void* mapped=nullptr;
    CD3DX12_RANGE none(0,0);
    Check(input->Map(0,&none,&mapped),"Atlas input mapping");
    std::memcpy(mapped,lines.data(),bytes);
    input->Unmap(0,nullptr);
    D3D12_COMPUTE_PIPELINE_STATE_DESC desc={};
    desc.pRootSignature=mTerrainProbeRoot.Get(); desc.CS=CD3DX12_SHADER_BYTECODE(shader.Get());
    ComPtr<ID3D12PipelineState> pass;
    Check(md3dDevice->CreateComputePipelineState(&desc,IID_PPV_ARGS(&pass)),"Atlas terrain shader");
    Check(mCommandAllocator->Reset(),"Atlas allocator reset");
    Check(mCommandList->Reset(mCommandAllocator.Get(),pass.Get()),"Atlas command reset");
    ID3D12DescriptorHeap* heaps[]={mSrvHeap.Get()};
    mCommandList->SetDescriptorHeaps(1,heaps);
    mCommandList->SetComputeRootSignature(mTerrainProbeRoot.Get());
    mCommandList->SetComputeRootConstantBufferView(0,mConstantBuffer->GetGPUVirtualAddress());
    mCommandList->SetComputeRootUnorderedAccessView(1,output->GetGPUVirtualAddress());
    mCommandList->SetComputeRootDescriptorTable(2,terrain);
    mCommandList->SetComputeRootShaderResourceView(4,input->GetGPUVirtualAddress());
    mCommandList->Dispatch(groups,1,1);
    auto copy=CD3DX12_RESOURCE_BARRIER::Transition(output.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
    mCommandList->ResourceBarrier(1,&copy);
    mCommandList->CopyResource(readback.Get(),output.Get());
    Check(mCommandList->Close(),"Atlas command close");
    ID3D12CommandList* lists[]={mCommandList.Get()};
    mCommandQueue->ExecuteCommandLists(1,lists);
    WaitForPreviousFrame();

    CD3DX12_RANGE range(0,bytes);
    Check(readback->Map(0,&range,&mapped),"Atlas terrain readback");
    const auto* readings=static_cast<const Reading*>(mapped);
    std::vector<FlightComputer::ChartSite> sites;
    for (size_t i=0; i<candidates.size(); ++i) {
        const auto& r=readings[i];
        if (r.surface.w<1 || !std::isfinite(r.site.w)) continue;
        const auto& c=candidates[i];
        const double d[3]={r.site.x,r.site.y,r.site.z};
        const double lat=std::atan2(d[1],std::hypot(d[0],d[2]))*180/Mission::Pi;
        const double lon=std::atan2(d[2],d[0])*180/Mission::Pi;
        float climate[Climate::Channels];
        Climate::At(mClimateCpu,d,climate);
        const float temp=climate[Climate::Temperature], rain=climate[Climate::Precipitation];
        std::string kind;
        if (c.feature==Feature::Volcano) kind="volcano";
        else if (c.feature==Feature::Mountain) {
            if (r.site.w<1200) continue;
            kind="mountain";
        } else if (r.surface.w<2 || temp<3) kind="coast";
        else if (std::abs(lat)<=23.5 && temp-climate[Climate::Amplitude]>=18 && rain>=800) kind="tropical_beach";
        else kind="beach";
        const std::string id="atlas-"+std::to_string(mSettings.seed)+"-"+kind+"-"+std::to_string(c.index);
        sites.push_back({id,kind,lat,lon,r.site.w,temp,rain,c.relief,r.surface.x});
    }
    readback->Unmap(0,&none);
    if (FlightComputer::StoreChart(chart,sites)) mComputerChart=chart;
}
