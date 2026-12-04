#include "../../MyPlanetEngine/ForestTiles.h"
#include <cassert>
#include <fstream>
#include <iostream>
#include <iterator>
#include <set>
#include <stdexcept>
#include <string>
#include <utility>

namespace {
constexpr double radius=6378000.0;
const Vec3d initial{1,0,0};
using Pages=std::set<std::pair<int,int>>;

Pages fill(ForestTiles::Cache& cache,Vec3d direction) {
    Pages writes;
    for (unsigned frame=0;frame<=64;++frame) {
        const auto plan=cache.Update(direction,radius,true);
        assert(plan.clock[2]<=FOREST_PAGE_BUDGET);
        if (!plan.clock[2]) return writes;
        for (unsigned i=0;i<plan.clock[2];++i)
            assert(writes.emplace(plan.pages[i][0],plan.pages[i][1]).second);
    }
    assert(false);
    return writes;
}

// Two fully resident foresttiles captures at the same location and different eye heights or suns.
void compareCaptures(const char* firstPath,const char* secondPath) {
    std::ifstream a(firstPath,std::ios::binary), b(secondPath,std::ios::binary);
    ForestTiles::Frame fa{},fb{};
    if (!a.read(reinterpret_cast<char*>(&fa),sizeof(fa)) || !b.read(reinterpret_cast<char*>(&fb),sizeof(fb))
        || !std::equal(std::begin(fa.chart),std::end(fa.chart),std::begin(fb.chart))
        || !fa.chart[1] || fa.clock[2] || fb.clock[2])
        throw std::runtime_error("Expected two complete captures of the same chart.");
    struct Column { std::uint32_t elevation,optical,key,stamp; };
    unsigned wooded=0;
    for (unsigned i=0;i<FOREST_GRID_SIDE*FOREST_GRID_SIDE;++i) {
        Column ca{},cb{};
        if (!a.read(reinterpret_cast<char*>(&ca),sizeof(ca)) || !b.read(reinterpret_cast<char*>(&cb),sizeof(cb))
            || !ca.key || ca.key!=cb.key || ca.stamp<fa.clock[1] || cb.stamp<fb.clock[1]
            || ca.elevation!=cb.elevation || ca.optical!=cb.optical)
            throw std::runtime_error("Forest ground or crown layers differ at column "+std::to_string(i));
        if (ca.optical) ++wooded;
    }
    if (!wooded) throw std::runtime_error("The paired forest witness has no occupied columns.");
    std::cout<<wooded<<" occupied columns, all ground and layer values identical\n";
}
}

int main(int argc,char** argv) {
    ForestTiles::Cache cache;
    const auto first=fill(cache,initial);
    assert(first.size()==256 && first.count({-8,-8}) && first.count({7,7}));
    assert(cache.Update(initial,radius,false).chart[1]==0);
    assert(fill(cache,initial).empty());
    const auto east=Normalize({radius,200.0,0.0});
    const auto strip=fill(cache,east);
    assert(strip.size()==16);
    for (auto page:strip) assert(page.first==8);
    assert(fill(cache,initial).size()==16);
    const auto west=Normalize({radius,-10.0,0.0});
    assert(fill(cache,west).size()==16);

    // Same physical slot after a teleport, including negative page indices and opposite cube faces.
    const ForestTiles::Page a{-9,-17},b{7,-1};
    assert(ForestTiles::PageSlot(a)==ForestTiles::PageSlot(b));
    assert(ForestTiles::PageKey(a,0,-1)!=ForestTiles::PageKey(b,0,-1));
    std::set<unsigned> faces;
    for (int axis=0;axis<3;++axis) for (int sign:{-1,1})
        faces.insert(ForestTiles::PageKey(a,axis,sign));
    assert(faces.size()==6 && !faces.count(0));
    assert(fill(cache,{-1,0,0}).size()==256);
    cache.Reset();
    const auto fresh=cache.Update({-1,0,0},radius,true);
    assert(fresh.clock[0]==fresh.clock[1] && fresh.clock[2]==FOREST_PAGE_BUDGET);
    assert(fresh.pages[0][0]==0 && fresh.pages[0][1]==0);
    const auto seam=cache.Update(Normalize({1.0,0.99999,0.0}),radius,true);
    const auto across=cache.Update(Normalize({0.99999,1.0,0.0}),radius,true);
    assert(seam.chart[0]==across.chart[0] && seam.chart[1]==across.chart[1]);
    if (argc==3) {
        try { compareCaptures(argv[1],argv[2]); }
        catch (const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
    }
    std::cout<<"Forest tile cache checks passed\n";
}
