#include "ParkedV9.h"

void City::BuildParkedShuttle(const ParkedV9* fleet,std::vector<Vertex>& vertices,
                              std::vector<UINT>& indices,std::vector<XMFLOAT4>& materials){
    if(mShuttlePlacements.empty() || !fleet || fleet->levels.empty())return;
    auto& m=mModels[mPlacements[mShuttlePlacements.front()].model];
    m.levels.clear();
    const UINT base=UINT(vertices.size()),firstMaterial=UINT(materials.size()/3);
    materials.insert(materials.end(),fleet->finishes.begin(),fleet->finishes.end());
    for(const auto& v:fleet->vertices){
        const auto& p=v.position;
        m.lo={std::min(m.lo.x,p.x),std::min(m.lo.y,p.y),std::min(m.lo.z,p.z)};
        m.hi={std::max(m.hi.x,p.x),std::max(m.hi.y,p.y),std::max(m.hi.z,p.z)};
        vertices.push_back({{p.x,p.y,p.z},{v.normal.x,v.normal.y,v.normal.z},
                            {v.uv.x,v.uv.y},float(firstMaterial+v.material),1,{}});
    }
    for(const auto& l:fleet->levels){
        const UINT first=UINT(indices.size());
        for(const auto index:l.opaque)indices.push_back(base+index);
        const UINT glass=UINT(indices.size());
        for(const auto index:l.glass)indices.push_back(base+index);
        m.levels.push_back({first,UINT(l.opaque.size()),glass,UINT(l.glass.size())});
    }
    mHasGlass|=!fleet->levels.front().glass.empty();
}
