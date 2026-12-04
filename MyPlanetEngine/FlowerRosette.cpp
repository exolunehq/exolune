#include "FlowerRosette.h"
#include "GroundFlower.hlsli"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <limits>
#include <stdexcept>

namespace {
struct Vertex { float position[3],normal[3],uv[2],material; };
struct Projected { float x,y,z; };
struct Hit { float depth,wb,wc; unsigned triangle,texel; };
constexpr unsigned Empty=~0u;
constexpr float Pi=3.14159265358979323846f;
}

// Use the cooker's orthographic cameras, four subpixels and original per-vertex irradiance.
// Rasterizing the retained organs exposes basal leaves that were hidden behind petals in the open atlas.
FlowerRosette BakeFlowerRosette(const unsigned char* vertexData,unsigned vertexCount,const unsigned char* indexData,unsigned indexCount,
                               const unsigned char* atlas,unsigned atlasWidth,unsigned atlasHeight,unsigned materials,
                               const unsigned char* vertexLight,unsigned azimuths,unsigned elevations,unsigned width,unsigned height,float radius) {
    static_assert(sizeof(Vertex)==36,"FOLMESH1 vertex layout");
    if (!azimuths || !elevations || !width || !height || !materials || !atlasWidth || !atlasHeight ||
        atlasWidth%materials || !std::isfinite(radius) || radius<=0.0f)
        throw std::runtime_error("Invalid woodland flower projection.");
    std::vector<Vertex> vertices(vertexCount);
    std::vector<unsigned> indices(indexCount);
    std::memcpy(vertices.data(),vertexData,vertexCount*sizeof(Vertex));
    std::memcpy(indices.data(),indexData,indexCount*sizeof(unsigned));
    for (unsigned id:indices) if (id>=vertexCount) throw std::runtime_error("Invalid woodland flower triangle.");
    std::vector<std::array<float,8>> lighting(vertexLight?vertexCount:0u);
    if (vertexLight) std::memcpy(lighting.data(),vertexLight,vertexCount*8*sizeof(float));
    const size_t count=size_t(azimuths)*elevations*width*height;
    FlowerRosette out; out.surface.resize(count*8);
    if (vertexLight) out.light.resize(count*8);
    const unsigned w=2*width,h=2*height,tile=atlasWidth/materials;
    std::vector<Projected> projected(vertexCount);
    std::vector<Hit> samples(size_t(w)*h);
    std::array<float,256> linear;
    for (unsigned i=0;i<256;++i) {
        const float s=i/255.0f; linear[i]=s<=0.04045f?s/12.92f:std::pow((s+0.055f)/1.055f,2.4f);
    }
    for (unsigned view=0;view<azimuths*elevations;++view) {
        const float az=2*Pi*(view%azimuths)/azimuths,el=0.5f*Pi*(view/azimuths)/std::max(1u,elevations-1);
        const float sa=std::sin(az),ca=std::cos(az),se=std::sin(el),ce=std::cos(el);
        for (unsigned i=0;i<vertexCount;++i) {
            const float* p=vertices[i].position;
            const float y=p[1]-0.5f,t=sa*p[0]+ca*p[2];
            projected[i]={w*(0.5f+(ca*p[0]-sa*p[2])/(2*radius)),h*(0.5f-(y*ce-t*se)/(2*radius)),ce*t+se*y};
        }
        std::fill(samples.begin(),samples.end(),Hit{-std::numeric_limits<float>::max(),0,0,Empty,0});
        for (unsigned j=0;j+2<indexCount;j+=3) {
            const unsigned ia=indices[j],ib=indices[j+1],ic=indices[j+2];
            const Vertex& va=vertices[ia]; const Vertex& vb=vertices[ib]; const Vertex& vc=vertices[ic];
            if (va.uv[0]>=FLOWER_HEAD_U && vb.uv[0]>=FLOWER_HEAD_U && vc.uv[0]>=FLOWER_HEAD_U) continue;
            const auto a=projected[ia],b=projected[ib],c=projected[ic];
            const float det=(b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);
            if (std::abs(det)<1e-10f) continue;
            const int x0=std::max(0,int(std::ceil(std::min({a.x,b.x,c.x})-0.5f))),x1=std::min(int(w)-1,int(std::floor(std::max({a.x,b.x,c.x})-0.5f)));
            const int y0=std::max(0,int(std::ceil(std::min({a.y,b.y,c.y})-0.5f))),y1=std::min(int(h)-1,int(std::floor(std::max({a.y,b.y,c.y})-0.5f)));
            for (int y=y0;y<=y1;++y) for (int x=x0;x<=x1;++x) {
                const float dx=x+0.5f-a.x,dy=y+0.5f-a.y;
                const float wb=(dx*(c.y-a.y)-dy*(c.x-a.x))/det,wc=((b.x-a.x)*dy-(b.y-a.y)*dx)/det,wa=1-wb-wc;
                if (std::min({wa,wb,wc})<0) continue;
                auto& hit=samples[size_t(y)*w+x];
                const float z=wa*a.z+wb*b.z+wc*c.z;
                if (z<=hit.depth) continue;
                const float u=wa*va.uv[0]+wb*vb.uv[0]+wc*vc.uv[0],v=wa*va.uv[1]+wb*vb.uv[1]+wc*vc.uv[1];
                if (GroundFlower::FlowerOrganHidden(u,v)) continue;
                const unsigned tx=unsigned(va.material)*tile+std::min(tile-1,unsigned((u-std::floor(u))*tile));
                const unsigned ty=std::min(atlasHeight-1,unsigned((v-std::floor(v))*atlasHeight));
                const unsigned texel=ty*atlasWidth+tx;
                if (tx>=atlasWidth || atlas[size_t(texel)*4+3]<128u) continue;
                hit={z,wb,wc,j,texel};
            }
        }
        for (unsigned y=0;y<h;++y) for (unsigned x=0;x<w;++x) {
            const auto& hit=samples[size_t(y)*w+x]; if (hit.triangle==Empty) continue;
            const unsigned* triangle=indices.data()+hit.triangle;
            const float weights[3]={1-hit.wb-hit.wc,hit.wb,hit.wc};
            float normal[3]={};
            for (unsigned k=0;k<3;++k) {
                const auto& v=vertices[triangle[k]];
                for (unsigned c=0;c<3;++c) normal[c]+=weights[k]*v.normal[c];
            }
            const unsigned char* colour=atlas+size_t(hit.texel)*4;
            const size_t i=((size_t(view)*height+y/2)*width+x/2)*8;
            float* dst=out.surface.data()+i;
            const float facing=(normal[0]*sa+normal[2]*ca)*ce+normal[1]*se<0?-0.25f:0.25f;
            for (unsigned c=0;c<3;++c) {dst[c]+=0.25f*linear[colour[c]]; dst[4+c]+=facing*normal[c];}
            dst[3]+=0.25f; dst[7]+=0.25f*hit.depth;
            if (vertexLight) for (unsigned c=0;c<8;++c)
                out.light[i+c]+=0.25f*(weights[0]*lighting[triangle[0]][c]+weights[1]*lighting[triangle[1]][c]+weights[2]*lighting[triangle[2]][c]);
        }
    }
    // The cooked surface stores a unit normal per covered texel, premultiplied by its coverage.
    for (size_t i=0;i<out.surface.size();i+=8) {
        float* texel=out.surface.data()+i;
        if (texel[3]==0.0f) continue;
        const float length=std::sqrt(texel[4]*texel[4]+texel[5]*texel[5]+texel[6]*texel[6]);
        if (length>1e-6f*texel[3]) {
            const float scale=texel[3]/length;
            for (unsigned c=4;c<=6;++c) texel[c]*=scale;
        }
    }
    return out;
}
