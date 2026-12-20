// Bake the approved transport once at startup, before the flight uploader
// releases its CPU arrays. Both settlement banks instance the same gear-down,
// empty, closed ship. No new source asset, flight controller or texture set.
#pragma once
#include "Ship.h"
#include <algorithm>
#include <cmath>
#include <cstring>
#include <stdexcept>
#include <unordered_map>

struct ParkedV9 {
    struct Vertex {
        DirectX::XMFLOAT3 position, normal;
        DirectX::XMFLOAT2 uv;
        unsigned material;
    };
    struct Level { std::vector<unsigned> opaque, glass; };
    std::vector<Vertex> vertices;
    std::vector<DirectX::XMFLOAT4> finishes;
    std::vector<Level> levels;

    void Load(const std::wstring& path) {
        Ship transport;
        transport.mProfile=ShuttleShip;
        if(transport.Load(path) && transport.HasTransportRig())Bake(transport);
    }

    void Bake(const Ship& source) {
        using namespace DirectX;
        TransportEquipment parked;
        parked.phase=TransportEquipment::Phase::Parked;
        parked.position[TransportEquipment::Gear]=1;
        Ship::TransportPoses pose;
        source.TransportMatrices(parked,pose);
        struct Packed { XMFLOAT3 point,normal; XMFLOAT4 tangent; XMFLOAT2 uv,uv2; float slot; };
        static_assert(sizeof(Packed)==60,"VSX4 vertex layout");
        const auto count=source.mVertexBytes.size()/sizeof(Packed);
        std::vector<unsigned> map(count,UINT_MAX);
        vertices.reserve(count);
        levels.resize(5);
        for(const auto& batch:source.mDraws){
            const auto m=batch.material;
            if(m>=source.mModes.size() || size_t(batch.first)+batch.count>source.mIndices.size() || batch.count%3)
                throw std::runtime_error("Invalid V9 batch.");
            if(!source.VisibleInView(batch,true))continue;
            const auto mode=source.mModes[m];
            const bool glass=mode==1 || mode==2;
            auto& out=glass?levels.front().glass:levels.front().opaque;
            float attrs[11];
            std::memcpy(attrs,source.mMaterialBytes.data()+96*size_t(m),sizeof(attrs));
            const float light=std::max({attrs[4],attrs[5],attrs[6]});
            auto channel=[&](unsigned c){return light>0 ? attrs[4+c]/light:attrs[c];};
            const unsigned material=unsigned(finishes.size()/3);
            finishes.emplace_back(channel(0),channel(1),channel(2),attrs[3]);
            finishes.emplace_back(attrs[8],attrs[7],std::min(light,2.f),glass?41.f:40.f);
            finishes.emplace_back(0.f,0.f,0.f,0.f);
            for(unsigned k=0;k<batch.count;++k){
                const unsigned raw=source.mIndices[batch.first+k];
                if(raw>=count)throw std::runtime_error("Invalid V9 index.");
                if(map[raw]==UINT_MAX || vertices[map[raw]].material!=material){
                    Packed p;
                    std::memcpy(&p,source.mVertexBytes.data()+raw*sizeof(Packed),sizeof(p));
                    if(!(p.slot>=0 && p.slot<pose.size()))throw std::runtime_error("Invalid V9 pose.");
                    const auto& transform=pose[unsigned(p.slot)];
                    XMFLOAT3 a,n;
                    XMStoreFloat3(&a,XMVector3TransformCoord(XMLoadFloat3(&p.point),transform));
                    XMStoreFloat3(&n,XMVector3TransformNormal(XMLoadFloat3(&p.normal),transform));
                    map[raw]=unsigned(vertices.size());
                    vertices.push_back({{-a.y,a.x,a.z+float(TransportEquipment::PadDepth)},
                                        {-n.y,n.x,n.z},p.uv,material});
                }
                out.push_back(map[raw]);
            }
        }
        // Collapse subpixel features in model space. Share the near vertex
        // buffer while preserving material boundaries and separate glazing.
        const float cells[]={.032f,.082f,.186f,.39f};
        for(size_t level=1;level<levels.size();++level){
            const float inv=1.f/cells[level-1];
            auto cell=[&](float a){return uint64_t(int(std::floor(a*inv+.5f))&65535);};
            std::unordered_map<uint64_t,unsigned> representative;
            representative.reserve(vertices.size()/level);
            map.resize(vertices.size());
            for(unsigned i=0;i<vertices.size();++i){
                const auto& v=vertices[i];
                const auto& p=v.position;
                const auto key=(uint64_t(v.material)<<48)|(cell(p.x)<<32)|(cell(p.y)<<16)|cell(p.z);
                map[i]=representative.emplace(key,i).first->second;
            }
            auto reduce=[&](const std::vector<unsigned>& in,std::vector<unsigned>& out){
                for(size_t k=0;k<in.size();k+=3){
                    const auto a=map[in[k]],b=map[in[k+1]],c=map[in[k+2]];
                    if(a!=b && a!=c && b!=c){out.push_back(a);out.push_back(b);out.push_back(c);}
                }
            };
            reduce(levels.front().opaque,levels[level].opaque);
            reduce(levels.front().glass,levels[level].glass);
        }
    }
};
