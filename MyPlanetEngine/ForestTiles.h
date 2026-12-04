// Planet-fixed optical columns. Each page contains 8 x 8 samples on the placement chart.
#ifndef FOREST_TILES_H
#define FOREST_TILES_H
#define FOREST_CELL_METRES 24
#define FOREST_PAGE_CELLS 8
#define FOREST_PAGE_SIDE 16
#define FOREST_PAGE_BUDGET 4
#define FOREST_GRID_SIDE (FOREST_PAGE_SIDE * FOREST_PAGE_CELLS)

#ifdef __cplusplus
#include "TerrainFoldGrid.h"
#include <algorithm>
#include <array>
#include <cstdint>
namespace ForestTiles {
struct Frame {
    int chart[4]{}; // dominant axis, sign (zero when inactive), centre page x/y
    std::uint32_t clock[4]{}; // publication frame, first valid frame, update count
    int pages[FOREST_PAGE_BUDGET][2]{};
};
static_assert(sizeof(Frame)==64);

struct Page { int x,y; };
inline unsigned PageKey(Page p, int axis, int sign) {
    // The slot already encodes the low four bits of each coordinate.
    return (unsigned(1+2*axis+(sign<0))<<26) | (((unsigned(p.y)>>4)&8191u)<<13) | ((unsigned(p.x)>>4)&8191u);
}
inline unsigned PageSlot(Page p) {
    return (unsigned(p.y)&(FOREST_PAGE_SIDE-1))*FOREST_PAGE_SIDE + (unsigned(p.x)&(FOREST_PAGE_SIDE-1));
}
class Cache {
public:
    void Reset() { resident.fill(0); face=0; invalidated=true; }
    Frame Update(Vec3d up, double radius, bool active) {
        Frame frame{};
        if (!active) return frame;
        auto chart=TerrainFoldGrid::Chart(up);
        const double axis[3]={up.x,up.y,up.z};
        if (face!=0) {
            const int priorAxis=(face-1)/2, priorSign=((face-1)%2)==0?1:-1;
            if (priorSign*axis[priorAxis]>0.90*std::abs(axis[chart.axis])) chart={priorAxis,priorSign};
        }
        const double pageMetres=FOREST_CELL_METRES*FOREST_PAGE_CELLS;
        const Page centre={int(std::floor(axis[(chart.axis+1)%3]*radius/pageMetres)),
                           int(std::floor(axis[(chart.axis+2)%3]*radius/pageMetres))};
        const int nextFace=1+2*chart.axis+(chart.sign<0);
        ++serial;
        if (invalidated) { firstValid=serial; invalidated=false; }
        if (nextFace!=face || centre.x!=previous.x || centre.y!=previous.y) {
            face=nextFace; previous=centre;
            pendingCount=0; next=0;
            for (int y=0;y<FOREST_PAGE_SIDE;++y) for (int x=0;x<FOREST_PAGE_SIDE;++x) {
                Page page={centre.x+x-FOREST_PAGE_SIDE/2, centre.y+y-FOREST_PAGE_SIDE/2};
                if (resident[PageSlot(page)]!=PageKey(page,chart.axis,chart.sign)) pending[pendingCount++]=page;
            }
            auto distance=[centre](Page p) {
                const int dx=p.x-centre.x, dy=p.y-centre.y;
                return dx*dx+dy*dy;
            };
            std::stable_sort(pending.begin(),pending.begin()+pendingCount,
                             [&](Page a,Page b){return distance(a)<distance(b);});
        }
        frame.chart[0]=chart.axis; frame.chart[1]=chart.sign; frame.chart[2]=centre.x; frame.chart[3]=centre.y;
        frame.clock[0]=serial; frame.clock[1]=firstValid;
        for (unsigned i=0;i<FOREST_PAGE_BUDGET && next<pendingCount;++i) {
            const Page page=pending[next++];
            frame.pages[i][0]=page.x; frame.pages[i][1]=page.y;
            resident[PageSlot(page)]=PageKey(page,chart.axis,chart.sign);
            ++frame.clock[2];
        }
        return frame;
    }
private:
    std::array<unsigned,FOREST_PAGE_SIDE*FOREST_PAGE_SIDE> resident{};
    std::array<Page,FOREST_PAGE_SIDE*FOREST_PAGE_SIDE> pending{};
    unsigned next=0,pendingCount=0;
    std::uint32_t serial=0,firstValid=1;
    Page previous{};
    int face=0;
    bool invalidated=true;
};
}
#else
static const float4 ForestLayerTop=float4(4,12,28,64);
static const float4 ForestLayerWidth=float4(4,8,16,36);
uint ForestPageKey(int2 cell) {
    int2 block = cell >> 7; // divide by the 128-cell toroidal side
    return (uint(1+2*forestChart.x+(forestChart.y<0?1:0))<<26) |
           ((uint(block.y)&8191u)<<13) | (uint(block.x)&8191u);
}
uint ForestCellIndex(int2 cell) {
    uint2 slot = uint2(cell) & (FOREST_GRID_SIDE-1);
    return slot.y*FOREST_GRID_SIDE+slot.x;
}
float2 ForestAxes(float3 p) {
    return forestChart.x==0 ? p.yz : forestChart.x==1 ? p.zx : p.xy;
}
#endif
#endif
