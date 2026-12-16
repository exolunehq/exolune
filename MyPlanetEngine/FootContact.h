// Acoustic contact areas, in the same order as SurfaceWeights. A contact may straddle two visible materials.
#pragma once
#include <array>
#include <cmath>
#include "SurfaceWeights.hlsli"
enum class FootSurface { Soil, Grass, Gravel, Rock, Sand, Snow, Count };
// Keep the six terrain channels shared with the shader. Only a built support
// replaces the hard contact with the matching set of dry sole impacts.
enum class FootDeck { Natural, Paving, Wood, Metal, Tile, Soft, Count };
struct FootContact {
    static constexpr unsigned Count=unsigned(FootSurface::Count);
    std::array<float,Count> shares = {};
    float wetness=0.0f;
    FootDeck deck=FootDeck::Natural;
    float roughness=.5f;
    FootContact() = default;
    explicit FootContact(FootSurface surface) { if (unsigned(surface)<Count) shares[unsigned(surface)]=1.0f; }
    explicit FootContact(FootDeck floor,float rough=.5f) : FootContact(FootSurface::Rock) { deck=floor; roughness=rough; }
    explicit FootContact(const SurfaceWeights& w) : shares{{w.soil,w.grass,w.gravel,w.rock,w.sand,w.snow}} {}
    // Return Count for an unavailable probe; never invent a sound while the contact data is invalid.
    unsigned Primary() const {
        unsigned result=Count; float largest=0;
        for (unsigned i=0;i<Count;++i) if (std::isfinite(shares[i]) && shares[i]>largest) { largest=shares[i]; result=i; }
        return result;
    }
};
