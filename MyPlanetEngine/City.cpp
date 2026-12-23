#include "City.h"
#include "GpuHelpers.h"
#include "WalkController.h"
#include <algorithm>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iomanip>
#include <map>
#include <memory>

using namespace DirectX;
using Microsoft::WRL::ComPtr;
namespace {
struct Reader {
    std::ifstream file;
    explicit Reader(const std::wstring& path):file(path,std::ios::binary) { if(!file)throw std::runtime_error("City asset missing."); }
    void bytes(void* p,size_t n) { if(!file.read(static_cast<char*>(p),n))throw std::runtime_error("City asset truncated."); }
    template<class T>T read(){T v;bytes(&v,sizeof(v));return v;}
    void magic(const char* expected){char m[8];bytes(m,8);if(memcmp(m,expected,8))throw std::runtime_error("Unsupported city format.");}
    void end(){if(file.peek()!=EOF)throw std::runtime_error("Unexpected city trailing data.");}
};
float Size(const XMFLOAT3& a,const XMFLOAT3& b){return std::max({b.x-a.x,b.y-a.y,b.z-a.z});}
float SmoothDoor(float u){u=std::min(std::max(u,0.0f),1.0f);return u*u*(3.0f-2.0f*u);}
bool Ground(const std::string& name){return name=="streets"||name.rfind("ground_",0)==0;}
constexpr double WallRadius=.28;
constexpr UINT MaxCityModels=512,MaxCityVertices=16000000,MaxCityIndices=48000000,MaxCityContacts=65536;
}

XMMATRIX City::Shadow() const { return mFrame?XMMatrixTranspose(XMLoadFloat4x4(&mFrame->shadow)):XMMatrixIdentity(); }

#include "CityRovers.inl"
#include "CityShuttle.inl"
#include "V9Cabin.h"
#include "CityPier.inl"
#include "CityHome.inl"

// The +X docking collar on a pressurised pad is level with the tube floor.
// Where the tube is absent, connect that exact floor to the pad's graded
// apron. The street pass draws the same steel faces used for boot contact.
void City::ConnectOpenCollars(const std::vector<Vertex>& vertices,const std::vector<UINT>& indices){
    std::vector<UINT> walk,walls;
    mLandingDecks.clear();
    for(const auto& site:mPlacements){
        const auto& pad=mModels[site.model];
        if(pad.name!="lunar_landing_pad")continue;
        const auto& q=site.instance.originYaw;
        // Keep support independent of the parked hull, which disappears for a live V9.
        const auto deck=LandingDeck::Fit(q.x,q.y,q.z,pad.walkTris);
        if(deck.radius>0)mLandingDecks.push_back(deck);
        const float c=std::cos(q.w),s=std::sin(q.w);
        float lip=pad.hi.x-.01f,sill=pad.lo.z,half=0;
        for(const auto& tri:pad.walkTris)for(const auto v:{tri.a,tri.b,tri.c}){
            if(v.x<lip)continue;
            if(v.x>lip){lip=v.x;sill=v.z;half=0;}
            half=std::max(half,std::abs(v.y));
        }
        const float rise=sill-pad.lo.z;
        if(rise<=Walker::MaxStep || rise>1.f || half<.6f || half>2.f)continue;
        const float run=3*rise,ground=pad.lo.z-.035f;
        auto point=[&](float x,float y,float z){return XMFLOAT3(q.x+c*x-s*y,q.y+s*x+c*y,q.z+z);};
        const auto outside=point(lip+.5f,0,sill);
        bool connected=false;
        for(const auto& other:mPlacements){
            if(&other==&site)continue;
            const auto& model=mModels[other.model];
            const auto& p=other.instance.originYaw;
            const float dx=outside.x-p.x,dy=outside.y-p.y;
            const float u=dx*std::cos(p.w)+dy*std::sin(p.w),v=dy*std::cos(p.w)-dx*std::sin(p.w);
            if(u>=model.lo.x && u<=model.hi.x && v>=model.lo.y && v<=model.hi.y &&
               outside.z>=p.z+model.lo.z && outside.z<=p.z+model.hi.z){connected=true;break;}
        }
        if(connected)continue;
        // Reuse the metal tread finish from the exterior EVA walkways.
        const auto& lod=pad.levels.front();
        float material=-1;
        for(UINT i=lod.first;i<lod.first+lod.count;++i){
            const auto& v=vertices[indices[i]];
            if(v.n[2]>.85f && v.p[2]>pad.lo.z+.2f*rise && v.p[2]<pad.lo.z+.8f*rise &&
               v.p[0]>.7f*lip && std::abs(v.p[1])>half &&
               mFootMaterials[UINT(v.material)].deck==FootDeck::Metal){material=v.material;break;}
        }
        if(material<0)continue;
        auto face=[&](std::vector<UINT>& group,XMFLOAT3 a,XMFLOAT3 b,XMFLOAT3 d,XMFLOAT3 e){
            const auto u=XMVectorSubtract(XMLoadFloat3(&b),XMLoadFloat3(&a));
            const auto v=XMVectorSubtract(XMLoadFloat3(&e),XMLoadFloat3(&a));
            XMFLOAT3 n;
            XMStoreFloat3(&n,XMVector3Normalize(XMVector3Cross(u,v)));
            const UINT i=UINT(mRoadVertices.size());
            for(const auto p:{a,b,d,e}){
                Vertex vert={{p.x,p.y,p.z},{n.x,n.y,n.z},{(p.x-q.x)*.5f,(p.y-q.y)*.5f},material,1.f,{}};
                mRoadVertices.push_back(vert);
            }
            group.insert(group.end(),{i,i+1,i+2,i,i+2,i+3});
        };
        // A rounded lip on each side tapers into the ground at the toe.
        const float y[]={-half,-half+.035f,-half+.09f,-half+.13f,half-.13f,half-.09f,half-.035f,half};
        const float z[]={-.014f,.025f,.025f,0,0,.025f,.025f,-.014f};
        auto top=[&](int i){return point(lip-.02f,y[i],sill+z[i]);};
        auto toe=[&](int i){return point(lip+run,y[i],ground);};
        for(int i=0;i<7;++i)face(walk,top(i),toe(i),toe(i+1),top(i+1));
        for(int edge:{0,7}){
            const auto a=top(edge),b=toe(edge),d=point(lip-.02f,y[edge],ground);
            const auto i=UINT(mRoadVertices.size());
            const float side=edge?1.f:-1.f;
            for(const auto p:{a,b,d})mRoadVertices.push_back({{p.x,p.y,p.z},{-s*side,c*side,0},{p.x,p.z},material,.72f,{}});
            walls.insert(walls.end(),{i,i+(edge?1:2),i+(edge?2:1)});
        }
    }
    mRoadIndices.insert(mRoadIndices.begin()+mWalkIndices,walk.begin(),walk.end());
    mWalkIndices+=UINT(walk.size());
    mRoadIndices.insert(mRoadIndices.end(),walls.begin(),walls.end());
}

void City::Initialize(ID3D12Device* device,ID3D12GraphicsCommandList* cmd,ID3D12DescriptorHeap* heap,UINT base,
                      const std::wstring& folder,UINT worldSeed,DXGI_FORMAT hdr,DXGI_FORMAT sunFormat,float radius,bool optionalForOtherSeeds,
                      void (*flushUploads)(void*),void* flushCtx,const ParkedV9* fleet) {
    if(folder.empty())return;
    Reader scene(folder+L"\\scene.bin");scene.magic("CITYSCN1");
    const UINT sceneVersion=scene.read<UINT>();
    if(sceneVersion<1||sceneVersion>5)throw std::runtime_error("Unsupported city scene version.");
    if(scene.read<UINT>()!=worldSeed) {
        if(optionalForOtherSeeds)return;
        throw std::runtime_error("City scene does not match the planet seed.");
    }
    mRadius=radius;
    Reader lib(folder+L"\\library.bin");lib.magic("CITYLIB1");
    const UINT version=lib.read<UINT>();if(version<1||version>5)throw std::runtime_error("Unsupported city library version.");
    const UINT count=lib.read<UINT>(),materials=lib.read<UINT>(),nv=lib.read<UINT>(),ni=lib.read<UINT>();
    if(!count||count>MaxCityModels||!materials||materials>2048||!nv||nv>MaxCityVertices||!ni||ni>MaxCityIndices||ni%3)
        throw std::runtime_error("City library budget invalid.");
    for(UINT i=0;i<count;++i){
        char name[64];lib.bytes(name,64);if(!memchr(name,0,64))throw std::runtime_error("Invalid city model name.");
        Model m;m.name=name;m.lo=lib.read<XMFLOAT3>();m.hi=lib.read<XMFLOAT3>();
        const UINT levels=lib.read<UINT>();if(levels<1||levels>7)throw std::runtime_error("Invalid city LOD count.");
        for(UINT k=0;k<levels;++k){
            Level l={};
            if(version>=4){l=lib.read<Level>();}
            else{l.first=lib.read<UINT>();l.count=lib.read<UINT>();l.glassFirst=l.first+l.count;l.glassCount=0;}
            if(l.first>ni||l.count>ni-l.first||l.count%3||l.glassFirst>ni||l.glassCount>ni-l.glassFirst||l.glassCount%3)
                throw std::runtime_error("City index range invalid.");
            if(l.glassCount>0)mHasGlass=true;
            m.levels.push_back(l);
        }
        if(version>=4){
            const UINT nWalk=lib.read<UINT>(),nWall=lib.read<UINT>();
            if(nWalk>MaxCityContacts||nWall>MaxCityContacts)throw std::runtime_error("City collision budget exceeded.");
            m.walkTris.resize(nWalk);if(nWalk)lib.bytes(m.walkTris.data(),nWalk*sizeof(Tri));
            m.wallTris.resize(nWall);if(nWall)lib.bytes(m.wallTris.data(),nWall*sizeof(Tri));
        }
        if(version>=5){
            const UINT nProps=lib.read<UINT>();
            if(nProps>2048)throw std::runtime_error("City prop budget exceeded.");
            m.props.resize(nProps);if(nProps)lib.bytes(m.props.data(),nProps*sizeof(PropRef));
            for(const auto& pr:m.props)if(pr.model>=count||!std::isfinite(pr.pos.x+pr.pos.y+pr.pos.z+pr.yaw+pr.scale)||!(pr.scale>0))
                throw std::runtime_error("Invalid city prop reference.");
        }
        mModels.push_back(std::move(m));
    }
    std::vector<XMFLOAT4> materialData(materials*3);
    for(UINT i=0;i<materials;++i){lib.bytes(materialData.data()+i*3,(version==1?2:3)*sizeof(XMFLOAT4));if(version==1)materialData[i*3+2]={0,1,0,0};}
    std::vector<Vertex> vertices(nv);std::vector<UINT> indices(ni);
    if(version>=4)lib.bytes(vertices.data(),vertices.size()*sizeof(Vertex));
    else if(version>=3)for(auto& v:vertices){lib.bytes(&v,40);v.uv2[0]=v.uv[0];v.uv2[1]=v.uv[1];}
    else for(auto& v:vertices){lib.bytes(&v,36);v.ambient=1;v.uv2[0]=v.uv[0];v.uv2[1]=v.uv[1];}
    lib.bytes(indices.data(),indices.size()*4);lib.end();
    for(auto& v:vertices){for(float f:v.p)if(!std::isfinite(f))throw std::runtime_error("Nonfinite city vertex.");if(v.material<0||v.material>=materials)throw std::runtime_error("Invalid city material.");}
    for(UINT i:indices)if(i>=nv)throw std::runtime_error("Invalid city index.");
    // Same role, roughness and metallic fraction as CityPixel and tools/city/materials.py.
    // Non-bearing details (lights, paint, etc.) leave the actual finish audible.
    auto materialContact=[](const XMFLOAT4& properties) {
        const float rough=properties.x;
        switch(UINT(properties.w+.5f)){
        case 8: return FootContact(FootSurface::Grass);
        case 9: case 27: return FootContact(FootSurface::Soil);
        case 12: return FootContact(FootSurface::Gravel);
        case 2: case 23: return FootContact(FootDeck::Wood,rough); // timber, slats
        case 5: return properties.y>0 ? FootContact(FootDeck::Metal,rough) : FootContact{}; // bronze or paint
        case 19: return FootContact(FootDeck::Metal,rough);
        case 18: case 30: return FootContact(FootDeck::Soft,rough); // rubber, fabric
        case 0: case 7: return FootContact(FootDeck::Tile,rough); // ceramic and cut stone
        case 13: case 14: case 26: return FootContact(FootDeck::Paving,rough);
        default: return FootContact{};
        }
    };
    auto materialImpact=[](const XMFLOAT4& properties) {
        const float metal=properties.y;
        switch(UINT(properties.w+.5f)){
        case 8: return EmImpactMaterial::Grass;
        case 9: case 12: case 27: return EmImpactMaterial::Dirt;
        case 2: case 23: return EmImpactMaterial::Wood;
        case 5: return metal>.25f ? EmImpactMaterial::Metal : EmImpactMaterial::Stone;
        case 19: return EmImpactMaterial::Metal;
        case 15: case 16: case 17: return EmImpactMaterial::Glass;
        case 0: case 7: case 13: case 14: case 26: return EmImpactMaterial::Stone;
        default: return metal>.45f ? EmImpactMaterial::Metal : EmImpactMaterial::Stone;
        }
    };
    for(UINT i=0;i<materials;++i){
        mFootMaterials.push_back(materialContact(materialData[3*i+1]));
        mImpactMaterials.push_back(materialImpact(materialData[3*i+1]));
    }
    for(size_t id=0;id<mModels.size();++id){
        auto& m=mModels[id];
        // Keep only the berth of a legacy shuttle. The replacement V9
        // uses its measured cabin envelope for parked collisions,
        // in bank coordinates (forward, left, height above the deck).
        if(m.name=="civil_shuttle"){
            m.parkedShuttle=m.vehicle=true;
            m.props.clear();m.walkTris.clear();m.wallTris.clear();
            m.lo={0,0,0};m.hi={0,0,0};
            auto quad=[&](XMFLOAT3 a,XMFLOAT3 b,XMFLOAT3 c,XMFLOAT3 d){
                m.wallTris.push_back({a,b,c});
                m.wallTris.push_back({a,c,d});
            };
            const auto& hull=V9Cabin::Detail::hull;
            for(size_t j=1;j<sizeof(hull)/sizeof(*hull);++j){
                const auto a=hull[j-1],b=hull[j];
                auto section=[&](V9Cabin::Detail::Section h,float side){
                    const float x=-float(h.y),u=float(h.low)*side,w=float(h.span)*side;
                    const float top=float(V9Cabin::Detail::Roof(h.y)-V9Cabin::Ground);
                    m.lo.x=std::min(m.lo.x,x);m.hi.x=std::max(m.hi.x,x);
                    m.lo.y=std::min(m.lo.y,w);m.hi.y=std::max(m.hi.y,w);
                    m.hi.z=std::max(m.hi.z,top);
                    return std::array<XMFLOAT3,3>{{{x,u,0},{x,u,1.72f},{x,w,top}}};
                };
                const auto left=section(a,1),right=section(a,-1),nextLeft=section(b,1),nextRight=section(b,-1);
                for(int k=0;k<2;++k){
                    quad(left[k],nextLeft[k],nextLeft[k+1],left[k+1]);
                    quad(right[k+1],nextRight[k+1],nextRight[k],right[k]);
                }
                // A jump onto the closed roof must find support at every LOD.
                if(b.y>a.y){
                    m.walkTris.push_back({left[2],nextLeft[2],nextRight[2]});
                    if(a.span>0)m.walkTris.push_back({left[2],nextRight[2],right[2]});
                }
                if(j+1==sizeof(hull)/sizeof(*hull))
                    quad(left[1],right[1],nextRight[2],nextLeft[2]);
            }
        }
    }
    mLatitude=scene.read<double>();mLongitude=scene.read<double>();
    if(!std::isfinite(mLatitude)||!std::isfinite(mLongitude)||std::abs(mLatitude)>89.9||std::abs(mLongitude)>180)throw std::runtime_error("Invalid city anchor.");
    const UINT np=scene.read<UINT>();
    UINT rv=scene.read<UINT>(),ri=scene.read<UINT>();
    if(np>8192||rv>2000000||ri>6000000||ri%3)throw std::runtime_error("City scene capacity exceeded.");
    mLandGrid=scene.read<XMFLOAT4>();
    // Version 4: posts, beams, rails and walls follow the walkable triangles.
    mWalkIndices=sceneVersion>=4?scene.read<UINT>():ri;
    if(mWalkIndices>ri||mWalkIndices%3)throw std::runtime_error("City walkable range invalid.");
    if(sceneVersion>=3)scene.bytes(mLandBits.data(),sizeof(mLandBits));
    else {
        std::array<UINT,512> oldBits;scene.bytes(oldBits.data(),sizeof(oldBits));
        auto words=reinterpret_cast<UINT*>(mLandBits.data());
        for(UINT y=0;y<128;++y)for(UINT x=0;x<128;++x){UINT bit=y*128+x;if(!(oldBits[bit/32]&(1u<<(bit%32))))continue;
            for(UINT dy=0;dy<2;++dy)for(UINT dx=0;dx<2;++dx){UINT target=(y*2+dy)*256+x*2+dx;words[target/32]|=1u<<(target%32);}}
        mLandGrid.z*=.5f;
    }
    // v5 joints index the serialized placements, including omitted V9 berths.
    std::vector<UINT> scenePlacements(sceneVersion>=5?np:0,UINT(-1));
    for(UINT i=0;i<np;++i){
        Placement p={};p.model=scene.read<UINT>();p.instance.originYaw=scene.read<XMFLOAT4>();
        p.instance.detail={scene.read<float>(),1,0,0};p.instance.propLight={0,0,0,0};
        if(p.model>=count)throw std::runtime_error("City placement model invalid.");
        const auto& q=p.instance.originYaw;
        if(!std::isfinite(q.x+q.y+q.z+q.w+p.instance.detail.x)||std::abs(q.x)>12000||std::abs(q.y)>12000)
            throw std::runtime_error("City placement invalid.");
        if(mModels[p.model].parkedShuttle){
            // A live renderer with no optional V9 pack leaves the berth empty.
            // CPU walking probes still need the same parked hulls without a GPU.
            if(device && (!fleet || fleet->levels.empty()))continue;
            mShuttleBerths.push_back(q);
            mShuttlePlacements.push_back(UINT(mPlacements.size()));
        }
        if(sceneVersion>=5)scenePlacements[i]=UINT(mPlacements.size());
        mPlacements.push_back(p);
    }
    mRoadVertices.resize(rv);mRoadIndices.resize(ri);
    if(sceneVersion>=2)for(auto& v:mRoadVertices){scene.bytes(&v,40);v.uv2[0]=v.uv[0];v.uv2[1]=v.uv[1];}
    else for(auto& v:mRoadVertices){scene.bytes(&v,36);v.ambient=1;v.uv2[0]=v.uv[0];v.uv2[1]=v.uv[1];}
    scene.bytes(mRoadIndices.data(),size_t(ri)*4);
    std::vector<PierJoint> joints;
    if(sceneVersion>=5){
        const UINT n=scene.read<UINT>();
        if(n>np)throw std::runtime_error("City pier joint count invalid.");
        joints.reserve(n);
        for(UINT i=0;i<n;++i){
            const UINT id=scene.read<UINT>(),kind=scene.read<UINT>();
            const float angle=scene.read<float>(),turn=std::abs(angle);
            if(id>=np || scenePlacements[id]==UINT(-1))
                throw std::runtime_error("City pier joint placement missing or repeated.");
            if(!std::isfinite(angle) || (kind!=PierJoint::Elbow && kind!=PierJoint::Tee) ||
               (kind==PierJoint::Elbow && (turn<XMConvertToRadians(10.f)-1e-6f || turn>XMConvertToRadians(115.f)+1e-6f)) ||
               (kind==PierJoint::Tee && std::abs(turn-XM_PIDIV2)>1e-6f))
                throw std::runtime_error("City pier joint angle or type invalid.");
            joints.push_back({scenePlacements[id],kind,angle});
            scenePlacements[id]=UINT(-1);
        }
    }
    scene.end();
    for(UINT i:mRoadIndices)if(i>=rv)throw std::runtime_error("City street index invalid.");
    // Optional interactive door definitions (doors.bin, CITYDOR1): hinged & sliding leaves animated per placement.
    mDoorStates.clear();
    if(GetFileAttributesW((folder+L"\\doors.bin").c_str())!=INVALID_FILE_ATTRIBUTES){
        Reader doors(folder+L"\\doors.bin");doors.magic("CITYDOR1");
        const UINT ver=doors.read<UINT>(),count=doors.read<UINT>();
        if(ver!=1||count>4096)throw std::runtime_error("Unsupported city doors format.");
        for(UINT i=0;i<count;++i){
            const UINT owner=doors.read<UINT>(),leaf=doors.read<UINT>(),flags=doors.read<UINT>();
            if(owner>=mModels.size()||leaf>=mModels.size())throw std::runtime_error("City door model index invalid.");
            DoorDef d={};d.leafModel=leaf;d.flags=flags;
            doors.bytes(&d.pivot,sizeof(XMFLOAT3));
            d.closedYaw=doors.read<float>();d.swingRad=doors.read<float>();
            doors.bytes(&d.slide,sizeof(XMFLOAT3));
            d.ax=doors.read<float>();d.ay=doors.read<float>();d.bx=doors.read<float>();d.by=doors.read<float>();
            d.zMin=doors.read<float>();d.zMax=doors.read<float>();d.interactRadius=doors.read<float>();
            d.skyVis=doors.read<float>();d.warmLamp=doors.read<float>();d.ao=doors.read<float>();
            if(!std::isfinite(d.pivot.x+d.pivot.y+d.pivot.z+d.closedYaw+d.swingRad+d.slide.x+d.slide.y+d.slide.z+d.ax+d.ay+d.bx+d.by+d.zMin+d.zMax+d.interactRadius))
                throw std::runtime_error("Nonfinite city door record.");
            mModels[owner].doors.push_back(d);
        }
        doors.end();
    }
    FitHomeJoinery(vertices,indices,materialData);
    ConnectPadPiers(vertices,indices,joints);
    // A single walk proxy may bridge multiple finishes. Index the upward LOD0
    // faces per model, including ramps, independently of the visible LOD.
    mFloorFinishes.resize(mModels.size());
    for(size_t id=0;id<mModels.size();++id){
        auto& m=mModels[id];
        if(m.parkedShuttle)continue;
        auto& grid=mFloorFinishes[id];
        const auto& l=m.levels.front();
        // Keep authored proxies intact. Large unproxied structures (decks,
        // staircases, parked craft) otherwise have either a box or no contact.
        // Use the actual LOD0 faces within the bank's per-model collision budget.
        const bool derive=m.walkTris.empty() && m.wallTris.empty() && !Ground(m.name) &&
                          !m.FurnitureSize() && l.count/3<=MaxCityContacts;
        if(derive)m.contacts.resize(FinishGrid::Side*FinishGrid::Side);
        else if(m.walkTris.empty())continue;
        for(UINT t=l.first;t+2<l.first+l.count;t+=3){
            const auto& a=vertices[indices[t]];
            const auto& b=vertices[indices[t+1]];
            const auto& c=vertices[indices[t+2]];
            const UINT material=UINT(a.material);
            const Tri face={XMFLOAT3(a.p),XMFLOAT3(b.p),XMFLOAT3(c.p)};
            const auto origin=XMLoadFloat3(&face.a);
            const auto ab=XMVectorSubtract(XMLoadFloat3(&face.b),origin);
            const auto ac=XMVectorSubtract(XMLoadFloat3(&face.c),origin);
            XMFLOAT3 n; XMStoreFloat3(&n,XMVector3Cross(ab,ac));
            // A narrow bevel can exceed the climbing slope without exceeding
            // the controller's settling distance. Keep it continuous with its deck.
            const double rise=std::max({face.a.z,face.b.z,face.c.z})-std::min({face.a.z,face.b.z,face.c.z});
            const bool support=n.z>1e-8f && (rise<=Walker::Settling ||
                n.x*n.x+n.y*n.y<=n.z*n.z*Walker::MaxSlope*Walker::MaxSlope);
            const bool finish=support && n.z>=.001f && mFootMaterials[material].Primary()!=FootContact::Count;
            if(!finish && !derive)continue;
            // A foot tests a point. A wall also reaches into neighbouring cells
            // wherever the walking capsule can touch the face.
            const double margin=support?0:WallRadius;
            int low[2],high[2];
            for(unsigned axis=0;axis<2;++axis){
                const float lo=axis?m.lo.y:m.lo.x,hi=axis?m.hi.y:m.hi.x;
                low[axis]=FinishGrid::Cell(std::min({a.p[axis],b.p[axis],c.p[axis]})-margin,lo,hi);
                high[axis]=FinishGrid::Cell(std::max({a.p[axis],b.p[axis],c.p[axis]})+margin,lo,hi);
            }
            auto& mesh=support?m.walkTris:m.wallTris;
            for(int y=low[1];y<=high[1];++y)for(int x=low[0];x<=high[0];++x){
                const int index=y*FinishGrid::Side+x;
                if(finish)grid.cells[index].push_back(UINT(grid.faces.size()));
                if(derive){
                    auto& cell=m.contacts[index];
                    (support?cell.walk:cell.wall).push_back(UINT(mesh.size()));
                }
            }
            if(derive)mesh.push_back(face);
            if(finish)grid.faces.push_back({face,material});
        }
    }
    ConnectOpenCollars(vertices,indices);
    rv=UINT(mRoadVertices.size());ri=UINT(mRoadIndices.size());
    BuildRovers(vertices,indices,materialData);
    BuildParkedShuttle(fleet,vertices,indices,materialData);
    BuildFurniture(vertices,indices);
    if(rv&&ri){
        // Local ground chunks are culled separately; a street view no longer
        // submits every path and every foundation across the entire city.
        std::map<std::pair<int,int>,std::vector<UINT>> chunks;
        for(UINT t=0;t<ri;t+=3){float x=0,y=0;for(UINT k=0;k<3;++k){x+=mRoadVertices[mRoadIndices[t+k]].p[0]/3;y+=mRoadVertices[mRoadIndices[t+k]].p[1]/3;}
            auto& chunk=chunks[{int(floor(x/64)),int(floor(y/64))}];for(UINT k=0;k<3;++k)chunk.push_back(mRoadIndices[t+k]);}
        for(const auto& entry:chunks){const auto& cell=entry.first;const auto& chunk=entry.second;
            Model road;road.name="ground_"+std::to_string(cell.first)+"_"+std::to_string(cell.second);
            float minX=1e9f,maxX=-1e9f,minY=1e9f,maxY=-1e9f;
            for(UINT source:chunk){const auto& v=mRoadVertices[source];
                minX=std::min(minX,v.p[0]);maxX=std::max(maxX,v.p[0]);
                minY=std::min(minY,v.p[1]);maxY=std::max(maxY,v.p[1]);}
            const float cx=.5f*(minX+maxX),cy=.5f*(minY+maxY);
            road.lo={1e9f,1e9f,1e9f};road.hi={-1e9f,-1e9f,-1e9f};road.levels.push_back({UINT(indices.size()),UINT(chunk.size()),UINT(indices.size()+chunk.size()),0});
            std::map<UINT,UINT> remap;
            for(UINT source:chunk){auto result=remap.emplace(source,UINT(vertices.size()));const auto it=result.first;
                if(result.second){Vertex v=mRoadVertices[source];v.p[0]-=cx;v.p[1]-=cy;vertices.push_back(v);
                    road.lo.x=std::min(road.lo.x,v.p[0]);road.lo.y=std::min(road.lo.y,v.p[1]);road.lo.z=std::min(road.lo.z,v.p[2]);
                    road.hi.x=std::max(road.hi.x,v.p[0]);road.hi.y=std::max(road.hi.y,v.p[1]);road.hi.z=std::max(road.hi.z,v.p[2]);}
                indices.push_back(it->second);}
            mPlacements.push_back({UINT(mModels.size()),{{cx,cy,0,0},{1,1,0,0},{0,0,0,0}}});mModels.push_back(road);
        }
    }
    // The vertical extent follows the placements: a hill city stands hundreds of metres above sea level.
    // Earthworks (grading.bin): pads graded into the relief, with a 32 x 32 cell index. CITYPAD2 gives each pad its yaw
    // and its own bank slope; CITYPAD1 (cos, sin, one slope for all) is converted on load.
    mPads.clear();mGradeIndex.clear();mGradeCells.fill(0);
    if(GetFileAttributesW((folder+L"\\grading.bin").c_str())!=INVALID_FILE_ATTRIBUTES){
        Reader grade(folder+L"\\grading.bin");char magic[8];grade.bytes(magic,8);
        const bool perPad=!memcmp(magic,"CITYPAD2",8);
        if(!perPad&&memcmp(magic,"CITYPAD1",8))throw std::runtime_error("Unsupported city earthworks format.");
        const UINT pads=grade.read<UINT>(),entries=grade.read<UINT>();
        mGradeGrid.w=grade.read<float>();mKnee=grade.read<float>();mRound=grade.read<float>();
        mGradeGrid.x=grade.read<float>();mGradeGrid.y=grade.read<float>();mGradeGrid.z=grade.read<float>();
        if(pads>900||entries>6144||!(mGradeGrid.w>0)||!(mKnee>=0)||!(mRound>=0)||!(mGradeGrid.z>0))throw std::runtime_error("City earthworks invalid.");
        mPads.resize(size_t(pads)*2);grade.bytes(mPads.data(),size_t(pads)*32);
        if(!perPad)for(size_t k=0;k<mPads.size();k+=2){auto& a=mPads[k];a.z=atan2f(a.w,a.z);a.w=mGradeGrid.w;}
        grade.bytes(mGradeCells.data(),sizeof(UINT)*1024);
        mGradeIndex.resize(entries+(entries&1));grade.bytes(mGradeIndex.data(),mGradeIndex.size()*2);grade.end();
        for(UINT cell:mGradeCells)if((cell&0xffff)+(cell>>16)>entries)throw std::runtime_error("City earthwork index invalid.");
        for(UINT i=0;i<entries;++i)if(mGradeIndex[i]>=pads)throw std::runtime_error("City earthwork pad invalid.");
        for(const auto& v:mPads)if(!std::isfinite(v.x+v.y+v.z+v.w))throw std::runtime_error("Nonfinite city earthwork.");
        for(size_t k=0;k<mPads.size();k+=2)if(!(mPads[k].w>0))throw std::runtime_error("City earthwork slope invalid.");
    }
    // The guideway's corridor beyond the land grid: up to 192 segments, in boxes of 8.
    mCorridorInfo={};mCorridorBoxes.clear();mCorridor.clear();
    if(GetFileAttributesW((folder+L"\\corridor.bin").c_str())!=INVALID_FILE_ATTRIBUTES){
        Reader corridor(folder+L"\\corridor.bin");corridor.magic("CITYCOR1");
        const UINT segments=corridor.read<UINT>();const float half=corridor.read<float>();
        if(segments>192||!(half>0&&half<200))throw std::runtime_error("City corridor invalid.");
        mCorridor.resize(segments);corridor.bytes(mCorridor.data(),segments*sizeof(XMFLOAT4));corridor.end();
        for(UINT b=0;b*8<segments;++b){XMFLOAT4 box={1e9f,1e9f,-1e9f,-1e9f};
            for(UINT k=b*8;k<std::min(b*8+8,segments);++k){const auto& s=mCorridor[k];
                if(!std::isfinite(s.x+s.y+s.z+s.w))throw std::runtime_error("Nonfinite city corridor.");
                box.x=std::min({box.x,s.x,s.z});box.y=std::min({box.y,s.y,s.w});box.z=std::max({box.z,s.x,s.z});box.w=std::max({box.w,s.y,s.w});}
            mCorridorBoxes.push_back({box.x-half,box.y-half,box.z+half,box.w+half});}
        mCorridorInfo={float(segments),half,float(mCorridorBoxes.size()),0};
    }
    mBoundsLo={mLandGrid.x,mLandGrid.y,1e9f};mBoundsHi={mLandGrid.x+MaskSide*mLandGrid.z,mLandGrid.y+MaskSide*mLandGrid.z,-1e9f};
    for(const auto& p:mPlacements){if(Ground(mModels[p.model].name))continue;const auto& m=mModels[p.model];
        mBoundsLo.z=std::min(mBoundsLo.z,p.instance.originYaw.z+m.lo.z);mBoundsHi.z=std::max(mBoundsHi.z,p.instance.originYaw.z+m.hi.z);}
    if(mBoundsLo.z>mBoundsHi.z){mBoundsLo.z=0;mBoundsHi.z=20;}
    float x0=FLT_MAX,x1=-FLT_MAX,y0=FLT_MAX,y1=-FLT_MAX;
    for(const auto& p:mPlacements){
        if(mModels[p.model].vehicle)continue;
        const auto& q=p.instance.originYaw;
        x0=std::min(x0,q.x);x1=std::max(x1,q.x);y0=std::min(y0,q.y);y1=std::max(y1,q.y);
    }
    if(x0<=x1)mSiteShadow={.5f*(x0+x1),.5f*(y0+y1),std::min(1080.f,std::max(760.f,std::hypot(x1-x0,y1-y0)+180.f))};
    mByModel.assign(mModels.size(),{});
    for(UINT i=0;i<mPlacements.size();++i){
        const auto id=mPlacements[i].model;
        mByModel[id].push_back(i);
    }
    BuildCover(vertices,indices);
    mCapacity=UINT(mPlacements.size())*4+8192;mBatches.reserve(mModels.size()*7);
    // Placement metadata also drives LOD and collision. Keep actual draw
    // bounds separate, including glass and simplification at every level.
    for(auto& m:mModels){
        XMFLOAT3 lo={FLT_MAX,FLT_MAX,FLT_MAX},hi={-FLT_MAX,-FLT_MAX,-FLT_MAX};
        auto include=[&](UINT first,UINT count){
            for(UINT i=first;i<first+count;++i){
                const auto& p=vertices[indices[i]].p;
                lo.x=std::min(lo.x,p[0]);lo.y=std::min(lo.y,p[1]);lo.z=std::min(lo.z,p[2]);
                hi.x=std::max(hi.x,p[0]);hi.y=std::max(hi.y,p[1]);hi.z=std::max(hi.z,p[2]);
            }
        };
        for(const auto& l:m.levels){include(l.first,l.count);include(l.glassFirst,l.glassCount);}
        if(lo.x<=hi.x)m.geometry={{.5f*(lo.x+hi.x),.5f*(lo.y+hi.y),.5f*(lo.z+hi.z)},
                                {.5f*(hi.x-lo.x),.5f*(hi.y-lo.y),.5f*(hi.z-lo.z)}};
    }
    mPlacementBounds.reserve(mPlacements.size());
    for(const auto& p:mPlacements)mPlacementBounds.push_back(WorldBounds(mModels[p.model],p.instance));
    mShadowInstances.resize(mCapacity);
    mFrame.reset(new Frame{});
    auto upload=[&](const void* data,size_t bytes,D3D12_RESOURCE_STATES state){
        auto buffer=CreateBuffer(device,bytes,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_COPY_DEST);
        auto stage=CreateBuffer(device,bytes,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
        void* ptr=nullptr;CD3DX12_RANGE none(0,0);Check(stage->Map(0,&none,&ptr),"City upload failed.");memcpy(ptr,data,bytes);stage->Unmap(0,nullptr);
        cmd->CopyBufferRegion(buffer.Get(),0,stage.Get(),0,bytes);auto barrier=CD3DX12_RESOURCE_BARRIER::Transition(buffer.Get(),D3D12_RESOURCE_STATE_COPY_DEST,state);
        cmd->ResourceBarrier(1,&barrier);mUploads.push_back(stage);mBytes+=bytes;return buffer;
    };
    auto flushStage=[&](){if(flushUploads){flushUploads(flushCtx);mUploads.clear();}};
    ExposedFloor exposed;
    for(const auto& m:mModels)if(m.name=="shell_house" && !m.doors.empty() && m.doors[0].doubleAction){
        const auto& l=m.levels.front();
        for(UINT k=l.first;k<l.first+l.count;k+=3){
            const auto& a=vertices[indices[k]];const auto& b=vertices[indices[k+1]];const auto& c=vertices[indices[k+2]];
            if(fabsf(a.p[2]-3.935f)>.001f || fabsf(b.p[2]-a.p[2])>.001f || fabsf(c.p[2]-a.p[2])>.001f)continue;
            const float layer=materialData[3*UINT(a.material)+2].z;
            if(layer>.5f && exposed.Locate(a,b,c,.48f,-.45f,.68f)){
                exposed.layer=UINT(layer+.5f);
                break;
            }
        }
    }
    mVertices=upload(vertices.data(),vertices.size()*sizeof(Vertex),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    mIndices=upload(indices.data(),indices.size()*4,D3D12_RESOURCE_STATE_INDEX_BUFFER);
    mMaterials=upload(materialData.data(),materialData.size()*16,D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
    mIndexView={mIndices->GetGPUVirtualAddress(),UINT(indices.size()*4),DXGI_FORMAT_R32_UINT};
    {
        const auto depth=BuildShadowIndices(vertices,indices);
        mShadowIndexBytes=UINT(depth.size()*sizeof(UINT));
        if(mShadowIndexBytes)mShadowIndices=upload(depth.data(),mShadowIndexBytes,D3D12_RESOURCE_STATE_INDEX_BUFFER);
    }
    flushStage();
    {std::vector<Vertex>().swap(vertices);std::vector<UINT>().swap(indices);}
    mInstances=CreateBuffer(device,size_t(mCapacity)*sizeof(Instance)*2,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
    mConstants=CreateBuffer(device,2*SlotBytes,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
    CD3DX12_RANGE noRead(0,0);Check(mInstances->Map(0,&noRead,reinterpret_cast<void**>(&mInstanceBase)),"City instance mapping failed.");
    Check(mConstants->Map(0,&noRead,reinterpret_cast<void**>(&mFrameBase)),"City constant mapping failed.");
    mRoofUpload=CreateBuffer(device,2*RoofCount*sizeof(float),D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
    Check(mRoofUpload->Map(0,&noRead,reinterpret_cast<void**>(&mMappedRoof)),"City roof upload mapping failed.");
    std::memset(mFrameBase,0,2*SlotBytes);
    SetFrameSlot(mFrameSlot);
    const UINT stride=device->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);
    mDsvStride=device->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_DSV);
    auto cpu=heap->GetCPUDescriptorHandleForHeapStart();cpu.ptr+=SIZE_T(base)*stride;
    mTable=heap->GetGPUDescriptorHandleForHeapStart();mTable.ptr+=UINT64(base)*stride;
    D3D12_DESCRIPTOR_HEAP_DESC dsv={D3D12_DESCRIPTOR_HEAP_TYPE_DSV,2,D3D12_DESCRIPTOR_HEAP_FLAG_NONE,0};
    Check(device->CreateDescriptorHeap(&dsv,IID_PPV_ARGS(&mDsv)),"City DSV failed.");
    CD3DX12_HEAP_PROPERTIES gpu(D3D12_HEAP_TYPE_DEFAULT);CD3DX12_CLEAR_VALUE clear(DXGI_FORMAT_D32_FLOAT,1,0);
    auto tex=CD3DX12_RESOURCE_DESC::Tex2D(DXGI_FORMAT_R32_TYPELESS,ShadowSize,ShadowSize,1,1,1,0,D3D12_RESOURCE_FLAG_ALLOW_DEPTH_STENCIL);
    Check(device->CreateCommittedResource(&gpu,D3D12_HEAP_FLAG_NONE,&tex,D3D12_RESOURCE_STATE_DEPTH_WRITE,&clear,IID_PPV_ARGS(&mShadow)),"City shadow allocation failed.");
    auto nearTex=CD3DX12_RESOURCE_DESC::Tex2D(DXGI_FORMAT_R32_TYPELESS,NearShadowSize,NearShadowSize,1,1,1,0,D3D12_RESOURCE_FLAG_ALLOW_DEPTH_STENCIL);
    Check(device->CreateCommittedResource(&gpu,D3D12_HEAP_FLAG_NONE,&nearTex,D3D12_RESOURCE_STATE_DEPTH_WRITE,&clear,IID_PPV_ARGS(&mNearShadow)),"City near shadow allocation failed.");
    D3D12_DEPTH_STENCIL_VIEW_DESC depth={};depth.Format=DXGI_FORMAT_D32_FLOAT;depth.ViewDimension=D3D12_DSV_DIMENSION_TEXTURE2D;
    auto dsvFar=mDsv->GetCPUDescriptorHandleForHeapStart(),dsvNear=dsvFar;dsvNear.ptr+=mDsvStride;
    device->CreateDepthStencilView(mShadow.Get(),&depth,dsvFar);
    device->CreateDepthStencilView(mNearShadow.Get(),&depth,dsvNear);
    // A city may load outside the camera's range. Both shadow SRVs must still
    // contain cleared, readable maps before the first visible shadow pass.
    cmd->ClearDepthStencilView(dsvFar,D3D12_CLEAR_FLAG_DEPTH,1,0,0,nullptr);
    cmd->ClearDepthStencilView(dsvNear,D3D12_CLEAR_FLAG_DEPTH,1,0,0,nullptr);
    D3D12_RESOURCE_BARRIER shadowsReady[]={
        CD3DX12_RESOURCE_BARRIER::Transition(mShadow.Get(),D3D12_RESOURCE_STATE_DEPTH_WRITE,D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE),
        CD3DX12_RESOURCE_BARRIER::Transition(mNearShadow.Get(),D3D12_RESOURCE_STATE_DEPTH_WRITE,D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE)};
    cmd->ResourceBarrier(2,shadowsReady);
    D3D12_SHADER_RESOURCE_VIEW_DESC srv={};srv.Format=DXGI_FORMAT_R32_FLOAT;srv.ViewDimension=D3D12_SRV_DIMENSION_TEXTURE2D;
    srv.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;srv.Texture2D.MipLevels=1;
    device->CreateShaderResourceView(mShadow.Get(),&srv,cpu);
    auto nearCpu=cpu;nearCpu.ptr+=SIZE_T(7)*stride;
    device->CreateShaderResourceView(mNearShadow.Get(),&srv,nearCpu);
    mNearShadowTable=mTable;mNearShadowTable.ptr+=UINT64(7)*stride;
    // Stream texture2D arrays directly from disk into bounded layer-chunk UPLOAD buffers
    // so large cities never allocate multi-hundred-MB CPU vectors or hold >1 GB of staging RAM.
    auto streamArray=[&](ID3D12Resource* target,const D3D12_RESOURCE_DESC& desc,UINT layers,UINT mips,Reader* reader,const unsigned char* fallbackBytes,size_t fallbackSize){
        const UINT chunkMax=flushUploads?8u:layers;
        for(UINT l0=0;l0<layers;l0+=chunkMax){
            const UINT l1=std::min(l0+chunkMax,layers),firstSub=l0*mips,numSub=(l1-l0)*mips;
            std::vector<D3D12_PLACED_SUBRESOURCE_FOOTPRINT> fp(numSub);
            std::vector<UINT> rows(numSub);std::vector<UINT64> rowBytes(numSub);UINT64 totalBytes=0;
            device->GetCopyableFootprints(&desc,firstSub,numSub,0,fp.data(),rows.data(),rowBytes.data(),&totalBytes);
            auto stage=CreateBuffer(device,totalBytes,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
            unsigned char* mapped=nullptr;CD3DX12_RANGE none(0,0);
            Check(stage->Map(0,&none,reinterpret_cast<void**>(&mapped)),"City texture upload map failed.");
            for(UINT s=0;s<numSub;++s){
                const size_t rb=size_t(rowBytes[s]),pitch=size_t(fp[s].Footprint.RowPitch);
                unsigned char* dst=mapped+fp[s].Offset;
                if(reader){
                    if(target==mTextures[2].Get() && l0+s/mips==exposed.layer && s%mips<3){
                        // Do the small read/modify/write on cached memory, never on a write-combined upload heap.
                        std::vector<unsigned char> data(rb*rows[s]);
                        reader->bytes(data.data(),data.size());
                        exposed.Fill(data.data(),rows[s]);
                        for(UINT r=0;r<rows[s];++r)memcpy(dst+r*pitch,data.data()+r*rb,rb);
                    }else if(pitch==rb)reader->bytes(dst,rb*rows[s]);
                    else for(UINT r=0;r<rows[s];++r)reader->bytes(dst+size_t(r)*pitch,rb);
                }else{
                    memcpy(dst,fallbackBytes,std::min(rb,fallbackSize));
                }
            }
            stage->Unmap(0,nullptr);
            for(UINT s=0;s<numSub;++s){
                CD3DX12_TEXTURE_COPY_LOCATION dstLoc(target,firstSub+s),srcLoc(stage.Get(),fp[s]);
                cmd->CopyTextureRegion(&dstLoc,0,0,0,&srcLoc,nullptr);
            }
            mUploads.push_back(stage);
            flushStage();
        }
    };
    for(UINT channel=0;channel<3;++channel){
        UINT size=1,layers=1,mips=1;
        const unsigned char fallbackPx[4]={channel==1?(unsigned char)128:(unsigned char)255,channel==1?(unsigned char)128:(unsigned char)255,255,255};
        std::unique_ptr<Reader> texture;
        if(version>=2){
            texture=std::make_unique<Reader>(folder+L"\\texture"+std::to_wstring(channel)+L".bin");texture->magic("CITYTEX1");
            size=texture->read<UINT>();layers=texture->read<UINT>();mips=texture->read<UINT>();
            if(texture->read<UINT>()!=channel||size<1||size>1024||(size&(size-1))||!layers||layers>64||mips<1||mips>11||mips!=UINT(log2(size))+1)
                throw std::runtime_error("City texture budget or format invalid.");
            for(UINT i=0;i<materials;++i){
                const UINT role=UINT(materialData[i*3+1].w+.5f);
                if(materialData[i*3+2].w>-.5f&&(materialData[i*3+2].x<0||materialData[i*3+2].x>=layers))throw std::runtime_error("City texture layer invalid.");
                if(role!=24&&role!=25&&materialData[i*3+2].z>.5f&&materialData[i*3+2].z>=layers)throw std::runtime_error("City lightmap layer invalid.");
            }
        }
        auto desc=CD3DX12_RESOURCE_DESC::Tex2D(channel==0?DXGI_FORMAT_R8G8B8A8_UNORM_SRGB:DXGI_FORMAT_R8G8B8A8_UNORM,size,size,UINT16(layers),UINT16(mips));
        Check(device->CreateCommittedResource(&gpu,D3D12_HEAP_FLAG_NONE,&desc,D3D12_RESOURCE_STATE_COPY_DEST,nullptr,IID_PPV_ARGS(&mTextures[channel])),"City material texture failed.");
        streamArray(mTextures[channel].Get(),desc,layers,mips,texture.get(),fallbackPx,sizeof(fallbackPx));
        if(texture)texture->end();
        auto barrier=CD3DX12_RESOURCE_BARRIER::Transition(mTextures[channel].Get(),D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);cmd->ResourceBarrier(1,&barrier);
        auto handle=cpu;handle.ptr+=SIZE_T(1+channel)*stride;
        D3D12_SHADER_RESOURCE_VIEW_DESC image={};image.Format=desc.Format;image.ViewDimension=D3D12_SRV_DIMENSION_TEXTURE2DARRAY;
        image.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;image.Texture2DArray.MipLevels=mips;image.Texture2DArray.ArraySize=layers;
        device->CreateShaderResourceView(mTextures[channel].Get(),&image,handle);
    }
    // Displayed draft atlases, block compressed: BC1 sRGB colour, BC5 normal, BC1 metal-roughness.
    // A bank without them binds one white or flat block.
    const bool atlased=GetFileAttributesW((folder+L"\\atlas0.bin").c_str())!=INVALID_FILE_ATTRIBUTES;
    for(UINT channel=0;channel<3;++channel){
        const DXGI_FORMAT format=channel==0?DXGI_FORMAT_BC1_UNORM_SRGB:channel==1?DXGI_FORMAT_BC5_UNORM:DXGI_FORMAT_BC1_UNORM;
        const UINT block=channel==1?16:8;
        UINT size=4,layers=1,mips=1;
        const unsigned char fallbackBc5[16]={128,128,0,0,0,0,0,0,128,128,0,0,0,0,0,0};
        const unsigned char fallbackBc1[8]={255,255,255,255,0,0,0,0};
        std::unique_ptr<Reader> atlas;
        size_t atlasBytes=block;
        if(atlased){
            atlas=std::make_unique<Reader>(folder+L"\\atlas"+std::to_wstring(channel)+L".bin");atlas->magic("CITYATL1");
            size=atlas->read<UINT>();layers=atlas->read<UINT>();mips=atlas->read<UINT>();
            if(atlas->read<UINT>()!=channel||size<4||size>4096||(size&(size-1))||!layers||layers>256||mips!=UINT(log2(size))+1)
                throw std::runtime_error("City atlas budget or format invalid.");
            atlasBytes=0;for(UINT mip=0;mip<mips;++mip){const size_t n=std::max((size>>mip)+3,4u)/4;atlasBytes+=n*n*block*layers;}
        }
        if(channel==0)for(UINT i=0;i<materials;++i)if(materialData[i*3+2].w<-.5f&&(materialData[i*3+2].x<0||materialData[i*3+2].x>=layers))throw std::runtime_error("City atlas layer invalid.");
        auto desc=CD3DX12_RESOURCE_DESC::Tex2D(format,size,size,UINT16(layers),UINT16(mips));
        Check(device->CreateCommittedResource(&gpu,D3D12_HEAP_FLAG_NONE,&desc,D3D12_RESOURCE_STATE_COPY_DEST,nullptr,IID_PPV_ARGS(&mAtlases[channel])),"City atlas texture failed.");
        streamArray(mAtlases[channel].Get(),desc,layers,mips,atlas.get(),channel==1?fallbackBc5:fallbackBc1,block);
        if(atlas)atlas->end();
        mBytes+=atlasBytes;
        auto barrier=CD3DX12_RESOURCE_BARRIER::Transition(mAtlases[channel].Get(),D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);cmd->ResourceBarrier(1,&barrier);
        auto handle=cpu;handle.ptr+=SIZE_T(4+channel)*stride;
        D3D12_SHADER_RESOURCE_VIEW_DESC image={};image.Format=format;image.ViewDimension=D3D12_SRV_DIMENSION_TEXTURE2DARRAY;
        image.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;image.Texture2DArray.MipLevels=mips;image.Texture2DArray.ArraySize=layers;
        device->CreateShaderResourceView(mAtlases[channel].Get(),&image,handle);
    }
    CD3DX12_DESCRIPTOR_RANGE luts(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,3,1),planet(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,29),shadow(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,33),images(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,6,34),charShadow(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,40),nearShadow(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,41),sceneHdr(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,0);
    CD3DX12_ROOT_PARAMETER params[15];params[0].InitAsConstantBufferView(0);params[1].InitAsConstantBufferView(2);
    params[2].InitAsShaderResourceView(30);params[3].InitAsShaderResourceView(31);params[4].InitAsShaderResourceView(32);
    params[5].InitAsDescriptorTable(1,&luts);params[6].InitAsDescriptorTable(1,&planet);params[7].InitAsDescriptorTable(1,&shadow);
    params[8].InitAsDescriptorTable(1,&images);params[9].InitAsDescriptorTable(1,&charShadow);
    params[10].InitAsDescriptorTable(1,&nearShadow);params[11].InitAsDescriptorTable(1,&sceneHdr);
    params[12].InitAsShaderResourceView(42,0,D3D12_SHADER_VISIBILITY_PIXEL);
    params[13].InitAsConstantBufferView(3,0,D3D12_SHADER_VISIBILITY_PIXEL);
    params[14].InitAsUnorderedAccessView(0);
    CD3DX12_STATIC_SAMPLER_DESC samplers[]={CD3DX12_STATIC_SAMPLER_DESC(0,D3D12_FILTER_MIN_MAG_MIP_LINEAR,D3D12_TEXTURE_ADDRESS_MODE_CLAMP,D3D12_TEXTURE_ADDRESS_MODE_CLAMP,D3D12_TEXTURE_ADDRESS_MODE_CLAMP),
        CD3DX12_STATIC_SAMPLER_DESC(4,D3D12_FILTER_COMPARISON_MIN_MAG_LINEAR_MIP_POINT,D3D12_TEXTURE_ADDRESS_MODE_BORDER,D3D12_TEXTURE_ADDRESS_MODE_BORDER,D3D12_TEXTURE_ADDRESS_MODE_BORDER,0,1,D3D12_COMPARISON_FUNC_LESS_EQUAL,D3D12_STATIC_BORDER_COLOR_OPAQUE_WHITE),
        CD3DX12_STATIC_SAMPLER_DESC(5,D3D12_FILTER_ANISOTROPIC)};
    mRoot=CreateRootSignature(device,CD3DX12_ROOT_SIGNATURE_DESC(_countof(params),params,3,samplers));
    InitializeCulling(device);
    auto lighting=LoadShader(L"CityIllumination.cso");
    D3D12_COMPUTE_PIPELINE_STATE_DESC lightingDesc={};
    lightingDesc.pRootSignature=mRoot.Get();
    lightingDesc.CS=CD3DX12_SHADER_BYTECODE(lighting.Get());
    Check(device->CreateComputePipelineState(&lightingDesc,IID_PPV_ARGS(&mLightingPso)),"City illumination PSO failed.");
    mIllumination=CreateBuffer(device,256,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_VERTEX_AND_CONSTANT_BUFFER,
                               D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mImageTable=mTable;mImageTable.ptr+=stride;
    auto vs=LoadShader(L"CityVertex.cso"),ps=LoadShader(L"CityPixel.cso"),sv=LoadShader(L"CityShadow.cso"),gp=LoadShader(L"CityGlass.cso");
    D3D12_GRAPHICS_PIPELINE_STATE_DESC pso={};pso.pRootSignature=mRoot.Get();pso.VS=CD3DX12_SHADER_BYTECODE(vs.Get());pso.PS=CD3DX12_SHADER_BYTECODE(ps.Get());
    pso.RasterizerState=CD3DX12_RASTERIZER_DESC(D3D12_DEFAULT);pso.RasterizerState.CullMode=D3D12_CULL_MODE_NONE;
    pso.BlendState=CD3DX12_BLEND_DESC(D3D12_DEFAULT);pso.DepthStencilState=CD3DX12_DEPTH_STENCIL_DESC(D3D12_DEFAULT);
    pso.DepthStencilState.DepthFunc=D3D12_COMPARISON_FUNC_GREATER;pso.SampleMask=UINT_MAX;pso.PrimitiveTopologyType=D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
    pso.NumRenderTargets=2;pso.RTVFormats[0]=hdr;pso.RTVFormats[1]=sunFormat;pso.DSVFormat=DXGI_FORMAT_D32_FLOAT;pso.SampleDesc.Count=1;
    Check(device->CreateGraphicsPipelineState(&pso,IID_PPV_ARGS(&mDrawPso)),"City drawing PSO failed.");
    auto solid=LoadShader(L"CitySolid.cso");
    auto solidPso=pso;
    solidPso.PS=CD3DX12_SHADER_BYTECODE(solid.Get());
    Check(device->CreateGraphicsPipelineState(&solidPso,IID_PPV_ARGS(&mSolidPso)),"City early depth PSO failed.");
    D3D12_GRAPHICS_PIPELINE_STATE_DESC glassPso=pso;glassPso.PS=CD3DX12_SHADER_BYTECODE(gp.Get());
    glassPso.NumRenderTargets=1;glassPso.RTVFormats[0]=hdr;glassPso.RTVFormats[1]=DXGI_FORMAT_UNKNOWN;
    glassPso.DepthStencilState.DepthWriteMask=D3D12_DEPTH_WRITE_MASK_ZERO;
    auto& rt=glassPso.BlendState.RenderTarget[0];
    rt.BlendEnable=TRUE;rt.SrcBlend=D3D12_BLEND_ONE;rt.DestBlend=D3D12_BLEND_SRC_ALPHA;rt.BlendOp=D3D12_BLEND_OP_ADD;
    rt.SrcBlendAlpha=D3D12_BLEND_ZERO;rt.DestBlendAlpha=D3D12_BLEND_ONE;rt.BlendOpAlpha=D3D12_BLEND_OP_ADD;
    Check(device->CreateGraphicsPipelineState(&glassPso,IID_PPV_ARGS(&mGlassPso)),"City glass PSO failed.");
    pso.VS=CD3DX12_SHADER_BYTECODE(sv.Get());pso.PS={};pso.NumRenderTargets=0;pso.RTVFormats[0]=pso.RTVFormats[1]=DXGI_FORMAT_UNKNOWN;
    pso.DepthStencilState.DepthFunc=D3D12_COMPARISON_FUNC_LESS;pso.RasterizerState.DepthBias=100;pso.RasterizerState.SlopeScaledDepthBias=1.5f;
    Check(device->CreateGraphicsPipelineState(&pso,IID_PPV_ARGS(&mShadowPso)),"City shadow PSO failed.");
    // Bounded 4 m bins index the exact cooked walkable triangles: paths, plazas, decks and steps.
    mRoadCells.resize(MaskSide*MaskSide);
    mRoadWallCells.resize(MaskSide*MaskSide);
    mWalkPlacements.clear();
    for(auto& p:mPlacements)if(!mModels[p.model].walkTris.empty()){
        p.walkEntry=UINT(mWalkPlacements.size());
        mWalkPlacements.push_back(p);
    }
    for(UINT t=0;t<ri;t+=3){
        float lx=1e9f,ly=1e9f,hx=-1e9f,hy=-1e9f;
        for(UINT k=0;k<3;++k){const auto& v=mRoadVertices[mRoadIndices[t+k]];lx=std::min(lx,v.p[0]);ly=std::min(ly,v.p[1]);hx=std::max(hx,v.p[0]);hy=std::max(hy,v.p[1]);}
        auto& grid=t<mWalkIndices?mRoadCells:mRoadWallCells;
        for(int y=std::max(0,int(floor((ly-mLandGrid.y)/mLandGrid.z)));y<=std::min(int(MaskSide)-1,int(floor((hy-mLandGrid.y)/mLandGrid.z)));++y)
            for(int x=std::max(0,int(floor((lx-mLandGrid.x)/mLandGrid.z)));x<=std::min(int(MaskSide)-1,int(floor((hx-mLandGrid.x)/mLandGrid.z)));++x)grid[y*MaskSide+x].push_back(t);
    }
    {
        for(auto& p:mPlacements){
            const auto& ds=mModels[p.model].doors;
            if(ds.empty())continue;
            p.firstDoor=UINT(mDoorStates.size());
            p.doorCount=UINT(ds.size());
            for(const auto& d:ds){
                const bool initOpen=(d.flags&2u)!=0u;
                mDoorStates.push_back({initOpen?1.0f:0.0f,initOpen});
            }
        }
        wchar_t openEnv[8]={};
        if(GetEnvironmentVariableW(L"MYPLANETENGINE_OPEN_DOORS",openEnv,8)&&openEnv[0]==L'1')
            SetAllDoorsOpen(true,true);
    }
    mReady=true;
    SetBankPriority(false);
}

// Keep the dormant body's static bank pageable first. Hints never remove a
// resource or require an explicit fence during takeoff, teleport or landing.
void City::SetBankPriority(bool active) const {
    Microsoft::WRL::ComPtr<ID3D12Device1> device;
    if(!mVertices || FAILED(mVertices->GetDevice(IID_PPV_ARGS(&device))))return;
    ID3D12Pageable* resources[]={mVertices.Get(),mIndices.Get(),mShadowIndices.Get(),mShadow.Get(),mNearShadow.Get(),
        mTextures[0].Get(),mTextures[1].Get(),mTextures[2].Get(),mAtlases[0].Get(),mAtlases[1].Get(),mAtlases[2].Get()};
    const UINT count=UINT(std::remove(std::begin(resources),std::end(resources),nullptr)-std::begin(resources));
    D3D12_RESIDENCY_PRIORITY priorities[_countof(resources)];
    std::fill_n(priorities,count,active?D3D12_RESIDENCY_PRIORITY_HIGH:D3D12_RESIDENCY_PRIORITY_MINIMUM);
    (void)device->SetResidencyPriority(count,resources,priorities);
}

// The parked V9s in either bank represent stationary traffic. Make room for
// an actual arriving craft, including its access stairs. Keep the berth clear
// during liftoff, but release it when the live ship moves to another berth.
void City::UpdateShuttleBerths(const XMFLOAT3& camera,const XMFLOAT3* ship,const XMFLOAT3* traffic,const XMFLOAT3* reserved){
    for(UINT index:mShuttlePlacements){
        auto& p=mPlacements[index];
        const auto& q=p.instance.originYaw;
        const auto& model=mModels[p.model];
        const float reach=.5f*std::hypot(model.hi.x-model.lo.x,model.hi.y-model.lo.y)+6.5f;
        const float deck=q.z-(q.x*q.x+q.y*q.y)/(2*mRadius);
        const bool nearby=std::abs(camera.z-deck)<250.f && std::hypot(camera.x-q.x,camera.y-q.y)<250.f;
        auto present=[&](const XMFLOAT3* craft){
            if(!craft)return false;
            const float altitude=craft->z-deck;
            const float distance=std::hypot(craft->x-q.x,craft->y-q.y);
            return std::abs(altitude)<reach && distance<reach;
        };
        // A live departure leaves an empty berth until the observer leaves.
        // Reserve the destination before descent, including all walk contacts.
        const bool replaced=present(ship) || present(traffic) || present(reserved) || (p.replaced && nearby);
        if(replaced==p.replaced)continue;
        p.replaced=replaced;
        if(p.walkEntry!=UINT(-1))mWalkPlacements[p.walkEntry].replaced=replaced;
        // All LOD, glass, attachment and shadow passes share this sorted list.
        auto& group=mByModel[p.model];
        const auto slot=std::lower_bound(group.begin(),group.end(),index);
        if(replaced)group.erase(slot);
        else group.insert(slot,index);
        mRoofGrid={};
    }
}

// Rain sees the first surface from the sky, including glass roofs and projecting upper floors.
// Bake once from the detailed building mesh. Open courtyards stay open when the drawing LOD changes.
void City::BuildCover(const std::vector<Vertex>& vertices,const std::vector<UINT>& indices) {
    mCover.resize(mModels.size());
    for(UINT k=0;k<mModels.size();++k) {
        const auto& m=mModels[k];
        if(mByModel[k].empty() || Ground(m.name) || m.hi.z<1.6f)continue;
        const float dx=m.hi.x-m.lo.x,dy=m.hi.y-m.lo.y;
        if(!(dx>0 && dy>0 && dx<=128 && dy<=128))continue;
        auto& roof=mCover[k];
        roof.width=int(std::ceil(dx/RoofCell));roof.height=int(std::ceil(dy/RoofCell));
        roof.z.assign(size_t(roof.width)*roof.height,-1e6f);
        const auto& lod=m.levels.front();
        auto raster=[&](UINT first,UINT count) {
            for(UINT index=first;index+2<first+count;index+=3) {
                const float* a=vertices[indices[index]].p;
                const float* b=vertices[indices[index+1]].p;
                const float* c=vertices[indices[index+2]].p;
                if(std::max({a[2],b[2],c[2]})<1.5f)continue;
                const float bx=b[0]-a[0],by=b[1]-a[1],cx=c[0]-a[0],cy=c[1]-a[1];
                const float det=bx*cy-cx*by;
                if(std::abs(det)<1e-7f)continue;
                auto cell=[&](float v,float lo,int n){return std::max(0,std::min(int((v-lo)/RoofCell),n-1));};
                const int x0=cell(std::min({a[0],b[0],c[0]}),m.lo.x,roof.width);
                const int x1=cell(std::max({a[0],b[0],c[0]}),m.lo.x,roof.width);
                const int y0=cell(std::min({a[1],b[1],c[1]}),m.lo.y,roof.height);
                const int y1=cell(std::max({a[1],b[1],c[1]}),m.lo.y,roof.height);
                for(int y=y0;y<=y1;++y)for(int x=x0;x<=x1;++x) {
                    const float px=m.lo.x+(x+.5f)*RoofCell-a[0],py=m.lo.y+(y+.5f)*RoofCell-a[1];
                    const float u=(px*cy-py*cx)/det,v=(py*bx-px*by)/det;
                    if(u<-.00001f || v<-.00001f || u+v>1.00001f)continue;
                    float& h=roof.z[y*roof.width+x];
                    h=std::max(h,a[2]+u*(b[2]-a[2])+v*(c[2]-a[2]));
                }
            }
        };
        raster(lod.first,lod.count);raster(lod.glassFirst,lod.glassCount);
        mCoverPlacements.insert(mCoverPlacements.end(),mByModel[k].begin(),mByModel[k].end());
    }
}

void City::RecenterCover(float x,float y) {
    // At most a 4 m drift inside an 80 m patch, so the complete 64 m local rain volume remains covered.
    const float ox=8*roundf(x/8)-RoofSide*RoofCell*.5f,oy=8*roundf(y/8)-RoofSide*RoofCell*.5f;
    if(mRoofGrid.z>0 && ox==mRoofGrid.x && oy==mRoofGrid.y)return;
    mRoofGrid={ox,oy,1/RoofCell,float(RoofSide)};
    mRoof.assign(RoofCount,-1e6f);
    for(UINT index:mCoverPlacements) {
        const auto& p=mPlacements[index];const auto& q=p.instance.originYaw;
        if(p.replaced)continue;
        const auto& m=mModels[p.model];const auto& roof=mCover[p.model];
        const float radius=std::max(fabsf(m.lo.x),fabsf(m.hi.x))+std::max(fabsf(m.lo.y),fabsf(m.hi.y));
        if(q.x+radius<ox || q.y+radius<oy || q.x-radius>ox+RoofSide*RoofCell || q.y-radius>oy+RoofSide*RoofCell)continue;
        const float c=cosf(q.w),s=sinf(q.w);
        const int x0=std::max(0,int((q.x-radius-ox)/RoofCell)),x1=std::min(RoofSide-1,int((q.x+radius-ox)/RoofCell));
        const int y0=std::max(0,int((q.y-radius-oy)/RoofCell)),y1=std::min(RoofSide-1,int((q.y+radius-oy)/RoofCell));
        for(int j=y0;j<=y1;++j)for(int i=x0;i<=x1;++i) {
            const float dx=ox+(i+.5f)*RoofCell-q.x,dy=oy+(j+.5f)*RoofCell-q.y;
            const int u=int(floorf((dx*c+dy*s-m.lo.x)/RoofCell)),v=int(floorf((dy*c-dx*s-m.lo.y)/RoofCell));
            if(u<0 || u>=roof.width || v<0 || v>=roof.height)continue;
            float& h=mRoof[j*RoofSide+i];
            h=std::max(h,q.z+roof.z[v*roof.width+u]);
        }
    }
    mRoofDirty[0]=mRoofDirty[1]=true;
}

XMFLOAT2 City::UpdateWeather(const XMFLOAT3& eye,float wetness) {
    mWetGlass=wetness;
    const auto shelter=Shelter(eye);
    if(mRoofGrid.z>0 && mRoofDirty[mFrameSlot]) {
        memcpy(mMappedRoof+RoofCount*mFrameSlot,mRoof.data(),RoofCount*sizeof(float));
        mRoofDirty[mFrameSlot]=false;
    }
    return shelter;
}

// The lunar station has no rain pass. Reuse the same CPU enclosure
// measurement for its acoustics without touching a GPU frame in flight.
XMFLOAT2 City::Shelter(const XMFLOAT3& eye) {
    if(!mReady || eye.z>mBoundsHi.z+48 || eye.z<mBoundsLo.z-48 ||
       eye.x<mBoundsLo.x-48 || eye.x>mBoundsHi.x+48 || eye.y<mBoundsLo.y-48 || eye.y>mBoundsHi.y+48) {
        mRoofGrid={};return {};
    }
    RecenterCover(eye.x,eye.y);
    // A small head footprint softens the transition across the lip of an eave.
    const int ix=int((eye.x-mRoofGrid.x)/RoofCell),iy=int((eye.y-mRoofGrid.y)/RoofCell);
    float cover=0;
    for(int j=-1;j<=1;++j)for(int i=-1;i<=1;++i) {
        const float weight=(i==0?2.f:1.f)*(j==0?2.f:1.f)/16.f;
        if(mRoof[(iy+j)*RoofSide+ix+i]>eye.z+.05f)cover+=weight;
    }
    // Horizontal wall slices estimate the solid angle of the room at ear height. Roof and closure
    // are independent: an open shelter blocks direct precipitation without muting the outdoors.
    constexpr int Rays=24;
    std::array<float,Rays> stops={};
    std::array<XMFLOAT2,Rays> dirs;
    for(int r=0;r<Rays;++r)dirs[r]={cosf(r*XM_2PI/Rays),sinf(r*XM_2PI/Rays)};
    float aperture=0;
    for(UINT index:mCoverPlacements) {
        const auto& p=mPlacements[index];const auto& q=p.instance.originYaw;
        if(p.replaced)continue;
        const auto& m=mModels[p.model];
        if(m.wallTris.empty() && !p.doorCount)continue;
        const float z=eye.z-q.z;
        if(z<m.lo.z || z>m.hi.z)continue;
        const float dx=eye.x-q.x,dy=eye.y-q.y;
        if(std::abs(dx)+std::abs(dy)>2*(Size(m.lo,m.hi)+8))continue;
        const float c=cosf(q.w),s=sinf(q.w),x=dx*c+dy*s,y=dy*c-dx*s;
        if(x<m.lo.x-4 || x>m.hi.x+4 || y<m.lo.y-4 || y>m.hi.y+4)continue;
        auto wall=[&](XMFLOAT2 a,XMFLOAT2 b,float amount) {
            const float ax=c*(a.x-x)-s*(a.y-y),ay=s*(a.x-x)+c*(a.y-y);
            const float ex=c*(b.x-a.x)-s*(b.y-a.y),ey=s*(b.x-a.x)+c*(b.y-a.y);
            const float side=ax*ey-ay*ex;
            for(int r=0;r<Rays;++r) {
                const auto& d=dirs[r];
                const float det=d.x*ey-d.y*ex;
                if(fabsf(det)<1e-7f)continue;
                const float along=(ax*d.y-ay*d.x)/det;
                if(side/det>0 && along>=0 && along<=1)stops[r]=std::max(stops[r],amount);
            }
        };
        for(const auto& tri:m.wallTris) {
            const bool a=tri.a.z<z,b=tri.b.z<z,cLow=tri.c.z<z;
            if(a==b && b==cLow)continue;
            auto cut=[&](const XMFLOAT3& l,const XMFLOAT3& h) {
                const float t=(z-l.z)/(h.z-l.z);
                return XMFLOAT2{l.x+t*(h.x-l.x),l.y+t*(h.y-l.y)};
            };
            wall(a==b?cut(tri.a,tri.c):cut(tri.a,tri.b),b==cLow?cut(tri.a,tri.c):cut(tri.b,tri.c),1);
        }
        for(UINT di=0;di<p.doorCount;++di) {
            const auto& d=m.doors[di];
            if(z<d.zMin || z>d.zMax)continue;
            const float open=SmoothDoor(mDoorStates[p.firstDoor+di].open);
            wall({d.ax,d.ay},{d.bx,d.by},1-open);
            const float gap=std::hypot(x-.5f*(d.ax+d.bx),y-.5f*(d.ay+d.by));
            aperture=std::max(aperture,open*std::max(0.f,std::min((4.f-gap)/3.f,1.f)));
        }
    }
    float blocked=0;
    for(float stop:stops)blocked+=stop/Rays;
    const float room=SmoothDoor((blocked-.48f)/.46f)*(.18f+.82f*cover)*(1-.68f*aperture);
    return {cover,room};
}

// Bound CityPoint, including the nonlinear CityBend correction, in bank
// coordinates. Animated rover parts bypass this extra static-box test.
City::Bounds City::WorldBounds(const Model& model,const Instance& instance) const {
    const auto& q=instance.originYaw;
    const auto& p=model.geometry.centre;
    const auto& h=model.geometry.extent;
    const float c=std::cos(q.w),s=std::sin(q.w),scale=instance.propLight.w>0?instance.propLight.w:1.f;
    Bounds b={{q.x+scale*(c*p.x-s*p.y),q.y+scale*(s*p.x+c*p.y),q.z+scale*p.z},
              {scale*(std::abs(c)*h.x+std::abs(s)*h.y),scale*(std::abs(s)*h.x+std::abs(c)*h.y),scale*h.z}};
    // Use maximum |x|, |y| and |z| over the whole box, not just its
    // corners after bending. Leave room for shader and clip roundoff.
    const float x=std::abs(b.centre.x)+b.extent.x,y=std::abs(b.centre.y)+b.extent.y;
    const float z=std::abs(b.centre.z)+b.extent.z;
    const float curve=(x*x+y*y)/(2.f*mRadius*mRadius);
    b.extent.x+=.10f+x*(z/mRadius+curve);
    b.extent.y+=.10f+y*(z/mRadius+curve);
    b.extent.z+=.10f+(mRadius+z)*curve;
    return b;
}

struct City::Clip {
    XMFLOAT4 planes[4];
    explicit Clip(FXMMATRIX matrix){
        const auto m=XMMatrixTranspose(matrix);
        XMStoreFloat4(planes+0,m.r[3]+m.r[0]);XMStoreFloat4(planes+1,m.r[3]-m.r[0]);
        XMStoreFloat4(planes+2,m.r[3]+m.r[1]);XMStoreFloat4(planes+3,m.r[3]-m.r[1]);
    }
    bool Outside(const Bounds& b) const {
        const auto& p=b.centre;const auto& h=b.extent;
        for(const auto& n:planes){
            const float distance=n.x*p.x+n.y*p.y+n.z*p.z+n.w;
            const float reach=std::abs(n.x)*h.x+std::abs(n.y)*h.y+std::abs(n.z)*h.z;
            if(distance < -reach)return true;
        }
        return false;
    }
};

void City::Update(FXMMATRIX model,FXMMATRIX viewProj,const XMFLOAT3& camera,const XMFLOAT3& sun,UINT screenHeight,UINT moon,bool hideParked){
    if(!mReady)return;
    // camera.w carries the body's radius to CityBend (City.hlsli).
    XMStoreFloat4x4(&mFrame->model,XMMatrixTranspose(model));mFrame->sun={sun.x,sun.y,sun.z,float(moon)};mFrame->camera={camera.x,camera.y,camera.z,mRadius};
    UpdateRoverParts();
    if(moon)mTrail.Upload(mFrame->tracks,camera.x,camera.y);
    // Centre the light volume on the viewer, clamped to the city: on a slope a fixed
    // mid-height centre would slide the shadowed area away along the sun's azimuth.
    float sx=std::min(std::max(camera.x,mBoundsLo.x),mBoundsHi.x),sy=std::min(std::max(camera.y,mBoundsLo.y),mBoundsHi.y);
    float sz=std::min(std::max(camera.z,mBoundsLo.z),mBoundsHi.z);
    // The static footprint remains covered on approach. Near a rover,
    // smoothly carry the map beyond the bank instead of clamping it there.
    bool mobile=false;
    for(const auto& vehicle:mRovers){
        const auto& p=vehicle.pose;
        if(std::hypot(p.x-camera.x,p.y-camera.y)<75 && std::abs(camera.z-p.z)<75){
            sx=camera.x;sy=camera.y;sz=camera.z;
            mobile=true;
            break;
        }
    }
    const bool nearActive=std::hypot(camera.x-sx,camera.y-sy)<220.0f&&std::abs(camera.z-sz)<160.0f;
    float span=760;
    if(moon && mSiteShadow.z>0){
        span=mSiteShadow.z;
        const float dx=mSiteShadow.x-camera.x,dy=mSiteShadow.y-camera.y;
        const float focus=mobile?std::min(1.f,.405f*span/std::max(1.f,std::hypot(dx,dy))):1.f;
        sx=camera.x+dx*focus;sy=camera.y+dy*focus;
    }
    XMVECTOR centre=XMVectorSet(sx,sy,sz,1),s=XMLoadFloat3(&sun);
    XMVECTOR up=fabs(sun.z)<.95f?XMVectorSet(0,0,1,0):XMVectorSet(0,1,0,0);
    XMMATRIX shadowMatrix=XMMatrixLookToLH(centre+s*900,-s,up)*XMMatrixOrthographicLH(span,span,.1f,1800);
    XMFLOAT4X4 stable;XMStoreFloat4x4(&stable,shadowMatrix);
    stable._41+=(roundf(stable._41*ShadowSize*.5f)-stable._41*ShadowSize*.5f)*2/ShadowSize;
    stable._42+=(roundf(stable._42*ShadowSize*.5f)-stable._42*ShadowSize*.5f)*2/ShadowSize;
    XMStoreFloat4x4(&mFrame->shadow,XMMatrixTranspose(XMLoadFloat4x4(&stable)));
    // High-resolution near shadow cascade (2048^2 over 56 m -> 2.7 cm/texel, cast from LOD0) for razor-sharp
    // architectural louvers, overhangs, glazing bars and interior sunbeams without affecting distant shadow reach.
    const float nearSpan=56.0f;
    XMVECTOR nearCentre=XMVectorSet(camera.x,camera.y,sz,1);
    XMMATRIX nearMatrix=XMMatrixLookToLH(nearCentre+s*300,-s,up)*XMMatrixOrthographicLH(nearSpan,nearSpan,.1f,600);
    XMFLOAT4X4 nearStable;XMStoreFloat4x4(&nearStable,nearMatrix);
    nearStable._41+=(roundf(nearStable._41*NearShadowSize*.5f)-nearStable._41*NearShadowSize*.5f)*2/NearShadowSize;
    nearStable._42+=(roundf(nearStable._42*NearShadowSize*.5f)-nearStable._42*NearShadowSize*.5f)*2/NearShadowSize;
    XMStoreFloat4x4(&mFrame->nearShadow,XMMatrixTranspose(XMLoadFloat4x4(&nearStable)));
    mFrame->shadowInfo={nearActive?1.0f:0.0f,nearSpan*.5f,1.0f/NearShadowSize,mWetGlass};
    mFrame->roofGrid=mRoofGrid;
    char* const base=mFrameBase+size_t(mFrameSlot)*SlotBytes;
    const auto prefix=offsetof(Frame,roverParts)+mRovers.size()*sizeof(mFrame->roverParts[0]);
    memcpy(base,mFrame.get(),prefix);
    if(moon)memcpy(base+offsetof(Frame,tracks),&mFrame->tracks,sizeof(mFrame->tracks));
    const bool visible=std::hypot(camera.x,camera.y)<18000&&std::abs(camera.z)<18000;
    if(visible!=mVisible)SetBankPriority(visible);
    mVisible=visible;
    mBatches.clear();mShadowBatches.clear();mNearShadowBatches.clear();mVisibleCount=0;mTriangles=0;mShadowTriangles=0;
    mFarReused=mNearReused=false;
    mCullCount=0;mCullRuns.clear();
    if(!mVisible)return;
    const Clip farLight(XMLoadFloat4x4(&stable)),nearLight(XMLoadFloat4x4(&nearStable));
    // Paired views omit the parked fleet from submissions only. Leave its
    // collisions, reservations, population and ground cover untouched.
    const std::vector<UINT> empty;
    auto placements=[&](UINT i) -> const std::vector<UINT>& {
        return hideParked && mModels[i].parkedShuttle ? empty : mByModel[i];
    };
    // Test only against the light. Offscreen buildings can still shadow a visible street.
    auto doorTransform=[&](const Placement& p,const DoorDef& d,UINT di,float& wx,float& wy,float& wz,float& yaw){
        const auto& q=p.instance.originYaw;const float c=cosf(q.w),sn=sinf(q.w);
        const float u=SmoothDoor(mDoorStates[p.firstDoor+di].open);
        const bool sliding=(d.flags&1u)!=0u;
        const float lx=d.pivot.x+(sliding?d.slide.x*u:0.0f);
        const float ly=d.pivot.y+(sliding?d.slide.y*u:0.0f);
        const float lz=d.pivot.z+(sliding?d.slide.z*u:0.0f);
        wx=q.x+c*lx-sn*ly;wy=q.y+sn*lx+c*ly;wz=q.z+lz;
        yaw=q.w+d.closedYaw+(sliding?0.0f:mDoorStates[p.firstDoor+di].Swing(d)*u);
    };
    UINT at=0;
    for(UINT i=0;i<mModels.size();++i){const auto& m=mModels[i];if(Ground(m.name))continue;
        const float extent=Size(m.lo,m.hi),mx=.5f*(m.lo.x+m.hi.x),my=.5f*(m.lo.y+m.hi.y);
        Batch batch={i,UINT(std::min<size_t>(2,m.levels.size()-1)),at,0};
        for(UINT index:placements(i)){const auto& p=mPlacements[index];const auto& q=p.instance.originYaw;
            const float c=cosf(q.w),sn=sinf(q.w),bx=q.x+c*mx-sn*my,by=q.y+sn*mx+c*my;
            if(std::hypot(bx-sx,by-sy)>(moon?span*.724f:550.f)+extent*.5f)continue;
            if(extent<5&&std::hypot(bx-camera.x,by-camera.y)>230)continue;
            if(!p.instance.detail.w && farLight.Outside(mPlacementBounds[index]))continue;
            if(at>=mCapacity)throw std::runtime_error("City shadow capacity exceeded.");
            mShadowInstances[at++]=p.instance;++batch.count;}
        if(batch.count){mShadowBatches.push_back(batch);mShadowTriangles+=UINT64(batch.count)*m.levels[batch.level].count/3;}
    }
    if(!mDoorStates.empty()){
        std::map<std::pair<UINT,UINT>,std::vector<Instance>> doorFarShadows;
        for(UINT i=0;i<mModels.size();++i){const auto& m=mModels[i];if(m.doors.empty())continue;
            for(UINT index:placements(i)){const auto& p=mPlacements[index];const auto& q=p.instance.originYaw;
                if(std::hypot(q.x-camera.x,q.y-camera.y)>220.0f)continue;
                for(UINT di=0;di<p.doorCount;++di){const auto& d=m.doors[di];const auto& pm=mModels[d.leafModel];
                    const UINT pLod=UINT(std::min<size_t>(1,pm.levels.size()-1));
                    if(!pm.levels[pLod].count)continue;
                    float wx,wy,wz,yaw;doorTransform(p,d,di,wx,wy,wz,yaw);
                    Instance inst={};inst.originYaw={wx,wy,wz,yaw};inst.detail={1,1,0,0};
                    inst.propLight={d.skyVis,d.warmLamp,d.ao,1.0f};
                    if(!farLight.Outside(WorldBounds(pm,inst)))doorFarShadows[{d.leafModel,pLod}].push_back(inst);
                }
            }
        }
        for(const auto& kv:doorFarShadows){const UINT pm=kv.first.first,pl=kv.first.second;const auto& vec=kv.second;
            if(at+vec.size()>mCapacity)break;
            Batch batch={pm,pl,at,UINT(vec.size())};
            for(const auto& inst:vec)mShadowInstances[at++]=inst;
            mShadowBatches.push_back(batch);mShadowTriangles+=UINT64(batch.count)*mModels[pm].levels[pl].count/3;
        }
    }
    mFarCount=at;
    if(nearActive){
        for(UINT i=0;i<mModels.size();++i){const auto& m=mModels[i];if(Ground(m.name))continue;
            const float extent=Size(m.lo,m.hi),mx=.5f*(m.lo.x+m.hi.x),my=.5f*(m.lo.y+m.hi.y);
            Batch batch={i,0,at,0};
            for(UINT index:placements(i)){const auto& p=mPlacements[index];const auto& q=p.instance.originYaw;
                const float c=cosf(q.w),sn=sinf(q.w),bx=q.x+c*mx-sn*my,by=q.y+sn*mx+c*my;
                if(std::hypot(bx-camera.x,by-camera.y)>48.0f+extent*.6f)continue;
                if(!p.instance.detail.w && nearLight.Outside(mPlacementBounds[index]))continue;
                if(at>=mCapacity)throw std::runtime_error("City near shadow capacity exceeded.");
                mShadowInstances[at++]=p.instance;++batch.count;}
            if(batch.count){mNearShadowBatches.push_back(batch);mShadowTriangles+=UINT64(batch.count)*m.levels[0].count/3;}
        }
        // Near-range instanced props & interactive doors cast crisp 2048^2 shadows inside rooms & terraces.
        std::map<std::pair<UINT,UINT>,std::vector<Instance>> propShadows;
        for(UINT i=0;i<mModels.size();++i){const auto& m=mModels[i];if(m.props.empty()&&m.doors.empty())continue;
            for(UINT index:placements(i)){const auto& p=mPlacements[index];const auto& q=p.instance.originYaw;
                const float dist=std::hypot(q.x-camera.x,q.y-camera.y);
                if(!m.props.empty()&&dist<=34.0f){
                    const float c=cosf(q.w),s=sinf(q.w);
                    for(const auto& pr:m.props){const auto& pm=mModels[pr.model];
                        const UINT pLod=UINT(std::min<size_t>(dist<18.0f?0:1,pm.levels.size()-1));
                        Instance inst={};
                        inst.originYaw={q.x+c*pr.pos.x-s*pr.pos.y,q.y+s*pr.pos.x+c*pr.pos.y,q.z+pr.pos.z,q.w+pr.yaw};
                        inst.detail={1,1,0,0};inst.propLight={pr.skyVis,pr.warmLamp,pr.ao,pr.scale};
                        if(!nearLight.Outside(WorldBounds(pm,inst)))propShadows[{pr.model,pLod}].push_back(inst);
                    }
                }
                if(p.doorCount&&dist<=48.0f){
                    for(UINT di=0;di<p.doorCount;++di){const auto& d=m.doors[di];const auto& pm=mModels[d.leafModel];
                        if(!pm.levels[0].count)continue;
                        float wx,wy,wz,yaw;doorTransform(p,d,di,wx,wy,wz,yaw);
                        Instance inst={};inst.originYaw={wx,wy,wz,yaw};inst.detail={1,1,0,0};
                        inst.propLight={d.skyVis,d.warmLamp,d.ao,1.0f};
                        if(!nearLight.Outside(WorldBounds(pm,inst)))propShadows[{d.leafModel,0}].push_back(inst);
                    }
                }
            }
        }
        for(const auto& kv:propShadows){const UINT pm=kv.first.first,pl=kv.first.second;const auto& vec=kv.second;
            if(at+vec.size()>mCapacity)break;
            Batch batch={pm,pl,at,UINT(vec.size())};
            for(const auto& inst:vec)mShadowInstances[at++]=inst;
            mNearShadowBatches.push_back(batch);mShadowTriangles+=UINT64(batch.count)*mModels[pm].levels[pl].count/3;
        }
    }
    mNearCount=at-mFarCount;
    const UINT shadowCount=at;
    const XMMATRIX cityClip=model*viewProj;
    const Clip view(cityClip);
    // Classify each placement once. Emit in the original model/level/
    // placement order, including both halves of a dithered transition.
    for(UINT modelIndex=0;modelIndex<mModels.size();++modelIndex){const auto& m=mModels[modelIndex];
        if(placements(modelIndex).empty())continue;
        for(auto& list:mVisibleLevels)list.clear();
        const float extent=Size(m.lo,m.hi),radius=.5f*sqrtf(powf(m.hi.x-m.lo.x,2)+powf(m.hi.y-m.lo.y,2)+powf(m.hi.z-m.lo.z,2));
        const float mx=.5f*(m.lo.x+m.hi.x),my=.5f*(m.lo.y+m.hi.y),mz=.5f*(m.lo.z+m.hi.z);
        const bool isGround=Ground(m.name);
        for(UINT index:placements(modelIndex)){const auto& p=mPlacements[index];const auto& q=p.instance.originYaw;
            if(!p.instance.detail.w && view.Outside(mPlacementBounds[index]))continue;
            const float c=cosf(q.w),sn=sinf(q.w),bx=q.x+c*mx-sn*my,by=q.y+sn*mx+c*my;
            const float bz=q.z+mz-(bx*bx+by*by)/(2*mRadius); // instances stand on their body (City.hlsli CityBend)
            const float distance=std::max(1.0f,sqrtf(powf(bx-camera.x,2)+powf(by-camera.y,2)+powf(bz-camera.z,2))-radius*.3f);
            XMFLOAT4 clip;XMStoreFloat4(&clip,XMVector4Transform(XMVectorSet(bx,by,bz,1),cityClip));
            if(clip.w+radius<=0||std::abs(clip.x)>clip.w+radius*2.5f||std::abs(clip.y)>clip.w+radius*2.5f)continue;
            const float pixels=extent*screenHeight/distance;
            if(!isGround&&(pixels<.7f||(extent<5&&distance>650)))continue;
            if(isGround&&pixels<.35f)continue;
            const float thresholds[4]={520,260,115,42};UINT desired=0;
            while(desired+1<m.levels.size()&&desired<4&&pixels<thresholds[desired])++desired;
            // A complementary screen-space dither relays adjacent levels.
            float fine=1;UINT coarse=desired;
            if(desired+1<m.levels.size()&&desired<4&&pixels<thresholds[desired]*1.2f){coarse=desired+1;fine=std::min(std::max((pixels/thresholds[desired]-1)/.2f,0.0f),1.0f);}
            Instance instance=p.instance;
            instance.detail.y=fine;
            instance.detail.z=0;
            mVisibleLevels[desired].push_back(instance);
            if(coarse!=desired){
                instance.detail.y=-fine;
                instance.detail.z=1;
                mVisibleLevels[coarse].push_back(instance);
            }
        }
        for(UINT level=0;level<mVisibleLevels.size();++level){
            const auto& list=mVisibleLevels[level];
            if(list.empty())continue;
            if(at+list.size()>mCapacity)throw std::runtime_error("City visible capacity exceeded.");
            // Read the CPU list, never the write-combined upload heap. Keep draw
            // order for coplanar interfaces and the later glass pass.
            const bool fading=std::any_of(list.begin(),list.end(),[](const Instance& i){
                return i.detail.y!=1.f || i.detail.z!=0.f;
            });
            mBatches.push_back({modelIndex,level,at,UINT(list.size()),fading});
            std::copy(list.begin(),list.end(),mInstanceData+at);
            at+=UINT(list.size());
            mTriangles+=UINT64(list.size())*m.levels[level].count/3;
        }
    }
    // Dynamic near-range expansion of shared AAA interior/garden props (< 56 m) & interactive doors (< 240 m).
    std::map<std::pair<UINT,UINT>,std::vector<Instance>> propVisible;
    for(UINT modelIndex=0;modelIndex<mModels.size();++modelIndex){const auto& m=mModels[modelIndex];if(m.props.empty()&&m.doors.empty())continue;
        for(UINT index:placements(modelIndex)){const auto& p=mPlacements[index];const auto& q=p.instance.originYaw;
            const float bDist=std::hypot(q.x-camera.x,q.y-camera.y);
            if(!m.props.empty()&&bDist<=56.0f){
                const float c=cosf(q.w),s=sinf(q.w);
                for(const auto& pr:m.props){const auto& pm=mModels[pr.model];
                    const float wx=q.x+c*pr.pos.x-s*pr.pos.y,wy=q.y+s*pr.pos.x+c*pr.pos.y,wz=q.z+pr.pos.z;
                    const float wzBend=wz-(wx*wx+wy*wy)/(2*mRadius);
                    const float pDist=sqrtf(powf(wx-camera.x,2)+powf(wy-camera.y,2)+powf(wzBend-camera.z,2));
                    if(pDist>54.0f)continue;
                    const float pRad=0.5f*Size(pm.lo,pm.hi)*pr.scale+0.6f;
                    XMFLOAT4 clip;XMStoreFloat4(&clip,XMVector4Transform(XMVectorSet(wx,wy,wzBend+pRad*.4f,1),cityClip));
                    if(clip.w+pRad<=0||std::abs(clip.x)>clip.w+pRad*2.2f||std::abs(clip.y)>clip.w+pRad*2.2f)continue;
                    const UINT desired=pDist<18.0f?0:(pDist<34.0f?1:2);
                    const UINT pLod=UINT(std::min<size_t>(desired,pm.levels.size()-1));
                    const float fade=pDist>44.0f?std::max(0.0f,1.0f-(pDist-44.0f)/10.0f):1.0f;
                    if(fade<=0.01f)continue;
                    Instance inst={};
                    inst.originYaw={wx,wy,wz,q.w+pr.yaw};
                    inst.detail={p.instance.detail.x,fade,0.0f,0.0f};
                    inst.propLight={pr.skyVis,pr.warmLamp,pr.ao,pr.scale};
                    if(!view.Outside(WorldBounds(pm,inst)))propVisible[{pr.model,pLod}].push_back(inst);
                }
            }
            if(p.doorCount&&bDist<=240.0f){
                for(UINT di=0;di<p.doorCount;++di){const auto& d=m.doors[di];const auto& pm=mModels[d.leafModel];
                    float wx,wy,wz,yaw;doorTransform(p,d,di,wx,wy,wz,yaw);
                    const float wzBend=wz-(wx*wx+wy*wy)/(2*mRadius);
                    const float pDist=sqrtf(powf(wx-camera.x,2)+powf(wy-camera.y,2)+powf(wzBend+1.3f-camera.z,2));
                    const float pRad=Size(pm.lo,pm.hi)+1.4f;
                    XMFLOAT4 clip;XMStoreFloat4(&clip,XMVector4Transform(XMVectorSet(wx,wy,wzBend+1.3f,1),cityClip));
                    if(clip.w+pRad<=0||std::abs(clip.x)>clip.w+pRad*2.5f||std::abs(clip.y)>clip.w+pRad*2.5f)continue;
                    const UINT desired=pDist<28.0f?0:(pDist<85.0f?1:2);
                    const UINT pLod=UINT(std::min<size_t>(desired,pm.levels.size()-1));
                    Instance inst={};
                    inst.originYaw={wx,wy,wz,yaw};
                    inst.detail={p.instance.detail.x,1.0f,0.0f,0.0f};
                    inst.propLight={d.skyVis,d.warmLamp,d.ao,1.0f};
                    if(!view.Outside(WorldBounds(pm,inst)))propVisible[{d.leafModel,pLod}].push_back(inst);
                }
            }
        }
    }
    for(const auto& kv:propVisible){const UINT pm=kv.first.first,pl=kv.first.second;const auto& vec=kv.second;
        if(at+vec.size()>mCapacity)break;
        Batch batch={pm,pl,at,UINT(vec.size())};
        for(const auto& inst:vec){
            batch.fading|=inst.detail.y!=1.f || inst.detail.z!=0.f;
            mInstanceData[at++]=inst;
        }
        mBatches.push_back(batch);mTriangles+=UINT64(batch.count)*mModels[pm].levels[pl].count/3;
    }
    mVisibleCount=at-shadowCount;
}

// CityShadow needs only position and, on articulated vehicles, a joint.
// Reuse a previous vertex with exactly those inputs across UV, normal and
// material seams. Never merge by distance. A hash collision only misses a
// reuse opportunity. Keep the original primitive order, winding and count.
std::vector<UINT> City::BuildShadowIndices(const std::vector<Vertex>& vertices,const std::vector<UINT>& indices){
    mShadowRanges.resize(mModels.size());
    std::vector<UINT> used(mModels.size(),0);
    for(size_t i=0;i<mModels.size();++i){
        const auto& m=mModels[i];
        if(mByModel[i].empty() || Ground(m.name))continue;
        const UINT farLevel=UINT(std::min<size_t>(2,m.levels.size()-1));
        used[i]|=1u|(1u<<farLevel);
        for(const auto& prop:m.props)used[prop.model]|=3u;
    }
    // Both banks remain bounded. Favour the far pass, which covers most
    // placements. Doors or levels with no compact stream keep the normal IB.
    constexpr size_t budget=(24u<<20)/sizeof(UINT);
    std::vector<UINT> words,remapped,recent(1u<<15);
    for(UINT level:{2u,0u,1u})for(size_t i=0;i<mModels.size();++i){
        const auto& m=mModels[i];
        if(!(used[i]&(1u<<level)) || level>=m.levels.size())continue;
        const auto& lod=m.levels[level];
        if(!lod.count || words.size()+(lod.count+1)/2>budget)continue;
        remapped.resize(lod.count);
        std::fill(recent.begin(),recent.end(),UINT_MAX);
        const bool articulated=m.vehicle && !m.parkedShuttle;
        UINT lo=UINT_MAX,hi=0;
        bool shared=false;
        for(UINT n=0;n<lod.count;++n){
            const auto id=indices[lod.first+n];
            const auto& v=vertices[id];
            UINT bits[3];
            memcpy(bits,v.p,sizeof(bits));
            const UINT h=bits[0]*0x8da6b343u ^ bits[1]*0xd8163841u ^ bits[2]*0xcb1ab31fu;
            auto& match=recent[(h^(h>>16))&(recent.size()-1)];
            if(match==UINT_MAX || memcmp(vertices[match].p,v.p,sizeof(bits))
                || (articulated && vertices[match].uv2[0]!=v.uv2[0]))match=id;
            remapped[n]=match;
            shared|=match!=id;
            lo=std::min(lo,match);hi=std::max(hi,match);
        }
        if(!shared)continue;
        auto& range=mShadowRanges[i][level];
        if(hi-lo<=65535u){
            range.first=UINT(words.size()*2);range.base=lo;range.format=DXGI_FORMAT_R16_UINT;
            for(UINT n=0;n<lod.count;n+=2){
                const UINT second=n+1<lod.count?remapped[n+1]-lo:0;
                words.push_back((remapped[n]-lo)|(second<<16));
            }
        }else if(words.size()+lod.count<=budget){
            range.first=UINT(words.size());range.format=DXGI_FORMAT_R32_UINT;
            words.insert(words.end(),remapped.begin(),remapped.end());
        }
    }
    return words;
}

void City::Bind(ID3D12GraphicsCommandList* cmd,D3D12_GPU_VIRTUAL_ADDRESS frame){
    const UINT64 instBase=mInstances->GetGPUVirtualAddress()+UINT64(mFrameSlot)*mCapacity*sizeof(Instance);
    cmd->SetGraphicsRootSignature(mRoot.Get());cmd->SetGraphicsRootConstantBufferView(0,frame);
    cmd->SetGraphicsRootConstantBufferView(1,mConstants->GetGPUVirtualAddress()+UINT64(mFrameSlot)*SlotBytes);cmd->SetGraphicsRootShaderResourceView(2,mVertices->GetGPUVirtualAddress());
    cmd->SetGraphicsRootShaderResourceView(3,instBase);cmd->SetGraphicsRootShaderResourceView(4,mMaterials->GetGPUVirtualAddress());
    cmd->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);cmd->IASetIndexBuffer(&mIndexView);
}

// The depth-only shader sees the light projection, body radius, instance
// transforms and articulated joints. Keep the two maps independently. The
// previous image is already in SRV state, including the initial clear.
bool City::ShadowCache::Reuse(const XMFLOAT4X4& projection,const std::vector<Batch>& draws,
                              const Instance* data,UINT count,const Frame& frame,size_t roverCount){
    if(!count && instances.empty())return true;
    const size_t parts=roverCount*RoverParts;
    // Draws are contiguous. Their absolute offsets in this frame's upload
    // are immaterial when comparing the contents of the two depth maps.
    if(radius==frame.camera.w && count==instances.size() && draws.size()==batches.size()
        && !memcmp(&matrix,&projection,sizeof(matrix))
        && std::equal(draws.begin(),draws.end(),batches.begin(),[](const Batch& a,const Batch& b){
            return a.model==b.model && a.level==b.level && a.count==b.count;
        })
        && (!count || !memcmp(instances.data(),data,count*sizeof(Instance)))
        && parts==roverParts.size() && (!parts || !memcmp(roverParts.data(),frame.roverParts,parts*sizeof(XMFLOAT4X4))))
        return true;
    matrix=projection;radius=frame.camera.w;
    instances.assign(data,data+count);
    batches=draws;
    roverParts.resize(parts);
    if(parts)memcpy(roverParts.data(),frame.roverParts,parts*sizeof(XMFLOAT4X4));
    return false;
}

void City::DrawShadows(ID3D12GraphicsCommandList* cmd,D3D12_GPU_VIRTUAL_ADDRESS frame){
    if(!mReady||!mVisible)return;
    const auto* data=mShadowInstances.data();
    mFarReused=mFarCache.Reuse(mFrame->shadow,mShadowBatches,data,mFarCount,*mFrame,mRovers.size());
    mNearReused=mNearCache.Reuse(mFrame->nearShadow,mNearShadowBatches,data+mFarCount,mNearCount,*mFrame,mRovers.size());
    if(mFarReused && mNearReused)return;

    D3D12_RESOURCE_BARRIER barriers[2];UINT wc=0;
    for(auto* texture:{mFarReused?nullptr:mShadow.Get(),mNearReused?nullptr:mNearShadow.Get()}){
        if(texture)barriers[wc++]=CD3DX12_RESOURCE_BARRIER::Transition(texture,
            D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_DEPTH_WRITE);
    }
    cmd->ResourceBarrier(wc,barriers);
    Bind(cmd,frame);cmd->SetPipelineState(mShadowPso.Get());
    const UINT64 instBase=mInstances->GetGPUVirtualAddress()+UINT64(mFrameSlot)*mCapacity*sizeof(Instance);
    DXGI_FORMAT active=DXGI_FORMAT_UNKNOWN;
    UINT vertexBase=0;
    auto render=[&](UINT size,const std::vector<Batch>& batches,UINT offset,UINT count,bool nearMap){
        auto dsv=mDsv->GetCPUDescriptorHandleForHeapStart();
        if(nearMap)dsv.ptr+=mDsvStride;
        cmd->OMSetRenderTargets(0,nullptr,FALSE,&dsv);
        cmd->ClearDepthStencilView(dsv,D3D12_CLEAR_FLAG_DEPTH,1,0,0,nullptr);
        if(!count)return;
        if(nearMap){
            auto* dst=mFrameBase+size_t(mFrameSlot)*SlotBytes+FrameStride;
            memcpy(dst,mFrame.get(),offsetof(Frame,roverParts)+mRovers.size()*sizeof(mFrame->roverParts[0]));
            memcpy(dst+offsetof(Frame,shadow),&mFrame->nearShadow,sizeof(mFrame->nearShadow));
            cmd->SetGraphicsRootConstantBufferView(1,FrameAddress()+FrameStride);
        }
        memcpy(mInstanceData+offset,data+offset,count*sizeof(Instance));
        const CD3DX12_VIEWPORT viewport(0.0f,0.0f,float(size),float(size));const CD3DX12_RECT rect(0,0,LONG(size),LONG(size));
        cmd->RSSetViewports(1,&viewport);cmd->RSSetScissorRects(1,&rect);
        for(const auto& batch:batches){
            const auto& lod=mModels[batch.model].levels[batch.level];
            if(!lod.count)continue;
            const auto& range=mShadowRanges[batch.model][batch.level];
            if(active!=range.format){
                active=range.format;
                if(active==DXGI_FORMAT_UNKNOWN)cmd->IASetIndexBuffer(&mIndexView);
                else {
                    const D3D12_INDEX_BUFFER_VIEW view={mShadowIndices->GetGPUVirtualAddress(),mShadowIndexBytes,active};
                    cmd->IASetIndexBuffer(&view);
                }
            }
            if(vertexBase!=range.base){
                vertexBase=range.base;
                cmd->SetGraphicsRootShaderResourceView(2,mVertices->GetGPUVirtualAddress()+UINT64(vertexBase)*sizeof(Vertex));
            }
            cmd->SetGraphicsRootShaderResourceView(3,instBase+UINT64(batch.first)*sizeof(Instance));
            cmd->DrawIndexedInstanced(lod.count,batch.count,active==DXGI_FORMAT_UNKNOWN?lod.first:range.first,0,0);
        }
    };
    if(!mFarReused)render(ShadowSize,mShadowBatches,0,mFarCount,false);
    if(!mNearReused)render(NearShadowSize,mNearShadowBatches,mFarCount,mNearCount,true);
    for(UINT i=0;i<wc;++i)std::swap(barriers[i].Transition.StateBefore,barriers[i].Transition.StateAfter);
    cmd->ResourceBarrier(wc,barriers);
}

void City::InitializeCulling(ID3D12Device* device){
    static_assert(sizeof(CullPacket)==48 && offsetof(CullPacket,destination)==40,"CityCull packet layout");
    static_assert(sizeof(Instance)==48,"CityCull instance layout");
    CD3DX12_DESCRIPTOR_RANGE pyramid(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,1);
    CD3DX12_ROOT_PARAMETER params[8];
    params[0].InitAsConstantBufferView(0);
    params[1].InitAsConstantBufferView(2);
    params[2].InitAsConstants(5,1);
    params[3].InitAsDescriptorTable(1,&pyramid);
    params[4].InitAsShaderResourceView(0);
    params[5].InitAsShaderResourceView(31);
    params[6].InitAsUnorderedAccessView(0);
    params[7].InitAsUnorderedAccessView(1);
    mCullRoot=CreateRootSignature(device,CD3DX12_ROOT_SIGNATURE_DESC(_countof(params),params));
    const auto shader=LoadShader(L"CityCull.cso");
    D3D12_COMPUTE_PIPELINE_STATE_DESC pso={};
    pso.pRootSignature=mCullRoot.Get();
    pso.CS=CD3DX12_SHADER_BYTECODE(shader.Get());
    Check(device->CreateComputePipelineState(&pso,IID_PPV_ARGS(&mCullPso)),"City Hi-Z pipeline failed.");
    D3D12_INDIRECT_ARGUMENT_DESC args[2]={};
    args[0].Type=D3D12_INDIRECT_ARGUMENT_TYPE_SHADER_RESOURCE_VIEW;
    args[0].ShaderResourceView.RootParameterIndex=3;
    args[1].Type=D3D12_INDIRECT_ARGUMENT_TYPE_DRAW_INDEXED;
    const D3D12_COMMAND_SIGNATURE_DESC signature={CullStride,2,args,0};
    Check(device->CreateCommandSignature(&signature,mRoot.Get(),IID_PPV_ARGS(&mCullSignature)),"City indirect drawing failed.");
    // Two upload slices, one GPU-only output pair sequenced by the direct queue.
    // Reuse the current depth hierarchy. No extra depth allocation or readback.
    mCullUpload=CreateBuffer(device,2*CullCapacity*sizeof(CullPacket),D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
    const CD3DX12_RANGE noRead(0,0);
    Check(mCullUpload->Map(0,&noRead,reinterpret_cast<void**>(&mCullMapped)),"City packet mapping failed.");
    mCullInstances=CreateBuffer(device,mCapacity*sizeof(Instance),D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mCullCommands=CreateBuffer(device,CullCapacity*CullStride,D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mCullRuns.reserve(64);
}

void City::BindOpaque(ID3D12GraphicsCommandList* cmd,D3D12_GPU_VIRTUAL_ADDRESS frame,D3D12_GPU_DESCRIPTOR_HANDLE luts,D3D12_GPU_DESCRIPTOR_HANDLE planet,D3D12_GPU_DESCRIPTOR_HANDLE charShadow){
    D3D12_RESOURCE_BARRIER light=CD3DX12_RESOURCE_BARRIER::Transition(mIllumination.Get(),D3D12_RESOURCE_STATE_VERTEX_AND_CONSTANT_BUFFER,
                                                   D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
    cmd->ResourceBarrier(1,&light);
    cmd->SetComputeRootSignature(mRoot.Get());
    cmd->SetPipelineState(mLightingPso.Get());
    cmd->SetComputeRootConstantBufferView(0,frame);
    cmd->SetComputeRootConstantBufferView(1,FrameAddress());
    cmd->SetComputeRootDescriptorTable(5,luts);
    cmd->SetComputeRootDescriptorTable(6,planet);
    cmd->SetComputeRootUnorderedAccessView(14,mIllumination->GetGPUVirtualAddress());
    cmd->Dispatch(1,1,1);
    std::swap(light.Transition.StateBefore,light.Transition.StateAfter);
    cmd->ResourceBarrier(1,&light);
    Bind(cmd,frame);
    cmd->SetGraphicsRootConstantBufferView(13,mIllumination->GetGPUVirtualAddress());
    cmd->SetGraphicsRootDescriptorTable(5,luts);cmd->SetGraphicsRootDescriptorTable(6,planet);cmd->SetGraphicsRootDescriptorTable(7,mTable);
    cmd->SetGraphicsRootDescriptorTable(8,mImageTable);cmd->SetGraphicsRootDescriptorTable(9,charShadow);
    cmd->SetGraphicsRootDescriptorTable(10,mNearShadowTable);cmd->SetGraphicsRootDescriptorTable(11,mTable);
}

void City::DrawOccluded(ID3D12GraphicsCommandList* cmd,D3D12_GPU_VIRTUAL_ADDRESS frame,
                        D3D12_GPU_DESCRIPTOR_HANDLE luts,D3D12_GPU_DESCRIPTOR_HANDLE planet,D3D12_GPU_DESCRIPTOR_HANDLE charShadow,
                        D3D12_GPU_DESCRIPTOR_HANDLE hiZ,UINT width,UINT height,UINT mips,UINT viewportWidth,UINT viewportHeight){
    if(!mReady || !mVisible || mBatches.empty())return;
    mCullCount=0;mCullRuns.clear();
    if(!hiZ.ptr || !mips || !viewportWidth || !viewportHeight || width<viewportWidth || height<viewportHeight){
        Draw(cmd,frame,luts,planet,charShadow);
        return;
    }
    const UINT slice=mFrameSlot*CullCapacity;
    const auto destination=mCullInstances->GetGPUVirtualAddress();
    for(const auto& b:mBatches){
        const auto& model=mModels[b.model];
        const auto& lod=model.levels[b.level];
        if(!lod.count)continue;
        const UINT packets=(b.count+31)/32;
        if(packets>CullCapacity-mCullCount){
            // The input remains untouched, including the original glass list.
            mCullCount=0;mCullRuns.clear();
            Draw(cmd,frame,luts,planet,charShadow);
            return;
        }
        if(mCullRuns.empty() || mCullRuns.back().fading!=b.fading)
            mCullRuns.push_back({mCullCount,0,b.fading});
        mCullRuns.back().count+=packets;
        for(UINT i=0;i<b.count;i+=32){
            const UINT first=b.first+i;
            mCullMapped[slice+mCullCount++]={model.geometry.centre,first,model.geometry.extent,std::min(32u,b.count-i),
                lod.first,lod.count,destination+UINT64(first)*sizeof(Instance)};
        }
    }
    if(!mCullCount)return;
    D3D12_RESOURCE_BARRIER barriers[]={
        CD3DX12_RESOURCE_BARRIER::Transition(mCullInstances.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
        CD3DX12_RESOURCE_BARRIER::Transition(mCullCommands.Get(),D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS)
    };
    cmd->ResourceBarrier(2,barriers);
    cmd->SetComputeRootSignature(mCullRoot.Get());
    cmd->SetComputeRootConstantBufferView(0,frame);
    cmd->SetComputeRootConstantBufferView(1,FrameAddress());
    const UINT dimensions[]={width,height,mips,viewportWidth,viewportHeight};
    cmd->SetComputeRoot32BitConstants(2,5,dimensions,0);
    cmd->SetComputeRootDescriptorTable(3,hiZ);
    cmd->SetComputeRootShaderResourceView(4,mCullUpload->GetGPUVirtualAddress()+UINT64(slice)*sizeof(CullPacket));
    cmd->SetComputeRootShaderResourceView(5,mInstances->GetGPUVirtualAddress()+UINT64(mFrameSlot)*mCapacity*sizeof(Instance));
    cmd->SetComputeRootUnorderedAccessView(6,destination);
    cmd->SetComputeRootUnorderedAccessView(7,mCullCommands->GetGPUVirtualAddress());
    cmd->SetPipelineState(mCullPso.Get());
    cmd->Dispatch(mCullCount,1,1);
    for(auto& barrier:barriers)std::swap(barrier.Transition.StateBefore,barrier.Transition.StateAfter);
    cmd->ResourceBarrier(2,barriers);
    BindOpaque(cmd,frame,luts,planet,charShadow);
    for(const auto& run:mCullRuns){
        cmd->SetPipelineState(run.fading?mDrawPso.Get():mSolidPso.Get());
        cmd->ExecuteIndirect(mCullSignature.Get(),run.count,mCullCommands.Get(),UINT64(run.first)*CullStride,nullptr,0);
    }
}

void City::Draw(ID3D12GraphicsCommandList* cmd,D3D12_GPU_VIRTUAL_ADDRESS frame,D3D12_GPU_DESCRIPTOR_HANDLE luts,D3D12_GPU_DESCRIPTOR_HANDLE planet,D3D12_GPU_DESCRIPTOR_HANDLE charShadow){
    if(!mReady||!mVisible)return;
    BindOpaque(cmd,frame,luts,planet,charShadow);
    ID3D12PipelineState* current=nullptr;
    // SV_InstanceID starts at zero in Direct3D even with StartInstanceLocation.
    // Vertex pulling therefore offsets the SRV, not the input-assembler stream.
    const UINT64 instBase=mInstances->GetGPUVirtualAddress()+UINT64(mFrameSlot)*mCapacity*sizeof(Instance);
    for(const auto& b:mBatches){const auto& l=mModels[b.model].levels[b.level];
        if(!l.count)continue;
        auto* next=b.fading?mDrawPso.Get():mSolidPso.Get();
        if(current!=next){cmd->SetPipelineState(next);current=next;}
        cmd->SetGraphicsRootShaderResourceView(3,instBase+UINT64(b.first)*sizeof(Instance));
        cmd->DrawIndexedInstanced(l.count,b.count,l.first,0,0);}
}

void City::DrawGlass(ID3D12GraphicsCommandList* cmd,D3D12_GPU_VIRTUAL_ADDRESS frame,D3D12_GPU_DESCRIPTOR_HANDLE sceneHdr,
                     D3D12_GPU_DESCRIPTOR_HANDLE luts,D3D12_GPU_DESCRIPTOR_HANDLE planet,D3D12_GPU_DESCRIPTOR_HANDLE charShadow){
    if(!mReady||!mVisible||!mHasGlass)return;Bind(cmd,frame);cmd->SetPipelineState(mGlassPso.Get());
    cmd->SetGraphicsRootDescriptorTable(5,luts);cmd->SetGraphicsRootDescriptorTable(6,planet);cmd->SetGraphicsRootDescriptorTable(7,mTable);
    cmd->SetGraphicsRootDescriptorTable(8,mImageTable);cmd->SetGraphicsRootDescriptorTable(9,charShadow);
    cmd->SetGraphicsRootDescriptorTable(10,mNearShadowTable);cmd->SetGraphicsRootDescriptorTable(11,sceneHdr);
    cmd->SetGraphicsRootShaderResourceView(12,RoofAddress());
    const UINT64 instBase=mInstances->GetGPUVirtualAddress()+UINT64(mFrameSlot)*mCapacity*sizeof(Instance);
    for(const auto& b:mBatches){const auto& l=mModels[b.model].levels[b.level];
        if(!l.glassCount)continue;
        cmd->SetGraphicsRootShaderResourceView(3,instBase+UINT64(b.first)*sizeof(Instance));
        cmd->DrawIndexedInstanced(l.glassCount,b.count,l.glassFirst,0,0);}
}

// The earthworks on a natural height, as CityGrade.hlsli computes them on the GPU.
double City::Grade(double x,double y,double h) const {
    if(mPads.empty())return h;
    const int ix=int(floor((x-mGradeGrid.x)/mGradeGrid.z)),iy=int(floor((y-mGradeGrid.y)/mGradeGrid.z));
    if(ix<0||iy<0||ix>=32||iy>=32)return h;
    const UINT packed=mGradeCells[iy*32+ix],first=packed&0xffff,count=packed>>16;
    for(UINT k=0;k<count;++k){
        const auto& a=mPads[size_t(mGradeIndex[first+k])*2];const auto& b=mPads[size_t(mGradeIndex[first+k])*2+1];
        const double c=cos(double(a.z)),s=sin(double(a.z));
        const double qx=(x-a.x)*c+(y-a.y)*s,qy=-(x-a.x)*s+(y-a.y)*c;
        const double ex=fabs(qx)-b.x+b.z,ey=fabs(qy)-b.y+b.z;
        const double dist=std::hypot(std::max(ex,0.0),std::max(ey,0.0))+std::min(std::max(ex,ey),0.0)-b.z;
        const double out=std::max(dist,0.0),limit=a.w*(out<mRound?out*out/(2*mRound):out-.5*mRound),w=std::min(double(mKnee),limit),v=h-b.w,sign=v<0?-1:1,m=fabs(v);
        double clamped=m;
        if(m>=limit+w)clamped=limit;
        else if(m>limit-w){const double t=m-(limit-w);clamped=(limit-w)+t-t*t/(4*std::max(w,1e-6));}
        h=b.w+sign*clamped;
    }
    return h;
}

bool City::StreetSurface(double x,double y,double& height,FootContact* contact) const {
    if(!mReady||mLandGrid.z<=0)return false;
    const int ix=int(floor((x-mLandGrid.x)/mLandGrid.z)),iy=int(floor((y-mLandGrid.y)/mLandGrid.z));
    double best=-1e12;
    if(ix>=0&&iy>=0&&ix<int(MaskSide)&&iy<int(MaskSide)){
        for(UINT t:mRoadCells[iy*MaskSide+ix]){
            const auto& a=mRoadVertices[mRoadIndices[t]];const auto& b=mRoadVertices[mRoadIndices[t+1]];const auto& c=mRoadVertices[mRoadIndices[t+2]];
            const double d=(b.p[1]-c.p[1])*(a.p[0]-c.p[0])+(c.p[0]-b.p[0])*(a.p[1]-c.p[1]);if(fabs(d)<1e-10)continue;
            const double u=((b.p[1]-c.p[1])*(x-c.p[0])+(c.p[0]-b.p[0])*(y-c.p[1]))/d;
            const double v=((c.p[1]-a.p[1])*(x-c.p[0])+(a.p[0]-c.p[0])*(y-c.p[1]))/d;
            if(u>=-1e-5&&v>=-1e-5&&u+v<=1.00001){
                const double z=u*a.p[2]+v*b.p[2]+(1-u-v)*c.p[2];
                if(z>best){
                    best=z;
                    if(contact){
                        *contact=a.material>=0&&a.material<mFootMaterials.size()?mFootMaterials[UINT(a.material)]:FootContact{};
                        if(contact->Primary()==FootContact::Count)*contact=FootContact(FootDeck::Paving);
                    }
                }
            }
        }
    }
    if(best>-1e11){height=best;return true;}
    return false;
}

bool City::Footing(double x,double y,double elevation,FootContact& contact) const {
    // Resolve the same support as walking. Only that placement and storey
    // may supply a finish, even where an upper gallery crosses another floor.
    double roadZ=0,deckZ=0;
    const Placement* source=nullptr;
    FootContact roadContact;
    const bool road=StreetSurface(x,y,roadZ,&roadContact)&&fabs(roadZ-elevation)<.08;
    const bool deck=BuildingSurface(x,y,elevation+.055,deckZ,&source)&&fabs(deckZ-elevation)<.08;
    if(!deck || (road && roadZ>deckZ)){
        if(road)contact=roadContact;
        return road;
    }
    const auto& q=source->instance.originYaw;
    const auto& m=mModels[source->model];
    if(m.parkedShuttle){contact=FootContact(FootDeck::Metal);return true;}
    const auto& grid=mFloorFinishes[source->model];
    const double dx=x-q.x,dy=y-q.y,c=cos(q.w),s=sin(q.w);
    const double u=c*dx+s*dy,v=-s*dx+c*dy,z=deckZ-q.z;
    auto topLayer=[&](double px,double py){
        const int col=FinishGrid::Cell(px,m.lo.x,m.hi.x),row=FinishGrid::Cell(py,m.lo.y,m.hi.y);
        double top=z-.085;
        UINT material=UINT(-1);
        for(UINT index:grid.cells[row*FinishGrid::Side+col]){
            const auto& f=grid.faces[index];
            const auto& a=f.face.a;const auto& b=f.face.b;const auto& r=f.face.c;
            const double det=(b.y-r.y)*(a.x-r.x)+(r.x-b.x)*(a.y-r.y);
            const double i=((b.y-r.y)*(px-r.x)+(r.x-b.x)*(py-r.y))/det;
            const double j=((r.y-a.y)*(px-r.x)+(a.x-r.x)*(py-r.y))/det;
            if(i<-.00001||j<-.00001||i+j>1.00001)continue;
            const double h=i*a.z+j*b.z+(1-i-j)*r.z;
            if(h>top && h<=z+.085){top=h;material=f.material;}
        }
        return material;
    };
    // Vote across the 12 cm sole, centre first on ties. Narrow trim and
    // seams should not change an entire footfall into a metallic strike.
    const UINT sole[]={topLayer(u,v),topLayer(u+.06,v),topLayer(u-.06,v),topLayer(u,v+.06),topLayer(u,v-.06)};
    int most=0;
    contact=FootContact(FootDeck::Paving);
    for(UINT material:sole)if(material!=UINT(-1)){
        const int count=int(std::count(std::begin(sole),std::end(sole),material));
        if(count>most){most=count;contact=mFootMaterials[material];}
    }
    return true;
}

bool City::BuildingSurface(double x,double y,double ceiling,double& height,const Placement** source) const {
    if(source)*source=nullptr;
    if(!mReady||mLandGrid.z<=0)return false;
    double best=-1e12;
    // Keep higher storeys out of the support query until the feet can reach them.
    for(const auto& p:mWalkPlacements){
        if(p.replaced)continue;
        const auto& m=mModels[p.model];
        const auto& q=p.instance.originYaw;const double dx=x-q.x,dy=y-q.y;
        const double c=cos(q.w),s=sin(q.w),lx=c*dx+s*dy,ly=-s*dx+c*dy;
        if(lx<m.lo.x-.5||lx>m.hi.x+.5||ly<m.lo.y-.5||ly>m.hi.y+.5)continue;
        const auto* cell=m.ContactsAt(lx,ly);
        const size_t count=cell?cell->walk.size():m.walkTris.size();
        for(size_t i=0;i<count;++i){
            const auto& tri=m.walkTris[cell?cell->walk[i]:i];
            const double d=(tri.b.y-tri.c.y)*(tri.a.x-tri.c.x)+(tri.c.x-tri.b.x)*(tri.a.y-tri.c.y);if(fabs(d)<1e-10)continue;
            const double u=((tri.b.y-tri.c.y)*(lx-tri.c.x)+(tri.c.x-tri.b.x)*(ly-tri.c.y))/d;
            const double v=((tri.c.y-tri.a.y)*(lx-tri.c.x)+(tri.a.x-tri.c.x)*(ly-tri.c.y))/d;
            if(u>=-1e-4&&v>=-1e-4&&u+v<=1.0001){
                const double z=double(q.z)+u*tri.a.z+v*tri.b.z+(1.0-u-v)*tri.c.z;
                if(z<=ceiling && z>best){best=z;if(source)*source=&p;}
            }
        }
    }
    if(best>-1e11){height=best;return true;}
    return false;
}

bool City::Surface(double x,double y,double current,double& height,double maxRise) const {
    double path,building;
    const double ceiling=current+maxRise;
    const bool street=StreetSurface(x,y,path) && path<=ceiling;
    if(!BuildingSurface(x,y,ceiling,building)){
        if(street)height=path;
        return street;
    }
    height=street?std::max(path,building):building;
    return true;
}

#include "CityFurniture.inl"

bool City::ResolveMovement(double fromX,double fromY,double& x,double& y,double elevation,UINT seat) const {
    if(!mReady)return false;
    const double minX=std::min(fromX,x),maxX=std::max(fromX,x),minY=std::min(fromY,y),maxY=std::max(fromY,y);
    if(mRovers.empty() && (maxX<mLandGrid.x-250.0||minX>mLandGrid.x+MaskSide*mLandGrid.z+250.0||
       maxY<mLandGrid.y-250.0||minY>mLandGrid.y+MaskSide*mLandGrid.z+250.0))return false;
    struct Hull { double qx,qy,c,s,loX,hiX,loY,hiY,base;const Model* model;UINT firstDoor,doorCount; };
    std::vector<Hull> nearby;
    for(const auto& p:mPlacements){
        if(p.replaced)continue;
        const auto& m=mModels[p.model];
        const auto& q=p.instance.originYaw;
        if(m.wallTris.empty() && m.doors.empty() && (Ground(m.name)||m.FurnitureSize()||!m.walkTris.empty()))continue;
        if(elevation>q.z+m.hi.z+.1||elevation+1.8<q.z+m.lo.z)continue;
        const double r=std::hypot(std::max(fabs(double(m.lo.x)),fabs(double(m.hi.x)))+.35,
                                  std::max(fabs(double(m.lo.y)),fabs(double(m.hi.y)))+.35);
        if(q.x+r<minX||q.x-r>maxX||q.y+r<minY||q.y-r>maxY)continue;
        const double c=cos(double(q.w)),s=sin(double(q.w));
        const double loX=m.lo.x-.30,hiX=m.hi.x+.30,loY=m.lo.y-.30,hiY=m.hi.y+.30;
        const double fx=fromX-q.x,fy=fromY-q.y,fu=c*fx+s*fy,fv=-s*fx+c*fy;
        if(m.wallTris.empty()&&m.doors.empty()&&fu>loX&&fu<hiX&&fv>loY&&fv<hiY)continue; // exterior-only conservative hull
        nearby.push_back({q.x,q.y,c,s,loX,hiX,loY,hiY,q.z,&m,p.firstDoor,p.doorCount});
    }
    if(nearby.empty() && mSolids.empty())return false;
    auto segDist2=[](double px,double py,double ax,double ay,double bx,double by){
        const double vx=bx-ax,vy=by-ay,wx=px-ax,wy=py-ay,l2=vx*vx+vy*vy;
        const double t=l2>1e-12?std::min(1.0,std::max(0.0,(wx*vx+wy*vy)/l2)):0.0;
        const double cx=ax+t*vx-px,cy=ay+t*vy-py;return cx*cx+cy*cy;
    };
    auto triDist2=[&](double px,double py,const Tri& t){
        const double d=(t.b.y-t.c.y)*(t.a.x-t.c.x)+(t.c.x-t.b.x)*(t.a.y-t.c.y);
        if(fabs(d)>1e-10){
            const double u=((t.b.y-t.c.y)*(px-t.c.x)+(t.c.x-t.b.x)*(py-t.c.y))/d;
            const double v=((t.c.y-t.a.y)*(px-t.c.x)+(t.a.x-t.c.x)*(py-t.c.y))/d;
            if(u>=0&&v>=0&&u+v<=1)return 0.0;
        }
        return std::min({segDist2(px,py,t.a.x,t.a.y,t.b.x,t.b.y),
                         segDist2(px,py,t.b.x,t.b.y,t.c.x,t.c.y),
                         segDist2(px,py,t.c.x,t.c.y,t.a.x,t.a.y)});
    };
    // Clip slanted walls to the vertical extent of the body before projecting
    // them. Otherwise a soffit or an adjacent storey can block an open passage.
    using Slice=std::array<DirectX::XMFLOAT3,6>;
    auto clip=[](const Slice& in,int n,Slice& out,double z,bool above){
        int count=0;
        for(int i=0;i<n;++i){
            const auto& a=in[i];const auto& b=in[(i+1)%n];
            const bool keepA=above?a.z>=z:a.z<=z,keepB=above?b.z>=z:b.z<=z;
            if(keepA)out[count++]=a;
            if(keepA!=keepB){
                const double t=(z-a.z)/(b.z-a.z);
                out[count++]={float(a.x+(b.x-a.x)*t),float(a.y+(b.y-a.y)*t),float(z)};
            }
        }
        return count;
    };
    auto sliceDist2=[&](double px,double py,const Slice& poly,int n){
        double d2=1e12;
        for(int i=2;i<n;++i)d2=std::min(d2,triDist2(px,py,{poly[0],poly[i-1],poly[i]}));
        return d2;
    };
    // Project the unspent step onto the actual wall, including curved
    // guards. An east/north split alone catches on every oblique segment.
    struct ContactNormal { double x=0,y=0; };
    auto blocked=[&](double prevX,double prevY,double px,double py,ContactNormal* normal=nullptr){
        constexpr double r=WallRadius,r2=r*r;
        for(UINT index:FurnitureAt(px,py)){
            if(index==seat)continue;
            const auto& item=mSolids[index];
            const double d2=FurnitureDistance(item,px,py,elevation);
            // The hips can pass a low table more closely than the shoulders
            // can pass a wall. Allow escape after spawning inside a solid.
            constexpr double hip=.21;
            if(d2<hip*hip){
                const double previous=FurnitureDistance(item,prevX,prevY,elevation);
                if(previous>1e-10 && d2<=previous+1e-8)return true;
            }
        }
        for(const auto& h:nearby){
            const auto& m=*h.model;
            const double u=h.c*(px-h.qx)+h.s*(py-h.qy),v=-h.s*(px-h.qx)+h.c*(py-h.qy);
            if(u<=h.loX||u>=h.hiX||v<=h.loY||v>=h.hiY)continue;
            if(m.wallTris.empty()&&m.doors.empty())return true;
            const double fu=h.c*(prevX-h.qx)+h.s*(prevY-h.qy),fv=-h.s*(prevX-h.qx)+h.c*(prevY-h.qy);
            const double z0=elevation-h.base+0.35,z1=elevation-h.base+1.68;
            const auto* cell=m.ContactsAt(u,v);
            const size_t count=cell?cell->wall.size():m.wallTris.size();
            for(size_t i=0;i<count;++i){
                const auto& tri=m.wallTris[cell?cell->wall[i]:i];
                const double tMin=std::min({double(tri.a.z),double(tri.b.z),double(tri.c.z)});
                const double tMax=std::max({double(tri.a.z),double(tri.b.z),double(tri.c.z)});
                if(tMax<z0||tMin>z1)continue;
                if(u+r<std::min({tri.a.x,tri.b.x,tri.c.x})||u-r>std::max({tri.a.x,tri.b.x,tri.c.x})||
                   v+r<std::min({tri.a.y,tri.b.y,tri.c.y})||v-r>std::max({tri.a.y,tri.b.y,tri.c.y}))continue;
                Slice poly={tri.a,tri.b,tri.c},temp;
                const int lower=clip(poly,3,temp,z0,true);
                const int n=clip(temp,lower,poly,z1,false);
                const double d2=sliceDist2(u,v,poly,n);
                if(d2<r2&&d2<sliceDist2(fu,fv,poly,n)+1e-6){
                    if(normal){
                        double nearest=1e12;
                        for(int k=0;k<n;++k){
                            const auto& a=poly[k];const auto& b=poly[(k+1)%n];
                            const double ex=b.x-a.x,ey=b.y-a.y,len2=ex*ex+ey*ey;
                            const double t=len2>1e-12?std::min(1.,std::max(0.,((fu-a.x)*ex+(fv-a.y)*ey)/len2)):0.;
                            const double dx=fu-a.x-t*ex,dy=fv-a.y-t*ey;
                            const double d=dx*dx+dy*dy;
                            if(d>=nearest || d<1e-12)continue;
                            nearest=d;
                            *normal={h.c*dx-h.s*dy,h.s*dx+h.c*dy};
                        }
                    }
                    return true;
                }
            }
            for(UINT di=0;di<h.doorCount;++di){
                const auto& d=m.doors[di];
                if(d.zMax<z0||d.zMin>z1)continue;
                const float s=SmoothDoor(mDoorStates[h.firstDoor+di].open);
                double ax=d.ax,ay=d.ay,bx=d.bx,by=d.by;
                if((d.flags&1u)!=0u){
                    ax+=double(d.slide.x)*s;ay+=double(d.slide.y)*s;
                    bx+=double(d.slide.x)*s;by+=double(d.slide.y)*s;
                } else {
                    // Follow the rendered leaf about its hinge throughout the swing.
                    const float angle=mDoorStates[h.firstDoor+di].Swing(d)*s;
                    const double cs=cos(angle),sn=sin(angle);
                    auto turn=[&](double& a,double& b){
                        const double dx=a-d.pivot.x,dy=b-d.pivot.y;
                        a=d.pivot.x+cs*dx-sn*dy;b=d.pivot.y+sn*dx+cs*dy;
                    };
                    turn(ax,ay);turn(bx,by);
                }
                const double d2=segDist2(u,v,ax,ay,bx,by);
                if(d2<r2&&d2<segDist2(fu,fv,ax,ay,bx,by)+1e-6)return true;
            }
        }
        return false;
    };
    const double dx=x-fromX,dy=y-fromY;const int steps=std::min(256,std::max(1,int(ceil(std::hypot(dx,dy)/.12))));
    double px=fromX,py=fromY;bool hit=false;
    for(int k=0;k<steps;++k){const double nx=px+dx/steps,ny=py+dy/steps;
        ContactNormal normal;
        if(!blocked(px,py,nx,ny,&normal)){px=nx;py=ny;continue;}
        hit=true;
        const double len2=normal.x*normal.x+normal.y*normal.y;
        if(len2>1e-12){
            const double amount=((nx-px)*normal.x+(ny-py)*normal.y)/len2;
            if(amount<0){
                const double sx=nx-amount*normal.x,sy=ny-amount*normal.y;
                if(!blocked(px,py,sx,sy)){px=sx;py=sy;continue;}
            }
        }
        if(!blocked(px,py,nx,py))px=nx;
        if(!blocked(px,py,px,ny))py=ny;
    }
    x=px;y=py;return hit;
}

void City::AdvanceDoors(float dt){
    if(!mReady||mDoorStates.empty())return;
    const float step=std::min(std::max(dt,0.0f),0.1f)*1.25f;
    for(auto& st:mDoorStates){
        const float target=st.targetOpen?1.0f:0.0f;
        if(st.open<target)st.open=std::min(target,st.open+step);
        else if(st.open>target)st.open=std::max(target,st.open-step);
    }
}

City::DoorQuery City::FindDoor(const XMFLOAT3& camera,const XMFLOAT3& forward) const {
    DoorQuery best={};
    if(!mReady||mDoorStates.empty())return best;
    const float fLen=std::hypot(forward.x,forward.y);
    float bestScore=1e9f;
    for(const auto& p:mPlacements){
        if(p.replaced || !p.doorCount)continue;
        const auto& m=mModels[p.model];
        const auto& q=p.instance.originYaw;
        const float reach=Size(m.lo,m.hi)+5.0f;
        if(std::hypot(q.x-camera.x,q.y-camera.y)>reach)continue;
        const float c=cosf(q.w),sn=sinf(q.w);
        for(UINT di=0;di<p.doorCount;++di){
            const auto& d=m.doors[di];
            // Test the whole opening from either side. At arm's length
            // the pull can be well outside a narrow cone to the midpoint.
            const float wz=q.z+d.zMin+1.15f;
            if(std::abs(wz-camera.z)>1.45f)continue;
            const float ax=q.x+c*d.ax-sn*d.ay,ay=q.y+sn*d.ax+c*d.ay;
            const float dx=c*(d.bx-d.ax)-sn*(d.by-d.ay);
            const float dy=sn*(d.bx-d.ax)+c*(d.by-d.ay);
            const float along=((camera.x-ax)*dx+(camera.y-ay)*dy)/std::max(.0001f,dx*dx+dy*dy);
            const float t=std::min(1.f,std::max(0.f,along));
            const float wx=ax+t*dx,wy=ay+t*dy;
            const float dist=std::hypot(wx-camera.x,wy-camera.y);
            if(dist>d.interactRadius)continue;
            auto facing=[&](float x,float y){
                const float len=fLen*std::hypot(x,y);
                return len>.0001f?(x*forward.x+y*forward.y)/len:1.f;
            };
            const float dot=std::max(facing(wx-camera.x,wy-camera.y),
                                     facing(ax+.5f*dx-camera.x,ay+.5f*dy-camera.y));
            if(dist>1.35f&&dot<.30f)continue;
            const float score=dist-.65f*std::max(0.f,dot);
            if(score<bestScore){
                bestScore=score;
                const UINT idx=p.firstDoor+di;
                const bool reverse=d.doubleAction && dy*(camera.x-ax)>dx*(camera.y-ay);
                best={true,mDoorStates[idx].targetOpen,(d.flags&5u)!=0u,idx,{wx,wy,wz},reverse};
            }
        }
    }
    return best;
}

bool City::ToggleDoor(UINT stateIndex,bool reverse){
    if(stateIndex>=mDoorStates.size())return false;
    auto& st=mDoorStates[stateIndex];
    // Turning around or interrupting a swing must never flip a moving leaf.
    if(!st.targetOpen && st.open==0)st.reverse=reverse;
    st.targetOpen=!st.targetOpen;
    return st.targetOpen;
}

void City::SetDoorOpen(UINT stateIndex,bool open,bool instant){
    if(stateIndex>=mDoorStates.size())return;
    mDoorStates[stateIndex].targetOpen=open;
    if(instant)mDoorStates[stateIndex].open=open?1.0f:0.0f;
}

void City::SetAllDoorsOpen(bool open,bool instant){
    for(auto& st:mDoorStates){st.targetOpen=open;if(instant)st.open=open?1.0f:0.0f;}
}

void City::SaveStats(const std::wstring& path) const {
    if(!mReady)return;std::ofstream file(path+L".city.json");
    UINT submitted=0;UINT64 triangles=0;
    auto count=[&](const std::vector<Batch>& batches){
        for(const auto& b:batches){
            const auto indices=mModels[b.model].levels[b.level].count;
            if(indices){++submitted;triangles+=UINT64(b.count)*indices/3;}
        }
    };
    if(!mFarReused)count(mShadowBatches);
    if(!mNearReused)count(mNearShadowBatches);
    file<<"{\"functional_only\":true,\"placements\":"<<mPlacements.size()<<",\"visible_representations\":"<<mVisibleCount
        <<",\"draw_calls\":"<<mBatches.size()<<",\"triangles_one_pass\":"<<mTriangles<<",\"geometry_bytes\":"<<mBytes
        <<",\"shadow_draw_calls\":"<<mShadowBatches.size()<<",\"shadow_triangles\":"<<mShadowTriangles
        <<",\"far_reused\":"<<(mFarReused?"true":"false")<<",\"near_reused\":"<<(mNearReused?"true":"false")
        <<",\"shadow_submitted_draws\":"<<submitted<<",\"shadow_submitted_triangles\":"<<triangles
        <<",\"shadow_index_bytes\":"<<mShadowIndexBytes<<",\"hiz_packets\":"<<mCullCount
        <<",\"hiz_runs\":"<<mCullRuns.size()<<",\"hiz_upload_bytes\":"<<mCullCount*sizeof(CullPacket)<<"}\n";
}

bool City::Raycast(const XMFLOAT3& origin, const XMFLOAT3& rawDir, float maxDist, RayHit& out) const {
    out = {};
    if (!mReady || maxDist <= 1e-4f) return false;
    const double dLen = std::sqrt(double(rawDir.x)*rawDir.x + double(rawDir.y)*rawDir.y + double(rawDir.z)*rawDir.z);
    if (dLen < 1e-7) return false;
    const double dx = rawDir.x / dLen, dy = rawDir.y / dLen, dz = rawDir.z / dLen;
    const double ox = origin.x, oy = origin.y, oz = origin.z;

    auto slab = [](double rox, double roy, double roz, double rdx, double rdy, double rdz,
                   double lx, double ly, double lz, double hx, double hy, double hz,
                   double tLimit, double& t0, double& t1) {
        t0 = 0.0; t1 = tLimit;
        auto axis = [&](double o, double d, double lo, double hi) {
            if (std::abs(d) < 1e-12) return o >= lo && o <= hi;
            const double inv = 1.0 / d;
            double a = (lo - o) * inv, b = (hi - o) * inv;
            if (a > b) std::swap(a, b);
            t0 = std::max(t0, a);
            t1 = std::min(t1, b);
            return t0 <= t1;
        };
        return axis(rox, rdx, lx, hx) && axis(roy, rdy, ly, hy) && axis(roz, rdz, lz, hz);
    };

    auto rayTri = [](double rox, double roy, double roz, double rdx, double rdy, double rdz,
                     const XMFLOAT3& a, const XMFLOAT3& b, const XMFLOAT3& c,
                     double bestT, double& hitT, XMFLOAT3& hitN) {
        const double e1x = b.x - a.x, e1y = b.y - a.y, e1z = b.z - a.z;
        const double e2x = c.x - a.x, e2y = c.y - a.y, e2z = c.z - a.z;
        const double px = rdy * e2z - rdz * e2y;
        const double py = rdz * e2x - rdx * e2z;
        const double pz = rdx * e2y - rdy * e2x;
        const double det = e1x * px + e1y * py + e1z * pz;
        if (std::abs(det) < 1e-10) return false;
        const double invDet = 1.0 / det;
        const double tx = rox - a.x, ty = roy - a.y, tz = roz - a.z;
        const double u = (tx * px + ty * py + tz * pz) * invDet;
        if (u < -1e-5 || u > 1.00001) return false;
        const double qx = ty * e1z - tz * e1y;
        const double qy = tz * e1x - tx * e1z;
        const double qz = tx * e1y - ty * e1x;
        const double v = (rdx * qx + rdy * qy + rdz * qz) * invDet;
        if (v < -1e-5 || u + v > 1.00001) return false;
        const double t = (e2x * qx + e2y * qy + e2z * qz) * invDet;
        if (t <= 1e-4 || t >= bestT) return false;
        double nx = e1y * e2z - e1z * e2y;
        double ny = e1z * e2x - e1x * e2z;
        double nz = e1x * e2y - e1y * e2x;
        const double nl = std::sqrt(nx * nx + ny * ny + nz * nz);
        if (nl < 1e-10) return false;
        nx /= nl; ny /= nl; nz /= nl;
        if (nx * rdx + ny * rdy + nz * rdz > 0.0) { nx = -nx; ny = -ny; nz = -nz; }
        hitT = t;
        hitN = { float(nx), float(ny), float(nz) };
        return true;
    };

    double b0 = 0, b1 = 0;
    if (mRovers.empty() && !slab(ox, oy, oz, dx, dy, dz,
              mBoundsLo.x - 48.0, mBoundsLo.y - 48.0, mBoundsLo.z - 48.0,
              mBoundsHi.x + 48.0, mBoundsHi.y + 48.0, mBoundsHi.z + 48.0,
              double(maxDist), b0, b1))
        return false;

    double bestT = double(maxDist);
    XMFLOAT3 bestN = { 0, 0, 1 };
    EmImpactMaterial bestMat = EmImpactMaterial::Stone;
    bool hitAny = false;

    // 1. 2D Amanatides-Woo DDA across the 256x256 land grid for streets, curbs/rails, and furniture solids.
    if (mLandGrid.z > 0.0f) {
        const double cell = mLandGrid.z;
        const double gLoX = mLandGrid.x, gLoY = mLandGrid.y;
        const double gHiX = gLoX + MaskSide * cell, gHiY = gLoY + MaskSide * cell;
        double g0 = 0, g1 = 0;
        if (slab(ox, oy, oz, dx, dy, dz, gLoX, gLoY, mBoundsLo.z - 64.0, gHiX, gHiY, mBoundsHi.z + 64.0, bestT, g0, g1)) {
            const double sx = ox + dx * g0, sy = oy + dy * g0;
            int ix = std::max(0, std::min(int(MaskSide) - 1, int(std::floor((sx - gLoX) / cell))));
            int iy = std::max(0, std::min(int(MaskSide) - 1, int(std::floor((sy - gLoY) / cell))));
            const int stepX = dx > 0 ? 1 : dx < 0 ? -1 : 0;
            const int stepY = dy > 0 ? 1 : dy < 0 ? -1 : 0;
            const double tDeltaX = std::abs(dx) > 1e-12 ? cell / std::abs(dx) : 1e30;
            const double tDeltaY = std::abs(dy) > 1e-12 ? cell / std::abs(dy) : 1e30;
            double tMaxX = std::abs(dx) > 1e-12
                ? g0 + ((gLoX + (ix + (stepX > 0 ? 1 : 0)) * cell) - sx) / dx : 1e30;
            double tMaxY = std::abs(dy) > 1e-12
                ? g0 + ((gLoY + (iy + (stepY > 0 ? 1 : 0)) * cell) - sy) / dy : 1e30;

            std::array<UINT, 32> testedSolids{};
            UINT testedCount = 0;

            auto testRoadList = [&](const std::vector<UINT>& list) {
                for (UINT t : list) {
                    const auto& va = mRoadVertices[mRoadIndices[t]];
                    const auto& vb = mRoadVertices[mRoadIndices[t + 1]];
                    const auto& vc = mRoadVertices[mRoadIndices[t + 2]];
                    double ht = 0; XMFLOAT3 hn;
                    if (rayTri(ox, oy, oz, dx, dy, dz,
                               XMFLOAT3(va.p), XMFLOAT3(vb.p), XMFLOAT3(vc.p), bestT, ht, hn)) {
                        bestT = ht; bestN = hn; hitAny = true;
                        const UINT mat = UINT(va.material);
                        bestMat = mat < mImpactMaterials.size() ? mImpactMaterials[mat] : EmImpactMaterial::Stone;
                    }
                }
            };

            auto testSolid = [&](UINT sIdx) {
                for (UINT k = 0; k < testedCount; ++k) if (testedSolids[k] == sIdx) return;
                if (testedCount < testedSolids.size()) testedSolids[testedCount++] = sIdx;
                const auto& item = mSolids[sIdx];
                const auto& m = mModels[item.model];
                const auto& shape = mContactShapes[item.model];
                if (!shape.width || !shape.height) return;
                const double invS = 1.0 / std::max(double(item.scale), 1e-4);
                const double rx0 = ((ox - item.x) * item.c + (oy - item.y) * item.s) * invS;
                const double ry0 = ((oy - item.y) * item.c - (ox - item.x) * item.s) * invS;
                const double rz0 = (oz - item.z) * invS;
                const double rdx = (dx * item.c + dy * item.s) * invS;
                const double rdy = (dy * item.c - dx * item.s) * invS;
                const double rdz = dz * invS;
                double s0 = 0, s1 = 0;
                if (!slab(rx0, ry0, rz0, rdx, rdy, rdz,
                          m.lo.x, m.lo.y, m.lo.z, m.hi.x, m.hi.y, m.hi.z, bestT, s0, s1))
                    return;
                const double step = std::max(0.03, double(ContactShape::Cell) * 0.55 * item.scale);
                const int steps = std::min(160, std::max(1, int(std::ceil((s1 - s0) / step))));
                const double dt = (s1 - s0) / steps;
                const double cSize = ContactShape::Cell;
                for (int k = 0; k <= steps; ++k) {
                    const double t = s0 + k * dt;
                    if (t >= bestT) break;
                    const double lx = rx0 + rdx * t, ly = ry0 + rdy * t, lz = rz0 + rdz * t;
                    const int u = int((lx - m.lo.x) / cSize), v = int((ly - m.lo.y) / cSize);
                    if (u < 0 || u >= shape.width || v < 0 || v >= shape.height) continue;
                    const auto& span = shape.spans[v * shape.width + u];
                    if (span.y < span.x || lz < span.x - 0.03 || lz > span.y + 0.03) continue;
                    XMFLOAT3 ln = { float(-rdx), float(-rdy), float(-rdz) };
                    if (std::abs(lz - span.y) < 0.06 && rdz < 0) ln = { 0, 0, 1 };
                    else if (std::abs(lz - span.x) < 0.06 && rdz > 0) ln = { 0, 0, -1 };
                    else {
                        const float lLen = std::sqrt(ln.x*ln.x + ln.y*ln.y + ln.z*ln.z);
                        if (lLen > 1e-5f) { ln.x /= lLen; ln.y /= lLen; ln.z /= lLen; }
                    }
                    bestT = t;
                    bestN = { float(item.c * ln.x - item.s * ln.y), float(item.s * ln.x + item.c * ln.y), ln.z };
                    bestMat = (m.name.find("metal") != std::string::npos || m.name.find("lamp") != std::string::npos)
                              ? EmImpactMaterial::Metal
                              : (m.name.find("bench") != std::string::npos || m.name.find("chair") != std::string::npos ||
                                 m.name.find("table") != std::string::npos || m.name.find("wood") != std::string::npos ||
                                 m.name.find("sofa") != std::string::npos)
                              ? EmImpactMaterial::Wood : EmImpactMaterial::Stone;
                    hitAny = true;
                    break;
                }
            };

            double curT = g0;
            for (int iter = 0; iter < int(MaskSide) * 2 && curT < bestT && curT <= g1 + 1e-4; ++iter) {
                if (ix < 0 || iy < 0 || ix >= int(MaskSide) || iy >= int(MaskSide)) break;
                const size_t cIdx = size_t(iy) * MaskSide + size_t(ix);
                if (cIdx < mRoadCells.size()) testRoadList(mRoadCells[cIdx]);
                if (cIdx < mRoadWallCells.size()) testRoadList(mRoadWallCells[cIdx]);
                if (cIdx < mSolidCells.size()) {
                    for (UINT sIdx : mSolidCells[cIdx]) testSolid(sIdx);
                }
                if (tMaxX < tMaxY) { curT = tMaxX; tMaxX += tDeltaX; ix += stepX; }
                else { curT = tMaxY; tMaxY += tDeltaY; iy += stepY; }
            }
        }
    }

    // 2. Building walkTris, wallTris, live animated doors, and unproxied exterior hulls.
    auto modelWallMaterial = [](const std::string& name) {
        if (name.find("metal") != std::string::npos || name.find("shuttle") != std::string::npos ||
            name.find("pad") != std::string::npos || name.find("station") != std::string::npos ||
            name.find("rail") != std::string::npos || name.find("tower") != std::string::npos ||
            name.find("frame") != std::string::npos || name.find("dock") != std::string::npos)
            return EmImpactMaterial::Metal;
        return EmImpactMaterial::Stone;
    };

    for (const auto& p : mPlacements) {
        const auto& m = mModels[p.model];
        if (p.replaced || Ground(m.name)) continue;
        const auto& q = p.instance.originYaw;
        const double maxR = std::hypot(std::max(std::abs(double(m.lo.x)), std::abs(double(m.hi.x))),
                                       std::max(std::abs(double(m.lo.y)), std::abs(double(m.hi.y)))) + 0.5;
        const double midZ = double(q.z) + 0.5 * (double(m.lo.z) + double(m.hi.z));
        const double halfZ = 0.5 * (double(m.hi.z) - double(m.lo.z)) + 0.5;
        const double relX = q.x - ox, relY = q.y - oy, relZ = midZ - oz;
        const double proj = relX * dx + relY * dy + relZ * dz;
        const double boundR = std::hypot(maxR, halfZ);
        if (proj < -boundR || proj - boundR >= bestT) continue;
        const double perp2 = relX*relX + relY*relY + relZ*relZ - proj*proj;
        if (perp2 > boundR * boundR) continue;

        const double c = std::cos(double(q.w)), s = std::sin(double(q.w));
        const double rox = c * (ox - q.x) + s * (oy - q.y);
        const double roy = -s * (ox - q.x) + c * (oy - q.y);
        const double roz = oz - q.z;
        const double rdx = c * dx + s * dy;
        const double rdy = -s * dx + c * dy;
        const double rdz = dz;

        double tEnter = 0, tExit = 0;
        if (!slab(rox, roy, roz, rdx, rdy, rdz,
                  m.lo.x - 0.15, m.lo.y - 0.15, m.lo.z - 0.15,
                  m.hi.x + 0.15, m.hi.y + 0.15, m.hi.z + 0.15, bestT, tEnter, tExit))
            continue;

        const EmImpactMaterial defaultWallMat = modelWallMaterial(m.name);

        auto resolveFloorMat = [&](double hx, double hy, double hz) -> EmImpactMaterial {
            if (p.model >= mFloorFinishes.size()) return defaultWallMat;
            const auto& grid = mFloorFinishes[p.model];
            if (grid.faces.empty()) return defaultWallMat;
            const int col = FinishGrid::Cell(hx, m.lo.x, m.hi.x), row = FinishGrid::Cell(hy, m.lo.y, m.hi.y);
            double bestDz = 0.25;
            EmImpactMaterial mat = defaultWallMat;
            for (UINT fIdx : grid.cells[row * FinishGrid::Side + col]) {
                const auto& f = grid.faces[fIdx];
                const double cz = (f.face.a.z + f.face.b.z + f.face.c.z) / 3.0;
                const double dzAbs = std::abs(cz - hz);
                if (dzAbs < bestDz && f.material < mImpactMaterials.size()) {
                    bestDz = dzAbs;
                    mat = mImpactMaterials[f.material];
                }
            }
            return mat;
        };

        auto testMesh = [&](const std::vector<Tri>& tris, const std::vector<UINT>* indices, bool isWalk) {
            const size_t count = indices ? indices->size() : tris.size();
            for (size_t i = 0; i < count; ++i) {
                const auto& tri = tris[indices ? (*indices)[i] : i];
                double ht = 0; XMFLOAT3 ln;
                if (rayTri(rox, roy, roz, rdx, rdy, rdz, tri.a, tri.b, tri.c, bestT, ht, ln)) {
                    bestT = ht;
                    bestN = { float(c * ln.x - s * ln.y), float(s * ln.x + c * ln.y), ln.z };
                    bestMat = isWalk ? resolveFloorMat(rox + rdx * ht, roy + rdy * ht, roz + rdz * ht) : defaultWallMat;
                    hitAny = true;
                }
            }
        };

        if (!m.walkTris.empty() || !m.wallTris.empty()) {
            if (!m.contacts.empty()) {
                const double x0 = rox + rdx * tEnter, y0 = roy + rdy * tEnter;
                const double x1 = rox + rdx * tExit,  y1 = roy + rdy * tExit;
                const int cx0 = std::min(FinishGrid::Cell(x0, m.lo.x, m.hi.x), FinishGrid::Cell(x1, m.lo.x, m.hi.x));
                const int cx1 = std::max(FinishGrid::Cell(x0, m.lo.x, m.hi.x), FinishGrid::Cell(x1, m.lo.x, m.hi.x));
                const int cy0 = std::min(FinishGrid::Cell(y0, m.lo.y, m.hi.y), FinishGrid::Cell(y1, m.lo.y, m.hi.y));
                const int cy1 = std::max(FinishGrid::Cell(y0, m.lo.y, m.hi.y), FinishGrid::Cell(y1, m.lo.y, m.hi.y));
                for (int gy = cy0; gy <= cy1; ++gy) {
                    for (int gx = cx0; gx <= cx1; ++gx) {
                        const auto& cell = m.contacts[gy * FinishGrid::Side + gx];
                        if (!cell.walk.empty()) testMesh(m.walkTris, &cell.walk, true);
                        if (!cell.wall.empty()) testMesh(m.wallTris, &cell.wall, false);
                    }
                }
            } else {
                if (!m.walkTris.empty()) testMesh(m.walkTris, nullptr, true);
                if (!m.wallTris.empty()) testMesh(m.wallTris, nullptr, false);
            }
        } else if (!m.FurnitureSize()) {
            // Unproxied exterior building shell: intersect its OBB so shots never pass through.
            double ob0 = 0, ob1 = 0;
            if (slab(rox, roy, roz, rdx, rdy, rdz, m.lo.x, m.lo.y, m.lo.z, m.hi.x, m.hi.y, m.hi.z, bestT, ob0, ob1)
                && ob0 > 1e-4 && ob0 < bestT) {
                const double hx = rox + rdx * ob0, hy = roy + rdy * ob0, hz = roz + rdz * ob0;
                const double ex = std::min(std::abs(hx - m.lo.x), std::abs(hx - m.hi.x));
                const double ey = std::min(std::abs(hy - m.lo.y), std::abs(hy - m.hi.y));
                const double ez = std::min(std::abs(hz - m.lo.z), std::abs(hz - m.hi.z));
                XMFLOAT3 ln = { 0, 0, 1 };
                if (ex <= ey && ex <= ez) ln = { hx < 0.5f*(m.lo.x + m.hi.x) ? -1.f : 1.f, 0, 0 };
                else if (ey <= ez)        ln = { 0, hy < 0.5f*(m.lo.y + m.hi.y) ? -1.f : 1.f, 0 };
                else                      ln = { 0, 0, hz < 0.5f*(m.lo.z + m.hi.z) ? -1.f : 1.f };
                bestT = ob0;
                bestN = { float(c * ln.x - s * ln.y), float(s * ln.x + c * ln.y), ln.z };
                bestMat = defaultWallMat;
                hitAny = true;
            }
        }

        // Live animated doors (hinged & sliding leaves match City::ResolveMovement).
        for (UINT di = 0; di < p.doorCount; ++di) {
            const auto& d = m.doors[di];
            const float u = SmoothDoor(mDoorStates[p.firstDoor + di].open);
            double ax = d.ax, ay = d.ay, bx = d.bx, by = d.by;
            const bool sliding = (d.flags & 1u) != 0u;
            if (sliding) {
                ax += double(d.slide.x) * u; ay += double(d.slide.y) * u;
                bx += double(d.slide.x) * u; by += double(d.slide.y) * u;
            } else {
                const double angle = mDoorStates[p.firstDoor + di].Swing(d) * u;
                const double cs = std::cos(angle), sn = std::sin(angle);
                auto turn = [&](double& px, double& py) {
                    const double lx = px - d.pivot.x, ly = py - d.pivot.y;
                    px = d.pivot.x + cs * lx - sn * ly;
                    py = d.pivot.y + sn * lx + cs * ly;
                };
                turn(ax, ay); turn(bx, by);
            }
            const XMFLOAT3 p00 = { float(ax), float(ay), d.zMin };
            const XMFLOAT3 p10 = { float(bx), float(by), d.zMin };
            const XMFLOAT3 p11 = { float(bx), float(by), d.zMax };
            const XMFLOAT3 p01 = { float(ax), float(ay), d.zMax };
            double ht = 0; XMFLOAT3 ln;
            if (rayTri(rox, roy, roz, rdx, rdy, rdz, p00, p10, p11, bestT, ht, ln) ||
                rayTri(rox, roy, roz, rdx, rdy, rdz, p00, p11, p01, bestT, ht, ln)) {
                bestT = ht;
                bestN = { float(c * ln.x - s * ln.y), float(s * ln.x + c * ln.y), ln.z };
                bestMat = sliding ? EmImpactMaterial::Glass : EmImpactMaterial::Wood;
                hitAny = true;
            }
        }
    }

    if (!hitAny) return false;
    out.hit = true;
    out.distance = float(bestT);
    out.point = { float(ox + dx * bestT), float(oy + dy * bestT), float(oz + dz * bestT) };
    out.normal = bestN;
    out.material = bestMat;
    return true;
}
