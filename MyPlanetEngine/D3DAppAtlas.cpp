#include "D3DApp.h"
#include "GpuHelpers.h"
#include "PlanetMap.h"
#include <algorithm>
#include <cstring>
#include <iomanip>
#include <sstream>

namespace {
constexpr double Degree=Mission::Pi/180;
enum class Feature { Coast, Mountain, Volcano };
struct Transect { XMFLOAT4 land, sea; };
struct Reading { XMFLOAT4 site, surface, rise, high; };
static_assert(sizeof(Transect)==32 && sizeof(Reading)==64, "AtlasSurvey.hlsl layout");

XMFLOAT4 Direction(Vec3d v, float mode=0) {
    return {float(v.x),float(v.y),float(v.z),mode};
}

struct Query {
    Vec3d centre;
    std::string kind;
    double radius, planet, min1, min3, min8, max3, max8;
    double distance(Vec3d v) const {
        return planet*std::atan2(Length(Cross(centre,v)),Dot(centre,v));
    }
    bool accepts(const Reading& r, const std::string& type) const {
        if (kind!="scenic" && kind!=type && !(kind=="beach" && type=="tropical_beach") &&
            !(kind=="coast" && (type=="tropical_beach" || type=="beach"))) return false;
        return r.rise.x>=min1 && r.rise.y>=min3 && r.rise.z>=min8 && r.rise.y<=max3 && r.rise.z<=max8;
    }
};
struct Scan {
    Transect line;
    Feature feature;
    float relief;
};

// Read the existing sea-level contour. Closest sections give local coverage.
// Sample the rest by arc length. Zooming changes both the spacing and the cross sections.
void Shores(const Query& q, const std::vector<Vec3d>& coast, std::vector<Scan>& out) {
    struct Arc { Vec3d a,b; double length,range; };
    std::vector<Arc> arcs;
    const double margin=18;
    const double limit=std::cos(std::min(Mission::Pi,(q.radius+margin)/q.planet));
    for (size_t i=0; i<coast.size(); i+=2) {
        const auto a=coast[i], b=coast[i+1];
        if (std::max(Dot(q.centre,a),Dot(q.centre,b))<limit) continue;
        if (q.kind=="tropical_beach" && std::abs(a.y)>.405) continue;
        const double size=Length(b-a)*q.planet;
        if (size>.001) arcs.push_back({a,b,size,q.distance(Normalize(a+b))});
    }
    auto probe=[&](Vec3d p, Vec3d axis, double km) {
        const Vec3d span=axis*(km/q.planet);
        out.push_back({{Direction(Normalize(p+span)),Direction(Normalize(p-span))},Feature::Coast,0});
    };
    // Two orthogonal sets of shorter cuts resolve inlets and islands absent on the coarse map.
    // Always include the requested coordinate, including on a second, tighter zoom.
    const Vec3d x=Normalize(Cross(std::abs(q.centre.y)<.9?Vec3d{0,1,0}:Vec3d{1,0,0},q.centre));
    const Vec3d y=Cross(q.centre,x);
    const double width=std::min(q.radius,24.);
    for (int j=-16;j<=16;++j) for (int i=-16;i<16;++i) {
        const double dx=(i+.5)*width/16, dy=j*width/16;
        if (std::hypot(dx,dy)>width*1.04) continue;
        probe(Normalize(q.centre+(x*dx+y*dy)*(1/q.planet)),x,width/32);
        probe(Normalize(q.centre+(x*dy+y*dx)*(1/q.planet)),y,width/32);
    }
    if (arcs.empty()) return;
    std::sort(arcs.begin(),arcs.end(),[](const Arc& a,const Arc& b){return a.range<b.range;});
    for (size_t i=0;i<std::min<size_t>(arcs.size(),512);++i) {
        const auto& a=arcs[i];
        probe(Normalize(a.a+a.b),Normalize(Cross(a.a,a.b)),6);
    }
    double length=0;
    for (const auto& a:arcs) length+=a.length;
    const double spacing=std::max(.08,length/2048);
    double at=.5*spacing;
    for (const auto& a:arcs) {
        for (; at<a.length; at+=spacing) {
            const Vec3d mid=Normalize(a.a+(a.b-a.a)*(at/a.length));
            probe(mid,Normalize(Cross(a.a,a.b)),std::min(12.,std::max(2.,a.length)));
        }
        at-=a.length;
    }
}

void Peaks(const Query& q, const std::vector<float>& e, std::vector<Scan>& out) {
    using namespace PlanetMap;
    const uint32_t tile=q.radius>2000?64:q.radius>500?16:4;
    const double limit=std::cos(std::min(Mission::Pi,q.radius/q.planet));
    double d[3];
    for (uint32_t face=0; face<6; ++face)
        for (uint32_t y=0;y<Size;y+=tile) for (uint32_t x=0;x<Size;x+=tile) {
            const uint32_t first=(face*Size+y)*Size+x;
            CellDirection(first,d);
            if (q.distance({d[0],d[1],d[2]})>q.radius+3.*tile*q.planet/Size) continue;
            uint32_t peak=None;
            for (uint32_t j=0;j<tile;++j) for (uint32_t i=0;i<tile;++i) {
                const uint32_t c=first+j*Size+i;
                if (e[c]<1200 || (peak!=None && e[c]<=e[peak])) continue;
                CellDirection(c,d);
                if (Dot(q.centre,{d[0],d[1],d[2]})>=limit) peak=c;
            }
            if (peak==None) continue;
            CellDirection(peak,d);
            const float relief=float(SurfaceAt(e,d).relief);
            if (relief>=500) out.push_back({{Direction({d[0],d[1],d[2]},1),{}},Feature::Mountain,relief});
        }
}
}

void D3DApp::CreateComputerAtlas(const Tectonics::Map& tectonics, ID3DBlob* planetShader,
                                 D3D12_GPU_DESCRIPTOR_HANDLE terrain) {
    const auto shader=LoadShader(L"AtlasSurvey.cso");
    uint64_t key=mComputerTerrainKey;
    for (ID3DBlob* blob : {planetShader,shader.Get()}) {
        const auto* data=static_cast<const uint8_t*>(blob->GetBufferPointer());
        for (size_t i=0; i<blob->GetBufferSize(); ++i) key=(key^data[i])*0x100000001b3ull;
    }
    mComputerChart=std::to_string(mSettings.seed)+"-"+std::to_string(key);
    mSurveyVolcanoes=tectonics.volcanoes;
    mSurveyTerrain=terrain;
    D3D12_COMPUTE_PIPELINE_STATE_DESC desc={};
    desc.pRootSignature=mTerrainProbeRoot.Get(); desc.CS=CD3DX12_SHADER_BYTECODE(shader.Get());
    Check(md3dDevice->CreateComputePipelineState(&desc,IID_PPV_ARGS(&mComputerSurvey)),"Terrain survey");
}

std::string D3DApp::SurveyTerrain(const std::string& request) {
    Query q{};
    std::istringstream args(request);
    std::string extra;
    double lat,lon;
    if (!(args>>q.kind>>lat>>lon>>q.radius>>q.min1>>q.min3>>q.min8>>q.max3>>q.max8) || args>>extra ||
        !(lat>=-90 && lat<=90 && lon>=-180 && lon<=180 && q.radius>0 && q.radius<=20050 &&
          q.min1>=0 && q.min3>=0 && q.min8>=0 && q.max3<=100000 && q.max8<=100000))
        return "error\tFenêtre de recherche ou profil invalide.";
    if (!mComputerSurvey || !mConstantBuffer) return "error\tCartographie indisponible.";
    q.planet=PlanetRadius/1000.;
    q.centre={cos(lat*Degree)*cos(lon*Degree),sin(lat*Degree),cos(lat*Degree)*sin(lon*Degree)};
    std::vector<Scan> candidates;
    if (q.kind=="coast" || q.kind=="beach" || q.kind=="tropical_beach" || q.kind=="scenic")
        Shores(q,mComputerCoast,candidates);
    if (q.kind=="mountain" || q.kind=="scenic") Peaks(q,mComputerElevation,candidates);
    if (q.kind=="volcano" || q.kind=="scenic") {
        for (const auto& v:mSurveyVolcanoes) {
            const Vec3d p={v.at[0],v.at[1],v.at[2]};
            if (v.height>=650 && q.distance(p)<=q.radius)
                candidates.push_back({{Direction(p,1),{}},Feature::Volcano,v.height});
        }
    }
    if (candidates.empty()) return "ok\t[]";
    const UINT groups=UINT((candidates.size()+63)/64);
    std::vector<Transect> lines(groups*64,{{0,0,0,-1},{}});
    for (size_t i=0; i<candidates.size(); ++i) lines[i]=candidates[i].line;
    const UINT64 inputBytes=lines.size()*sizeof(Transect);
    const UINT64 bytes=lines.size()*sizeof(Reading);
    auto input=CreateBuffer(md3dDevice.Get(),inputBytes,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
    auto output=CreateBuffer(md3dDevice.Get(),bytes,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
                             D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    auto readback=CreateBuffer(md3dDevice.Get(),bytes,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
    void* mapped=nullptr;
    CD3DX12_RANGE none(0,0);
    Check(input->Map(0,&none,&mapped),"Atlas input mapping");
    std::memcpy(mapped,lines.data(),inputBytes);
    input->Unmap(0,nullptr);
    // The cockpit RPC can run between any two frames. Keep the renderer's allocator and list intact.
    ComPtr<ID3D12CommandAllocator> allocator;
    ComPtr<ID3D12GraphicsCommandList> list;
    Check(md3dDevice->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT,IID_PPV_ARGS(&allocator)),"Survey allocator");
    Check(md3dDevice->CreateCommandList(0,D3D12_COMMAND_LIST_TYPE_DIRECT,allocator.Get(),mComputerSurvey.Get(),
                                        IID_PPV_ARGS(&list)),"Survey list");
    ID3D12DescriptorHeap* heaps[]={mSrvHeap.Get()};
    list->SetDescriptorHeaps(1,heaps);
    list->SetComputeRootSignature(mTerrainProbeRoot.Get());
    list->SetComputeRootConstantBufferView(0,mConstantBuffer->GetGPUVirtualAddress());
    list->SetComputeRootUnorderedAccessView(1,output->GetGPUVirtualAddress());
    list->SetComputeRootDescriptorTable(2,mSurveyTerrain);
    list->SetComputeRootShaderResourceView(4,input->GetGPUVirtualAddress());
    list->Dispatch(groups,1,1);
    auto copy=CD3DX12_RESOURCE_BARRIER::Transition(output.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
    list->ResourceBarrier(1,&copy);
    list->CopyResource(readback.Get(),output.Get());
    Check(list->Close(),"Atlas command close");
    ID3D12CommandList* lists[]={list.Get()};
    mCommandQueue->ExecuteCommandLists(1,lists);
    WaitForPreviousFrame();

    CD3DX12_RANGE range(0,bytes);
    Check(readback->Map(0,&range,&mapped),"Atlas terrain readback");
    const auto* readings=static_cast<const Reading*>(mapped);
    struct Hit { double range; Vec3d up; size_t index; std::string kind; float temp,rain; };
    std::vector<Hit> hits;
    for (size_t i=0; i<candidates.size(); ++i) {
        const auto& r=readings[i];
        if (r.surface.w<1 || !std::isfinite(r.site.w)) continue;
        const auto& c=candidates[i];
        const double d[3]={r.site.x,r.site.y,r.site.z};
        const double latitude=std::atan2(d[1],std::hypot(d[0],d[2]))*180/Mission::Pi;
        const Vec3d up=Normalize({d[0],d[1],d[2]});
        const double rangeKm=q.distance(up);
        if (rangeKm>q.radius) continue;
        float climate[Climate::Channels];
        Climate::At(mClimateCpu,d,climate);
        const float temp=climate[Climate::Temperature], rain=climate[Climate::Precipitation];
        std::string kind;
        if (c.feature==Feature::Volcano) kind="volcano";
        else if (c.feature==Feature::Mountain) {
            if (r.site.w<1200) continue;
            kind="mountain";
        } else if (r.surface.w<2 || temp<3) kind="coast";
        else if (std::abs(latitude)<=23.5 && temp-climate[Climate::Amplitude]>=18 && rain>=800) kind="tropical_beach";
        else kind="beach";
        if (q.accepts(r,kind)) hits.push_back({rangeKm,up,i,kind,temp,rain});
    }
    std::sort(hits.begin(),hits.end(),[](const Hit& a,const Hit& b){return a.range<b.range;});
    std::ostringstream result;
    result << std::setprecision(11) << "ok\t[";
    std::vector<Vec3d> seen;
    for (const auto& hit:hits) {
        if (std::any_of(seen.begin(),seen.end(),[&](Vec3d p){
            return Length(p-hit.up)*q.planet<std::min(5.,q.radius/10);
        })) continue;
        if (!seen.empty()) result<<',';
        seen.push_back(hit.up);
        const auto& c=candidates[hit.index];
        const auto& r=readings[hit.index];
        const double a=std::asin(hit.up.y), b=std::atan2(hit.up.z,hit.up.x);
        result<<"{\"kind\":\""<<hit.kind<<"\",\"lat\":"<<a/Degree<<",\"lon\":"<<b/Degree
              <<",\"ground_m\":"<<r.site.w<<",\"sea_temperature_c\":"<<hit.temp
              <<",\"rain_mm\":"<<hit.rain<<",\"relief_m\":"<<c.relief<<",\"slope\":"<<r.surface.x;
        if (c.feature==Feature::Coast) {
            result<<",\"rise_1km_m\":"<<r.rise.x<<",\"rise_3km_m\":"<<r.rise.y
                  <<",\"rise_8km_m\":"<<r.rise.z<<",\"inland_grade\":"<<r.rise.w
                  <<",\"inland_height_m\":"<<r.surface.z<<",\"offshore_depth_m\":"<<r.surface.y;
            if (r.high.w>0) {
                const double east=r.high.z*cos(b)-r.high.x*sin(b);
                const double north=r.high.y*cos(a)-(r.high.x*cos(b)+r.high.z*sin(b))*sin(a);
                result<<",\"high_distance_m\":"<<r.high.w<<",\"high_bearing_deg\":"
                      <<std::fmod(std::atan2(east,north)/Degree+360.,360.);
            }
        }
        result<<'}';
        if (seen.size()==32) break; // bounded IPC reply
    }
    readback->Unmap(0,&none);
    return result.str()+"]";
}
