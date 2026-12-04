#pragma once
#include "CanopyOpticsLayout.hlsli"
#include <array>
#include <vector>

namespace CanopyOptics {
using Texel = std::array<float,4>;
struct Surface { double weight=0, sun[3]={}, sky[3]={}, greySun[3]={}, greySky[3]={}; };
struct Band { Surface leaf, wood; float footprint=0; };
struct Source {
    std::array<Band,OPTICS_ELEVATIONS> bands{};
    unsigned habit=0;
};
// Input is the renderer's decoded linear premultiplied impostor pyramid at level zero.
Source Measure(const float* pixels,const float* premultipliedLight,unsigned viewsX,unsigned viewsY,
               unsigned width,unsigned height,float radius,float crownWidth,float volume,unsigned habit);
std::vector<Texel> Build(const std::vector<Source>& roles,bool generated);
}
