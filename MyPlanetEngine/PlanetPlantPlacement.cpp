#include "PlanetPlantPlacement.h"
#include "GpuHelpers.h"
using Microsoft::WRL::ComPtr;
namespace {
// The scratch buffers: on the GPU, written by the passes.
ComPtr<ID3D12Resource> Buffer(ID3D12Device* device,UINT64 bytes) {
    return CreateBuffer(device,bytes,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
}
void Barrier(ID3D12GraphicsCommandList* list) { auto b=CD3DX12_RESOURCE_BARRIER::UAV(nullptr); list->ResourceBarrier(1,&b); }
}

void PlanetPlantPlacement::Initialize(ID3D12Device* device,ID3D12RootSignature* objectRoot) {
    mRecords=Buffer(device,UINT64(MaxTiles)*16); mValues=Buffer(device,UINT64(MaxTiles)*8); mOffsets=Buffer(device,UINT64(MaxTiles)*8);
    const UINT blocks=(MaxTiles+ScanGroup-1)/ScanGroup, super=(blocks+ScanGroup-1)/ScanGroup;
    mBlockSums=Buffer(device,UINT64(blocks)*8); mBlockOffsets=Buffer(device,UINT64(blocks)*8);
    mSuperSums=Buffer(device,UINT64(super)*8); mSuperOffsets=Buffer(device,UINT64(super)*8); mTotals=Buffer(device,8);
    mTiles=Buffer(device,UINT64(TileCapacity)*16); mTileDispatch=Buffer(device,16);
    mMasks=Buffer(device,UINT64(TileCapacity)*8); mScratch=Buffer(device,UINT64(TileCapacity)*16*64);
    mGround=Buffer(device,UINT64(GroundSlots)*2*32); mGroundClaims=Buffer(device,UINT64(GroundSlots)*4); mGroundZero=Buffer(device,UINT64(GroundSlots)*32); // committed: zeroed
    mMisses=Buffer(device,UINT64(MissCapacity)*32); mMissArgs=Buffer(device,512);
    mMissArgsReset=CreateBuffer(device,512,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
    {
        UINT* reset=nullptr; CD3DX12_RANGE none(0,0);
        Check(mMissArgsReset->Map(0,&none,reinterpret_cast<void**>(&reset)),"Plant ground reset mapping failed.");
        memset(reset,0,512);
        reset[0]=0; reset[1]=1; reset[2]=1; reset[3]=0;     // offset 0: ground probe jobs (groups, 1, 1, count)
        reset[64]=0; reset[65]=1; reset[66]=1; reset[67]=0; // offset 256: deferred tiles for Pass 2 (groups, 1, 1, count)
        mMissArgsReset->Unmap(0,nullptr);
    }
    CD3DX12_ROOT_PARAMETER sp[4]; sp[0].InitAsUnorderedAccessView(0); sp[1].InitAsUnorderedAccessView(1);
    sp[2].InitAsUnorderedAccessView(2); sp[3].InitAsConstants(1,0);
    mScanRoot=CreateRootSignature(device,CD3DX12_ROOT_SIGNATURE_DESC(4,sp));
    CD3DX12_ROOT_PARAMETER cp[9]; for(UINT i=0;i<8;++i) cp[i].InitAsUnorderedAccessView(i); cp[8].InitAsConstants(2,1);
    mCompactRoot=CreateRootSignature(device,CD3DX12_ROOT_SIGNATURE_DESC(9,cp));
    auto make=[&](const wchar_t* file,ID3D12RootSignature* root,Pso& out) {
        auto code=LoadShader(file); D3D12_COMPUTE_PIPELINE_STATE_DESC desc={}; desc.pRootSignature=root; desc.CS=CD3DX12_SHADER_BYTECODE(code.Get());
        Check(device->CreateComputePipelineState(&desc,IID_PPV_ARGS(&out)),"Planet plant pipeline creation failed.");
    };
    make(L"PlanetPlantCandidates.cso",objectRoot,mCull); make(L"PlanetPlantPlacement.cso",objectRoot,mPlacement);
    make(L"PlanetPlantGround.cso",objectRoot,mGroundPass);
    make(L"PlanetPlantScan.cso",mScanRoot.Get(),mScan); make(L"PlanetPlantScanAdd.cso",mScanRoot.Get(),mAdd);
    make(L"PlanetPlantCompact.cso",mCompactRoot.Get(),mCompact); make(L"PlanetPlantClear.cso",mCompactRoot.Get(),mClear);
    make(L"PlanetPlantScatter.cso",mCompactRoot.Get(),mScatter);
}

void PlanetPlantPlacement::Scan(ID3D12GraphicsCommandList* list,UINT length) {
    const UINT blocks=(length+ScanGroup-1)/ScanGroup, super=(blocks+ScanGroup-1)/ScanGroup;
    list->SetComputeRootSignature(mScanRoot.Get()); list->SetPipelineState(mScan.Get());
    auto scan=[&](Resource& in,Resource& out,Resource& sums,UINT n) {
        list->SetComputeRootUnorderedAccessView(0,in->GetGPUVirtualAddress()); list->SetComputeRootUnorderedAccessView(1,out->GetGPUVirtualAddress());
        list->SetComputeRootUnorderedAccessView(2,sums->GetGPUVirtualAddress()); list->SetComputeRoot32BitConstant(3,n,0);
        list->Dispatch((n+ScanGroup-1)/ScanGroup,1,1); Barrier(list);
    };
    scan(mValues,mOffsets,mBlockSums,length); scan(mBlockSums,mBlockOffsets,mSuperSums,blocks); scan(mSuperSums,mSuperOffsets,mTotals,super);
    list->SetPipelineState(mAdd.Get());
    list->SetComputeRootUnorderedAccessView(0,mSuperOffsets->GetGPUVirtualAddress()); list->SetComputeRootUnorderedAccessView(1,mBlockOffsets->GetGPUVirtualAddress());
    list->SetComputeRoot32BitConstant(3,blocks,0); list->Dispatch((blocks+ScanGroup-1)/ScanGroup,1,1); Barrier(list);
    list->SetComputeRootUnorderedAccessView(0,mBlockOffsets->GetGPUVirtualAddress()); list->SetComputeRootUnorderedAccessView(1,mOffsets->GetGPUVirtualAddress());
    list->SetComputeRoot32BitConstant(3,length,0); list->Dispatch((length+ScanGroup-1)/ScanGroup,1,1); Barrier(list);
}

void PlanetPlantPlacement::Run(ID3D12GraphicsCommandList* list,ID3D12RootSignature* objectRoot,ID3D12CommandSignature* dispatchSignature,
    D3D12_GPU_VIRTUAL_ADDRESS frame,ID3D12Resource* mesh,ID3D12Resource* instances,ID3D12Resource* counters,
    D3D12_GPU_DESCRIPTOR_HANDLE materials,D3D12_GPU_DESCRIPTOR_HANDLE planetMap,D3D12_GPU_DESCRIPTOR_HANDLE tectonics,
    const void* placementConstants,UINT constantWords,UINT planes,UINT activeSlices,D3D12_GPU_DESCRIPTOR_HANDLE foldTable,
    ID3D12QueryHeap* tsHeap,UINT tsBase) {
    auto stamp=[&](UINT idx) { if (tsHeap) list->EndQuery(tsHeap,D3D12_QUERY_TYPE_TIMESTAMP,tsBase+idx); };
    if (activeSlices == 0) { for (UINT i=0;i<7;++i) stamp(i); return; }
    const UINT tileCount=512*512*activeSlices*planes;

    auto bindObject=[&](bool heavy) {
        list->SetComputeRootSignature(objectRoot); list->SetComputeRootConstantBufferView(0,frame);
        list->SetComputeRootShaderResourceView(1,mesh->GetGPUVirtualAddress()); list->SetComputeRootUnorderedAccessView(2,instances->GetGPUVirtualAddress());
        list->SetComputeRootUnorderedAccessView(3,counters->GetGPUVirtualAddress()); list->SetComputeRootDescriptorTable(4,materials);
        list->SetComputeRoot32BitConstants(5,constantWords,placementConstants,0);
        list->SetComputeRootUnorderedAccessView(6,mRecords->GetGPUVirtualAddress()); list->SetComputeRootUnorderedAccessView(7,mValues->GetGPUVirtualAddress());
        if (heavy) { list->SetComputeRootShaderResourceView(8,mTiles->GetGPUVirtualAddress()); list->SetComputeRootShaderResourceView(9,mTileDispatch->GetGPUVirtualAddress()); }
        list->SetComputeRootDescriptorTable(10,planetMap); list->SetComputeRootDescriptorTable(18,tectonics);
        if (foldTable.ptr) list->SetComputeRootDescriptorTable(19,foldTable);
        list->SetComputeRootUnorderedAccessView(11,mRecords->GetGPUVirtualAddress()); list->SetComputeRootUnorderedAccessView(12,mValues->GetGPUVirtualAddress());
        list->SetComputeRootUnorderedAccessView(13,mScratch->GetGPUVirtualAddress()); list->SetComputeRootUnorderedAccessView(14,mMasks->GetGPUVirtualAddress());
    };
    // The light pass reads the kept ground, last frame's, and lists the tiles without one (u2, u3: PlanetPlantGround).
    const UINT64 groundTable=UINT64(GroundSlots)*32;
    auto bindGround=[&]() {
        list->SetComputeRootUnorderedAccessView(15,mGround->GetGPUVirtualAddress()+groundTable*mGroundParity);
        list->SetComputeRootUnorderedAccessView(16,mGround->GetGPUVirtualAddress()+groundTable*(mGroundParity^1u));
        list->SetComputeRootUnorderedAccessView(17,mGroundClaims->GetGPUVirtualAddress());
    };
    { // Invalidate habitat and ground together before the first reader after a reset.
        const UINT barriers=mGroundReset ? 3u : 2u;
        const D3D12_RESOURCE_BARRIER toCopy[3]={
            CD3DX12_RESOURCE_BARRIER::Transition(mGroundClaims.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_DEST),
            CD3DX12_RESOURCE_BARRIER::Transition(mGroundZero.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE),
            CD3DX12_RESOURCE_BARRIER::Transition(mGround.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_DEST) };
        list->ResourceBarrier(barriers,toCopy); list->CopyBufferRegion(mGroundClaims.Get(),0,mGroundZero.Get(),0,UINT64(GroundSlots)*4);
        if (mGroundReset) for (UINT64 half=0;half<2;++half) list->CopyBufferRegion(mGround.Get(),half*groundTable,mGroundZero.Get(),0,groundTable);
        const D3D12_RESOURCE_BARRIER toWrite[3]={
            CD3DX12_RESOURCE_BARRIER::Transition(mGroundClaims.Get(),D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
            CD3DX12_RESOURCE_BARRIER::Transition(mGroundZero.Get(),D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
            CD3DX12_RESOURCE_BARRIER::Transition(mGround.Get(),D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_UNORDERED_ACCESS) };
        list->ResourceBarrier(barriers,toWrite);
        mGroundReset=false;
    }
    {
        auto toCopy=CD3DX12_RESOURCE_BARRIER::Transition(mMissArgs.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_DEST);
        list->ResourceBarrier(1,&toCopy); list->CopyBufferRegion(mMissArgs.Get(),0,mMissArgsReset.Get(),0,512);
        auto toWrite=CD3DX12_RESOURCE_BARRIER::Transition(mMissArgs.Get(),D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
        list->ResourceBarrier(1,&toWrite);
    }
    stamp(0);
    bindObject(false); bindGround();
    list->SetComputeRootUnorderedAccessView(6,mMisses->GetGPUVirtualAddress()); list->SetComputeRootUnorderedAccessView(7,mMissArgs->GetGPUVirtualAddress());
    list->SetPipelineState(mCull.Get()); list->Dispatch(512/8,512/8,activeSlices*planes); Barrier(list);
    stamp(1);
    Scan(list,tileCount);
    stamp(2);
    auto bindCompact=[&](UINT length,UINT capacity) {
        list->SetComputeRootSignature(mCompactRoot.Get());
        ID3D12Resource* resources[8]={mRecords.Get(),mValues.Get(),mOffsets.Get(),mTotals.Get(),mTiles.Get(),mTileDispatch.Get(),counters,mMasks.Get()};
        for(UINT i=0;i<8;++i) list->SetComputeRootUnorderedAccessView(i,resources[i]->GetGPUVirtualAddress());
        const UINT data[2]={length,capacity}; list->SetComputeRoot32BitConstants(8,2,data,0);
    };
    bindCompact(tileCount,TileCapacity); list->SetPipelineState(mCompact.Get()); list->Dispatch((tileCount+255)/256,1,1); Barrier(list);
    bindCompact(TileCapacity,SourceCapacity); list->SetPipelineState(mClear.Get()); list->Dispatch((TileCapacity+255)/256,1,1); Barrier(list);
    stamp(3);
    const D3D12_RESOURCE_BARRIER beforeHeavy[2]={
        CD3DX12_RESOURCE_BARRIER::Transition(mTiles.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE),
        CD3DX12_RESOURCE_BARRIER::Transition(mTileDispatch.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT) };
    // The listed tiles' exact ground, by full waves, kept in this frame's table for the heavy pass.
    const D3D12_RESOURCE_BARRIER missesToRead[2]={
        CD3DX12_RESOURCE_BARRIER::Transition(mMisses.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE),
        CD3DX12_RESOURCE_BARRIER::Transition(mMissArgs.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT) };
    list->ResourceBarrier(2,missesToRead);
    bindObject(false); bindGround();
    list->SetComputeRootShaderResourceView(8,mMisses->GetGPUVirtualAddress()); list->SetComputeRootShaderResourceView(9,mMissArgs->GetGPUVirtualAddress());
    list->SetPipelineState(mGroundPass.Get());
    list->ExecuteIndirect(dispatchSignature,1,mMissArgs.Get(),0,nullptr,0); Barrier(list);
    stamp(4);
    // Reset probe jobs (offset 0) and deferred-tile dispatch (offset 256) before lean Pass 1 placement.
    const D3D12_RESOURCE_BARRIER missesResetPre[2]={
        CD3DX12_RESOURCE_BARRIER::Transition(mMisses.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
        CD3DX12_RESOURCE_BARRIER::Transition(mMissArgs.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT,D3D12_RESOURCE_STATE_COPY_DEST) };
    list->ResourceBarrier(2,missesResetPre);
    list->CopyBufferRegion(mMissArgs.Get(),0,mMissArgsReset.Get(),0,512);
    const D3D12_RESOURCE_BARRIER beforePass1[3]={
        CD3DX12_RESOURCE_BARRIER::Transition(mMissArgs.Get(),D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
        beforeHeavy[0], beforeHeavy[1] };
    list->ResourceBarrier(3,beforePass1);
    bindObject(true); bindGround();
    list->SetComputeRootUnorderedAccessView(6,mMisses->GetGPUVirtualAddress());
    list->SetComputeRootUnorderedAccessView(7,mMissArgs->GetGPUVirtualAddress());
    list->SetPipelineState(mPlacement.Get());
    list->ExecuteIndirect(dispatchSignature,1,mTileDispatch.Get(),0,nullptr,0); Barrier(list);
    // Evaluate any uncached plant/transport exact-ground probe jobs in full 64-lane waves (1 ReliefElevation copy),
    // then re-run lean mPlacement ONLY on the deferred tiles (reading from mRecords and mMissArgs+256).
    const D3D12_RESOURCE_BARRIER beforeProbe[5]={
        CD3DX12_RESOURCE_BARRIER::Transition(mMisses.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE),
        CD3DX12_RESOURCE_BARRIER::Transition(mMissArgs.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT),
        CD3DX12_RESOURCE_BARRIER::Transition(mTiles.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
        CD3DX12_RESOURCE_BARRIER::Transition(mTileDispatch.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
        CD3DX12_RESOURCE_BARRIER::Transition(mRecords.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE) };
    list->ResourceBarrier(5,beforeProbe);
    list->SetComputeRootShaderResourceView(8,mMisses->GetGPUVirtualAddress());
    list->SetComputeRootShaderResourceView(9,mMissArgs->GetGPUVirtualAddress());
    list->SetComputeRootUnorderedAccessView(11,mTiles->GetGPUVirtualAddress()); // unused in probe & Pass 2; avoids SRV/UAV aliasing on mRecords
    list->SetPipelineState(mGroundPass.Get());
    list->ExecuteIndirect(dispatchSignature,1,mMissArgs.Get(),0,nullptr,0); Barrier(list);
    list->SetComputeRootShaderResourceView(8,mRecords->GetGPUVirtualAddress());
    list->SetComputeRootShaderResourceView(9,mMissArgs->GetGPUVirtualAddress()+256);
    list->SetPipelineState(mPlacement.Get());
    list->ExecuteIndirect(dispatchSignature,1,mMissArgs.Get(),256,nullptr,0); Barrier(list);
    mGroundParity^=1u;
    stamp(5);
    const D3D12_RESOURCE_BARRIER afterHeavy[3]={
        CD3DX12_RESOURCE_BARRIER::Transition(mRecords.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
        CD3DX12_RESOURCE_BARRIER::Transition(mMisses.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
        CD3DX12_RESOURCE_BARRIER::Transition(mMissArgs.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS) };
    list->ResourceBarrier(3,afterHeavy);
    Scan(list,TileCapacity);
    list->SetComputeRootSignature(mCompactRoot.Get());
    ID3D12Resource* scatterResources[6]={mMasks.Get(),mScratch.Get(),instances,mOffsets.Get(),mTotals.Get(),counters};
    for (UINT i=0;i<6;++i) list->SetComputeRootUnorderedAccessView(i,scatterResources[i]->GetGPUVirtualAddress());
    const UINT scatterSettings[2]={TileCapacity,SourceCapacity}; list->SetComputeRoot32BitConstants(8,2,scatterSettings,0);
    list->SetPipelineState(mScatter.Get()); list->Dispatch((TileCapacity+255)/256,1,1); Barrier(list);
    stamp(6);
}
