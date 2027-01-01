// D3DApp.cpp - the application: the window, the device and its resources, the frame (Draw), the free camera and the
// input. The benches, the test views and the ship are in D3DAppBench.cpp, D3DAppTests.cpp and D3DAppShip.cpp.
#include "D3DApp.h"
#include "ParkedV9.h"
#include "StartupScreen.h"
#include "ObserverExposure.hlsli"
#include "PlanetYear.h"
#include "CelestialSystem.h"
#include <d3d12sdklayers.h>
#include "Ocean.h"
#include "GpuHelpers.h"
#include "d3dx12.h"
#include "PlanetMap.h"
#include "Scans.h"
#include "Tectonics.h"
#include "TerrainFocus.h"
#include "TerrainCorniceRange.h"
#include "TerrainFoldSettings.h"
#include "Climate.h"
#include "Erosion.h"
#include "WaterGuardProjection.h"
#include <windowsx.h>
#include <future>
#include <fstream>
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <stdexcept>
#include <vector>
#include <map>
#pragma comment(lib, "d3dcompiler.lib")

namespace
{
    // Highest terrain, about the relief's highest summits (RELIEF_HIGHEST, PlanetSettings.hlsli): mountains this high rise
    // above the horizon.
    const double kMaxElevation = 8192.0;
    // One face plane covers at most this angle around the nadir.
    const double kMaxCoverage = XM_PI / 3.0;
    // Unit of the fine detail's anchor (m), a power of two: the anchor stays within 55 m of the camera.
    const double kDetailUnit = 64.0;
    // Background: alpha 0 tells the tone map pass to draw the sky there.
    const float kClearColor[4] = { 0.0f, 0.0f, 0.0f, 0.0f };
    // Sentinel -10 tells ToneMap.hlsl to keep analytical reprojection for untouched static pixels.
    const float kVelocityClear[4] = { -10.0f, -10.0f, 0.0f, 0.0f };
    // Keep in sync with TerrainTemporalReproject.hlsl b1.
    struct TerrainTemporalConstants {
        float mx, my, mz; UINT frame;
        float maxDrift, turnLimit, zoomLimit; UINT previousCasters;
        XMFLOAT4X4 previousShadow;
    };
    constexpr UINT kTerrainTemporalWords = sizeof(TerrainTemporalConstants) / sizeof(UINT);
    static_assert(kTerrainTemporalWords == 24, "Terrain temporal root constants");

    constexpr D3D12_RESOURCE_STATES ForestColumnRead=D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
    // The shader visible descriptor heap.
    // Materials: their two arrays (SRVs), then for each mip the two arrays' UAVs.
    // The terrain's sunlit part (t17) and the clouds' four textures (t24..t27), then the planetary map, ocean and foliage
    // resources.
    enum Descriptor : UINT { HdrSrv = 0, LutSrv = 1, LutUav = 4, CompositeSrv = 7, HistorySrv = 8, MaterialSrv = 10,
                             MaterialUav = 12, SunSrv = 12 + 2 * 11, CloudSrv = SunSrv + 1,
                             PlanetMapSrv = CloudSrv + 4, OceanSrv = PlanetMapSrv + 1,
                             PlanetImpostorSrv = OceanSrv + Ocean::DescriptorCount,
                             FoliageHiZSrv = PlanetImpostorSrv + PlanetFoliage::DescriptorCount,
                             CloudTemporalSrv = FoliageHiZSrv + 32, // per history read: fresh, history's, drifted's
                             ShipSrv = CloudTemporalSrv + 14, TectonicSrv = ShipSrv + Ship::DescriptorCount, // its views, the climate,
                             CanopyOpticsSrv = TectonicSrv + 7, ContactSrv = CanopyOpticsSrv + 1, ContactUav = ContactSrv + 1, // after the volcanoes, their index, erosion and its courses
                             ContactHdrUav = ContactSrv + 2, ContactSunUav = ContactSrv + 3,
                             SkyTransportSrv = ContactSrv + 4, CelestialSrv = SkyTransportSrv + 1,
                             AirlessMaterialSrv = CelestialSrv + 1,
                             CitySrv = AirlessMaterialSrv + Celestial::AirlessAtlasSlots,
                             MoonCitySrv = CitySrv + City::DescriptorCount, // the bank on moon 1 (D3DAppCity.cpp)
                             GlareSrv = MoonCitySrv + City::DescriptorCount, // the summed glare, then an empty view without it
                             AdaptationSrv = GlareSrv + 2, // the local adaptation's pyramid (Adaptation.h)
                             VelocitySrv = AdaptationSrv + 1,
                             CharactersSrv = VelocitySrv + 1,
                             WaterSsrSrv = CharactersSrv + Characters::DescriptorCount,
                             WaterSsrUav = WaterSsrSrv + 2,
                             FoliageShadowSrv = WaterSsrUav + 2,
                             ForestColumnSrv = FoliageShadowSrv + 1, WaterGuardSrv = ForestColumnSrv + 1,
                             FoldSrv = WaterGuardSrv + 1,
                             VisorEnvSrv = FoldSrv + 4, VisorWaterSrv = VisorEnvSrv + 2,
                             VisorScatterSrv = VisorWaterSrv + 2, VisorWaterUav = VisorScatterSrv + 1,
                             SceneDepthSrv = VisorWaterUav + 2,
                             TerrainTemporalSrv = SceneDepthSrv + 1,
                             GlareMipSrv = TerrainTemporalSrv + 14,
                             AdaptationMipSrv = GlareMipSrv + Glare::MaxLevels,
                             GalaxyCubeSrv = AdaptationMipSrv + Adaptation::MaxLevels,
                             GalaxyCubeUav = GalaxyCubeSrv + 1,
                             SlopeLutSrv = GalaxyCubeUav + 1,
                             GardenSrv = SlopeLutSrv + 1,
                             WeaponSrv = GardenSrv + 1,
                             DescriptorCount = WeaponSrv + Weapon::DescriptorCount };
    // Render target views: the back buffers, then the HDR image, the composite image, the two histories and the terrain's
    // sunlit part, for the clouds' shade.
    // Then the cloud temporal pass's fresh light and data, its two histories, light, data and offset each, and the light
    // and data of its drifted pixels.
    enum RenderTarget : UINT { HdrRtv = 3, CompositeRtv = 4, HistoryRtv = 5, SunRtv = 7, CloudFreshRtv = 8,
                               CloudHistoryRtv = 10, CloudHalfRtv = 16, SkyTransportRtv = 18, CelestialRtv = 19,
                               VelocityRtv = 20, WaterGuardRtv = 21, WaterGuardSunRtv = 22,
                               VisorEnvRtv = WaterGuardSunRtv + 1, VisorScatterRtv = VisorEnvRtv + 2,
                               TerrainMetaRtv = VisorScatterRtv + 1, RtvCount = TerrainMetaRtv + 2 };
    // Must match Atmosphere.hlsli: each table's size, and its slices for the haze's ground, GROUND_SLICES.
    const UINT kLutSizes[3][2] = { { 256, 64 }, { 32, 32 }, { 64, 16 } }, kLutGroundSlices = 25;

    // Index of the vertex number b of the face's border, going round like the rings: bottom, right, top, left.
    UINT FaceBorderVertex(UINT b, UINT n)
    {
        const UINT side = b / n, t = b % n;
        const UINT i = side == 0 ? t : side == 1 ? n : side == 2 ? n - t : 0;
        const UINT j = side == 0 ? 0 : side == 1 ? t : side == 2 ? n : n - t;
        return j * (n + 1) + i;
    }

    // The clouds' noise volumes (assets/clouds): RGBA8, x fastest, their mips one after the other; repacked to D3D12's
    // footprints.
    void UploadCloudVolume(ID3D12Device* device, ID3D12GraphicsCommandList* list, const std::wstring& path,
        UINT side, UINT mipLevels, ID3D12Resource* texture, std::vector<ComPtr<ID3D12Resource>>& uploads,
        bool noiseStatistics = false, bool profileWindows = false)
    {
        size_t expectedBytes = 0;
        for (UINT level = 0, width = side; level < mipLevels; ++level, width = std::max(width >> 1, 1u))
            expectedBytes += size_t(width) * width * width * 4;
        HANDLE file = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (file == INVALID_HANDLE_VALUE) throw std::runtime_error("A cloud texture is missing from assets/clouds.");
        LARGE_INTEGER fileSize = {};
        if (!GetFileSizeEx(file, &fileSize) || fileSize.QuadPart != static_cast<LONGLONG>(expectedBytes)) {
            CloseHandle(file); throw std::runtime_error("A cloud texture of assets/clouds has an unexpected byte count.");
        }
        std::vector<BYTE> source(expectedBytes);
        size_t readOffset = 0;
        while (readOffset < source.size()) {
            const DWORD request = static_cast<DWORD>(std::min(source.size() - readOffset, size_t(MAXDWORD)));
            DWORD received = 0;
            if (!ReadFile(file, source.data() + readOffset, request, &received, nullptr) || received == 0) {
                CloseHandle(file); throw std::runtime_error("A cloud texture of assets/clouds could not be read.");
            }
            readOffset += received;
        }
        CloseHandle(file);
        if (profileWindows) {
            // Mip 0's slice z holds the profiles' mean over a window of z texels of height, centred on each texel: a
            // light sample standing for a long interval reads its whole height span, not its middle (Clouds.hlsli,
            // CloudLowDensity). On disk the profiles do not vary along z; only mip 0 is read, the others stay as loaded.
            const std::vector<BYTE> slice(source.begin(), source.begin() + size_t(side) * side * 4);
            std::vector<double> v(side), sum(side);
            for (UINT x = 0; x < side; ++x) for (UINT c = 0; c < 2; ++c) {
                for (UINT y = 0; y < side; ++y) v[y] = slice[4 * (size_t(y) * side + x) + c];
                sum[0] = 0.0;
                for (UINT y = 1; y < side; ++y) sum[y] = sum[y - 1] + 0.5 * (v[y - 1] + v[y]);
                // The integral of the piecewise-linear profile from texel 0 to t; its end values continue it.
                const double last = double(side - 1);
                auto integral = [&](double t) {
                    if (t <= 0.0) return v[0] * t;
                    if (t >= last) return sum[side - 1] + v[side - 1] * (t - last);
                    const UINT j = UINT(t); const double f = t - j;
                    return sum[j] + v[j] * f + 0.5 * (v[j + 1] - v[j]) * f * f;
                };
                for (UINT z = 0; z < side; ++z) for (UINT y = 0; y < side; ++y) {
                    const double mean = z == 0 ? v[y] : (integral(y + 0.5 * z) - integral(y - 0.5 * z)) / z;
                    source[4 * ((size_t(z) * side + y) * side + x) + c]
                        = static_cast<BYTE>(std::lround(std::min(std::max(mean, 0.0), 255.0)));
                }
            }
        }
        if (noiseStatistics) {
            // B: the noise's standard deviation under the texel, from mip 0's R, computed at upload.
            // Wrapping blocks of 2^L texels a side; the file on disk and its manifest are unchanged.
            size_t mipOffset = 0;
            for (UINT level = 0, width = side; level < mipLevels; ++level, width = std::max(width >> 1, 1u)) {
                const UINT block = 1u << level;
                const double count = double(block) * block * block;
                for (UINT z = 0; z < width; ++z) for (UINT y = 0; y < width; ++y) for (UINT x = 0; x < width; ++x) {
                    double sum = 0.0, squareSum = 0.0;
                    if (level > 0) {
                        for (UINT dz = 0; dz < block; ++dz) for (UINT dy = 0; dy < block; ++dy) for (UINT dx = 0; dx < block; ++dx) {
                            const size_t index = (size_t((z * block + dz) % side) * side
                                + (y * block + dy) % side) * side + (x * block + dx) % side;
                            const double value = source[4 * index];
                            sum += value;
                            squareSum += value * value;
                        }
                    }
                    const double mean = sum / count;
                    const double sigma = std::sqrt(std::max(squareSum / count - mean * mean, 0.0)) / 255.0;
                    source[mipOffset + 4 * ((size_t(z) * width + y) * width + x) + 2]
                        = static_cast<BYTE>(std::lround(255.0 * std::min(2.0 * sigma, 1.0)));
                }
                mipOffset += size_t(width) * width * width * 4;
            }
        }
        std::vector<D3D12_PLACED_SUBRESOURCE_FOOTPRINT> footprints(mipLevels);
        const D3D12_RESOURCE_DESC textureDesc = texture->GetDesc();
        UINT64 uploadBytes = 0;
        device->GetCopyableFootprints(&textureDesc, 0, mipLevels, 0, footprints.data(), nullptr, nullptr, &uploadBytes);
        uploads.push_back(CreateBuffer(device, uploadBytes, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ));
        BYTE* mapped = nullptr; CD3DX12_RANGE noRead(0, 0);
        Check(uploads.back()->Map(0, &noRead, reinterpret_cast<void**>(&mapped)), "Cloud texture upload map failed.");
        size_t sourceOffset = 0;
        for (UINT level = 0, width = side; level < mipLevels; ++level, width = std::max(width >> 1, 1u)) {
            const auto& fp = footprints[level]; const size_t rowBytes = size_t(width) * 4;
            const size_t slicePitch = size_t(fp.Footprint.RowPitch) * fp.Footprint.Height;
            for (UINT z = 0; z < width; ++z) for (UINT y = 0; y < width; ++y)
                memcpy(mapped + fp.Offset + size_t(z) * slicePitch + size_t(y) * fp.Footprint.RowPitch,
                    source.data() + sourceOffset + (size_t(z) * width + y) * rowBytes, rowBytes);
            sourceOffset += size_t(width) * width * width * 4;
            const CD3DX12_TEXTURE_COPY_LOCATION dst(texture, level), src(uploads.back().Get(), fp);
            list->CopyTextureRegion(&dst, 0, 0, 0, &src, nullptr);
        }
        uploads.back()->Unmap(0, nullptr);
    }

    // The clouds' weather map over the planet (Climate::Weather): RGBA8, x fastest, its mips one after the other.
    void UploadCloudMap(ID3D12Device* device, ID3D12GraphicsCommandList* list, const std::vector<uint8_t>& source,
        UINT width, UINT height, UINT mipLevels, ID3D12Resource* texture, std::vector<ComPtr<ID3D12Resource>>& uploads)
    {
        const D3D12_RESOURCE_DESC desc = texture->GetDesc();
        std::vector<D3D12_PLACED_SUBRESOURCE_FOOTPRINT> footprints(mipLevels);
        UINT64 uploadBytes = 0;
        device->GetCopyableFootprints(&desc, 0, mipLevels, 0, footprints.data(), nullptr, nullptr, &uploadBytes);
        uploads.push_back(CreateBuffer(device, uploadBytes, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ));
        BYTE* mapped = nullptr; CD3DX12_RANGE noRead(0, 0);
        Check(uploads.back()->Map(0, &noRead, reinterpret_cast<void**>(&mapped)), "Cloud weather upload map failed.");
        size_t sourceOffset = 0;
        for (UINT level = 0, w = width, h = height; level < mipLevels;
            ++level, w = std::max(w >> 1, 1u), h = std::max(h >> 1, 1u)) {
            const auto& fp = footprints[level]; const size_t rowBytes = size_t(w) * 4;
            for (UINT y = 0; y < h; ++y)
                memcpy(mapped + fp.Offset + size_t(y) * fp.Footprint.RowPitch, source.data() + sourceOffset + size_t(y) * rowBytes, rowBytes);
            sourceOffset += size_t(w) * h * 4;
            const CD3DX12_TEXTURE_COPY_LOCATION dst(texture, level), src(uploads.back().Get(), fp);
            list->CopyTextureRegion(&dst, 0, 0, 0, &src, nullptr);
        }
        uploads.back()->Unmap(0, nullptr);
    }
    // The objects' placement constants (ObjectPlacement.hlsl, cbuffer Placement): its doubles read as pairs of uints.
    struct PlacementConstants { double cam[3], foot[3]; float pixelAngle; UINT flags, planeCount, sliceBase; INT32 planes[3][4]; };
    static_assert(sizeof(PlacementConstants) == 28 * 4, "ObjectPlacement.hlsl's cbuffer Placement");

    std::wstring FormatDistance(double meters)
    {
        wchar_t text[32];
        if (std::fabs(meters) >= 1000.0) swprintf_s(text, L"%.1f km", meters / 1000.0);
        else swprintf_s(text, L"%.1f m", meters);
        return text;
    }
}

constexpr double D3DApp::PlanetRadius; // C++14: std::min binds it by reference

// The rock shapes (docs/spec-objets-proximite.md), RockVariants of them: an icosphere of RockVertices vertices, its
// radius cut by a few random planes, a block of flat faces whose edges their smooth minimum rounds, roughened by a few
// waves, squashed; its foot at y = 0, its width 1. One index list for all.
void D3DApp::BuildRocks(std::vector<ShapeVertex>& vertices, std::vector<UINT>& indices) {
    const double t = (1.0 + std::sqrt(5.0)) / 2.0;
    std::vector<Vec3d> dirs = { { -1, t, 0 }, { 1, t, 0 }, { -1, -t, 0 }, { 1, -t, 0 }, { 0, -1, t }, { 0, 1, t },
                                { 0, -1, -t }, { 0, 1, -t }, { t, 0, -1 }, { t, 0, 1 }, { -t, 0, -1 }, { -t, 0, 1 } };
    indices = { 0, 11, 5, 0, 5, 1, 0, 1, 7, 0, 7, 10, 0, 10, 11, 1, 5, 9, 5, 11, 4, 11, 10, 2, 10, 7, 6, 7, 1, 8,
                3, 9, 4, 3, 4, 2, 3, 2, 6, 3, 6, 8, 3, 8, 9, 4, 9, 5, 2, 4, 11, 6, 2, 10, 8, 6, 7, 9, 8, 1 };
    for (Vec3d& d : dirs) d = Normalize(d);
    for (int level = 0; level < 3; ++level) {
        std::map<std::pair<UINT, UINT>, UINT> middles;
        auto middle = [&](UINT a, UINT b) {
            const auto key = std::make_pair(std::min(a, b), std::max(a, b));
            const auto found = middles.find(key);
            if (found != middles.end()) return found->second;
            dirs.push_back(Normalize(dirs[a] + dirs[b]));
            return middles[key] = UINT(dirs.size() - 1);
        };
        std::vector<UINT> finer;
        for (size_t i = 0; i < indices.size(); i += 3) {
            const UINT a = indices[i], b = indices[i + 1], c = indices[i + 2];
            const UINT ab = middle(a, b), bc = middle(b, c), ca = middle(c, a);
            finer.insert(finer.end(), { a, ab, ca, b, bc, ab, c, ca, bc, ab, bc, ca });
        }
        indices.swap(finer);
    }
    if (dirs.size() != RockVertices) throw std::runtime_error("Rock shape: unexpected vertex count.");

    UINT state = 0x2545F491u;
    auto random = [&state]() { state = state * 1664525u + 1013904223u; return double(state >> 8) / 16777216.0; };
    auto randomDirection = [&random]() {
        for (;;) {
            const Vec3d v = { 2.0 * random() - 1.0, 2.0 * random() - 1.0, 2.0 * random() - 1.0 };
            if (Dot(v, v) > 0.01 && Dot(v, v) <= 1.0) return Normalize(v);
        }
    };
    auto smoothMin = [](double a, double b, double k) { // polynomial, Quilez
        const double h = std::max(k - std::fabs(a - b), 0.0) / k;
        return std::min(a, b) - h * h * k * 0.25;
    };
    for (UINT variant = 0; variant < RockVariants; ++variant) {
        // Variants 0..3: weathered/rounded coastal, river & woodland boulders; 4..7: angular/fractured cliff talus & alpine outcrops.
        const bool angular = variant >= 4;
        struct Plane { Vec3d normal; double offset; };
        std::vector<Plane> planes(angular ? (7 + variant % 4) : (9 + variant % 4));
        for (Plane& p : planes) p = { randomDirection(), (angular ? 0.52 : 0.60) + 0.28 * random() };
        struct Wave { Vec3d k; double phase, amplitude; };
        Wave waves[6];
        for (int w = 0; w < 6; ++w)
            waves[w] = { randomDirection() * (w < 3 ? 2.5 + 2.0 * random() : 6.0 + 4.0 * random()), 6.2831853 * random(),
                         w < 3 ? (angular ? 0.032 : 0.020) : (angular ? 0.014 : 0.008) };
        const Vec3d squash = { 1.0, (angular ? 0.56 : 0.52) + (angular ? 0.30 : 0.24) * random(), 0.72 + 0.28 * random() };
        const double smoothK = angular ? 0.025 : 0.14;
        std::vector<Vec3d> pos(dirs.size());
        Vec3d low = { 1e9, 1e9, 1e9 }, high = { -1e9, -1e9, -1e9 };
        for (size_t i = 0; i < dirs.size(); ++i) {
            const Vec3d& n = dirs[i];
            double r = 1.2;
            for (const Plane& p : planes) {
                const double c = Dot(n, p.normal);
                if (c > 1e-3) r = smoothMin(r, p.offset / c, smoothK);
            }
            for (const Wave& w : waves) r *= 1.0 + w.amplitude * std::sin(Dot(w.k, n) + w.phase);
            pos[i] = { n.x * r * squash.x, n.y * r * squash.y, n.z * r * squash.z };
            low = { std::min(low.x, pos[i].x), std::min(low.y, pos[i].y), std::min(low.z, pos[i].z) };
            high = { std::max(high.x, pos[i].x), std::max(high.y, pos[i].y), std::max(high.z, pos[i].z) };
        }
        // Its foot at the origin, its width 1.
        const double width = std::max(high.x - low.x, high.z - low.z);
        const Vec3d centre = { 0.5 * (low.x + high.x), low.y, 0.5 * (low.z + high.z) };
        std::vector<Vec3d> normals(dirs.size(), Vec3d{ 0.0, 0.0, 0.0 });
        for (size_t i = 0; i < indices.size(); i += 3) {
            const UINT a = indices[i], b = indices[i + 1], c = indices[i + 2];
            const Vec3d n = Cross(pos[b] - pos[a], pos[c] - pos[a]); // area-weighted
            normals[a] = normals[a] + n; normals[b] = normals[b] + n; normals[c] = normals[c] + n;
        }
        for (size_t i = 0; i < dirs.size(); ++i) {
            Vec3d n = Normalize(normals[i]);
            if (Dot(n, dirs[i]) < 0.0) n = n * -1.0; // outwards, whatever the winding
            const Vec3d p = (pos[i] - centre) * (1.0 / width);
            vertices.push_back({ XMFLOAT3(float(p.x), float(p.y), float(p.z)), float((high.y - low.y) / width),
                                 XMFLOAT3(float(n.x), float(n.y), float(n.z)), 1.0f });
        }
    }
}

// All tuft habitats share a 4-segment Bezier strip index list (64 slender interlocking blades x 9 verts = 576 verts).
// The placement shader selects the botanical habitat variant; ObjectVertex uses paired vertices (lv ^ 1) for view thickening.
void D3DApp::BuildTufts(std::vector<ShapeVertex>& vertices, std::vector<UINT>& indices) {
    for (UINT b = 0; b < TuftBlades; ++b) {
        const UINT v = TUFT_BLADE_VERTS * b;
        indices.insert(indices.end(), {
            v, v + 2, v + 1,     v + 1, v + 2, v + 3,
            v + 2, v + 4, v + 3, v + 3, v + 4, v + 5,
            v + 4, v + 6, v + 5, v + 5, v + 6, v + 7,
            v + 6, v + 8, v + 7 });
    }
    UINT state = 0x68E31DA4u;
    auto random = [&state]() { state = state * 1664525u + 1013904223u; return double(state >> 8) / 16777216.0; };
    for (UINT variant = 0; variant < TuftVariants; ++variant) {
        const bool meadow = variant < 4 || (variant >= 12 && variant < 14);
        const bool wildflowerMeadow = variant == 12 || variant == 13;
        const bool reeds = variant == 4 || variant == 5;
        const bool tussock = variant == 6 || variant == 7;
        const bool boreal = variant >= 14;
        const size_t first = vertices.size();
        double top = 0.0;
        for (UINT b = 0; b < TuftBlades; ++b) {
            const bool frond = !meadow && !reeds && !tussock && !boreal && b < 12;
            // Stratified golden-angle + jitter distribution avoids radial starburst clumping and fills swards evenly.
            const double golden = 2.39996322972865332;
            const double around = frond ? (6.2831853 * (double(b) + 0.45 * random()) / 12.0)
                                        : (double(b) * golden + 0.65 * (random() - 0.5));
            const double rMax = meadow ? 0.72 : reeds ? 0.36 : tussock ? 0.34 : boreal ? 0.58 : (frond ? 0.22 : 0.64);
            const double radialU = (double(b) + 0.35 + 0.55 * random()) / double(TuftBlades);
            const double r = frond ? (rMax * (0.25 + 0.75 * std::sqrt(random())))
                                   : (rMax * std::sqrt(std::min(1.0, radialU)));
            const double azimuth = around + (frond ? 0.28 : 1.15) * (random() - 0.5);
            const double tier = random(); // 3-tier height layering: dense low turf + arching mid blades + tall culms
            double lean, length, width, arch, drop, twist, shade;
            if (meadow) {
                if (tier < 0.30) {
                    // Dense ground-hugging basal turf that hides bare soil seams smoothly.
                    lean = 0.32 + 0.52 * random();
                    length = 0.24 + 0.22 * random();
                    width = 0.028 + 0.014 * random();
                    arch = 0.42; drop = 0.34;
                    shade = 0.66 + 0.28 * random();
                } else if (tier < 0.85) {
                    // Main graceful slender meadow grass blades with organic arch.
                    lean = 0.14 + 0.44 * random();
                    length = 0.48 + 0.42 * random();
                    width = 0.022 + 0.015 * random();
                    arch = 0.44 + 0.18 * random(); drop = 0.32 + 0.14 * random();
                    shade = 0.74 + 0.38 * random();
                } else {
                    // Tall slender nodding culms and fescue/oat seedheads rising above the sward.
                    lean = 0.08 + 0.26 * random();
                    length = 0.82 + 0.34 * random();
                    width = 0.015 + 0.010 * random();
                    arch = 0.38 + 0.16 * random(); drop = 0.26 + 0.12 * random();
                    shade = 0.86 + 0.32 * random();
                }
                twist = (random() - 0.5) * 0.70;
            } else if (reeds) {
                lean = 0.04 + 0.24 * random();
                length = (tier < 0.25 ? 0.48 : 0.76) + 0.52 * random();
                width = 0.024 + 0.016 * random();
                arch = 0.22 + 0.12 * random(); drop = 0.14 + 0.10 * random();
                twist = (random() - 0.5) * 0.45;
                shade = 0.78 + 0.34 * random();
            } else if (tussock) {
                // Fine fountain-arched dry alpine/steppe tussock blades (matching cible-sol-herbe-rochers.jpg).
                lean = 0.20 + 0.64 * random();
                length = (tier < 0.35 ? 0.24 : 0.42) + 0.36 * random();
                width = 0.018 + 0.012 * random();
                arch = 0.48 + 0.20 * random(); drop = 0.36 + 0.16 * random();
                twist = (random() - 0.5) * 0.65;
                shade = 0.72 + 0.42 * random();
            } else if (frond) {
                // Sculpted arching woodland fern frond with scalloped pinnate contour.
                lean = 0.44 + 0.46 * random();
                length = 0.46 + 0.36 * random();
                width = 0.072 + 0.036 * random();
                arch = 0.52 + 0.12 * random(); drop = 0.42 + 0.10 * random();
                twist = (random() - 0.5) * 0.25;
                shade = 0.80 + 0.32 * random();
            } else if (boreal) {
                // Low fine boreal heather, bilberry and mossy forest-floor grass carpet.
                lean = 0.24 + 0.54 * random();
                length = 0.22 + 0.26 * random();
                width = 0.026 + 0.016 * random();
                arch = 0.36 + 0.14 * random(); drop = 0.28 + 0.12 * random();
                twist = (random() - 0.5) * 0.60;
                shade = 0.70 + 0.34 * random();
            } else {
                // Fine interlocking woodland sedge and soft shade grass carpeting beneath ferns.
                lean = 0.18 + 0.50 * random();
                length = (tier < 0.35 ? 0.22 : 0.36) + 0.32 * random();
                width = 0.020 + 0.014 * random();
                arch = 0.42 + 0.18 * random(); drop = 0.30 + 0.14 * random();
                twist = (random() - 0.5) * 0.65;
                shade = 0.68 + 0.36 * random();
            }
            const bool blossom = wildflowerMeadow && tier >= 0.82 && (b % 9 == 0);
            const bool seedhead = !blossom && (reeds || (meadow && tier >= 0.80)) && (b % 4 == 0);
            const Vec3d base = { r * std::cos(around), 0.0, r * std::sin(around) };
            const Vec3d out = { std::cos(azimuth), 0.0, std::sin(azimuth) };
            const Vec3d side0 = { -out.z, 0.0, out.x };
            const Vec3d up = { 0.0, 1.0, 0.0 };
            for (int s = 0; s <= 4; ++s) {
                const double u = s / 4.0;
                const double u2 = u * u;
                const double u3 = u2 * u;
                // Smooth cubic Bezier-like arch: upright base, graceful parabolic bend, nodding tip.
                const double horizAmt = u * std::sin(lean) + arch * (0.65 * u2 + 0.35 * u3);
                const double vertAmt = u * std::cos(lean) - drop * (0.55 * u2 + 0.45 * u3);
                const Vec3d p = base + out * (length * horizAmt) + up * (length * vertAmt);
                const double dHoriz = std::sin(lean) + arch * (1.30 * u + 1.05 * u2);
                const double dVert = std::cos(lean) - drop * (1.10 * u + 1.35 * u2);
                const Vec3d along = Normalize(out * dHoriz + up * dVert);
                // Subtle natural helical twist along the blade catches moving sunlight highlights.
                const double tw = twist * u;
                const Vec3d nFlat = Normalize(Cross(along, side0));
                const Vec3d side = Normalize(side0 * std::cos(tw) + nFlat * std::sin(tw));
                const Vec3d nBase = Normalize(Cross(along, side));
                // Natural botanical taper: full lower blade, graceful taper to a fine needle tip.
                double w = 0.5 * width * std::pow(std::max(0.0, 1.0 - u), 0.82);
                if (frond && s < 4) {
                    const double env = std::sin(3.14159265 * std::pow(std::max(u, 0.04), 0.68));
                    w = 0.5 * width * env * (0.82 + 0.22 * std::sin(u * 24.0));
                } else if (seedhead && s == 3) {
                    w = 0.65 * width; // subtle slender nodding grass panicle (no giant blocky spike)
                } else if (blossom && s == 3) {
                    w = 0.85 * width; // delicate small wildflower bud/petal head on a slender stem
                }
                const double tipShade = s >= 3 && blossom ? 3.0 : s >= 3 && seedhead ? 2.15 : shade;
                for (int e = s < 4 ? -1 : 0; e <= (s < 4 ? 1 : 0); e += 2) {
                    const Vec3d q = p + side * (w * e);
                    // Pronounced V-fold midrib cross-section gives each blade crisp 3D depth and specular catchlights.
                    const Vec3d n = Normalize(nBase + side * (0.42 * double(e)));
                    vertices.push_back({ XMFLOAT3(float(q.x), float(q.y), float(q.z)), 0.0f,
                                         XMFLOAT3(float(n.x), float(n.y), float(n.z)), float(tipShade) });
                }
                top = std::max(top, p.y);
            }
        }
        for (size_t i = first; i < vertices.size(); ++i) vertices[i].height = float(top);
    }
    if (vertices.size() != TuftVariants * TuftVertices) throw std::runtime_error("Tuft shape: unexpected vertex count.");
}

// In the surface review, three of every four shoots carry two leaves. The same seven indexed triangles form
// a three-triangle leaf on each side of a basal sheath. The fourth shoot keeps its curved four-segment blade.
void D3DApp::BuildMeadowShoots(std::vector<ShapeVertex>& vertices) {
    static_assert(TUFT_BLADE_VERTS == 9 && MEADOW_GROUP_BLADES == 4);
    vertices.reserve(vertices.size() + MEADOW_SHAPES * TuftVertices);
    for (UINT variant = 0; variant < MEADOW_SHAPES; ++variant) {
        for (UINT shoot = 0; shoot < TuftBlades; ++shoot) {
            const UINT first = variant * TuftVertices + shoot * TUFT_BLADE_VERTS;
            const UINT second = variant * TuftVertices + ((shoot + 23u) % TuftBlades) * TUFT_BLADE_VERTS;
            const float rootX = (shoot & 1u ? 0.13f : -0.13f) + 0.09f * vertices[first].pos.x;
            const float rootZ = (shoot & 2u ? 0.13f : -0.13f) + 0.09f * vertices[first].pos.z;
            auto leafVertex = [&](UINT blade, UINT edge, float length, float width, float x, float z) {
                ShapeVertex v = vertices[blade + edge];
                const auto& mate = vertices[blade + (edge == 8 ? edge : (edge ^ 1u))].pos;
                const auto& left = vertices[blade].pos;
                const auto& right = vertices[blade + 1].pos;
                const float halfWidth = 0.5f * (width - length);
                v.pos = {x + length * (v.pos.x - 0.5f * (left.x + right.x)) + halfWidth * (v.pos.x - mate.x),
                         length * v.pos.y + halfWidth * (v.pos.y - mate.y),
                         z + length * (v.pos.z - 0.5f * (left.z + right.z)) + halfWidth * (v.pos.z - mate.z)};
                return v;
            };
            if ((shoot & 3u) == 0u) {
                for (UINT edge = 0; edge < TUFT_BLADE_VERTS; ++edge)
                    vertices.push_back(leafVertex(first, edge, 1.0f, 1.18f, rootX, rootZ));
                continue;
            }
            ShapeVertex leaves[TUFT_BLADE_VERTS];
            const UINT descending[5] = {8, 4, 5, 0, 1};
            for (UINT i = 0; i < 5; ++i)
                leaves[i] = leafVertex(first, descending[i], 0.94f, 1.42f, rootX, rootZ);
            const auto toe = leafVertex(second, 0, 0.80f, 1.54f, 0.0f, 0.0f).pos;
            const UINT ascending[4] = {1, 4, 5, 8};
            for (UINT i = 0; i < 4; ++i)
                leaves[5 + i] = leafVertex(second, ascending[i], 0.80f, 1.54f,
                    leaves[4].pos.x - toe.x, leaves[4].pos.z - toe.z);
            const float height = std::max(leaves[0].pos.y, leaves[8].pos.y);
            for (auto& vertex : leaves) {
                vertex.height = height;
                vertices.push_back(vertex);
            }
        }
    }
}

void D3DApp::UpdateSeasonSun() {
    const double declination = PlanetYear::Declination(mYearDay);
    // Keep an authored hour and avoid invalidating cached horizons for imperceptible solar motion.
    if (std::abs(std::sin(declination * PlanetYear::Radians) - mSunDir.y) < 0.00005) return;
    const double longitude = std::atan2(mSunDir.z, mSunDir.x) / PlanetYear::Radians;
    mSunDir = LatLonToDir(declination, longitude);
}

D3DApp::D3DApp(HINSTANCE hInstance, double startAltitude, double latitude, double longitude, double pitchDown, double heading, bool direct)
    : mhAppInst(hInstance), mSettings(ReadSettings()),
      mStartAtTitle(!direct && !mSettings.firstTest && !mSettings.shipSet && !mSettings.Automated() &&
                    mSettings.flightPipe.empty()), mShip(mStartAtTitle)
{
    QueryPerformanceFrequency(&mFrequency);
    mFullscreen = mSettings.fullscreen;
    mClientWidth = mSettings.width;
    mClientHeight = mSettings.height;
    mWireframe = mSettings.wireframe;
    mFaceted = mSettings.faceted;
    mTaa = mSettings.taa; // preference; TemporalAA bypasses diagnostics without resetting key T
    mDiagnosticView = mSettings.view;
    mCloudsOn = mSettings.clouds;
    mCoordinates = mSettings.coordinates;
    mWeatherTime = mSettings.weatherTime;
    mWindTime = mSettings.weatherTime;
    mLabel = mSettings.label;
    mErosionMode = mSettings.erosionMode;
    ReadTests();
    ReadViews(FindAbove(L"gameplay\\starts.txt"),mStarts);
    ReadBatch(); // before MYPLANETENGINE_FACE_FACTOR: a job that gives no face factor takes the default one
    ReadCine();
    mFaceFactor = mSettings.faceFactor;
    mSunDir = mStartSunDir = LatLonToDir(mSettings.sunLatitude, mSettings.sunLongitude);
    mYearDay = mStartYearDay = PlanetYear::InitialDay(mSettings.sunLatitude);
    mOrbitalSun = std::abs(mSettings.sunLatitude) <= PlanetYear::Tilt;
    mSeaTime = mSettings.seaTime;
    mSeaTimeRate = mSettings.seaTimeRate;
    mOceanSpeed = mSettings.oceanSpeed;
    mOceanDirection = mSettings.oceanDirection;
    mOceanSwell = mSettings.oceanSwell;
    mOceanSet = mSettings.oceanSet;
    PlaceCamera(latitude, longitude, pitchDown, heading, startAltitude);

    // The first view: the cockpit when flown, the free camera for the benches, unless MYPLANETENGINE_VAISSEAU says.
    mView = mSettings.Automated() ? View::Free : mShip.Profile().cockpit ? View::Cockpit : View::Chase;
    if (mSettings.shipSet) {
        const wchar_t* choice = mSettings.ship.c_str();
        mStartWalking = !wcscmp(choice, L"marche");
        if (!wcscmp(choice, L"orbite")) mCameraMode = CameraMode::Horizon;
        if (!wcscmp(choice, L"altitude-fixe")) mCameraMode = CameraMode::FixedAltitude;
        mView = !wcscmp(choice, L"poursuite") ? View::Chase : (mCameraMode != CameraMode::Free || !wcscmp(choice, L"libre")) ? View::Free
              : !wcscmp(choice, L"sans") ? View::Bare : View::Cockpit;
    }
    if (mView == View::Cockpit && !mShip.Profile().cockpit) mView = View::Chase;
    PlaceShipAtCamera();
}

// The camera above (latitude, longitude) at `altitude` m above the sea, looking heading degrees east of north and
// pitchDown degrees below the horizon.
void D3DApp::PlaceCamera(double latitude, double longitude, double pitchDown, double heading, double altitude) {
    ResetFlightContact();
    mCameraBody = -1;
    const Vec3d up = LatLonToDir(latitude, longitude);
    const double lat=latitude*XM_PI/180.0,lon=longitude*XM_PI/180.0,cap=heading*XM_PI/180.0;
    const Vec3d north={-std::sin(lat)*std::cos(lon),std::cos(lat),-std::sin(lat)*std::sin(lon)};
    const Vec3d east = { -std::sin(lon), 0.0, std::cos(lon) }; // towards growing longitudes
    const double pitch = pitchDown * XM_PI / 180.0;
    mCamPos = up * (PlanetRadius + altitude);
    FlightFrame::FromHeading(up,north*std::cos(cap)+east*std::sin(cap),pitch,mCamForward,mCamUp);
    mWaveReset = true;
    mWorldPending = mWorldValid = mWorldWeatherValid = mWeatherFilterValid = mWalkProbePending = mWalkPatchValid = false;
    mShipWashAudio = 0.0f;
    mDownwashSim.Reset();
    mStorm = {};
    mVisorWater = 0;
    mVisorRainReset = true;
    HolsterWeapon(true);
    mEmBallistics.Reset();
    mEmVfx.Reset();
    mPendingWeaponImpacts.clear();
    mAudio.ResetWorld();
}

// The sea's state follows the place's weather (SeaState.h): found again twice a second or every 2 km, reached in a few
// seconds, at once after a jump. Its angles are the waves' plane's, which turns as the camera flies.
void D3DApp::UpdateSeaState(double dt, bool jumped) {
    if (mOceanSet) {
        mSeaHeight = float(std::hypot(SeaState::WindSea(mOceanSpeed, 90000.0), mOceanSwell));
        mSeaAngle = XMConvertToRadians(mOceanDirection);
        return;
    }
    if (mSeaCells.empty() || mClimateCpu.cells.empty() || Length(mCamPos) - PlanetRadius > 400000.0) return;
    const Vec3d up = Normalize(mCamPos);
    if (jumped || mClock >= mSeaNext || Length(up - mSeaAt) * PlanetRadius > 2000.0) {
        const auto sea = [&](const Vec3d& d) { const double at[] = { d.x, d.y, d.z }; return double(mSeaCells[PlanetMap::CellAt(at)]); };
        const auto storms = SeaState::Turned(mCyclones, mWeatherTime * kWeatherWindSpeed / PlanetRadius);
        // ClimateWindAt holds the depressions already.
        const Vec3d mean = ClimateWindAt(mCamPos) - SeaState::StormWindAt(storms, up, PlanetRadius);
        mSeaTarget = SeaState::At(sea, storms, up, mean, PlanetRadius);
        mSeaAt = up;
        mSeaNext = mClock + 0.5;
    }
    const double k = jumped || mSeaNow.speed == 0.0 ? 1.0 : 1.0 - std::exp(-dt / 4.0);
    auto follow = [k](double& now, double target) { now += k * (target - now); };
    mSeaNow.wind = mSeaNow.wind + (mSeaTarget.wind - mSeaNow.wind) * k;
    mSeaNow.swell = mSeaNow.swell + (mSeaTarget.swell - mSeaNow.swell) * k;
    follow(mSeaNow.speed, mSeaTarget.speed); follow(mSeaNow.fetch, mSeaTarget.fetch);
    follow(mSeaNow.swellHeight, mSeaTarget.swellHeight); follow(mSeaNow.swellPeriod, mSeaTarget.swellPeriod);
    auto angle = [&](const Vec3d& v) { return float(std::atan2(Dot(v, mWaveY), Dot(v, mWaveX))); };
    mOceanSpeed = float(mSeaNow.speed);
    mOceanDirection = XMConvertToDegrees(angle(mSeaNow.wind));
    mOceanSwell = float(mSeaNow.swellHeight);
    const double windSea = SeaState::WindSea(mSeaNow.speed, mSeaNow.fetch);
    mSeaHeight = float(std::hypot(windSea, mSeaNow.swellHeight));
    // Wind sea and swell, each by its energy.
    auto heading = [](const Vec3d& v) { const double l = Length(v); return l > 1e-6 ? v * (1.0 / l) : Vec3d{}; };
    mSeaAngle = angle(heading(mSeaNow.wind) * (windSea * windSea) + heading(mSeaNow.swell) * (mSeaNow.swellHeight * mSeaNow.swellHeight));
    mOcean->SetSea(mOceanSpeed, angle(mSeaNow.wind), float(mSeaNow.fetch), mOceanSwell, angle(mSeaNow.swell), float(mSeaNow.swellPeriod));
}

// The sea's waves (Sea.hlsli, docs/recherche-mer.md). Their plane rides tangent at the camera, carried along the shortest
// way as it flies, without turning; its origin keeps the distance flown, in double. Each wave's phase at the origin then
// runs with the time and with that distance: a point of the sea keeps its waves wherever the camera goes, to a few
// millimetres per kilometre flown at 50 km away. A jump of the camera starts the plane afresh, east and north.
void D3DApp::UpdateOceanPlane(double dt, const Vec3d& faceX, const Vec3d& faceY, const Vec3d& faceZ) {
    mSeaTime += dt * mSeaTimeRate;
    const Vec3d up = Normalize(mCamPos);
    const bool jumped = mWaveReset;
    if (mWaveReset) {
        mWaveX = Cross(up, kNorth);
        mWaveX = Normalize(Length(mWaveX) > 1e-6 ? mWaveX : Cross(up, Vec3d{ 1.0, 0.0, 0.0 }));
        mWaveY = Cross(mWaveX, up);
        // The origin from the place, east and north, so that two places do not start with the same waves.
        mWaveOrigin[0] = PlanetRadius * std::atan2(up.z, up.x) * std::sqrt(1.0 - up.y * up.y);
        mWaveOrigin[1] = PlanetRadius * std::asin(up.y);
        mWaveReset = false;
    }
    else {
        const Vec3d previous = Normalize(mWaveCamera), axis = Cross(previous, up);
        const double s = Length(axis);
        if (s > 1e-15) {
            const double angle = std::asin(std::min(s, 1.0));
            mWaveX = Rotate(mWaveX, axis * (1.0 / s), angle);
            mWaveY = Rotate(mWaveY, axis * (1.0 / s), angle);
        }
        mWaveX = Normalize(mWaveX - up * Dot(mWaveX, up)); // against rounding, frame after frame
        mWaveY = Normalize(Cross(mWaveX, up));
        const Vec3d travel = (up - previous) * PlanetRadius; // the nadir's: rising does not move the waves
        mWaveOrigin[0] += Dot(travel, mWaveX);
        mWaveOrigin[1] += Dot(travel, mWaveY);
    }
    mWaveCamera = mCamPos;
    UpdateSeaState(dt, jumped);
    auto toLocal = [&](const Vec3d& v) {
        return XMFLOAT4((float)Dot(v, faceX), (float)Dot(v, faceY), (float)Dot(v, faceZ), 0.0f);
    };
    mConstants->waveAxisX = toLocal(mWaveX);
    mConstants->waveAxisY = toLocal(mWaveY);
    mConstants->waveAxisX.w=std::min(128.0f,16.0f+0.05f*mOceanSpeed*mOceanSpeed+3.0f*mOceanSwell);

}

D3DApp::~D3DApp() {
    for (const auto& landing:mComputerLandings) FlightComputer::RecordTouchdown(landing, 2000);
    if (mCommandQueue && mFence && mSwapChain) WaitForPreviousFrame();
    if (mFenceEvent) CloseHandle(mFenceEvent);
}

bool D3DApp::Initialize() {
    {
        wchar_t spec[128] = {};
        if (GetEnvironmentVariableW(L"MYPLANETENGINE_WEAPON_TEST", spec, _countof(spec)) > 0) {
            std::wstring s(spec);
            if (s.find(L"ads") != std::wstring::npos) mWeaponTestMode = 2;
            else if (s.find(L"hip") != std::wstring::npos || s.find(L"fire") != std::wstring::npos || s.find(L"reload") != std::wstring::npos)
                mWeaponTestMode = 1;
            const size_t fp = s.find(L"fire=");
            if (fp != std::wstring::npos) mWeaponTestFireLead = std::max(0, _wtoi(s.c_str() + fp + 5));
            const size_t rp = s.find(L"reload=");
            if (rp != std::wstring::npos) mWeaponTestReloadLead = std::max(0, _wtoi(s.c_str() + rp + 7));
        }
    }
    if (!mSettings.flightPipe.empty()) mFlightTake.Connect(mSettings.flightPipe);
    if (!InitWindow()) return false;
    StartupScreen loading;
    if(mStartAtTitle)loading.Start(mhMainWnd);
    if (!InitDirect3D() || loading.Cancelled()) return false;
    UpdateCelestialFrame();
    if(mSettings.firstTest && mSettings.firstTest<=mTests.size())GoToTest(mSettings.firstTest-1);
    else if(mStartAtTitle && mShip.HasTransportRig())OpenTitle();
    if (!mSettings.flightVideo.empty())
        mCineVideo = std::make_unique<CineVideo>(mSettings.flightVideo, mClientWidth, mClientHeight, 60.0, true);
    if (!mSettings.flightAudio.empty()) {
        mAudioReady = mAudio.Initialize(false);
        mFlightAudio = std::make_unique<FlightAudio>(mSettings.flightAudio);
    } else if (!mSettings.Automated()) mAudioReady = mAudio.Initialize(); // offline films stay silent
    mAudio.SetMix(mSettings.audioMaster,mSettings.audioFootsteps,mSettings.audioAmbience,mSettings.audioShip);
    if(mStartAtTitle){
        if(mAtTitle)Draw();
        if(loading.Cancelled())return false;
        ShowWindow(mhMainWnd,SW_SHOW);
        if(!mAtTitle)CreateTestsWindow();
    }
    return true;
}

int D3DApp::Run() {
    MainLoop();
    return 0;
}

void D3DApp::MainLoop() {
    MSG msg = {};
    while (msg.message != WM_QUIT) {
        if (PeekMessage(&msg, nullptr, 0, 0, PM_REMOVE)) {
            TranslateMessage(&msg);
            DispatchMessage(&msg);
        }
        else {
            Draw();
        }
    }
}

bool D3DApp::InitWindow() {
    WNDCLASS wc = {};
    wc.lpfnWndProc = WindowProc;
    wc.hInstance = mhAppInst;
    wc.hCursor = LoadCursor(nullptr, IDC_ARROW);
    wc.lpszClassName = L"MyD3DWindowClass";
    RegisterClass(&wc);

    // Render dimensions are chosen once. A borderless toggle stretches the same
    // swap chain, without recreating the volume, HiZ or scene resources in flight.
    if (mSettings.Automated()) mFullscreen=false;
    MONITORINFO monitor={sizeof(monitor)};
    GetMonitorInfo(MonitorFromPoint(POINT{0,0},MONITOR_DEFAULTTOPRIMARY),&monitor);
    if (mFullscreen && !mSettings.explicitResolution) {
        mClientWidth=monitor.rcMonitor.right-monitor.rcMonitor.left;
        mClientHeight=monitor.rcMonitor.bottom-monitor.rcMonitor.top;
    }
    const DWORD style = WS_OVERLAPPEDWINDOW & ~(WS_THICKFRAME | WS_MAXIMIZEBOX);
    const LONG windowWidth=std::min<LONG>(mClientWidth,1280);
    const LONG windowHeight=LONG(double(windowWidth)*mClientHeight/mClientWidth);
    RECT r = { 0, 0, mFullscreen ? windowWidth : (LONG)mClientWidth, mFullscreen ? windowHeight : (LONG)mClientHeight };
    AdjustWindowRect(&r, style, FALSE);
    const LONG x=monitor.rcWork.left+std::max<LONG>(0,(monitor.rcWork.right-monitor.rcWork.left-(r.right-r.left))/2);
    const LONG y=monitor.rcWork.top+std::max<LONG>(0,(monitor.rcWork.bottom-monitor.rcWork.top-(r.bottom-r.top))/2);
    mWindowedRect={x,y,x+r.right-r.left,y+r.bottom-r.top};
    const RECT placement=mFullscreen ? monitor.rcMonitor : mWindowedRect;
    mhMainWnd = CreateWindow(wc.lpszClassName, mMainWndCaption.c_str(), mFullscreen ? WS_POPUP : style,
        placement.left,placement.top,placement.right-placement.left,placement.bottom-placement.top,
        nullptr,nullptr,mhAppInst,this);
    if (!mhMainWnd) return false;
    // The benches (capture, tremble) render without showing the window: it never takes the user's focus, and
    // the title goes to a file next to the capture instead.
    if (!mSettings.Automated() && !mFlightTake.Connected() && !mStartAtTitle) {
        ShowWindow(mhMainWnd, SW_SHOW);
        CreateTestsWindow();
    }

    // The ship's views read the mouse's raw motion: the cursor is hidden and kept in the window while they fly.
    const RAWINPUTDEVICE mouse = { 0x01, 0x02, 0, mhMainWnd };
    RegisterRawInputDevices(&mouse, 1, sizeof(mouse));

    // Bind movement to key positions, so that ZQSD works on AZERTY and WASD on QWERTY.
    const UINT scanCodes[6] = { 0x11, 0x1F, 0x1E, 0x20, 0x10, 0x12 }; // W S A D Q E
    for (int i = 0; i < 6; ++i)
        mMoveKeys[i] = MapVirtualKey(scanCodes[i], MAPVK_VSC_TO_VK);
    return true;
}

void D3DApp::ToggleFullscreen() {
    // Moving the window must not turn the camera if mouse-look was captured.
    mLooking=false; mMouseDx=0; mMouseDy=0;
    if (GetCapture()==mhMainWnd) ReleaseCapture();
    const DWORD windowedStyle=WS_OVERLAPPEDWINDOW & ~(WS_THICKFRAME | WS_MAXIMIZEBOX);
    if (!mFullscreen) {
        GetWindowRect(mhMainWnd,&mWindowedRect);
        MONITORINFO monitor={sizeof(monitor)};
        GetMonitorInfo(MonitorFromWindow(mhMainWnd,MONITOR_DEFAULTTONEAREST),&monitor);
        SetWindowLongPtr(mhMainWnd,GWL_STYLE,WS_POPUP | WS_VISIBLE);
        SetWindowPos(mhMainWnd,HWND_TOP,monitor.rcMonitor.left,monitor.rcMonitor.top,
            monitor.rcMonitor.right-monitor.rcMonitor.left,monitor.rcMonitor.bottom-monitor.rcMonitor.top,SWP_FRAMECHANGED);
        if (mTestsWnd) ShowWindow(mTestsWnd,SW_HIDE);
    } else {
        SetWindowLongPtr(mhMainWnd,GWL_STYLE,windowedStyle | WS_VISIBLE);
        SetWindowPos(mhMainWnd,nullptr,mWindowedRect.left,mWindowedRect.top,
            mWindowedRect.right-mWindowedRect.left,mWindowedRect.bottom-mWindowedRect.top,SWP_NOZORDER | SWP_FRAMECHANGED);
    }
    mFullscreen=!mFullscreen;
    if (!mFullscreen) {
        if (!mTestsWnd) CreateTestsWindow();
        else if(!mAtTitle)ShowWindow(mTestsWnd,SW_SHOWNOACTIVATE);
    }
    if (mMouseHeld) { HoldMouse(false); HoldMouse(true); } // the ship's clip follows the window
    mHistoryValid=false;
}

bool D3DApp::InitDirect3D() {
    mGpuBreadcrumbs = GetEnvironmentVariableW(L"MYPLANETENGINE_GPU_BREADCRUMBS", nullptr, 0) != 0;
    if (mGpuBreadcrumbs) {
        ComPtr<ID3D12Debug> debug;
        if(SUCCEEDED(D3D12GetDebugInterface(IID_PPV_ARGS(&debug))))debug->EnableDebugLayer();
        ComPtr<ID3D12DeviceRemovedExtendedDataSettings1> dred;
        if (SUCCEEDED(D3D12GetDebugInterface(IID_PPV_ARGS(&dred)))) {
            dred->SetAutoBreadcrumbsEnablement(D3D12_DRED_ENABLEMENT_FORCED_ON);
            dred->SetBreadcrumbContextEnablement(D3D12_DRED_ENABLEMENT_FORCED_ON);
            dred->SetPageFaultEnablement(D3D12_DRED_ENABLEMENT_FORCED_ON);
        }
    }
#ifdef _DEBUG
    ComPtr<ID3D12Debug> debug;
    if (SUCCEEDED(D3D12GetDebugInterface(IID_PPV_ARGS(&debug)))) debug->EnableDebugLayer();
#endif

    ComPtr<IDXGIFactory6> factory;
    Check(CreateDXGIFactory2(0, IID_PPV_ARGS(&factory)), "DXGI factory creation failed.");

    ComPtr<IDXGIAdapter1> adapter;
    Check(factory->EnumAdapterByGpuPreference(0, DXGI_GPU_PREFERENCE_HIGH_PERFORMANCE, IID_PPV_ARGS(&adapter)), "No high-performance DXGI adapter found.");
    Check(D3D12CreateDevice(adapter.Get(), D3D_FEATURE_LEVEL_11_0, IID_PPV_ARGS(&md3dDevice)), "D3D12 device creation failed.");
    DXGI_ADAPTER_DESC1 adapterDesc={};
    if (SUCCEEDED(adapter->GetDesc1(&adapterDesc))) mGpuName=adapterDesc.Description;
    BOOL tearing=FALSE;
    mAllowTearing=SUCCEEDED(factory->CheckFeatureSupport(DXGI_FEATURE_PRESENT_ALLOW_TEARING,&tearing,sizeof(tearing))) && tearing;

    // The terrain noise splits its lattice positions in double precision.
    D3D12_FEATURE_DATA_D3D12_OPTIONS options = {};
    md3dDevice->CheckFeatureSupport(D3D12_FEATURE_D3D12_OPTIONS, &options, sizeof(options));
    if (!options.DoublePrecisionFloatShaderOps)
        throw std::runtime_error("This GPU has no double precision shader support, needed by the terrain noise.");

    D3D12_COMMAND_QUEUE_DESC queueDesc = {};
    queueDesc.Type = D3D12_COMMAND_LIST_TYPE_DIRECT;
    Check(md3dDevice->CreateCommandQueue(&queueDesc, IID_PPV_ARGS(&mCommandQueue)), "Command queue creation failed.");

    DXGI_SWAP_CHAIN_DESC1 swapChainDesc = {};
    swapChainDesc.BufferCount = FrameCount;
    swapChainDesc.Width = mClientWidth;
    swapChainDesc.Height = mClientHeight;
    swapChainDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    swapChainDesc.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    swapChainDesc.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;
    swapChainDesc.SampleDesc.Count = 1;
    swapChainDesc.Scaling = DXGI_SCALING_STRETCH;
    swapChainDesc.Flags = mAllowTearing ? DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING : 0;

    ComPtr<IDXGISwapChain1> swapChain;
    Check(factory->CreateSwapChainForHwnd(mCommandQueue.Get(), mhMainWnd, &swapChainDesc, nullptr, nullptr, &swapChain),
        "Swap chain creation failed.");
    swapChain.As(&mSwapChain);
    Check(factory->MakeWindowAssociation(mhMainWnd,DXGI_MWA_NO_ALT_ENTER), "DXGI window association failed.");
    mFrameIndex = mSwapChain->GetCurrentBackBufferIndex();

    D3D12_DESCRIPTOR_HEAP_DESC rtvHeapDesc = {};
    rtvHeapDesc.NumDescriptors = RtvCount;
    rtvHeapDesc.Type = D3D12_DESCRIPTOR_HEAP_TYPE_RTV;
    Check(md3dDevice->CreateDescriptorHeap(&rtvHeapDesc, IID_PPV_ARGS(&mRtvHeap)), "RTV heap creation failed.");
    mRtvDescriptorSize = md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_RTV);

    // Back buffers through sRGB views: the tone map writes linear light, the hardware encodes it.
    D3D12_RENDER_TARGET_VIEW_DESC srgbView = {};
    srgbView.Format = DXGI_FORMAT_R8G8B8A8_UNORM_SRGB;
    srgbView.ViewDimension = D3D12_RTV_DIMENSION_TEXTURE2D;
    static_assert(HdrRtv == FrameCount, "HdrRtv must immediately follow swapchain backbuffers.");
    CD3DX12_CPU_DESCRIPTOR_HANDLE rtvHandle(mRtvHeap->GetCPUDescriptorHandleForHeapStart());
    for (UINT i = 0; i < FrameCount; i++) {
        mSwapChain->GetBuffer(i, IID_PPV_ARGS(&mRenderTargets[i]));
        md3dDevice->CreateRenderTargetView(mRenderTargets[i].Get(), &srgbView, rtvHandle);
        rtvHandle.Offset(1, mRtvDescriptorSize);
    }

    // The HDR image: render target for the scene, then shader resource for the tone map.
    CD3DX12_HEAP_PROPERTIES hdrHeapProps(D3D12_HEAP_TYPE_DEFAULT);
    CD3DX12_RESOURCE_DESC hdrDesc = CD3DX12_RESOURCE_DESC::Tex2D(HdrFormat, mClientWidth, mClientHeight, 1, 1, 1, 0,
        D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET | D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    D3D12_CLEAR_VALUE hdrClear = {};
    hdrClear.Format = HdrFormat;
    memcpy(hdrClear.Color, kClearColor, sizeof(kClearColor));
    Check(md3dDevice->CreateCommittedResource(&hdrHeapProps, D3D12_HEAP_FLAG_NONE, &hdrDesc,
        D3D12_RESOURCE_STATE_RENDER_TARGET, &hdrClear, IID_PPV_ARGS(&mHdrTarget)), "HDR target creation failed.");
    md3dDevice->CreateRenderTargetView(mHdrTarget.Get(), nullptr, rtvHandle);

    D3D12_DESCRIPTOR_HEAP_DESC srvHeapDesc = {};
    srvHeapDesc.NumDescriptors = DescriptorCount;
    srvHeapDesc.Type = D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV;
    srvHeapDesc.Flags = D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE;
    Check(md3dDevice->CreateDescriptorHeap(&srvHeapDesc, IID_PPV_ARGS(&mSrvHeap)), "SRV heap creation failed.");
    const UINT srvSize = md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);
    auto cpuDescriptor = [&](UINT i) { return CD3DX12_CPU_DESCRIPTOR_HANDLE(mSrvHeap->GetCPUDescriptorHandleForHeapStart(), i, srvSize); };
    auto gpuDescriptor = [&](UINT i) { return CD3DX12_GPU_DESCRIPTOR_HANDLE(mSrvHeap->GetGPUDescriptorHandleForHeapStart(), i, srvSize); };
    md3dDevice->CreateShaderResourceView(mHdrTarget.Get(), nullptr, cpuDescriptor(HdrSrv));
    md3dDevice->CreateUnorderedAccessView(mHdrTarget.Get(),nullptr,nullptr,cpuDescriptor(ContactHdrUav));

    // Composite and history images, same format as the HDR image. The first history starts readable.
    auto createImage = [&](ComPtr<ID3D12Resource>& image, D3D12_RESOURCE_STATES state, UINT rtv, UINT srv) {
        Check(md3dDevice->CreateCommittedResource(&hdrHeapProps, D3D12_HEAP_FLAG_NONE, &hdrDesc, state, &hdrClear,
            IID_PPV_ARGS(&image)), "Image creation failed.");
        md3dDevice->CreateRenderTargetView(image.Get(), nullptr,
            CD3DX12_CPU_DESCRIPTOR_HANDLE(mRtvHeap->GetCPUDescriptorHandleForHeapStart(), rtv, mRtvDescriptorSize));
        md3dDevice->CreateShaderResourceView(image.Get(), nullptr, cpuDescriptor(srv));
    };
    createImage(mComposite, D3D12_RESOURCE_STATE_RENDER_TARGET, CompositeRtv, CompositeSrv);
    createImage(mSkyTransport, D3D12_RESOURCE_STATE_RENDER_TARGET, SkyTransportRtv, SkyTransportSrv);
    createImage(mCelestialTarget, D3D12_RESOURCE_STATE_RENDER_TARGET, CelestialRtv, CelestialSrv);
    const auto airlessDesc=CD3DX12_RESOURCE_DESC::Tex2D(DXGI_FORMAT_R8G8B8A8_UNORM,2048,1024,1,12);
    for(unsigned i=0;i<Celestial::MoonCount;++i) {
        Check(md3dDevice->CreateCommittedResource(&hdrHeapProps,D3D12_HEAP_FLAG_NONE,&airlessDesc,
            D3D12_RESOURCE_STATE_COPY_DEST,nullptr,IID_PPV_ARGS(&mAirlessMaterial[i])),"Airless material creation failed.");
        md3dDevice->CreateShaderResourceView(mAirlessMaterial[i].Get(),nullptr,cpuDescriptor(AirlessMaterialSrv+i));
    }
    createImage(mHistory[0], D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, HistoryRtv, HistorySrv);
    createImage(mHistory[1], D3D12_RESOURCE_STATE_RENDER_TARGET, HistoryRtv + 1, HistorySrv + 1);
    const auto visorEnvDesc = CD3DX12_RESOURCE_DESC::Tex2D(VisorEnvFormat, VisorEnvWidth, VisorEnvHeight,
        1, 1, 1, 0, D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET);
    for (UINT i = 0; i < 2; ++i) {
        Check(md3dDevice->CreateCommittedResource(&hdrHeapProps, D3D12_HEAP_FLAG_NONE, &visorEnvDesc,
            D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, nullptr, IID_PPV_ARGS(&mVisorEnvironment[i])), "Visor environment allocation failed.");
        md3dDevice->CreateRenderTargetView(mVisorEnvironment[i].Get(), nullptr,
            CD3DX12_CPU_DESCRIPTOR_HANDLE(mRtvHeap->GetCPUDescriptorHandleForHeapStart(), VisorEnvRtv + i, mRtvDescriptorSize));
        md3dDevice->CreateShaderResourceView(mVisorEnvironment[i].Get(), nullptr, cpuDescriptor(VisorEnvSrv + i));
    }
    CreateVisorRain(cpuDescriptor(VisorWaterSrv),cpuDescriptor(VisorWaterUav));
    mVisorScatterHeight = std::min(144u,UINT(mClientHeight));
    mVisorScatterWidth = std::max(1u,UINT(std::lround(double(mClientWidth)*mVisorScatterHeight/mClientHeight)));
    const auto scatterDesc = CD3DX12_RESOURCE_DESC::Tex2D(VisorEnvFormat,mVisorScatterWidth,mVisorScatterHeight,
        1,1,1,0,D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET);
    Check(md3dDevice->CreateCommittedResource(&hdrHeapProps,D3D12_HEAP_FLAG_NONE,&scatterDesc,
        D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE,nullptr,IID_PPV_ARGS(&mVisorScatter)),"Visor scatter allocation failed.");
    md3dDevice->CreateRenderTargetView(mVisorScatter.Get(),nullptr,
        CD3DX12_CPU_DESCRIPTOR_HANDLE(mRtvHeap->GetCPUDescriptorHandleForHeapStart(),VisorScatterRtv,mRtvDescriptorSize));
    md3dDevice->CreateShaderResourceView(mVisorScatter.Get(),nullptr,cpuDescriptor(VisorScatterSrv));

    // The cloud temporal pass (CloudsTemporal.hlsli): fresh tiles, one texel per 4x4 pixels, the drifted pixels,
    // one texel per 2x2, and two full histories; light and transmittance in half floats, distances in floats, and the
    // distance's spread and the reprojection's drift in half floats. The first history starts readable.
    if (mSettings.cloudTemporal) {
        const DXGI_FORMAT formats[3] = { DXGI_FORMAT_R16G16B16A16_FLOAT, DXGI_FORMAT_R32G32B32A32_FLOAT,
                                         DXGI_FORMAT_R16G16_FLOAT };
        auto createCloudImage = [&](ComPtr<ID3D12Resource>& image, UINT format, UINT width, UINT height,
                                    D3D12_RESOURCE_STATES state, UINT rtv) {
            const auto desc = CD3DX12_RESOURCE_DESC::Tex2D(formats[format], width, height, 1, 1, 1, 0,
                D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET);
            Check(md3dDevice->CreateCommittedResource(&hdrHeapProps, D3D12_HEAP_FLAG_NONE, &desc, state, nullptr,
                IID_PPV_ARGS(&image)), "Cloud temporal image creation failed.");
            md3dDevice->CreateRenderTargetView(image.Get(), nullptr,
                CD3DX12_CPU_DESCRIPTOR_HANDLE(mRtvHeap->GetCPUDescriptorHandleForHeapStart(), rtv, mRtvDescriptorSize));
        };
        for (UINT i = 0; i < 2; ++i) {
            createCloudImage(mCloudFresh[i], i, (mClientWidth + CloudTileX - 1) / CloudTileX,
                (mClientHeight + CloudTileY - 1) / CloudTileY, D3D12_RESOURCE_STATE_RENDER_TARGET, CloudFreshRtv + i);
            createCloudImage(mCloudFresh[2 + i], i, (mClientWidth + 1) / 2, (mClientHeight + 1) / 2,
                D3D12_RESOURCE_STATE_RENDER_TARGET, CloudHalfRtv + i);
        }
        for (UINT h = 0; h < 2; ++h)
            for (UINT i = 0; i < 3; ++i)
                createCloudImage(mCloudHistory[h][i], i, mClientWidth, mClientHeight, h == 0
                    ? D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE : D3D12_RESOURCE_STATE_RENDER_TARGET, CloudHistoryRtv + 3 * h + i);
        for (UINT h = 0; h < 2; ++h) // t44..t50
            for (UINT i = 0; i < 7; ++i)
                md3dDevice->CreateShaderResourceView(i < 2 ? mCloudFresh[i].Get() : i < 5 ? mCloudHistory[h][i - 2].Get()
                    : mCloudFresh[i - 3].Get(), nullptr, cpuDescriptor(CloudTemporalSrv + 7 * h + i));
    }

    // Atmosphere tables: written once by compute shaders, read by the terrain and the sky. A slice per haze's ground.
    for (UINT i = 0; i < 3; ++i) {
        CD3DX12_RESOURCE_DESC lutDesc = CD3DX12_RESOURCE_DESC::Tex3D(i==2?HdrFormat:DXGI_FORMAT_R16G16B16A16_FLOAT, kLutSizes[i][0],
            kLutSizes[i][1], kLutGroundSlices, 1, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
        Check(md3dDevice->CreateCommittedResource(&hdrHeapProps, D3D12_HEAP_FLAG_NONE, &lutDesc,
            D3D12_RESOURCE_STATE_UNORDERED_ACCESS, nullptr, IID_PPV_ARGS(&mAtmosphereLuts[i])), "Atmosphere table creation failed.");
        md3dDevice->CreateShaderResourceView(mAtmosphereLuts[i].Get(), nullptr, cpuDescriptor(LutSrv + i));
        md3dDevice->CreateUnorderedAccessView(mAtmosphereLuts[i].Get(), nullptr, nullptr, cpuDescriptor(LutUav + i));
    }

    // Close-up materials: written once by the generator, mip after mip, then read by the terrain's pixels.
    for (UINT t = 0; t < 2; ++t) {
        CD3DX12_RESOURCE_DESC materialDesc = CD3DX12_RESOURCE_DESC::Tex2D(DXGI_FORMAT_R8G8B8A8_UNORM, MaterialSize,
            MaterialSize, MaterialCount, MaterialMips, 1, 0, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
        Check(md3dDevice->CreateCommittedResource(&hdrHeapProps, D3D12_HEAP_FLAG_NONE, &materialDesc,
            D3D12_RESOURCE_STATE_UNORDERED_ACCESS, nullptr, IID_PPV_ARGS(&mMaterials[t])), "Material creation failed.");
        D3D12_SHADER_RESOURCE_VIEW_DESC srvDesc = {};
        srvDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
        srvDesc.ViewDimension = D3D12_SRV_DIMENSION_TEXTURE2DARRAY;
        srvDesc.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
        srvDesc.Texture2DArray.MipLevels = MaterialMips;
        srvDesc.Texture2DArray.ArraySize = MaterialCount;
        md3dDevice->CreateShaderResourceView(mMaterials[t].Get(), &srvDesc, cpuDescriptor(MaterialSrv + t));
        for (UINT m = 0; m < MaterialMips; ++m) {
            D3D12_UNORDERED_ACCESS_VIEW_DESC uavDesc = {};
            uavDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
            uavDesc.ViewDimension = D3D12_UAV_DIMENSION_TEXTURE2DARRAY;
            uavDesc.Texture2DArray.MipSlice = m;
            uavDesc.Texture2DArray.ArraySize = MaterialCount;
            md3dDevice->CreateUnorderedAccessView(mMaterials[t].Get(), nullptr, &uavDesc, cpuDescriptor(MaterialUav + 2 * m + t));
        }
    }

    // The terrain's sunlit part, a second render target of the scene, for the clouds' shadow (t17).
    {
        D3D12_CLEAR_VALUE sunClear = {};
        sunClear.Format = SunFormat;
        const CD3DX12_RESOURCE_DESC sunDesc = CD3DX12_RESOURCE_DESC::Tex2D(SunFormat, mClientWidth, mClientHeight, 1, 1, 1, 0,
            D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET | D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
        Check(md3dDevice->CreateCommittedResource(&hdrHeapProps, D3D12_HEAP_FLAG_NONE, &sunDesc, D3D12_RESOURCE_STATE_RENDER_TARGET,
            &sunClear, IID_PPV_ARGS(&mSunPart)), "Sunlit part creation failed.");
        md3dDevice->CreateRenderTargetView(mSunPart.Get(), nullptr,
            CD3DX12_CPU_DESCRIPTOR_HANDLE(mRtvHeap->GetCPUDescriptorHandleForHeapStart(), SunRtv, mRtvDescriptorSize));
        md3dDevice->CreateShaderResourceView(mSunPart.Get(), nullptr, cpuDescriptor(SunSrv));
        md3dDevice->CreateUnorderedAccessView(mSunPart.Get(),nullptr,nullptr,cpuDescriptor(ContactSunUav));
    }
    // Screen-space TAA velocity buffer for deforming skinned characters (cleared to -10 sentinel each frame).
    {
        D3D12_CLEAR_VALUE velClear = {};
        velClear.Format = VelocityFormat;
        for (int i = 0; i < 4; ++i) velClear.Color[i] = kVelocityClear[i];
        const CD3DX12_RESOURCE_DESC velDesc = CD3DX12_RESOURCE_DESC::Tex2D(VelocityFormat, mClientWidth, mClientHeight,
            1, 1, 1, 0, D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET);
        Check(md3dDevice->CreateCommittedResource(&hdrHeapProps, D3D12_HEAP_FLAG_NONE, &velDesc,
            D3D12_RESOURCE_STATE_RENDER_TARGET, &velClear, IID_PPV_ARGS(&mVelocity)), "Velocity target creation failed.");
        md3dDevice->CreateRenderTargetView(mVelocity.Get(), nullptr,
            CD3DX12_CPU_DESCRIPTOR_HANDLE(mRtvHeap->GetCPUDescriptorHandleForHeapStart(), VelocityRtv, mRtvDescriptorSize));
        md3dDevice->CreateShaderResourceView(mVelocity.Get(), nullptr, cpuDescriptor(VelocitySrv));
    }
    {
        const auto desc=CD3DX12_RESOURCE_DESC::Tex2D(DXGI_FORMAT_R16G16_FLOAT,(mClientWidth+1)/2,(mClientHeight+1)/2,1,1,1,0,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
        Check(md3dDevice->CreateCommittedResource(&hdrHeapProps,D3D12_HEAP_FLAG_NONE,&desc,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,nullptr,IID_PPV_ARGS(&mLocalContacts)),"Contact lighting image creation failed.");
        md3dDevice->CreateShaderResourceView(mLocalContacts.Get(),nullptr,cpuDescriptor(ContactSrv));
        md3dDevice->CreateUnorderedAccessView(mLocalContacts.Get(),nullptr,nullptr,cpuDescriptor(ContactUav));
        wchar_t enabled[8]={};const DWORD length=GetEnvironmentVariableW(L"MYPLANETENGINE_LOCAL_CONTACTS",enabled,8);
        mLocalContactsEnabled=!(length==1 && enabled[0]==L'0');
        for (DXGI_FORMAT format:{HdrFormat,SunFormat}) {
            D3D12_FEATURE_DATA_FORMAT_SUPPORT support={format};
            if (FAILED(md3dDevice->CheckFeatureSupport(D3D12_FEATURE_FORMAT_SUPPORT,&support,sizeof(support))) || !(support.Support2&D3D12_FORMAT_SUPPORT2_UAV_TYPED_LOAD)) mLocalContactsEnabled=false;
        }
        // RGB holds the reflection correction. Alpha packs water depth and parallax, or -1 for dry quads.
        const auto ssrDesc = CD3DX12_RESOURCE_DESC::Tex2D(DXGI_FORMAT_R16G16B16A16_FLOAT,
            (mClientWidth + 1) / 2, (mClientHeight + 1) / 2, 1, 1, 1, 0, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
        wchar_t ssrEnv[8] = {};
        const DWORD ssrLen = GetEnvironmentVariableW(L"MYPLANETENGINE_WATER_SSR", ssrEnv, 8);
        mWaterSsrEnabled = mLocalContactsEnabled && !(ssrLen == 1 && ssrEnv[0] == L'0');
        if (mWaterSsrEnabled) for (UINT i = 0; i < 2; ++i) {
            const auto state = i == mWaterSsrWrite ? D3D12_RESOURCE_STATE_UNORDERED_ACCESS : D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
            Check(md3dDevice->CreateCommittedResource(&hdrHeapProps, D3D12_HEAP_FLAG_NONE, &ssrDesc,
                state, nullptr, IID_PPV_ARGS(&mWaterSsr[i])), "Water SSR buffer creation failed.");
            md3dDevice->CreateShaderResourceView(mWaterSsr[i].Get(), nullptr, cpuDescriptor(WaterSsrSrv + i));
            md3dDevice->CreateUnorderedAccessView(mWaterSsr[i].Get(), nullptr, nullptr, cpuDescriptor(WaterSsrUav + i));
        }
    }
    // 2-cascade planet-locked foliage & boulder shadow map (1024x1024x2 D32_FLOAT -> Texture2DArray SRV at FoliageShadowSrv).
    {
        D3D12_DESCRIPTOR_HEAP_DESC shadowDsvHeapDesc = {};
        shadowDsvHeapDesc.NumDescriptors = 2;
        shadowDsvHeapDesc.Type = D3D12_DESCRIPTOR_HEAP_TYPE_DSV;
        Check(md3dDevice->CreateDescriptorHeap(&shadowDsvHeapDesc, IID_PPV_ARGS(&mFoliageShadowDsvHeap)),
            "Foliage shadow DSV heap creation failed.");
        const CD3DX12_RESOURCE_DESC shadowDesc = CD3DX12_RESOURCE_DESC::Tex2D(
            DXGI_FORMAT_R32_TYPELESS, FoliageShadowSize, FoliageShadowSize, 2, 1, 1, 0, D3D12_RESOURCE_FLAG_ALLOW_DEPTH_STENCIL);
        D3D12_CLEAR_VALUE shadowClear = {};
        shadowClear.Format = DXGI_FORMAT_D32_FLOAT;
        shadowClear.DepthStencil.Depth = 1.0f;
        Check(md3dDevice->CreateCommittedResource(&hdrHeapProps, D3D12_HEAP_FLAG_NONE, &shadowDesc,
            D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,
            &shadowClear, IID_PPV_ARGS(&mFoliageShadowMap)), "Foliage shadow map creation failed.");
        const UINT dsvStep = md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_DSV);
        for (UINT cascade = 0; cascade < 2; ++cascade) {
            D3D12_DEPTH_STENCIL_VIEW_DESC dsv = {};
            dsv.Format = DXGI_FORMAT_D32_FLOAT;
            dsv.ViewDimension = D3D12_DSV_DIMENSION_TEXTURE2DARRAY;
            dsv.Texture2DArray.FirstArraySlice = cascade;
            dsv.Texture2DArray.ArraySize = 1;
            md3dDevice->CreateDepthStencilView(mFoliageShadowMap.Get(), &dsv,
                CD3DX12_CPU_DESCRIPTOR_HANDLE(mFoliageShadowDsvHeap->GetCPUDescriptorHandleForHeapStart(), cascade, dsvStep));
        }
        D3D12_SHADER_RESOURCE_VIEW_DESC shadowSrv = {};
        shadowSrv.Format = DXGI_FORMAT_R32_FLOAT;
        shadowSrv.ViewDimension = D3D12_SRV_DIMENSION_TEXTURE2DARRAY;
        shadowSrv.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
        shadowSrv.Texture2DArray.MipLevels = 1;
        shadowSrv.Texture2DArray.ArraySize = 2;
        md3dDevice->CreateShaderResourceView(mFoliageShadowMap.Get(), &shadowSrv, cpuDescriptor(FoliageShadowSrv));
        constexpr UINT columns=FOREST_GRID_SIDE*FOREST_GRID_SIDE;
        mForestColumns=CreateBuffer(md3dDevice.Get(),UINT64(columns)*16,D3D12_HEAP_TYPE_DEFAULT,
            ForestColumnRead,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
        D3D12_SHADER_RESOURCE_VIEW_DESC columnSrv={};
        columnSrv.ViewDimension=D3D12_SRV_DIMENSION_BUFFER;
        columnSrv.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
        columnSrv.Buffer.StructureByteStride=16;
        columnSrv.Buffer.NumElements=columns;
        md3dDevice->CreateShaderResourceView(mForestColumns.Get(),&columnSrv,cpuDescriptor(ForestColumnSrv));
        mForestCache.Reset();
    }
    // The clouds' textures (assets/clouds), t24..t27: three noise volumes, then the planet's weather map.
    auto createCloudVolume = [&](ComPtr<ID3D12Resource>& texture, UINT side, UINT mips, UINT descriptor) {
        const auto desc = CD3DX12_RESOURCE_DESC::Tex3D(DXGI_FORMAT_R8G8B8A8_UNORM, side, side,
            static_cast<UINT16>(side), static_cast<UINT16>(mips));
        Check(md3dDevice->CreateCommittedResource(&hdrHeapProps, D3D12_HEAP_FLAG_NONE, &desc,
            D3D12_RESOURCE_STATE_COPY_DEST, nullptr, IID_PPV_ARGS(&texture)), "Cloud texture creation failed.");
        D3D12_SHADER_RESOURCE_VIEW_DESC srv = {}; srv.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
        srv.ViewDimension = D3D12_SRV_DIMENSION_TEXTURE3D; srv.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
        srv.Texture3D.MipLevels = mips; md3dDevice->CreateShaderResourceView(texture.Get(), &srv, cpuDescriptor(descriptor));
    };
    createCloudVolume(mCloudShape, 128u, 8u, CloudSrv);
    createCloudVolume(mCloudDetail, 32u, 6u, CloudSrv + 1);
    createCloudVolume(mCloudProfiles, 64u, 7u, CloudSrv + 2);
    const auto weatherDesc = CD3DX12_RESOURCE_DESC::Tex2D(DXGI_FORMAT_R8G8B8A8_UNORM,
        Climate::WeatherWidth, Climate::WeatherHeight, 1u, Climate::WeatherMips);
    Check(md3dDevice->CreateCommittedResource(&hdrHeapProps, D3D12_HEAP_FLAG_NONE, &weatherDesc,
        D3D12_RESOURCE_STATE_COPY_DEST, nullptr, IID_PPV_ARGS(&mCloudWeather)), "Cloud weather map creation failed.");
    D3D12_SHADER_RESOURCE_VIEW_DESC weatherSrv = {};
    weatherSrv.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    weatherSrv.ViewDimension = D3D12_SRV_DIMENSION_TEXTURE2D;
    weatherSrv.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
    weatherSrv.Texture2D.MipLevels = Climate::WeatherMips;
    md3dDevice->CreateShaderResourceView(mCloudWeather.Get(), &weatherSrv, cpuDescriptor(CloudSrv + 3));

    // Depth buffer, reversed Z: 1 at the near plane, 0 at the far plane, cleared to 0.
    D3D12_DESCRIPTOR_HEAP_DESC dsvHeapDesc = {};
    dsvHeapDesc.NumDescriptors = 3;
    dsvHeapDesc.Type = D3D12_DESCRIPTOR_HEAP_TYPE_DSV;
    Check(md3dDevice->CreateDescriptorHeap(&dsvHeapDesc, IID_PPV_ARGS(&mDsvHeap)), "DSV heap creation failed.");

    CD3DX12_HEAP_PROPERTIES depthHeapProps(D3D12_HEAP_TYPE_DEFAULT);
    CD3DX12_RESOURCE_DESC depthDesc = CD3DX12_RESOURCE_DESC::Tex2D(
        DXGI_FORMAT_R32_TYPELESS, mClientWidth, mClientHeight, 1, 1, 1, 0, D3D12_RESOURCE_FLAG_ALLOW_DEPTH_STENCIL);
    D3D12_CLEAR_VALUE depthClear = {};
    depthClear.Format = DXGI_FORMAT_D32_FLOAT;
    depthClear.DepthStencil.Depth = 0.0f;
    Check(md3dDevice->CreateCommittedResource(&depthHeapProps, D3D12_HEAP_FLAG_NONE, &depthDesc,
        D3D12_RESOURCE_STATE_DEPTH_WRITE, &depthClear, IID_PPV_ARGS(&mDepthStencilBuffer)), "Depth buffer creation failed.");
    D3D12_DEPTH_STENCIL_VIEW_DESC depthView = {};
    depthView.Format = DXGI_FORMAT_D32_FLOAT; depthView.ViewDimension = D3D12_DSV_DIMENSION_TEXTURE2D;
    md3dDevice->CreateDepthStencilView(mDepthStencilBuffer.Get(), &depthView, mDsvHeap->GetCPUDescriptorHandleForHeapStart());
    {
        D3D12_SHADER_RESOURCE_VIEW_DESC depthSrv = {};
        depthSrv.Format = DXGI_FORMAT_R32_FLOAT;
        depthSrv.ViewDimension = D3D12_SRV_DIMENSION_TEXTURE2D;
        depthSrv.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
        depthSrv.Texture2D.MipLevels = 1;
        md3dDevice->CreateShaderResourceView(mDepthStencilBuffer.Get(), &depthSrv, cpuDescriptor(SceneDepthSrv));

        // Temporal 2x2-quad-aligned terrain reuse resources (TerrainTemporalReproject.hlsl).
        mTerrainFullMode = GetEnvironmentVariableW(L"MYPLANETENGINE_TERRAIN_FULL", nullptr, 0) != 0;
        const auto depthCopyDesc = CD3DX12_RESOURCE_DESC::Tex2D(DXGI_FORMAT_R32_TYPELESS, mClientWidth, mClientHeight, 1, 1);
        for (UINT i = 0; i < 2; ++i) {
            Check(md3dDevice->CreateCommittedResource(&depthHeapProps, D3D12_HEAP_FLAG_NONE, &depthCopyDesc,
                D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, nullptr, IID_PPV_ARGS(&mTerrainDepthCopy[i])),
                "Terrain depth copy creation failed.");
        }
        Check(md3dDevice->CreateCommittedResource(&depthHeapProps, D3D12_HEAP_FLAG_NONE, &depthCopyDesc,
            D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, nullptr, IID_PPV_ARGS(&mPrevVisibleDepth)),
            "Previous visible depth creation failed.");
        Check(md3dDevice->CreateCommittedResource(&depthHeapProps, D3D12_HEAP_FLAG_NONE, &depthDesc,
            D3D12_RESOURCE_STATE_DEPTH_WRITE, &depthClear, IID_PPV_ARGS(&mTerrainShadeDepth)),
            "Terrain shade depth creation failed.");
        const UINT dsvStep = md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_DSV);
        md3dDevice->CreateDepthStencilView(mTerrainShadeDepth.Get(), &depthView,
            CD3DX12_CPU_DESCRIPTOR_HANDLE(mDsvHeap->GetCPUDescriptorHandleForHeapStart(), 2, dsvStep));
        const auto histHdrDesc = CD3DX12_RESOURCE_DESC::Tex2D(HdrFormat, mClientWidth, mClientHeight, 1, 1);
        Check(md3dDevice->CreateCommittedResource(&hdrHeapProps, D3D12_HEAP_FLAG_NONE, &histHdrDesc,
            D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, nullptr, IID_PPV_ARGS(&mTerrainHistoryHdr)),
            "Terrain history HDR creation failed.");
        const auto histSunDesc = CD3DX12_RESOURCE_DESC::Tex2D(SunFormat, mClientWidth, mClientHeight, 1, 1);
        Check(md3dDevice->CreateCommittedResource(&hdrHeapProps, D3D12_HEAP_FLAG_NONE, &histSunDesc,
            D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, nullptr, IID_PPV_ARGS(&mTerrainHistorySun)),
            "Terrain history sun creation failed.");
        const auto metaDesc = CD3DX12_RESOURCE_DESC::Tex2D(DXGI_FORMAT_R16_FLOAT, mClientWidth, mClientHeight,
            1, 1, 1, 0, D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET);
        D3D12_CLEAR_VALUE metaClear = {};
        metaClear.Format = DXGI_FORMAT_R16_FLOAT;
        metaClear.Color[0] = -1.f; // Unclassified or moving shadow. See TerrainTemporalReproject.
        for (UINT i = 0; i < 2; ++i) {
            Check(md3dDevice->CreateCommittedResource(&hdrHeapProps, D3D12_HEAP_FLAG_NONE, &metaDesc,
                D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, &metaClear, IID_PPV_ARGS(&mTerrainHistoryMeta[i])),
                "Terrain temporal meta creation failed.");
            md3dDevice->CreateRenderTargetView(mTerrainHistoryMeta[i].Get(), nullptr,
                CD3DX12_CPU_DESCRIPTOR_HANDLE(mRtvHeap->GetCPUDescriptorHandleForHeapStart(), TerrainMetaRtv + i, mRtvDescriptorSize));
        }
        for (UINT read = 0; read < 2; ++read) {
            const UINT base = TerrainTemporalSrv + 7 * read;
            md3dDevice->CreateShaderResourceView(mDepthStencilBuffer.Get(), &depthSrv, cpuDescriptor(base + 0));
            md3dDevice->CreateShaderResourceView(mTerrainDepthCopy[1 - read].Get(), &depthSrv, cpuDescriptor(base + 1));
            md3dDevice->CreateShaderResourceView(mPrevVisibleDepth.Get(), &depthSrv, cpuDescriptor(base + 2));
            md3dDevice->CreateShaderResourceView(mTerrainDepthCopy[read].Get(), &depthSrv, cpuDescriptor(base + 3));
            md3dDevice->CreateShaderResourceView(mTerrainHistoryHdr.Get(), nullptr, cpuDescriptor(base + 4));
            md3dDevice->CreateShaderResourceView(mTerrainHistorySun.Get(), nullptr, cpuDescriptor(base + 5));
            md3dDevice->CreateShaderResourceView(mTerrainHistoryMeta[read].Get(), nullptr, cpuDescriptor(base + 6));
        }
    }
    if (mWaterSsrEnabled) {
        mWaterGuardWidth = UINT(std::ceil(mClientWidth * WaterGuardScaleX / WaterGuardStride));
        mWaterGuardHeight = UINT(std::ceil(mClientHeight * WaterGuardScaleY / WaterGuardStride));
        auto target = [&](ComPtr<ID3D12Resource>& texture, DXGI_FORMAT format, UINT slot, D3D12_RESOURCE_STATES state) {
            const auto desc = CD3DX12_RESOURCE_DESC::Tex2D(format, mWaterGuardWidth, mWaterGuardHeight,
                1, 1, 1, 0, D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET);
            D3D12_CLEAR_VALUE clear = {};
            clear.Format = format;
            Check(md3dDevice->CreateCommittedResource(&hdrHeapProps, D3D12_HEAP_FLAG_NONE, &desc, state, &clear,
                IID_PPV_ARGS(&texture)), "Water reflection target creation failed.");
            md3dDevice->CreateRenderTargetView(texture.Get(), nullptr,
                CD3DX12_CPU_DESCRIPTOR_HANDLE(mRtvHeap->GetCPUDescriptorHandleForHeapStart(), slot, mRtvDescriptorSize));
        };
        target(mWaterGuardColor, HdrFormat, WaterGuardRtv, D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        target(mWaterGuardSun, SunFormat, WaterGuardSunRtv, D3D12_RESOURCE_STATE_RENDER_TARGET);
        md3dDevice->CreateShaderResourceView(mWaterGuardColor.Get(), nullptr, cpuDescriptor(WaterGuardSrv));
        depthDesc.Width = mWaterGuardWidth;
        depthDesc.Height = mWaterGuardHeight;
        Check(md3dDevice->CreateCommittedResource(&depthHeapProps, D3D12_HEAP_FLAG_NONE, &depthDesc,
            D3D12_RESOURCE_STATE_DEPTH_WRITE, &depthClear, IID_PPV_ARGS(&mWaterGuardDepth)), "Water reflection depth creation failed.");
        md3dDevice->CreateDepthStencilView(mWaterGuardDepth.Get(), &depthView,
            CD3DX12_CPU_DESCRIPTOR_HANDLE(mDsvHeap->GetCPUDescriptorHandleForHeapStart(), 1,
                md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_DSV)));
    }

    for (UINT s = 0; s < InFlightCount; ++s)
        Check(md3dDevice->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT, IID_PPV_ARGS(&mCommandAllocators[s])),
            "Command allocator creation failed.");
    mCommandAllocator = mCommandAllocators[0];
    Check(md3dDevice->CreateCommandList(0, D3D12_COMMAND_LIST_TYPE_DIRECT, mCommandAllocator.Get(), nullptr,
        IID_PPV_ARGS(&mCommandList)), "Command list creation failed.");
    mCommandList->Close();

    Check(md3dDevice->CreateFence(0, D3D12_FENCE_FLAG_NONE, IID_PPV_ARGS(&mFence)), "Fence creation failed.");
    mFenceEvent = CreateEvent(nullptr, FALSE, FALSE, nullptr);

    // Root signatures. Graphics: frame constants, face vertices (SRV), atmosphere tables, the face vertices again for the
    // pixels' spline normals. Terrain compute: frame constants, face vertices (UAV).
    const CD3DX12_STATIC_SAMPLER_DESC linearClamp(0, D3D12_FILTER_MIN_MAG_MIP_LINEAR, D3D12_TEXTURE_ADDRESS_MODE_CLAMP,
        D3D12_TEXTURE_ADDRESS_MODE_CLAMP, D3D12_TEXTURE_ADDRESS_MODE_CLAMP);
    CD3DX12_DESCRIPTOR_RANGE lutRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 3, 1); // t1..t3
    const CD3DX12_DESCRIPTOR_RANGE materialRange[] = {
        CD3DX12_DESCRIPTOR_RANGE(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 2, 5),
        CD3DX12_DESCRIPTOR_RANGE(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 97, 0, GardenSrv - MaterialSrv)
    };
    const CD3DX12_STATIC_SAMPLER_DESC foliageShadowSampler(5,
        D3D12_FILTER_COMPARISON_MIN_MAG_LINEAR_MIP_POINT,
        D3D12_TEXTURE_ADDRESS_MODE_BORDER, D3D12_TEXTURE_ADDRESS_MODE_BORDER, D3D12_TEXTURE_ADDRESS_MODE_BORDER,
        0.0f, 1, D3D12_COMPARISON_FUNC_LESS_EQUAL, D3D12_STATIC_BORDER_COLOR_OPAQUE_WHITE,
        0.0f, D3D12_FLOAT32_MAX, D3D12_SHADER_VISIBILITY_PIXEL);
    const CD3DX12_STATIC_SAMPLER_DESC samplers[5] = { linearClamp,
        CD3DX12_STATIC_SAMPLER_DESC(1, D3D12_FILTER_ANISOTROPIC),
        CD3DX12_STATIC_SAMPLER_DESC(2, D3D12_FILTER_MIN_MAG_MIP_LINEAR),
        CD3DX12_STATIC_SAMPLER_DESC(4, D3D12_FILTER_MIN_MAG_MIP_LINEAR, D3D12_TEXTURE_ADDRESS_MODE_CLAMP,
            D3D12_TEXTURE_ADDRESS_MODE_CLAMP, D3D12_TEXTURE_ADDRESS_MODE_CLAMP), // s4: erosion's climate
        foliageShadowSampler }; // s5: 2-cascade foliage & boulder shadow PCF
    const CD3DX12_DESCRIPTOR_RANGE oceanRange[2]={CD3DX12_DESCRIPTOR_RANGE(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,6,11),
        CD3DX12_DESCRIPTOR_RANGE(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,98,0,Ocean::SurfDescriptor)}; // and the surf's surface
    CD3DX12_DESCRIPTOR_RANGE planetMapRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 29);
    CD3DX12_DESCRIPTOR_RANGE shipSunRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 2, 44); // the ship's map towards the sun, then its parked twin's
    // The tectonic map and its views (Tectonics.hlsli), the climate map (Climate.hlsli), the volcanoes and their index
    // (Volcanoes.hlsli), and the erosion map (Erosion.hlsli): t18..t23.
    // The courses built at startup follow them in the same table (Erosion.hlsli, ErosionCourseRecord): t60.
    const CD3DX12_DESCRIPTOR_RANGE tectonicRanges[2] = { CD3DX12_DESCRIPTOR_RANGE(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 6, 18),
                                                         CD3DX12_DESCRIPTOR_RANGE(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 2, 60) };
    CD3DX12_DESCRIPTOR_RANGE citySunRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,53);
    CD3DX12_DESCRIPTOR_RANGE charSunRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,54);
    CD3DX12_DESCRIPTOR_RANGE foliageSunRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,2,55);
    CD3DX12_DESCRIPTOR_RANGE slopeLutRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 58);
    CD3DX12_ROOT_PARAMETER params[21];
    params[0].InitAsConstantBufferView(0);
    params[1].InitAsShaderResourceView(0, 0, D3D12_SHADER_VISIBILITY_VERTEX);
    params[2].InitAsDescriptorTable(1, &lutRange, D3D12_SHADER_VISIBILITY_PIXEL);
    params[3].InitAsShaderResourceView(4, 0, D3D12_SHADER_VISIBILITY_PIXEL);
    params[4].InitAsDescriptorTable(_countof(materialRange), materialRange); // terrain height and surface shading
    params[5].InitAsShaderResourceView(7, 0, D3D12_SHADER_VISIBILITY_ALL); // the fine grid's normals, or TuftPrepData for tufts
    params[6].InitAsShaderResourceView(8, 0, D3D12_SHADER_VISIBILITY_VERTEX); // the objects' shapes
    params[7].InitAsDescriptorTable(1, &planetMapRange);
    params[8].InitAsConstantBufferView(1);
    params[9].InitAsDescriptorTable(2,oceanRange);
    params[10].InitAsDescriptorTable(1, &shipSunRange, D3D12_SHADER_VISIBILITY_PIXEL);
    params[11].InitAsDescriptorTable(2, tectonicRanges);
    params[12].InitAsShaderResourceView(52, 0, D3D12_SHADER_VISIBILITY_PIXEL); // the screen relief
    params[13].InitAsDescriptorTable(1,&citySunRange,D3D12_SHADER_VISIBILITY_PIXEL);
    params[14].InitAsDescriptorTable(1,&charSunRange,D3D12_SHADER_VISIBILITY_PIXEL);
    params[15].InitAsDescriptorTable(1,&foliageSunRange,D3D12_SHADER_VISIBILITY_PIXEL);
    params[16].InitAsConstants(4,2,0,D3D12_SHADER_VISIBILITY_VERTEX); // shadow cascade index for ObjectShadow.hlsl
    params[17].InitAsShaderResourceView(57, 0, D3D12_SHADER_VISIBILITY_ALL); // compact 16-byte splinePos or tuftIds
    params[18].InitAsDescriptorTable(1, &slopeLutRange, D3D12_SHADER_VISIBILITY_PIXEL); // t58: slopeLut
    CD3DX12_DESCRIPTOR_RANGE nearCitySunRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,62);
    params[19].InitAsDescriptorTable(1,&nearCitySunRange,D3D12_SHADER_VISIBILITY_PIXEL);
    params[20].InitAsConstantBufferView(6,0,D3D12_SHADER_VISIBILITY_PIXEL);
    mRootSignature = CreateRootSignature(md3dDevice.Get(), CD3DX12_ROOT_SIGNATURE_DESC(_countof(params), params, 5, samplers));
#if TERRAIN_FOLD_REVIEW
    params[19].InitAsShaderResourceView(96,0,D3D12_SHADER_VISIBILITY_DOMAIN);
    params[20].InitAsConstantBufferView(3,0,D3D12_SHADER_VISIBILITY_DOMAIN);
    mFoldGraphicsRoot=CreateRootSignature(md3dDevice.Get(),CD3DX12_ROOT_SIGNATURE_DESC(_countof(params),params,5,samplers));
#endif
    // Terrain compute: frame constants, u0 verts, tectonics, u1 height sidecar, u2 shadow/ground sidecar, u3 splinePos, b1 MeshShift, u4 cacheState, u5 placement sidecar.
    CD3DX12_ROOT_PARAMETER terrainComputeParams[9];
    terrainComputeParams[0].InitAsConstantBufferView(0);
    terrainComputeParams[1].InitAsUnorderedAccessView(0);
    terrainComputeParams[2].InitAsDescriptorTable(2, tectonicRanges);
    terrainComputeParams[3].InitAsUnorderedAccessView(1);
    terrainComputeParams[4].InitAsUnorderedAccessView(2);
    terrainComputeParams[5].InitAsUnorderedAccessView(3);
    terrainComputeParams[6].InitAsConstants(4, 1);
    terrainComputeParams[7].InitAsUnorderedAccessView(4);
    terrainComputeParams[8].InitAsUnorderedAccessView(5);
    mComputeRootSignature = CreateRootSignature(md3dDevice.Get(), CD3DX12_ROOT_SIGNATURE_DESC(9, terrainComputeParams, 1, &samplers[3]));
    CD3DX12_ROOT_PARAMETER computeParams[5];
    computeParams[0].InitAsConstantBufferView(0);
    computeParams[1].InitAsUnorderedAccessView(0);
    computeParams[2].InitAsDescriptorTable(2, tectonicRanges);
    computeParams[3].InitAsConstantBufferView(3);
    computeParams[4].InitAsShaderResourceView(96);
    // Both the flight chart and the optional fold pass supply a structured probe buffer at t96.
    mTerrainProbeRoot=CreateRootSignature(md3dDevice.Get(),CD3DX12_ROOT_SIGNATURE_DESC(_countof(computeParams),computeParams,1,&samplers[3]));
    CD3DX12_ROOT_PARAMETER screenParams[8];
    screenParams[0].InitAsConstantBufferView(0);
    screenParams[1].InitAsUnorderedAccessView(0);
    screenParams[2].InitAsDescriptorTable(2, tectonicRanges);
    screenParams[3].InitAsUnorderedAccessView(1);
    screenParams[4].InitAsConstants(1, 1);
    for (UINT i = 0; i != 3; ++i) screenParams[5 + i].InitAsUnorderedAccessView(2 + i); // the wide queries (ScreenRiverTasks.hlsli)
    mScreenRootSignature = CreateRootSignature(md3dDevice.Get(), CD3DX12_ROOT_SIGNATURE_DESC(8, screenParams, 1, &samplers[3]));
    // Fine grid normals: frame constants, the grid's positions (SRV), its normals (UAV). Its positions use the
    // terrain compute's signature.
    CD3DX12_ROOT_PARAMETER fineParams[3];
    fineParams[0].InitAsConstantBufferView(0);
    fineParams[1].InitAsShaderResourceView(0);
    fineParams[2].InitAsUnorderedAccessView(0);
    mFineRootSignature = CreateRootSignature(md3dDevice.Get(), CD3DX12_ROOT_SIGNATURE_DESC(3, fineParams));
    // Objects' placement, both passes: frame constants, the mesh as drawn (SRV), instances and counters (UAVs), the
    // materials and their sampler, the placement's constants; the candidates' list and the second pass's dispatch, written
    // by the first (UAVs), read by the second (SRVs).
    CD3DX12_ROOT_PARAMETER objectParams[21];
    objectParams[0].InitAsConstantBufferView(0);
    objectParams[1].InitAsShaderResourceView(0);
    objectParams[2].InitAsUnorderedAccessView(0);
    objectParams[3].InitAsUnorderedAccessView(1);
    objectParams[4].InitAsDescriptorTable(_countof(materialRange), materialRange);
    objectParams[5].InitAsConstants(sizeof(PlacementConstants) / 4, 1);
    objectParams[6].InitAsUnorderedAccessView(2);
    objectParams[7].InitAsUnorderedAccessView(3);
    objectParams[8].InitAsShaderResourceView(1);
    objectParams[9].InitAsShaderResourceView(2);
    objectParams[10].InitAsDescriptorTable(1, &planetMapRange); // the plants' exposure (Vegetation.hlsli)
    for (UINT i = 0; i < 4; ++i) objectParams[11 + i].InitAsUnorderedAccessView(4 + i); // stable plant scratch
    for (UINT i = 0; i < 3; ++i) objectParams[15 + i].InitAsUnorderedAccessView(8 + i); // the plant tiles' kept ground (PlanetPlantPlacement)
    objectParams[18].InitAsDescriptorTable(2, tectonicRanges); // the relief's tectonic map, for the exact ground
#if TERRAIN_FOLD_REVIEW
    CD3DX12_DESCRIPTOR_RANGE foldRanges[2];
    foldRanges[0].Init(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 96, 0, 0); // t96: mFoldAtlas at FoldSrv
    foldRanges[1].Init(D3D12_DESCRIPTOR_RANGE_TYPE_CBV, 1, 3, 0, 1);  // b3: mFoldGridBuffer at FoldCbv
    objectParams[19].InitAsDescriptorTable(2, foldRanges);
    objectParams[20].InitAsShaderResourceView(3);
    const UINT objectParamCount = 21;
#else
    objectParams[19].InitAsShaderResourceView(3);
    const UINT objectParamCount = 20;
#endif
    const CD3DX12_STATIC_SAMPLER_DESC objectSamplers[2] = { samplers[1], samplers[3] };
    mObjectRootSignature = CreateRootSignature(md3dDevice.Get(), CD3DX12_ROOT_SIGNATURE_DESC(objectParamCount, objectParams, 2, objectSamplers));
    // The atmosphere pass, full screen: frame constants, HDR and atmosphere tables, the relief shadow mesh, the terrain's
    // sunlit part, the clouds' frame (b1) and textures, the planet map, then the cloud temporal pass's images.
    CD3DX12_DESCRIPTOR_RANGE postRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 4, 0); // t0..t3
    CD3DX12_DESCRIPTOR_RANGE sunRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 17); // t17
    CD3DX12_DESCRIPTOR_RANGE cloudRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 4, 24); // t24..t27
    CD3DX12_DESCRIPTOR_RANGE temporalRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 7, 44); // t44..t50
    CD3DX12_DESCRIPTOR_RANGE postClimateRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 20); // t20: local valley mist climate
    CD3DX12_ROOT_PARAMETER postParams[13];
    postParams[0].InitAsConstantBufferView(0);
    postParams[1].InitAsDescriptorTable(1, &postRange, D3D12_SHADER_VISIBILITY_PIXEL);
    postParams[2].InitAsShaderResourceView(9, 0, D3D12_SHADER_VISIBILITY_PIXEL);
    postParams[3].InitAsDescriptorTable(1, &sunRange, D3D12_SHADER_VISIBILITY_PIXEL);
    postParams[4].InitAsConstantBufferView(1, 0, D3D12_SHADER_VISIBILITY_PIXEL);
    postParams[5].InitAsDescriptorTable(1, &cloudRange, D3D12_SHADER_VISIBILITY_PIXEL);
    postParams[6].InitAsDescriptorTable(1, &planetMapRange, D3D12_SHADER_VISIBILITY_PIXEL);
    postParams[7].InitAsDescriptorTable(1, &temporalRange, D3D12_SHADER_VISIBILITY_PIXEL);
    postParams[8].InitAsDescriptorTable(1, &postClimateRange, D3D12_SHADER_VISIBILITY_PIXEL);
    postParams[9].InitAsUnorderedAccessView(0, 0, D3D12_SHADER_VISIBILITY_PIXEL);  // u0: cloudFallbackList
    postParams[10].InitAsUnorderedAccessView(1, 0, D3D12_SHADER_VISIBILITY_PIXEL); // u1: cloudFallbackArgs
    postParams[11].InitAsShaderResourceView(55, 0, D3D12_SHADER_VISIBILITY_VERTEX); // t55: cloudFallbackList (VS)
    postParams[12].InitAsConstants(2, 2, 0, D3D12_SHADER_VISIBILITY_VERTEX);       // b2: invScreenSize (VS)
    const CD3DX12_STATIC_SAMPLER_DESC postSamplers[3] = {
        linearClamp, CD3DX12_STATIC_SAMPLER_DESC(2, D3D12_FILTER_MIN_MAG_MIP_LINEAR),
        CD3DX12_STATIC_SAMPLER_DESC(3, D3D12_FILTER_MIN_MAG_MIP_LINEAR, D3D12_TEXTURE_ADDRESS_MODE_WRAP,
            D3D12_TEXTURE_ADDRESS_MODE_CLAMP, D3D12_TEXTURE_ADDRESS_MODE_CLAMP) };
    mPostRootSignature = CreateRootSignature(md3dDevice.Get(), CD3DX12_ROOT_SIGNATURE_DESC(13, postParams, 3, postSamplers));
    // Temporal smoothing and tone map: frame constants, the composite image, the previous result, the atmosphere
    // tables (the exposure's daylight).
    CD3DX12_DESCRIPTOR_RANGE compositeRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 0), historyRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 4),
        glassRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 5);
    CD3DX12_DESCRIPTOR_RANGE celestialRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 2, 6), glareRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 8),
        adaptationRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 9), velocityRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 10);
    CD3DX12_DESCRIPTOR_RANGE visorEnvRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 11);
    CD3DX12_DESCRIPTOR_RANGE visorWaterRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 3, 12);
    CD3DX12_ROOT_PARAMETER resolveParams[16];
    resolveParams[0].InitAsConstantBufferView(0);
    resolveParams[1].InitAsDescriptorTable(1, &compositeRange, D3D12_SHADER_VISIBILITY_PIXEL);
    resolveParams[2].InitAsDescriptorTable(1, &historyRange, D3D12_SHADER_VISIBILITY_PIXEL);
    resolveParams[3].InitAsDescriptorTable(1, &lutRange, D3D12_SHADER_VISIBILITY_PIXEL);
    resolveParams[4].InitAsDescriptorTable(1, &glassRange, D3D12_SHADER_VISIBILITY_PIXEL); // the ship's glass (Ship.h)
    resolveParams[5].InitAsDescriptorTable(1, &celestialRange, D3D12_SHADER_VISIBILITY_PIXEL);
    resolveParams[6].InitAsDescriptorTable(1, &glareRange, D3D12_SHADER_VISIBILITY_PIXEL); // the summed glare (Glare.h)
    resolveParams[7].InitAsDescriptorTable(1, &adaptationRange, D3D12_SHADER_VISIBILITY_PIXEL); // local adaptation
    resolveParams[8].InitAsConstants(sizeof(WeatherVisualFrame) / sizeof(float), 1); // local weather and visor
    resolveParams[9].InitAsDescriptorTable(1, &sunRange, D3D12_SHADER_VISIBILITY_PIXEL); // opaque ship coverage
    resolveParams[10].InitAsShaderResourceView(60, 0, D3D12_SHADER_VISIBILITY_PIXEL);
    resolveParams[11].InitAsDescriptorTable(1, &velocityRange, D3D12_SHADER_VISIBILITY_PIXEL); // dynamic character TAA velocity
    resolveParams[12].InitAsDescriptorTable(1, &visorEnvRange, D3D12_SHADER_VISIBILITY_PIXEL);
    resolveParams[13].InitAsConstants(4, 2, 0, D3D12_SHADER_VISIBILITY_PIXEL);
    resolveParams[14].InitAsDescriptorTable(1, &visorWaterRange, D3D12_SHADER_VISIBILITY_PIXEL);
    resolveParams[15].InitAsShaderResourceView(61, 0, D3D12_SHADER_VISIBILITY_VERTEX); // local weather cover
    mResolveRootSignature = CreateRootSignature(md3dDevice.Get(), CD3DX12_ROOT_SIGNATURE_DESC(_countof(resolveParams), resolveParams, 1, &linearClamp));
    CD3DX12_DESCRIPTOR_RANGE skyTransportRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 4);
    CD3DX12_DESCRIPTOR_RANGE lunarRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,8);
    CD3DX12_DESCRIPTOR_RANGE distantPlanetRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,29),distantClimateRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,20);
    CD3DX12_DESCRIPTOR_RANGE galaxyCubeRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 5);
    CD3DX12_ROOT_PARAMETER celestialParams[8];
    celestialParams[0].InitAsConstantBufferView(0);
    celestialParams[1].InitAsDescriptorTable(1, &compositeRange);
    celestialParams[2].InitAsDescriptorTable(1, &skyTransportRange);
    celestialParams[3].InitAsDescriptorTable(1,&lunarRange,D3D12_SHADER_VISIBILITY_PIXEL);
    celestialParams[4].InitAsConstants(2,4,0,D3D12_SHADER_VISIBILITY_PIXEL);
    celestialParams[5].InitAsDescriptorTable(1,&distantPlanetRange,D3D12_SHADER_VISIBILITY_PIXEL);
    celestialParams[6].InitAsDescriptorTable(1,&distantClimateRange,D3D12_SHADER_VISIBILITY_PIXEL);
    celestialParams[7].InitAsDescriptorTable(1,&galaxyCubeRange,D3D12_SHADER_VISIBILITY_PIXEL);
    const CD3DX12_STATIC_SAMPLER_DESC lunarSampler(0,D3D12_FILTER_MIN_MAG_MIP_LINEAR,
        D3D12_TEXTURE_ADDRESS_MODE_WRAP,D3D12_TEXTURE_ADDRESS_MODE_CLAMP,D3D12_TEXTURE_ADDRESS_MODE_CLAMP);
    mCelestialRoot = CreateRootSignature(md3dDevice.Get(), CD3DX12_ROOT_SIGNATURE_DESC(8, celestialParams, 1, &lunarSampler));
    // Atmosphere tables: the ones already computed, and the three outputs.
    CD3DX12_DESCRIPTOR_RANGE lutUavRange(D3D12_DESCRIPTOR_RANGE_TYPE_UAV, 3, 0); // u0..u2
    CD3DX12_ROOT_PARAMETER lutParams[2];
    lutParams[0].InitAsDescriptorTable(1, &lutRange);
    lutParams[1].InitAsDescriptorTable(1, &lutUavRange);
    ComPtr<ID3D12RootSignature> lutRootSignature =
        CreateRootSignature(md3dDevice.Get(), CD3DX12_ROOT_SIGNATURE_DESC(2, lutParams, 1, &linearClamp));
    // Material generator: the mip and its size, the mip's two arrays, the previous mip's two arrays.
    CD3DX12_DESCRIPTOR_RANGE materialOutRange(D3D12_DESCRIPTOR_RANGE_TYPE_UAV, 2, 0); // u0, u1
    CD3DX12_DESCRIPTOR_RANGE materialInRange(D3D12_DESCRIPTOR_RANGE_TYPE_UAV, 2, 2);  // u2, u3
    CD3DX12_ROOT_PARAMETER generatorParams[3];
    generatorParams[0].InitAsConstants(2, 0);
    generatorParams[1].InitAsDescriptorTable(1, &materialOutRange);
    generatorParams[2].InitAsDescriptorTable(1, &materialInRange);
    ComPtr<ID3D12RootSignature> generatorRootSignature =
        CreateRootSignature(md3dDevice.Get(), CD3DX12_ROOT_SIGNATURE_DESC(3, generatorParams));

    // Pipelines. No input layout: the vertex shader reads the face vertices by SV_VertexID.
    ComPtr<ID3DBlob> vs = LoadShader(L"VertexShader.cso");
    ComPtr<ID3DBlob> ps = LoadShader(L"PixelShader.cso");
    ComPtr<ID3DBlob> cs = LoadShader(L"TerrainCompute.cso");

    D3D12_GRAPHICS_PIPELINE_STATE_DESC psoDesc = {};
    psoDesc.pRootSignature = mRootSignature.Get();
    psoDesc.VS = CD3DX12_SHADER_BYTECODE(vs.Get());
    psoDesc.PS = CD3DX12_SHADER_BYTECODE(ps.Get());
    psoDesc.RasterizerState = CD3DX12_RASTERIZER_DESC(D3D12_DEFAULT);
    psoDesc.RasterizerState.CullMode = D3D12_CULL_MODE_NONE;
    psoDesc.BlendState = CD3DX12_BLEND_DESC(D3D12_DEFAULT);
    psoDesc.DepthStencilState = CD3DX12_DEPTH_STENCIL_DESC(D3D12_DEFAULT);
    psoDesc.DepthStencilState.DepthFunc = D3D12_COMPARISON_FUNC_GREATER; // reversed Z
    psoDesc.SampleMask = UINT_MAX;
    psoDesc.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
    psoDesc.NumRenderTargets = 2;
    psoDesc.RTVFormats[0] = HdrFormat;
    psoDesc.RTVFormats[1] = SunFormat; // the sunlit part, for the clouds' shade
    psoDesc.DSVFormat = DXGI_FORMAT_D32_FLOAT;
    psoDesc.SampleDesc.Count = 1;
    if (mWaterSsrEnabled) {
        auto guard = psoDesc;
        const auto guardVs = LoadShader(L"WaterGuardTerrainVS.cso"), guardPs = LoadShader(L"WaterGuardTerrainPS.cso");
        guard.VS = CD3DX12_SHADER_BYTECODE(guardVs.Get());
        guard.PS = CD3DX12_SHADER_BYTECODE(guardPs.Get());
        Check(md3dDevice->CreateGraphicsPipelineState(&guard, IID_PPV_ARGS(&mWaterGuardTerrainPso)),
            "Water reflection terrain pipeline failed.");
    }
    // The terrain's costly pixels run once per pixel it shows (docs/optimisation.md, round 2): its depth first, with the
    // same vertex shader, then its colour after the plants, on the depth it wrote, not over itself nor under the plants.
    {
        ComPtr<ID3DBlob> depthVs = LoadShader(L"VertexShaderDepth.cso");
        D3D12_GRAPHICS_PIPELINE_STATE_DESC depthDesc = psoDesc;
        depthDesc.PS = {};
        depthDesc.NumRenderTargets = 0;
        depthDesc.RTVFormats[0] = depthDesc.RTVFormats[1] = DXGI_FORMAT_UNKNOWN;
        D3D12_GRAPHICS_PIPELINE_STATE_DESC plainDepthDesc = depthDesc;
        plainDepthDesc.VS = CD3DX12_SHADER_BYTECODE(depthVs.Get());
        Check(md3dDevice->CreateGraphicsPipelineState(&plainDepthDesc, IID_PPV_ARGS(&mTerrainDepthPSO)), "Terrain depth PSO creation failed.");
        D3D12_GRAPHICS_PIPELINE_STATE_DESC shadeDesc = psoDesc;
        shadeDesc.DepthStencilState.DepthFunc = D3D12_COMPARISON_FUNC_EQUAL;
        shadeDesc.DepthStencilState.DepthWriteMask = D3D12_DEPTH_WRITE_MASK_ZERO;
        Check(md3dDevice->CreateGraphicsPipelineState(&shadeDesc, IID_PPV_ARGS(&mTerrainShadePSO)), "Terrain shade PSO creation failed.");
        ComPtr<ID3DBlob> screenPs = LoadShader(L"PixelShaderScreen.cso");
        shadeDesc.PS = CD3DX12_SHADER_BYTECODE(screenPs.Get());
        Check(md3dDevice->CreateGraphicsPipelineState(&shadeDesc, IID_PPV_ARGS(&mTerrainShadeScreenPSO)),
            "Terrain screen shade PSO creation failed.");
        ComPtr<ID3DBlob> farPs = LoadShader(L"PixelShaderFar.cso");
        shadeDesc.PS = CD3DX12_SHADER_BYTECODE(farPs.Get());
        Check(md3dDevice->CreateGraphicsPipelineState(&shadeDesc, IID_PPV_ARGS(&mTerrainShadeFarPSO)),
            "Terrain far shade PSO creation failed.");
        ComPtr<ID3DBlob> midPs = LoadShader(L"PixelShaderMid.cso");
        shadeDesc.PS = CD3DX12_SHADER_BYTECODE(midPs.Get());
        Check(md3dDevice->CreateGraphicsPipelineState(&shadeDesc, IID_PPV_ARGS(&mTerrainShadeMidPSO)),
            "Terrain mid shade PSO creation failed.");
        ComPtr<ID3DBlob> dryPs = LoadShader(L"PixelShaderDry.cso");
        shadeDesc.PS = CD3DX12_SHADER_BYTECODE(dryPs.Get());
        Check(md3dDevice->CreateGraphicsPipelineState(&shadeDesc, IID_PPV_ARGS(&mTerrainShadeDryPSO)),
            "Terrain dry shade PSO creation failed.");
        ComPtr<ID3DBlob> dryNearPs = LoadShader(L"PixelShaderDryNear.cso"), dryScreenPs = LoadShader(L"PixelShaderDryScreen.cso");
        shadeDesc.PS = CD3DX12_SHADER_BYTECODE(dryNearPs.Get());
        Check(md3dDevice->CreateGraphicsPipelineState(&shadeDesc, IID_PPV_ARGS(&mTerrainShadeDryNearPSO)),
            "Terrain dry near shade PSO creation failed.");
        shadeDesc.PS = CD3DX12_SHADER_BYTECODE(dryScreenPs.Get());
        Check(md3dDevice->CreateGraphicsPipelineState(&shadeDesc, IID_PPV_ARGS(&mTerrainShadeDryScreenPSO)),
            "Terrain dry screen shade PSO creation failed.");
        ComPtr<ID3DBlob> nearPs = LoadShader(L"PixelShaderNear.cso"), screenNearPs = LoadShader(L"PixelShaderScreenNear.cso");
        shadeDesc.PS = CD3DX12_SHADER_BYTECODE(nearPs.Get());
        Check(md3dDevice->CreateGraphicsPipelineState(&shadeDesc, IID_PPV_ARGS(&mTerrainShadeNearPSO)),
            "Terrain near shade PSO creation failed.");
        shadeDesc.PS = CD3DX12_SHADER_BYTECODE(screenNearPs.Get());
        Check(md3dDevice->CreateGraphicsPipelineState(&shadeDesc, IID_PPV_ARGS(&mTerrainShadeScreenNearPSO)),
            "Terrain screen near shade PSO creation failed.");
#if TERRAIN_CORNICE_RADIAL || TERRAIN_FOLD_REVIEW
        const auto hull = LoadShader(L"TerrainCorniceHull.cso"), domain = LoadShader(L"TerrainCorniceDomain.cso");
        const auto cornicePipeline = [&](D3D12_GRAPHICS_PIPELINE_STATE_DESC desc, ComPtr<ID3D12PipelineState>& state) {
#if TERRAIN_FOLD_REVIEW
            desc.pRootSignature=mFoldGraphicsRoot.Get();
#endif
            desc.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_PATCH;
            desc.HS = CD3DX12_SHADER_BYTECODE(hull.Get());
            desc.DS = CD3DX12_SHADER_BYTECODE(domain.Get());
            Check(md3dDevice->CreateGraphicsPipelineState(&desc, IID_PPV_ARGS(&state)), "Terrain cornice PSO creation failed.");
        };
        cornicePipeline(depthDesc, mCorniceDepthPSO);
        cornicePipeline(shadeDesc, mCorniceScreenNearPSO);
        shadeDesc.PS = CD3DX12_SHADER_BYTECODE(nearPs.Get());
        cornicePipeline(shadeDesc, mCorniceNearPSO);
        shadeDesc.PS = CD3DX12_SHADER_BYTECODE(screenPs.Get());
        cornicePipeline(shadeDesc, mCorniceScreenPSO);
        shadeDesc.PS = CD3DX12_SHADER_BYTECODE(ps.Get());
        cornicePipeline(shadeDesc, mCorniceShadePSO);
        auto wire = psoDesc;
        wire.RasterizerState.FillMode = D3D12_FILL_MODE_WIREFRAME;
        cornicePipeline(wire, mCorniceWirePSO);
#endif
    }
    { // Same topology, resources and depth/shading schedule; only the physical surface program differs.
        auto lunar=psoDesc;
        const auto av=LoadShader(L"AirlessVertex.cso"),ap=LoadShader(L"AirlessPixel.cso");
        lunar.VS=CD3DX12_SHADER_BYTECODE(av.Get());lunar.PS=CD3DX12_SHADER_BYTECODE(ap.Get());
        lunar.DepthStencilState.DepthFunc=D3D12_COMPARISON_FUNC_EQUAL;lunar.DepthStencilState.DepthWriteMask=D3D12_DEPTH_WRITE_MASK_ZERO;
        Check(md3dDevice->CreateGraphicsPipelineState(&lunar,IID_PPV_ARGS(&mAirlessShadePSO)),"Impact surface shading failed.");
        lunar.DepthStencilState=psoDesc.DepthStencilState;lunar.RasterizerState.FillMode=D3D12_FILL_MODE_WIREFRAME;
        Check(md3dDevice->CreateGraphicsPipelineState(&lunar,IID_PPV_ARGS(&mAirlessWirePSO)),"Impact wireframe failed.");
        lunar.RasterizerState.FillMode=D3D12_FILL_MODE_SOLID;lunar.PS={};lunar.NumRenderTargets=0;
        lunar.RTVFormats[0]=lunar.RTVFormats[1]=DXGI_FORMAT_UNKNOWN;
        ComPtr<ID3DBlob> airlessDepthVs = LoadShader(L"VertexShaderDepth.cso");
        lunar.VS = CD3DX12_SHADER_BYTECODE(airlessDepthVs.Get());
        Check(md3dDevice->CreateGraphicsPipelineState(&lunar,IID_PPV_ARGS(&mAirlessDepthPSO)),"Impact surface depth failed.");
    }
    {
        auto wire = psoDesc;
        ComPtr<ID3DBlob> wirePs = LoadShader(L"PixelShaderWire.cso");
        wire.PS = CD3DX12_SHADER_BYTECODE(wirePs.Get());
        wire.RasterizerState.FillMode = D3D12_FILL_MODE_WIREFRAME;
        Check(md3dDevice->CreateGraphicsPipelineState(&wire, IID_PPV_ARGS(&mWirePSO)), "Wireframe PSO creation failed.");
    }
    // The objects: the terrain's signature, their instances in place of its vertices (t0), their shapes at t8.
    ComPtr<ID3DBlob> objectVs = LoadShader(L"ObjectVertex.cso"), objectPs = LoadShader(L"ObjectPixel.cso");
    psoDesc.RasterizerState.FillMode = D3D12_FILL_MODE_SOLID;
    psoDesc.VS = CD3DX12_SHADER_BYTECODE(objectVs.Get());
    psoDesc.PS = CD3DX12_SHADER_BYTECODE(objectPs.Get());
    Check(md3dDevice->CreateGraphicsPipelineState(&psoDesc, IID_PPV_ARGS(&mObjectPSO)), "Object PSO creation failed.");
    {
        const auto shader=LoadShader(L"AirlessObjectPixel.cso");auto objects=psoDesc;
        objects.PS=CD3DX12_SHADER_BYTECODE(shader.Get());
        Check(md3dDevice->CreateGraphicsPipelineState(&objects,IID_PPV_ARGS(&mAirlessObjectPSO)),"Impact debris shading failed.");
    }
    ComPtr<ID3DBlob> tuftVs = LoadShader(L"TuftVertex.cso"), tuftPs = LoadShader(L"TuftPixel.cso");
    psoDesc.VS = CD3DX12_SHADER_BYTECODE(tuftVs.Get());
    psoDesc.PS = CD3DX12_SHADER_BYTECODE(tuftPs.Get());
    Check(md3dDevice->CreateGraphicsPipelineState(&psoDesc, IID_PPV_ARGS(&mTuftPSO)), "Tuft PSO creation failed.");
    {
        const auto vs = LoadShader(L"DeadwoodVertex.cso"), ps = LoadShader(L"DeadwoodPixel.cso");
        auto wood = psoDesc;
        wood.VS = CD3DX12_SHADER_BYTECODE(vs.Get());
        wood.PS = CD3DX12_SHADER_BYTECODE(ps.Get());
        Check(md3dDevice->CreateGraphicsPipelineState(&wood, IID_PPV_ARGS(&mDeadwoodPSO)), "Deadwood PSO creation failed.");
    }
    {
        const auto vs = LoadShader(L"OutcropVertex.cso"), ps = LoadShader(L"OutcropPixel.cso");
        auto outcrop = psoDesc;
        outcrop.VS = CD3DX12_SHADER_BYTECODE(vs.Get());
        outcrop.PS = CD3DX12_SHADER_BYTECODE(ps.Get());
        // Watertight Surface Nets monoliths have verified outward CW winding: cull back faces cleanly.
        outcrop.RasterizerState.CullMode = D3D12_CULL_MODE_BACK;
        Check(md3dDevice->CreateGraphicsPipelineState(&outcrop, IID_PPV_ARGS(&mOutcropPSO)), "Outcrop PSO creation failed.");
    }
    {
        ComPtr<ID3DBlob> objShadowVs = LoadShader(L"ObjectShadow.cso");
        D3D12_GRAPHICS_PIPELINE_STATE_DESC s = psoDesc;
        s.VS = CD3DX12_SHADER_BYTECODE(objShadowVs.Get());
        s.PS = {};
        s.NumRenderTargets = 0;
        s.RTVFormats[0] = s.RTVFormats[1] = DXGI_FORMAT_UNKNOWN;
        s.DepthStencilState.DepthFunc = D3D12_COMPARISON_FUNC_LESS;
        s.RasterizerState.DepthBias = 90;
        s.RasterizerState.SlopeScaledDepthBias = 1.4f;
        s.RasterizerState.DepthClipEnable = FALSE;
        Check(md3dDevice->CreateGraphicsPipelineState(&s, IID_PPV_ARGS(&mObjectShadowPSO)), "Object shadow PSO creation failed.");
        const auto woodShadow = LoadShader(L"DeadwoodShadow.cso");
        s.VS = CD3DX12_SHADER_BYTECODE(woodShadow.Get());
        Check(md3dDevice->CreateGraphicsPipelineState(&s, IID_PPV_ARGS(&mDeadwoodShadowPSO)), "Deadwood shadow PSO creation failed.");
        const auto outcropShadow = LoadShader(L"OutcropShadow.cso");
        s.VS = CD3DX12_SHADER_BYTECODE(outcropShadow.Get());
        // Closed manifold monoliths cast shadows from back faces only -> eliminates front-face self-shadow acne & stripes!
        s.RasterizerState.CullMode = D3D12_CULL_MODE_FRONT;
        s.RasterizerState.DepthBias = 140;
        s.RasterizerState.SlopeScaledDepthBias = 1.6f;
        Check(md3dDevice->CreateGraphicsPipelineState(&s, IID_PPV_ARGS(&mOutcropShadowPSO)), "Outcrop shadow PSO creation failed.");
    }
    // Stateless GPU ambient micro-life & soft-depth ground-hugging aeolian surface transport.
    {
        CD3DX12_DESCRIPTOR_RANGE ambLut(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 3, 1);
        CD3DX12_DESCRIPTOR_RANGE ambMap(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 29);
        CD3DX12_DESCRIPTOR_RANGE ambClim(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 20);
        CD3DX12_DESCRIPTOR_RANGE ambShad(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 55);
        CD3DX12_DESCRIPTOR_RANGE ambDepth(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 53);
        CD3DX12_ROOT_PARAMETER ambParams[9];
        ambParams[0].InitAsConstantBufferView(0);
        ambParams[1].InitAsShaderResourceView(0); // face vertex mesh
        ambParams[2].InitAsDescriptorTable(1, &ambLut);
        ambParams[3].InitAsDescriptorTable(1, &ambMap);
        ambParams[4].InitAsDescriptorTable(1, &ambClim);
        ambParams[5].InitAsDescriptorTable(1, &ambShad);
        ambParams[6].InitAsConstants(5, 1); // ambientWeather (4 floats) + particleBase (1 uint)
        ambParams[7].InitAsDescriptorTable(1, &ambDepth, D3D12_SHADER_VISIBILITY_PIXEL); // scene depth SRV for soft particles
        ambParams[8].InitAsShaderResourceView(54); // world-space Lagrangian downwash pool, or the surf's sums
        const CD3DX12_STATIC_SAMPLER_DESC ambSamplers[2] = {
            linearClamp,
            CD3DX12_STATIC_SAMPLER_DESC(5, D3D12_FILTER_COMPARISON_MIN_MAG_LINEAR_MIP_POINT,
                D3D12_TEXTURE_ADDRESS_MODE_BORDER, D3D12_TEXTURE_ADDRESS_MODE_BORDER, D3D12_TEXTURE_ADDRESS_MODE_BORDER,
                0.0f, 1, D3D12_COMPARISON_FUNC_LESS_EQUAL, D3D12_STATIC_BORDER_COLOR_OPAQUE_WHITE)
        };
        mAmbientRoot = CreateRootSignature(md3dDevice.Get(), CD3DX12_ROOT_SIGNATURE_DESC(9, ambParams, 2, ambSamplers));
        ComPtr<ID3DBlob> birdVs = LoadShader(L"AmbientBirdsVS.cso"), birdPs = LoadShader(L"AmbientBirdsPS.cso");
        D3D12_GRAPHICS_PIPELINE_STATE_DESC birdDesc = psoDesc;
        birdDesc.pRootSignature = mAmbientRoot.Get();
        birdDesc.VS = CD3DX12_SHADER_BYTECODE(birdVs.Get());
        birdDesc.PS = CD3DX12_SHADER_BYTECODE(birdPs.Get());
        birdDesc.RasterizerState.CullMode = D3D12_CULL_MODE_NONE;
        Check(md3dDevice->CreateGraphicsPipelineState(&birdDesc, IID_PPV_ARGS(&mAmbientBirdsPSO)), "Ambient birds PSO creation failed.");
        ComPtr<ID3DBlob> partVs = LoadShader(L"AmbientParticlesVS.cso"), partPs = LoadShader(L"AmbientParticlesPS.cso");
        D3D12_GRAPHICS_PIPELINE_STATE_DESC partDesc = birdDesc;
        partDesc.VS = CD3DX12_SHADER_BYTECODE(partVs.Get());
        partDesc.PS = CD3DX12_SHADER_BYTECODE(partPs.Get());
        partDesc.NumRenderTargets = 1;
        partDesc.RTVFormats[0] = HdrFormat;
        partDesc.RTVFormats[1] = DXGI_FORMAT_UNKNOWN;
        partDesc.DSVFormat = DXGI_FORMAT_UNKNOWN;
        partDesc.DepthStencilState.DepthEnable = FALSE;
        partDesc.DepthStencilState.DepthWriteMask = D3D12_DEPTH_WRITE_MASK_ZERO;
        auto& rt = partDesc.BlendState.RenderTarget[0];
        rt.BlendEnable = TRUE;
        rt.SrcBlend = D3D12_BLEND_SRC_ALPHA;
        rt.DestBlend = D3D12_BLEND_INV_SRC_ALPHA;
        rt.BlendOp = D3D12_BLEND_OP_ADD;
        rt.SrcBlendAlpha = D3D12_BLEND_ZERO;
        rt.DestBlendAlpha = D3D12_BLEND_ONE;
        rt.BlendOpAlpha = D3D12_BLEND_OP_ADD;
        rt.RenderTargetWriteMask = D3D12_COLOR_WRITE_ENABLE_RED | D3D12_COLOR_WRITE_ENABLE_GREEN | D3D12_COLOR_WRITE_ENABLE_BLUE;
        Check(md3dDevice->CreateGraphicsPipelineState(&partDesc, IID_PPV_ARGS(&mAmbientParticlesPSO)), "Ambient particles PSO creation failed.");
        const auto surfVs = LoadShader(L"Fullscreen.cso"), surfPs = LoadShader(L"SurfSprayPS.cso");
        partDesc.VS = CD3DX12_SHADER_BYTECODE(surfVs.Get());
        partDesc.PS = CD3DX12_SHADER_BYTECODE(surfPs.Get());
        Check(md3dDevice->CreateGraphicsPipelineState(&partDesc, IID_PPV_ARGS(&mSurfSprayPSO)), "Surf spray PSO creation failed.");
    }

    ComPtr<ID3DBlob> fullscreen = LoadShader(L"Fullscreen.cso");
    ComPtr<ID3DBlob> toneMap = LoadShader(L"ToneMap.cso");
    ComPtr<ID3DBlob> atmosphere = LoadShader(L"AtmospherePass.cso");
    D3D12_GRAPHICS_PIPELINE_STATE_DESC postDesc = {};
    postDesc.pRootSignature = mPostRootSignature.Get();
    postDesc.VS = CD3DX12_SHADER_BYTECODE(fullscreen.Get());
    postDesc.PS = CD3DX12_SHADER_BYTECODE(atmosphere.Get());
    postDesc.RasterizerState = CD3DX12_RASTERIZER_DESC(D3D12_DEFAULT);
    postDesc.BlendState = CD3DX12_BLEND_DESC(D3D12_DEFAULT);
    postDesc.DepthStencilState.DepthEnable = FALSE;
    postDesc.SampleMask = UINT_MAX;
    postDesc.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
    postDesc.NumRenderTargets = 2;
    postDesc.RTVFormats[0] = HdrFormat;
    postDesc.RTVFormats[1] = HdrFormat;
    postDesc.SampleDesc.Count = 1;
    Check(md3dDevice->CreateGraphicsPipelineState(&postDesc, IID_PPV_ARGS(&mAtmospherePSO)), "Atmosphere PSO creation failed.");
    if (mLocalContactsEnabled) {
        CD3DX12_DESCRIPTOR_RANGE sceneRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,0),contactRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,1),
            outputRange(D3D12_DESCRIPTOR_RANGE_TYPE_UAV,1,2),resolveRange(D3D12_DESCRIPTOR_RANGE_TYPE_UAV,2,0);
        CD3DX12_ROOT_PARAMETER parameters[6];parameters[0].InitAsConstantBufferView(0);
        parameters[1].InitAsDescriptorTable(1,&sceneRange);parameters[2].InitAsDescriptorTable(1,&contactRange);
        parameters[3].InitAsDescriptorTable(1,&outputRange);parameters[4].InitAsDescriptorTable(1,&resolveRange);
        parameters[5].InitAsConstantBufferView(1);
        mLocalContactRoot=CreateRootSignature(md3dDevice.Get(),CD3DX12_ROOT_SIGNATURE_DESC(6,parameters));
        const auto trace=LoadShader(L"LocalContacts.cso"),resolve=LoadShader(L"LocalContactsResolve.cso");
        D3D12_COMPUTE_PIPELINE_STATE_DESC compute={};compute.pRootSignature=mLocalContactRoot.Get();compute.CS=CD3DX12_SHADER_BYTECODE(trace.Get());
        Check(md3dDevice->CreateComputePipelineState(&compute,IID_PPV_ARGS(&mLocalContactPso)),"Contact lighting pipeline failed.");
        compute.CS=CD3DX12_SHADER_BYTECODE(resolve.Get());
        Check(md3dDevice->CreateComputePipelineState(&compute,IID_PPV_ARGS(&mLocalContactResolvePso)),"Contact lighting resolve pipeline failed.");
    }
    if (mWaterSsrEnabled) {
        CD3DX12_DESCRIPTOR_RANGE ssrSceneRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 4, 0); // t0..t3: HdrSrv + LutSrv
        CD3DX12_DESCRIPTOR_RANGE ssrInRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 4);    // t4: mWaterSsr
        CD3DX12_DESCRIPTOR_RANGE ssrSunRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 17);  // t17: mSunPart
        CD3DX12_DESCRIPTOR_RANGE ssrUavRange(D3D12_DESCRIPTOR_RANGE_TYPE_UAV, 1, 0);   // u0: mWaterSsr / mHdrTarget
        CD3DX12_DESCRIPTOR_RANGE guardRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 56);
        CD3DX12_ROOT_PARAMETER ssrParams[9];
        ssrParams[0].InitAsConstantBufferView(0);
        ssrParams[1].InitAsDescriptorTable(1, &ssrSceneRange);
        ssrParams[2].InitAsDescriptorTable(1, &ssrInRange);
        ssrParams[3].InitAsDescriptorTable(1, &ssrSunRange);
        ssrParams[4].InitAsDescriptorTable(1, &ssrUavRange);
        ssrParams[5].InitAsDescriptorTable(1, &guardRange);
        ssrParams[6].InitAsUnorderedAccessView(1);
        ssrParams[7].InitAsShaderResourceView(57); // previous frame's water-visibility predicate
        ssrParams[8].InitAsConstants(2, 1); // tangents of the previous view's half FOV
        mWaterSsrRoot = CreateRootSignature(md3dDevice.Get(), CD3DX12_ROOT_SIGNATURE_DESC(_countof(ssrParams), ssrParams, 1, &linearClamp));
        const auto ssrTrace = LoadShader(L"WaterSsrTrace.cso"), ssrResolve = LoadShader(L"WaterSsrResolve.cso");
        D3D12_COMPUTE_PIPELINE_STATE_DESC compute = {};
        compute.pRootSignature = mWaterSsrRoot.Get();
        compute.CS = CD3DX12_SHADER_BYTECODE(ssrTrace.Get());
        Check(md3dDevice->CreateComputePipelineState(&compute, IID_PPV_ARGS(&mWaterSsrTracePso)), "Water SSR trace pipeline failed.");
        compute.CS = CD3DX12_SHADER_BYTECODE(ssrResolve.Get());
        Check(md3dDevice->CreateComputePipelineState(&compute, IID_PPV_ARGS(&mWaterSsrResolvePso)), "Water SSR resolve pipeline failed.");
        const auto demand = LoadShader(L"WaterGuardDemand.cso");
        compute.CS = CD3DX12_SHADER_BYTECODE(demand.Get());
        Check(md3dDevice->CreateComputePipelineState(&compute, IID_PPV_ARGS(&mWaterGuardDemandPso)), "Water visibility pipeline failed.");
    }
    if (mSettings.cloudTemporal) {
        ComPtr<ID3DBlob> tracePs = LoadShader(L"CloudTrace.cso");
        ComPtr<ID3DBlob> resolvePs = LoadShader(L"CloudResolve.cso");
        ComPtr<ID3DBlob> resolveFullPs = LoadShader(L"CloudResolveFull.cso");
        ComPtr<ID3DBlob> fallbackVs = LoadShader(L"CloudFallbackVS.cso");
        ComPtr<ID3DBlob> fallbackPs = LoadShader(L"CloudFallbackPS.cso");
        ComPtr<ID3DBlob> halfPs = LoadShader(L"CloudTraceHalf.cso");
        postDesc.PS = CD3DX12_SHADER_BYTECODE(tracePs.Get());
        postDesc.NumRenderTargets = 2;
        postDesc.RTVFormats[0] = DXGI_FORMAT_R16G16B16A16_FLOAT;
        postDesc.RTVFormats[1] = DXGI_FORMAT_R32G32B32A32_FLOAT;
        Check(md3dDevice->CreateGraphicsPipelineState(&postDesc, IID_PPV_ARGS(&mCloudTracePSO)),
            "Cloud trace PSO creation failed.");
        postDesc.PS = CD3DX12_SHADER_BYTECODE(halfPs.Get());
        Check(md3dDevice->CreateGraphicsPipelineState(&postDesc, IID_PPV_ARGS(&mCloudHalfPSO)),
            "Cloud half trace PSO creation failed.");
        postDesc.PS = CD3DX12_SHADER_BYTECODE(resolvePs.Get());
        postDesc.NumRenderTargets = 5;
        postDesc.RTVFormats[0] = HdrFormat;
        postDesc.RTVFormats[1] = DXGI_FORMAT_R16G16B16A16_FLOAT;
        postDesc.RTVFormats[2] = DXGI_FORMAT_R32G32B32A32_FLOAT;
        postDesc.RTVFormats[3] = DXGI_FORMAT_R16G16_FLOAT;
        postDesc.RTVFormats[4] = HdrFormat;
        Check(md3dDevice->CreateGraphicsPipelineState(&postDesc, IID_PPV_ARGS(&mCloudResolvePSO)),
            "Cloud resolve PSO creation failed.");
        postDesc.PS = CD3DX12_SHADER_BYTECODE(resolveFullPs.Get());
        Check(md3dDevice->CreateGraphicsPipelineState(&postDesc, IID_PPV_ARGS(&mCloudResolveFullPSO)),
            "Cloud resolve full PSO creation failed.");
        auto fallbackDesc = postDesc;
        fallbackDesc.VS = CD3DX12_SHADER_BYTECODE(fallbackVs.Get());
        fallbackDesc.PS = CD3DX12_SHADER_BYTECODE(fallbackPs.Get());
        fallbackDesc.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_POINT;
        Check(md3dDevice->CreateGraphicsPipelineState(&fallbackDesc, IID_PPV_ARGS(&mCloudFallbackPSO)),
            "Cloud fallback PSO creation failed.");
        postDesc.RTVFormats[2] = postDesc.RTVFormats[3] = postDesc.RTVFormats[4] = DXGI_FORMAT_UNKNOWN;
    }
    postDesc.pRootSignature = mResolveRootSignature.Get();
    postDesc.PS = CD3DX12_SHADER_BYTECODE(toneMap.Get());
    postDesc.NumRenderTargets = 2; // the screen, and the next history
    postDesc.RTVFormats[0] = DXGI_FORMAT_R8G8B8A8_UNORM_SRGB;
    postDesc.RTVFormats[1] = HdrFormat;
    Check(md3dDevice->CreateGraphicsPipelineState(&postDesc, IID_PPV_ARGS(&mToneMapPSO)), "Tone map PSO creation failed.");
    {
        CD3DX12_DESCRIPTOR_RANGE ttRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 7, 0); // t0..t6
        CD3DX12_DESCRIPTOR_RANGE ttActor(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 7);
        CD3DX12_ROOT_PARAMETER ttParams[4];
        ttParams[0].InitAsConstantBufferView(0);
        ttParams[1].InitAsConstants(kTerrainTemporalWords, 1, 0, D3D12_SHADER_VISIBILITY_PIXEL);
        ttParams[2].InitAsDescriptorTable(1, &ttRange, D3D12_SHADER_VISIBILITY_PIXEL);
        ttParams[3].InitAsDescriptorTable(1, &ttActor, D3D12_SHADER_VISIBILITY_PIXEL);
        mTerrainTemporalRoot = CreateRootSignature(md3dDevice.Get(), CD3DX12_ROOT_SIGNATURE_DESC(4, ttParams, 1, &linearClamp));
        const auto ttPs = LoadShader(L"TerrainTemporalReproject.cso");
        auto ttDesc = postDesc;
        ttDesc.pRootSignature = mTerrainTemporalRoot.Get();
        ttDesc.PS = CD3DX12_SHADER_BYTECODE(ttPs.Get());
        ttDesc.NumRenderTargets = 3;
        ttDesc.RTVFormats[0] = HdrFormat;
        ttDesc.RTVFormats[1] = SunFormat;
        ttDesc.RTVFormats[2] = DXGI_FORMAT_R16_FLOAT;
        ttDesc.DSVFormat = DXGI_FORMAT_D32_FLOAT;
        ttDesc.DepthStencilState.DepthEnable = TRUE;
        ttDesc.DepthStencilState.DepthWriteMask = D3D12_DEPTH_WRITE_MASK_ALL;
        ttDesc.DepthStencilState.DepthFunc = D3D12_COMPARISON_FUNC_ALWAYS;
        Check(md3dDevice->CreateGraphicsPipelineState(&ttDesc, IID_PPV_ARGS(&mTerrainTemporalPSO)),
            "Terrain temporal reproject PSO creation failed.");
    }
    CreateWeatherPipelines(postDesc);
    {
        auto desc = postDesc;
        desc.RTVFormats[0] = HdrFormat;
        Check(md3dDevice->CreateGraphicsPipelineState(&desc, IID_PPV_ARGS(&mVisorResolvePSO)), "Visor scene resolve pipeline failed.");
        const auto glass = LoadShader(L"WalkingGlass.cso");
        desc.PS = CD3DX12_SHADER_BYTECODE(glass.Get());
        desc.NumRenderTargets = 1;
        desc.RTVFormats[0] = postDesc.RTVFormats[0];
        desc.RTVFormats[1] = DXGI_FORMAT_UNKNOWN;
        Check(md3dDevice->CreateGraphicsPipelineState(&desc, IID_PPV_ARGS(&mVisorGlassPSO)), "Walking glass pipeline failed.");
        const auto ps = LoadShader(L"VisorEnvironment.cso");
        desc.PS = CD3DX12_SHADER_BYTECODE(ps.Get());
        desc.RTVFormats[0] = VisorEnvFormat;
        Check(md3dDevice->CreateGraphicsPipelineState(&desc, IID_PPV_ARGS(&mVisorEnvironmentPSO)), "Visor environment pipeline failed.");
        const auto scatter = LoadShader(L"VisorScatter.cso");
        desc.PS = CD3DX12_SHADER_BYTECODE(scatter.Get());
        Check(md3dDevice->CreateGraphicsPipelineState(&desc,IID_PPV_ARGS(&mVisorScatterPSO)),"Visor scatter pipeline failed.");
    }
    {   // The local adaptation's first level: the tone map's bindings, one target at a quarter of its resolution.
        const auto seed = LoadShader(L"AdaptSeed.cso");
        auto seedDesc = postDesc;
        seedDesc.PS = CD3DX12_SHADER_BYTECODE(seed.Get());
        seedDesc.NumRenderTargets = 1;
        seedDesc.RTVFormats[0] = Adaptation::Format;
        seedDesc.RTVFormats[1] = DXGI_FORMAT_UNKNOWN;
        Check(md3dDevice->CreateGraphicsPipelineState(&seedDesc, IID_PPV_ARGS(&mAdaptSeedPSO)),
            "Adaptation seed PSO creation failed.");
    }
    {
        const auto galaxy = LoadShader(L"CelestialSky.cso"), starsVS = LoadShader(L"Stars.cso"), starsPS = LoadShader(L"StarsPixel.cso");
        const auto bodies=LoadShader(L"CelestialBodies.cso");
        auto bodyDesc=postDesc;
        bodyDesc.pRootSignature=mCelestialRoot.Get(); bodyDesc.PS=CD3DX12_SHADER_BYTECODE(bodies.Get());
        bodyDesc.RTVFormats[0]=HdrFormat; bodyDesc.RTVFormats[1]=SunFormat;
        bodyDesc.DepthStencilState=CD3DX12_DEPTH_STENCIL_DESC(D3D12_DEFAULT);
        bodyDesc.DepthStencilState.DepthFunc=D3D12_COMPARISON_FUNC_GREATER;
        bodyDesc.DSVFormat=DXGI_FORMAT_D32_FLOAT;
        auto& bodyBlend=bodyDesc.BlendState.RenderTarget[0];bodyBlend.BlendEnable=TRUE;
        bodyBlend.SrcBlend=D3D12_BLEND_BLEND_FACTOR;bodyBlend.DestBlend=D3D12_BLEND_INV_BLEND_FACTOR;
        // Alpha is a physical distance, sometimes signed for ocean motion, never an interpolated colour.
        bodyBlend.SrcBlendAlpha=D3D12_BLEND_ONE;bodyBlend.DestBlendAlpha=D3D12_BLEND_ZERO;
        // The second target contains light/adaptation coverage, not distance; retain its gradual blend.
        bodyDesc.BlendState.IndependentBlendEnable=TRUE;
        bodyDesc.BlendState.RenderTarget[1]=bodyBlend;
        bodyDesc.BlendState.RenderTarget[1].SrcBlendAlpha=D3D12_BLEND_BLEND_FACTOR;
        bodyDesc.BlendState.RenderTarget[1].DestBlendAlpha=D3D12_BLEND_INV_BLEND_FACTOR;
        Check(md3dDevice->CreateGraphicsPipelineState(&bodyDesc,IID_PPV_ARGS(&mCelestialBodiesPSO)),"Celestial body pipeline failed.");
        // The expanded transition envelope covers detailed terrain but must not replace its depth buffer.
        bodyDesc.DepthStencilState.DepthWriteMask=D3D12_DEPTH_WRITE_MASK_ZERO;
        Check(md3dDevice->CreateGraphicsPipelineState(&bodyDesc,IID_PPV_ARGS(&mEarthProxyBlendPSO)),"Planet transition pipeline failed.");
        postDesc.pRootSignature = mCelestialRoot.Get();
        postDesc.NumRenderTargets = 1; postDesc.RTVFormats[0] = HdrFormat; postDesc.RTVFormats[1] = DXGI_FORMAT_UNKNOWN;
        postDesc.PS = CD3DX12_SHADER_BYTECODE(galaxy.Get());
        Check(md3dDevice->CreateGraphicsPipelineState(&postDesc, IID_PPV_ARGS(&mGalaxyPSO)), "Galaxy pipeline creation failed.");
        postDesc.VS = CD3DX12_SHADER_BYTECODE(starsVS.Get()); postDesc.PS = CD3DX12_SHADER_BYTECODE(starsPS.Get());
        postDesc.RasterizerState.CullMode = D3D12_CULL_MODE_NONE;
        auto& blend = postDesc.BlendState.RenderTarget[0]; blend.BlendEnable = TRUE;
        blend.SrcBlend = blend.DestBlend = D3D12_BLEND_ONE; blend.BlendOp = D3D12_BLEND_OP_ADD;
        blend.SrcBlendAlpha = D3D12_BLEND_ONE; blend.DestBlendAlpha = D3D12_BLEND_ZERO; blend.BlendOpAlpha = D3D12_BLEND_OP_ADD;
        Check(md3dDevice->CreateGraphicsPipelineState(&postDesc, IID_PPV_ARGS(&mStarsPSO)), "Stellar pipeline creation failed.");
    }
    {   // The tone map's t8: the summed glare, or a null view that reads zero when no glare was drawn this frame.
        const UINT srvStep = md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);
        const auto heapStart = mSrvHeap->GetCPUDescriptorHandleForHeapStart();
        if (mSettings.glare)
            mGlare.Initialize(md3dDevice.Get(), mClientWidth, mClientHeight, HdrFormat,
                CD3DX12_CPU_DESCRIPTOR_HANDLE(heapStart, GlareMipSrv, srvStep), GpuDescriptor(GlareMipSrv), srvStep);
        const CD3DX12_CPU_DESCRIPTOR_HANDLE first(heapStart, GlareSrv, srvStep);
        D3D12_SHADER_RESOURCE_VIEW_DESC none = {};
        none.Format = HdrFormat;
        none.ViewDimension = D3D12_SRV_DIMENSION_TEXTURE2D;
        none.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
        none.Texture2D.MipLevels = 1;
        md3dDevice->CreateShaderResourceView(nullptr, &none, CD3DX12_CPU_DESCRIPTOR_HANDLE(first, 1, srvStep));
        if (mSettings.glare) mGlare.CreateSummedSrv(md3dDevice.Get(), first);
        else md3dDevice->CreateShaderResourceView(nullptr, &none, first);
        mAdaptation.Initialize(md3dDevice.Get(), mClientWidth, mClientHeight,
            CD3DX12_CPU_DESCRIPTOR_HANDLE(heapStart, AdaptationMipSrv, srvStep), GpuDescriptor(AdaptationMipSrv), srvStep);
        mAdaptation.CreateSrv(md3dDevice.Get(), CD3DX12_CPU_DESCRIPTOR_HANDLE(first, AdaptationSrv - GlareSrv, srvStep));
    }
    {   // Per-tuft precomputation (TuftPrep.hlsl): once per grass tuft instead of 576x in VS and millions of times in PS.
        CD3DX12_ROOT_PARAMETER tpParams[9];
        tpParams[0].InitAsConstantBufferView(0);
        tpParams[1].InitAsShaderResourceView(0);
        tpParams[2].InitAsShaderResourceView(4);
        tpParams[3].InitAsShaderResourceView(5);
        tpParams[4].InitAsDescriptorTable(1, &lutRange);
        tpParams[5].InitAsDescriptorTable(1, &planetMapRange);
        tpParams[6].InitAsUnorderedAccessView(0);
        tpParams[7].InitAsUnorderedAccessView(1);
        tpParams[8].InitAsUnorderedAccessView(2);
        mTuftPrepRoot = CreateRootSignature(md3dDevice.Get(), CD3DX12_ROOT_SIGNATURE_DESC(9, tpParams, 1, &linearClamp));
        const auto tpCs = LoadShader(L"TuftPrep.cso");
        D3D12_COMPUTE_PIPELINE_STATE_DESC tpDesc = {};
        tpDesc.pRootSignature = mTuftPrepRoot.Get();
        tpDesc.CS = CD3DX12_SHADER_BYTECODE(tpCs.Get());
        Check(md3dDevice->CreateComputePipelineState(&tpDesc, IID_PPV_ARGS(&mTuftPrepPSO)), "TuftPrep PSO creation failed.");
    }

    D3D12_COMPUTE_PIPELINE_STATE_DESC computeDesc = {};
    computeDesc.pRootSignature = mComputeRootSignature.Get();
    computeDesc.CS = CD3DX12_SHADER_BYTECODE(cs.Get());
    Check(md3dDevice->CreateComputePipelineState(&computeDesc, IID_PPV_ARGS(&mComputePSO)), "Compute PSO creation failed.");
    ComPtr<ID3DBlob> pairsCs = LoadShader(L"TerrainComputePairs.cso");
    computeDesc.CS = CD3DX12_SHADER_BYTECODE(pairsCs.Get());
    Check(md3dDevice->CreateComputePipelineState(&computeDesc, IID_PPV_ARGS(&mComputePairsPSO)), "Compute PSO creation failed.");
#if TERRAIN_FOLD_REVIEW
    const auto foldCs = LoadShader(L"TerrainFoldVertices.cso");
    computeDesc.pRootSignature=mTerrainProbeRoot.Get();
    computeDesc.CS = CD3DX12_SHADER_BYTECODE(foldCs.Get());
    Check(md3dDevice->CreateComputePipelineState(&computeDesc, IID_PPV_ARGS(&mTerrainFoldPSO)), "Terrain fold PSO creation failed.");
    const auto foldSource=LoadShader(L"TerrainFoldSource.cso");
    computeDesc.CS=CD3DX12_SHADER_BYTECODE(foldSource.Get());
    Check(md3dDevice->CreateComputePipelineState(&computeDesc,IID_PPV_ARGS(&mTerrainFoldSourcePSO)), "Terrain fold source PSO creation failed.");
    computeDesc.pRootSignature=mComputeRootSignature.Get();
#endif
    ComPtr<ID3DBlob> horizonCs = LoadShader(L"Horizon.cso"); // the same signature: it writes into the terrain's vertices
    computeDesc.CS = CD3DX12_SHADER_BYTECODE(horizonCs.Get());
    Check(md3dDevice->CreateComputePipelineState(&computeDesc, IID_PPV_ARGS(&mHorizonPSO)), "Horizon PSO creation failed.");
    ComPtr<ID3DBlob> fineTerrainCs = LoadShader(L"FineTerrain.cso");
    computeDesc.CS = CD3DX12_SHADER_BYTECODE(fineTerrainCs.Get());
    Check(md3dDevice->CreateComputePipelineState(&computeDesc, IID_PPV_ARGS(&mFineTerrainPSO)), "Fine terrain PSO creation failed.");
    ComPtr<ID3DBlob> fineNormalsCs = LoadShader(L"FineNormals.cso");
    computeDesc.pRootSignature = mFineRootSignature.Get();
    computeDesc.CS = CD3DX12_SHADER_BYTECODE(fineNormalsCs.Get());
    Check(md3dDevice->CreateComputePipelineState(&computeDesc, IID_PPV_ARGS(&mFineNormalsPSO)), "Fine normals PSO creation failed.");
    {
        // The face's cells sorted by the pixel shader they need: frame constants, the mesh and the fine grid as drawn
        // (SRVs), the cells' indices and their draws' arguments (UAVs).
        CD3DX12_ROOT_PARAMETER cellParams[5];
        cellParams[0].InitAsConstantBufferView(0);
        cellParams[1].InitAsShaderResourceView(0);
        cellParams[2].InitAsShaderResourceView(1);
        cellParams[3].InitAsUnorderedAccessView(0);
        cellParams[4].InitAsUnorderedAccessView(1);
        mContourCellsRootSignature = CreateRootSignature(md3dDevice.Get(), CD3DX12_ROOT_SIGNATURE_DESC(5, cellParams));
        ComPtr<ID3DBlob> cellsCs = LoadShader(L"TerrainContourCells.cso");
        D3D12_COMPUTE_PIPELINE_STATE_DESC cellsDesc = {};
        cellsDesc.pRootSignature = mContourCellsRootSignature.Get();
        cellsDesc.CS = CD3DX12_SHADER_BYTECODE(cellsCs.Get());
        Check(md3dDevice->CreateComputePipelineState(&cellsDesc, IID_PPV_ARGS(&mContourCellsPSO)), "Contour cells PSO creation failed.");
        CD3DX12_ROOT_PARAMETER rcParams[5];
        rcParams[0].InitAsConstantBufferView(0);
        rcParams[1].InitAsConstants(4, 1);
        rcParams[2].InitAsShaderResourceView(0);
        rcParams[3].InitAsUnorderedAccessView(0);
        rcParams[4].InitAsUnorderedAccessView(1);
        mRingChunksRoot = CreateRootSignature(md3dDevice.Get(), CD3DX12_ROOT_SIGNATURE_DESC(5, rcParams));
        ComPtr<ID3DBlob> rcCs = LoadShader(L"TerrainRingChunks.cso");
        D3D12_COMPUTE_PIPELINE_STATE_DESC rcDesc = {};
        rcDesc.pRootSignature = mRingChunksRoot.Get();
        rcDesc.CS = CD3DX12_SHADER_BYTECODE(rcCs.Get());
        Check(md3dDevice->CreateComputePipelineState(&rcDesc, IID_PPV_ARGS(&mRingChunksPSO)), "Ring chunks PSO creation failed.");
    }
    ComPtr<ID3DBlob> screenReliefCs = LoadShader(L"ScreenRelief.cso"); // the terrain compute's signature
    computeDesc.pRootSignature = mScreenRootSignature.Get();
    computeDesc.CS = CD3DX12_SHADER_BYTECODE(screenReliefCs.Get());
    Check(md3dDevice->CreateComputePipelineState(&computeDesc, IID_PPV_ARGS(&mScreenReliefPSO)), "Screen relief PSO creation failed.");
    ComPtr<ID3DBlob> screenRiversCs = LoadShader(L"ScreenRivers.cso");
    computeDesc.CS = CD3DX12_SHADER_BYTECODE(screenRiversCs.Get());
    Check(md3dDevice->CreateComputePipelineState(&computeDesc, IID_PPV_ARGS(&mScreenRiversPSO)), "Screen rivers PSO creation failed.");
    ComPtr<ID3DBlob> screenRiverTexelCs = LoadShader(L"ScreenRiverTexel.cso");
    computeDesc.CS = CD3DX12_SHADER_BYTECODE(screenRiverTexelCs.Get());
    Check(md3dDevice->CreateComputePipelineState(&computeDesc, IID_PPV_ARGS(&mScreenRiverTexelPSO)), "Screen river texel PSO creation failed.");
    ComPtr<ID3DBlob> screenRiverArgsCs = LoadShader(L"ScreenRiverArgs.cso");
    computeDesc.CS = CD3DX12_SHADER_BYTECODE(screenRiverArgsCs.Get());
    Check(md3dDevice->CreateComputePipelineState(&computeDesc, IID_PPV_ARGS(&mScreenRiverArgsPSO)), "Screen river arguments PSO creation failed.");
    ComPtr<ID3DBlob> placementCs = LoadShader(L"ObjectPlacement.cso");
    computeDesc.pRootSignature = mObjectRootSignature.Get();
    computeDesc.CS = CD3DX12_SHADER_BYTECODE(placementCs.Get());
    Check(md3dDevice->CreateComputePipelineState(&computeDesc, IID_PPV_ARGS(&mObjectPlacementPSO)), "Placement PSO creation failed.");
    ComPtr<ID3DBlob> candidatesCs = LoadShader(L"ObjectCandidates.cso");
    computeDesc.CS = CD3DX12_SHADER_BYTECODE(candidatesCs.Get());
    Check(md3dDevice->CreateComputePipelineState(&computeDesc, IID_PPV_ARGS(&mObjectCandidatesPSO)), "Candidates PSO creation failed.");
    auto surfaceProgram=[&](const wchar_t* name,ID3D12RootSignature* root,ComPtr<ID3D12PipelineState>& pipeline) {
        const auto shader=LoadShader(name);auto program=computeDesc;program.pRootSignature=root;
        program.CS=CD3DX12_SHADER_BYTECODE(shader.Get());
        Check(md3dDevice->CreateComputePipelineState(&program,IID_PPV_ARGS(&pipeline)),"Surface stack pipeline failed.");
    };
    surfaceProgram(L"AirlessCompute.cso",mComputeRootSignature.Get(),mAirlessComputePSO);
    surfaceProgram(L"AirlessFine.cso",mComputeRootSignature.Get(),mAirlessFinePSO);
    surfaceProgram(L"AirlessHorizon.cso",mComputeRootSignature.Get(),mAirlessHorizonPSO);
    surfaceProgram(L"AirlessScreen.cso",mScreenRootSignature.Get(),mAirlessScreenPSO);
    surfaceProgram(L"AirlessObjectCandidates.cso",mObjectRootSignature.Get(),mAirlessObjectCandidatesPSO);
    surfaceProgram(L"AirlessObjectPlacement.cso",mObjectRootSignature.Get(),mAirlessObjectPlacementPSO);
    surfaceProgram(L"ForestTileBuild.cso",mObjectRootSignature.Get(),mForestBuildPSO);

    // One indirect draw of the objects: its instance count written by the placement.
    D3D12_INDIRECT_ARGUMENT_DESC drawArgument = {};
    drawArgument.Type = D3D12_INDIRECT_ARGUMENT_TYPE_DRAW_INDEXED;
    D3D12_COMMAND_SIGNATURE_DESC signatureDesc = {};
    signatureDesc.ByteStride = sizeof(D3D12_DRAW_INDEXED_ARGUMENTS);
    signatureDesc.NumArgumentDescs = 1;
    signatureDesc.pArgumentDescs = &drawArgument;
    Check(md3dDevice->CreateCommandSignature(&signatureDesc, nullptr, IID_PPV_ARGS(&mObjectCommandSignature)),
        "Command signature creation failed.");
    // And one indirect dispatch of the placement's second pass: its group count written by the first.
    drawArgument.Type = D3D12_INDIRECT_ARGUMENT_TYPE_DISPATCH;
    signatureDesc.ByteStride = sizeof(D3D12_DISPATCH_ARGUMENTS);
    Check(md3dDevice->CreateCommandSignature(&signatureDesc, nullptr, IID_PPV_ARGS(&mObjectDispatchSignature)),
        "Command signature creation failed.");
    // Indirect non-indexed POINTLIST draw for deferred cloud fallback pixels.
    drawArgument.Type = D3D12_INDIRECT_ARGUMENT_TYPE_DRAW;
    signatureDesc.ByteStride = sizeof(D3D12_DRAW_ARGUMENTS);
    Check(md3dDevice->CreateCommandSignature(&signatureDesc, nullptr, IID_PPV_ARGS(&mCloudFallbackSignature)),
        "Cloud fallback command signature creation failed.");

    ComPtr<ID3DBlob> generatorCs = LoadShader(L"MaterialGenerator.cso");
    D3D12_COMPUTE_PIPELINE_STATE_DESC generatorDesc = {};
    generatorDesc.pRootSignature = generatorRootSignature.Get();
    generatorDesc.CS = CD3DX12_SHADER_BYTECODE(generatorCs.Get());
    ComPtr<ID3D12PipelineState> generatorPSO;
    Check(md3dDevice->CreateComputePipelineState(&generatorDesc, IID_PPV_ARGS(&generatorPSO)), "Material PSO creation failed.");

    const wchar_t* lutShaders[3] = { L"AtmosphereTransmittance.cso", L"AtmosphereMultiScattering.cso", L"AtmosphereSkyIrradiance.cso" };
    ComPtr<ID3D12PipelineState> lutPSOs[3];
    for (UINT i = 0; i < 3; ++i) {
        ComPtr<ID3DBlob> lutCs = LoadShader(lutShaders[i]);
        D3D12_COMPUTE_PIPELINE_STATE_DESC lutDesc = {};
        lutDesc.pRootSignature = lutRootSignature.Get();
        lutDesc.CS = CD3DX12_SHADER_BYTECODE(lutCs.Get());
        Check(md3dDevice->CreateComputePipelineState(&lutDesc, IID_PPV_ARGS(&lutPSOs[i])), "Atmosphere PSO creation failed.");
    }

    // Buffers.
    CD3DX12_RANGE noRead(0, 0);
    for (UINT s = 0; s < InFlightCount; ++s) {
        mConstantBuffers[s] = CreateBuffer(md3dDevice.Get(), ContactOffset+sizeof(Characters::ContactFrame), D3D12_HEAP_TYPE_UPLOAD,
            D3D12_RESOURCE_STATE_GENERIC_READ);
        mConstantBuffers[s]->Map(0, &noRead, reinterpret_cast<void**>(&mConstantSlots[s]));
        mDownwashBuffers[s] = CreateBuffer(md3dDevice.Get(), sizeof(DownwashParticleGpu) * DownwashSim::MaxParticles,
            D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
        Check(mDownwashBuffers[s]->Map(0, &noRead, reinterpret_cast<void**>(&mDownwashGpuSlots[s])), "Mapping downwash particle buffer failed.");
        for (uint32_t i = 0; i < DownwashSim::MaxParticles; ++i) mDownwashGpuSlots[s][i].posAge = { 0.0f, 0.0f, 0.0f, -1.0f };
        mNadirConstantBuffers[s] = CreateBuffer(md3dDevice.Get(), (sizeof(FrameConstants) + 255) & ~255, D3D12_HEAP_TYPE_UPLOAD,
            D3D12_RESOURCE_STATE_GENERIC_READ);
        mNadirConstantBuffers[s]->Map(0, &noRead, reinterpret_cast<void**>(&mNadirConstantSlots[s]));
        mCloudConstantBuffers[s] = CreateBuffer(md3dDevice.Get(), (sizeof(CloudFrame) + 255) & ~255, D3D12_HEAP_TYPE_UPLOAD,
            D3D12_RESOURCE_STATE_GENERIC_READ);
        mCloudConstantBuffers[s]->Map(0, &noRead, reinterpret_cast<void**>(&mCloudConstantSlots[s]));
        mShipCloudConstantBuffers[s] = CreateBuffer(md3dDevice.Get(), (sizeof(CloudFrame) + 255) & ~255, D3D12_HEAP_TYPE_UPLOAD,
            D3D12_RESOURCE_STATE_GENERIC_READ);
        Check(mShipCloudConstantBuffers[s]->Map(0, &noRead, reinterpret_cast<void**>(&mShipCloudConstantSlots[s])), "Ship weather constants map failed.");
        mReadbackBuffers[s] = CreateBuffer(md3dDevice.Get(), sizeof(FaceVertex), D3D12_HEAP_TYPE_READBACK, D3D12_RESOURCE_STATE_COPY_DEST);
    }
    if (mWaterSsrEnabled) {
        for (UINT s = 0; s < InFlightCount; ++s) {
            mWaterGuardFrames[s] = CreateBuffer(md3dDevice.Get(), (sizeof(FrameConstants) + 255) & ~255, D3D12_HEAP_TYPE_UPLOAD,
                D3D12_RESOURCE_STATE_GENERIC_READ);
            Check(mWaterGuardFrames[s]->Map(0, &noRead, reinterpret_cast<void**>(&mWaterGuardConstantSlots[s])),
                "Mapping the water reflection camera failed.");
        }
        mWaterGuardDemand = CreateBuffer(md3dDevice.Get(), 2 * D3D12_RAW_UAV_SRV_BYTE_ALIGNMENT, D3D12_HEAP_TYPE_DEFAULT,
            D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
        mWaterGuardZero = CreateBuffer(md3dDevice.Get(), sizeof(UINT64), D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
        UINT64* zero = nullptr;
        Check(mWaterGuardZero->Map(0, &noRead, reinterpret_cast<void**>(&zero)), "Mapping water visibility reset failed.");
        *zero = 0;
        mWaterGuardZero->Unmap(0, nullptr);
    }
    static const XMFLOAT4 reliefGradients[256] = {
#define RELIEF_GRADIENT(x, y, z) { float(x), float(y), float(z), 0.0f },
#include "ReliefGradients.inl"
#undef RELIEF_GRADIENT
    };
    std::memcpy(mCpuConstants.reliefGradients, reliefGradients, sizeof(reliefGradients));
    for (UINT s = 0; s < InFlightCount; ++s)
        std::memcpy(mConstantSlots[s], &mCpuConstants, sizeof(FrameConstants));

    mFaceVertexBuffer = CreateBuffer(md3dDevice.Get(), sizeof(FaceVertex) * (MaxVertexCount + 1), D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mFaceHeightBuffer = CreateBuffer(md3dDevice.Get(), sizeof(float) * (MaxVertexCount + 1), D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mFaceShadowBuffer = CreateBuffer(md3dDevice.Get(), UINT64(sizeof(UINT) * 2) * (MaxVertexCount + 1), D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mFaceSplinePos = CreateBuffer(md3dDevice.Get(), UINT64(sizeof(float) * 4) * (MaxVertexCount + 1), D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mFacePlacement = CreateBuffer(md3dDevice.Get(), UINT64(sizeof(float) * 4) * (MaxVertexCount + 1), D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mFaceCacheState = CreateBuffer(md3dDevice.Get(), UINT64(sizeof(UINT)) * (MaxVertexCount + 1), D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
#if TERRAIN_FOLD_REVIEW
    const UINT foldSide=TERRAIN_FOLD_GRID_CELLS+1;
    const UINT foldElements=foldSide*foldSide*TERRAIN_FOLD_GRID_LEVELS;
    const UINT foldCbBytes=(sizeof(FoldFrame)+255)&~255;
    mFoldAtlas=CreateBuffer(md3dDevice.Get(),20ull*foldElements,D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mLastFoldGrid={};
    {
        D3D12_SHADER_RESOURCE_VIEW_DESC foldSrv={};
        foldSrv.ViewDimension=D3D12_SRV_DIMENSION_BUFFER;
        foldSrv.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
        foldSrv.Format=DXGI_FORMAT_UNKNOWN;
        foldSrv.Buffer.NumElements=foldElements;
        foldSrv.Buffer.StructureByteStride=20;
        for (UINT s = 0; s < InFlightCount; ++s) {
            mFoldGridBuffers[s]=CreateBuffer(md3dDevice.Get(),foldCbBytes,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
            Check(mFoldGridBuffers[s]->Map(0,&noRead,reinterpret_cast<void**>(&mFoldGridSlots[s])),"Terrain fold grid map failed.");
            *mFoldGridSlots[s]={};
            md3dDevice->CreateShaderResourceView(mFoldAtlas.Get(),&foldSrv,cpuDescriptor(FoldSrv + 2 * s));
            D3D12_CONSTANT_BUFFER_VIEW_DESC foldCbv={mFoldGridBuffers[s]->GetGPUVirtualAddress(),foldCbBytes};
            md3dDevice->CreateConstantBufferView(&foldCbv,cpuDescriptor(FoldSrv + 2 * s + 1));
        }
    }
#endif
    SelectFrameSlot(0);
    mFinePositions = CreateBuffer(md3dDevice.Get(), FineSampleBytes * FineVertexCount, D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mFineNormals = CreateBuffer(md3dDevice.Get(), FineSampleBytes * FineVertexCount, D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    // The internal render extent is fixed before creating the frame resources.
    // Allocate the same clamped rows the relief pass can actually address.
    const UINT screenAcross = (mClientWidth + ScreenReliefScale - 1) / ScreenReliefScale;
    const UINT screenRows = std::min((mClientHeight + ScreenReliefScale - 1) / ScreenReliefScale,
                                     ScreenReliefMaxTexels / screenAcross);
    const UINT screenBytes = ScreenSampleBytes * screenAcross * screenRows;
    mScreenPositions = CreateBuffer(md3dDevice.Get(), screenBytes, D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    {
        // Face cell classification (TerrainContourCells.hlsl): 5 indirect draw lists
        // (0: contour/shadePso, 1: near-mid/screenPso, 2: far/farPso, 3: mid/midPso, 4: dry/dryScreenPso). Rings stay in contiguous mIndexBufferView order.
        const UINT listStride = 6 * FaceCells * FaceCells;
        mContourCellLists = CreateBuffer(md3dDevice.Get(), UINT64(5) * listStride * sizeof(UINT), D3D12_HEAP_TYPE_DEFAULT,
            D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
        mContourCellView = { mContourCellLists->GetGPUVirtualAddress(), 5 * listStride * UINT(sizeof(UINT)), DXGI_FORMAT_R32_UINT };
        mContourCellArgs = CreateBuffer(md3dDevice.Get(), 5 * sizeof(D3D12_DRAW_INDEXED_ARGUMENTS), D3D12_HEAP_TYPE_DEFAULT,
            D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
        mContourCellArgsStart = CreateBuffer(md3dDevice.Get(), 5 * sizeof(D3D12_DRAW_INDEXED_ARGUMENTS), D3D12_HEAP_TYPE_UPLOAD,
            D3D12_RESOURCE_STATE_GENERIC_READ);
        const D3D12_DRAW_INDEXED_ARGUMENTS start[5] = {
            { 0, 1, 0, 0, 0 },
            { 0, 1, listStride, 0, 0 },
            { 0, 1, 2 * listStride, 0, 0 },
            { 0, 1, 3 * listStride, 0, 0 },
            { 0, 1, 4 * listStride, 0, 0 }
        };
        void* bytes = nullptr;
        mContourCellArgsStart->Map(0, &noRead, &bytes);
        memcpy(bytes, start, sizeof(start));
        mContourCellArgsStart->Unmap(0, nullptr);
        static_assert(RingVertexCount % 64 == 0, "RingVertexCount must divide evenly into 64-quad chunks.");
        mRingChunkArgs = CreateBuffer(md3dDevice.Get(), UINT64(RingChunkBuckets) * MaxRingChunks * sizeof(D3D12_DRAW_INDEXED_ARGUMENTS),
            D3D12_HEAP_TYPE_DEFAULT, D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
        mRingChunkCounts = CreateBuffer(md3dDevice.Get(), RingChunkBuckets * sizeof(UINT),
            D3D12_HEAP_TYPE_DEFAULT, D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
        mRingChunkCountsZero = CreateBuffer(md3dDevice.Get(), RingChunkBuckets * sizeof(UINT),
            D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
        void* z = nullptr;
        mRingChunkCountsZero->Map(0, &noRead, &z);
        memset(z, 0, RingChunkBuckets * sizeof(UINT));
        mRingChunkCountsZero->Unmap(0, nullptr);
    }
    if (mSettings.cloudTemporal) {
        mCloudFallbackList = CreateBuffer(md3dDevice.Get(), UINT64(CloudFallbackCapacity) * 32u, D3D12_HEAP_TYPE_DEFAULT,
            D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
        mCloudFallbackArgs = CreateBuffer(md3dDevice.Get(), sizeof(D3D12_DRAW_ARGUMENTS), D3D12_HEAP_TYPE_DEFAULT,
            D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
        mCloudFallbackArgsStart = CreateBuffer(md3dDevice.Get(), sizeof(D3D12_DRAW_ARGUMENTS), D3D12_HEAP_TYPE_UPLOAD,
            D3D12_RESOURCE_STATE_GENERIC_READ);
        const D3D12_DRAW_ARGUMENTS start = { 0, 1, 0, 0 };
        void* bytes = nullptr;
        mCloudFallbackArgsStart->Map(0, &noRead, &bytes);
        memcpy(bytes, &start, sizeof(start));
        mCloudFallbackArgsStart->Unmap(0, nullptr);
    }

    if (!mSettings.capturePath.empty() && GetEnvironmentVariableW(L"MYPLANETENGINE_SCREEN_DUMP", nullptr, 0))
        mScreenCaptureBuffer = CreateBuffer(md3dDevice.Get(), screenBytes,
            D3D12_HEAP_TYPE_READBACK, D3D12_RESOURCE_STATE_COPY_DEST);

    // Objects: their instances, the draw's arguments and the measures, the candidates and the second pass's dispatch,
    // reset every frame from an upload copy; the shapes, uploaded below.
    // Review-only tail. One offset per four blades, written at placement and shared by all their vertices.
    static_assert(ObjectCapacity == MEADOW_SUPPORT_BASE && sizeof(ObjectInstance) == MEADOW_GROUPS * sizeof(UINT));
    const UINT instanceSlots = ObjectCapacity + (mGrassReviewRoute ? ObjectClassCapacity : 0u);
    mObjectInstances = CreateBuffer(md3dDevice.Get(), sizeof(ObjectInstance) * instanceSlots, D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mTuftPrepBuffer = CreateBuffer(md3dDevice.Get(), UINT64(96) * ObjectClassCapacity, D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mTuftLodIds = CreateBuffer(md3dDevice.Get(), UINT64(2) * ObjectClassCapacity * sizeof(UINT), D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mTuftLodArgs = CreateBuffer(md3dDevice.Get(), 10 * sizeof(UINT), D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mTuftLodArgsReset = CreateBuffer(md3dDevice.Get(), 10 * sizeof(UINT), D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
    mObjectCounters = CreateBuffer(md3dDevice.Get(), ROVER_ROCK_END * sizeof(UINT), D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mObjectCandidates = CreateBuffer(md3dDevice.Get(), 16 * ObjectCandidates, D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mObjectDispatch = CreateBuffer(md3dDevice.Get(), 4 * sizeof(UINT), D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mObjGround = CreateBuffer(md3dDevice.Get(), UINT64(ObjGroundSlots) * 2 * 32, D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mObjGroundClaims = CreateBuffer(md3dDevice.Get(), UINT64(ObjGroundSlots) * 4, D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mObjGroundZero = CreateBuffer(md3dDevice.Get(), UINT64(ObjGroundSlots) * 32, D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mObjectCountersReset = CreateBuffer(md3dDevice.Get(), (ObjectCounters + 4) * sizeof(UINT), D3D12_HEAP_TYPE_UPLOAD,
        D3D12_RESOURCE_STATE_GENERIC_READ);
    for (UINT s = 0; s < InFlightCount; ++s)
        mObjectReadbacks[s] = CreateBuffer(md3dDevice.Get(), ROVER_ROCK_END * sizeof(UINT), D3D12_HEAP_TYPE_READBACK,
            D3D12_RESOURCE_STATE_COPY_DEST);
    mObjectReadback = mObjectReadbacks[0];
    // MYPLANETENGINE_OBJECT_LIST, in batch mode: the objects of each capture, for the pop measure (tools/banc_objets.py).
    if (mSettings.batch && (mSettings.objectCensus || mSettings.objectList))
        mObjectInstancesReadback = CreateBuffer(md3dDevice.Get(), sizeof(ObjectInstance) * ObjectCapacity, D3D12_HEAP_TYPE_READBACK,
            D3D12_RESOURCE_STATE_COPY_DEST);
    std::vector<ShapeVertex> shapeVertices, tuftVertices, woodVertices, outcropVertices;
    std::vector<UINT> shapeIndices, tuftIndices, woodIndices, outcropIndices;
    BuildRocks(shapeVertices, shapeIndices);
    for (UINT v = 0; v < RockVariants; ++v) mRockHeight[v] = shapeVertices[v * RockVertices].height;
    BuildTufts(tuftVertices, tuftIndices);
    float projected[2][4]={};
    unsigned variants[4]={};
    for (unsigned v=0;v<TuftVariants;++v) {
        const unsigned group=(v<4 || v==12 || v==13)?0:v<6?1:v<8?2:3;
        ++variants[group];
        for (size_t j=0;j<tuftIndices.size();j+=3) {
            const size_t base=v*TuftVertices;
            const auto a=XMLoadFloat3(&tuftVertices[base+tuftIndices[j]].pos);
            const auto b=XMLoadFloat3(&tuftVertices[base+tuftIndices[j+1]].pos);
            const auto c=XMLoadFloat3(&tuftVertices[base+tuftIndices[j+2]].pos);
            XMFLOAT3 area;
            XMStoreFloat3(&area,XMVector3Cross(b-a,c-a));
            projected[0][group]+=0.5f*std::abs(area.y);
            projected[1][group]+=std::sqrt(area.x*area.x+area.z*area.z)/XM_PI;
        }
    }
    for (unsigned k=0;k<2;++k)
        mTuftProjection[k]={projected[k][0]/variants[0],projected[k][1]/variants[1],
                            projected[k][2]/variants[2],projected[k][3]/variants[3]};
    if (mGrassReviewRoute) {
        // Keep the four wet-meadow ribbons and their index buffer. Gather four blade bases around each new root.
        // Only vertices change here. Placement supplies the actual centre on the rendered terrain.
        for (UINT i = 0; i < MEADOW_SHAPES * TuftVertices; ++i) {
            const UINT base = i - i % TUFT_BLADE_VERTS;
            ShapeVertex v = tuftVertices[i];
            v.pos.x -= 0.88f * (tuftVertices[base].pos.x + tuftVertices[base + 1].pos.x) * 0.5f;
            v.pos.z -= 0.88f * (tuftVertices[base].pos.z + tuftVertices[base + 1].pos.z) * 0.5f;
            tuftVertices.push_back(v);
        }
    }
    if (mGrassSurfaceRoute) BuildMeadowShoots(tuftVertices);
    BuildDeadwood(woodVertices, woodIndices);
    BuildOutcrops(outcropVertices, outcropIndices);
    const UINT rockIndexCount = UINT(shapeIndices.size());
    mTuftShapeOffset = sizeof(ShapeVertex) * shapeVertices.size();
    shapeVertices.insert(shapeVertices.end(), tuftVertices.begin(), tuftVertices.end());
    shapeIndices.insert(shapeIndices.end(), tuftIndices.begin(), tuftIndices.end());
    const UINT tuftFarFirstIndex = UINT(shapeIndices.size());
    std::vector<UINT> tuftFarIndices;
    tuftFarIndices.reserve(TuftBlades * 9u);
    for (UINT b = 0; b < TuftBlades; ++b) {
        const UINT v = TUFT_BLADE_VERTS * b;
        tuftFarIndices.insert(tuftFarIndices.end(), {
            v, v + 4, v + 1,  v + 1, v + 4, v + 5,  v + 4, v + 8, v + 5 });
    }
    shapeIndices.insert(shapeIndices.end(), tuftFarIndices.begin(), tuftFarIndices.end());
    mDeadwoodShapeOffset = sizeof(ShapeVertex) * shapeVertices.size();
    const UINT woodFirstIndex = UINT(shapeIndices.size());
    shapeVertices.insert(shapeVertices.end(), woodVertices.begin(), woodVertices.end());
    shapeIndices.insert(shapeIndices.end(), woodIndices.begin(), woodIndices.end());
    mOutcropShapeOffset = sizeof(ShapeVertex) * shapeVertices.size();
    const UINT outcropFirstIndex = UINT(shapeIndices.size());
    shapeVertices.insert(shapeVertices.end(), outcropVertices.begin(), outcropVertices.end());
    shapeIndices.insert(shapeIndices.end(), outcropIndices.begin(), outcropIndices.end());
    {
        UINT* reset = nullptr;
        CD3DX12_RANGE none(0, 0);
        mObjectCountersReset->Map(0, &none, reinterpret_cast<void**>(&reset));
        std::fill(reset, reset + ObjectCounters + 4, 0u);
        reset[0] = rockIndexCount; // the indices per instance; the instance count at 0
        reset[TuftArguments] = UINT(tuftIndices.size());
        reset[TuftArguments + 2] = rockIndexCount; // the tufts' first index
        reset[DeadwoodArguments] = UINT(woodIndices.size());
        reset[DeadwoodArguments + 2] = woodFirstIndex;
        reset[OutcropArguments] = UINT(outcropIndices.size());
        reset[OutcropArguments + 2] = outcropFirstIndex;
        reset[TUFT_PREP_DISPATCH + 1] = reset[TUFT_PREP_DISPATCH + 2] = 1; // indirect dispatch for TuftPrep: (0, 1, 1)
        reset[ObjectCounters + 1] = reset[ObjectCounters + 2] = 1; // the dispatch: no group, 1, 1; no candidate
        mObjectCountersReset->Unmap(0, nullptr);
    }
    {
        UINT* lodReset = nullptr;
        CD3DX12_RANGE none(0, 0);
        mTuftLodArgsReset->Map(0, &none, reinterpret_cast<void**>(&lodReset));
        const UINT args[10] = {
            UINT(tuftIndices.size()), 0u, rockIndexCount, 0u, 0u,
            UINT(tuftFarIndices.size()), 0u, tuftFarFirstIndex, 0u, 0u };
        std::copy_n(args, 10, lodReset);
        mTuftLodArgsReset->Unmap(0, nullptr);
    }

    // GPU timestamps.
    D3D12_QUERY_HEAP_DESC queryDesc = {};
    queryDesc.Type = D3D12_QUERY_HEAP_TYPE_TIMESTAMP;
    queryDesc.Count = InFlightCount * ScreenTimestampCount;
    Check(md3dDevice->CreateQueryHeap(&queryDesc, IID_PPV_ARGS(&mTimestampHeap)), "Timestamp heap creation failed.");
    for (UINT s = 0; s < InFlightCount; ++s)
        mTimestampBuffers[s] = CreateBuffer(md3dDevice.Get(), ScreenTimestampCount * sizeof(UINT64), D3D12_HEAP_TYPE_READBACK, D3D12_RESOURCE_STATE_COPY_DEST);
    mTimestampBuffer = mTimestampBuffers[0];
    mCommandQueue->GetTimestampFrequency(&mTimestampFrequency);

    if (mSettings.Automated() || !mSettings.flightVideo.empty()) {
        const D3D12_RESOURCE_DESC backBufferDesc = mRenderTargets[0]->GetDesc();
        UINT64 captureSize = 0;
        md3dDevice->GetCopyableFootprints(&backBufferDesc, 0, 1, 0, &mCaptureFootprint, nullptr, nullptr, &captureSize);
        mCaptureBuffer = CreateBuffer(md3dDevice.Get(), captureSize, D3D12_HEAP_TYPE_READBACK, D3D12_RESOURCE_STATE_COPY_DEST);
    }

    // Index buffer, built once for the face and every ring: the vertices move, the topology never does.
    // Each ring joins the previous one vertex to vertex, so the mesh has no seam. Drawing fewer rings
    // just means drawing fewer indices.
    const UINT n = FaceCells;
    std::vector<UINT> indices;
    indices.reserve(6 * (n * n + MaxRings * RingVertexCount));
    for (UINT y = 0; y < n; ++y) {
        for (UINT x = 0; x < n; ++x) {
            const UINT v0 = y * (n + 1) + x, v1 = v0 + 1, v2 = v0 + n + 1, v3 = v2 + 1;
            indices.insert(indices.end(), { v0, v2, v1, v2, v3, v1 });
        }
    }
    auto ringVertex = [&](UINT ring, UINT b) {
        b %= RingVertexCount;
        return ring == 0 ? FaceBorderVertex(b, n) : FaceVertexCount + (ring - 1) * RingVertexCount + b;
    };
    for (UINT ring = 1; ring <= MaxRings; ++ring) {
        for (UINT b = 0; b < RingVertexCount; ++b) {
            const UINT inner0 = ringVertex(ring - 1, b), inner1 = ringVertex(ring - 1, b + 1);
            const UINT outer0 = ringVertex(ring, b), outer1 = ringVertex(ring, b + 1);
            indices.insert(indices.end(), { inner0, outer0, outer1, inner0, outer1, inner1 });
        }
    }
    const UINT64 indexBufferSize = sizeof(UINT) * indices.size();
    mIndexBuffer = CreateBuffer(md3dDevice.Get(), indexBufferSize, D3D12_HEAP_TYPE_DEFAULT, D3D12_RESOURCE_STATE_COMMON);
    ComPtr<ID3D12Resource> indexUpload = CreateBuffer(md3dDevice.Get(), indexBufferSize, D3D12_HEAP_TYPE_UPLOAD,
        D3D12_RESOURCE_STATE_GENERIC_READ);
    void* mapped = nullptr;
    indexUpload->Map(0, &noRead, &mapped);
    memcpy(mapped, indices.data(), indexBufferSize);
    indexUpload->Unmap(0, nullptr);

    // The shapes, uploaded with the index buffer.
    auto upload = [&](ComPtr<ID3D12Resource>& buffer, const void* data, UINT64 size) {
        buffer = CreateBuffer(md3dDevice.Get(), size, D3D12_HEAP_TYPE_DEFAULT, D3D12_RESOURCE_STATE_COMMON);
        ComPtr<ID3D12Resource> staging = CreateBuffer(md3dDevice.Get(), size, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
        void* bytes = nullptr;
        staging->Map(0, &noRead, &bytes);
        memcpy(bytes, data, size_t(size));
        staging->Unmap(0, nullptr);
        return staging;
    };
    ComPtr<ID3D12Resource> shapeVertexUpload = upload(mShapeVertices, shapeVertices.data(), sizeof(ShapeVertex) * shapeVertices.size());
    ComPtr<ID3D12Resource> shapeIndexUpload = upload(mShapeIndices, shapeIndices.data(), sizeof(UINT) * shapeIndices.size());
    mShapeIndexView = { mShapeIndices->GetGPUVirtualAddress(), UINT(sizeof(UINT) * shapeIndices.size()), DXGI_FORMAT_R32_UINT };

    ComPtr<ID3D12Resource> guardUpload;
    if (mWaterSsrEnabled) {
        constexpr UINT stride = WaterGuardStride;
        static_assert(FaceCells % stride == 0 && MaxRings % stride == 0, "The reflection mesh must close at each face corner.");
        std::vector<UINT> guard;
        guard.reserve(indices.size() / (stride * stride));
        for (UINT y = 0; y < n; y += stride) for (UINT x = 0; x < n; x += stride) {
            const UINT a = y * (n + 1) + x, b = a + stride * (n + 1);
            guard.insert(guard.end(), { a, b, a + stride, b, b + stride, a + stride });
        }
        for (UINT ring = stride; ring <= MaxRings; ring += stride) for (UINT b = 0; b < RingVertexCount; b += stride) {
            const UINT i = ringVertex(ring - stride, b), j = ringVertex(ring - stride, b + stride);
            const UINT k = ringVertex(ring, b), l = ringVertex(ring, b + stride);
            guard.insert(guard.end(), { i, k, l, i, l, j });
        }
        const UINT bytes = UINT(guard.size() * sizeof(UINT));
        guardUpload = upload(mWaterGuardIndices, guard.data(), bytes);
        mWaterGuardIndexView = { mWaterGuardIndices->GetGPUVirtualAddress(), bytes, DXGI_FORMAT_R32_UINT };
    }

    mCommandAllocator->Reset();
    mCommandList->Reset(mCommandAllocator.Get(), nullptr);
    mCommandList->CopyResource(mIndexBuffer.Get(), indexUpload.Get());
    if (guardUpload) mCommandList->CopyResource(mWaterGuardIndices.Get(), guardUpload.Get());
    mCommandList->CopyResource(mShapeVertices.Get(), shapeVertexUpload.Get());
    mCommandList->CopyResource(mShapeIndices.Get(), shapeIndexUpload.Get());
    // The selected ship's cooked package, found above the executable (ShipProfiles.h).
    const std::wstring shipPack = FindAbove(mShip.Profile().packPath);
    if (!shipPack.empty()) mShip.Load(shipPack);
    ParkedV9 fleet;
    if(mShip.HasTransportRig())fleet.Bake(mShip);
    else {
        const auto pack=FindAbove(ShuttleShip.packPath);
        if(!pack.empty())fleet.Load(pack);
    }
    mShip.Initialize(md3dDevice.Get(), mCommandList.Get(), mSrvHeap.Get(), ShipSrv, mClientWidth, mClientHeight, HdrFormat, SunFormat, mDepthStencilBuffer.Get());
    mDome.Initialize(md3dDevice.Get(), HdrFormat, SunFormat, Ship::OverlayFormat, DXGI_FORMAT_D32_FLOAT);
    mTrail.Initialize(md3dDevice.Get(), Ship::OverlayFormat, DXGI_FORMAT_D32_FLOAT);
    LoadShuttleTraffic();
    auto resolveOptionalBank = [&](const std::wstring& explicitPath, const wchar_t* repoMarker, const wchar_t* sharedMarker, size_t suffixLen) {
        if (!explicitPath.empty()) return explicitPath;
        std::wstring found = FindAbove(repoMarker);
        if (found.empty()) found = FindAbove(sharedMarker);
        return found.size() > suffixLen ? found.substr(0, found.size() - suffixLen) : std::wstring{};
    };
    // Flush startup upload batches between heavy banks so staging buffers never stack up to multi-GB RAM spikes.
    auto flushStartupUploads = [&]() {
        Check(mCommandList->Close(), "Startup command list close failed.");
        ID3D12CommandList* batch[] = { mCommandList.Get() };
        mCommandQueue->ExecuteCommandLists(1, batch);
        WaitForPreviousFrame();
        Check(mCommandAllocator->Reset(), "Startup command allocator reset failed.");
        Check(mCommandList->Reset(mCommandAllocator.Get(), nullptr), "Startup command list reset failed.");
    };
    auto flushCb = [](void* ctx) { (*static_cast<decltype(flushStartupUploads)*>(ctx))(); };
    // Flush ship + terrain/shape uploads and release their CPU/staging buffers before loading the city bank.
    flushStartupUploads();
    std::vector<UINT>().swap(indices);
    std::vector<ShapeVertex>().swap(shapeVertices);
    std::vector<ShapeVertex>().swap(tuftVertices);
    std::vector<ShapeVertex>().swap(woodVertices);
    std::vector<ShapeVertex>().swap(outcropVertices);
    std::vector<UINT>().swap(shapeIndices);
    std::vector<UINT>().swap(tuftIndices);
    std::vector<UINT>().swap(tuftFarIndices);
    std::vector<UINT>().swap(woodIndices);
    std::vector<UINT>().swap(outcropIndices);
    indexUpload.Reset();
    guardUpload.Reset();
    shapeVertexUpload.Reset();
    shapeIndexUpload.Reset();
    mShip.ReleaseUploads();
    // Downloaded banks (tools/banques.ps1) live in assets\banks; an explicit path or a shared folder above still wins.
    const std::wstring cityFolder = resolveOptionalBank(mSettings.cityAssets, L"assets\\banks\\ville\\scene.bin", L"ville\\scene.bin", wcslen(L"\\scene.bin"));
    const std::wstring charFolder = resolveOptionalBank(mSettings.characterAssets, L"assets\\banks\\personnages\\characters.bin", L"personnages\\characters.bin", wcslen(L"\\characters.bin"));
    mCity.Initialize(md3dDevice.Get(), mCommandList.Get(), mSrvHeap.Get(), CitySrv, cityFolder, mSettings.seed, HdrFormat, SunFormat,
                     float(PlanetRadius), mSettings.cityAssets.empty(), flushCb, &flushStartupUploads,&fleet);
    flushStartupUploads();
    mCity.ReleaseUploads();
    // Both terrain and placement read the same optional field. An older terrestrial
    // bank or any lunar city retains the original occupancy/terrain contract.
    {
        D3D12_SHADER_RESOURCE_VIEW_DESC srv={};
        srv.Format=DXGI_FORMAT_R32_TYPELESS;
        srv.ViewDimension=D3D12_SRV_DIMENSION_BUFFER;
        srv.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
        srv.Buffer.Flags=D3D12_BUFFER_SRV_FLAG_RAW;
        srv.Buffer.NumElements=1;
        const auto file=cityFolder+L"\\gardens.bin";
        if(mCity.Ready() && GetFileAttributesW(file.c_str())!=INVALID_FILE_ATTRIBUTES) {
            std::ifstream input(file.c_str(),std::ios::binary);
            struct Header {
                char magic[8]; UINT grid,side,pages,instances;
                float x,y,cell; UINT seed; double lat,lon;
            } header={};
            static_assert(sizeof(Header)==56);
            const auto& g=mCity.LandGrid();
            if(!input.read(reinterpret_cast<char*>(&header),sizeof(header)) || std::memcmp(header.magic,"CITYGRD2",8)
                || header.grid!=256 || header.side!=32 || header.pages>65536 || header.seed!=mSettings.seed
                || header.lat!=mCity.Latitude() || header.lon!=mCity.Longitude()
                || header.x!=g.x || header.y!=g.y || header.cell!=g.z)
                throw std::runtime_error("Garden field does not match the loaded city.");
            const UINT words=65536+header.pages*33*33;
            std::vector<UINT> pageTable(65536);
            if(!input.read(reinterpret_cast<char*>(pageTable.data()),pageTable.size()*4))
                throw std::runtime_error("Incomplete garden field index.");
            UINT next=65536;
            for(UINT page:pageTable) if(page) {
                if(page!=next) throw std::runtime_error("Invalid garden field page.");
                next+=33*33;
            }
            if(next!=words) throw std::runtime_error("Invalid garden field size.");
            input.seekg(sizeof(header));
            const UINT bytes=words*4;
            mCityGardens=CreateBuffer(md3dDevice.Get(),bytes,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_COPY_DEST);
            constexpr UINT batch=16*1024*1024;
            auto staging=CreateBuffer(md3dDevice.Get(),std::min(bytes,batch),D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
            for(UINT offset=0;offset<bytes;offset+=batch) {
                const UINT length=std::min(batch,bytes-offset);
                void* mapped=nullptr;
                CD3DX12_RANGE none(0,0);
                Check(staging->Map(0,&none,&mapped),"Garden upload mapping failed.");
                input.read(static_cast<char*>(mapped),length);
                staging->Unmap(0,nullptr);
                if(!input) throw std::runtime_error("Truncated garden field.");
                mCommandList->CopyBufferRegion(mCityGardens.Get(),offset,staging.Get(),0,length);
                flushStartupUploads();
            }
            auto read=CD3DX12_RESOURCE_BARRIER::Transition(mCityGardens.Get(),D3D12_RESOURCE_STATE_COPY_DEST,ForestColumnRead);
            mCommandList->ResourceBarrier(1,&read);
            srv.Buffer.NumElements=words;
        }
        md3dDevice->CreateShaderResourceView(mCityGardens.Get(),&srv,cpuDescriptor(GardenSrv));
    }
    mCharacters.Initialize(md3dDevice.Get(), mCommandList.Get(), mSrvHeap.Get(), CharactersSrv, charFolder, HdrFormat, SunFormat, VelocityFormat, mCity);
    flushStartupUploads();
    mCharacters.ReleaseUploads();
    mWeapon.Initialize(md3dDevice.Get(), mCommandList.Get(), mSrvHeap.Get(), WeaponSrv,
                       FindAbove(L"assets\\weapons\\pistol_em.wpn"), HdrFormat, SunFormat, VelocityFormat);
    if (mWeapon.Ready()) mWeapon.ApplyAnchors(mWeaponState.anchors);
    flushStartupUploads();
    mWeapon.ReleaseUploads();
    mEmBallistics.Initialize(md3dDevice.Get());
    mEmVfx.Initialize(md3dDevice.Get(), HdrFormat, Ship::OverlayFormat, DXGI_FORMAT_D32_FLOAT);
    // The bank on moon 1: its scene carries that moon's seed and its anchor in the moon's frame.
    const auto& moonBody=Celestial::Moons[MoonCityBody];
    const std::wstring moonBankFolder = resolveOptionalBank(mSettings.cityMoonAssets,L"assets\\banks\\spatioport\\scene.bin",L"ville-lune\\scene.bin",wcslen(L"\\scene.bin"));
    mMoonCity.Initialize(md3dDevice.Get(),mCommandList.Get(),mSrvHeap.Get(),MoonCitySrv,
                         moonBankFolder,moonBody.seed,
                         HdrFormat,SunFormat,float(moonBody.radius),mSettings.cityMoonAssets.empty(),flushCb,&flushStartupUploads,&fleet);
    fleet={};
    flushStartupUploads();
    mMoonCity.ReleaseUploads();
    GradeMoonSurface();
    GroundRovers();
    LoadMoonDomes(moonBankFolder);
    if (!mShip.Ready()) mView = View::Free;
    const auto opticsCpu=CD3DX12_CPU_DESCRIPTOR_HANDLE(mSrvHeap->GetCPUDescriptorHandleForHeapStart(),CanopyOpticsSrv,
        md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV));
    D3D12_SHADER_RESOURCE_VIEW_DESC emptyOptics={};
    emptyOptics.Format=DXGI_FORMAT_R32G32B32A32_FLOAT;emptyOptics.ViewDimension=D3D12_SRV_DIMENSION_TEXTURE3D;
    emptyOptics.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;emptyOptics.Texture3D.MipLevels=1;
    md3dDevice->CreateShaderResourceView(nullptr,&emptyOptics,opticsCpu);

    // Atmosphere tables, once: they depend only on the atmosphere's settings. Each reads the previous ones.
    ID3D12DescriptorHeap* heaps[] = { mSrvHeap.Get() };
    mCommandList->SetDescriptorHeaps(1, heaps);
    mCommandList->SetComputeRootSignature(lutRootSignature.Get());
    mCommandList->SetComputeRootDescriptorTable(0, gpuDescriptor(LutSrv));
    mCommandList->SetComputeRootDescriptorTable(1, gpuDescriptor(LutUav));
    for (UINT i = 0; i < 3; ++i) {
        mCommandList->SetPipelineState(lutPSOs[i].Get());
        mCommandList->Dispatch((kLutSizes[i][0] + 7) / 8, (kLutSizes[i][1] + 7) / 8, kLutGroundSlices);
        auto toRead = CD3DX12_RESOURCE_BARRIER::Transition(mAtmosphereLuts[i].Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
            D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
        mCommandList->ResourceBarrier(1, &toRead);
    }

    // Galactic sky cubemap, baked once at startup (512x512x6 RGBA16F, scaled by 1e8 for full FP16 precision).
    ComPtr<ID3D12RootSignature> galaxyBakeRoot;
    ComPtr<ID3D12PipelineState> galaxyBakePSO;
    {
        const UINT galaxySide = 512;
        CD3DX12_HEAP_PROPERTIES defaultHeap(D3D12_HEAP_TYPE_DEFAULT);
        const CD3DX12_RESOURCE_DESC cubeDesc = CD3DX12_RESOURCE_DESC::Tex2D(
            DXGI_FORMAT_R16G16B16A16_FLOAT, galaxySide, galaxySide, 6, 1, 1, 0, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
        Check(md3dDevice->CreateCommittedResource(&defaultHeap, D3D12_HEAP_FLAG_NONE, &cubeDesc,
            D3D12_RESOURCE_STATE_UNORDERED_ACCESS, nullptr, IID_PPV_ARGS(&mGalaxyCube)), "Galaxy cubemap creation failed.");
        const UINT srvStep = md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);
        D3D12_UNORDERED_ACCESS_VIEW_DESC uav = {};
        uav.Format = DXGI_FORMAT_R16G16B16A16_FLOAT;
        uav.ViewDimension = D3D12_UAV_DIMENSION_TEXTURE2DARRAY;
        uav.Texture2DArray.ArraySize = 6;
        md3dDevice->CreateUnorderedAccessView(mGalaxyCube.Get(), nullptr, &uav,
            CD3DX12_CPU_DESCRIPTOR_HANDLE(mSrvHeap->GetCPUDescriptorHandleForHeapStart(), GalaxyCubeUav, srvStep));
        D3D12_SHADER_RESOURCE_VIEW_DESC srv = {};
        srv.Format = DXGI_FORMAT_R16G16B16A16_FLOAT;
        srv.ViewDimension = D3D12_SRV_DIMENSION_TEXTURECUBE;
        srv.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
        srv.TextureCube.MipLevels = 1;
        md3dDevice->CreateShaderResourceView(mGalaxyCube.Get(), &srv,
            CD3DX12_CPU_DESCRIPTOR_HANDLE(mSrvHeap->GetCPUDescriptorHandleForHeapStart(), GalaxyCubeSrv, srvStep));
        CD3DX12_DESCRIPTOR_RANGE uavRange(D3D12_DESCRIPTOR_RANGE_TYPE_UAV, 1, 0);
        CD3DX12_ROOT_PARAMETER p;
        p.InitAsDescriptorTable(1, &uavRange);
        galaxyBakeRoot = CreateRootSignature(md3dDevice.Get(), CD3DX12_ROOT_SIGNATURE_DESC(1, &p));
        const auto bakeCs = LoadShader(L"CelestialGalaxyBake.cso");
        D3D12_COMPUTE_PIPELINE_STATE_DESC desc = {};
        desc.pRootSignature = galaxyBakeRoot.Get();
        desc.CS = CD3DX12_SHADER_BYTECODE(bakeCs.Get());
        Check(md3dDevice->CreateComputePipelineState(&desc, IID_PPV_ARGS(&galaxyBakePSO)), "Galaxy bake PSO creation failed.");
        mCommandList->SetComputeRootSignature(galaxyBakeRoot.Get());
        mCommandList->SetPipelineState(galaxyBakePSO.Get());
        mCommandList->SetComputeRootDescriptorTable(0, gpuDescriptor(GalaxyCubeUav));
        mCommandList->Dispatch(galaxySide / 8, galaxySide / 8, 6);
        const auto cubeToRead = CD3DX12_RESOURCE_BARRIER::Transition(
            mGalaxyCube.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
        mCommandList->ResourceBarrier(1, &cubeToRead);
    }

    // Close-up materials, once: mip 0 from the recipes, then each mip from the previous one.
    mCommandList->SetComputeRootSignature(generatorRootSignature.Get());
    mCommandList->SetPipelineState(generatorPSO.Get());
    for (UINT m = 0; m < MaterialMips; ++m) {
        const UINT constants[2] = { m, MaterialSize >> m };
        mCommandList->SetComputeRoot32BitConstants(0, 2, constants, 0);
        mCommandList->SetComputeRootDescriptorTable(1, gpuDescriptor(MaterialUav + 2 * m));
        mCommandList->SetComputeRootDescriptorTable(2, gpuDescriptor(MaterialUav + 2 * (m > 0 ? m - 1 : 0)));
        mCommandList->Dispatch((constants[1] + 7) / 8, (constants[1] + 7) / 8, MaterialCount);
        const CD3DX12_RESOURCE_BARRIER mipDone[2] = { CD3DX12_RESOURCE_BARRIER::UAV(mMaterials[0].Get()),
                                                      CD3DX12_RESOURCE_BARRIER::UAV(mMaterials[1].Get()) };
        mCommandList->ResourceBarrier(2, mipDone);
    }
    // Then the scans over their generated slices (docs/log/spec-hybride-scans.md); a scan missing leaves its generated tile.
    const CD3DX12_RESOURCE_BARRIER materialsToCopy[2] = {
        CD3DX12_RESOURCE_BARRIER::Transition(mMaterials[0].Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_COPY_DEST),
        CD3DX12_RESOURCE_BARRIER::Transition(mMaterials[1].Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_COPY_DEST) };
    mCommandList->ResourceBarrier(2, materialsToCopy);
    std::vector<ComPtr<ID3D12Resource>> scanUploads;
    ID3D12Resource* const materials[2] = { mMaterials[0].Get(), mMaterials[1].Get() };
    const std::wstring missing = LoadScans(md3dDevice.Get(), mCommandList.Get(), materials, MaterialSize, MaterialMips,
        mSettings.scans, scanUploads);
    if (!missing.empty()) mLabel += (mLabel.empty() ? L"" : L" | ") + (L"scans absents : " + missing);
    const CD3DX12_RESOURCE_BARRIER materialsToRead[2] = {
        CD3DX12_RESOURCE_BARRIER::Transition(mMaterials[0].Get(), D3D12_RESOURCE_STATE_COPY_DEST,
            D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE),
        CD3DX12_RESOURCE_BARRIER::Transition(mMaterials[1].Get(), D3D12_RESOURCE_STATE_COPY_DEST,
            D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE) };
    mCommandList->ResourceBarrier(2, materialsToRead);
    // The clouds' textures, found above the executable as the ship is.
    const std::wstring cloudAssets = FindAbove(L"assets\\clouds");
    if (cloudAssets.empty()) throw std::runtime_error("The clouds' textures are missing: assets/clouds.");
    std::vector<ComPtr<ID3D12Resource>> cloudUploads;
    for(unsigned i=0;i<Celestial::MoonCount;++i) {
        const std::string name=Celestial::Moons[i].atlas;
        const auto path=FindAbove((L"assets\\celestial\\"+std::wstring(name.begin(),name.end())).c_str());
        ComPtr<ID3DBlob> bytes;
        Check(D3DReadFileToBlob(path.c_str(),&bytes),"Airless proxy missing: run tools/prepare_airless.ps1.");
        const auto expected=Celestial::AtlasHeader(Celestial::Moons[i]);
        if(bytes->GetBufferSize()!=sizeof(expected)+Celestial::AirlessAtlasBytes ||
            std::memcmp(bytes->GetBufferPointer(),&expected,sizeof(expected))!=0)
            throw std::runtime_error("Airless proxy does not match its body manifest; run tools/prepare_airless.ps1.");
        const auto begin=static_cast<const uint8_t*>(bytes->GetBufferPointer())+sizeof(expected);
        UploadCloudMap(md3dDevice.Get(),mCommandList.Get(),std::vector<uint8_t>(begin,begin+Celestial::AirlessAtlasBytes),2048,1024,12,mAirlessMaterial[i].Get(),cloudUploads);
        const auto ready=CD3DX12_RESOURCE_BARRIER::Transition(mAirlessMaterial[i].Get(),D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
        mCommandList->ResourceBarrier(1,&ready);
    }
    UploadCloudVolume(md3dDevice.Get(), mCommandList.Get(), cloudAssets + L"\\shape128.rgba8mips", 128u, 8u, mCloudShape.Get(), cloudUploads, true);
    UploadCloudVolume(md3dDevice.Get(), mCommandList.Get(), cloudAssets + L"\\detail32.rgba8mips", 32u, 6u, mCloudDetail.Get(), cloudUploads, true);
    UploadCloudVolume(md3dDevice.Get(), mCommandList.Get(), cloudAssets + L"\\weather64.rgba8mips", 64u, 7u, mCloudProfiles.Get(), cloudUploads, false, true);
    // Their weather map comes from the climate (CreateClimateMap).
    const CD3DX12_RESOURCE_BARRIER cloudsToRead[3] = {
        CD3DX12_RESOURCE_BARRIER::Transition(mCloudShape.Get(), D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE),
        CD3DX12_RESOURCE_BARRIER::Transition(mCloudDetail.Get(), D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE),
        CD3DX12_RESOURCE_BARRIER::Transition(mCloudProfiles.Get(), D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE) };
    mCommandList->ResourceBarrier(3, cloudsToRead);
    {
        const UINT slopeW = 256, slopeH = 128;
        const CD3DX12_RESOURCE_DESC slopeDesc = CD3DX12_RESOURCE_DESC::Tex2D(DXGI_FORMAT_R16G16B16A16_UNORM, slopeW, slopeH, 1, 1);
        Check(md3dDevice->CreateCommittedResource(&hdrHeapProps, D3D12_HEAP_FLAG_NONE, &slopeDesc,
            D3D12_RESOURCE_STATE_COPY_DEST, nullptr, IID_PPV_ARGS(&mSlopeLut)), "Slope LUT creation failed.");
        D3D12_PLACED_SUBRESOURCE_FOOTPRINT fp = {};
        UINT rows = 0;
        UINT64 rowBytes = 0, totalBytes = 0;
        md3dDevice->GetCopyableFootprints(&slopeDesc, 0, 1, 0, &fp, &rows, &rowBytes, &totalBytes);
        ComPtr<ID3D12Resource> slopeUpload = CreateBuffer(md3dDevice.Get(), totalBytes, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
        auto clamp01 = [](float v) { return (std::min)(1.0f, (std::max)(0.0f, v)); };
        auto smoothStep = [&clamp01](float a, float b, float x) {
            const float t = clamp01((x - a) / (b - a));
            return t * t * (3.0f - 2.0f * t);
        };
        const float angles[5] = { 1.0f, 0.70710678f, 0.0f, -0.70710678f, -1.0f };
        const float sines[5]  = { 0.0f, 0.70710678f, 1.0f,  0.70710678f,  0.0f };
        const float wts[5]    = { 1.0f, 2.0f, 2.0f, 2.0f, 1.0f };
        const float radii[6]  = { 0.41716035f, 0.75852762f, 1.03826442f, 1.32322994f, 1.66510922f, 2.22930781f };
        uint8_t* dstBytes = nullptr;
        Check(slopeUpload->Map(0, &noRead, reinterpret_cast<void**>(&dstBytes)), "Slope LUT map failed.");
        for (UINT iy = 0; iy < slopeH; ++iy) {
            uint16_t* rowPtr = reinterpret_cast<uint16_t*>(dstBytes + fp.Offset + UINT64(iy) * fp.Footprint.RowPitch);
            const float v = float(iy) / float(slopeH - 1);
            const float sig = v < 0.9999f ? 0.5f * v / (1.0f - v) : 1000.0f;
            for (UINT ix = 0; ix < slopeW; ++ix) {
                const float u = float(ix) / float(slopeW - 1);
                const float slope = u < 0.9999f ? u / (1.0f - u) : 1000.0f;
                float s0 = 0.0f, s1 = 0.0f, s2 = 0.0f;
                if (sig < 0.005f || slope + 2.23f * sig <= 0.43f || slope - 2.23f * sig >= 1.7f) {
                    s0 = smoothStep(0.65f, 1.0f, slope);
                    s1 = smoothStep(0.43f, 0.75f, slope);
                    s2 = smoothStep(1.0f, 1.7f, slope);
                } else {
                    for (int i = 0; i < 6; ++i) {
                        const float r = sig * radii[i];
                        for (int k = 0; k < 5; ++k) {
                            const float m = std::hypot(slope + r * angles[k], r * sines[k]);
                            s0 += wts[k] * smoothStep(0.65f, 1.0f, m);
                            s1 += wts[k] * smoothStep(0.43f, 0.75f, m);
                            s2 += wts[k] * smoothStep(1.0f, 1.7f, m);
                        }
                    }
                    s0 /= 48.0f; s1 /= 48.0f; s2 /= 48.0f;
                }
                rowPtr[4 * ix + 0] = uint16_t(std::lround(clamp01(s0) * 65535.0f));
                rowPtr[4 * ix + 1] = uint16_t(std::lround(clamp01(s1) * 65535.0f));
                rowPtr[4 * ix + 2] = uint16_t(std::lround(clamp01(s2) * 65535.0f));
                rowPtr[4 * ix + 3] = 65535u;
            }
        }
        slopeUpload->Unmap(0, nullptr);
        const CD3DX12_TEXTURE_COPY_LOCATION dstLoc(mSlopeLut.Get(), 0);
        const CD3DX12_TEXTURE_COPY_LOCATION srcLoc(slopeUpload.Get(), fp);
        mCommandList->CopyTextureRegion(&dstLoc, 0, 0, 0, &srcLoc, nullptr);
        cloudUploads.push_back(slopeUpload);
        const auto slopeToRead = CD3DX12_RESOURCE_BARRIER::Transition(
            mSlopeLut.Get(), D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
        mCommandList->ResourceBarrier(1, &slopeToRead);
        md3dDevice->CreateShaderResourceView(mSlopeLut.Get(), nullptr, cpuDescriptor(SlopeLutSrv));
    }
    mCommandList->Close();
    ID3D12CommandList* lists[] = { mCommandList.Get() };
    mCommandQueue->ExecuteCommandLists(1, lists);
    WaitForPreviousFrame();
    scanUploads.clear();
    cloudUploads.clear();
    mShip.ReleaseUploads();
    mCity.ReleaseUploads();
    mCharacters.ReleaseUploads();
    mMoonCity.ReleaseUploads();

    mOcean=std::make_unique<Ocean>();
    mOcean->Initialize(md3dDevice.Get(),mSrvHeap.Get(),OceanSrv);
    const UINT surfSrv=OceanSrv+Ocean::SurfDescriptor, step=md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);
    const CD3DX12_CPU_DESCRIPTOR_HANDLE surfCpu(mSrvHeap->GetCPUDescriptorHandleForHeapStart(),surfSrv,step);
    mSurf.Initialize(md3dDevice.Get(),mClientWidth,mClientHeight,surfCpu,CD3DX12_CPU_DESCRIPTOR_HANDLE(surfCpu,1,step),
        CD3DX12_GPU_DESCRIPTOR_HANDLE(mSrvHeap->GetGPUDescriptorHandleForHeapStart(),surfSrv+1,step));
    mOcean->SetWind(mOceanSpeed,mOceanDirection,mOceanSwell);
    mIndexBufferView.BufferLocation = mIndexBuffer->GetGPUVirtualAddress();
    mIndexBufferView.SizeInBytes = static_cast<UINT>(indexBufferSize);
    mIndexBufferView.Format = DXGI_FORMAT_R32_UINT;
    // The relief reads the tectonic map and the erosion's, the planet map with them. The erosion's form pass is compiled
    // while the tectonic map is computed: neither depends on the other.
    std::future<ComPtr<ID3D12PipelineState>> erosionForm = std::async(std::launch::async, [this] {
        ComPtr<ID3DBlob> shader = LoadShader(L"ErosionForm.cso");
        D3D12_COMPUTE_PIPELINE_STATE_DESC psoDesc = {};
        psoDesc.pRootSignature = mComputeRootSignature.Get();
        psoDesc.CS = CD3DX12_SHADER_BYTECODE(shader.Get());
        ComPtr<ID3D12PipelineState> pso;
        Check(md3dDevice->CreateComputePipelineState(&psoDesc, IID_PPV_ARGS(&pso)), "Erosion form PSO creation failed.");
        return pso;
    });
    Tectonics::Map tectonics = CreateTectonicMap();
    CreateErosionMap(tectonics, erosionForm.get().Get());
    std::vector<uint16_t>().swap(tectonics.texels);
    std::vector<uint16_t>().swap(tectonics.views);
    if (!mSettings.cityProbe.empty()) { ExportCityGround(GpuDescriptor(TectonicSrv)); PostQuitMessage(0); return true; }
    InitCine(GpuDescriptor(TectonicSrv));
    CreatePlanetMap(tectonics);
    InitializeWorld(GpuDescriptor(TectonicSrv),GpuDescriptor(PlanetMapSrv),GpuDescriptor(CloudSrv),GpuDescriptor(MaterialSrv),
                    GardenSrv-MaterialSrv);
    InitializeFlightContact();
    if (ExportContactColumns()) { PostQuitMessage(0); return true; }

    // Load planetary foliage last, after relief/erosion/climate maps release their transient CPU buffers,
    // so startup commit does not stack foliage VRAM with the ~1 GB erosion/drainage peak.
    {
        // The installer writes the bank marker after verifying and extracting all plant streams.
        // Locally cooked catalogues remain available when the distributed bank is absent.
        std::wstring catalogue = mSettings.foliageAssets;
        if (catalogue.empty()) {
            const auto marker = FindAbove(L"assets\\banks\\vegetation\\.banque.sha256");
            if (!marker.empty()) catalogue = marker.substr(0, marker.size() - wcslen(L"\\.banque.sha256"));
        }
        if (catalogue.empty()) {
            const std::wstring game=FindAbove(L"assets\\foliage\\game_biomes_v1\\biomes.txt");
            if (!game.empty()) {
                const auto root=game.substr(0,game.size()-std::wstring(L"\\biomes.txt").size());
                if (GetFileAttributesW((root+L"\\game_fir\\mesh.bin").c_str())!=INVALID_FILE_ATTRIBUTES) catalogue=root;
            }
        }
        if (catalogue.empty()) {
            const std::wstring biomes=FindAbove(L"assets\\foliage\\biomes_v1\\biomes.txt");
            if (!biomes.empty()) {
                const auto root=biomes.substr(0,biomes.size()-std::wstring(L"\\biomes.txt").size());
                if (GetFileAttributesW((root+L"\\game_fir\\mesh.bin").c_str())!=INVALID_FILE_ATTRIBUTES) catalogue=root;
            }
        }
        if (catalogue.empty()) {
            const std::wstring built = FindAbove(L"assets\\foliage\\climate_shrubs_v2\\game_fir\\mesh.bin");
            catalogue = !built.empty() ? built.substr(0, built.size() - std::wstring(L"\\game_fir\\mesh.bin").size())
                                       : FindAbove(L"plantes\\climate_shrubs_v2");
        }
        if (catalogue.empty()) catalogue = L"assets\\foliage\\climate_shrubs_v2";
        Check(mCommandAllocator->Reset(), "Foliage command allocator reset failed.");
        Check(mCommandList->Reset(mCommandAllocator.Get(), nullptr), "Foliage command list reset failed.");
        try {
            mPlanetFoliage.Initialize(md3dDevice.Get(), mCommandList.Get(), mObjectDispatchSignature.Get(), catalogue, HdrFormat, SunFormat, DXGI_FORMAT_D32_FLOAT,
                CD3DX12_CPU_DESCRIPTOR_HANDLE(mSrvHeap->GetCPUDescriptorHandleForHeapStart(), PlanetImpostorSrv,
                    md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV)),
                GpuDescriptor(PlanetImpostorSrv), opticsCpu, mSettings.foliageTestLod, flushCb, &flushStartupUploads);
        } catch (const std::exception& e) {
            md3dDevice->CreateShaderResourceView(nullptr, &emptyOptics, opticsCpu);
            wchar_t reason[512] = {};
            MultiByteToWideChar(CP_UTF8, 0, e.what(), -1, reason, _countof(reason));
            mLabel += (mLabel.empty() ? L"" : L" | ") + (L"v\u00E9g\u00E9tation absente : " + std::wstring(reason));
        }
        Check(mCommandList->Close(), "Foliage command list close failed.");
        ID3D12CommandList* foliageLists[] = { mCommandList.Get() };
        mCommandQueue->ExecuteCommandLists(1, foliageLists);
        WaitForPreviousFrame();
        mPlanetFoliage.ReleaseUploads();
        if (mPlanetFoliage.Enabled()) {
            mPlanetPlantPlacement.Initialize(md3dDevice.Get(), mObjectRootSignature.Get());
            if (FoliageHiZ::DescriptorCount(mClientWidth, mClientHeight) > 32) throw std::runtime_error("Hi-Z descriptor reservation exceeded.");
            mFoliageHiZ.Initialize(md3dDevice.Get(), mClientWidth, mClientHeight, mDepthStencilBuffer.Get(),
                CD3DX12_CPU_DESCRIPTOR_HANDLE(mSrvHeap->GetCPUDescriptorHandleForHeapStart(), FoliageHiZSrv,
                    md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV)), GpuDescriptor(FoliageHiZSrv));
        }
    }
    return true;
}

ID3D12PipelineState* D3DApp::EnsureDiagnosticTerrainPSO() {
    if (!mTerrainDiagnosticPSO) {
        ComPtr<ID3DBlob> vs = LoadShader(L"VertexShader.cso");
        ComPtr<ID3DBlob> diagPs = LoadShader(L"PixelShaderDiagnostic.cso");
        D3D12_GRAPHICS_PIPELINE_STATE_DESC desc = {};
        desc.pRootSignature = mRootSignature.Get();
        desc.VS = CD3DX12_SHADER_BYTECODE(vs.Get());
        desc.PS = CD3DX12_SHADER_BYTECODE(diagPs.Get());
        desc.RasterizerState = CD3DX12_RASTERIZER_DESC(D3D12_DEFAULT);
        desc.RasterizerState.CullMode = D3D12_CULL_MODE_NONE;
        desc.BlendState = CD3DX12_BLEND_DESC(D3D12_DEFAULT);
        desc.DepthStencilState = CD3DX12_DEPTH_STENCIL_DESC(D3D12_DEFAULT);
        desc.DepthStencilState.DepthFunc = D3D12_COMPARISON_FUNC_EQUAL;
        desc.DepthStencilState.DepthWriteMask = D3D12_DEPTH_WRITE_MASK_ZERO;
        desc.SampleMask = UINT_MAX;
        desc.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
        desc.NumRenderTargets = 2;
        desc.RTVFormats[0] = HdrFormat;
        desc.RTVFormats[1] = SunFormat;
        desc.DSVFormat = DXGI_FORMAT_D32_FLOAT;
        desc.SampleDesc.Count = 1;
        Check(md3dDevice->CreateGraphicsPipelineState(&desc, IID_PPV_ARGS(&mTerrainDiagnosticPSO)),
            "Terrain diagnostic PSO creation failed.");
    }
    return mTerrainDiagnosticPSO.Get();
}

// The planet map (PlanetMap.h, PlanetMap.hlsli), once: the relief's elevation on the GPU, read back, drained on the
// CPU, uploaded as a cube map with its mips. MYPLANETENGINE_MAP=<file> also saves there the elevation, the filled
// surface, the drained area and the receivers, four arrays of PlanetMap::Cells, and the times in <file>.txt
// (tools/banc_carte.py).
void D3DApp::CreatePlanetMap(const Tectonics::Map& tectonics) {
    ComPtr<ID3DBlob> shader = LoadShader(L"PlanetMap.cso");
    D3D12_COMPUTE_PIPELINE_STATE_DESC psoDesc = {};
    psoDesc.pRootSignature = mComputeRootSignature.Get();
    psoDesc.CS = CD3DX12_SHADER_BYTECODE(shader.Get());
    ComPtr<ID3D12PipelineState> pso;
    Check(md3dDevice->CreateComputePipelineState(&psoDesc, IID_PPV_ARGS(&pso)), "Planet map PSO creation failed.");
    const UINT64 bytes = sizeof(float) * PlanetMap::Cells;
    ComPtr<ID3D12Resource> elevation = CreateBuffer(md3dDevice.Get(), bytes, D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    ComPtr<ID3D12Resource> readback = CreateBuffer(md3dDevice.Get(), bytes, D3D12_HEAP_TYPE_READBACK, D3D12_RESOURCE_STATE_COPY_DEST);
    LARGE_INTEGER t0, t1, tDrain, t2, t3;
    QueryPerformanceCounter(&t0);
    mCommandAllocator->Reset();
    mCommandList->Reset(mCommandAllocator.Get(), pso.Get());
    auto toWrite = CD3DX12_RESOURCE_BARRIER::Transition(elevation.Get(), D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
    mCommandList->ResourceBarrier(1, &toWrite);
    ID3D12DescriptorHeap* heaps[] = { mSrvHeap.Get() };
    mCommandList->SetDescriptorHeaps(1, heaps);
    mCommandList->SetComputeRootSignature(mComputeRootSignature.Get());
    mCommandList->SetComputeRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
    mCommandList->SetComputeRootUnorderedAccessView(1, elevation->GetGPUVirtualAddress());
    mCommandList->SetComputeRootDescriptorTable(2, GpuDescriptor(TectonicSrv));
    mCommandList->Dispatch(PlanetMap::Size * PlanetMap::Size / 64, 6, 1);
    auto toCopy = CD3DX12_RESOURCE_BARRIER::Transition(elevation.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_COPY_SOURCE);
    mCommandList->ResourceBarrier(1, &toCopy);
    mCommandList->CopyResource(readback.Get(), elevation.Get());
    mCommandList->Close();
    ID3D12CommandList* lists[] = { mCommandList.Get() };
    mCommandQueue->ExecuteCommandLists(1, lists);
    WaitForPreviousFrame();
    QueryPerformanceCounter(&t1);

    const bool interactive = !mSettings.Automated() && !mFlightTake.Connected();
    std::vector<float> temporaryElevation;
    auto& e = interactive ? mComputerElevation : temporaryElevation;
    e.resize(PlanetMap::Cells);
    void* mapped = nullptr;
    CD3DX12_RANGE readRange(0, bytes), noWrite(0, 0);
    Check(readback->Map(0, &readRange, &mapped), "Planet map readback failed.");
    memcpy(e.data(), mapped, bytes);
    readback->Unmap(0, &noWrite);
    readback.Reset();
    elevation.Reset();
    if (interactive) {
        IndexComputerCoast();
        CreateComputerAtlas(tectonics, shader.Get(), GpuDescriptor(TectonicSrv));
    }
    mSeaCells.resize(PlanetMap::Cells);
    for (uint32_t c = 0; c < PlanetMap::Cells; ++c) mSeaCells[c] = e[c] < 0.0f;
    PlanetMap::Drainage drainage = PlanetMap::Drain(e);
    QueryPerformanceCounter(&tDrain);
    const std::vector<uint16_t> texels = PlanetMap::Texels(e, drainage);
    if (mSettings.map.empty()) {
        std::vector<float>().swap(drainage.filled);
        std::vector<float>().swap(drainage.area);
        std::vector<uint32_t>().swap(drainage.receiver);
        if (!interactive) std::vector<float>().swap(temporaryElevation);
    }
    QueryPerformanceCounter(&t2);

    const UINT subresources = 6 * PlanetMap::Mips;
    CD3DX12_HEAP_PROPERTIES defaultHeap(D3D12_HEAP_TYPE_DEFAULT);
    CD3DX12_RESOURCE_DESC mapDesc = CD3DX12_RESOURCE_DESC::Tex2D(DXGI_FORMAT_R16G16B16A16_FLOAT, PlanetMap::Size,
        PlanetMap::Size, 6, PlanetMap::Mips);
    Check(md3dDevice->CreateCommittedResource(&defaultHeap, D3D12_HEAP_FLAG_NONE, &mapDesc, D3D12_RESOURCE_STATE_COPY_DEST,
        nullptr, IID_PPV_ARGS(&mPlanetMap)), "Planet map creation failed.");
    ComPtr<ID3D12Resource> upload = CreateBuffer(md3dDevice.Get(), GetRequiredIntermediateSize(mPlanetMap.Get(), 0, subresources),
        D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
    std::vector<D3D12_SUBRESOURCE_DATA> data(subresources);
    size_t at = 0;
    for (UINT face = 0; face < 6; ++face)
        for (UINT mip = 0; mip < PlanetMap::Mips; ++mip) {
            const UINT n = PlanetMap::Size >> mip;
            data[mip + face * PlanetMap::Mips] = { &texels[at], LONG_PTR(n) * 8, LONG_PTR(n) * n * 8 };
            at += size_t(n) * n * 4;
        }
    mCommandAllocator->Reset();
    mCommandList->Reset(mCommandAllocator.Get(), nullptr);
    UpdateSubresources(mCommandList.Get(), mPlanetMap.Get(), upload.Get(), 0, 0, subresources, data.data());
    auto toRead = CD3DX12_RESOURCE_BARRIER::Transition(mPlanetMap.Get(), D3D12_RESOURCE_STATE_COPY_DEST,
        D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    mCommandList->ResourceBarrier(1, &toRead);
    mCommandList->Close();
    mCommandQueue->ExecuteCommandLists(1, lists);
    WaitForPreviousFrame();
    D3D12_SHADER_RESOURCE_VIEW_DESC srv = {};
    srv.Format = DXGI_FORMAT_R16G16B16A16_FLOAT;
    srv.ViewDimension = D3D12_SRV_DIMENSION_TEXTURECUBE;
    srv.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
    srv.TextureCube.MipLevels = PlanetMap::Mips;
    md3dDevice->CreateShaderResourceView(mPlanetMap.Get(), &srv, CD3DX12_CPU_DESCRIPTOR_HANDLE(mSrvHeap->GetCPUDescriptorHandleForHeapStart(),
        PlanetMapSrv, md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV)));
    QueryPerformanceCounter(&t3);

    const std::wstring& path = mSettings.map;
    if (path.empty()) return;
    FILE* f = nullptr;
    if (_wfopen_s(&f, path.c_str(), L"wb") == 0 && f) {
        fwrite(e.data(), sizeof(float), e.size(), f);
        fwrite(drainage.filled.data(), sizeof(float), e.size(), f);
        fwrite(drainage.area.data(), sizeof(float), e.size(), f);
        fwrite(drainage.receiver.data(), sizeof(uint32_t), e.size(), f);
        fclose(f);
    }
    auto ms = [&](LARGE_INTEGER a, LARGE_INTEGER b) { return 1000.0 * double(b.QuadPart - a.QuadPart) / mFrequency.QuadPart; };
    if (_wfopen_s(&f, (path + L".txt").c_str(), L"w") == 0 && f) {
        fprintf(f, "gpu %.1f ms\ndrain %.1f ms\ntexels %.1f ms\nupload %.1f ms\ntexture %.1f MB\n", ms(t0, t1),
                ms(t1, tDrain), ms(tDrain, t2), ms(t2, t3),
                texels.size() * 2.0 / (1024.0 * 1024.0));
        fclose(f);
    }
}

// The tectonic map (Tectonics.h, Tectonics.hlsli), once, before the planet map: the planet's continents, plates and fields
// computed on the CPU, the relief's slices uploaded as a texture array, the views' slice as another at a quarter of the
// resolution; every slice saved beside the executable for the relief's CPU port and the level 0 (tools/hydro/cp.py),
// tectonique-<seed>.bin. The volcanoes and their index as two buffers, saved beside it too, volcans-<seed>.bin. Its time
// and its size on the GPU go to the title. The planet's seed is PLANET_SEED (PlanetSettings.hlsli).
Tectonics::Map D3DApp::CreateTectonicMap() {
    const uint32_t seed = mSettings.seed;
    const Tectonics::Map map = Tectonics::Build({ seed, PlanetRadius / 1000.0 });
    mTectonicMs = map.ms;
    wchar_t exePath[MAX_PATH] = {};
    GetModuleFileNameW(nullptr, exePath, MAX_PATH);
    std::wstring cache(exePath);
    cache = cache.substr(0, cache.find_last_of(L"\\/") + 1) + L"tectonique-" + std::to_wstring(seed) + L".bin";
    Tectonics::Save(map, seed, cache);
    Tectonics::SaveVolcanoes(map, seed, cache.substr(0, cache.find_last_of(L"\\/") + 1) + L"volcans-" + std::to_wstring(seed) + L".bin");
    const UINT width = map.size + 2 * Tectonics::Pad, viewWidth = map.size / Tectonics::ViewScale + 2 * Tectonics::ViewPad;
    const UINT layers = 6 * Tectonics::ReliefSlices;
    CD3DX12_HEAP_PROPERTIES defaultHeap(D3D12_HEAP_TYPE_DEFAULT);
    auto create = [&](UINT w, UINT count, ComPtr<ID3D12Resource>& texture) {
        CD3DX12_RESOURCE_DESC desc = CD3DX12_RESOURCE_DESC::Tex2D(DXGI_FORMAT_R16G16B16A16_FLOAT, w, w, UINT16(count), 1);
        Check(md3dDevice->CreateCommittedResource(&defaultHeap, D3D12_HEAP_FLAG_NONE, &desc, D3D12_RESOURCE_STATE_COPY_DEST,
            nullptr, IID_PPV_ARGS(&texture)), "Tectonic map creation failed.");
    };
    create(width, layers, mTectonicMap);
    create(viewWidth, 6, mTectonicViews);
    const UINT64 volcanoBytes = std::max<size_t>(map.volcanoes.size(), 1) * sizeof(Tectonics::Volcano), indexBytes = map.volcanoIndex.size() * 4;
    mVolcanoes = CreateBuffer(md3dDevice.Get(), volcanoBytes, D3D12_HEAP_TYPE_DEFAULT, D3D12_RESOURCE_STATE_COPY_DEST);
    mVolcanoIndex = CreateBuffer(md3dDevice.Get(), indexBytes, D3D12_HEAP_TYPE_DEFAULT, D3D12_RESOURCE_STATE_COPY_DEST);
    ComPtr<ID3D12Resource> volcanoUpload = CreateBuffer(md3dDevice.Get(), volcanoBytes + indexBytes, D3D12_HEAP_TYPE_UPLOAD,
        D3D12_RESOURCE_STATE_GENERIC_READ);
    {
        uint8_t* to = nullptr;
        volcanoUpload->Map(0, nullptr, reinterpret_cast<void**>(&to));
        memcpy(to, map.volcanoes.data(), map.volcanoes.size() * sizeof(Tectonics::Volcano));
        memcpy(to + volcanoBytes, map.volcanoIndex.data(), indexBytes);
        volcanoUpload->Unmap(0, nullptr);
    }
    mTectonicMb = ((double(width) * width * layers + double(viewWidth) * viewWidth * 6) * 8.0 + double(volcanoBytes + indexBytes)) / (1024.0 * 1024.0);
    ComPtr<ID3D12Resource> upload = CreateBuffer(md3dDevice.Get(), GetRequiredIntermediateSize(mTectonicMap.Get(), 0, layers),
        D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
    ComPtr<ID3D12Resource> viewUpload = CreateBuffer(md3dDevice.Get(), GetRequiredIntermediateSize(mTectonicViews.Get(), 0, 6),
        D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
    std::vector<D3D12_SUBRESOURCE_DATA> data(layers), views(6);
    for (UINT face = 0; face < 6; ++face) {
        for (UINT s = 0; s < Tectonics::ReliefSlices; ++s)
            data[face * Tectonics::ReliefSlices + s] = { &map.texels[(size_t(face) * Tectonics::Slices + s) * width * width * 4],
                                                         LONG_PTR(width) * 8, LONG_PTR(width) * width * 8 };
        views[face] = { &map.views[size_t(face) * viewWidth * viewWidth * 4], LONG_PTR(viewWidth) * 8, LONG_PTR(viewWidth) * viewWidth * 8 };
    }
    mCommandAllocator->Reset();
    mCommandList->Reset(mCommandAllocator.Get(), nullptr);
    UpdateSubresources(mCommandList.Get(), mTectonicMap.Get(), upload.Get(), 0, 0, layers, data.data());
    UpdateSubresources(mCommandList.Get(), mTectonicViews.Get(), viewUpload.Get(), 0, 0, 6, views.data());
    mCommandList->CopyBufferRegion(mVolcanoes.Get(), 0, volcanoUpload.Get(), 0, volcanoBytes);
    mCommandList->CopyBufferRegion(mVolcanoIndex.Get(), 0, volcanoUpload.Get(), volcanoBytes, indexBytes);
    ID3D12Resource* resources[4] = { mTectonicMap.Get(), mTectonicViews.Get(), mVolcanoes.Get(), mVolcanoIndex.Get() };
    D3D12_RESOURCE_BARRIER toRead[4];
    for (int k = 0; k < 4; ++k)
        toRead[k] = CD3DX12_RESOURCE_BARRIER::Transition(resources[k], D3D12_RESOURCE_STATE_COPY_DEST,
            D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    mCommandList->ResourceBarrier(4, toRead);
    mCommandList->Close();
    ID3D12CommandList* lists[] = { mCommandList.Get() };
    mCommandQueue->ExecuteCommandLists(1, lists);
    WaitForPreviousFrame();
    upload.Reset();
    viewUpload.Reset();
    volcanoUpload.Reset();
    D3D12_SHADER_RESOURCE_VIEW_DESC srv = {};
    srv.Format = DXGI_FORMAT_R16G16B16A16_FLOAT;
    srv.ViewDimension = D3D12_SRV_DIMENSION_TEXTURE2DARRAY;
    srv.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
    srv.Texture2DArray.MipLevels = 1;
    srv.Texture2DArray.ArraySize = layers;
    const UINT step = md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);
    md3dDevice->CreateShaderResourceView(mTectonicMap.Get(), &srv, CD3DX12_CPU_DESCRIPTOR_HANDLE(mSrvHeap->GetCPUDescriptorHandleForHeapStart(),
        TectonicSrv, step));
    srv.Texture2DArray.ArraySize = 6;
    md3dDevice->CreateShaderResourceView(mTectonicViews.Get(), &srv, CD3DX12_CPU_DESCRIPTOR_HANDLE(mSrvHeap->GetCPUDescriptorHandleForHeapStart(),
        TectonicSrv + 1, step));
    D3D12_SHADER_RESOURCE_VIEW_DESC buffer = {};
    buffer.Format = DXGI_FORMAT_UNKNOWN;
    buffer.ViewDimension = D3D12_SRV_DIMENSION_BUFFER;
    buffer.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
    buffer.Buffer.NumElements = UINT(std::max<size_t>(map.volcanoes.size(), 1));
    buffer.Buffer.StructureByteStride = sizeof(Tectonics::Volcano);
    md3dDevice->CreateShaderResourceView(mVolcanoes.Get(), &buffer, CD3DX12_CPU_DESCRIPTOR_HANDLE(mSrvHeap->GetCPUDescriptorHandleForHeapStart(),
        TectonicSrv + 3, step));
    buffer.Buffer.NumElements = UINT(map.volcanoIndex.size());
    buffer.Buffer.StructureByteStride = 4;
    md3dDevice->CreateShaderResourceView(mVolcanoIndex.Get(), &buffer, CD3DX12_CPU_DESCRIPTOR_HANDLE(mSrvHeap->GetCPUDescriptorHandleForHeapStart(),
        TectonicSrv + 4, step));
    mVolcanoCount = UINT(map.volcanoes.size());
    mVolcanoMs = map.volcanoMs;
    CreateClimateMap(map, seed, cache.substr(0, cache.find_last_of(L"\\/") + 1) + L"climat-" + std::to_wstring(seed) + L".bin");
    // The pre-erosion pass never reads erosion; reserve its slot until the network is ready.
    srv.Format = DXGI_FORMAT_R32G32_UINT;
    md3dDevice->CreateShaderResourceView(nullptr, &srv, CD3DX12_CPU_DESCRIPTOR_HANDLE(mSrvHeap->GetCPUDescriptorHandleForHeapStart(),
        TectonicSrv + 5, step));
    return map;
}

// The erosion level 0: pre-erosion ground on the GPU, drainage on the CPU, uploaded at t23. When the cache is stale, step
// B's courses are then measured on the GPU where they are drawn, their sinuosity (ErosionNodes.hlsl) and the relief they
// cross (ErosionStages.hlsl), their stages conditioned on the CPU (Erosion::Condition) and the map uploaded again.
void D3DApp::CreateErosionMap(const Tectonics::Map& tectonics, ID3D12PipelineState* pso) {
    LARGE_INTEGER t0, t1, tc = {};
    QueryPerformanceCounter(&t0);
    const uint32_t seed = mSettings.seed, n = tectonics.size, cells = 6 * n * n;
    const UINT64 bytes = sizeof(Erosion::Course) * cells; // the largest pass's
    ComPtr<ID3D12Resource> target = CreateBuffer(md3dDevice.Get(), bytes, D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    ComPtr<ID3D12Resource> readback = CreateBuffer(md3dDevice.Get(), bytes, D3D12_HEAP_TYPE_READBACK, D3D12_RESOURCE_STATE_COPY_DEST);
    ID3D12CommandList* lists[] = { mCommandList.Get() };
    // One pass over the cells into `target`, read back into `out`; buffers decay to COMMON after each execution.
    auto run = [&](ID3D12PipelineState* pass, void* out, UINT64 size) {
        mCommandAllocator->Reset();
        mCommandList->Reset(mCommandAllocator.Get(), pass);
        auto toWrite = CD3DX12_RESOURCE_BARRIER::Transition(target.Get(), D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
        mCommandList->ResourceBarrier(1, &toWrite);
        ID3D12DescriptorHeap* heaps[] = { mSrvHeap.Get() };
        mCommandList->SetDescriptorHeaps(1, heaps);
        mCommandList->SetComputeRootSignature(mComputeRootSignature.Get());
        mCommandList->SetComputeRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
        mCommandList->SetComputeRootUnorderedAccessView(1, target->GetGPUVirtualAddress());
        mCommandList->SetComputeRootDescriptorTable(2, GpuDescriptor(TectonicSrv));
        mCommandList->Dispatch(n * n / 64, 6, 1);
        auto toCopy = CD3DX12_RESOURCE_BARRIER::Transition(target.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_COPY_SOURCE);
        mCommandList->ResourceBarrier(1, &toCopy);
        mCommandList->CopyBufferRegion(readback.Get(), 0, target.Get(), 0, size);
        mCommandList->Close();
        mCommandQueue->ExecuteCommandLists(1, lists);
        WaitForPreviousFrame();
        void* mapped = nullptr;
        CD3DX12_RANGE readRange(0, size), noWrite(0, 0);
        Check(readback->Map(0, &readRange, &mapped), "Erosion readback failed.");
        memcpy(out, mapped, size);
        readback->Unmap(0, &noWrite);
    };
    mErosionSize = n;
    auto courseView = [&](ID3D12Resource* resource, UINT elements) {
        D3D12_SHADER_RESOURCE_VIEW_DESC view = {};
        view.Format = DXGI_FORMAT_UNKNOWN;
        view.ViewDimension = D3D12_SRV_DIMENSION_BUFFER;
        view.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
        view.Buffer.NumElements = elements;
        view.Buffer.StructureByteStride = ErosionCourseBytes;
        md3dDevice->CreateShaderResourceView(resource, &view, CD3DX12_CPU_DESCRIPTOR_HANDLE(mSrvHeap->GetCPUDescriptorHandleForHeapStart(),
            TectonicSrv + 6, md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV)));
    };
    courseView(nullptr, 1);
    std::vector<float> e(cells);
    run(pso, e.data(), sizeof(float) * cells);

    // Step B's passes: their compiled code is in the cache's key, as their settings are.
    auto compute = [&](ID3DBlob* shader) {
        D3D12_COMPUTE_PIPELINE_STATE_DESC psoDesc = {};
        psoDesc.pRootSignature = mComputeRootSignature.Get();
        psoDesc.CS = CD3DX12_SHADER_BYTECODE(shader);
        ComPtr<ID3D12PipelineState> pass;
        Check(md3dDevice->CreateComputePipelineState(&psoDesc, IID_PPV_ARGS(&pass)), "Erosion pass PSO creation failed.");
        return pass;
    };
    const ComPtr<ID3DBlob> nodesShader = LoadShader(L"ErosionNodes.cso"), stagesShader = LoadShader(L"ErosionStages.cso");
    const ComPtr<ID3DBlob> contactsShader = LoadShader(L"ErosionContacts.cso");
    uint64_t passes = 0xcbf29ce484222325ull; // FNV-1a over the three startup shaders
    for (ID3DBlob* blob : { nodesShader.Get(), stagesShader.Get(), contactsShader.Get() })
        for (size_t i = 0; i < blob->GetBufferSize(); ++i)
            passes = (passes ^ static_cast<const uint8_t*>(blob->GetBufferPointer())[i]) * 0x100000001b3ull;

    // The network from the cache when the form, climate, seed, executable's time and passes agree; else computed.
    wchar_t exePath[MAX_PATH] = {};
    GetModuleFileNameW(nullptr, exePath, MAX_PATH);
    WIN32_FILE_ATTRIBUTE_DATA exeInfo = {};
    GetFileAttributesExW(exePath, GetFileExInfoStandard, &exeInfo);
    const uint64_t key = Erosion::Key(e, mClimateCpu, seed,
        uint64_t(exeInfo.ftLastWriteTime.dwHighDateTime) << 32 | exeInfo.ftLastWriteTime.dwLowDateTime, passes);
    mComputerTerrainKey = key;
    std::wstring cache(exePath);
    cache = cache.substr(0, cache.find_last_of(L"\\/") + 1) + L"erosion-" + std::to_wstring(seed) + L".bin";
    Erosion::Map map;
    const bool cached = Erosion::Load(map, key, cache);
    std::vector<uint32_t> nodes;
    mErosionCoursesMs = 0.0;
    if (!cached) {
        map = Erosion::Build(tectonics, mClimateCpu, e, PlanetRadius / 1000.0);
        std::vector<float>().swap(e);
        QueryPerformanceCounter(&tc);
        nodes.resize(2 * size_t(cells));
        run(compute(nodesShader.Get()).Get(), nodes.data(), sizeof(uint32_t) * nodes.size());
        Erosion::SetSinuosity(map, nodes);
    } else {
        std::vector<float>().swap(e);
    }
    mErosionBuildMs = map.ms;

    // The physical cache retains its 24 slices. Six GPU-only slices hold exact 8x8 activity masks, six the node bounds,
    // six the rivers' map for wide footprints (ErosionRiverMap.hlsl). They share t23 in every terrain consumer.
    const UINT gpuSlices = Erosion::Slices + 18;
    std::vector<uint32_t> activity(size_t(cells) * 2, 0u);
    std::vector<uint32_t> eligible(size_t(cells) * 2, 0u);
    std::vector<uint32_t> rivers(size_t(cells) * 2, 0u);
    // The map at t23: created once, uploaded again once the stages are conditioned.
    CD3DX12_HEAP_PROPERTIES defaultHeap(D3D12_HEAP_TYPE_DEFAULT);
    CD3DX12_RESOURCE_DESC desc = CD3DX12_RESOURCE_DESC::Tex2D(DXGI_FORMAT_R32G32_UINT, n, n, gpuSlices, 1);
    Check(md3dDevice->CreateCommittedResource(&defaultHeap, D3D12_HEAP_FLAG_NONE, &desc, D3D12_RESOURCE_STATE_COPY_DEST,
        nullptr, IID_PPV_ARGS(&mErosionMap)), "Erosion map creation failed.");
    mErosionMb = double(cells) * 56.0 / (1024.0 * 1024.0);
    ComPtr<ID3D12Resource> upload = CreateBuffer(md3dDevice.Get(), GetRequiredIntermediateSize(mErosionMap.Get(), 0, gpuSlices),
        D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
    const D3D12_RESOURCE_STATES readable = D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
    bool uploaded = false;
    auto send = [&]() {
        std::vector<D3D12_SUBRESOURCE_DATA> data(gpuSlices);
        for (UINT face = 0; face < Erosion::Slices; ++face)
            data[face] = { &map.texels[size_t(face) * n * n * 2], LONG_PTR(n) * 8, LONG_PTR(n) * n * 8 };
        for (UINT face = 0; face < 6; ++face)
            data[Erosion::Slices + face] = { &activity[size_t(face) * n * n * 2], LONG_PTR(n) * 8, LONG_PTR(n) * n * 8 };
        for (UINT face = 0; face < 6; ++face)
            data[Erosion::Slices + 6 + face] = { &eligible[size_t(face) * n * n * 2], LONG_PTR(n) * 8, LONG_PTR(n) * n * 8 };
        for (UINT face = 0; face < 6; ++face)
            data[Erosion::Slices + 12 + face] = { &rivers[size_t(face) * n * n * 2], LONG_PTR(n) * 8, LONG_PTR(n) * n * 8 };
        mCommandAllocator->Reset();
        mCommandList->Reset(mCommandAllocator.Get(), nullptr);
        if (uploaded) {
            auto toCopy = CD3DX12_RESOURCE_BARRIER::Transition(mErosionMap.Get(), readable, D3D12_RESOURCE_STATE_COPY_DEST);
            mCommandList->ResourceBarrier(1, &toCopy);
        }
        UpdateSubresources(mCommandList.Get(), mErosionMap.Get(), upload.Get(), 0, 0, gpuSlices, data.data());
        auto toRead = CD3DX12_RESOURCE_BARRIER::Transition(mErosionMap.Get(), D3D12_RESOURCE_STATE_COPY_DEST, readable);
        mCommandList->ResourceBarrier(1, &toRead);
        mCommandList->Close();
        mCommandQueue->ExecuteCommandLists(1, lists);
        WaitForPreviousFrame();
        uploaded = true;
    };
    send();
    D3D12_SHADER_RESOURCE_VIEW_DESC srv = {};
    srv.Format = DXGI_FORMAT_R32G32_UINT;
    srv.ViewDimension = D3D12_SRV_DIMENSION_TEXTURE2DARRAY;
    srv.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
    srv.Texture2DArray.MipLevels = 1;
    srv.Texture2DArray.ArraySize = gpuSlices;
    md3dDevice->CreateShaderResourceView(mErosionMap.Get(), &srv, CD3DX12_CPU_DESCRIPTOR_HANDLE(mSrvHeap->GetCPUDescriptorHandleForHeapStart(),
        TectonicSrv + 5, md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV)));
    if (!cached) {
        std::vector<Erosion::Course> courses(cells);
        run(compute(stagesShader.Get()).Get(), courses.data(), sizeof(Erosion::Course) * cells);
        Erosion::Condition(map, courses, nodes);
        send();
        std::vector<Erosion::Contacts> contacts(cells);
        run(compute(contactsShader.Get()).Get(), contacts.data(), sizeof(Erosion::Contacts) * cells);
        Erosion::StopAtWater(map, contacts, courses);
        send();
        LARGE_INTEGER td;
        QueryPerformanceCounter(&td);
        mErosionCoursesMs = 1000.0 * double(td.QuadPart - tc.QuadPart) / mFrequency.QuadPart;
        Erosion::Save(map, seed, key, cache);
        std::vector<uint32_t>().swap(nodes);
    }
    if (n >= 8 && n % 8 == 0) {
        const ComPtr<ID3DBlob> activityShader = LoadShader(L"ErosionActivity.cso");
        run(compute(activityShader.Get()).Get(), eligible.data(), sizeof(uint32_t) * eligible.size());
        // Each eligible node's courses, numbered: its main course, then its connectors (ErosionCourseBuild.hlsl).
        uint32_t courseCount = 0;
        for (size_t c = 0; c < cells; ++c)
            if (eligible[2 * c] & 1u) {
                const uint32_t connectors = eligible[2 * c] >> 1;
                eligible[2 * c] = 1u | courseCount << 1;
                courseCount += 1 + connectors;
            }
        // The word keeps 18 bits for its first course (Erosion.hlsli, EROSION_FIRST_MASK).
        if (courseCount > 0x3ffffu) throw std::runtime_error("Too many river courses for the node words.");
        activity = eligible;
        send();
        {
            mErosionCourses = CreateBuffer(md3dDevice.Get(), UINT64(std::max(courseCount, 1u)) * ErosionCourseBytes,
                D3D12_HEAP_TYPE_DEFAULT, D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
            const ComPtr<ID3DBlob> courseShader = LoadShader(L"ErosionCourseBuild.cso");
            const ComPtr<ID3D12PipelineState> coursePass = compute(courseShader.Get());
            mCommandAllocator->Reset();
            mCommandList->Reset(mCommandAllocator.Get(), coursePass.Get());
            auto toWrite = CD3DX12_RESOURCE_BARRIER::Transition(mErosionCourses.Get(), D3D12_RESOURCE_STATE_COMMON,
                D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
            mCommandList->ResourceBarrier(1, &toWrite);
            ID3D12DescriptorHeap* heaps[] = { mSrvHeap.Get() };
            mCommandList->SetDescriptorHeaps(1, heaps);
            mCommandList->SetComputeRootSignature(mComputeRootSignature.Get());
            mCommandList->SetComputeRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
            mCommandList->SetComputeRootUnorderedAccessView(1, mErosionCourses->GetGPUVirtualAddress());
            mCommandList->SetComputeRootDescriptorTable(2, GpuDescriptor(TectonicSrv));
            mCommandList->Dispatch(n * n / 64, 6, 1);
            auto toRead = CD3DX12_RESOURCE_BARRIER::Transition(mErosionCourses.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, readable);
            mCommandList->ResourceBarrier(1, &toRead);
            mCommandList->Close();
            mCommandQueue->ExecuteCommandLists(1, lists);
            WaitForPreviousFrame();
            courseView(mErosionCourses.Get(), std::max(courseCount, 1u));
            mErosionCourseCount = courseCount;
        }
        // Each node's word marks whether one of its courses can carry a channel: the water contour lists no other.
        const ComPtr<ID3DBlob> wetShader = LoadShader(L"ErosionCourseWet.cso");
        run(compute(wetShader.Get()).Get(), eligible.data(), sizeof(uint32_t) * eligible.size());
        const ComPtr<ID3DBlob> tilesShader = LoadShader(L"ErosionActivityTiles.cso");
        run(compute(tilesShader.Get()).Get(), activity.data(), sizeof(uint32_t) * activity.size());
        activity[2 * (size_t(n) * n - 1)] = 0x45524934u; // ERI4: original chart, conservative projected course bounds, built courses
        wchar_t activityDump[MAX_PATH] = {};
        if (GetEnvironmentVariableW(L"MYPLANETENGINE_EROSION_ACTIVITY_DUMP", activityDump, MAX_PATH)) {
            FILE* file = nullptr;
            if (_wfopen_s(&file, activityDump, L"wb") || !file) throw std::runtime_error("Cannot write erosion activity diagnostic.");
            const bool ok = fwrite(&n, sizeof(n), 1, file) == 1
                && fwrite(eligible.data(), sizeof(uint32_t), eligible.size(), file) == eligible.size()
                && fwrite(activity.data(), sizeof(uint32_t), activity.size(), file) == activity.size();
            const int closed = fclose(file);
            if (!ok || closed) throw std::runtime_error("Cannot complete erosion activity diagnostic.");
        }
        send();
    }
    // Then the rivers' map, from the complete evaluation with the index above; frames read it once it is there.
    if (n > 2 * 4) {
        LARGE_INTEGER tr0, tr1;
        QueryPerformanceCounter(&tr0);
        const ComPtr<ID3DBlob> riverShader = LoadShader(L"ErosionRiverMap.cso");
        run(compute(riverShader.Get()).Get(), rivers.data(), sizeof(uint32_t) * rivers.size());
        send();
        mErosionRiverMap = true;
        QueryPerformanceCounter(&tr1);
        mErosionRiverMapMs = 1000.0 * double(tr1.QuadPart - tr0.QuadPart) / mFrequency.QuadPart;
    }
    QueryPerformanceCounter(&t1);
    mErosionMs = 1000.0 * double(t1.QuadPart - t0.QuadPart) / mFrequency.QuadPart;
}

// The climate map (Climate.h, Climate.hlsli), once, from the tectonic map's large forms: computed on the CPU, saved beside
// the executable for the CPU port and the level 0 (tools/hydro/cp.py), uploaded as two cube maps with their mips; the
// ship's weather reads it too. Then the clouds' weather map from it (Climate::Weather), its first mip saved beside it,
// meteo-<seed>.bin. Their times and the climate's size on the GPU go to the title.
void D3DApp::CreateClimateMap(const Tectonics::Map& tectonics, uint32_t seed, const std::wstring& cache) {
    mClimateCpu = Climate::Build(tectonics, PlanetRadius / 1000.0);
    const Climate::Map& climate = mClimateCpu;
    mClimateMs = climate.ms;
    Climate::Save(climate, seed, cache);
    const auto weatherStart = std::chrono::steady_clock::now();
    std::vector<float>& cyclones = mCyclones;
    auto weather = Climate::Weather(climate, tectonics, seed, PlanetRadius / 1000.0, &cyclones);
    mWeatherMapMs = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - weatherStart).count();
    const std::wstring weatherPath = cache.substr(0, cache.find_last_of(L"\\/") + 1) + L"meteo-" + std::to_wstring(seed);
    FILE* weatherFile = nullptr;
    if (_wfopen_s(&weatherFile, (weatherPath + L".bin").c_str(), L"wb") == 0 && weatherFile) {
        const uint32_t header[3] = { seed, Climate::WeatherWidth, Climate::WeatherHeight };
        fwrite("EXOMETEO", 1, 8, weatherFile);
        fwrite(header, 4, 3, weatherFile);
        fwrite(weather.data(), 1, size_t(Climate::WeatherWidth) * Climate::WeatherHeight * 4, weatherFile);
        fclose(weatherFile);
    }
    // Its cyclones, for the test views: latitude, longitude, scale (km), stage.
    if (_wfopen_s(&weatherFile, (weatherPath + L".txt").c_str(), L"w") == 0 && weatherFile) {
        for (size_t k = 0; k + 3 < cyclones.size(); k += 4)
            fprintf(weatherFile, "%.3f %.3f %.0f %.2f\n", cyclones[k], cyclones[k + 1], cyclones[k + 2], cyclones[k + 3]);
        fclose(weatherFile);
    }
    const std::vector<uint16_t> texels = Climate::Texels(climate);
    const UINT subresources = 12 * Climate::Mips;
    CD3DX12_HEAP_PROPERTIES defaultHeap(D3D12_HEAP_TYPE_DEFAULT);
    const CD3DX12_RESOURCE_DESC desc = CD3DX12_RESOURCE_DESC::Tex2D(DXGI_FORMAT_R16G16B16A16_FLOAT, Climate::Size, Climate::Size, 12,
        Climate::Mips);
    Check(md3dDevice->CreateCommittedResource(&defaultHeap, D3D12_HEAP_FLAG_NONE, &desc, D3D12_RESOURCE_STATE_COPY_DEST, nullptr,
        IID_PPV_ARGS(&mClimateMap)), "Climate map creation failed.");
    mClimateMb = texels.size() * 2.0 / (1024.0 * 1024.0);
    ComPtr<ID3D12Resource> upload = CreateBuffer(md3dDevice.Get(), GetRequiredIntermediateSize(mClimateMap.Get(), 0, subresources),
        D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
    std::vector<D3D12_SUBRESOURCE_DATA> data(subresources);
    size_t at = 0;
    for (UINT slice = 0; slice < 12; ++slice)
        for (UINT mip = 0; mip < Climate::Mips; ++mip) {
            const UINT n = Climate::Size >> mip;
            data[mip + slice * Climate::Mips] = { &texels[at], LONG_PTR(n) * 8, LONG_PTR(n) * n * 8 };
            at += size_t(n) * n * 4;
        }
    mCommandAllocator->Reset();
    mCommandList->Reset(mCommandAllocator.Get(), nullptr);
    UpdateSubresources(mCommandList.Get(), mClimateMap.Get(), upload.Get(), 0, 0, subresources, data.data());
    std::vector<ComPtr<ID3D12Resource>> weatherUploads;
    UploadCloudMap(md3dDevice.Get(), mCommandList.Get(), weather, Climate::WeatherWidth, Climate::WeatherHeight, Climate::WeatherMips,
        mCloudWeather.Get(), weatherUploads);
    const CD3DX12_RESOURCE_BARRIER toRead[2] = {
        CD3DX12_RESOURCE_BARRIER::Transition(mClimateMap.Get(), D3D12_RESOURCE_STATE_COPY_DEST,
            D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE),
        CD3DX12_RESOURCE_BARRIER::Transition(mCloudWeather.Get(), D3D12_RESOURCE_STATE_COPY_DEST,
            D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE) };
    mCommandList->ResourceBarrier(2, toRead);
    mCommandList->Close();
    ID3D12CommandList* lists[] = { mCommandList.Get() };
    mCommandQueue->ExecuteCommandLists(1, lists);
    WaitForPreviousFrame();
    D3D12_SHADER_RESOURCE_VIEW_DESC srv = {};
    srv.Format = DXGI_FORMAT_R16G16B16A16_FLOAT;
    srv.ViewDimension = D3D12_SRV_DIMENSION_TEXTURECUBEARRAY;
    srv.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
    srv.TextureCubeArray.MipLevels = Climate::Mips;
    srv.TextureCubeArray.NumCubes = 2;
    md3dDevice->CreateShaderResourceView(mClimateMap.Get(), &srv, CD3DX12_CPU_DESCRIPTOR_HANDLE(mSrvHeap->GetCPUDescriptorHandleForHeapStart(),
        TectonicSrv + 2, md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV)));
    md3dDevice->CreateShaderResourceView(mClimateMap.Get(), &srv, mShip.ClimateDescriptor());
    if (!mSettings.Automated() && !mFlightTake.Connected()) mComputerWeather = std::move(weather);
}

Vec3d D3DApp::ClimateWindAt(Vec3d position) const {
    const Vec3d up = Normalize(position);
    Vec3d east = Cross(up, kNorth);
    if (Length(east) < 1e-6) east = Cross(up, {1,0,0});
    east = Normalize(east);
    const Vec3d north = Cross(east, up);
    const double direction[] = {up.x, up.y, up.z};
    float climate[Climate::Channels] = {};
    Climate::At(mClimateCpu, direction, climate);
    return east * climate[Climate::WindEast] + north * climate[Climate::WindNorth]
        + SeaState::StormWindAt(SeaState::Turned(mCyclones, mWeatherTime * kWeatherWindSpeed / PlanetRadius), up, PlanetRadius);
}

void D3DApp::UpdateCamera(float dt) {
    // Keys only count when the window has the focus; the ground clamp below always applies.
    const bool focused = GetForegroundWindow() == mhMainWnd;
    auto held = [focused](UINT vk) { return focused && (GetAsyncKeyState(vk) & 0x8000) ? 1.0 : 0.0; };
    const double arrows = held(VK_RIGHT) - held(VK_LEFT);
    const bool freeLook = mCameraMode == CameraMode::Free;
    const bool rolling = freeLook && held(VK_SHIFT);
    const double forward = held(mMoveKeys[0]) + held(VK_UP) - held(mMoveKeys[1]) - held(VK_DOWN);
    const double strafe = held(mMoveKeys[3]) - held(mMoveKeys[2]) + (rolling ? 0.0 : arrows);
    const double rise = held(mMoveKeys[5]) + held(VK_PRIOR) - held(mMoveKeys[4]) - held(VK_NEXT);

    const Vec3d offset = mCamPos - mCameraCentre;
    const double step = mCameraSpeed * dt;
    if (freeLook) {
        FlightFrame::Turn(mCamForward, mCamUp, mMouseDx * .003, mMouseDy * .003, rolling ? arrows * 1.8 * dt : 0.0);
    } else {
        mOrbitFrame.Follow(offset); // include the previous frame's accepted terrain contact
        mOrbitFrame.Look(mMouseDx * .003, mMouseDy * .003);
        mOrbitFrame.View(mCamForward, mCamUp);
    }
    mMouseDx = mMouseDy = 0;

    Vec3d newPos;
    if (mCameraMode == CameraMode::FixedAltitude) {
        const bool visualPlanet = mCameraBody >= int(Celestial::MoonCount) && mCameraBody != Celestial::Exolune;
        newPos = mCameraCentre + mOrbitFrame.MoveAtFixedAltitude(offset, forward * step, strafe * step, rise * step,
            visualPlanet ? mCameraRadius + 1.0 : 1.0);
    } else {
        const Vec3d liftAxis = freeLook ? mCamUp : mOrbitFrame.vertical;
        newPos = mCamPos + FlightFrame::ViewTravel(mCamForward, mCamUp, liftAxis, forward, strafe, rise) * step;
    }

    // Terrain contact is swept before accepting the candidate pose. Only the global sea floor is local here.
    double minRadius = PlanetRadius + (mFlightContactPSO ? 0.0 : mGroundHeight) + 1.0;
    if(mOcean && !mWaveReset && mGroundHeight<=0.0 && mSettings.tremblePath.empty())
        minRadius=std::max(minRadius,PlanetRadius+double(mOcean->SurfaceHeight())+0.75); // the ground with the materials' relief
    const double newRadius = Length(newPos);
    if (newRadius < minRadius)
        newPos = (newRadius > 0 ? newPos * (1.0 / newRadius) : Normalize(mCamPos)) * minRadius;

    mCamPos = newPos;
}

void D3DApp::ApplyLocalContacts()
{
    if (!mLocalContactsEnabled || mDiagnosticView>0.5f || mWireframe) return;
    mCommandList->SetComputeRootSignature(mLocalContactRoot.Get());
    mCommandList->SetComputeRootConstantBufferView(0,mConstantBuffer->GetGPUVirtualAddress());
    mCommandList->SetComputeRootDescriptorTable(1,GpuDescriptor(HdrSrv));
    mCommandList->SetComputeRootDescriptorTable(2,GpuDescriptor(ContactSrv));
    mCommandList->SetComputeRootDescriptorTable(3,GpuDescriptor(ContactUav));
    mCommandList->SetComputeRootDescriptorTable(4,GpuDescriptor(ContactHdrUav));
    mCommandList->SetComputeRootConstantBufferView(5,mConstantBuffer->GetGPUVirtualAddress()+ContactOffset);
    mCommandList->SetPipelineState(mLocalContactPso.Get());
    mCommandList->Dispatch(((mClientWidth+1)/2+7)/8,((mClientHeight+1)/2+7)/8,1);
    constexpr auto sceneRead=D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
    const D3D12_RESOURCE_BARRIER resolve[3]={
        CD3DX12_RESOURCE_BARRIER::Transition(mLocalContacts.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE),
        CD3DX12_RESOURCE_BARRIER::Transition(mHdrTarget.Get(),sceneRead,D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
        CD3DX12_RESOURCE_BARRIER::Transition(mSunPart.Get(),sceneRead,D3D12_RESOURCE_STATE_UNORDERED_ACCESS)};
    mCommandList->ResourceBarrier(3,resolve);
    mCommandList->SetPipelineState(mLocalContactResolvePso.Get());
    mCommandList->Dispatch((mClientWidth+7)/8,(mClientHeight+7)/8,1);
    const D3D12_RESOURCE_BARRIER ready[3]={
        CD3DX12_RESOURCE_BARRIER::Transition(mLocalContacts.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
        CD3DX12_RESOURCE_BARRIER::Transition(mHdrTarget.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,sceneRead),
        CD3DX12_RESOURCE_BARRIER::Transition(mSunPart.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,sceneRead)};
    mCommandList->ResourceBarrier(3,ready);
}

void D3DApp::DrawWaterGuard(UINT ringCount)
{
    FrameConstants wg = mCpuConstants;
    wg.camRight.w *= WaterGuardScaleX;
    wg.camUp.w *= WaterGuardScaleY;
    wg.camForward.w = -1.0f;
    wg.taa.w *= WaterGuardStride;
    for (UINT column = 0; column < 4; ++column) {
        wg.viewProj.m[0][column] /= WaterGuardScaleX;
        wg.viewProj.m[1][column] /= WaterGuardScaleY;
    }
    std::memcpy(mWaterGuardConstants, &wg, sizeof(wg));
    const auto frame = mWaterGuardFrame->GetGPUVirtualAddress();
    const auto writable = CD3DX12_RESOURCE_BARRIER::Transition(mWaterGuardColor.Get(),
        D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_RENDER_TARGET);
    mCommandList->ResourceBarrier(1, &writable);
    const CD3DX12_CPU_DESCRIPTOR_HANDLE color(mRtvHeap->GetCPUDescriptorHandleForHeapStart(), WaterGuardRtv, mRtvDescriptorSize);
    const CD3DX12_CPU_DESCRIPTOR_HANDLE depth(mDsvHeap->GetCPUDescriptorHandleForHeapStart(), 1,
        md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_DSV));
    mCommandList->OMSetRenderTargets(2, &color, TRUE, &depth);
    mCommandList->ClearRenderTargetView(color, kClearColor, 0, nullptr);
    mCommandList->ClearDepthStencilView(depth, D3D12_CLEAR_FLAG_DEPTH, 0.0f, 0, 0, nullptr);
    // The primary scene supplies the centre. Keep two guard texels of overlap at its edge.
    const LONG x = LONG(std::ceil(0.5f * mWaterGuardWidth * (1.0f - 1.0f / WaterGuardScaleX))) + 2;
    const LONG y = LONG(std::ceil(0.5f * mWaterGuardHeight * (1.0f - 1.0f / WaterGuardScaleY))) + 2;
    const D3D12_RECT centre = { x, y, LONG(mWaterGuardWidth) - x, LONG(mWaterGuardHeight) - y };
    if (centre.right > x && centre.bottom > y)
        mCommandList->ClearDepthStencilView(depth, D3D12_CLEAR_FLAG_DEPTH, 1.0f, 0, 1, &centre);
    const CD3DX12_VIEWPORT viewport(0.0f, 0.0f, float(mWaterGuardWidth), float(mWaterGuardHeight));
    const CD3DX12_RECT scissor(0, 0, LONG(mWaterGuardWidth), LONG(mWaterGuardHeight));
    mCommandList->RSSetViewports(1, &viewport);
    mCommandList->RSSetScissorRects(1, &scissor);
    mCommandList->SetGraphicsRootSignature(mRootSignature.Get());
    mCommandList->SetPipelineState(mWaterGuardTerrainPso.Get());
    mCommandList->SetGraphicsRootConstantBufferView(0, frame);
    mCommandList->SetGraphicsRootShaderResourceView(1, mFaceVertexBuffer->GetGPUVirtualAddress());
    mCommandList->SetGraphicsRootDescriptorTable(2, GpuDescriptor(LutSrv));
    mCommandList->SetGraphicsRootDescriptorTable(4, GpuDescriptor(MaterialSrv));
    mCommandList->SetGraphicsRootDescriptorTable(7, GpuDescriptor(PlanetMapSrv));
    mCommandList->SetGraphicsRootDescriptorTable(11, GpuDescriptor(TectonicSrv));
    mCommandList->SetGraphicsRootDescriptorTable(15, GpuDescriptor(FoliageShadowSrv));
    mCommandList->SetGraphicsRootShaderResourceView(17, mFaceSplinePos->GetGPUVirtualAddress());
    mCommandList->SetGraphicsRootDescriptorTable(18, GpuDescriptor(SlopeLutSrv));
    mCommandList->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    mCommandList->IASetIndexBuffer(&mWaterGuardIndexView);
    const double span = WaterGuardReach + Length(mMeshOffset) + std::hypot(mConstants->camPlane.x, mConstants->camPlane.y);
    const UINT lastRing = UINT(std::ceil(std::log(std::max(span / mMeshHalfWidth, 1.0)) / std::log(RingGrowth)));
    const UINT steps = std::min(ringCount / WaterGuardStride, (lastRing + WaterGuardStride - 1) / WaterGuardStride);
    const UINT cells = FaceCells / WaterGuardStride;
    mCommandList->DrawIndexedInstanced(6 * (cells * cells + steps * (RingVertexCount / WaterGuardStride)), 1, 0, 0, 0);
    if (mRanPlantPlacement)
        mPlanetFoliage.DrawWaterReflection(mCommandList.Get(), frame, GpuDescriptor(LutSrv), GpuDescriptor(PlanetMapSrv), GpuDescriptor(FoliageShadowSrv));
    mCommandList->OMSetRenderTargets(0, nullptr, FALSE, nullptr);
    const auto readable = CD3DX12_RESOURCE_BARRIER::Transition(mWaterGuardColor.Get(),
        D3D12_RESOURCE_STATE_RENDER_TARGET, D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    mCommandList->ResourceBarrier(1, &readable);
    const CD3DX12_VIEWPORT fullView(0.0f, 0.0f, float(mClientWidth), float(mClientHeight));
    const CD3DX12_RECT fullRect(0, 0, LONG(mClientWidth), LONG(mClientHeight));
    mCommandList->RSSetViewports(1, &fullView);
    mCommandList->RSSetScissorRects(1, &fullRect);
}

void D3DApp::ApplyWaterSsr(UINT ringCount)
{
    // Above the 10 km terrain envelope plus the 2.2 km ray range, every water pixel rejects the trace.
    if (!mWaterSsrEnabled || mDiagnosticView > 0.5f || mWireframe || mActiveMoon >= 0 ||
        mConstants->camVertical.w >= 10.0f + 0.001f * WaterReflectionDistance) {
        mWaterSsrPreviousFov = {};
        return;
    }
    const UINT write = mWaterSsrWrite, read = 1 - write;
    const UINT64 writeOffset = write * D3D12_RAW_UAV_SRV_BYTE_ALIGNMENT;
    const UINT64 readOffset = read * D3D12_RAW_UAV_SRV_BYTE_ALIGNMENT;
    constexpr auto predicateRead = D3D12_RESOURCE_STATE_PREDICATION | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
    constexpr auto sceneRead = D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
    mCommandList->SetComputeRootSignature(mWaterSsrRoot.Get());
    mCommandList->SetComputeRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
    mCommandList->SetComputeRootDescriptorTable(1, GpuDescriptor(HdrSrv));
    mCommandList->SetComputeRootDescriptorTable(2, GpuDescriptor(WaterSsrSrv + read));
    mCommandList->SetComputeRootDescriptorTable(3, GpuDescriptor(SunSrv));
    mCommandList->SetComputeRootDescriptorTable(4, GpuDescriptor(WaterSsrUav + write));
    mCommandList->SetComputeRootDescriptorTable(5, GpuDescriptor(WaterGuardSrv));
    mCommandList->SetComputeRoot32BitConstants(8, 2, &mWaterSsrPreviousFov, 0);
    mCommandList->CopyBufferRegion(mWaterGuardDemand.Get(), writeOffset, mWaterGuardZero.Get(), 0, sizeof(UINT64));
    const auto needWrite = CD3DX12_RESOURCE_BARRIER::Transition(mWaterGuardDemand.Get(),
        D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
    mCommandList->ResourceBarrier(1, &needWrite);
    mCommandList->SetComputeRootUnorderedAccessView(6, mWaterGuardDemand->GetGPUVirtualAddress() + writeOffset);
    mCommandList->SetPipelineState(mWaterGuardDemandPso.Get());
    mCommandList->Dispatch((mClientWidth + 15) / 16, (mClientHeight + 15) / 16, 1);
    const auto predicate = CD3DX12_RESOURCE_BARRIER::Transition(mWaterGuardDemand.Get(),
        D3D12_RESOURCE_STATE_UNORDERED_ACCESS, predicateRead);
    mCommandList->ResourceBarrier(1, &predicate);
    mCommandList->SetPredication(mWaterGuardDemand.Get(), writeOffset, D3D12_PREDICATION_OP_EQUAL_ZERO);
    mCommandList->SetComputeRootShaderResourceView(7, mWaterGuardDemand->GetGPUVirtualAddress() + readOffset);
    if (mConstants->camForward.w > 0.5f) DrawWaterGuard(ringCount);
    mCommandList->SetPipelineState(mWaterSsrTracePso.Get());
    mCommandList->Dispatch(((mClientWidth + 1) / 2 + 7) / 8, ((mClientHeight + 1) / 2 + 7) / 8, 1);
    const D3D12_RESOURCE_BARRIER toResolve[2] = {
        CD3DX12_RESOURCE_BARRIER::Transition(mWaterSsr[write].Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE),
        CD3DX12_RESOURCE_BARRIER::Transition(mHdrTarget.Get(), sceneRead, D3D12_RESOURCE_STATE_UNORDERED_ACCESS) };
    mCommandList->ResourceBarrier(2, toResolve);
    mCommandList->SetComputeRootDescriptorTable(2, GpuDescriptor(WaterSsrSrv + write));
    mCommandList->SetComputeRootDescriptorTable(4, GpuDescriptor(ContactHdrUav));
    mCommandList->SetPipelineState(mWaterSsrResolvePso.Get());
    mCommandList->Dispatch((mClientWidth + 7) / 8, (mClientHeight + 7) / 8, 1);
    const D3D12_RESOURCE_BARRIER ready[2] = {
        CD3DX12_RESOURCE_BARRIER::Transition(mWaterSsr[read].Get(), D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
        CD3DX12_RESOURCE_BARRIER::Transition(mHdrTarget.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, sceneRead) };
    mCommandList->ResourceBarrier(2, ready);
    mCommandList->SetPredication(nullptr, 0, D3D12_PREDICATION_OP_EQUAL_ZERO);
    const auto reset = CD3DX12_RESOURCE_BARRIER::Transition(mWaterGuardDemand.Get(),
        predicateRead, D3D12_RESOURCE_STATE_COPY_DEST);
    mCommandList->ResourceBarrier(1, &reset);
    mWaterSsrWrite = read;
    mWaterSsrPreviousFov = { mConstants->camRight.w, mConstants->camUp.w };
}

void D3DApp::Draw() {
    LARGE_INTEGER cpuMarks[5]; // the CPU's frame: start, recording, submission, present, the GPU waited for
    QueryPerformanceCounter(&cpuMarks[0]);
    ++mFrameNumber;
    const bool trembleTest = !mSettings.tremblePath.empty() && mFrameNumber > TrembleWarmup;
    const UINT slot = mFrameSlot;
    if (mWaveReset) ++mTeleportGen; // teleport outside Draw invalidates any in-flight nadir readbacks
    if (mSlots[slot].pending) {
        WaitForSlot(slot);
        RetireSlot(slot);
    }
    SelectFrameSlot(slot);

    if (!BeginBatchFrame() || !BeginCineFrame()) return;
    ReadFlightContact();
    if (!CabinFlight()) ReadWalkGround();
    if (mStartWalking) {
        WaitForPreviousFrame();
        // A walking test keeps its authored sightline when the ground probe
        // places the feet. Ordinary disembarkation still levels the horizon.
        const bool keepLook=mView==View::Free;
        const Vec3d look=mCamForward;
        mStartWalking = false; ToggleWalking(true);
        if(keepLook && mView==View::Walk && fabs(Dot(look,mCamUp))<.992)mCamForward=look;
        if(mStartSeated && mView==View::Walk){
            // A route may start seated only via the live reach and occupancy checks.
            UpdateCityDoors(0);
            if(ToggleSeat()){
                mSeatBlend=1;
                mCamForward=Normalize(Rotate(mCamForward,mCamUp,mSeatYaw));
            }
        }
        mStartSeated=false;
    }

    LARGE_INTEGER now;
    QueryPerformanceCounter(&now);
    const double elapsed = mLastTime.QuadPart ? double(now.QuadPart - mLastTime.QuadPart) / mFrequency.QuadPart : 0.0;
    const bool routeBatch = !mBatch.empty() && mBatch[mBatchIndex].route;
    const double stepElapsed = mPauseOpen ? 0.0 : (routeBatch || !mSettings.flightAudio.empty() ? (1.0 / 60.0) : elapsed);
    const float dt = (float)(!mCine.empty() ? 1.0 / mCineFps : std::min(stepElapsed, 0.1));
    mLastTime = now;
    if (mFlightTake.Connected()) {
        const FlightTake::Instruments instruments = {mClock, stepElapsed, mShipPos.x, mShipPos.y, mShipPos.z,
            mShipForward.x, mShipForward.y, mShipForward.z, mShipUp.x, mShipUp.y, mShipUp.z,
            mShipVelocity.x, mShipVelocity.y, mShipVelocity.z, mGroundHeight, mFlightCues.heat,
            mFlightPilot.bank, mFlightCues.equivalentAirspeed, mThrottle, mHeadYaw, mHeadPitch,
            Length(mFlightLoads.seatAcceleration), mFlightLoads.mainJet, mFlightPilot.surfaces.airbrakes, mGpuFrameLastMs};
        if (!mFlightTake.ReadControls(instruments)) {
            if (mCineVideo) mCineVideo->Close();
            if (mFlightAudio) mFlightAudio->Close();
            DestroyWindow(mhMainWnd);
            return;
        }
    }
    if (!mSettings.Automated() || routeBatch) {
        mWindTime += stepElapsed * mWeatherRate;
        if (!mWeatherPaused || !mSettings.flightAudio.empty()) mWeatherTime += stepElapsed * mWeatherRate;
    }
    // The calendar advances in simulation seconds. Authored dates and captures are reproducible.
    if (!mSettings.Automated() && !mFixedDate && mCine.empty() && !mFlightTake.Connected() && mSettings.flightAudio.empty())
        mYearDay = PlanetYear::Wrap(mYearDay + stepElapsed * mWeatherRate / 86400.0);
    if (mOrbitalSun && !mSettings.Automated() && mCine.empty() && !mFlightTake.Connected() && mSettings.flightAudio.empty())
        UpdateSeasonSun();
    // Sun input also moves the outer planets. Resolve their positions before moving an attached camera.
    if (mView == View::Free && !mPauseOpen && !mComputerOpen && GetForegroundWindow() == mhMainWnd) {
        const int turn = int(GetAsyncKeyState('P') < 0) - int(GetAsyncKeyState('O') < 0);
        mSunDir = Rotate(mSunDir, kNorth, turn * 0.2 * dt);
    }
    UpdateCelestialFrame();
    mClock += dt;
    if (!mSettings.Automated() && mCine.empty() && !mFlightTake.Connected() && !mPauseOpen)
        AdvanceComputer(dt);
    if (mCine.empty() && !mPauseOpen) {
        if (mFlightTake.Connected() && mFlightTake.board) ToggleWalking();
        // Recheck the autopilot or ramp after both hands have cleared.
        if (TransportInView() && mPilotGrip.Advance(dt,mView==View::Cockpit && CanLeavePilot()))
            BeginTransfer(false);
    }
    const FlightPose flightBefore=FlightPoseNow();
    if (mCine.empty() && !mPauseOpen) {
        if (mView == View::Walk) {
            if (CabinFlight()) {
                UpdateShip(dt);
                PlaceCabinWalker();
            }
            if (!mComputerOpen || Driving() || mTransfer.active || CabinFlight()) UpdateWalking(dt);
        }
        else if (mView == View::Free) { if (!mComputerOpen) UpdateCamera(dt); }
        else UpdateShip(dt);
        AdvanceMission(dt);
        if (mStory.Active()) AdvanceProgramme(dt);
    }
    if (!mPauseOpen) {
        UpdateCityDoors(dt);
        if (CabinFlight()) {
            // Flight contact may defer this step until the GPU approves the
            // hull corridor. Render the new walk pose on the accepted hull.
            const Vec3d eye=CabinLocal(mCamPos-mShipPos),up=CabinLocal(mCamUp);
            mCabin.look=CabinLocal(mCamForward);
            PrepareFlightContact(flightBefore);
            PlaceCabinWalker();
            mCamPos=CabinPoint(eye);
            mCamUp=V9Deck::Frame{mShipPos,mShipForward,mShipUp}.Vector(up);
            ReleaseCabinWalker();
        } else PrepareFlightContact(flightBefore);
    }
    if (mView == View::Free && mCameraMode != CameraMode::Free) {
        mOrbitFrame.Follow(mCamPos - mCameraCentre);
        mOrbitFrame.View(mCamForward, mCamUp);
    }
    // Distant traffic needs a silhouette, not nearby boarding actors
    // or a full terrain refresh for every frame of the approach.
    const bool localShip = mView != View::Bare && mShip.Ready()
        && ((mView != View::Walk && mView != View::Free)
            || ((mTransport.GroundLocked() || mView == View::Walk) && Length(mShipPos - mCamPos) < 250.0));
    const bool hideHull=routeBatch && mBatch[mBatchIndex].hideHull;
    const bool shipDrawn=!hideHull && (localShip || (mView==View::Walk && mShip.Ready() && mShip.HasTransportRig() &&
        V9Arrival::Visible(mShipPos-mCamPos,mCamForward,mShip.EnvelopeRadius(),ViewFov()*XM_PI/180.,
                           mClientWidth,mClientHeight)));

    // The mesh reaches the horizon plus the highest mountains that can rise above it.
    // The face can lead the camera on the tangent plane. The outer envelope still surrounds the nadir.
    const bool airless=NearMoon(mCamPos);
    const Vec3d bodyCamera=mCamPos-(airless?mMoonCentre:Vec3d{});
    const double bodyRadius=airless?mMoonSurface.radius:PlanetRadius;
    const double heightEnvelope=airless?16000:kMaxElevation;
    const Vec3d up=Normalize(bodyCamera);
    const double camAltitude=Length(bodyCamera)-bodyRadius;
    const double clearance=std::max(camAltitude-mGroundHeight,.01);
    const bool piloting = mView == View::Cockpit || mView == View::Bare || mView == View::Chase || CabinFlight();
    if (piloting && mCine.empty() && mDiagnosticView == 0) {
        const double speed = Length(mShipVelocity);
        const double groundFlow = FlightDynamics::Smooth(24, 115, speed)
                                * FlightDynamics::Smooth(0.10, 1.65, speed / std::max(clearance, 35.0));
        const double airFlow = FlightDynamics::Smooth(25, 300, mFlightCues.equivalentAirspeed);
        const double vacuumBurn = (1.0 - FlightDynamics::Smooth(0.005,0.12,mFlightCues.density))
                                * FlightDynamics::Smooth(0.12,0.90,mPlume)*FlightDynamics::Smooth(20,240,speed);
        const double target = std::max(6.0 * airFlow, 3.5 * vacuumBurn) + 2.5 * groundFlow;
        const double follow = mSettings.Automated() ? 1.0 : -std::expm1(-dt / (target > mFlightFovOffset ? 0.55 : 0.85));
        mFlightFovOffset += (target - mFlightFovOffset) * follow;
    } else mFlightFovOffset = 0;
    const float weaponStepDt = !mCine.empty() ? float(1.0 / mCineFps) : (mSettings.Automated() ? float(1.0 / 60.0) : dt);
    if (!mPauseOpen) UpdateWeaponState(weaponStepDt);
    const double pixelAngle=2*std::tan(ViewFov()*XM_PI/360)/mClientHeight;
    const double reliefPixels=kMaxElevation/(Length(mCamPos)*pixelAngle);
    const double proxyRise=mDiagnosticView!=0?0:std::min(std::max((.5-reliefPixels)/.25,0.0),1.0);
    const float earthProxy=airless?1.0f:float(proxyRise*proxyRise*(3-2*proxyRise));
    const bool earthDetailed=!airless && earthProxy<1;
    D3D12_RECT bodyBounds;
    const bool surfaceDetailed=earthDetailed || (airless && CelestialRect(mMoonCentre,bodyRadius+heightEnvelope,bodyBounds));
    const bool surveyPickup=mView==View::Walk && !CabinFlight() && mShip.Ready() && mShip.HasTransportRig();
    const bool readBoulders = surfaceDetailed && (surveyPickup ||
        (airless && mActiveMoon==int(MoonCityBody) && (Driving() || mSurfaceFleet.Uncrewed())));
#if TERRAIN_FOLD_REVIEW
    const auto smooth=[](double a,double b,double v) {
        const double t=std::max(0.0,std::min(1.0,(v-a)/(b-a))); return t*t*(3-2*t);
    };
    const bool foldActive=earthDetailed && clearance<900.0;
    const double foldClearanceFade=foldActive?(1.0-smooth(650.0,900.0,clearance)):0.0;
    TerrainFoldGrid::BodyChart foldChart=TerrainFoldGrid::Chart(up);
    if (mFoldAtlasValid) {
        const TerrainFoldGrid::BodyChart prior={mLastFoldGrid.chart.x,mLastFoldGrid.chart.y};
        const double axis[3]={up.x,up.y,up.z};
        if (prior.sign*axis[prior.axis]>.82*std::abs(axis[foldChart.axis])) foldChart=prior;
    }
    double chartX=0,chartY=0;
    TerrainFoldGrid::Project(foldChart,up,bodyRadius,chartX,chartY);
    const double stableMesh=(foldActive && clearance<220.0)?smooth(.42,.70,mFoldRoughness)*(1-smooth(175,220,clearance)):0;
#endif
    if(mMoonMesh!=mActiveMoon){mTerrainKept=mScreenKept=mHistoryValid=false;mMeshFrozen=false;}
    mMoonMesh=mActiveMoon;

    // Tremble test: the mesh is placed as if the camera flew forward, while the camera stays still.
    Vec3d meshUp = up;
    if (trembleTest) {
        const Vec3d horizontal = Normalize(mCamForward - up * Dot(mCamForward, up));
        const double distance = mSettings.trembleSpeed * clearance / 60.0 * (mFrameNumber - TrembleWarmup);
        meshUp = Normalize(Rotate(mCamPos, Normalize(Cross(up, horizontal)), distance / Length(mCamPos)));
    }
#if TERRAIN_FOLD_REVIEW
    // The tremble diagnostic moves the same tracking point as flight while its real eye stays still.
    TerrainFoldGrid::Project(foldChart,meshUp,bodyRadius,chartX,chartY);
#endif

    bool reuseMeshFrame = false;
    bool recoverExactMesh = false;
    if (!mMeshFrozen) {
        const double horizon = std::acos(std::min(1.0,(bodyRadius-(airless?16000:0))/Length(bodyCamera)));
        const double mountains = std::acos(bodyRadius / (bodyRadius + heightEnvelope));
        const double extent = bodyRadius * std::tan(std::min(horizon + mountains, kMaxCoverage));

        // On a moon the mesh follows ground filtered at the face's own scale. Finer relief would rescale
        // every vertex each frame (docs/log/spec-stabilite.md, cause 2).
        const double meshGround = airless ? mMoonSurface.Height(Airless::Vec{ bodyCamera.x, bodyCamera.y, bodyCamera.z },
            std::max(.25, mFaceFactor * clearance)) : mGroundHeight;
        const double meshClearance = std::max(camAltitude - meshGround, .01);
        double desiredHalfWidth = std::min(mFaceFactor * meshClearance, extent);
#if TERRAIN_FOLD_REVIEW
        // A 25 cm native face supplies fixed parent triangles. The domain shader
        // resolves the same geological sheet at a finer, world-anchored pitch.
        desiredHalfWidth+=stableMesh*(.125*FaceCells-desiredHalfWidth);
#endif
        const UINT desiredRingCount = std::min(MaxRings, (UINT)std::ceil(std::log(extent / desiredHalfWidth) / std::log(RingGrowth)));
        const double desiredOuterSpan = extent - desiredHalfWidth;
        const double cell = 2.0 * desiredHalfWidth / FaceCells;
        const double lead = cell / (cell + 8.0 * FineMinCell);
        // As cells get finer, keep more of the foreground in the face. Bound radial ring shear to a quarter.
        const double nearLimit = desiredHalfWidth * (0.55 + 3.45 * lead * lead);
        const double ringLimit = 0.25 * desiredOuterSpan;
        const double limit = nearLimit * ringLimit / std::hypot(nearLimit, ringLimit);
        const Vec3d desiredOffset = surfaceDetailed && !trembleTest
            ? TerrainFocus::Offset(bodyCamera, mCamForward, mCamUp, std::tan(ViewFov() * XM_PI / 360.0),
                                   double(mClientWidth) / mClientHeight, bodyRadius, meshGround, limit)
            : Vec3d{};

        bool canAnchor = surfaceDetailed && !trembleTest && mDiagnosticView == 0.0f && mTerrainKept
            && mMeshAnchorValid && mTeleportGen == mMeshAnchorTeleportGen
            && mErosionMode == mMeshAnchorErosionMode;
#if TERRAIN_FOLD_REVIEW
        if (foldActive) canAnchor = false;
#endif
        const double anchoredReach = mMeshHalfWidth * std::pow(RingGrowth, (double)mMeshRingCount);
        if (canAnchor && mMeshHalfWidth > 0.0 && anchoredReach >= 0.995 * extent) {
            const double curPlaneX = Dot(bodyCamera, mMeshX);
            const double curPlaneY = Dot(bodyCamera, mMeshY);
            const double drift = std::hypot(curPlaneX, curPlaneY);
            const double centerDrift = Length(mMeshX * curPlaneX + mMeshY * curPlaneY + desiredOffset - mMeshOffset);
            if (drift <= 0.12 * mMeshHalfWidth
                && desiredRingCount == mMeshRingCount
                && std::abs(desiredHalfWidth - mMeshHalfWidth) <= 0.04 * mMeshHalfWidth
                && centerDrift <= 0.12 * mMeshHalfWidth) {
                // A paired lattice cannot be reused as an exact grid. Once
                // motion fits the usual anchor bounds again, build one exact
                // mesh at the new location. Otherwise consecutive rebuilds
                // would keep selecting pairs until the ship stopped.
                recoverExactMesh = mTerrainPairs;
                reuseMeshFrame = !mTerrainPairs;
            }
        }
        if (!reuseMeshFrame) {
            mMeshHalfWidth = desiredHalfWidth;
            mMeshRingCount = desiredRingCount;
            mMeshOuterSpan = desiredOuterSpan;
            mMeshOffset = desiredOffset;

            // Face frame: z is the nadir, x is anchored on the north so the face does not twist with the heading.
            mMeshZ = meshUp;
            mMeshX = Cross(kNorth, meshUp);
            if (Length(mMeshX) < 1e-6) mMeshX = Cross({ 1.0, 0.0, 0.0 }, meshUp); // ponytail: the face spins over the poles
            mMeshX = Normalize(mMeshX);
            mMeshY = Cross(meshUp, mMeshX);
#if TERRAIN_FOLD_REVIEW
            if (stableMesh>0) {
                const Vec3d anchor=TerrainFoldGrid::Direction(foldChart,256.0*std::round(chartX/256.0),256.0*std::round(chartY/256.0),bodyRadius);
                if (anchor.x!=mFoldLocalFrame.up.x || anchor.y!=mFoldLocalFrame.up.y || anchor.z!=mFoldLocalFrame.up.z)
                    mFoldLocalFrame=TerrainFoldGrid::Rebase(mFoldLocalFrame,anchor,meshUp,bodyRadius);
                mMeshZ=Normalize(meshUp*(1-stableMesh)+anchor*stableMesh);
                mMeshX=Cross(kNorth,mMeshZ);
                if (Length(mMeshX)<1e-6) mMeshX=Cross(Vec3d{1,0,0},mMeshZ);
                mMeshX=Normalize(mMeshX);
                const Vec3d aligned=Normalize(mFoldLocalFrame.east-mMeshZ*Dot(mFoldLocalFrame.east,mMeshZ));
                const double yaw=std::atan2(Dot(Cross(mMeshX,aligned),mMeshZ),Dot(mMeshX,aligned));
                mMeshX=stableMesh>=1 ? aligned : Normalize(Rotate(mMeshX,mMeshZ,stableMesh*yaw));
                mMeshY=Cross(mMeshZ,mMeshX);
                const double scale=bodyRadius/Dot(meshUp,mMeshZ);
                const double x=Dot(meshUp,mMeshX)*scale, y=Dot(meshUp,mMeshY)*scale;
                const Vec3d centre=mMeshX*x+mMeshY*y;
                const Vec3d fixed=mMeshX*TerrainFoldGrid::Snap(x,mFoldLocalFrame.phaseX)
                                 +mMeshY*TerrainFoldGrid::Snap(y,mFoldLocalFrame.phaseY);
                mMeshOffset=centre+mMeshOffset*(1-stableMesh)+(fixed-centre)*stableMesh;
            }
#endif
        }
    }
    const Vec3d faceX = mMeshX, faceY = mMeshY, faceZ = mMeshZ;
    const double halfWidth = mMeshHalfWidth;
    const UINT ringCount = mMeshRingCount;
    const UINT vertexCount = FaceVertexCount + ringCount * RingVertexCount;
    const UINT indexCount = 6 * (FaceCells * FaceCells + ringCount * RingVertexCount);
    auto toLocal = [&](const Vec3d& v) {
        return XMVectorSet((float)Dot(v, faceX), (float)Dot(v, faceY), (float)Dot(v, faceZ), 0.0f);
    };
    // Camera on the face frame, in double precision: right above the face's centre unless the mesh is frozen.
    const double camHeight = Dot(bodyCamera, faceZ) - bodyRadius;
    mConstants->camPlane = { (float)Dot(bodyCamera, faceX), (float)Dot(bodyCamera, faceY), 0.0f, 0.0f };
    const float observerTarget=mWorldValid && Length(mCamPos-mWorldProbePos)<250
        ? ObserverCanopy(mHabitat[5].x,float(clearance),mHabitat[5].y) : 0.0f;
    // Hidden stills use the settled world value. Interactive response converges
    // in real time, with no framing-dependent luminance histogram.
    mObserverCanopy=mSettings.Automated()?observerTarget:
        mObserverCanopy+(observerTarget-mObserverCanopy)*(1.0f-std::exp(-dt/0.35f));
    mConstants->camPlane.w=mObserverCanopy;

    // Anchor of the fine detail drawn in the pixels: the multiple of kDetailUnit closest to the camera.
    // Pixels work from it in float, with exact lattice indices at the planet's scale.
    const double ax = std::round(bodyCamera.x / kDetailUnit), ay = std::round(bodyCamera.y / kDetailUnit),
        az = std::round(bodyCamera.z / kDetailUnit);
    const bool coldReview = mHabitatTrial == HabitatTrial::ColdLandscape;
    const bool gameBiomes = (mHabitatTrial == HabitatTrial::Off || coldReview) && mGrassReview == GrassReview::Off
                         && mBiomeReview == BiomeReview::Off && mShoreReview == ShoreReview::Off;
    const bool formations = mHabitatTrial == HabitatTrial::Formations;
    const bool seasons = mHabitatTrial == HabitatTrial::AnnualCycle;
    const bool treesInSeason = mHabitatTrial == HabitatTrial::TreeCycle;
    const bool handoffReview=mHabitatTrial==HabitatTrial::CanopyHandoff;
    const bool handoff=!handoffReview || mHabitatAfter;
    const bool diverse = gameBiomes || handoffReview || seasons || treesInSeason || (formations && mHabitatAfter);
    const bool woodland = diverse || formations || (mHabitatTrial == HabitatTrial::WoodlandLayout && mHabitatAfter);
    const uint32_t surfaceFlags = (mHabitatTrial != HabitatTrial::ShingleRelief || mHabitatAfter ? SHINGLE_RELIEF_FLAG : 0u)
                                | (gameBiomes && (!coldReview || mHabitatAfter) ? COLD_HABITAT_FLAG : 0u)
                                | (handoff ? CANOPY_HANDOFF_FLAG : 0u)
                                | (woodland ? WOODLAND_LAYOUT_FLAG : 0u)
                                | (diverse ? BIOME_DIVERSITY_FLAG : 0u)
                                | (mHabitatTrial != HabitatTrial::ShingleSorting || mHabitatAfter ? SHINGLE_SORTING_FLAG : 0u);
    std::copy(mTuftProjection,mTuftProjection+2,mConstants->tuftProjection);
    mConstants->planetSeason = {float(PlanetYear::NorthWave(mYearDay - 18.0)), float(PlanetYear::NorthWave(mYearDay - 21.0)),
                                (gameBiomes || handoffReview || (treesInSeason && mHabitatAfter)) ? 1.0f : 0.0f,
                                (gameBiomes || handoffReview || treesInSeason || (seasons && mHabitatAfter))
                                    ? 2.0f + float(PlanetYear::NorthWave(mYearDay + PlanetYear::Days * 0.25 - 55.0)) : 0.0f};
    mConstants->detailAnchor = { (int32_t)ax, (int32_t)ay, (int32_t)az, (int32_t)surfaceFlags };
    mConstants->detailOrigin = { (float)(bodyCamera.x - ax * kDetailUnit), (float)(bodyCamera.y - ay * kDetailUnit),
        (float)(bodyCamera.z - az * kDetailUnit), (float)kDetailUnit };

    // Rendering happens in the face frame with the camera at the origin: no large float coordinates.
    // Overlay state never enters temporal history. The voice animation follows wall time.
    mConstants->coordinateInfo = {};
    if(mAtTitle)mConstants->coordinateInfo.w=UINT(GetTickCount64()%60000u);
    const bool interactive = !mSettings.Automated() && mCine.empty() && !mFlightTake.Connected()
        && !mPauseOpen && !mComputerOpen && mDiagnosticView == 0.0f && mSettings.glassTest == 0.0f
        && mSettings.flightPipe.empty() && mSettings.flightVideo.empty() && mSettings.flightAudio.empty();
    if (interactive) {
        const auto ticks=GetTickCount64();
        mConstants->coordinateInfo.z = ticks<mVoiceActivityUntil ? mVoiceActivity : 0u;
        mConstants->coordinateInfo.w = UINT(ticks%8000u);
    }
    // Count real intervals before the 100 ms simulation clamp, also in windowed play.
    if (interactive && mShowFps && elapsed > 0.0) {
        mFpsSeconds += elapsed;
        ++mFpsIntervals;
        if (mFpsSeconds >= 0.5) {
            mVisibleFps = UINT(std::min(999.0, std::max(1.0, std::round(mFpsIntervals / mFpsSeconds))));
            mFpsIntervals = 0;
            mFpsSeconds = 0.0;
        }
    } else {
        mFpsSeconds = 0.0;
        mFpsIntervals = mVisibleFps = 0;
    }
    if (mCoordinates && !mPauseOpen && !mComputerOpen) {
        const bool orbit = mView == View::Free && mCameraMode != CameraMode::Free;
        const int body = orbit ? mCameraBody : (airless ? mActiveMoon : Celestial::Exolune);
        const bool lunar = body >= 0 && body < int(Celestial::MoonCount);
        const Vec3d up = orbit ? mOrbitFrame.vertical : SurfaceUp(mCamPos);
        const double lon = std::atan2(up.z, up.x), toDegrees = 180.0 / XM_PI;
        const Vec3d north = { -up.y * std::cos(lon), std::hypot(up.x, up.z), -up.y * std::sin(lon) };
        const Vec3d east = { -std::sin(lon), 0.0, std::cos(lon) };
        const Vec3d forward = Normalize(mCamForward);
        const double pitch = -std::asin(std::min(std::max(Dot(forward, up), -1.0), 1.0)) * toDegrees;
        const Vec3d facing = orbit ? mOrbitFrame.heading : forward;
        const double heading = std::atan2(Dot(facing, east), Dot(facing, north)) * toDegrees;
        char lines[2][64] = {};
        const double lat = std::asin(std::min(std::max(up.y, -1.0), 1.0)) * toDegrees;
        if (lunar || body == Celestial::Exolune)
            snprintf(lines[0], sizeof(lines[0]), "LAT %.6f  LON %.6f  GRAINE %u",
                lat, lon * toDegrees, lunar ? Celestial::Moons[body].seed : mSettings.seed);
        else
            snprintf(lines[0], sizeof(lines[0]), "LAT %.6f  LON %.6f", lat, lon * toDegrees);
        if (body == Celestial::Exolune)
            snprintf(lines[1], sizeof(lines[1]), "ALT MER %.1f M  TANGAGE %.2f  CAP %.2f",
                Length(mCamPos) - PlanetRadius, pitch, heading);
        else if (lunar && body == mActiveMoon)
            snprintf(lines[1], sizeof(lines[1]), "LUNE %d ALT SOL %.1f M  TANGAGE %.2f  CAP %.2f",
                body + 1, SurfaceAltitude(mCamPos) - mGroundHeight, pitch, heading);
        else
            snprintf(lines[1], sizeof(lines[1]), "%s %d ALT %.1f M  TANGAGE %.2f  CAP %.2f",
                lunar ? "LUNE" : "PLANETE", lunar ? body + 1 : body - int(Celestial::MoonCount) + 1,
                Length(mCamPos - mCameraCentre) - mCameraRadius, pitch, heading);
        mConstants->coordinateInfo.x = UINT(std::strlen(lines[0]));
        mConstants->coordinateInfo.y = UINT(std::strlen(lines[1]));
        static_assert(sizeof(lines) == sizeof(mConstants->coordinateText), "Coordinate text packing must match HLSL.");
        std::memcpy(mConstants->coordinateText, lines, sizeof(lines));
    }
    const float fovY = XMConvertToRadians((float)ViewFov());
    const float aspect = float(mClientWidth) / float(mClientHeight);
    const Vec3d viewUp = mCamUp;
    const XMMATRIX view = XMMatrixLookToLH(XMVectorZero(), toLocal(mCamForward), toLocal(viewUp));
    const auto celestialBodies=Celestial::System(mWeatherTime,{mSunDir.x,mSunDir.y,mSunDir.z});
    const Celestial::Vector celestialCamera={mCamPos.x*.001,mCamPos.y*.001,mCamPos.z*.001};
    // Fixed 5 cm near plane preserves nearby cliffs; infinite reversed Z also preserves astronomical bodies.
    const float nearZ=0.05f;
    const float focal=1.0f/std::tan(fovY*.5f);
    const XMMATRIX proj=XMMatrixSet(focal/aspect,0,0,0, 0,focal,0,0, 0,0,0,1, 0,0,nearZ,0);

    // Camera axes, as XMMatrixLookToLH builds them, for the culling in the compute shader.
    const XMVECTOR camForward = XMVector3Normalize(toLocal(mCamForward));
    const XMVECTOR camRight = XMVector3Normalize(XMVector3Cross(toLocal(viewUp), camForward));
    const XMVECTOR camUp = XMVector3Cross(camForward, camRight);
    XMStoreFloat4(&mConstants->camForward, camForward);
    // Any visible near water may lie down the slope from the camera. Use the planet's full relief envelope here.
    mConstants->camForward.w = earthDetailed && mWaterSsrEnabled && !mWireframe && mDiagnosticView == 0.0f
        && camAltitude < 10000.0 + WaterReflectionDistance ? 1.0f : 0.0f;
    XMStoreFloat4(&mConstants->camRight, camRight);
    XMStoreFloat4(&mConstants->camUp, camUp);
    mConstants->camUp.w = std::tan(fovY * 0.5f);
    mConstants->camRight.w = mConstants->camUp.w * aspect;
    XMStoreFloat4x4(&mConstants->viewProj, XMMatrixTranspose(view * proj));

    // Temporal smoothing: from the current face frame, camera at the origin, to the previous frame's clip
    // space. Rotation between the two face frames, and the camera's move, both computed in double.
    const Vec3d move = mCamPos - mPrevCamPos;
    const XMFLOAT3 terrainCamMove = { (float)Dot(faceX, move), (float)Dot(faceY, move), (float)Dot(faceZ, move) };
    const double terrainMoveMax = std::max(5000.0, 0.25 * std::max(clearance, 1000.0));
    const bool terrainTemporalAllowed = mHistoryValid && mTerrainHistoryValid && !mTerrainFullMode
        && Dot(Normalize(mSunDir), mPrevTerrainSunDir) > 0.999999 && Length(move) < terrainMoveMax;
    const Vec3d axes[3] = { faceX, faceY, faceZ };
    XMFLOAT4X4 toPrevious = {};
    for (int i = 0; i < 3; ++i)
        toPrevious.m[i][0] = (float)Dot(mPrevFaceX, axes[i]), toPrevious.m[i][1] = (float)Dot(mPrevFaceY, axes[i]),
        toPrevious.m[i][2] = (float)Dot(mPrevFaceZ, axes[i]);
    toPrevious.m[3][0] = (float)Dot(mPrevFaceX, move);
    toPrevious.m[3][1] = (float)Dot(mPrevFaceY, move);
    toPrevious.m[3][2] = (float)Dot(mPrevFaceZ, move);
    toPrevious.m[3][3] = 1.0f;
    XMStoreFloat4x4(&mConstants->reproject, XMMatrixTranspose(XMLoadFloat4x4(&toPrevious) * mPrevViewProj));
    // The ship's pixels follow the ship: a point fixed in its frame, carried from this frame's ship to the previous
    // one's, then into the previous camera (ToneMap.hlsl, on visible ship pixels).
    // The planet frame is left-handed (east x north = down): Cross(up, forward) is the right, as for the camera.
    const Vec3d shipLeft = Cross(mShipForward, mShipUp), shipBack = mShipForward * -1.0;
    mConstants->shipSphere = { 0.0f, 0.0f, 0.0f, 0.0f };
    if (shipDrawn) {
        const Vec3d prevLeft = Cross(mPrevShipForward, mPrevShipUp), prevBack = mPrevShipForward * -1.0;
        auto carry = [&](const Vec3d& w) {
            return prevLeft * Dot(w, shipLeft) + prevBack * Dot(w, shipBack) + mPrevShipUp * Dot(w, mShipUp);
        };
        XMFLOAT4X4 toPreviousShip = {};
        for (int i = 0; i < 3; ++i) {
            const Vec3d w = carry(axes[i]);
            toPreviousShip.m[i][0] = (float)Dot(mPrevFaceX, w), toPreviousShip.m[i][1] = (float)Dot(mPrevFaceY, w),
            toPreviousShip.m[i][2] = (float)Dot(mPrevFaceZ, w);
        }
        const Vec3d shift = (mPrevShipPos - mPrevCamPos) + carry(mCamPos - mShipPos);
        toPreviousShip.m[3][0] = (float)Dot(mPrevFaceX, shift);
        toPreviousShip.m[3][1] = (float)Dot(mPrevFaceY, shift);
        toPreviousShip.m[3][2] = (float)Dot(mPrevFaceZ, shift);
        toPreviousShip.m[3][3] = 1.0f;
        XMStoreFloat4x4(&mConstants->reprojectShip, XMMatrixTranspose(XMLoadFloat4x4(&toPreviousShip) * mPrevViewProj));
        XMStoreFloat4(&mConstants->shipSphere, toLocal(mShipPos - mCamPos + shipBack * mShip.Profile().centreY + mShipUp * mShip.Profile().centreZ));
        mConstants->shipSphere.w = mShip.EnvelopeRadius();
    }
    const Vec3d localWind = airless ? Vec3d{} : ClimateWindAt(mCamPos);
    const double effectsDt = mSettings.Automated() && mCine.empty() ? 1.0 / 60.0 : dt;
    if (mShip.Ready()) UpdateShipFrame(dt, faceX, faceY, faceZ);
    // True world-space Lagrangian ship thruster downwash & wingtip wake (C3), driven by each active nozzle's
    // exact mouth position, exhaust axis, and thrust power from Ship::Frame().
    {
        const bool jumped = !mHistoryValid || Length(mCamPos - mPrevCamPos) > 4000.0;
        if (airless || jumped) {
            mDownwashSim.Reset();
            mDownwashUploaded = 0;
        }
        const bool shipActive = !airless && mShip.Ready()
            && (shipDrawn || mView == View::Bare || mView == View::Cockpit || mView == View::Chase)
            && Length(mShipPos - mCamPos) < 320.0;
        if (!airless && mDownwashGpu && (shipActive || mDownwashSim.AliveCount() > 0)) {
            const double shipFloor = (mShip.HasTransportRig() && mTransportGroundKnown)
                ? std::max(mTransportGround, 0.0) : std::max(mGroundHeight, 0.0);
            const double shipClearance = shipActive ? std::max(SurfaceAltitude(mShipPos) - shipFloor, 0.3) : 1000.0;
            const bool overWater = shipFloor <= 0.35;
            const bool overSnow = (mWorldValid && (mHabitat[0].w > 0.35f || mHabitat[4].y > 0.35f)) || (mSmoothSnow > 0.25f);
            const double shipSpeed = Length(mShipVelocity);
            const bool autoStill = mSettings.Automated() && mCine.empty() && !SimulatedRoute();

            auto collectJets = [&](Vec3d shipPosAt, std::array<DownwashJet, DownwashSim::MaxJets>& jets) -> uint32_t {
                uint32_t count = 0;
                if (!shipActive) return 0;
                const auto& sc = mShip.Frame();
                const auto& prof = mShip.Profile();
                const Vec3d sLeft = shipLeft;
                const Vec3d sBack = mShipForward * -1.0;
                const Vec3d sUp = mShipUp;
                const Vec3d surfUp = SurfaceUp(shipPosAt);
                auto toWorldPos = [&](double lx, double ly, double lz) {
                    return shipPosAt + sLeft * lx + sBack * ly + sUp * lz;
                };
                auto toWorldDir = [&](double dx, double dy, double dz) {
                    const Vec3d v = sLeft * dx + sBack * dy + sUp * dz;
                    const double l = Length(v);
                    return l > 1e-6 ? v * (1.0 / l) : (surfUp * -1.0);
                };
                auto addJet = [&](Vec3d mouth, Vec3d dir, double radius, double power, double speed, double wingSide, double weight) {
                    if (count >= DownwashSim::MaxJets || power <= 0.015) return;
                    jets[count++] = { mouth, dir, radius, FlightDynamics::Clamp(power, 0.0, 1.0), speed, wingSide, weight };
                };

                const double mainRaw = mShip.HasTransportRig() ? mTransportExhaust.MainPower() : mPlume;
                const double mainP = (autoStill && shipSpeed > 18.0) ? std::max(mainRaw, 0.42) : mainRaw;
                const double supportAcc = Length(mFlightLoads.supportThrust);
                const double supportRaw = FlightDynamics::Clamp(supportAcc / 11.5, 0.0, 1.0);
                const double supportP = (autoStill && shipClearance > 2.0 && shipSpeed < 22.0) ? std::max(supportRaw, 0.78) : supportRaw;
                const double retroP = mShip.HasTransportRig() ? std::max(0.0, -mTransportExhaust.ahead) : std::max(0.0, mFlightLoads.retroJet);
                const bool parked = mShip.HasTransportRig() && mTransport.GroundLocked() && supportP < 0.05 && mainP < 0.05 && mTransportExhaust.lift < 0.05;
                if (parked) return 0;

                if (prof.model == ShipModel::Navette) {
                    if (mShip.HasTransportRig()) {
                        // V9 Transport: 2 real vectoring main grilles rotating cleanly between aft cruise and vertical hover!
                        const double angle = FlightDynamics::Clamp(double(sc.automation.z), 0.0, 1.570796327);
                        const double downF = std::sin(angle), aftF = std::max(0.0, std::cos(angle));
                        const double grilleP = (autoStill && shipClearance > 2.0 && shipSpeed < 22.0) ? std::max(mainP, 0.78) : mainP;
                        const double effDown = (autoStill && shipClearance > 2.0 && shipSpeed < 22.0 && angle < 0.2) ? 1.0 : downF;
                        const double effAft = (autoStill && shipClearance > 2.0 && shipSpeed < 22.0 && angle < 0.2) ? 0.0 : aftF;
                        for (int k = 0; k < 2; ++k) {
                            const auto& n = sc.nozzles[k];
                            const Vec3d aft = { n.axisHeight.x, n.axisHeight.y, n.axisHeight.z };
                            const Vec3d wAx = { n.widthAxis.x, n.widthAxis.y, n.widthAxis.z };
                            Vec3d nUp = Cross(aft, wAx);
                            if (nUp.z < 0.0) nUp = nUp * -1.0;
                            const Vec3d jLocal = Normalize(aft * effAft - nUp * effDown);
                            const double mouthR = std::max(0.35, double(n.mouthWidth.w));
                            addJet(toWorldPos(n.mouthWidth.x, n.mouthWidth.y, n.mouthWidth.z),
                                   toWorldDir(jLocal.x, jLocal.y, jLocal.z), mouthR, grilleP, 28.0, 0.0, 1.15);
                        }
                        if (retroP > 0.02) {
                            const auto& rp = sc.ports[0];
                            for (int side : { 1, -1 }) {
                                addJet(toWorldPos(rp.mouthRadius.x * side, rp.mouthRadius.y, rp.mouthRadius.z),
                                       toWorldDir(rp.axis.x * side, rp.axis.y, rp.axis.z),
                                       std::max(0.15, double(rp.mouthRadius.w)), retroP, 22.0, 0.0, 0.55);
                            }
                        }
                        // Transport V9 ventral trim & reaction-control ports (exact mirror of ShipPlume.hlsli TransportPort).
                        const Vec3d tSlide = { -double(sc.thrust.w), 0.0, std::min(0.0, double(sc.thrust.z)) + double(sc.automation.w) };
                        const Vec3d tTorque = { -double(sc.turn.x), -double(sc.thrust.y), -double(sc.turn.y) };
                        const double tReact = double(sc.supportExhaust.w);
                        const Vec3d tCentre = { 0.0, double(prof.centreY), double(prof.centreZ) };
                        for (int p = 1; p < SHIP_TRANSPORT_PORT_PAIRS; ++p) {
                            const auto& tp = sc.ports[p];
                            for (int side : { 1, -1 }) {
                                const Vec3d pAt = { double(tp.mouthRadius.x) * side, double(tp.mouthRadius.y), double(tp.mouthRadius.z) };
                                const Vec3d pTo = { double(tp.axis.x) * side, double(tp.axis.y), double(tp.axis.z) };
                                const Vec3d push = pTo * -1.0;
                                const Vec3d levRaw = Cross(pAt - tCentre, push);
                                const double levL = Length(levRaw);
                                const double dem = tReact > 0.0
                                    ? FlightDynamics::Clamp(Dot(push, tSlide) + (levL > 1e-4 ? tReact * Dot(levRaw * (1.0 / levL), tTorque) : 0.0), 0.0, 1.0)
                                    : 0.0;
                                const double portP = FlightDynamics::Smooth(0.02, 0.65, dem);
                                if (portP > 0.03) {
                                    addJet(toWorldPos(pAt.x, pAt.y, pAt.z), toWorldDir(pTo.x, pTo.y, pTo.z),
                                           std::max(0.12, double(tp.mouthRadius.w)), portP, 20.0, 0.0, 0.42);
                                }
                            }
                        }
                    } else {
                        for (int k = 0; k < 2; ++k) {
                            const auto& n = sc.nozzles[k];
                            addJet(toWorldPos(n.mouthWidth.x, n.mouthWidth.y, n.mouthWidth.z),
                                   toWorldDir(n.axisHeight.x, n.axisHeight.y, n.axisHeight.z),
                                   std::max(0.30, double(n.mouthWidth.w)), mainP, 30.0, 0.0, 1.0);
                        }
                        const double shutVertP = std::max(supportP, std::max(0.0, mJets[1]) * 0.85);
                        if (shutVertP > 0.03) {
                            const Vec3d supDir = supportAcc > 0.25 ? (mFlightLoads.supportThrust * (-1.0 / supportAcc)) : (sUp * -1.0);
                            for (int side : { 1, -1 }) {
                                for (int row : { -1, 1 }) {
                                    addJet(toWorldPos(sc.supportOutlet.x * side, sc.supportOutlet.y + row * sc.supportOutlet.w, sc.supportOutlet.z),
                                           Normalize(supDir + sLeft * (0.08 * side)), 0.24, shutVertP, 23.0, 0.0, 0.55);
                                }
                            }
                        }
                        if (retroP > 0.02) {
                            for (int side : { 1, -1 }) {
                                addJet(toWorldPos(sc.retroOutlet.x * side, sc.retroOutlet.y, sc.retroOutlet.z),
                                       toWorldDir(0.28 * side, -1.0, -0.07), 0.16, retroP, 21.0, 0.0, 0.45);
                            }
                        }
                    }
                } else if (prof.model == ShipModel::Chasseur) {
                    // Chasseur: 4 exact rear main nozzles (FIGHTER_NOZZLE), 4 ventral belly support outlets,
                    // 2 nose retro outlets, and all 10 small vertical / translation / attitude RCS jets (FIGHTER_JET_AT).
                    static constexpr double kNoz[4][4] = {
                        {  0.93, 4.78, 0.50, 0.31 }, { -0.93, 4.78, 0.50, 0.31 },
                        {  1.85, 3.60, 0.36, 0.20 }, { -1.85, 3.60, 0.36, 0.20 }
                    };
                    if (mainP > 0.02) {
                        for (int k = 0; k < 4; ++k) {
                            addJet(toWorldPos(kNoz[k][0], kNoz[k][1], kNoz[k][2]),
                                   sBack, kNoz[k][3], mainP, 32.0, 0.0, k < 2 ? 0.90 : 0.45);
                        }
                    }
                    if (supportP > 0.03) {
                        const Vec3d supDir = supportAcc > 0.25 ? (mFlightLoads.supportThrust * (-1.0 / supportAcc)) : (surfUp * -1.0);
                        for (int side : { 1, -1 }) {
                            for (int row : { -1, 1 }) {
                                addJet(toWorldPos(sc.supportOutlet.x * side, sc.supportOutlet.y + row * sc.supportOutlet.w, sc.supportOutlet.z),
                                       Normalize(supDir + sLeft * (0.10 * side)), 0.22, supportP, 23.0, 0.0, 0.55);
                            }
                        }
                    }
                    if (retroP > 0.02) {
                        for (int side : { 1, -1 }) {
                            addJet(toWorldPos(sc.retroOutlet.x * side, sc.retroOutlet.y, sc.retroOutlet.z),
                                   toWorldDir(0.28 * side, -1.0, -0.07), 0.15, retroP, 20.0, 0.0, 0.45);
                        }
                    }
                    // Exact 10 small RCS / vertical / attitude thrusters matching ShipPlume.hlsli & ShipChasseur.hlsli!
                    static constexpr double kFighterJetAt[10][3] = {
                        {  3.05,  1.632, 0.297 }, {  3.05,  1.632, 0.220 }, {  1.378,  4.28, 0.500 },
                        { -3.05,  1.632, 0.297 }, { -3.05,  1.632, 0.220 }, { -1.378,  4.28, 0.500 },
                        {  0.00, -4.120, 0.542 }, {  0.00, -4.120, 0.032 }, {  0.450, -4.12, 0.310 }, { -0.450, -4.12, 0.310 }
                    };
                    static constexpr double kJetTo[10][3] = {
                        { 0, 0,  1 }, { 0, 0, -1 }, {  1, 0, 0 },
                        { 0, 0,  1 }, { 0, 0, -1 }, { -1, 0, 0 },
                        { 0, 0,  1 }, { 0, 0, -1 }, {  1, 0, 0 }, { -1, 0, 0 }
                    };
                    const double supSuppress = 1.0 - FlightDynamics::Smooth(0.07, 0.21, double(sc.supportExhaust.w));
                    const Vec3d slide = { -mJets[0] * supSuppress, 0.0, mJets[1] * supSuppress };
                    const Vec3d torque = { -mJets[3], -mJets[2], -mJets[4] };
                    const double aheadSpd = std::abs(Dot(mShipVelocity, mShipForward));
                    const double rcsHover = 1.0 - FlightDynamics::Smooth(4.0, 18.0, aheadSpd);
                    if (rcsHover > 0.02 && (Length(slide) > 0.04 || Length(torque) > 0.04)) {
                        const Vec3d fCentre = { 0.0, double(prof.centreY), double(prof.centreZ) };
                        for (int k = 0; k < 10; ++k) {
                            const Vec3d at = { kFighterJetAt[k][0], kFighterJetAt[k][1], kFighterJetAt[k][2] };
                            const Vec3d to = { kJetTo[k][0], kJetTo[k][1], kJetTo[k][2] };
                            const Vec3d push = to * -1.0;
                            const Vec3d lev = Cross(at - fCentre, push);
                            const double levL = Length(lev);
                            const double want = Dot(push, slide) + (levL > 1e-3 ? Dot(lev, torque) / levL : 0.0);
                            const double rcsP = FlightDynamics::Clamp(2.0 * want - 0.15, 0.0, 1.0) * rcsHover;
                            if (rcsP > 0.03) {
                                addJet(toWorldPos(at.x, at.y, at.z), toWorldDir(to.x, to.y, to.z),
                                       0.16, rcsP, 20.0, 0.0, 0.52);
                            }
                        }
                    }
                } else if (prof.model == ShipModel::Classique) {
                    if (mainP > 0.02) {
                        for (int k = 0; k < 3; ++k) {
                            addJet(toWorldPos(1.25 * (k - 1), 2.774, 0.022), sBack, 0.30, mainP, 30.0, 0.0, 0.75);
                        }
                    }
                    if (supportP > 0.03) {
                        const Vec3d supDir = supportAcc > 0.25 ? (mFlightLoads.supportThrust * (-1.0 / supportAcc)) : (surfUp * -1.0);
                        addJet(toWorldPos(0.0, 0.8, -0.6), supDir, 0.35, supportP, 22.0, 0.0, 1.0);
                    }
                    static constexpr double kClassicJetAt[10][3] = {
                        {  3.00,  2.40,  0.15 }, {  3.00,  2.40, -0.05 }, {  3.05,  2.40, 0.05 },
                        { -3.00,  2.40,  0.15 }, { -3.00,  2.40, -0.05 }, { -3.05,  2.40, 0.05 },
                        {  0.00, -5.60,  0.52 }, {  0.00, -5.60, -0.47 }, {  0.72, -5.60, 0.02 }, { -0.72, -5.60, 0.02 }
                    };
                    static constexpr double kJetTo[10][3] = {
                        { 0, 0,  1 }, { 0, 0, -1 }, {  1, 0, 0 },
                        { 0, 0,  1 }, { 0, 0, -1 }, { -1, 0, 0 },
                        { 0, 0,  1 }, { 0, 0, -1 }, {  1, 0, 0 }, { -1, 0, 0 }
                    };
                    const double supSuppress = 1.0 - FlightDynamics::Smooth(0.07, 0.21, double(sc.supportExhaust.w));
                    const Vec3d slide = { -mJets[0] * supSuppress, 0.0, mJets[1] * supSuppress };
                    const Vec3d torque = { -mJets[3], -mJets[2], -mJets[4] };
                    const double aheadSpd = std::abs(Dot(mShipVelocity, mShipForward));
                    const double rcsHover = 1.0 - FlightDynamics::Smooth(4.0, 18.0, aheadSpd);
                    if (rcsHover > 0.02 && (Length(slide) > 0.04 || Length(torque) > 0.04)) {
                        const Vec3d cCentre = { 0.0, double(prof.centreY), double(prof.centreZ) };
                        for (int k = 0; k < 10; ++k) {
                            const Vec3d at = { kClassicJetAt[k][0], kClassicJetAt[k][1], kClassicJetAt[k][2] };
                            const Vec3d to = { kJetTo[k][0], kJetTo[k][1], kJetTo[k][2] };
                            const Vec3d push = to * -1.0;
                            const Vec3d lev = Cross(at - cCentre, push);
                            const double levL = Length(lev);
                            const double want = Dot(push, slide) + (levL > 1e-3 ? Dot(lev, torque) / levL : 0.0);
                            const double rcsP = FlightDynamics::Clamp(2.0 * want - 0.15, 0.0, 1.0) * rcsHover;
                            if (rcsP > 0.03) {
                                addJet(toWorldPos(at.x, at.y, at.z), toWorldDir(to.x, to.y, to.z),
                                       0.16, rcsP, 20.0, 0.0, 0.52);
                            }
                        }
                    }
                }

                // Aerodynamic wingtip wake vortices during fast low-altitude passes (peeling off real wingtips!).
                const double airDens = mFlightCues.density > 1e-4
                    ? mFlightCues.density
                    : FlightDynamics::DensityAtAltitude(SurfaceAltitude(shipPosAt));
                const double aeroP = FlightDynamics::Smooth(16.0, 58.0, shipSpeed) * std::min(airDens, 1.0);
                if (aeroP > 0.03 && shipClearance < 22.0) {
                    const double halfSpan = prof.model == ShipModel::Navette ? (2.32 + 1.49 * double(sc.airframe.x))
                                          : prof.model == ShipModel::Chasseur ? 3.05 : 2.60;
                    const double wingY = prof.model == ShipModel::Chasseur ? 1.63 : 1.57;
                    const double wingZ = prof.model == ShipModel::Navette ? -0.59 : 0.24;
                    addJet(toWorldPos( halfSpan, wingY, wingZ), sBack, 0.40, aeroP, 13.5 + 0.12 * std::min(shipSpeed, 90.0),  1.0, 0.90);
                    addJet(toWorldPos(-halfSpan, wingY, wingZ), sBack, 0.40, aeroP, 13.5 + 0.12 * std::min(shipSpeed, 90.0), -1.0, 0.90);
                }
                return count;
            };

            std::array<DownwashJet, DownwashSim::MaxJets> jets = {};
            if (autoStill && shipActive && mDownwashSim.NeedsPrewarm(shipFloor)) {
                // Automated static captures freeze dt = 0: replay 2.6 s of real world-space Lagrangian physics
                // along the ship's true trajectory ending at mShipPos once GPU ground readback settles!
                mDownwashSim.Reset();
                constexpr int kSteps = 78;
                constexpr double kStepDt = 1.0 / 30.0;
                for (int s = 0; s < kSteps; ++s) {
                    const double backT = double(kSteps - 1 - s) * kStepDt;
                    const Vec3d posAt = mShipPos - mShipVelocity * backT;
                    const uint32_t jc = collectJets(posAt, jets);
                    DownwashSim::StepInput in = {};
                    in.jets = jets.data();
                    in.jetCount = jc;
                    in.shipPos = posAt;
                    in.shipForward = mShipForward;
                    in.shipVelocity = mShipVelocity;
                    in.camPos = mCamPos;
                    in.localWind = localWind;
                    in.planetRadius = PlanetRadius;
                    in.groundElevation = shipFloor;
                    in.overWater = overWater;
                    in.overSnow = overSnow;
                    in.allowEmit = (jc > 0);
                    mDownwashSim.Step(kStepDt, in);
                }
                mDownwashSim.MarkPrewarmed(shipFloor);
            } else if (!autoStill) {
                const uint32_t jc = collectJets(mShipPos, jets);
                DownwashSim::StepInput in = {};
                in.jets = jets.data();
                in.jetCount = jc;
                in.shipPos = mShipPos;
                in.shipForward = mShipForward;
                in.shipVelocity = mShipVelocity;
                in.camPos = mCamPos;
                in.localWind = localWind;
                in.planetRadius = PlanetRadius;
                in.groundElevation = shipFloor;
                in.overWater = overWater;
                in.overSnow = overSnow;
                in.allowEmit = (jc > 0);
                mDownwashSim.Step(dt, in);
            }
            mDownwashUploaded = mDownwashSim.Upload(mDownwashGpu, mCamPos, faceX, faceY, faceZ);
        } else {
            mDownwashUploaded = 0;
        }
        mShipWashAudio = airless ? 0.0f : mDownwashSim.AudioIntensity();
    }
    UpdateLocalWeather(effectsDt, airless, clearance, localWind, faceX, faceY, faceZ);
    UpdateWorldSound(dt);
    UpdateShuttleTwin(dt, faceX, faceY, faceZ);
    UpdateCityFrame(faceX,faceY,faceZ,view*proj);
    const bool forestCityActive=mConstants->cityLandGrid.w>0.5f;
    if (mForestErosionMode!=mErosionMode || forestCityActive!=mForestCityActive) {
        mForestCache.Reset();
        mForestErosionMode=mErosionMode;
        mForestCityActive=forestCityActive;
    }
    mConstants->forest=mForestCache.Update(up,bodyRadius,
        earthDetailed && mPlanetFoliage.Enabled() && !mSettings.noPlants && clearance<1800.0);
    const auto& padBody=celestialBodies[MoonCityBody];
    UpdateMoonDomes(dt, faceX, faceY, faceZ, {padBody.toSun.x,padBody.toSun.y,padBody.toSun.z}, padBody.sunlight);
    {
        const double charDt = !mCine.empty() ? 1.0 / mCineFps : mSettings.Automated() ? 1.0 / 60.0 : dt;
        XMFLOAT3 sunFace;
        XMStoreFloat3(&sunFace, toLocal(mSunDir));
        const bool shuttleValid = localShip && mShip.HasTransportRig();
        const bool boardingReady = shuttleValid && mTransport.phase == TransportEquipment::Phase::Parked
            && mTransport.position[TransportEquipment::Hatch] >= 0.96 && MissionBoardingCalled()
            && !(mCabin.seat>=0 && (mSeated || mSeatBlend>0));
        mGameplay.Advance(Gameplay::SequenceId::ShuttleBoarding, charDt, boardingReady);
        mGameplay.Advance(Gameplay::SequenceId::ShuttleDisembark, charDt, boardingReady);
        const auto& boardState = mGameplay.State(Gameplay::SequenceId::ShuttleBoarding);
        const auto& leaveState = mGameplay.State(Gameplay::SequenceId::ShuttleDisembark);
        Characters::SequenceFrame seq = {};
        seq.phase = boardState.phase;
        seq.clock = boardState.clock;
        if (leaveState.phase == Gameplay::SequencePhase::Running) seq.leaveClock = leaveState.clock;
        if (shuttleValid) {
            // Present the waiting cast at the actual stand before the pilot sits.
            // Only the checklist can start its clock or reserve cabin seats.
            const bool waiting = seq.phase == Gameplay::SequencePhase::Dormant && ProgrammeQueue();
            if (waiting) seq.phase = Gameplay::SequencePhase::Armed;
            seq.shuttleValid = true;
            seq.cockpitCamera = (mView == View::Cockpit);
            // A recalled shuttle has no NPC pilot to spawn from a boarding sequence.
            seq.playerPilot = waiting || V9RecallActive() || ((TransportInView() || CabinFlight() || mTransfer.active ||
                (mView==View::Walk && mMission.Active())) && V9PilotAvailable());
            seq.pos = mShipPos;
            seq.left = Cross(mShipForward, mShipUp);
            seq.back = mShipForward * -1.0;
            seq.up = mShipUp;
        }
        auto player=PlayerFrame();
        if(mView==View::Chase && shuttleValid && !V9RecallActive() && V9PilotAvailable()){
            // Orbiting the external camera must not twist the pilot. Use the
            // occupied seat, animated controls and full exterior head rig.
            player=PilotFrame();
            player.exteriorCamera=true;
            player.helmetWorn=mHelmetWorn;
            player.eva=airless;
            player.look=mShipForward;
            player.pilot.grasp=1.;
            player.pilot.posture=V9Station::ResolvePosture(0.,0.,mHeadSway,mHeadTilt,0.);
        }
        mCharacters.Update(charDt, mHistoryValid, mCamPos, faceX, faceY, faceZ, view * proj, sunFace,
                           mClientWidth, mClientHeight, mCity, seq, player);
        const auto prog = mCharacters.SequenceState(Gameplay::SequenceId::ShuttleBoarding);
        if (mGameplay.SyncProgress(Gameplay::SequenceId::ShuttleBoarding, prog.done, prog.total)) {
            if (TransportInView())
                TransportNotice(L"\u00c9quipage et passagers \u00e0 bord \u00b7 pr\u00eat au d\u00e9collage.");
            ++mUiRevision;
        }
        mConstants->charShadowInfo = mCharacters.ShadowInfo();
        XMStoreFloat4x4(&mConstants->charSunShadow, mCharacters.HasShadow()
            ? XMMatrixTranspose(mCharacters.Shadow()) : XMMatrixIdentity());
        // Synchronized same-frame weapon transform, ballistic slug launch, impact VFX, and dynamic flash lights.
        const Vec3d camFwdW = Normalize(mCamForward);
        const Vec3d camRightW = Normalize(Cross(viewUp, camFwdW));
        const Vec3d camUpW = Cross(camFwdW, camRightW);
        const EmPistol::Mat4f weaponFaceMat = mCharacters.PlayerWeaponActive()
            ? mCharacters.PlayerWeaponWorld()
            : EmPistol::EmPistolState::CameraPoseToFaceMatrix(mWeaponPose, camRightW, camUpW, camFwdW, faceX, faceY, faceZ);
        mWeaponState.BuildRenderState(mWeaponPose, weaponFaceMat, mHistoryValid, mCamPos, faceX, faceY, faceZ, mWeaponRender);
        if (mWeapon.Ready()) {
            mWeapon.Update(mWeaponRender, mHistoryValid, view * proj, mClientWidth, mClientHeight,
                           Characters::ShadowSize, mCharacters.HasWeaponBody() && mCharacters.PlayerWeaponActive());
        }
        const Vec3d shotCentre = airless ? mMoonCentre : Vec3d{};
        const double bodyGravity = airless ? Celestial::Moons[mActiveMoon].gravity : 9.81;
        mEmVfx.Update(charDt, localWind, bodyGravity, airless);
        if (mWeaponEvents.fired) {
            const auto fireCtx = MakeWeaponFireContext(mWeaponRender.muzzleWorldPos, camFwdW);
            const Vec3d launchDir = mEmBallistics.Fire(fireCtx);
            mEmVfx.OnShotFired(mWeaponRender.muzzleWorldPos, launchDir, shotCentre, airless);
            if (mAudioReady && (!mSettings.Automated() || mFlightAudio)) {
                const double muzzleAt[3] = { mWeaponRender.muzzleWorldPos.x, mWeaponRender.muzzleWorldPos.y, mWeaponRender.muzzleWorldPos.z };
                mAudio.FireWeapon(muzzleAt, mCityShelter.x, mCityShelter.y);
            }
        }
        std::vector<EmImpactEvent> impacts;
        if (!mPendingWeaponImpacts.empty()) impacts.swap(mPendingWeaponImpacts);
        mEmBallistics.Update(charDt, impacts);
        for (const auto& ev : impacts) {
            mEmVfx.OnImpact(ev, shotCentre);
            if (mAudioReady && (!mSettings.Automated() || mFlightAudio)) {
                const double hitAt[3] = { ev.posWorld.x, ev.posWorld.y, ev.posWorld.z };
                mAudio.WeaponImpact(hitAt, ev.material, ev.ricochet);
            }
        }
        const float emSunElev = float(Dot(up, Normalize(mSunDir)));
        mEmVfx.FillDynamicLights(mCamPos, faceX, faceY, faceZ, emSunElev, airless,
                                 mConstants->emLightPos, mConstants->emLightColor);
        mEmBallistics.CollectTracers(mWeaponTracers);
        mEmVfx.PrepareUpload(mCamPos, faceX, faceY, faceZ, Normalize(mSunDir), emSunElev, airless, mWeaponTracers);
    }
    // 2-cascade planet-locked texel-snapped shadow map for local foliage & boulders (Komorebi dappled sunlight).
    const double sunElevCam = Dot(up, Normalize(mSunDir));
    // On airless ground only nearby stones cast, into the first cascade.
    const UINT shadowCascades = airless ? 1u : 2u;
    const bool foliageShadowActive = surfaceDetailed && !mWireframe && mDiagnosticView == 0.0f
        && clearance < (airless ? 44.0 : 140.0) && sunElevCam > 0.015;
    {
        constexpr double spans[2] = { 42.0, 220.0 };
        constexpr double fwdBias[2] = { 12.0, 32.0 };
        constexpr double depthHalf[2] = { 160.0, 280.0 };
        if (foliageShadowActive) {
            const Vec3d sunP = Normalize(mSunDir);
            const Vec3d refUp = std::fabs(sunP.y) < 0.9 ? Vec3d{ 0.0, 1.0, 0.0 } : Vec3d{ 1.0, 0.0, 0.0 };
            const Vec3d lightRightP = Normalize(Cross(refUp, sunP));
            const Vec3d lightUpP = Cross(sunP, lightRightP);
            Vec3d horizFwdP = mCamForward - up * Dot(mCamForward, up);
            if (Length(horizFwdP) > 1e-4) horizFwdP = Normalize(horizFwdP); else horizFwdP = {};
            const XMVECTOR sFace = XMVector3Normalize(toLocal(sunP));
            const XMVECTOR upFace = XMVector3Normalize(toLocal(lightUpP));
            for (UINT c = 0; c < shadowCascades; ++c) {
                const double texel = spans[c] / double(FoliageShadowSize);
                const Vec3d rawCenterP = bodyCamera + horizFwdP * fwdBias[c];
                const double uSnap = std::floor(Dot(rawCenterP, lightRightP) / texel + 0.5) * texel;
                const double vSnap = std::floor(Dot(rawCenterP, lightUpP) / texel + 0.5) * texel;
                const double wOrig = Dot(rawCenterP, sunP);
                const Vec3d snappedP = lightRightP * uSnap + lightUpP * vSnap + sunP * wOrig;
                const XMVECTOR centerFace = toLocal(snappedP - bodyCamera);
                const XMVECTOR eye = XMVectorAdd(centerFace, XMVectorScale(sFace, float(depthHalf[c])));
                const XMMATRIX m = XMMatrixLookToLH(eye, XMVectorNegate(sFace), upFace)
                    * XMMatrixOrthographicLH(float(spans[c]), float(spans[c]), 0.5f, float(2.0 * depthHalf[c]));
                XMStoreFloat4x4(&mConstants->foliageSunShadow[c], XMMatrixTranspose(m));
            }
            mConstants->foliageShadowInfo = { 1.0f, 1.0f / float(FoliageShadowSize), 85.0f, 118.0f };
        } else {
            for (UINT c = 0; c < 2; ++c) XMStoreFloat4x4(&mConstants->foliageSunShadow[c], XMMatrixIdentity());
            mConstants->foliageShadowInfo = { 0.0f, 1.0f / float(FoliageShadowSize), 85.0f, 118.0f };
        }
        mConstants->foliageShadowBias = { float(spans[0] / FoliageShadowSize), float(spans[1] / FoliageShadowSize),
                                          float(2.0 * depthHalf[0]), float(2.0 * depthHalf[1]) };
    }
    const double windAngle = std::fmod(mWeatherTime * kWeatherWindSpeed / PlanetRadius, 2.0 * XM_PI);
    {
        XMStoreFloat4(&mConstants->foliageWind,toLocal(localWind));
        const double windClock = mSettings.Automated() ? mWeatherTime : mWindTime;
        mConstants->foliageWind.w=float(std::fmod(windClock,4096.0));
    }
    {
        const auto& bodies = celestialBodies;
        const auto& camera = celestialCamera;
        for (unsigned i=0;i<Celestial::BodyCount;++i) {
            const auto& body=bodies[i]; const auto offset=body.position-camera;
            XMStoreFloat4(&mConstants->celestialPosition[i],toLocal({offset.x,offset.y,offset.z}));
            mConstants->celestialPosition[i].w=float(body.radius);
            mConstants->celestialSurface[i]={float(body.albedo.x),float(body.albedo.y),float(body.albedo.z),float(body.kind)};
            XMStoreFloat4(&mConstants->celestialLight[i],toLocal({body.toSun.x,body.toSun.y,body.toSun.z}));
            mConstants->celestialLight[i].w=float(body.sunlight);
            const auto flux=Celestial::Illuminance(body,camera);
            // w: the body's illuminance on Exolune's ground below the camera, per unit albedo. The moons light Exolune
            // from there; at the camera, one flying beside a moon lit the whole night side seven hundredfold.
            const auto ground=Celestial::Illuminance(body,Celestial::Unit(camera)*Celestial::PlanetRadius);
            mConstants->celestialFlux[i]={float(flux.x),float(flux.y),float(flux.z),
                float(ground.y/std::max(body.albedo.y,1e-9))};
        }
    }
    mConstants->taa = { TemporalAA() && mHistoryValid ? 0.1f : 1.0f, mDiagnosticView,
                        (mSettings.noPlants || !mPlanetFoliage.Enabled() ? 1.0f : 0.0f) + (mFoliageFade ? 2.0f : 0.0f)
                            + (mPlanetFoliage.Enabled() ? 0.0f : 4.0f) + 8.0f * float(mFoliageFadeFrame++ & 63u)
                            + (mPlanetFoliage.Diverse() ? 512.0f : 0.0f) + (mPlanetFoliage.ArtDirected() ? 1024.0f : 0.0f)
                            + (mPlanetFoliage.GeneratedBank() ? 2048.0f : 0.0f) + (TemporalAA() ? 4096.0f : 0.0f)
                            + (mSettings.foliageWhiteNoise ? 8192.0f : 0.0f)
                            + float(ShoreFlags(mShoreReview))
                            + (mHabitatTrial != HabitatTrial::Crowns || mHabitatAfter ? float(BIOME_CROWN_FLAG) : 0.0f)
                            + (mHabitatTrial != HabitatTrial::BankFilter || mHabitatAfter ? float(SHORE_FILTER_FLAG) : 0.0f)
                            + (mHabitatTrial != HabitatTrial::BeachMaterial || mHabitatAfter ? float(BEACH_MATERIAL_FLAG) : 0.0f)
                            + (mBiomeReview == BiomeReview::Season ? float(BIOME_SEASON_FLAG) : 0.0f)
                            + (mGrassReview == GrassReview::Surface
                               ? float(MEADOW_SURFACE_FLAG | (UINT(mGrassPalette) << MEADOW_PALETTE_SHIFT)) : 0.0f),
                        2.0f * std::tan(fovY * 0.5f) / float(mClientHeight) };
    // The clouds' frame (Clouds.hlsli, b1). Their diagnostic views of the weather map and of their shadow take the single
    // pass, whatever MYPLANETENGINE_CLOUD_FULL.
    const bool cloudTemporal = mSettings.cloudTemporal && mDiagnosticView != CloudWeatherView && mDiagnosticView != CloudShadowView;
    // The view's own axes, rolled with the ship's: the clouds' rays must be the image's.
    const Vec3d planetForward = Normalize(mCamForward);
    const Vec3d planetRight = Normalize(Cross(viewUp, planetForward));
    const Vec3d planetViewUp = Cross(planetForward, planetRight);
    auto writeVector = [](double (&target)[4], const Vec3d& value, double w) {
        target[0] = value.x; target[1] = value.y; target[2] = value.z; target[3] = w;
    };
    writeVector(mCloudConstants->cameraKm, mCamPos * 0.001, 0.0);
    mCloudConstants->cameraKm[3] = mCloudsOn ? 1.0 : 0.0;
    writeVector(mCloudConstants->forward, planetForward, 0.0);
    writeVector(mCloudConstants->rightTan, planetRight, mConstants->camRight.w);
    writeVector(mCloudConstants->upTan, planetViewUp, mConstants->camUp.w);
    mCloudConstants->wind[0] = std::sin(windAngle);
    mCloudConstants->wind[1] = std::cos(windAngle);
    mCloudConstants->wind[2] = mCloudsReference ? 1.0 : 0.0;
    mCloudConstants->wind[3] = 0.0;
    writeVector(mCloudConstants->sun, Normalize(mSunDir), 0.0);
    if (cloudTemporal) {
        // The previous camera sees a current camera-relative offset r (km) at R r + (R c - c'): R turns a point
        // carried by the weather from this frame's wind to the previous one's (CloudWeatherBackDP), and is
        // the identity on the ground. In double, then as rows of the previous camera's axes.
        const Vec3d cam = mCamPos * 0.001;
        const Vec3d axes[3] = { planetRight, planetViewUp, planetForward };
        auto turn = [](const Vec3d& v, double from, double to) {
            const Vec3d q = { std::cos(from) * v.x + std::sin(from) * v.z, v.y, -std::sin(from) * v.x + std::cos(from) * v.z };
            return Vec3d{ std::cos(to) * q.x - std::sin(to) * q.z, q.y, std::sin(to) * q.x + std::cos(to) * q.z };
        };
        auto writeRows = [&](float (&rows)[3][4], double prevWind) {
            const Vec3d offset = turn(cam, windAngle, prevWind) - mCloudPrevCam;
            for (int i = 0; i < 3; ++i) {
                const Vec3d row = turn(mCloudPrevAxes[i], prevWind, windAngle); // the axis a, as R^T a
                rows[i][0] = (float)row.x; rows[i][1] = (float)row.y; rows[i][2] = (float)row.z;
                rows[i][3] = (float)Dot(mCloudPrevAxes[i], offset);
            }
            return offset;
        };
        const Vec3d weatherOffsetKm = writeRows(mCloudConstants->prevQ, mCloudPrevWind);
        writeRows(mCloudConstants->prevGround, windAngle);
        // The history holds while the view continues: no teleport, the same trace, the sun within a degree.
        const bool enabled = mCloudsOn;
        const bool valid = mHistoryValid && mCloudHistoryValid && mCloudPrevReference == mCloudsReference
            && mCloudPrevEnabled == enabled && Dot(Normalize(mSunDir), mCloudPrevSun) > std::cos(XM_PI / 180.0);
        // The pixel traced in each tile: the frame's bits reversed, dealt in turn to y and x, so that consecutive
        // frames spread over the tile (Bayer's order for 4x4) and every pixel comes in CloudTileX * CloudTileY frames.
        UINT tileX = 0, tileY = 0, bitsX = 0, bitsY = 0;
        const UINT tileFrames = CloudTileX * CloudTileY;
        for (UINT bit = tileFrames >> 1, b = 0; bit > 0; bit >>= 1, ++b)
            if ((b % 2 == 0 && (1u << bitsY) < CloudTileY) || (1u << bitsX) >= CloudTileX)
                tileY |= (mCloudFrame % tileFrames & bit ? 1u : 0u) << bitsY++;
            else
                tileX |= (mCloudFrame % tileFrames & bit ? 1u : 0u) << bitsX++;
        mCloudConstants->temporal[0] = (float)tileX;
        mCloudConstants->temporal[1] = (float)tileY;
        mCloudConstants->temporal[2] = valid ? 1.0f : 0.0f;
        // Keep the near-cloud quad pass. Above it, launch quads when motion in the weather frame could move
        // the nearest part of the shell by several pixels. The shader checks the actual history per ray.
        mCloudConstants->temporal[3] = 0.0f;
        if (enabled && valid) {
            const double altitudeKm = mConstants->camVertical.w;
            const double nearestCloudKm = std::max(altitudeKm - 13.0, 1.0); // conservative temporal shell
            const double threePixels = 6.0 * mCloudConstants->upTan[3] / mClientHeight;
            const double motionThresholdKm = threePixels * nearestCloudKm;
            const double motionKmSquared = Dot(weatherOffsetKm, weatherOffsetKm);
            if (altitudeKm <= 14.0) {
                mCloudConstants->temporal[3] = 1.0f;
            } else if (!mCloudsReference && motionKmSquared > motionThresholdKm * motionThresholdKm) {
                mCloudConstants->temporal[3] = 2.0f;
            }
            // Sharing pays when the quad pass is busy. Test the motion at the bottom of the low layer,
            // so nearby cirrus alone do not force sparsely traced quads to run the tile rays.
            const double sharedRayThresholdKm = threePixels * (altitudeKm - 2.0);
            mCloudConstants->wind[3] = !mCloudsReference && altitudeKm > 8.0
                && motionKmSquared > sharedRayThresholdKm * sharedRayThresholdKm ? 1.0 : 0.0;
        }
        ++mCloudFrame;
        mCloudPrevCam = cam;
        for (int i = 0; i < 3; ++i) mCloudPrevAxes[i] = axes[i];
        mCloudPrevWind = windAngle;
        mCloudPrevSun = Normalize(mSunDir);
        mCloudPrevReference = mCloudsReference;
        mCloudPrevEnabled = enabled;
        mCloudHistoryValid = true;
    }
    else
        mCloudHistoryValid = false; // the history waits for the temporal pass's own next frame
    mPrevViewProj = view * proj;
    mPrevCamPos = mCamPos;
    mPrevFaceX = faceX;
    mPrevFaceY = faceY;
    mPrevFaceZ = faceZ;
    mPrevShipPos = mShipPos;
    mPrevShipForward = mShipForward;
    mPrevShipUp = mShipUp;
    mConstants->faceX = { (float)faceX.x, (float)faceX.y, (float)faceX.z, (float)Dot(mMeshOffset, faceX) };
    mConstants->faceY = { (float)faceY.x, (float)faceY.y, (float)faceY.z, (float)Dot(mMeshOffset, faceY) };
    mConstants->faceZ = { (float)faceZ.x, (float)faceZ.y, (float)faceZ.z,
                          mMeshOuterSpan > 0.0 ? (float)(1.0 / mMeshOuterSpan) : 0.0f };
    mConstants->faceParams = { (float)halfWidth, (float)bodyRadius, (float)camHeight, (float)FaceCells };
    const double faceCell = 2.0 * halfWidth / FaceCells, fineRise = std::min(std::max(faceCell / FineMinCell - 1.0, 0.0), 1.0);
    const float fineWeight = surfaceDetailed?(float)(fineRise * fineRise * (3.0 - 2.0 * fineRise)):0.0f;
    mConstants->ringParams = { (float)ringCount, (float)RingGrowth, fineWeight, (float)FineSubdivision };
    // The screen relief, from orbit down to where the fine grid and the per-pixel detail carry the relief to the pixel.
    bool screenCovers = false;
    {
        const UINT across = (mClientWidth + ScreenReliefScale - 1) / ScreenReliefScale;
        const UINT down = std::min((mClientHeight + ScreenReliefScale - 1) / ScreenReliefScale, ScreenReliefMaxTexels / across);
        const double rise = std::min(std::max((camAltitude - ScreenReliefLow) / (ScreenReliefHigh - ScreenReliefLow), 0.0), 1.0);
        const float weight = surfaceDetailed?(float)(rise * rise * (3.0 - 2.0 * rise)):0.0f;
        mConstants->screenRelief = { (float)across, (float)down, weight, (float)ScreenReliefScale };
        // At full weight on every row, the pixel reads the fine grid only at the limb (FineTerrain.hlsl).
        screenCovers = weight >= 1.0f && down * ScreenReliefScale >= mClientHeight;
    }
    mConstants->erosionMode = { mErosionMode, screenCovers ? 1u : 0u, mErosionRiverMap ? 1u : 0u, unsigned(mActiveMoon+1) };
    XMStoreFloat4(&mConstants->lightDir, toLocal(mSunDir));
    XMStoreFloat4(&mConstants->camVertical, toLocal(Normalize(mCamPos)));
    mConstants->camVertical.w = (float)((Length(mCamPos)-PlanetRadius) / 1000.0);
    mConstants->lightDir.w = mWireframe ? 2.0f : mFaceted ? 1.0f : 0.0f; // shading mode, see Planet.hlsli
    mConstants->nadir[0] = faceZ.x;
    mConstants->nadir[1] = faceZ.y;
    mConstants->nadir[2] = faceZ.z;
    mConstants->nadir[3] = airless?double(mMoonSurface.seed):0.0;
#if TERRAIN_FOLD_REVIEW
    const FoldFrame previousFold=mLastFoldGrid;
    const bool sameGrade=mFoldGrade.north.w==mCityGrade.north.w && (mCityGrade.north.w<=.5f
        || std::memcmp(&mFoldGrade,&mCityGrade,sizeof(mCityGrade))==0);
    const bool keepFold=foldActive && mFoldAtlasValid && foldChart.axis==previousFold.chart.x
        && foldChart.sign==previousFold.chart.y && mFoldErosion==mErosionMode && sameGrade;
    bool fillFold=foldActive && !keepFold;
    mLastFoldGrid.chart={foldChart.axis,foldChart.sign,foldActive?1:0,keepFold?1:0};
    mLastFoldGrid.eye[0]=chartX; mLastFoldGrid.eye[1]=chartY; mLastFoldGrid.eye[2]=foldClearanceFade; mLastFoldGrid.eye[3]=0.0;
    for (unsigned level=0;level<TERRAIN_FOLD_GRID_LEVELS;++level) {
        const int x=TerrainFoldGrid::Origin(chartX,level), y=TerrainFoldGrid::Origin(chartY,level);
        const XMINT4& old=previousFold.origin[level];
        mLastFoldGrid.origin[level]={x,y,old.x,old.y};
        fillFold|=foldActive && (x!=old.x || y!=old.y);
    }
    *mFoldGrid=mLastFoldGrid;
    if (!sameGrade) mFoldGrade=mCityGrade;
    mFoldErosion=mErosionMode; mFoldAtlasValid=foldActive;
#endif
    // The sea's time: the clock's, or a 60 fps frame's when frames are captured, so that captures repeat.
    const bool oceanReset=mWaveReset;
    UpdateOceanPlane(!mCine.empty() ? 1.0 / mCineFps : mSettings.Automated() ? 1.0 / 60.0 : dt, faceX, faceY, faceZ);
    // The terrain's inputs against the previous frame's (docs/optimisation.md, round 4). The same mesh: each vertex
    // computed then keeps its terrain, only those newly needed are computed, as when the camera turns on the spot. The
    // same view and sun too: nothing of the terrain's compute changes, and it is not run.
    const TerrainInputs terrainInputs = { mConstants->faceX, mConstants->faceY, mConstants->faceZ, mConstants->faceParams,
        { mConstants->nadir[0], mConstants->nadir[1], mConstants->nadir[2], mConstants->nadir[3] }, mConstants->ringParams,
        mConstants->camPlane, mConstants->lightDir, mConstants->camRight, mConstants->camUp, mConstants->camForward,
        { 0.0f, 0.0f, 0.0f, mConstants->waveAxisX.w } };
    if (!mTerrainKept) {
        mConsecutiveMeshRebuilds = 0;
        mMeshAnchorValid = false;
    }
    const bool prevTerrainPairs = mTerrainPairs;
    bool sameMesh = mTerrainKept && std::memcmp(&terrainInputs, &mTerrainInputs, offsetof(TerrainInputs, lightDir)) == 0;
    bool sameTerrain = sameMesh && std::memcmp(&terrainInputs, &mTerrainInputs, sizeof(TerrainInputs)) == 0;
#if TERRAIN_FOLD_REVIEW
    if (fillFold || previousFold.chart.z!=mLastFoldGrid.chart.z
        || (foldActive && (previousFold.eye[0]!=chartX || previousFold.eye[1]!=chartY || previousFold.eye[2]!=foldClearanceFade))) sameMesh=sameTerrain=false;
#endif
    mTerrainInputs = terrainInputs;
    mTerrainKept = true;
    const bool anchorCompatible = reuseMeshFrame
        && std::fabs(mConstants->ringParams.z - mMeshAnchorFineWeight) <= 1e-6f
        && std::fabs(mConstants->waveAxisX.w - mMeshAnchorWave) <= 0.05f
        && ((mConstants->screenRelief.z >= 1.0f) == mMeshAnchorFullScreen)
        && mConstants->cityGrade.north.w == mMeshAnchorCityPads;
    const double curCamPlaneX = Dot(bodyCamera, faceX);
    const double curCamPlaneY = Dot(bodyCamera, faceY);
    const double curCamHeight = camHeight;
    const bool reuseShift = (sameMesh || anchorCompatible) && !prevTerrainPairs;
    const bool sameSun = reuseShift
        && std::memcmp(&mConstants->lightDir, &mPrevMeshSunDir, 3 * sizeof(float)) == 0;
    float shiftDelta[3] = { 0.0f, 0.0f, 0.0f };
    if (reuseShift) {
        shiftDelta[0] = (float)(curCamPlaneX - mPrevMeshCamPlaneX);
        shiftDelta[1] = (float)(curCamPlaneY - mPrevMeshCamPlaneY);
        shiftDelta[2] = (float)(curCamHeight - mPrevMeshCamHeight);
    }
    if (sameMesh || reuseShift || recoverExactMesh) mConsecutiveMeshRebuilds = 0;
    else if (!sameTerrain) ++mConsecutiveMeshRebuilds;
    // In a flight, the mesh slid this frame and the previous one: the lattice split in pairs of floats, the exact
    // samples aside (round 8), where cells are under EXACT_LATTICE_MAX_CELL, 4 m
    // (PlanetSettings.hlsli). Not after a jump or when anchored reuse keeps vertices exact in doubles.
    const bool latticePairs = !airless && !sameMesh && !reuseShift && mConsecutiveMeshRebuilds >= 2 && faceCell < 4.0;
    mTerrainSlid = !sameMesh && !reuseShift;
    if (prevTerrainPairs && sameMesh)
        sameMesh = sameTerrain = false;
    mTerrainPairs = latticePairs;
    mConstants->camPlane.z = sameMesh ? 1.0f : 0.0f;
    if (!sameTerrain) {
        mPrevMeshCamPlaneX = curCamPlaneX;
        mPrevMeshCamPlaneY = curCamPlaneY;
        mPrevMeshCamHeight = curCamHeight;
        mPrevMeshSunDir = { mConstants->lightDir.x, mConstants->lightDir.y, mConstants->lightDir.z };
        if (!reuseShift && surfaceDetailed && !mMeshFrozen && !trembleTest) {
            mMeshAnchorValid = true; // geometric candidate only, reuseShift still requires an exact predecessor
            mMeshAnchorTeleportGen = mTeleportGen;
            mMeshAnchorErosionMode = mErosionMode;
            mMeshAnchorFineWeight = mConstants->ringParams.z;
            mMeshAnchorWave = mConstants->waveAxisX.w;
            mMeshAnchorFullScreen = mConstants->screenRelief.z >= 1.0f;
            mMeshAnchorCityPads = mConstants->cityGrade.north.w;
        }
    }
    if (mMeshFrozen || !surfaceDetailed) mMeshAnchorValid = false;

    std::memcpy(mConstantSlots[slot], &mCpuConstants, sizeof(FrameConstants));
    if(mLocalContactsEnabled)
        std::memcpy(reinterpret_cast<uint8_t*>(mConstantSlots[slot])+ContactOffset,&mCharacters.Contacts(),sizeof(Characters::ContactFrame));
    std::memcpy(mCloudConstantSlots[slot], &mCpuCloudConstants, sizeof(CloudFrame));

    QueryPerformanceCounter(&cpuMarks[1]);
    mCommandAllocator->Reset();
    mCommandList->Reset(mCommandAllocator.Get(), nullptr);
    QueueFlightContact();
    // Both the candidate hull and the eye must be approved before the next
    // simulation tick. Only this readback needs to finish, not the later draw.
    // Keep the allocator alive until its ordinary per-slot fence retires.
    UINT64 contactFence = 0;
    if (mFlightPending) {
        Check(mCommandList->Close(), "Flight contact list close failed.");
        ID3D12CommandList* contacts[] = {mCommandList.Get()};
        mCommandQueue->ExecuteCommandLists(1, contacts);
        contactFence = ++mFenceValue;
        Check(mCommandQueue->Signal(mFence.Get(),contactFence), "Flight contact signal failed.");
        Check(mCommandList->Reset(mCommandAllocator.Get(),nullptr), "Frame command list reset failed.");
    }
    auto gpuStage = [&](const wchar_t* label) {
        if (mGpuBreadcrumbs) mCommandList->SetMarker(0, label, UINT((wcslen(label) + 1) * sizeof(wchar_t)));
    };
    if (mView==View::Walk && !CabinFlight()) QueueWalkGround();
    mWorldPending = false;
    QueueWorldSound();
    const bool worldQueued = mWorldPending;
    mWorldPending = false;
    const UINT qBase = slot * ScreenTimestampCount;
    auto endQuery = [&](UINT q) {
        mCommandList->EndQuery(mTimestampHeap.Get(), D3D12_QUERY_TYPE_TIMESTAMP, qBase + q);
    };
    auto subStamp = [&](UINT q) {
        if (mSettings.batch) endQuery(q);
    };
    mRanPlantPlacement = false;
    endQuery(0);

    const double oceanStep=!mCine.empty()?1.0/mCineFps:mSettings.Automated()?1.0/60.0:dt;
    endQuery(6);
    const double surfAltitude=Length(mCamPos)-PlanetRadius;
    // A shore within the window: near the sea level, over a shelf or a coast no higher than its cliffs.
    mSurf.Plan(mWaveOrigin[0],mWaveOrigin[1],oceanStep*mSeaTimeRate,
        earthDetailed && surfAltitude<600.0 && mOceanElevation>-60.0f && mOceanElevation<250.0f,oceanReset);
    mOcean->SetSurf(mSurf.Origin(),mSeaHeight,mSeaAngle);
    if(earthDetailed)mOcean->Update(mCommandList.Get(),mWaveOrigin[0],mWaveOrigin[1],mSeaTime,float(oceanStep*mSeaTimeRate),oceanReset,mOceanElevation);
    if(earthDetailed)mSurf.Record(mCommandList.Get(),mConstantBuffer->GetGPUVirtualAddress(),mOcean->ConstantsAddress(),
        GpuDescriptor(TectonicSrv),GpuDescriptor(OceanSrv));
    endQuery(7);

    // 1. Compute: elevations of the whole mesh, every frame its inputs change. Buffers are back to COMMON after each frame.
    if(surfaceDetailed) {
    gpuStage(L"Terrain mesh");
    const D3D12_RESOURCE_BARRIER toUav[4] = {
        CD3DX12_RESOURCE_BARRIER::Transition(mFaceVertexBuffer.Get(),
            D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
        CD3DX12_RESOURCE_BARRIER::Transition(mFaceShadowBuffer.Get(),
            D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
        CD3DX12_RESOURCE_BARRIER::Transition(mFaceSplinePos.Get(),
            D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
        CD3DX12_RESOURCE_BARRIER::Transition(mFacePlacement.Get(),
            D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_UNORDERED_ACCESS) };
    mCommandList->ResourceBarrier(4, toUav);
    ID3D12DescriptorHeap* terrainHeaps[] = { mSrvHeap.Get() }; // the ocean's pass set its own
    mCommandList->SetDescriptorHeaps(1, terrainHeaps);
    mCommandList->SetComputeRootSignature(mComputeRootSignature.Get());
    mCommandList->SetPipelineState(airless?mAirlessComputePSO.Get():latticePairs?mComputePairsPSO.Get():mComputePSO.Get());
    mCommandList->SetComputeRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
    mCommandList->SetComputeRootUnorderedAccessView(1, mFaceVertexBuffer->GetGPUVirtualAddress());
    mCommandList->SetComputeRootDescriptorTable(2, GpuDescriptor(TectonicSrv));
    mCommandList->SetComputeRootUnorderedAccessView(3, mFaceHeightBuffer->GetGPUVirtualAddress());
    mCommandList->SetComputeRootUnorderedAccessView(4, mFaceShadowBuffer->GetGPUVirtualAddress());
    mCommandList->SetComputeRootUnorderedAccessView(5, mFaceSplinePos->GetGPUVirtualAddress());
    struct { float dx, dy, dz; UINT flags; } meshShift = {
        shiftDelta[0], shiftDelta[1], shiftDelta[2],
        (reuseShift ? 1u : 0u) | (sameSun ? 2u : 0u)
    };
    mCommandList->SetComputeRoot32BitConstants(6, 4, &meshShift, 0);
    mCommandList->SetComputeRootUnorderedAccessView(7, mFaceCacheState->GetGPUVirtualAddress());
    mCommandList->SetComputeRootUnorderedAccessView(8, mFacePlacement->GetGPUVirtualAddress());
    // By 8 x 8 tiles of vertices (TerrainCompute.hlsl): the face's grid, then its rings by 8; 4 n vertices a ring.
    static_assert(FaceCells % 2 == 0, "the rings' tiles take 8 of their 4 n vertices");
    const UINT meshGroups = ((FaceCells + 8) / 8) * ((FaceCells + 8) / 8) + ((ringCount + 7) / 8) * (FaceCells / 2);
    if (!sameTerrain) mCommandList->Dispatch(meshGroups + 1, 1, 1);
    subStamp(68);
    if (latticePairs) {
        // The exact shader fills only the centre and nadir samples left by the pairs (1 group, 2 active threads).
        std::memcpy(mNadirConstants, &mCpuConstants, sizeof(FrameConstants));
        mNadirConstants->camPlane.z = 2.0f;
        const D3D12_RESOURCE_BARRIER pairsWritten[6] = {
            CD3DX12_RESOURCE_BARRIER::UAV(mFaceVertexBuffer.Get()),
            CD3DX12_RESOURCE_BARRIER::UAV(mFaceHeightBuffer.Get()),
            CD3DX12_RESOURCE_BARRIER::UAV(mFaceShadowBuffer.Get()),
            CD3DX12_RESOURCE_BARRIER::UAV(mFaceSplinePos.Get()),
            CD3DX12_RESOURCE_BARRIER::UAV(mFaceCacheState.Get()),
            CD3DX12_RESOURCE_BARRIER::UAV(mFacePlacement.Get()) };
        mCommandList->ResourceBarrier(6, pairsWritten);
        mCommandList->SetPipelineState(mComputePSO.Get());
        mCommandList->SetComputeRootConstantBufferView(0, mNadirConstantBuffer->GetGPUVirtualAddress());
        mCommandList->Dispatch(1, 1, 1);
        mCommandList->SetComputeRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
    }
    endQuery(35);
    // The march toward the sun, into the same vertices: the terrain's horizon, for its cast shadow, and the shadow height,
    // for the air (Shadows.hlsli).
    const D3D12_RESOURCE_BARRIER terrainWritten[6] = {
        CD3DX12_RESOURCE_BARRIER::UAV(mFaceVertexBuffer.Get()),
        CD3DX12_RESOURCE_BARRIER::UAV(mFaceHeightBuffer.Get()),
        CD3DX12_RESOURCE_BARRIER::UAV(mFaceShadowBuffer.Get()),
        CD3DX12_RESOURCE_BARRIER::UAV(mFaceSplinePos.Get()),
        CD3DX12_RESOURCE_BARRIER::UAV(mFaceCacheState.Get()),
        CD3DX12_RESOURCE_BARRIER::UAV(mFacePlacement.Get()) };
    mCommandList->ResourceBarrier(6, terrainWritten);
#if TERRAIN_FOLD_REVIEW
    if (foldActive && !sameTerrain && faceCell>0) {
        mCommandList->SetComputeRootSignature(mTerrainProbeRoot.Get());
        mCommandList->SetComputeRootConstantBufferView(0,mConstantBuffer->GetGPUVirtualAddress());
        mCommandList->SetComputeRootDescriptorTable(2,GpuDescriptor(TectonicSrv));
        mCommandList->SetComputeRootConstantBufferView(3,mFoldGridBuffer->GetGPUVirtualAddress());
        if(fillFold) {
            auto atlasWrite=CD3DX12_RESOURCE_BARRIER::Transition(mFoldAtlas.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
            mCommandList->ResourceBarrier(1,&atlasWrite);
            mCommandList->SetComputeRootUnorderedAccessView(1,mFoldAtlas->GetGPUVirtualAddress());
            mCommandList->SetPipelineState(mTerrainFoldSourcePSO.Get());
            mCommandList->Dispatch((TERRAIN_FOLD_GRID_CELLS+8)/8,TERRAIN_FOLD_GRID_CELLS+1,TERRAIN_FOLD_GRID_LEVELS);
            const auto atlasRead=CD3DX12_RESOURCE_BARRIER::Transition(mFoldAtlas.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
            mCommandList->ResourceBarrier(1,&atlasRead);
        }
        const double nearSpan=642.0+Length(mMeshOffset)+std::hypot(mConstants->camPlane.x,mConstants->camPlane.y);
        const int rings=std::min(int(ringCount),int(std::ceil(std::log(std::max(1.0,nearSpan/halfWidth))/std::log(RingGrowth)))+1);
        const UINT groups=(FaceVertexCount+UINT(rings)*RingVertexCount+63)/64;
        mCommandList->SetComputeRootUnorderedAccessView(1,mFaceVertexBuffer->GetGPUVirtualAddress());
        mCommandList->SetComputeRootShaderResourceView(4,mFoldAtlas->GetGPUVirtualAddress());
        mCommandList->SetPipelineState(mTerrainFoldPSO.Get());
        mCommandList->Dispatch(std::min(groups, TERRAIN_FOLD_GROUPS_PER_ROW),
            (groups + TERRAIN_FOLD_GROUPS_PER_ROW - 1) / TERRAIN_FOLD_GROUPS_PER_ROW, 1);
        mCommandList->ResourceBarrier(1, &terrainWritten[0]);
        mCommandList->SetComputeRootSignature(mComputeRootSignature.Get());
        mCommandList->SetComputeRootConstantBufferView(0,mConstantBuffer->GetGPUVirtualAddress());
        mCommandList->SetComputeRootUnorderedAccessView(1,mFaceVertexBuffer->GetGPUVirtualAddress());
        mCommandList->SetComputeRootDescriptorTable(2,GpuDescriptor(TectonicSrv));
        mCommandList->SetComputeRootUnorderedAccessView(3,mFaceHeightBuffer->GetGPUVirtualAddress());
        mCommandList->SetComputeRootUnorderedAccessView(4,mFaceShadowBuffer->GetGPUVirtualAddress());
        mCommandList->SetComputeRootUnorderedAccessView(5,mFaceSplinePos->GetGPUVirtualAddress());
        mCommandList->SetComputeRoot32BitConstants(6, 4, &meshShift, 0);
        mCommandList->SetComputeRootUnorderedAccessView(7, mFaceCacheState->GetGPUVirtualAddress());
        mCommandList->SetComputeRootUnorderedAccessView(8, mFacePlacement->GetGPUVirtualAddress());
    }
#endif
    subStamp(69);
    mCommandList->SetPipelineState(airless?mAirlessHorizonPSO.Get():mHorizonPSO.Get());
    if (!sameTerrain) mCommandList->Dispatch(meshGroups, 1, 1);
    const D3D12_RESOURCE_BARRIER toRead[4] = {
        CD3DX12_RESOURCE_BARRIER::Transition(mFaceVertexBuffer.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
            D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_COPY_SOURCE),
        CD3DX12_RESOURCE_BARRIER::Transition(mFaceShadowBuffer.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
            D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE),
        CD3DX12_RESOURCE_BARRIER::Transition(mFaceSplinePos.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
            D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE),
        CD3DX12_RESOURCE_BARRIER::Transition(mFacePlacement.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
            D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE) };
    mCommandList->ResourceBarrier(4, toRead);

    endQuery(36);
    // The fine grid (docs/spec-rendu-lointain.md, step 2): positions, then normals, away from the ground only.
    if (fineWeight > 0.0f)
    {
        auto fineToWrite = CD3DX12_RESOURCE_BARRIER::Transition(mFinePositions.Get(), D3D12_RESOURCE_STATE_COMMON,
            D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
        mCommandList->ResourceBarrier(1, &fineToWrite);
        mCommandList->SetPipelineState(airless?mAirlessFinePSO.Get():mFineTerrainPSO.Get());
        gpuStage(L"Terrain fine grid");
        mCommandList->SetComputeRootUnorderedAccessView(1, mFinePositions->GetGPUVirtualAddress());
        // By 8 x 8 tiles of samples (FineTerrain.hlsl).
        if (!sameTerrain) mCommandList->Dispatch((FaceCells * FineSubdivision + 8) / 8, (FaceCells * FineSubdivision + 8) / 8, 1);
        endQuery(37);
        auto fineToRead = CD3DX12_RESOURCE_BARRIER::Transition(mFinePositions.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
            D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        auto normalsToWrite = CD3DX12_RESOURCE_BARRIER::Transition(mFineNormals.Get(), D3D12_RESOURCE_STATE_COMMON,
            D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
        const D3D12_RESOURCE_BARRIER fineBarriers[] = { fineToRead, normalsToWrite };
        mCommandList->ResourceBarrier(2, fineBarriers);
        mCommandList->SetComputeRootSignature(mFineRootSignature.Get());
        mCommandList->SetPipelineState(mFineNormalsPSO.Get());
        mCommandList->SetComputeRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
        mCommandList->SetComputeRootShaderResourceView(1, mFinePositions->GetGPUVirtualAddress());
        mCommandList->SetComputeRootUnorderedAccessView(2, mFineNormals->GetGPUVirtualAddress());
        if (!sameTerrain) mCommandList->Dispatch((FineVertexCount + 63) / 64, 1, 1);
        auto normalsToRead = CD3DX12_RESOURCE_BARRIER::Transition(mFineNormals.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
            D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        mCommandList->ResourceBarrier(1, &normalsToRead);
    }
    else endQuery(37);
    endQuery(38);
    // Ground, river geometry and finish retain the same two physical ray queries in smaller kernels.
    gpuStage(L"Screen relief");
    endQuery(22);
    {
        const UINT across = (UINT)mConstants->screenRelief.x, down = (UINT)mConstants->screenRelief.y;
        const bool on = mConstants->screenRelief.z > 0.0f;
        const ScreenInputs screenInputs = { mConstants->faceX, mConstants->faceY, mConstants->faceZ,
            { mConstants->nadir[0], mConstants->nadir[1], mConstants->nadir[2], mConstants->nadir[3] },
            { mConstants->camPlane.x, mConstants->camPlane.y, mConstants->faceParams.y, mConstants->faceParams.z },
            mConstants->camRight, mConstants->camUp, mConstants->camForward,
            { mConstants->taa.w, 0.0f, 0.0f, 0.0f }, mConstants->screenRelief, mConstants->erosionMode };
        const bool sameScreen = mScreenKept && std::memcmp(&screenInputs, &mScreenInputs, sizeof(ScreenInputs)) == 0;
        mScreenUpdated = on && !sameScreen;
        mScreenInputs = screenInputs;
        mScreenKept = on;
        auto toWrite = CD3DX12_RESOURCE_BARRIER::Transition(mScreenPositions.Get(), D3D12_RESOURCE_STATE_COMMON,
            D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
        mCommandList->ResourceBarrier(1, &toWrite);
        if (on && !sameScreen) {
            if(airless) {
                mCommandList->SetComputeRootSignature(mScreenRootSignature.Get());
                mCommandList->SetComputeRootConstantBufferView(0,mConstantBuffer->GetGPUVirtualAddress());
                mCommandList->SetComputeRootUnorderedAccessView(1,mScreenPositions->GetGPUVirtualAddress());
                mCommandList->SetPipelineState(mAirlessScreenPSO.Get());
                mCommandList->Dispatch((across+7)/8,(down+7)/8,1);
                for(UINT stamp=23;stamp<35;++stamp)endQuery(stamp);
            } else {

            // Allocate only the current view's work, not a full 4K scratch buffer for every window.
            // Ensure any previous in-flight frame using the old scratch buffers has completed before replacing them.
            if (across * down > mScreenWorkTexels) {
                if (mSlots[1 - slot].pending) { WaitForSlot(1 - slot); RetireSlot(1 - slot); }
                mScreenWorkTexels = across * down;
                mScreenWork = CreateBuffer(md3dDevice.Get(), ScreenWorkBytes * mScreenWorkTexels, D3D12_HEAP_TYPE_DEFAULT,
                    D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
                auto scratch = [&](UINT64 bytes) {
                    return CreateBuffer(md3dDevice.Get(), bytes, D3D12_HEAP_TYPE_DEFAULT,
                        D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
                };
                mScreenRiverCounter = scratch(4); // the wide queries (ScreenRiverTexel.hlsl)
                mScreenRiverDispatch = scratch(12); // their dispatch's arguments
                mScreenRiverFallback = scratch(4ull * mScreenWorkTexels);
            }
            auto workToWrite = CD3DX12_RESOURCE_BARRIER::Transition(mScreenWork.Get(), D3D12_RESOURCE_STATE_COMMON,
                D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
            mCommandList->ResourceBarrier(1, &workToWrite);
            mCommandList->SetComputeRootSignature(mScreenRootSignature.Get());
            mCommandList->SetComputeRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
            mCommandList->SetComputeRootUnorderedAccessView(1, mScreenPositions->GetGPUVirtualAddress());
            mCommandList->SetComputeRootDescriptorTable(2, GpuDescriptor(TectonicSrv));
            mCommandList->SetComputeRootUnorderedAccessView(3, mScreenWork->GetGPUVirtualAddress());
            mCommandList->SetComputeRootUnorderedAccessView(5, mScreenRiverCounter->GetGPUVirtualAddress());
            mCommandList->SetComputeRootUnorderedAccessView(6, mScreenRiverDispatch->GetGPUVirtualAddress());
            mCommandList->SetComputeRootUnorderedAccessView(7, mScreenRiverFallback->GetGPUVirtualAddress());
            const auto workWritten = CD3DX12_RESOURCE_BARRIER::UAV(mScreenWork.Get());
            const auto screenWritten = CD3DX12_RESOURCE_BARRIER::UAV(mScreenPositions.Get());
            const auto allWritten = CD3DX12_RESOURCE_BARRIER::UAV(nullptr);
            // Every footprint reads the rivers' map, or no river is drawn: both rays in the ground pass, finished there,
            // without the river passes (ScreenRelief.hlsl). The nearest ground is the nadir's, the highest summit up;
            // a texel's river radius is twice its footprint (ScreenBandwidth), the map alone from sqrt 2 of its cells.
            const double mapCell = mErosionSize > 8 ? 2.0 * PlanetRadius / double(mErosionSize - 8) : 1e30;
            const bool direct = mErosionMode < 2 || (mErosionRiverMap
                && 2.0 * (camAltitude - 10e3) * double(mConstants->taa.w) * double(mConstants->screenRelief.w) >= 1.4143 * mapCell);
            if (direct) {
                mCommandList->SetComputeRoot32BitConstant(4, 2u, 0);
                mCommandList->SetPipelineState(mScreenReliefPSO.Get());
                gpuStage(L"Screen ground, direct");
                mCommandList->Dispatch((across + 7) / 8, (down + 7) / 8, 1);
                mCommandList->ResourceBarrier(1, &screenWritten);
                for (UINT stamp = 23; stamp != 35; ++stamp)
                    endQuery(stamp);
            }
            for (UINT pass = 0; pass != (direct ? 0u : 2u); ++pass) {
                // At full weight, one river query per texel: the first pass only places the ground for the parallax;
                // the second evaluates its rivers, at the raised point or at the kept sea-level one (ScreenRelief.hlsl).
                const bool rivers = pass != 0 || mConstants->screenRelief.z < 1.0f;
                // Without them, the first ray's ground is finished in its own pass (ScreenRelief.hlsl, bit 2).
                const bool finished = !rivers;
                mCommandList->SetComputeRoot32BitConstant(4, finished ? 4u : pass, 0);
                mCommandList->SetPipelineState(mScreenReliefPSO.Get());
                gpuStage(L"Screen ground");
                mCommandList->Dispatch((across + 7) / 8, (down + 7) / 8, 1);
                mCommandList->ResourceBarrier(1, &allWritten);
                endQuery(23 + 6 * pass);
                // One river query per texel in a kernel of its own; the wide ones, at the limb, a wave each.
                if (rivers) {
                    mCommandList->SetPipelineState(mScreenRiverTexelPSO.Get());
                    gpuStage(L"Screen rivers, per texel");
                    mCommandList->Dispatch((across + 7) / 8, (down + 7) / 8, 1);
                    mCommandList->ResourceBarrier(1, &allWritten);
                }
                endQuery(24 + 6 * pass);
                if (rivers) {
                    mCommandList->SetPipelineState(mScreenRiverArgsPSO.Get());
                    mCommandList->Dispatch(1, 1, 1);
                    auto argsToRead = CD3DX12_RESOURCE_BARRIER::Transition(mScreenRiverDispatch.Get(),
                        D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT);
                    mCommandList->ResourceBarrier(1, &argsToRead);
                }
                endQuery(25 + 6 * pass);
                if (rivers) {
                    mCommandList->SetPipelineState(mScreenRiversPSO.Get());
                    gpuStage(L"Screen river fallback");
                    mCommandList->ExecuteIndirect(mObjectDispatchSignature.Get(), 1, mScreenRiverDispatch.Get(), 0, nullptr, 0);
                    mCommandList->ResourceBarrier(1, &workWritten);
                    auto argsToWrite = CD3DX12_RESOURCE_BARRIER::Transition(mScreenRiverDispatch.Get(),
                        D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT, D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
                    mCommandList->ResourceBarrier(1, &argsToWrite);
                }
                endQuery(26 + 6 * pass);
                mCommandList->ResourceBarrier(1, &screenWritten);
                endQuery(27 + 6 * pass);
                // The next ground pass resets the counter.
                mCommandList->ResourceBarrier(1, &allWritten);
                endQuery(28 + 6 * pass);
            }
            auto workToCommon = CD3DX12_RESOURCE_BARRIER::Transition(mScreenWork.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
                D3D12_RESOURCE_STATE_COMMON);
            mCommandList->ResourceBarrier(1, &workToCommon);
            }
        }
        auto toRead = CD3DX12_RESOURCE_BARRIER::Transition(mScreenPositions.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
            D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
        mCommandList->ResourceBarrier(1, &toRead);
    }
    endQuery(1);
    if (surfaceDetailed) {
        mCommandList->CopyBufferRegion(mReadbackBuffer.Get(), 0, mFaceVertexBuffer.Get(), vertexCount * sizeof(FaceVertex),
            sizeof(FaceVertex));
    }

    // Objects near the camera (docs/spec-objets-proximite.md): placed afresh every frame on the planet's lattice, in the
    // windows of cells around the camera, on the planes of the planet axes that can be the vertical's largest there.
    PlacementConstants placement = {};
    const Vec3d foot = up * bodyRadius;
    for (int i = 0; i < 3; ++i) {
        placement.cam[i] = (&bodyCamera.x)[i];
        placement.foot[i] = (&foot.x)[i];
    }
    placement.pixelAngle = 2.0f * std::tan(fovY * 0.5f) / float(mClientHeight);
    placement.flags = (mSettings.objectPop ? 1u : 0u) | (mSettings.objectCensus && mSettings.batch ? 2u : 0u)
                    | (mGrassReview == GrassReview::Meadow || mGrassReview == GrassReview::Surface ? 4u : 0u)
                    | (readBoulders ? ROVER_ROCK_FLAG : 0u);
    const double plantReach = 0.5 * PlanetPlantWindow * 32.0; // the plants' windows' half width (m): tiles of 32 m
    const double reach = 2.0 * plantReach / bodyRadius;
    for (int axis = 0; axis < 3; ++axis) {
        const double a = std::fabs((&up.x)[axis]);
        const double others = std::max(std::fabs((&up.x)[(axis + 1) % 3]), std::fabs((&up.x)[(axis + 2) % 3]));
        if (a + reach < others - reach) continue;
        INT32* plane = placement.planes[placement.planeCount++];
        plane[0] = axis;
        plane[1] = (&up.x)[axis] >= 0.0 ? 1 : -1;
        plane[2] = INT32(std::floor((&foot.x)[(axis + 1) % 3] / ObjectFinestCell));
        plane[3] = INT32(std::floor((&foot.x)[(axis + 2) % 3] / ObjectFinestCell));
    }
    const UINT forestPages=mConstants->forest.clock[2];
    ObjectPlacementInputs objInputs = {};
    std::memcpy(objInputs.cam, placement.cam, sizeof(objInputs.cam));
    std::memcpy(objInputs.foot, placement.foot, sizeof(objInputs.foot));
    objInputs.pixelAngle = placement.pixelAngle;
    objInputs.flags = placement.flags;
    objInputs.planeCount = placement.planeCount;
    std::memcpy(objInputs.planes, placement.planes, sizeof(objInputs.planes));
    objInputs.detailOrigin = mConstants->detailOrigin;
    objInputs.planetSeason = mConstants->planetSeason;
    objInputs.foliageShadowInfo = mConstants->foliageShadowInfo;
    objInputs.cityLandGrid = mConstants->cityLandGrid;
    std::memcpy(objInputs.detailAnchor, &mConstants->detailAnchor, sizeof(objInputs.detailAnchor));
    std::memcpy(objInputs.erosionMode, &mConstants->erosionMode, sizeof(objInputs.erosionMode));
    objInputs.taaBits = UINT(mConstants->taa.z + 0.5f) & ~0x1F8u; // mask out 6-bit FoliageFadeFrame (bits 3..8)
    objInputs.plantEpoch = mPlanetPlantPlacement.Epoch();
    objInputs.activeMoon = UINT(mActiveMoon);
    objInputs.stateMask = (surfaceDetailed ? 1u : 0u) | (earthDetailed ? 2u : 0u) | (airless ? 4u : 0u)
                        | (mPlanetFoliage.Enabled() ? 8u : 0u) | (mSettings.noPlants ? 16u : 0u)
                        | (clearance < plantReach ? 32u : 0u);
    const auto sameSeason = [](const XMFLOAT4& a, const XMFLOAT4& b, float tol) {
        return ((a.z > 0.0f) == (b.z > 0.0f))
            && ((a.w > 0.0f) == (b.w > 0.0f))
            && std::fabs(a.x - b.x) <= tol
            && std::fabs(a.y - b.y) <= tol
            && std::fabs(a.w - b.w) <= tol;
    };
    const float seasonTol = mSettings.Automated() ? 0.0f : 1e-3f;
    ObjectPlacementInputs objCompare = objInputs;
    if (!mSettings.Automated() && mObjectPlacementKept && sameSeason(objInputs.planetSeason, mObjectInputs.planetSeason, seasonTol))
        objCompare.planetSeason = mObjectInputs.planetSeason;
    const bool samePlacementInputs = sameTerrain && mObjectPlacementKept && forestPages == 0
                          && !mObjectInstancesReadback && !(placement.flags & 2u) && !mGrassReviewRoute
                          && std::memcmp(&objCompare, &mObjectInputs, sizeof(objCompare)) == 0;
    const bool sameObjects = samePlacementInputs
                          && (!mObjectPlacementRanPlants || (mRetiredPlantSeq >= mPlantPlacementSeq && mObjectStats[37] == 0u));
    if (sameObjects) {
        mRanPlantPlacement = mObjectPlacementRanPlants;
        for (UINT q : {61u, 62u, 12u, 46u, 47u, 48u, 49u, 50u, 51u, 52u, 13u}) subStamp(q);
        ID3D12DescriptorHeap* computeHeaps[] = { mSrvHeap.Get() };
        mCommandList->SetDescriptorHeaps(1, computeHeaps);
        const CD3DX12_RESOURCE_BARRIER objectsToRead[2] = {
            CD3DX12_RESOURCE_BARRIER::Transition(mObjectCounters.Get(), D3D12_RESOURCE_STATE_COMMON,
                D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT | D3D12_RESOURCE_STATE_COPY_SOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE),
            CD3DX12_RESOURCE_BARRIER::Transition(mObjectInstances.Get(), D3D12_RESOURCE_STATE_COMMON,
                D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_COPY_SOURCE) };
        mCommandList->ResourceBarrier(2, objectsToRead);
    } else {
    mObjectInputs = objInputs;
    const bool runPlants = earthDetailed && mPlanetFoliage.Enabled() && clearance < plantReach && !mSettings.noPlants;
    if (runPlants) {
        // Invalidate persistent plant cache automatically on season, habitat/biome, body, city, or erosion switches.
        const PlantCacheKey plantCacheKey = {
            mConstants->planetSeason.x, mConstants->planetSeason.y, mConstants->planetSeason.z, mConstants->planetSeason.w,
            mConstants->cityLandGrid.w,
            UINT(mConstants->detailAnchor.w) & (1u | 2u | 4u | 8u | 32u),
            objInputs.taaBits,
            UINT(mActiveMoon),
            { mConstants->erosionMode.x, mConstants->erosionMode.z, mConstants->erosionMode.w }
        };
        const bool samePlantKey = mPlantCacheKeyValid
            && ((plantCacheKey.seasonZ > 0.0f) == (mPlantCacheKey.seasonZ > 0.0f))
            && ((plantCacheKey.seasonW > 0.0f) == (mPlantCacheKey.seasonW > 0.0f))
            && std::fabs(plantCacheKey.seasonX - mPlantCacheKey.seasonX) <= seasonTol
            && std::fabs(plantCacheKey.seasonY - mPlantCacheKey.seasonY) <= seasonTol
            && std::fabs(plantCacheKey.seasonW - mPlantCacheKey.seasonW) <= seasonTol
            && plantCacheKey.cityEnabled == mPlantCacheKey.cityEnabled
            && plantCacheKey.surfaceFlags == mPlantCacheKey.surfaceFlags
            && plantCacheKey.taaBits == mPlantCacheKey.taaBits
            && plantCacheKey.activeMoon == mPlantCacheKey.activeMoon
            && std::memcmp(plantCacheKey.erosionMode, mPlantCacheKey.erosionMode, sizeof(plantCacheKey.erosionMode)) == 0;
        if (!samePlantKey) {
            mPlanetPlantPlacement.Reset();
            mPlantCacheKey = plantCacheKey;
            mPlantCacheKeyValid = true;
        }
    }
    ObjGroundKey objGroundKey = {};
    objGroundKey.plantEpoch = mPlanetPlantPlacement.Epoch();
    objGroundKey.activeMoon = UINT(mActiveMoon);
    objGroundKey.surfaceFlags = UINT(mConstants->detailAnchor.w);
    objGroundKey.taaBits = objInputs.taaBits;
    objGroundKey.flags = placement.flags;
    std::memcpy(objGroundKey.erosionMode, &mConstants->erosionMode, sizeof(objGroundKey.erosionMode));
    objGroundKey.planetSeason = mConstants->planetSeason;
    objGroundKey.cityLandGrid = mConstants->cityLandGrid;
    const bool useObjGround = !airless && surfaceDetailed && !(placement.flags & 2u);
    const bool sameObjKey = !mObjGroundReset
        && objGroundKey.plantEpoch == mObjGroundKey.plantEpoch
        && objGroundKey.activeMoon == mObjGroundKey.activeMoon
        && objGroundKey.surfaceFlags == mObjGroundKey.surfaceFlags
        && objGroundKey.taaBits == mObjGroundKey.taaBits
        && objGroundKey.flags == mObjGroundKey.flags
        && std::memcmp(objGroundKey.erosionMode, mObjGroundKey.erosionMode, sizeof(objGroundKey.erosionMode)) == 0
        && sameSeason(objGroundKey.planetSeason, mObjGroundKey.planetSeason, seasonTol)
        && std::memcmp(&objGroundKey.cityLandGrid, &mObjGroundKey.cityLandGrid, sizeof(objGroundKey.cityLandGrid)) == 0;
    const bool resetObjGround = !sameObjKey;
    if (useObjGround) {
        const UINT64 objGroundTable = UINT64(ObjGroundSlots) * 32;
        const UINT nB = resetObjGround ? 3u : 2u;
        const D3D12_RESOURCE_BARRIER toCopy[3] = {
            CD3DX12_RESOURCE_BARRIER::Transition(mObjGroundClaims.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_COPY_DEST),
            CD3DX12_RESOURCE_BARRIER::Transition(mObjGroundZero.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_COPY_SOURCE),
            CD3DX12_RESOURCE_BARRIER::Transition(mObjGround.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_COPY_DEST) };
        mCommandList->ResourceBarrier(nB, toCopy);
        mCommandList->CopyBufferRegion(mObjGroundClaims.Get(), 0, mObjGroundZero.Get(), 0, UINT64(ObjGroundSlots) * 4);
        if (resetObjGround) {
            for (UINT64 half = 0; half < 2; ++half)
                mCommandList->CopyBufferRegion(mObjGround.Get(), half * objGroundTable, mObjGroundZero.Get(), 0, objGroundTable);
            mObjGroundKey = objGroundKey;
            mObjGroundReset = false;
        }
        const D3D12_RESOURCE_BARRIER toUav[3] = {
            CD3DX12_RESOURCE_BARRIER::Transition(mObjGroundClaims.Get(), D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
            CD3DX12_RESOURCE_BARRIER::Transition(mObjGroundZero.Get(), D3D12_RESOURCE_STATE_COPY_SOURCE, D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
            CD3DX12_RESOURCE_BARRIER::Transition(mObjGround.Get(), D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_UNORDERED_ACCESS) };
        mCommandList->ResourceBarrier(nB, toUav);
    }
    const CD3DX12_RESOURCE_BARRIER countersToReset[2] = {
        CD3DX12_RESOURCE_BARRIER::Transition(mObjectCounters.Get(), D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_COPY_DEST),
        CD3DX12_RESOURCE_BARRIER::Transition(mObjectDispatch.Get(), D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_COPY_DEST) };
    mCommandList->ResourceBarrier(2, countersToReset);
    // The following dispatch reset starts with zero. Reuse that word as
    // the rock count when driving, leaving normal object traffic unchanged.
    static_assert(ObjectCounters == ROVER_ROCK_COUNT, "Rover count must follow object counters");
    mCommandList->CopyBufferRegion(mObjectCounters.Get(), 0, mObjectCountersReset.Get(), 0,
        (ObjectCounters + UINT(readBoulders)) * sizeof(UINT));
    mCommandList->CopyBufferRegion(mObjectDispatch.Get(), 0, mObjectCountersReset.Get(), ObjectCounters * sizeof(UINT), 4 * sizeof(UINT));
    const CD3DX12_RESOURCE_BARRIER objectsToWrite[4] = {
        CD3DX12_RESOURCE_BARRIER::Transition(mObjectCounters.Get(), D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
        CD3DX12_RESOURCE_BARRIER::Transition(mObjectDispatch.Get(), D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
        CD3DX12_RESOURCE_BARRIER::Transition(mObjectCandidates.Get(), D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
        CD3DX12_RESOURCE_BARRIER::Transition(mObjectInstances.Get(), D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_UNORDERED_ACCESS) };
    mCommandList->ResourceBarrier(4, objectsToWrite);
    ID3D12DescriptorHeap* computeHeaps[] = { mSrvHeap.Get() };
    mCommandList->SetDescriptorHeaps(1, computeHeaps);
    mCommandList->SetComputeRootSignature(mObjectRootSignature.Get());
    mCommandList->SetPipelineState(airless?mAirlessObjectCandidatesPSO.Get():mObjectCandidatesPSO.Get());
    mCommandList->SetComputeRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
    mCommandList->SetComputeRootShaderResourceView(1, mFaceVertexBuffer->GetGPUVirtualAddress());
    mCommandList->SetComputeRootUnorderedAccessView(2, mObjectInstances->GetGPUVirtualAddress());
    // u4 is owned by plant scratch during the later, separate plant dispatch.
    mCommandList->SetComputeRootUnorderedAccessView(11, mObjectInstances->GetGPUVirtualAddress()
        + (mGrassReviewRoute ? sizeof(ObjectInstance) * ObjectCapacity : 0));
    mCommandList->SetComputeRootUnorderedAccessView(3, mObjectCounters->GetGPUVirtualAddress());
    mCommandList->SetComputeRootDescriptorTable(4, GpuDescriptor(MaterialSrv));
    mCommandList->SetComputeRoot32BitConstants(5, sizeof(PlacementConstants) / 4, &placement, 0);
    mCommandList->SetComputeRootUnorderedAccessView(6, mObjectCandidates->GetGPUVirtualAddress());
    mCommandList->SetComputeRootUnorderedAccessView(7, mObjectDispatch->GetGPUVirtualAddress());
    mCommandList->SetComputeRootShaderResourceView(8, mObjectCandidates->GetGPUVirtualAddress());
    mCommandList->SetComputeRootShaderResourceView(9, mObjectDispatch->GetGPUVirtualAddress());
    mCommandList->SetComputeRootDescriptorTable(10, GpuDescriptor(PlanetMapSrv));
    mCommandList->SetComputeRootDescriptorTable(18, GpuDescriptor(TectonicSrv));
    if (!airless) {
        const UINT64 objGroundTable = UINT64(ObjGroundSlots) * 32;
        mCommandList->SetComputeRootUnorderedAccessView(15, mObjGround->GetGPUVirtualAddress() + objGroundTable * mObjGroundParity);
        mCommandList->SetComputeRootUnorderedAccessView(16, mObjGround->GetGPUVirtualAddress() + objGroundTable * (mObjGroundParity ^ 1u));
        mCommandList->SetComputeRootUnorderedAccessView(17, mObjGroundClaims->GetGPUVirtualAddress());
    }
#if TERRAIN_FOLD_REVIEW
    mCommandList->SetComputeRootDescriptorTable(19, GpuDescriptor(FoldSrv + 2 * slot));
    mCommandList->SetComputeRootShaderResourceView(20, mFacePlacement->GetGPUVirtualAddress());
#else
    mCommandList->SetComputeRootShaderResourceView(19, mFacePlacement->GetGPUVirtualAddress());
#endif
    if (forestPages) {
        const auto write=CD3DX12_RESOURCE_BARRIER::Transition(mForestColumns.Get(),
            ForestColumnRead,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
        mCommandList->ResourceBarrier(1,&write);
        mCommandList->SetComputeRootUnorderedAccessView(6,mForestColumns->GetGPUVirtualAddress());
        mCommandList->SetPipelineState(mForestBuildPSO.Get());
        mCommandList->Dispatch(forestPages,1,1);
        const auto read=CD3DX12_RESOURCE_BARRIER::Transition(mForestColumns.Get(),
            D3D12_RESOURCE_STATE_UNORDERED_ACCESS,ForestColumnRead);
        mCommandList->ResourceBarrier(1,&read);
        mCommandList->SetComputeRootUnorderedAccessView(6,mObjectCandidates->GetGPUVirtualAddress());
        mCommandList->SetPipelineState(mObjectCandidatesPSO.Get());
    }
    subStamp(61);
    const double faceCell = 2.0 * halfWidth / double(FaceCells);
    const auto placeClass = [&](UINT firstSlice, UINT count, int firstOctave, UINT window, double maxCells) {
        UINT skip = 0;
        // MeshCell() bottoms out at faceCell. Even the largest candidate in a skipped octave fails the GPU test.
        if (!(placement.flags & 2u)) {
            while (skip < count && faceCell > 1.001 * maxCells * std::ldexp(2.0, firstOctave + int(skip))) ++skip;
        }
        if (skip == count) return;
        placement.sliceBase = firstSlice + skip;
        mCommandList->SetComputeRoot32BitConstants(5, sizeof(PlacementConstants) / 4, &placement, 0);
        mCommandList->Dispatch(window / 8, window / 8, (count - skip) * placement.planeCount);
    };
    if (surfaceDetailed) {
        placeClass(0, RockSlices, STONE_FIRST_OCTAVE, ObjectWindow / 2, ROCK_MAX_CELLS);
        if (!airless) {
            placeClass(RockSlices, TuftSlices, TUFT_FIRST_OCTAVE, ObjectWindow, TUFT_MAX_CELLS * TUFT_MAX_WIDTH_SCALE);
            if (!(placement.flags & 2u)) {
                placeClass(RockSlices + TuftSlices, DeadwoodSlices, WOOD_FIRST_OCTAVE, ObjectWindow / 2, ROCK_MAX_CELLS);
                placeClass(RockSlices + TuftSlices + DeadwoodSlices, OutcropSlices, OUTCROP_FIRST_OCTAVE, ObjectWindow / 2, OUTCROP_MAX_CELLS);
            }
        }
    }
    subStamp(62);
    const CD3DX12_RESOURCE_BARRIER candidatesToRead[4] = {
        CD3DX12_RESOURCE_BARRIER::Transition(mObjectDispatch.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
            D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE),
        CD3DX12_RESOURCE_BARRIER::Transition(mObjectCandidates.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
            D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE),
        CD3DX12_RESOURCE_BARRIER::UAV(mObjGround.Get()),
        CD3DX12_RESOURCE_BARRIER::UAV(mObjGroundClaims.Get()) };
    mCommandList->ResourceBarrier(useObjGround ? 4u : 2u, candidatesToRead);
    mCommandList->SetPipelineState(airless?mAirlessObjectPlacementPSO.Get():mObjectPlacementPSO.Get());
    mCommandList->ExecuteIndirect(mObjectDispatchSignature.Get(), 1, mObjectDispatch.Get(), 0, nullptr, 0);
    if (useObjGround) {
        const D3D12_RESOURCE_BARRIER afterObjGround[2] = {
            CD3DX12_RESOURCE_BARRIER::UAV(mObjGround.Get()),
            CD3DX12_RESOURCE_BARRIER::UAV(mObjGroundClaims.Get()) };
        mCommandList->ResourceBarrier(2, afterObjGround);
        mObjGroundParity ^= 1u;
    }
    subStamp(12);
    // The plants, in windows of their own (docs/recherche-vegetation.md): their slices after the stones' and the tufts'.
    // None can be in reach from higher than their windows' half width.
    if (runPlants) {
        // Skip plant octaves whose finest possible cell exceeds OBJECT_CELLS.y * 2 * d everywhere on the mesh.
        UINT skip = 0;
        while (skip < 7 && faceCell > 2.0 * ROCK_MAX_CELLS * std::ldexp(1.0, int(skip) - 1) * 1.001)
            ++skip;
        const UINT activeSlices = 7u - skip;
        if (activeSlices > 0) {
            placement.sliceBase = ObjectSlices + skip;
            mPlanetPlantPlacement.Run(mCommandList.Get(), mObjectRootSignature.Get(), mObjectDispatchSignature.Get(),
                mConstantBuffer->GetGPUVirtualAddress(), mFaceVertexBuffer.Get(), mFacePlacement.Get(), mObjectInstances.Get(), mObjectCounters.Get(),
                GpuDescriptor(MaterialSrv), GpuDescriptor(PlanetMapSrv), GpuDescriptor(TectonicSrv), &placement,
                sizeof(PlacementConstants) / 4, placement.planeCount, activeSlices
#if TERRAIN_FOLD_REVIEW
                , GpuDescriptor(FoldSrv + 2 * slot)
#else
                , {}
#endif
                , mSettings.batch ? mTimestampHeap.Get() : nullptr, qBase + 46);
            mRanPlantPlacement = true;
            if (!samePlacementInputs)
                mPlantPlacementSeq = ++mNextPlantSeq;
        }
    }
    if (!mRanPlantPlacement) for (UINT q = 46; q <= 52; ++q) subStamp(q);
    subStamp(13);
    const CD3DX12_RESOURCE_BARRIER objectsToRead[2] = {
        CD3DX12_RESOURCE_BARRIER::Transition(mObjectCounters.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
            D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT | D3D12_RESOURCE_STATE_COPY_SOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE),
        CD3DX12_RESOURCE_BARRIER::Transition(mObjectInstances.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
            D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_COPY_SOURCE) };
    mCommandList->ResourceBarrier(2, objectsToRead);
    mObjectPlacementRanPlants = mRanPlantPlacement;
    mObjectPlacementKept = (forestPages == 0 && !(placement.flags & 2u) && !mGrassReviewRoute
        && (!mRanPlantPlacement || mPlanetPlantPlacement.CacheFrame() > 2u));
    }
    if (earthDetailed) {
        const auto objects = mObjectInstances->GetGPUVirtualAddress(), shapes = mShapeVertices->GetGPUVirtualAddress();
        mSurf.Rocks(mCommandList.Get(), mConstantBuffer->GetGPUVirtualAddress(), mOcean->ConstantsAddress(), objects, shapes,
            objects + sizeof(ObjectInstance) * OutcropBase, shapes + mOutcropShapeOffset, mObjectCounters->GetGPUVirtualAddress());
        const CD3DX12_RESOURCE_BARRIER prepToWrite[3] = {
            CD3DX12_RESOURCE_BARRIER::Transition(mTuftPrepBuffer.Get(), D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
            CD3DX12_RESOURCE_BARRIER::Transition(mTuftLodIds.Get(), D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
            CD3DX12_RESOURCE_BARRIER::Transition(mTuftLodArgs.Get(), D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_COPY_DEST) };
        mCommandList->ResourceBarrier(3, prepToWrite);
        mCommandList->CopyBufferRegion(mTuftLodArgs.Get(), 0, mTuftLodArgsReset.Get(), 0, 10 * sizeof(UINT));
        const auto lodArgsToWrite = CD3DX12_RESOURCE_BARRIER::Transition(
            mTuftLodArgs.Get(), D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
        mCommandList->ResourceBarrier(1, &lodArgsToWrite);
        mCommandList->SetComputeRootSignature(mTuftPrepRoot.Get());
        mCommandList->SetPipelineState(mTuftPrepPSO.Get());
        mCommandList->SetComputeRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
        mCommandList->SetComputeRootShaderResourceView(1, mObjectInstances->GetGPUVirtualAddress() + sizeof(ObjectInstance) * ObjectClassCapacity);
        mCommandList->SetComputeRootShaderResourceView(2, mFaceVertexBuffer->GetGPUVirtualAddress());
        mCommandList->SetComputeRootShaderResourceView(3, mObjectCounters->GetGPUVirtualAddress());
        mCommandList->SetComputeRootDescriptorTable(4, GpuDescriptor(LutSrv));
        mCommandList->SetComputeRootDescriptorTable(5, GpuDescriptor(PlanetMapSrv));
        mCommandList->SetComputeRootUnorderedAccessView(6, mTuftPrepBuffer->GetGPUVirtualAddress());
        mCommandList->SetComputeRootUnorderedAccessView(7, mTuftLodIds->GetGPUVirtualAddress());
        mCommandList->SetComputeRootUnorderedAccessView(8, mTuftLodArgs->GetGPUVirtualAddress());
        mCommandList->ExecuteIndirect(mObjectDispatchSignature.Get(), 1, mObjectCounters.Get(), TUFT_PREP_DISPATCH * sizeof(UINT), nullptr, 0);
        const CD3DX12_RESOURCE_BARRIER prepToRead[4] = {
            CD3DX12_RESOURCE_BARRIER::Transition(mTuftPrepBuffer.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
                D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE),
            CD3DX12_RESOURCE_BARRIER::Transition(mTuftLodIds.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
                D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE),
            CD3DX12_RESOURCE_BARRIER::Transition(mTuftLodArgs.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
                D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT),
            CD3DX12_RESOURCE_BARRIER::Transition(mObjectCounters.Get(),
                D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT | D3D12_RESOURCE_STATE_COPY_SOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,
                D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT | D3D12_RESOURCE_STATE_COPY_SOURCE) };
        mCommandList->ResourceBarrier(4, prepToRead);
    } else {
        const auto countersClean = CD3DX12_RESOURCE_BARRIER::Transition(mObjectCounters.Get(),
            D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT | D3D12_RESOURCE_STATE_COPY_SOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,
            D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT | D3D12_RESOURCE_STATE_COPY_SOURCE);
        mCommandList->ResourceBarrier(1, &countersClean);
    }
    mCommandList->CopyBufferRegion(mObjectReadback.Get(), 0, mObjectCounters.Get(), 0,
        (readBoulders ? ROVER_ROCK_END : ObjectCounters) * sizeof(UINT));
    if (mObjectInstancesReadback)
        mCommandList->CopyBufferRegion(mObjectInstancesReadback.Get(), 0, mObjectInstances.Get(), 0, sizeof(ObjectInstance) * ObjectCapacity);
    endQuery(8);
    if (earthDetailed && mRanPlantPlacement) mPlanetFoliage.Classify(mCommandList.Get(), mConstantBuffer->GetGPUVirtualAddress(),
        mObjectInstances.Get(), mObjectCounters.Get(), mForestColumns->GetGPUVirtualAddress(), GpuDescriptor(TectonicSrv + 2));
    endQuery(9);
    endQuery(3);

    } else {
        mTerrainKept=false;mObjectPlacementKept=false;mScreenUpdated=false;
        for(UINT query:{1u,3u,8u,9u,22u,35u,36u,37u,38u})endQuery(query);
        if(mSettings.batch)for(UINT query:{12u,13u,46u,47u,48u,49u,50u,51u,52u,61u,62u,68u,69u})endQuery(query);
    }

    // 2. Draw the face, in linear light, into the HDR image (render target since the end of the last frame).
    CD3DX12_CPU_DESCRIPTOR_HANDLE hdrRtv(mRtvHeap->GetCPUDescriptorHandleForHeapStart(), HdrRtv, mRtvDescriptorSize);
    D3D12_CPU_DESCRIPTOR_HANDLE dsvHandle = mDsvHeap->GetCPUDescriptorHandleForHeapStart();
    const CD3DX12_CPU_DESCRIPTOR_HANDLE sunRtv(mRtvHeap->GetCPUDescriptorHandleForHeapStart(), SunRtv, mRtvDescriptorSize);
    const CD3DX12_CPU_DESCRIPTOR_HANDLE velocityRtv(mRtvHeap->GetCPUDescriptorHandleForHeapStart(), VelocityRtv, mRtvDescriptorSize);
    const D3D12_CPU_DESCRIPTOR_HANDLE sceneRtvs[2] = { hdrRtv, sunRtv };
    const D3D12_CPU_DESCRIPTOR_HANDLE charRtvs[3] = { hdrRtv, sunRtv, velocityRtv };
    ID3D12DescriptorHeap* shipHeaps[] = { mSrvHeap.Get() };
    mCommandList->SetDescriptorHeaps(1, shipHeaps);
    const Ship::Tables shipTables = { mConstantBuffer->GetGPUVirtualAddress(), mCloudConstantBuffer->GetGPUVirtualAddress(),
        mFaceVertexBuffer->GetGPUVirtualAddress(), GpuDescriptor(LutSrv), GpuDescriptor(PlanetMapSrv), GpuDescriptor(CompositeSrv),
        GpuDescriptor(CloudSrv) };
    mCharacters.Skin(mCommandList.Get());
    mCharacters.DrawShadows(mCommandList.Get(), [&](ID3D12GraphicsCommandList* cmd, DirectX::FXMMATRIX shadowViewProj) {
        if (mWeapon.Visible()) mWeapon.DrawShadow(cmd, shadowViewProj);
    });
    subStamp(71);
    if (shipDrawn) mShip.DrawShadows(mCommandList.Get(), shipTables);
    if (mTwinDrawn) mShip.DrawShadows(mCommandList.Get(), shipTables, true);
    subStamp(72);
    mCity.DrawShadows(mCommandList.Get(),mConstantBuffer->GetGPUVirtualAddress());
    mMoonCity.DrawShadows(mCommandList.Get(),mConstantBuffer->GetGPUVirtualAddress());
    subStamp(39);
    if (foliageShadowActive) {
        constexpr auto shadowRead = D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
        const auto toWrite = CD3DX12_RESOURCE_BARRIER::Transition(mFoliageShadowMap.Get(), shadowRead, D3D12_RESOURCE_STATE_DEPTH_WRITE);
        mCommandList->ResourceBarrier(1, &toWrite);
        const CD3DX12_VIEWPORT shadowVp(0.0f, 0.0f, float(FoliageShadowSize), float(FoliageShadowSize));
        const CD3DX12_RECT shadowSc(0, 0, LONG(FoliageShadowSize), LONG(FoliageShadowSize));
        const UINT dsvStep = md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_DSV);
        for (UINT cascade = 0; cascade < shadowCascades; ++cascade) {
            const CD3DX12_CPU_DESCRIPTOR_HANDLE cascadeDsv(mFoliageShadowDsvHeap->GetCPUDescriptorHandleForHeapStart(), cascade, dsvStep);
            mCommandList->ClearDepthStencilView(cascadeDsv, D3D12_CLEAR_FLAG_DEPTH, 1.0f, 0, 0, nullptr);
            mCommandList->OMSetRenderTargets(0, nullptr, FALSE, &cascadeDsv);
            mCommandList->RSSetViewports(1, &shadowVp);
            mCommandList->RSSetScissorRects(1, &shadowSc);
            if (earthDetailed && mPlanetFoliage.Enabled() && mRanPlantPlacement)
                mPlanetFoliage.DrawShadows(mCommandList.Get(), mConstantBuffer->GetGPUVirtualAddress(), cascade);
            if (cascade == 0) subStamp(70);
            // Geological 3D rock formations cast shadows into BOTH cascades (0..120 m); small rocks/deadwood cast in cascade 0 only.
            mCommandList->SetGraphicsRootSignature(mRootSignature.Get());
            mCommandList->SetGraphicsRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
            const UINT cascadeConsts[4] = { cascade, 0, 0, 0 };
            mCommandList->SetGraphicsRoot32BitConstants(16, 4, cascadeConsts, 0);
            mCommandList->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
            mCommandList->IASetIndexBuffer(&mShapeIndexView);
            if (earthDetailed) {
                mCommandList->SetPipelineState(mOutcropShadowPSO.Get());
                mCommandList->SetGraphicsRootShaderResourceView(1, mObjectInstances->GetGPUVirtualAddress() + sizeof(ObjectInstance) * OutcropBase);
                mCommandList->SetGraphicsRootShaderResourceView(6, mShapeVertices->GetGPUVirtualAddress() + mOutcropShapeOffset);
                mCommandList->ExecuteIndirect(mObjectCommandSignature.Get(), 1, mObjectCounters.Get(), OutcropArguments * sizeof(UINT), nullptr, 0);
            }
            if (cascade != 0) continue;
            mCommandList->SetPipelineState(mObjectShadowPSO.Get());
            mCommandList->SetGraphicsRootShaderResourceView(1, mObjectInstances->GetGPUVirtualAddress());
            mCommandList->SetGraphicsRootShaderResourceView(6, mShapeVertices->GetGPUVirtualAddress());
            mCommandList->ExecuteIndirect(mObjectCommandSignature.Get(), 1, mObjectCounters.Get(), 0, nullptr, 0);
            if (earthDetailed) {
                mCommandList->SetPipelineState(mDeadwoodShadowPSO.Get());
                mCommandList->SetGraphicsRootShaderResourceView(1, mObjectInstances->GetGPUVirtualAddress() + sizeof(ObjectInstance) * DeadwoodBase);
                mCommandList->SetGraphicsRootShaderResourceView(6, mShapeVertices->GetGPUVirtualAddress() + mDeadwoodShapeOffset);
                mCommandList->ExecuteIndirect(mObjectCommandSignature.Get(), 1, mObjectCounters.Get(), DeadwoodArguments * sizeof(UINT), nullptr, 0);
            }
            subStamp(40);
        }
        subStamp(41);
        const auto toRead = CD3DX12_RESOURCE_BARRIER::Transition(mFoliageShadowMap.Get(), D3D12_RESOURCE_STATE_DEPTH_WRITE, shadowRead);
        mCommandList->ResourceBarrier(1, &toRead);
    } else { subStamp(70); subStamp(40); subStamp(41); }
    mCommandList->OMSetRenderTargets(2, sceneRtvs, FALSE, &dsvHandle);
    mCommandList->ClearRenderTargetView(hdrRtv, kClearColor, 0, nullptr);
    mCommandList->ClearRenderTargetView(sunRtv, kClearColor, 0, nullptr);
    mCommandList->ClearRenderTargetView(velocityRtv, kVelocityClear, 0, nullptr);
    mCommandList->ClearDepthStencilView(dsvHandle, D3D12_CLEAR_FLAG_DEPTH, 0.0f, 0, 0, nullptr);

    CD3DX12_VIEWPORT viewport(0.0f, 0.0f, float(mClientWidth), float(mClientHeight));
    CD3DX12_RECT scissor(0, 0, LONG(mClientWidth), LONG(mClientHeight));
    mCommandList->RSSetViewports(1, &viewport);
    mCommandList->RSSetScissorRects(1, &scissor);
    // The terrain receives the shadows of the bank on its own body (citySunShadow, D3DAppCity.cpp).
    const City& shadowCity=mActiveMoon==int(MoonCityBody)&&mMoonCity.Ready()?mMoonCity:mCity;

    ID3D12DescriptorHeap* heaps[] = { mSrvHeap.Get() };
    const auto bindTerrain = [&](ID3D12PipelineState* pso, bool patches=false, bool bindIndex=true) {
#if TERRAIN_FOLD_REVIEW
        mCommandList->SetGraphicsRootSignature(patches?mFoldGraphicsRoot.Get():mRootSignature.Get());
        if(patches) {
            mCommandList->SetGraphicsRootShaderResourceView(19,mFoldAtlas->GetGPUVirtualAddress());
            mCommandList->SetGraphicsRootConstantBufferView(20,mFoldGridBuffer->GetGPUVirtualAddress());
        }
#else
        mCommandList->SetGraphicsRootSignature(mRootSignature.Get());
#endif
        mCommandList->SetPipelineState(pso);
        mCommandList->SetGraphicsRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
        mCommandList->SetGraphicsRootShaderResourceView(1, mFaceVertexBuffer->GetGPUVirtualAddress());
        mCommandList->SetDescriptorHeaps(1, heaps);
        mCommandList->SetGraphicsRootDescriptorTable(2, GpuDescriptor(LutSrv));
        mCommandList->SetGraphicsRootShaderResourceView(3, mFaceVertexBuffer->GetGPUVirtualAddress());
        mCommandList->SetGraphicsRootDescriptorTable(4, GpuDescriptor(MaterialSrv));
        mCommandList->SetGraphicsRootShaderResourceView(5, mFineNormals->GetGPUVirtualAddress());
        mCommandList->SetGraphicsRootShaderResourceView(12, mScreenPositions->GetGPUVirtualAddress());
        mCommandList->SetGraphicsRootDescriptorTable(7, GpuDescriptor(airless?AirlessMaterialSrv+unsigned(mActiveMoon):PlanetMapSrv));
        mCommandList->SetGraphicsRootConstantBufferView(8,mOcean->ConstantsAddress());
        mCommandList->SetGraphicsRootDescriptorTable(9,GpuDescriptor(OceanSrv));
        mCommandList->SetGraphicsRootDescriptorTable(10, mShip.SunPairSrv());
        mCommandList->SetGraphicsRootDescriptorTable(11, GpuDescriptor(TectonicSrv));
        mCommandList->SetGraphicsRootDescriptorTable(13,shadowCity.Ready()?shadowCity.ShadowSrv():mShip.SunMapSrv());
        if(airless && !patches){
            const bool localBank=mActiveMoon==int(MoonCityBody) && mMoonCity.Visible();
            mCommandList->SetGraphicsRootDescriptorTable(19,localBank?mMoonCity.NearShadowSrv():mShip.SunMapSrv());
            mCommandList->SetGraphicsRootConstantBufferView(20,localBank?mMoonCity.FrameAddress():mConstantBuffer->GetGPUVirtualAddress());
        }
        mCommandList->SetGraphicsRootDescriptorTable(14,mCharacters.ShadowSrv());
        mCommandList->SetGraphicsRootDescriptorTable(15,GpuDescriptor(FoliageShadowSrv));
        mCommandList->SetGraphicsRootShaderResourceView(17, mFaceSplinePos->GetGPUVirtualAddress());
        mCommandList->SetGraphicsRootDescriptorTable(18, GpuDescriptor(SlopeLutSrv));
        mCommandList->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
        if(bindIndex) mCommandList->IASetIndexBuffer(&mIndexBufferView);
    };
    const UINT faceIndices = 6 * FaceCells * FaceCells;
    UINT corniceStart = 0, corniceEnd = 0;
#if TERRAIN_CORNICE_RADIAL || TERRAIN_FOLD_REVIEW
    if (earthDetailed && faceCell > 0.0 && faceCell < CORNICE_LAST_CELL) {
        const auto ringAtCell = [&](float metres) { return std::log(metres / faceCell) / std::log(RingGrowth); };
        // One extra ring on either side absorbs float rounding. Both boundaries
        // have factor one even when the selected integer range changes in flight.
        const int first = std::max(0, std::min(int(ringCount), int(std::floor(ringAtCell(CORNICE_FIRST_CELL))) - 1));
        const int last = std::max(0, std::min(int(ringCount), int(std::ceil(ringAtCell(CORNICE_LAST_CELL))) + 1));
        corniceStart = first > 0 ? faceIndices + 6 * RingVertexCount * first : 0;
        corniceEnd = faceIndices + 6 * RingVertexCount * last;
    }
#endif
#if TERRAIN_FOLD_REVIEW
    if(foldActive && faceCell>0) {
        const double reach=642.0+Length(mMeshOffset)+std::hypot(mConstants->camPlane.x,mConstants->camPlane.y);
        const UINT last=std::min(ringCount,UINT(std::ceil(std::log(std::max(1.0,reach/halfWidth))/std::log(RingGrowth)))+1);
        corniceStart=0; corniceEnd=std::max(corniceEnd,faceIndices+6*RingVertexCount*last);
    }
#endif
    const auto terrainPass = [&](ID3D12PipelineState* pso, bool patches) {
        bindTerrain(pso,patches,false);
        mCommandList->IASetPrimitiveTopology(patches ? D3D_PRIMITIVE_TOPOLOGY_3_CONTROL_POINT_PATCHLIST
                                                    : D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    };
    const auto drawRange = [&](UINT begin, UINT end, ID3D12PipelineState* pso, ID3D12PipelineState* cornice) {
        const UINT a = std::max(begin, corniceStart), b = std::min(end, corniceEnd);
        if (!cornice || a >= b) {
            if (begin < end) mCommandList->DrawIndexedInstanced(end - begin, 1, begin, 0, 0);
            return;
        }
        if (begin < a) mCommandList->DrawIndexedInstanced(a - begin, 1, begin, 0, 0);
        terrainPass(cornice, true);
        mCommandList->DrawIndexedInstanced(b - a, 1, a, 0, 0);
        terrainPass(pso, false);
        if (b < end) mCommandList->DrawIndexedInstanced(end - b, 1, b, 0, 0);
    };
    const auto drawTerrain = [&](ID3D12PipelineState* pso, ID3D12PipelineState* cornice = nullptr) {
        bindTerrain(pso);
        drawRange(0, indexCount, pso, cornice);
    };
    // The terrain's depth alone (docs/optimisation.md, round 2): its colour waits for the plants, below. The wireframe, at once.
    const bool terrainDepthFirst = surfaceDetailed && !mWireframe;
    const bool terrainTemporalRecord = terrainDepthFirst && earthDetailed && mDiagnosticView == 0.0f && !mTerrainFullMode;
    const bool nearDetail = clearance < NearDetailClearance;
    const bool useRingChunks = terrainDepthFirst && earthDetailed && mDiagnosticView == 0.0f
                            && mConstants->screenRelief.z < 1.0f && ringCount > 0;
    const UINT ttRead = mTerrainHistoryIndex, ttWrite = 1 - ttRead;
    if (terrainDepthFirst) {
        mCommandList->OMSetRenderTargets(0, nullptr, FALSE, &dsvHandle);
        drawTerrain(airless?mAirlessDepthPSO.Get():mTerrainDepthPSO.Get(), airless ? nullptr : mCorniceDepthPSO.Get());
        if (terrainTemporalRecord) {
            const CD3DX12_RESOURCE_BARRIER copyDepthPre[2] = {
                CD3DX12_RESOURCE_BARRIER::Transition(mDepthStencilBuffer.Get(), D3D12_RESOURCE_STATE_DEPTH_WRITE, D3D12_RESOURCE_STATE_COPY_SOURCE),
                CD3DX12_RESOURCE_BARRIER::Transition(mTerrainDepthCopy[ttWrite].Get(), D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_COPY_DEST) };
            mCommandList->ResourceBarrier(2, copyDepthPre);
            mCommandList->CopyResource(mTerrainDepthCopy[ttWrite].Get(), mDepthStencilBuffer.Get());
            const CD3DX12_RESOURCE_BARRIER copyDepthPost[2] = {
                CD3DX12_RESOURCE_BARRIER::Transition(mDepthStencilBuffer.Get(), D3D12_RESOURCE_STATE_COPY_SOURCE, D3D12_RESOURCE_STATE_DEPTH_WRITE),
                CD3DX12_RESOURCE_BARRIER::Transition(mTerrainDepthCopy[ttWrite].Get(), D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE) };
            mCommandList->ResourceBarrier(2, copyDepthPost);
        }
        mCommandList->OMSetRenderTargets(2, sceneRtvs, FALSE, &dsvHandle);
    } else if(surfaceDetailed)
        drawTerrain(airless?mAirlessWirePSO.Get():mWirePSO.Get(), airless ? nullptr : mCorniceWirePSO.Get());
    // Keep the temporal depth copy strictly terrain-only. The reprojector
    // uses equality with the final depth to identify uncovered ground.
    subStamp(42);
    const bool usePlantHiZ = mRanPlantPlacement && earthDetailed && mPlanetFoliage.Enabled() && mDiagnosticView == 0.0f;
    const bool cityHiZ = usePlantHiZ && terrainDepthFirst && mCity.Visible();
    if (shipDrawn) mShip.DrawOpaque(mCommandList.Get(), shipTables);
    if (mTwinDrawn) mShip.DrawOpaque(mCommandList.Get(), shipTables, true);
    subStamp(73);
    if (!cityHiZ)
        mCity.Draw(mCommandList.Get(),mConstantBuffer->GetGPUVirtualAddress(),GpuDescriptor(LutSrv),GpuDescriptor(PlanetMapSrv),mCharacters.ShadowSrv());
    mMoonCity.Draw(mCommandList.Get(),mConstantBuffer->GetGPUVirtualAddress(),GpuDescriptor(LutSrv),GpuDescriptor(PlanetMapSrv),mCharacters.ShadowSrv());
    subStamp(74);
    for (size_t i = 0; i < mDomes.size(); ++i) if (mDomes[i].drawn) mDome.DrawSteel(mCommandList.Get(), UINT(i));
    if (surfaceDetailed) bindTerrain(airless?mAirlessDepthPSO.Get():mTerrainDepthPSO.Get());
    // The objects, over the ground, but in the materials' diagnostic views.
    endQuery(4);
    mCommandList->IASetIndexBuffer(&mShapeIndexView);
    if (surfaceDetailed && (mDiagnosticView == 0.0f || mDiagnosticView == ObjectsView || mDiagnosticView >= HeightView)) {
        mCommandList->SetPipelineState(airless?mAirlessObjectPSO.Get():mObjectPSO.Get());
        mCommandList->SetGraphicsRootShaderResourceView(1, mObjectInstances->GetGPUVirtualAddress());
        mCommandList->SetGraphicsRootShaderResourceView(6, mShapeVertices->GetGPUVirtualAddress());
        mCommandList->ExecuteIndirect(mObjectCommandSignature.Get(), 1, mObjectCounters.Get(), 0, nullptr, 0);
        subStamp(63);
        if (!airless) {
            mCommandList->SetPipelineState(mTuftPSO.Get());
            mCommandList->SetGraphicsRootShaderResourceView(1, mObjectInstances->GetGPUVirtualAddress() + sizeof(ObjectInstance) * ObjectClassCapacity);
            mCommandList->SetGraphicsRootShaderResourceView(5, mTuftPrepBuffer->GetGPUVirtualAddress());
            mCommandList->SetGraphicsRootShaderResourceView(6, mShapeVertices->GetGPUVirtualAddress() + mTuftShapeOffset);
            mCommandList->SetGraphicsRootShaderResourceView(17, mTuftLodIds->GetGPUVirtualAddress());
            mCommandList->ExecuteIndirect(mObjectCommandSignature.Get(), 1, mTuftLodArgs.Get(), 0, nullptr, 0);
            mCommandList->SetGraphicsRootShaderResourceView(17, mTuftLodIds->GetGPUVirtualAddress() + UINT64(ObjectClassCapacity) * sizeof(UINT));
            mCommandList->ExecuteIndirect(mObjectCommandSignature.Get(), 1, mTuftLodArgs.Get(), 5 * sizeof(UINT), nullptr, 0);
            mCommandList->SetGraphicsRootShaderResourceView(17, mFaceSplinePos->GetGPUVirtualAddress());
            subStamp(64);
            mCommandList->SetPipelineState(mDeadwoodPSO.Get());
            mCommandList->SetGraphicsRootShaderResourceView(1, mObjectInstances->GetGPUVirtualAddress() + sizeof(ObjectInstance) * DeadwoodBase);
            mCommandList->SetGraphicsRootShaderResourceView(6, mShapeVertices->GetGPUVirtualAddress() + mDeadwoodShapeOffset);
            mCommandList->ExecuteIndirect(mObjectCommandSignature.Get(), 1, mObjectCounters.Get(), DeadwoodArguments * sizeof(UINT), nullptr, 0);
            subStamp(65);
            mCommandList->SetPipelineState(mOutcropPSO.Get());
            mCommandList->SetGraphicsRootShaderResourceView(1, mObjectInstances->GetGPUVirtualAddress() + sizeof(ObjectInstance) * OutcropBase);
            mCommandList->SetGraphicsRootShaderResourceView(5, mFineNormals->GetGPUVirtualAddress());
            mCommandList->SetGraphicsRootShaderResourceView(6, mShapeVertices->GetGPUVirtualAddress() + mOutcropShapeOffset);
            mCommandList->ExecuteIndirect(mObjectCommandSignature.Get(), 1, mObjectCounters.Get(), OutcropArguments * sizeof(UINT), nullptr, 0);
        } else { subStamp(64); subStamp(65); }
    } else { subStamp(63); subStamp(64); subStamp(65); }
    endQuery(5);
    endQuery(10);
    // The plants: the near ones' meshes, the depth pyramid they leave, then the far ones' impostors it does not hide
    // (docs/vegetation-hiz.md); in the diagnostic views, all of them.
    if (usePlantHiZ) {
        mPlanetFoliage.DrawOccluders(mCommandList.Get(), mConstantBuffer->GetGPUVirtualAddress(), GpuDescriptor(LutSrv), GpuDescriptor(PlanetMapSrv), GpuDescriptor(FoliageShadowSrv),
            mSettings.batch ? mTimestampHeap.Get() : nullptr, qBase + 53);
        mCommandList->OMSetRenderTargets(0, nullptr, FALSE, nullptr);
        subStamp(14);
        mFoliageHiZ.Build(mCommandList.Get(), mDepthStencilBuffer.Get());
        subStamp(15);
        subStamp(16);
        mPlanetFoliage.CullOccluded(mCommandList.Get(), mConstantBuffer->GetGPUVirtualAddress(), mFoliageHiZ.Srv(),
            mFoliageHiZ.Width(), mFoliageHiZ.Height(), mFoliageHiZ.MipCount(), mClientWidth, mClientHeight);
        subStamp(17);
        // Both colour attachments belong to the same visible surface, also after HiZ.
        mCommandList->OMSetRenderTargets(2, sceneRtvs, FALSE, &dsvHandle);
        mPlanetFoliage.DrawRemaining(mCommandList.Get(), mConstantBuffer->GetGPUVirtualAddress(), GpuDescriptor(LutSrv), GpuDescriptor(PlanetMapSrv), GpuDescriptor(FoliageShadowSrv));
    } else {
        if (mSettings.batch) for (UINT query : {14u, 15u, 16u, 17u, 53u})
            endQuery(query);
        if (earthDetailed && mRanPlantPlacement) mPlanetFoliage.Draw(mCommandList.Get(), mConstantBuffer->GetGPUVirtualAddress(), GpuDescriptor(LutSrv), GpuDescriptor(PlanetMapSrv), GpuDescriptor(FoliageShadowSrv));
    }
    endQuery(11);
    if (cityHiZ)
        mCity.DrawOccluded(mCommandList.Get(),mConstantBuffer->GetGPUVirtualAddress(),GpuDescriptor(LutSrv),
            GpuDescriptor(PlanetMapSrv),mCharacters.ShadowSrv(),mFoliageHiZ.Srv(),
            mFoliageHiZ.Width(),mFoliageHiZ.Height(),mFoliageHiZ.MipCount(),mClientWidth,mClientHeight);
    subStamp(80);
    // The terrain's colour, on the pixels its depth still holds: those neither the plants, the objects nor the terrain
    // itself hide.
    if (terrainDepthFirst) {
        const bool emLightsActive = (mConstants->emLightPos[0].w > 0.0f) || (mConstants->emLightPos[1].w > 0.0f);
        const bool terrainTemporalActive = terrainTemporalRecord && terrainTemporalAllowed && !emLightsActive;
        mRenderPaths.terrain+=terrainTemporalActive;
        mRenderPaths.shipMask+=terrainTemporalActive && (shipDrawn || mPrevTerrainHasShip);
        const UINT dsvStep = md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_DSV);
        const CD3DX12_CPU_DESCRIPTOR_HANDLE terrainShadeDsv(mDsvHeap->GetCPUDescriptorHandleForHeapStart(), 2, dsvStep);
        if (terrainTemporalRecord) {
            const CD3DX12_CPU_DESCRIPTOR_HANDLE metaWriteRtv(mRtvHeap->GetCPUDescriptorHandleForHeapStart(), TerrainMetaRtv + ttWrite, mRtvDescriptorSize);
            const auto metaToRt = CD3DX12_RESOURCE_BARRIER::Transition(mTerrainHistoryMeta[ttWrite].Get(),
                D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_RENDER_TARGET);
            mCommandList->ResourceBarrier(1, &metaToRt);
            // Uncovered pixels, including occluders and interrupted actor frames,
            // must never become neighbours of a filtered shadow in the next frame.
            constexpr float metaClear[4] = { -1.f, 0.f, 0.f, 0.f };
            mCommandList->ClearRenderTargetView(metaWriteRtv, metaClear, 0, nullptr);
            if (terrainTemporalActive) {
                const CD3DX12_RESOURCE_BARRIER prepDepth[2] = {
                    CD3DX12_RESOURCE_BARRIER::Transition(mDepthStencilBuffer.Get(), D3D12_RESOURCE_STATE_DEPTH_WRITE, D3D12_RESOURCE_STATE_COPY_SOURCE),
                    CD3DX12_RESOURCE_BARRIER::Transition(mTerrainShadeDepth.Get(), D3D12_RESOURCE_STATE_DEPTH_WRITE, D3D12_RESOURCE_STATE_COPY_DEST) };
                mCommandList->ResourceBarrier(2, prepDepth);
                mCommandList->CopyResource(mTerrainShadeDepth.Get(), mDepthStencilBuffer.Get());
                const CD3DX12_RESOURCE_BARRIER toReproject[2] = {
                    CD3DX12_RESOURCE_BARRIER::Transition(mDepthStencilBuffer.Get(), D3D12_RESOURCE_STATE_COPY_SOURCE, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE),
                    CD3DX12_RESOURCE_BARRIER::Transition(mTerrainShadeDepth.Get(), D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_DEPTH_WRITE) };
                mCommandList->ResourceBarrier(2, toReproject);
                const D3D12_CPU_DESCRIPTOR_HANDLE ttRtvs[3] = { hdrRtv, sunRtv, metaWriteRtv };
                mCommandList->OMSetRenderTargets(3, ttRtvs, FALSE, &terrainShadeDsv);
                mCommandList->RSSetViewports(1, &viewport);
                mCommandList->RSSetScissorRects(1, &scissor);
                mCommandList->SetDescriptorHeaps(1, heaps);
                mCommandList->SetGraphicsRootSignature(mTerrainTemporalRoot.Get());
                mCommandList->SetPipelineState(mTerrainTemporalPSO.Get());
                mCommandList->SetGraphicsRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
                // A parked transport can look around without invalidating its
                // entire sun volume. ShipShadow.hlsl reads the light transform,
                // the pose palette and the wing travel. The V9 has no baked pilot.
                const auto& hull=mShip.Frame();
                const bool fixedHull = mPrevTerrainHasShip && shipDrawn && mShip.HasTransportRig()
                    && Dot(move,move)==0.0 && hull.airframe.x==mTerrainShipWing
                    && !memcmp(&mConstants->shipSunShadow,&mPrevTerrainShipShadow,sizeof(mPrevTerrainShipShadow))
                    && !memcmp(hull.pose,mTerrainShipPose,sizeof(mTerrainShipPose));
                TerrainTemporalConstants ttConsts = {
                    terrainCamMove.x, terrainCamMove.y, terrainCamMove.z, mTerrainTemporalFrame,
                    2.0f, 0.12f, 0.18f, UINT(mPrevTerrainHasShip) | (UINT(mPrevTerrainHasActors) << 1)
                        | (UINT(fixedHull) << 2), {} };
                // Carry static ground into the previous face, never with the moving ship.
                if(mPrevTerrainHasShip)XMStoreFloat4x4(&ttConsts.previousShadow,
                    XMMatrixTranspose(XMLoadFloat4x4(&toPrevious)*XMMatrixTranspose(XMLoadFloat4x4(&mPrevTerrainShipShadow))));
                mCommandList->SetGraphicsRoot32BitConstants(1,kTerrainTemporalWords,&ttConsts,0);
                mCommandList->SetGraphicsRootDescriptorTable(2, GpuDescriptor(TerrainTemporalSrv + 7 * ttRead));
                // DrawShadows has already returned the map to PIXEL_SHADER_RESOURCE.
                mCommandList->SetGraphicsRootDescriptorTable(3, mCharacters.ShadowSrv());
                mCommandList->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
                mCommandList->DrawInstanced(3, 1, 0, 0);
                const auto depthBack = CD3DX12_RESOURCE_BARRIER::Transition(mDepthStencilBuffer.Get(),
                    D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_DEPTH_WRITE);
                mCommandList->ResourceBarrier(1, &depthBack);
            }
            const auto metaToRead = CD3DX12_RESOURCE_BARRIER::Transition(mTerrainHistoryMeta[ttWrite].Get(),
                D3D12_RESOURCE_STATE_RENDER_TARGET, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
            mCommandList->ResourceBarrier(1, &metaToRead);
        }
        const D3D12_CPU_DESCRIPTOR_HANDLE activeTerrainDsv = terrainTemporalActive ? D3D12_CPU_DESCRIPTOR_HANDLE(terrainShadeDsv) : dsvHandle;
        mCommandList->OMSetRenderTargets(2, sceneRtvs, FALSE, &activeTerrainDsv);
        mCommandList->RSSetViewports(1, &viewport);
        mCommandList->RSSetScissorRects(1, &scissor);
        if (airless) {
            subStamp(43); subStamp(44); subStamp(45);
            drawTerrain(mAirlessShadePSO.Get());
        } else if (mDiagnosticView != 0.0f) {
            subStamp(43); subStamp(44); subStamp(45);
            drawTerrain(EnsureDiagnosticTerrainPSO());
        } else {
            // Under the screen relief at full weight, no pixel refines its contour (PixelShaderScreen.hlsl). Elsewhere the face's
            // cells where none may refine take that shader too, the others and the rings the whole one (TerrainContourCells.hlsl).
            // Near the ground, both with the rock's near detail (PixelShaderNear.hlsl).
            ID3D12PipelineState* const shadePso = nearDetail ? mTerrainShadeNearPSO.Get() : mTerrainShadePSO.Get();
            ID3D12PipelineState* const screenPso = nearDetail ? mTerrainShadeScreenNearPSO.Get() : mTerrainShadeScreenPSO.Get();
            ID3D12PipelineState* const farPso = mTerrainShadeFarPSO.Get();
            ID3D12PipelineState* const midPso = mTerrainShadeMidPSO.Get();
            ID3D12PipelineState* const dryPso = mTerrainShadeDryPSO.Get();
            ID3D12PipelineState* const dryNearPso = mTerrainShadeDryNearPSO.Get();
            ID3D12PipelineState* const dryScreenPso = mTerrainShadeDryScreenPSO.Get();
            ID3D12PipelineState* const corniceShade = nearDetail ? mCorniceNearPSO.Get() : mCorniceShadePSO.Get();
            ID3D12PipelineState* const corniceScreen = nearDetail ? mCorniceScreenNearPSO.Get() : mCorniceScreenPSO.Get();
            if (mConstants->screenRelief.z >= 1.0f) {
                const bool allFar = clearance >= 10000.0 && clearance * mConstants->taa.w >= 44.0;
                const bool allMid = !allFar && clearance >= 2000.0 && clearance * mConstants->taa.w >= 8.5;
                subStamp(43); subStamp(44); subStamp(45);
                drawTerrain(allFar ? farPso : allMid ? midPso : screenPso, (allFar || allMid) ? nullptr : corniceScreen);
            } else {
                if (useRingChunks) {
                    const CD3DX12_RESOURCE_BARRIER toSort[4] = {
                        CD3DX12_RESOURCE_BARRIER::Transition(mContourCellArgs.Get(), D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_COPY_DEST),
                        CD3DX12_RESOURCE_BARRIER::Transition(mContourCellLists.Get(), D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
                        CD3DX12_RESOURCE_BARRIER::Transition(mRingChunkCounts.Get(), D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_COPY_DEST),
                        CD3DX12_RESOURCE_BARRIER::Transition(mRingChunkArgs.Get(), D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_UNORDERED_ACCESS) };
                    mCommandList->ResourceBarrier(4, toSort);
                    mCommandList->CopyBufferRegion(mContourCellArgs.Get(), 0, mContourCellArgsStart.Get(), 0,
                        5 * sizeof(D3D12_DRAW_INDEXED_ARGUMENTS));
                    mCommandList->CopyBufferRegion(mRingChunkCounts.Get(), 0, mRingChunkCountsZero.Get(), 0,
                        RingChunkBuckets * sizeof(UINT));
                    const CD3DX12_RESOURCE_BARRIER argsToWrite[2] = {
                        CD3DX12_RESOURCE_BARRIER::Transition(mContourCellArgs.Get(), D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_UNORDERED_ACCESS),
                        CD3DX12_RESOURCE_BARRIER::Transition(mRingChunkCounts.Get(), D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_UNORDERED_ACCESS) };
                    mCommandList->ResourceBarrier(2, argsToWrite);
                    mCommandList->SetComputeRootSignature(mContourCellsRootSignature.Get());
                    mCommandList->SetPipelineState(mContourCellsPSO.Get());
                    mCommandList->SetComputeRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
                    mCommandList->SetComputeRootShaderResourceView(1, mFaceVertexBuffer->GetGPUVirtualAddress());
                    mCommandList->SetComputeRootShaderResourceView(2, mFineNormals->GetGPUVirtualAddress());
                    mCommandList->SetComputeRootUnorderedAccessView(3, mContourCellLists->GetGPUVirtualAddress());
                    mCommandList->SetComputeRootUnorderedAccessView(4, mContourCellArgs->GetGPUVirtualAddress());
                    mCommandList->Dispatch((FaceCells + 7) / 8, (FaceCells + 7) / 8, 1);
                    mCommandList->SetComputeRootSignature(mRingChunksRoot.Get());
                    mCommandList->SetPipelineState(mRingChunksPSO.Get());
                    mCommandList->SetComputeRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
                    struct { UINT rings, cStart, cEnd; float nearDist; } rcConsts = {
                        ringCount, corniceStart, corniceEnd, nearDetail ? 0.28f / std::max(mConstants->taa.w, 1e-6f) : 0.0f };
                    mCommandList->SetComputeRoot32BitConstants(1, 4, &rcConsts, 0);
                    mCommandList->SetComputeRootShaderResourceView(2, mFaceVertexBuffer->GetGPUVirtualAddress());
                    mCommandList->SetComputeRootUnorderedAccessView(3, mRingChunkArgs->GetGPUVirtualAddress());
                    mCommandList->SetComputeRootUnorderedAccessView(4, mRingChunkCounts->GetGPUVirtualAddress());
                    mCommandList->Dispatch(ringCount, 1, 1);
                    const CD3DX12_RESOURCE_BARRIER toDraw[4] = {
                        CD3DX12_RESOURCE_BARRIER::Transition(mContourCellArgs.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT),
                        CD3DX12_RESOURCE_BARRIER::Transition(mContourCellLists.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_INDEX_BUFFER),
                        CD3DX12_RESOURCE_BARRIER::Transition(mRingChunkArgs.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT),
                        CD3DX12_RESOURCE_BARRIER::Transition(mRingChunkCounts.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT) };
                    mCommandList->ResourceBarrier(4, toDraw);
                } else {
                    const CD3DX12_RESOURCE_BARRIER toSort[2] = {
                        CD3DX12_RESOURCE_BARRIER::Transition(mContourCellArgs.Get(), D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_COPY_DEST),
                        CD3DX12_RESOURCE_BARRIER::Transition(mContourCellLists.Get(), D3D12_RESOURCE_STATE_COMMON,
                            D3D12_RESOURCE_STATE_UNORDERED_ACCESS) };
                    mCommandList->ResourceBarrier(2, toSort);
                    mCommandList->CopyBufferRegion(mContourCellArgs.Get(), 0, mContourCellArgsStart.Get(), 0,
                        5 * sizeof(D3D12_DRAW_INDEXED_ARGUMENTS));
                    const auto argsToWrite = CD3DX12_RESOURCE_BARRIER::Transition(mContourCellArgs.Get(), D3D12_RESOURCE_STATE_COPY_DEST,
                        D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
                    mCommandList->ResourceBarrier(1, &argsToWrite);
                    mCommandList->SetComputeRootSignature(mContourCellsRootSignature.Get());
                    mCommandList->SetPipelineState(mContourCellsPSO.Get());
                    mCommandList->SetComputeRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
                    mCommandList->SetComputeRootShaderResourceView(1, mFaceVertexBuffer->GetGPUVirtualAddress());
                    mCommandList->SetComputeRootShaderResourceView(2, mFineNormals->GetGPUVirtualAddress());
                    mCommandList->SetComputeRootUnorderedAccessView(3, mContourCellLists->GetGPUVirtualAddress());
                    mCommandList->SetComputeRootUnorderedAccessView(4, mContourCellArgs->GetGPUVirtualAddress());
                    mCommandList->Dispatch((FaceCells + 7) / 8, (FaceCells + 7) / 8, 1);
                    const CD3DX12_RESOURCE_BARRIER toDraw[2] = {
                        CD3DX12_RESOURCE_BARRIER::Transition(mContourCellArgs.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
                            D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT),
                        CD3DX12_RESOURCE_BARRIER::Transition(mContourCellLists.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
                            D3D12_RESOURCE_STATE_INDEX_BUFFER) };
                    mCommandList->ResourceBarrier(2, toDraw);
                }
                subStamp(43);
                // Rings stay in contiguous 64-quad chunks on mIndexBufferView: culled offscreen & routed to Screen/Far PSOs when dry.
                if (useRingChunks) {
                    const UINT64 bucketStride = UINT64(MaxRingChunks) * sizeof(D3D12_DRAW_INDEXED_ARGUMENTS);
                    bindTerrain(mTerrainShadeScreenPSO.Get());
                    auto drawBucket = [&](UINT bucket, ID3D12PipelineState* pso, bool patches = false) {
                        if (patches) {
                            terrainPass(pso, true);
                            mCommandList->ExecuteIndirect(mObjectCommandSignature.Get(), MaxRingChunks,
                                mRingChunkArgs.Get(), UINT64(bucket) * bucketStride, mRingChunkCounts.Get(), UINT64(bucket) * sizeof(UINT));
                            terrainPass(mTerrainShadeScreenPSO.Get(), false);
                        } else {
                            mCommandList->SetPipelineState(pso);
                            mCommandList->ExecuteIndirect(mObjectCommandSignature.Get(), MaxRingChunks,
                                mRingChunkArgs.Get(), UINT64(bucket) * bucketStride, mRingChunkCounts.Get(), UINT64(bucket) * sizeof(UINT));
                        }
                    };
                    if (nearDetail) {
                        drawBucket(0, mTerrainShadeNearPSO.Get());
                        drawBucket(2, mTerrainShadeScreenNearPSO.Get());
                        drawBucket(9, dryNearPso);
                    }
                    drawBucket(1, mTerrainShadePSO.Get());
                    drawBucket(3, mTerrainShadeScreenPSO.Get());
                    drawBucket(4, farPso);
                    drawBucket(7, dryPso);
                    drawBucket(8, midPso);
                    drawBucket(10, dryScreenPso);
                    if (corniceStart < corniceEnd && corniceEnd > faceIndices) {
                        drawBucket(5, corniceShade, true);
                        drawBucket(6, corniceScreen, true);
                    }
                } else {
                    bindTerrain(shadePso);
                    drawRange(faceIndices, indexCount, shadePso, corniceShade);
                }
                subStamp(44);
                mCommandList->IASetIndexBuffer(&mContourCellView);
                const bool facePatches = corniceStart == 0 && corniceEnd != 0;
                // List 0: contour face cells (shadePso)
                terrainPass(facePatches ? corniceShade : shadePso, facePatches);
                mCommandList->ExecuteIndirect(mObjectCommandSignature.Get(), 1, mContourCellArgs.Get(), 0, nullptr, 0);
                subStamp(45);
                // List 2: far face cells (farPso) + List 3: mid face cells (midPso) + List 1: near-mid wet/coastal (screenPso) + List 4: dry inland (dryNear/dryScreen)
                terrainPass(farPso, false);
                mCommandList->ExecuteIndirect(mObjectCommandSignature.Get(), 1, mContourCellArgs.Get(),
                    2 * sizeof(D3D12_DRAW_INDEXED_ARGUMENTS), nullptr, 0);
                terrainPass(midPso, false);
                mCommandList->ExecuteIndirect(mObjectCommandSignature.Get(), 1, mContourCellArgs.Get(),
                    3 * sizeof(D3D12_DRAW_INDEXED_ARGUMENTS), nullptr, 0);
                terrainPass(facePatches ? corniceScreen : screenPso, facePatches);
                mCommandList->ExecuteIndirect(mObjectCommandSignature.Get(), 1, mContourCellArgs.Get(),
                    sizeof(D3D12_DRAW_INDEXED_ARGUMENTS), nullptr, 0);
                terrainPass(facePatches ? corniceScreen : (nearDetail ? dryNearPso : dryScreenPso), facePatches);
                mCommandList->ExecuteIndirect(mObjectCommandSignature.Get(), 1, mContourCellArgs.Get(),
                    4 * sizeof(D3D12_DRAW_INDEXED_ARGUMENTS), nullptr, 0);
                mCommandList->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
                mCommandList->IASetIndexBuffer(&mIndexBufferView);
            }
        }
        if (terrainTemporalRecord) {
            const CD3DX12_RESOURCE_BARRIER histPre[6] = {
                CD3DX12_RESOURCE_BARRIER::Transition(mHdrTarget.Get(), D3D12_RESOURCE_STATE_RENDER_TARGET, D3D12_RESOURCE_STATE_COPY_SOURCE),
                CD3DX12_RESOURCE_BARRIER::Transition(mSunPart.Get(), D3D12_RESOURCE_STATE_RENDER_TARGET, D3D12_RESOURCE_STATE_COPY_SOURCE),
                CD3DX12_RESOURCE_BARRIER::Transition(mDepthStencilBuffer.Get(), D3D12_RESOURCE_STATE_DEPTH_WRITE, D3D12_RESOURCE_STATE_COPY_SOURCE),
                CD3DX12_RESOURCE_BARRIER::Transition(mTerrainHistoryHdr.Get(), D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_COPY_DEST),
                CD3DX12_RESOURCE_BARRIER::Transition(mTerrainHistorySun.Get(), D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_COPY_DEST),
                CD3DX12_RESOURCE_BARRIER::Transition(mPrevVisibleDepth.Get(), D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_COPY_DEST) };
            mCommandList->ResourceBarrier(6, histPre);
            mCommandList->CopyResource(mTerrainHistoryHdr.Get(), mHdrTarget.Get());
            mCommandList->CopyResource(mTerrainHistorySun.Get(), mSunPart.Get());
            mCommandList->CopyResource(mPrevVisibleDepth.Get(), mDepthStencilBuffer.Get());
            const CD3DX12_RESOURCE_BARRIER histPost[6] = {
                CD3DX12_RESOURCE_BARRIER::Transition(mHdrTarget.Get(), D3D12_RESOURCE_STATE_COPY_SOURCE, D3D12_RESOURCE_STATE_RENDER_TARGET),
                CD3DX12_RESOURCE_BARRIER::Transition(mSunPart.Get(), D3D12_RESOURCE_STATE_COPY_SOURCE, D3D12_RESOURCE_STATE_RENDER_TARGET),
                CD3DX12_RESOURCE_BARRIER::Transition(mDepthStencilBuffer.Get(), D3D12_RESOURCE_STATE_COPY_SOURCE, D3D12_RESOURCE_STATE_DEPTH_WRITE),
                CD3DX12_RESOURCE_BARRIER::Transition(mTerrainHistoryHdr.Get(), D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE),
                CD3DX12_RESOURCE_BARRIER::Transition(mTerrainHistorySun.Get(), D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE),
                CD3DX12_RESOURCE_BARRIER::Transition(mPrevVisibleDepth.Get(), D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE) };
            mCommandList->ResourceBarrier(6, histPost);
            mTerrainHistoryIndex = ttWrite;
            mTerrainHistoryValid = !emLightsActive; // Do not carry a flash into the next unlit frame.
            ++mTerrainTemporalFrame;
            mPrevTerrainSunDir = Normalize(mSunDir);
            mPrevTerrainHasShip=shipDrawn;
            if(shipDrawn){
                mPrevTerrainShipShadow=mConstants->shipSunShadow;
                mTerrainShipWing=mShip.Frame().airframe.x;
                memcpy(mTerrainShipPose,mShip.Frame().pose,sizeof(mTerrainShipPose));
            }
            mPrevTerrainHasActors = mCharacters.HasShadow();
        } else {
            mTerrainHistoryValid = false;
        }
    } else {
        subStamp(43); subStamp(44); subStamp(45);
        mTerrainHistoryValid = false;
    }
    endQuery(21);

    // Skinned characters & held weapon render after ship, city, terrain, objects and foliage fill the depth buffer so only
    // truly visible pixels write radiance, sunPart and screen-space TAA velocity.
    if ((mCharacters.Visible() || mWeapon.Visible()) && mDiagnosticView == 0.0f) {
        mCommandList->OMSetRenderTargets(3, charRtvs, FALSE, &dsvHandle);
        mCommandList->RSSetViewports(1, &viewport);
        mCommandList->RSSetScissorRects(1, &scissor);
        mCommandList->SetDescriptorHeaps(1, shipHeaps);
        const D3D12_GPU_DESCRIPTOR_HANDLE activeCityShadow = shadowCity.Ready() ? shadowCity.ShadowSrv() : mShip.SunMapSrv();
        if (mCharacters.Visible()) {
            mCharacters.Draw(mCommandList.Get(), mConstantBuffer->GetGPUVirtualAddress(),
                             GpuDescriptor(LutSrv), GpuDescriptor(PlanetMapSrv),
                             activeCityShadow, mShip.SunMapSrv());
        }
        if (mWeapon.Visible()) {
            mWeapon.Draw(mCommandList.Get(), mConstantBuffer->GetGPUVirtualAddress(),
                         mCharacters.OwnerFrameCbv(), GpuDescriptor(LutSrv), GpuDescriptor(PlanetMapSrv),
                         mCharacters.ShadowSrv(), activeCityShadow, mShip.SunMapSrv());
        }
    }
    subStamp(75);
    // Stateless GPU soaring birds: drawn into HDR + SunPart with depth so clouds & atmosphere integrate over them.
    if (earthDetailed && !mWireframe && mDiagnosticView == 0.0f && clearance < 500.0 && sunElevCam > 0.02) {
        mCommandList->OMSetRenderTargets(2, sceneRtvs, FALSE, &dsvHandle);
        mCommandList->RSSetViewports(1, &viewport);
        mCommandList->RSSetScissorRects(1, &scissor);
        mCommandList->SetDescriptorHeaps(1, shipHeaps);
        mCommandList->SetGraphicsRootSignature(mAmbientRoot.Get());
        mCommandList->SetPipelineState(mAmbientBirdsPSO.Get());
        mCommandList->SetGraphicsRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
        mCommandList->SetGraphicsRootShaderResourceView(1, mFaceVertexBuffer->GetGPUVirtualAddress());
        mCommandList->SetGraphicsRootDescriptorTable(2, GpuDescriptor(LutSrv));
        mCommandList->SetGraphicsRootDescriptorTable(3, GpuDescriptor(PlanetMapSrv));
        mCommandList->SetGraphicsRootDescriptorTable(4, GpuDescriptor(TectonicSrv + 2));
        mCommandList->SetGraphicsRootDescriptorTable(5, GpuDescriptor(FoliageShadowSrv));
        mCommandList->SetGraphicsRootShaderResourceView(8, mDownwashBuffer->GetGPUVirtualAddress());
        mCommandList->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
        mCommandList->DrawInstanced(6, 968, 0, 0);
    }

    // Finite bodies share depth with the world: a foreground moon can occult the planet, and its finite distance
    // reaches the cloud clipping and temporal reprojection paths. Solar alpha identifies local bright-disc adaptation.
    if(mDiagnosticView==0.0f) {
        mCommandList->OMSetRenderTargets(2,sceneRtvs,FALSE,&dsvHandle);
        mCommandList->RSSetViewports(1,&viewport); mCommandList->RSSetScissorRects(1,&scissor);
        mCommandList->SetGraphicsRootSignature(mCelestialRoot.Get());
        mCommandList->SetGraphicsRootConstantBufferView(0,mConstantBuffer->GetGPUVirtualAddress());
        mCommandList->SetGraphicsRootDescriptorTable(3,GpuDescriptor(AirlessMaterialSrv));
        mCommandList->SetGraphicsRootDescriptorTable(5,GpuDescriptor(PlanetMapSrv));
        mCommandList->SetGraphicsRootDescriptorTable(6,GpuDescriptor(TectonicSrv+2));
        mCommandList->SetPipelineState(mCelestialBodiesPSO.Get());
        mCommandList->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
        for(unsigned body=0;body<8;++body) {
            if((int(body)==mMoonMesh) || (body==7 && earthProxy==0))continue;
            const Vec3d centre=body==7?Vec3d{}:Vec3d{celestialBodies[body].position.x*1000,celestialBodies[body].position.y*1000,celestialBodies[body].position.z*1000};
            const double radius=body==7?PlanetRadius+(earthDetailed?kMaxElevation:0):celestialBodies[body].radius*1000;
            D3D12_RECT bounds;
            if(!CelestialRect(centre,radius,bounds))continue;
            if(body<Celestial::MoonCount)mCommandList->SetGraphicsRootDescriptorTable(3,GpuDescriptor(AirlessMaterialSrv+body));
            if(body==7 && earthDetailed)mCommandList->SetPipelineState(mEarthProxyBlendPSO.Get());
            mCommandList->RSSetScissorRects(1,&bounds);
            const unsigned selected[]={body,body==7 && earthDetailed?unsigned(kMaxElevation):0u};
            mCommandList->SetGraphicsRoot32BitConstants(4,2,selected,0);
            const float opacity=body==7?earthProxy:1.0f,blend[]={opacity,opacity,opacity,opacity};
            mCommandList->OMSetBlendFactor(blend);
            mCommandList->DrawInstanced(3,1,0,0);
        }
        mCommandList->RSSetScissorRects(1,&scissor);

    }

    // 3. The atmosphere over the scene, into the composite image.
    const D3D12_RESOURCE_STATES sceneRead = D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
    const CD3DX12_RESOURCE_BARRIER sceneToRead[2] = {
        CD3DX12_RESOURCE_BARRIER::Transition(mHdrTarget.Get(), D3D12_RESOURCE_STATE_RENDER_TARGET, sceneRead),
        CD3DX12_RESOURCE_BARRIER::Transition(mSunPart.Get(), D3D12_RESOURCE_STATE_RENDER_TARGET, sceneRead) };
    mCommandList->ResourceBarrier(2, sceneToRead);
    subStamp(66);
    ApplyLocalContacts();
    subStamp(67);
    ApplyWaterSsr(ringCount);
    endQuery(18);
    CD3DX12_CPU_DESCRIPTOR_HANDLE compositeRtv(mRtvHeap->GetCPUDescriptorHandleForHeapStart(), CompositeRtv, mRtvDescriptorSize);
    const CD3DX12_CPU_DESCRIPTOR_HANDLE skyTransportRtv(mRtvHeap->GetCPUDescriptorHandleForHeapStart(), SkyTransportRtv, mRtvDescriptorSize);
    const D3D12_CPU_DESCRIPTOR_HANDLE atmosphereTargets[2] = {compositeRtv, skyTransportRtv};
    mCommandList->OMSetRenderTargets(2, atmosphereTargets, FALSE, nullptr);
    mCommandList->SetGraphicsRootSignature(mPostRootSignature.Get());
    mCommandList->SetPipelineState(mAtmospherePSO.Get());
    mCommandList->SetGraphicsRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
    mCommandList->SetGraphicsRootDescriptorTable(1, GpuDescriptor(HdrSrv));
    mCommandList->SetGraphicsRootShaderResourceView(2, mFaceShadowBuffer->GetGPUVirtualAddress());
    mCommandList->SetGraphicsRootDescriptorTable(3, GpuDescriptor(SunSrv));
    mCommandList->SetGraphicsRootConstantBufferView(4, mCloudConstantBuffer->GetGPUVirtualAddress());
    mCommandList->SetGraphicsRootDescriptorTable(5, GpuDescriptor(CloudSrv));
    mCommandList->SetGraphicsRootDescriptorTable(6, GpuDescriptor(PlanetMapSrv));
    mCommandList->SetGraphicsRootDescriptorTable(8, GpuDescriptor(TectonicSrv + 2));
    if (cloudTemporal) {
        // Trace the drifted 2x2 quads first so the 4x4 tiles can share their rays in fast flight.
        const UINT read = mCloudHistoryIndex, write = 1 - read;
        auto rtv = [&](UINT i) { return CD3DX12_CPU_DESCRIPTOR_HANDLE(mRtvHeap->GetCPUDescriptorHandleForHeapStart(), i, mRtvDescriptorSize); };
        mCommandList->SetGraphicsRootDescriptorTable(7, GpuDescriptor(CloudTemporalSrv + 7 * read));
        // One fresh ray per 2x2 quad whose history has drifted (CloudTemporalHalfOn).
        if (mCloudConstants->temporal[3] > 0.0f) {
            const D3D12_CPU_DESCRIPTOR_HANDLE halfRtvs[2] = { rtv(CloudHalfRtv), rtv(CloudHalfRtv + 1) };
            mCommandList->OMSetRenderTargets(2, halfRtvs, FALSE, nullptr);
            const UINT halfWidth = (mClientWidth + 1) / 2, halfHeight = (mClientHeight + 1) / 2;
            const CD3DX12_VIEWPORT halfViewport(0.0f, 0.0f, float(halfWidth), float(halfHeight));
            const CD3DX12_RECT halfScissor(0, 0, LONG(halfWidth), LONG(halfHeight));
            mCommandList->RSSetViewports(1, &halfViewport);
            mCommandList->RSSetScissorRects(1, &halfScissor);
            mCommandList->SetPipelineState(mCloudHalfPSO.Get());
            mCommandList->DrawInstanced(3, 1, 0, 0);
        }
        CD3DX12_RESOURCE_BARRIER halfToRead[2];
        for (UINT i = 0; i < 2; ++i)
            halfToRead[i] = CD3DX12_RESOURCE_BARRIER::Transition(mCloudFresh[2 + i].Get(), D3D12_RESOURCE_STATE_RENDER_TARGET,
                D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
        mCommandList->ResourceBarrier(2, halfToRead);
        subStamp(54);
        const D3D12_CPU_DESCRIPTOR_HANDLE freshRtvs[2] = { rtv(CloudFreshRtv), rtv(CloudFreshRtv + 1) };
        mCommandList->OMSetRenderTargets(2, freshRtvs, FALSE, nullptr);
        const UINT tileWidth = (mClientWidth + CloudTileX - 1) / CloudTileX, tileHeight = (mClientHeight + CloudTileY - 1) / CloudTileY;
        const CD3DX12_VIEWPORT tileViewport(0.0f, 0.0f, float(tileWidth), float(tileHeight));
        const CD3DX12_RECT tileScissor(0, 0, LONG(tileWidth), LONG(tileHeight));
        mCommandList->RSSetViewports(1, &tileViewport);
        mCommandList->RSSetScissorRects(1, &tileScissor);
        mCommandList->SetPipelineState(mCloudTracePSO.Get());
        mCommandList->DrawInstanced(3, 1, 0, 0);
        endQuery(20);
        mCommandList->RSSetViewports(1, &viewport);
        mCommandList->RSSetScissorRects(1, &scissor);
        CD3DX12_RESOURCE_BARRIER freshToRead[2];
        for (UINT i = 0; i < 2; ++i)
            freshToRead[i] = CD3DX12_RESOURCE_BARRIER::Transition(mCloudFresh[i].Get(), D3D12_RESOURCE_STATE_RENDER_TARGET,
                D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
        mCommandList->ResourceBarrier(2, freshToRead);
        const D3D12_CPU_DESCRIPTOR_HANDLE resolveTargets[5] = { compositeRtv, rtv(CloudHistoryRtv + 3 * write),
            rtv(CloudHistoryRtv + 3 * write + 1), rtv(CloudHistoryRtv + 3 * write + 2), skyTransportRtv };
        mCommandList->OMSetRenderTargets(5, resolveTargets, FALSE, nullptr);
        if (mCloudConstants->temporal[2] > 0.5f) {
            const CD3DX12_RESOURCE_BARRIER prepFallback[2] = {
                CD3DX12_RESOURCE_BARRIER::Transition(mCloudFallbackArgs.Get(), D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_COPY_DEST),
                CD3DX12_RESOURCE_BARRIER::Transition(mCloudFallbackList.Get(), D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_UNORDERED_ACCESS) };
            mCommandList->ResourceBarrier(2, prepFallback);
            mCommandList->CopyBufferRegion(mCloudFallbackArgs.Get(), 0, mCloudFallbackArgsStart.Get(), 0, sizeof(D3D12_DRAW_ARGUMENTS));
            const auto argsToUav = CD3DX12_RESOURCE_BARRIER::Transition(mCloudFallbackArgs.Get(),
                D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
            mCommandList->ResourceBarrier(1, &argsToUav);
            mCommandList->SetGraphicsRootUnorderedAccessView(9, mCloudFallbackList->GetGPUVirtualAddress());
            mCommandList->SetGraphicsRootUnorderedAccessView(10, mCloudFallbackArgs->GetGPUVirtualAddress());
            mCommandList->SetPipelineState(mCloudResolvePSO.Get());
            mCommandList->DrawInstanced(3, 1, 0, 0);
            const CD3DX12_RESOURCE_BARRIER toFallbackDraw[2] = {
                CD3DX12_RESOURCE_BARRIER::Transition(mCloudFallbackList.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE),
                CD3DX12_RESOURCE_BARRIER::Transition(mCloudFallbackArgs.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_INDIRECT_ARGUMENT) };
            mCommandList->ResourceBarrier(2, toFallbackDraw);
            mCommandList->SetPipelineState(mCloudFallbackPSO.Get());
            mCommandList->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_POINTLIST);
            mCommandList->SetGraphicsRootShaderResourceView(11, mCloudFallbackList->GetGPUVirtualAddress());
            const float invSize[2] = { 1.0f / float(mClientWidth), 1.0f / float(mClientHeight) };
            mCommandList->SetGraphicsRoot32BitConstants(12, 2, invSize, 0);
            mCommandList->ExecuteIndirect(mCloudFallbackSignature.Get(), 1, mCloudFallbackArgs.Get(), 0, nullptr, 0);
            mCommandList->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
        } else {
            mCommandList->SetPipelineState(mCloudResolveFullPSO.Get());
            mCommandList->DrawInstanced(3, 1, 0, 0);
        }
        CD3DX12_RESOURCE_BARRIER afterClouds[10];
        for (UINT i = 0; i < 2; ++i) {
            afterClouds[i] = CD3DX12_RESOURCE_BARRIER::Transition(mCloudFresh[i].Get(), D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE,
                D3D12_RESOURCE_STATE_RENDER_TARGET);
            afterClouds[8 + i] = CD3DX12_RESOURCE_BARRIER::Transition(mCloudFresh[2 + i].Get(),
                D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_RENDER_TARGET);
        }
        for (UINT i = 0; i < 3; ++i) {
            afterClouds[2 + i] = CD3DX12_RESOURCE_BARRIER::Transition(mCloudHistory[write][i].Get(),
                D3D12_RESOURCE_STATE_RENDER_TARGET, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
            afterClouds[5 + i] = CD3DX12_RESOURCE_BARRIER::Transition(mCloudHistory[read][i].Get(),
                D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_RENDER_TARGET);
        }
        mCommandList->ResourceBarrier(10, afterClouds);
        mCloudHistoryIndex = write;
    } else {
        subStamp(54);
        endQuery(20);
        mCommandList->DrawInstanced(3, 1, 0, 0);
    }
    endQuery(19);
    // Soft-depth wind transport (blowing snow, sand streamers, soil dust, surf mist),
    // world-space Lagrangian thruster downwash (C3), convective dust/snow devils (B5), woodland micro-life,
    // async EM ballistic GPU raycasts (SceneDepthSrv), and EM composite puffs/cores (not gated by earthDetailed so Moons work).
    {
        const float windSpd = float(Length(localWind));
        const float rainNow = mWeatherVisuals.airborne.x;
        const bool drawA = earthDetailed && (windSpd >= 2.8f && clearance < 130.0);
        const bool drawB = earthDetailed && (windSpd >= 2.6f && clearance < 36.0);
        const bool drawC = earthDetailed && (clearance < 45.0 && rainNow <= 0.25f);
        const bool drawD = earthDetailed && (mDownwashUploaded > 0);
        const bool drawSurf = earthDetailed && mSurf.Share() > 0.0f;
        const bool drawE = earthDetailed && (clearance < 330.0 && rainNow <= 0.05f);
        const bool drawAmbient = !mWireframe && mDiagnosticView == 0.0f && (drawA || drawB || drawC || drawD || drawE || drawSurf);
        const bool runBallisticRays = mEmBallistics.HasPendingGpuRays();
        const bool drawEmComposite = !mWireframe && mDiagnosticView == 0.0f && mEmVfx.HasCompositeWork();
        if (drawAmbient || runBallisticRays || drawEmComposite) {
            constexpr auto depthRead = D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
            const auto depthToRead = CD3DX12_RESOURCE_BARRIER::Transition(
                mDepthStencilBuffer.Get(), D3D12_RESOURCE_STATE_DEPTH_WRITE, depthRead);
            mCommandList->ResourceBarrier(1, &depthToRead);
            mCommandList->SetDescriptorHeaps(1, shipHeaps);
            if (runBallisticRays) {
                mEmBallistics.QueueGpuRays(mCommandList.Get(), mConstantBuffer->GetGPUVirtualAddress(),
                    GpuDescriptor(TectonicSrv), GpuDescriptor(SceneDepthSrv), mClientWidth, mClientHeight);
            }
            if (drawAmbient) {
                const float cloudSunT = mCloudsOn ? mSmoothCloudSunT : 1.0f;
                const float ambConstants[4] = {
                    rainNow, mWeatherVisuals.snowState.x, float(clearance), cloudSunT
                };
                mCommandList->OMSetRenderTargets(1, &compositeRtv, FALSE, nullptr);
                mCommandList->RSSetViewports(1, &viewport);
                mCommandList->RSSetScissorRects(1, &scissor);
                mCommandList->SetGraphicsRootSignature(mAmbientRoot.Get());
                mCommandList->SetPipelineState(mAmbientParticlesPSO.Get());
                mCommandList->SetGraphicsRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
                mCommandList->SetGraphicsRootShaderResourceView(1, mFaceVertexBuffer->GetGPUVirtualAddress());
                mCommandList->SetGraphicsRootDescriptorTable(2, GpuDescriptor(LutSrv));
                mCommandList->SetGraphicsRootDescriptorTable(3, GpuDescriptor(PlanetMapSrv));
                mCommandList->SetGraphicsRootDescriptorTable(4, GpuDescriptor(TectonicSrv + 2));
                mCommandList->SetGraphicsRootDescriptorTable(5, GpuDescriptor(FoliageShadowSrv));
                mCommandList->SetGraphicsRoot32BitConstants(6, 4, ambConstants, 0);
                mCommandList->SetGraphicsRootDescriptorTable(7, GpuDescriptor(SceneDepthSrv));
                mCommandList->SetGraphicsRootShaderResourceView(8, mDownwashBuffer->GetGPUVirtualAddress());
                mCommandList->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLESTRIP);
                auto drawSlice = [&](UINT baseId, UINT count) {
                    mCommandList->SetGraphicsRoot32BitConstant(6, baseId, 4);
                    mCommandList->DrawInstanced(4, count, 0, 0);
                };
                if (drawA) drawSlice(0u, 6400u);
                if (drawB) drawSlice(6456u, 8192u);
                if (drawC) drawSlice(14648u, 1728u);
                if (drawD) drawSlice(16376u, mDownwashUploaded);
                if (drawE) drawSlice(18424u, 1024u);
                if (drawSurf) {
                    const auto sums = mSurf.Splat(mCommandList.Get(), mConstantBuffer->GetGPUVirtualAddress(), GpuDescriptor(SceneDepthSrv));
                    mCommandList->SetPipelineState(mSurfSprayPSO.Get());
                    mCommandList->SetGraphicsRootShaderResourceView(8, sums);
                    mCommandList->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
                    mCommandList->DrawInstanced(3, 1, 0, 0);
                }
            }
            if (drawEmComposite) {
                mCommandList->OMSetRenderTargets(1, &compositeRtv, FALSE, nullptr);
                mCommandList->RSSetViewports(1, &viewport);
                mCommandList->RSSetScissorRects(1, &scissor);
                mEmVfx.DrawComposite(mCommandList.Get(), mConstantBuffer->GetGPUVirtualAddress(), GpuDescriptor(SceneDepthSrv));
            }
            const auto depthToWrite = CD3DX12_RESOURCE_BARRIER::Transition(
                mDepthStencilBuffer.Get(), depthRead, D3D12_RESOURCE_STATE_DEPTH_WRITE);
            mCommandList->ResourceBarrier(1, &depthToWrite);
        }
    }
    subStamp(76);
    // Transparent architectural glass & garden water (CITYLIB1 v4) over the lit atmosphere & interiors, before physical glare.
    if (!mWireframe && mDiagnosticView == 0.0f) {
        mCommandList->OMSetRenderTargets(1, &compositeRtv, FALSE, &dsvHandle);
        mCommandList->RSSetViewports(1, &viewport);
        mCommandList->RSSetScissorRects(1, &scissor);
        mCommandList->SetDescriptorHeaps(1, shipHeaps);
        mCity.DrawGlass(mCommandList.Get(), mConstantBuffer->GetGPUVirtualAddress(),
            GpuDescriptor(HdrSrv), GpuDescriptor(LutSrv), GpuDescriptor(PlanetMapSrv), mCharacters.ShadowSrv());
        mMoonCity.DrawGlass(mCommandList.Get(), mConstantBuffer->GetGPUVirtualAddress(),
            GpuDescriptor(HdrSrv), GpuDescriptor(LutSrv), GpuDescriptor(PlanetMapSrv), mCharacters.ShadowSrv());
    }
    subStamp(77);
    // Transition composite/sky/velocity/backbuffer once before Glare, Galaxy, Adaptation, and ToneMap.
    const UINT next = 1 - mHistoryIndex;
    CD3DX12_RESOURCE_BARRIER toResolve[] = {
        CD3DX12_RESOURCE_BARRIER::Transition(mComposite.Get(), D3D12_RESOURCE_STATE_RENDER_TARGET,
            D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE),
        CD3DX12_RESOURCE_BARRIER::Transition(mRenderTargets[mFrameIndex].Get(), D3D12_RESOURCE_STATE_PRESENT,
            D3D12_RESOURCE_STATE_RENDER_TARGET),
        CD3DX12_RESOURCE_BARRIER::Transition(mSkyTransport.Get(), D3D12_RESOURCE_STATE_RENDER_TARGET,
            D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE),
        CD3DX12_RESOURCE_BARRIER::Transition(mVelocity.Get(), D3D12_RESOURCE_STATE_RENDER_TARGET,
            D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE) };
    mCommandList->ResourceBarrier(_countof(toResolve), toResolve);
    subStamp(55);
    // Physical optics, read from the composite and added by the tone map: stellar visibility reads the sky without it.
    const bool glareDrawn = mSettings.glare && mDiagnosticView == 0.0f;
    if (glareDrawn) mGlare.Draw(mCommandList.Get(), GpuDescriptor(CompositeSrv));
    subStamp(56);

    // 4. Diffuse galactic light and point images share the exact resolved atmospheric/cloud transport.
    const CD3DX12_CPU_DESCRIPTOR_HANDLE celestialRtv(mRtvHeap->GetCPUDescriptorHandleForHeapStart(), CelestialRtv, mRtvDescriptorSize);
    mCommandList->OMSetRenderTargets(1,&celestialRtv,FALSE,nullptr);
    mCommandList->SetGraphicsRootSignature(mCelestialRoot.Get());
    mCommandList->SetGraphicsRootConstantBufferView(0,mConstantBuffer->GetGPUVirtualAddress());
    mCommandList->SetGraphicsRootDescriptorTable(1,GpuDescriptor(CompositeSrv));
    mCommandList->SetGraphicsRootDescriptorTable(2,GpuDescriptor(SkyTransportSrv));
    mCommandList->SetGraphicsRootDescriptorTable(7,GpuDescriptor(GalaxyCubeSrv));
    mCommandList->SetPipelineState(mGalaxyPSO.Get());
    mCommandList->DrawInstanced(3,1,0,0);
    subStamp(57);
    if(mDiagnosticView<0.5f) {
        mCommandList->SetPipelineState(mStarsPSO.Get());
        mCommandList->DrawInstanced(6,Celestial::StarCount+6,0,0);
    }
    subStamp(58);
    const auto celestialToRead=CD3DX12_RESOURCE_BARRIER::Transition(mCelestialTarget.Get(),
        D3D12_RESOURCE_STATE_RENDER_TARGET,D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
    mCommandList->ResourceBarrier(1,&celestialToRead);
    // The ship's glass, over the composite read as an image, into the overlay the tone map applies after the smoothing.
    mShip.ClearOverlay(mCommandList.Get());
    {   // the domes' panes and the second shuttle's trail first, against the scene's depth: the canopy then lies over them
        const D3D12_CPU_DESCRIPTOR_HANDLE overlay = mShip.OverlayTarget();
        mCommandList->OMSetRenderTargets(1, &overlay, FALSE, &dsvHandle);
        mCommandList->RSSetViewports(1, &viewport);
        mCommandList->RSSetScissorRects(1, &scissor);
        if (mTrailDrawn) mTrail.Draw(mCommandList.Get());
        for (size_t i = 0; i < mDomes.size(); ++i) if (mDomes[i].drawn) mDome.DrawGlass(mCommandList.Get(), UINT(i));
    }
    DrawLocalWeather(dsvHandle, shipTables);
    if (mEmVfx.HasOverlayWork() && !mWireframe && mDiagnosticView == 0.0f) {
        const D3D12_CPU_DESCRIPTOR_HANDLE overlay = mShip.OverlayTarget();
        mCommandList->OMSetRenderTargets(1, &overlay, FALSE, &dsvHandle);
        mCommandList->RSSetViewports(1, &viewport);
        mCommandList->RSSetScissorRects(1, &scissor);
        mEmVfx.DrawOverlay(mCommandList.Get(), mConstantBuffer->GetGPUVirtualAddress());
    }
    subStamp(78);
    if (shipDrawn) {
        CloudFrame sc = mCpuCloudConstants;
        sc.cameraKm[0] = mShipPos.x * 0.001;
        sc.cameraKm[1] = mShipPos.y * 0.001;
        sc.cameraKm[2] = mShipPos.z * 0.001;
        std::memcpy(mShipCloudConstants, &sc, sizeof(sc));
        Ship::Tables weatherTables = shipTables;
        weatherTables.cloudFrame = mShipCloudConstantBuffer->GetGPUVirtualAddress();
        mShip.UpdateWeather(mCommandList.Get(), weatherTables, mObjectDispatchSignature.Get());
        mCommandList->RSSetViewports(1, &viewport);
        mCommandList->RSSetScissorRects(1, &scissor);
        mShip.DrawGlass(mCommandList.Get(), shipTables, dsvHandle);
    }
    if (mTwinDrawn) {
        mCommandList->RSSetViewports(1, &viewport);
        mCommandList->RSSetScissorRects(1, &scissor);
        mShip.DrawTwinGlass(mCommandList.Get(), shipTables, dsvHandle, mTwinPlumes);
    }
    subStamp(79);
    mShip.OverlayToRead(mCommandList.Get());
    const bool walkingOptics = mView == View::Walk && mHelmetWorn && mDiagnosticView == 0;
    // Let deposited water drain while the helmet is in hand.
    if (mView == View::Walk && mWeatherVisuals.visor.z > 0.002f)
        UpdateVisorRain(float(effectsDt), GpuDescriptor(VisorWaterUav));
    else mVisorRainReset = true;
    if (walkingOptics) {
        const double travel = Length(mCamPos - mVisorEnvPosition);
        const bool reset = !mVisorEnvValid || travel > 6.0 || Dot(mSunDir, mVisorEnvSun) < 0.998;
        // A brief flash lights the glass directly. Keep it out of the slowly fading off-screen reflection.
        if (reset || mWeatherVisuals.lightning.w < 0.012f) {
            const float rates[] = {reset ? 1.0f : float(-std::expm1(-effectsDt / 0.10)),
                reset ? 1.0f : float(-std::expm1(-effectsDt / 5.0 - travel / 2.5)), float(VisorEnvWidth), float(VisorEnvHeight)};
            const UINT write = 1 - mVisorEnvIndex;
            D3D12_RESOURCE_BARRIER barrier = CD3DX12_RESOURCE_BARRIER::Transition(mVisorEnvironment[write].Get(),
                D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_RENDER_TARGET);
            mCommandList->ResourceBarrier(1, &barrier);
            const CD3DX12_VIEWPORT envViewport(0.f, 0.f, float(VisorEnvWidth), float(VisorEnvHeight));
            const CD3DX12_RECT envScissor(0, 0, LONG(VisorEnvWidth), LONG(VisorEnvHeight));
            const CD3DX12_CPU_DESCRIPTOR_HANDLE target(mRtvHeap->GetCPUDescriptorHandleForHeapStart(), VisorEnvRtv + write, mRtvDescriptorSize);
            mCommandList->RSSetViewports(1, &envViewport);
            mCommandList->RSSetScissorRects(1, &envScissor);
            mCommandList->OMSetRenderTargets(1, &target, FALSE, nullptr);
            mCommandList->SetGraphicsRootSignature(mResolveRootSignature.Get());
            mCommandList->SetPipelineState(mVisorEnvironmentPSO.Get());
            mCommandList->SetGraphicsRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
            mCommandList->SetGraphicsRootDescriptorTable(1, GpuDescriptor(CompositeSrv));
            mCommandList->SetGraphicsRootDescriptorTable(3, GpuDescriptor(LutSrv));
            mCommandList->SetGraphicsRootDescriptorTable(4, mShip.OverlaySrv());
            mCommandList->SetGraphicsRootDescriptorTable(5, GpuDescriptor(SkyTransportSrv));
            mCommandList->SetGraphicsRoot32BitConstants(8, sizeof(WeatherVisualFrame)/sizeof(float), &mWeatherVisuals, 0);
            mCommandList->SetGraphicsRootDescriptorTable(12, GpuDescriptor(VisorEnvSrv + mVisorEnvIndex));
            mCommandList->SetGraphicsRoot32BitConstants(13, _countof(rates), rates, 0);
            mCommandList->DrawInstanced(3, 1, 0, 0);
            std::swap(barrier.Transition.StateBefore, barrier.Transition.StateAfter);
            mCommandList->ResourceBarrier(1, &barrier);
            mVisorEnvIndex = write;
            mVisorEnvValid = true;
            mVisorEnvPosition = mCamPos;
            mVisorEnvSun = mSunDir;
        }
    } else mVisorEnvValid = false;
    subStamp(59);
    {   // The local adaptation: its first level with the tone map's bindings, then its pyramid (Adaptation.h).
        const D3D12_CPU_DESCRIPTOR_HANDLE seedRtv = mAdaptation.SeedTarget();
        const CD3DX12_VIEWPORT seedViewport(0.0f, 0.0f, float(mAdaptation.SeedWidth()), float(mAdaptation.SeedHeight()));
        const CD3DX12_RECT seedScissor(0, 0, LONG(mAdaptation.SeedWidth()), LONG(mAdaptation.SeedHeight()));
        mCommandList->RSSetViewports(1, &seedViewport);
        mCommandList->RSSetScissorRects(1, &seedScissor);
        mCommandList->OMSetRenderTargets(1, &seedRtv, FALSE, nullptr);
        mCommandList->SetGraphicsRootSignature(mResolveRootSignature.Get());
        mCommandList->SetPipelineState(mAdaptSeedPSO.Get());
        mCommandList->SetGraphicsRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
        mCommandList->SetGraphicsRootDescriptorTable(1, GpuDescriptor(CompositeSrv));
        mCommandList->SetGraphicsRootDescriptorTable(3, GpuDescriptor(LutSrv));
        mCommandList->SetGraphicsRootDescriptorTable(6, GpuDescriptor(glareDrawn ? GlareSrv : GlareSrv + 1));
        mCommandList->DrawInstanced(3, 1, 0, 0);
        mAdaptation.Downsample(mCommandList.Get());
    }
    subStamp(60);
    const CD3DX12_CPU_DESCRIPTOR_HANDLE screenRtv(mRtvHeap->GetCPUDescriptorHandleForHeapStart(), mFrameIndex, mRtvDescriptorSize);
    D3D12_RESOURCE_BARRIER toVisorScene = CD3DX12_RESOURCE_BARRIER::Transition(mHdrTarget.Get(), sceneRead, D3D12_RESOURCE_STATE_RENDER_TARGET);
    if (walkingOptics)
        mCommandList->ResourceBarrier(1, &toVisorScene);
    const D3D12_CPU_DESCRIPTOR_HANDLE resolveRtvs[2] = {
        walkingOptics ? hdrRtv : screenRtv,
        CD3DX12_CPU_DESCRIPTOR_HANDLE(mRtvHeap->GetCPUDescriptorHandleForHeapStart(), HistoryRtv + next, mRtvDescriptorSize) };
    mCommandList->OMSetRenderTargets(2, resolveRtvs, FALSE, nullptr);
    mCommandList->SetGraphicsRootSignature(mResolveRootSignature.Get());
    mCommandList->SetPipelineState(walkingOptics ? mVisorResolvePSO.Get() : mToneMapPSO.Get());
    DrawInterface();
    mCommandList->SetGraphicsRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
    mCommandList->SetGraphicsRootDescriptorTable(1, GpuDescriptor(CompositeSrv));
    mCommandList->SetGraphicsRootDescriptorTable(2, GpuDescriptor(HistorySrv + mHistoryIndex));
    mCommandList->SetGraphicsRootDescriptorTable(3, GpuDescriptor(LutSrv));
    mCommandList->SetGraphicsRootDescriptorTable(4, mShip.OverlaySrv());
    mCommandList->SetGraphicsRootDescriptorTable(5, GpuDescriptor(SkyTransportSrv));
    mCommandList->SetGraphicsRootDescriptorTable(6, GpuDescriptor(glareDrawn ? GlareSrv : GlareSrv + 1));
    mCommandList->SetGraphicsRootDescriptorTable(7, GpuDescriptor(AdaptationSrv));
    mCommandList->SetGraphicsRootDescriptorTable(9, GpuDescriptor(SunSrv));
    mCommandList->SetGraphicsRootDescriptorTable(11, GpuDescriptor(VelocitySrv));
    mCommandList->SetGraphicsRoot32BitConstants(8, sizeof(WeatherVisualFrame)/sizeof(float), &mWeatherVisuals, 0);
    mCommandList->DrawInstanced(3, 1, 0, 0);
    if (walkingOptics) {
        // Reuse the opaque scene buffer now that atmosphere and exposure have finished reading it.
        std::swap(toVisorScene.Transition.StateBefore, toVisorScene.Transition.StateAfter);
        mCommandList->ResourceBarrier(1, &toVisorScene);
        D3D12_RESOURCE_BARRIER filter = CD3DX12_RESOURCE_BARRIER::Transition(mVisorScatter.Get(),
            D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_RENDER_TARGET);
        mCommandList->ResourceBarrier(1,&filter);
        const CD3DX12_CPU_DESCRIPTOR_HANDLE filteredRtv(mRtvHeap->GetCPUDescriptorHandleForHeapStart(),VisorScatterRtv,mRtvDescriptorSize);
        const CD3DX12_VIEWPORT filterViewport(0.f,0.f,float(mVisorScatterWidth),float(mVisorScatterHeight));
        const CD3DX12_RECT filterScissor(0,0,LONG(mVisorScatterWidth),LONG(mVisorScatterHeight));
        mCommandList->RSSetViewports(1,&filterViewport);
        mCommandList->RSSetScissorRects(1,&filterScissor);
        mCommandList->OMSetRenderTargets(1,&filteredRtv,FALSE,nullptr);
        mCommandList->SetPipelineState(mVisorScatterPSO.Get());
        mCommandList->SetGraphicsRootDescriptorTable(1,GpuDescriptor(HdrSrv));
        const float texel[] = {1.f/mVisorScatterWidth,1.f/mVisorScatterHeight};
        mCommandList->SetGraphicsRoot32BitConstants(13,2,texel,0);
        mCommandList->DrawInstanced(3,1,0,0);
        std::swap(filter.Transition.StateBefore,filter.Transition.StateAfter);
        mCommandList->ResourceBarrier(1,&filter);
        mCommandList->RSSetViewports(1,&viewport);
        mCommandList->RSSetScissorRects(1,&scissor);
        mCommandList->OMSetRenderTargets(1, &screenRtv, FALSE, nullptr);
        mCommandList->SetPipelineState(mVisorGlassPSO.Get());
        mCommandList->SetGraphicsRootDescriptorTable(12, GpuDescriptor(VisorEnvSrv + mVisorEnvIndex));
        mCommandList->SetGraphicsRootDescriptorTable(14, GpuDescriptor(VisorWaterSrv));
        mCommandList->DrawInstanced(3, 1, 0, 0);
    }
    if (glareDrawn) mGlare.Release(mCommandList.Get());
    mAdaptation.Release(mCommandList.Get());
    mShip.OverlayToTarget(mCommandList.Get());
    CD3DX12_RESOURCE_BARRIER afterResolve[] = {
        CD3DX12_RESOURCE_BARRIER::Transition(mSkyTransport.Get(), D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_RENDER_TARGET),
        CD3DX12_RESOURCE_BARRIER::Transition(mCelestialTarget.Get(), D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_RENDER_TARGET),
        CD3DX12_RESOURCE_BARRIER::Transition(mHdrTarget.Get(), sceneRead, D3D12_RESOURCE_STATE_RENDER_TARGET),
        CD3DX12_RESOURCE_BARRIER::Transition(mSunPart.Get(), sceneRead, D3D12_RESOURCE_STATE_RENDER_TARGET),
        CD3DX12_RESOURCE_BARRIER::Transition(mComposite.Get(), D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE,
            D3D12_RESOURCE_STATE_RENDER_TARGET),
        CD3DX12_RESOURCE_BARRIER::Transition(mHistory[next].Get(), D3D12_RESOURCE_STATE_RENDER_TARGET,
            D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE),
        CD3DX12_RESOURCE_BARRIER::Transition(mHistory[mHistoryIndex].Get(), D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE,
            D3D12_RESOURCE_STATE_RENDER_TARGET),
        CD3DX12_RESOURCE_BARRIER::Transition(mVelocity.Get(), D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE,
            D3D12_RESOURCE_STATE_RENDER_TARGET) };
    mCommandList->ResourceBarrier(_countof(afterResolve), afterResolve);
    mHistoryIndex = next;
    mHistoryValid = true;

    const UINT trembleIndex = trembleTest ? mFrameNumber - TrembleWarmup : 0;
    const bool batchCapture = !mBatch.empty() && mBatchFrame == BatchCaptureFrame();
    const bool capture = (!mSettings.capturePath.empty() && mFrameNumber == mSettings.captureFrame)
                       || (trembleIndex >= 1 && trembleIndex <= mSettings.trembleFrames)
                       || batchCapture || !mSettings.flightVideo.empty() || (!mCine.empty() && mCineLead == 0 && mCineIndex >= mSettings.cineFirst);
    const D3D12_RESOURCE_STATES afterDraw = capture ? D3D12_RESOURCE_STATE_COPY_SOURCE : D3D12_RESOURCE_STATE_PRESENT;
    auto toPresent = CD3DX12_RESOURCE_BARRIER::Transition(mRenderTargets[mFrameIndex].Get(),
        D3D12_RESOURCE_STATE_RENDER_TARGET, afterDraw);
    mCommandList->ResourceBarrier(1, &toPresent);
    endQuery(2);
    mCommandList->ResolveQueryData(mTimestampHeap.Get(), D3D12_QUERY_TYPE_TIMESTAMP, qBase + 0, mSettings.batch ? 18 : 12, mTimestampBuffer.Get(), 0);
    mCommandList->ResolveQueryData(mTimestampHeap.Get(), D3D12_QUERY_TYPE_TIMESTAMP, qBase + 18, 5, mTimestampBuffer.Get(), 18 * sizeof(UINT64));
    if (mScreenUpdated) mCommandList->ResolveQueryData(mTimestampHeap.Get(), D3D12_QUERY_TYPE_TIMESTAMP, qBase + 23, 12,
        mTimestampBuffer.Get(), 23 * sizeof(UINT64));
    mCommandList->ResolveQueryData(mTimestampHeap.Get(), D3D12_QUERY_TYPE_TIMESTAMP, qBase + 35, 4,
        mTimestampBuffer.Get(), 35 * sizeof(UINT64));
    if (mSettings.batch)
        mCommandList->ResolveQueryData(mTimestampHeap.Get(), D3D12_QUERY_TYPE_TIMESTAMP, qBase + 39, ScreenTimestampCount - 39,
            mTimestampBuffer.Get(), 39 * sizeof(UINT64));
    ComPtr<ID3D12Resource> forestCapture;
    constexpr UINT forestBytes=FOREST_GRID_SIDE*FOREST_GRID_SIDE*16u;
    if (capture && !mSettings.capturePath.empty() && mDiagnosticView==48.0f && mConstants->forest.chart[1]) {
        forestCapture=CreateBuffer(md3dDevice.Get(),forestBytes,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
        auto copy=CD3DX12_RESOURCE_BARRIER::Transition(mForestColumns.Get(),ForestColumnRead,D3D12_RESOURCE_STATE_COPY_SOURCE);
        mCommandList->ResourceBarrier(1,&copy);
        mCommandList->CopyBufferRegion(forestCapture.Get(),0,mForestColumns.Get(),0,forestBytes);
        auto read=CD3DX12_RESOURCE_BARRIER::Transition(mForestColumns.Get(),D3D12_RESOURCE_STATE_COPY_SOURCE,ForestColumnRead);
        mCommandList->ResourceBarrier(1,&read);
    }
    if (capture && mScreenCaptureBuffer && mConstants->screenRelief.z > 0.0f) {
        auto screenToCopy = CD3DX12_RESOURCE_BARRIER::Transition(mScreenPositions.Get(), D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE,
            D3D12_RESOURCE_STATE_COPY_SOURCE);
        mCommandList->ResourceBarrier(1, &screenToCopy);
        const UINT64 bytes = UINT64(ScreenSampleBytes) * UINT(mConstants->screenRelief.x) * UINT(mConstants->screenRelief.y);
        mCommandList->CopyBufferRegion(mScreenCaptureBuffer.Get(), 0, mScreenPositions.Get(), 0, bytes);
    }
    if (capture) {
        CD3DX12_TEXTURE_COPY_LOCATION dst(mCaptureBuffer.Get(), mCaptureFootprint);
        CD3DX12_TEXTURE_COPY_LOCATION src(mRenderTargets[mFrameIndex].Get(), 0);
        mCommandList->CopyTextureRegion(&dst, 0, 0, 0, &src, nullptr);
        auto copyToPresent = CD3DX12_RESOURCE_BARRIER::Transition(mRenderTargets[mFrameIndex].Get(),
            D3D12_RESOURCE_STATE_COPY_SOURCE, D3D12_RESOURCE_STATE_PRESENT);
        mCommandList->ResourceBarrier(1, &copyToPresent);
    }
    mCommandList->Close();
    QueryPerformanceCounter(&cpuMarks[2]);

    ID3D12CommandList* lists[] = { mCommandList.Get() };
    mCommandQueue->ExecuteCommandLists(_countof(lists), lists);
    const UINT64 frameFence = ++mFenceValue;
    mCommandQueue->Signal(mFence.Get(), frameFence);
    const bool sync=mSettings.vsync || mPauseOpen;
    const UINT presentFlags=!sync && mAllowTearing ? DXGI_PRESENT_ALLOW_TEARING : 0;
    if (FAILED(mSwapChain->Present(sync ? 1 : 0, presentFlags))) { // say why the GPU gave up, rather than freeze or vanish
        if (mGpuBreadcrumbs) {
            ComPtr<ID3D12DeviceRemovedExtendedData1> dred;
            D3D12_DRED_AUTO_BREADCRUMBS_OUTPUT1 output = {};
            if (SUCCEEDED(md3dDevice.As(&dred)) && SUCCEEDED(dred->GetAutoBreadcrumbsOutput1(&output))) {
                for (auto node = output.pHeadAutoBreadcrumbNode; node; node = node->pNext) {
                    const UINT last = node->pLastBreadcrumbValue ? *node->pLastBreadcrumbValue : 0;
                    fprintf(stderr, "DRED command list: %u / %u completed\n", last, node->BreadcrumbCount);
                    for (UINT i = last > 12 ? last - 12 : 0; i < std::min(last + 12, node->BreadcrumbCount); ++i)
                        fprintf(stderr, "  operation %u = %u\n", i, UINT(node->pCommandHistory[i]));
                    for (UINT i = 0; i < node->BreadcrumbContextsCount; ++i)
                        fprintf(stderr, "  context %u: %ls\n", node->pBreadcrumbContexts[i].BreadcrumbIndex, node->pBreadcrumbContexts[i].pContextString);
                }
            }
        }
        char reason[96];
        sprintf_s(reason, "GPU lost (device removed reason 0x%08X).", (unsigned)md3dDevice->GetDeviceRemovedReason());
        throw std::runtime_error(reason);
    }
    mFrameIndex = mSwapChain->GetCurrentBackBufferIndex();
    QueryPerformanceCounter(&cpuMarks[3]);

    SlotMeta& cur = mSlots[slot];
    cur.fence = frameFence;
    cur.pending = true;
    cur.ranFoliage = mRanPlantPlacement && earthDetailed && mPlanetFoliage.Enabled();
    cur.usePlantHiZ = usePlantHiZ;
    cur.screenUpdated = mScreenUpdated;
    cur.ranSurface = surfaceDetailed;
    cur.ranOcean = earthDetailed;
    cur.readNadir = surfaceDetailed && !NearMoon(mCamPos) && !mMeshFrozen && !trembleTest;
    cur.teleportGen = mTeleportGen;
    cur.plantSeq = mRanPlantPlacement ? mPlantPlacementSeq : 0;
    cur.isBatch = !mBatch.empty();
    cur.batchReset = !mBatch.empty() && mBatchFrame == 1;
    cur.batchSample = !mBatch.empty() && mBatchFrame > BatchSettle + mSettings.foliageWarm;
    cur.worldPending = worldQueued;
    cur.readBoulders = readBoulders;
    cur.boulderCamera = bodyCamera;
    cur.worldProbePos = mWorldProbePos;
    cur.worldProbeWeatherTime = mWorldProbeWeatherTime;
    std::copy_n(cpuMarks, 4, cur.cpuMarks);

    const double* bm = mSettings.batchMotion;
    const bool batchMoving = !mBatch.empty() && (bm[0] != 0.0 || bm[1] != 0.0 || bm[2] != 0.0 || bm[3] > 1.0 || bm[5] != 0.0);
    const bool needSync = capture || bool(forestCapture) || !mCine.empty() || mWalkProbePending
        || mPauseOpen || mFrameNumber <= 1
        || (!mBatch.empty() && (mBatchFrame <= BatchSettle || (batchMoving && mBatchFrame + 1 == BatchCaptureFrame())));

    const UINT prevSlot = 1 - slot;
    mRenderPaths.rings+=useRingChunks;
    mRenderPaths.hiZ+=usePlantHiZ;
    mRenderPaths.clouds+=cloudTemporal && mCloudsOn && earthDetailed;
    mRenderPaths.contactSync+=mWalkProbePending || mFlightPending;
    if (needSync) {
        if (mSlots[prevSlot].pending) {
            WaitForSlot(prevSlot);
            RetireSlot(prevSlot);
        }
        WaitForSlot(slot);
        QueryPerformanceCounter(&cpuMarks[4]);
        cur.cpuMarks[4] = cpuMarks[4];
        RetireSlot(slot);
    } else {
        if (mSlots[prevSlot].pending) WaitForSlot(prevSlot);
        if (contactFence && mFence->GetCompletedValue() < contactFence) {
            Check(mFence->SetEventOnCompletion(contactFence,mFenceEvent),"Flight contact fence failed.");
            WaitForSingleObject(mFenceEvent,INFINITE);
        }
        QueryPerformanceCounter(&cpuMarks[4]);
        cur.cpuMarks[4] = cpuMarks[4];
        if (mSlots[prevSlot].pending) RetireSlot(prevSlot);
    }

    if (forestCapture) {
        void* columns=nullptr;
        const CD3DX12_RANGE range(0,forestBytes);
        Check(forestCapture->Map(0,&range,&columns),"Forest column readback failed.");
        FILE* file=nullptr;
        if (!_wfopen_s(&file,(mSettings.capturePath+L".forest-columns.bin").c_str(),L"wb") && file) {
            fwrite(&mConstants->forest,sizeof(mConstants->forest),1,file);
            fwrite(columns,1,forestBytes,file);
            fclose(file);
        }
        const CD3DX12_RANGE noWrites(0,0);
        forestCapture->Unmap(0,&noWrites);
    }
    // The flight route advances by a fixed simulation step. Its capture
    // sidecar still needs the wall clock, just like the interactive counter.
    UpdateTitle(routeBatch ? float(elapsed) : dt, NearMoon(mCamPos)?std::max(.01,SurfaceAltitude(mCamPos)-mGroundHeight):clearance, halfWidth, ringCount);

    if (capture) SaveCapture(batchCapture, trembleIndex);
    if (!mCine.empty()) EndCineFrame();
    mFrameSlot = prevSlot;
}

// Adds this frame's GPU times, from the timestamps resolved at the end of the frame.
void D3DApp::ReadGpuTimes(UINT slot) {
    slot &= 1u;
    UINT64* ticks = nullptr;
    CD3DX12_RANGE readRange(0, ScreenTimestampCount * sizeof(UINT64));
    if (FAILED(mTimestampBuffers[slot]->Map(0, &readRange, reinterpret_cast<void**>(&ticks)))) return;
    const bool screenUpdated = mSlots[slot].screenUpdated;
    const double ms = 1000.0 / double(mTimestampFrequency);
    const double placement = ms * double(ticks[3] - ticks[1]), objects = ms * double(ticks[5] - ticks[4]);
    mFoliagePlaceMs = ms * double(ticks[9] - ticks[8]);
    mFoliageDrawMs = ms * double(ticks[11] - ticks[10]);
    mFrameGpuMs = ms * double(ticks[2] - ticks[0]);
    mPlantPlacementMs = mSettings.batch ? ms * double(ticks[13] - ticks[12]) : 0.0;
    mHiZBuildMs = mSettings.batch ? ms * double(ticks[15] - ticks[14]) : 0.0;
    mHiZCullMs = mSettings.batch ? ms * double(ticks[17] - ticks[16]) : 0.0;
    mComputeMs += ms * double(ticks[1] - ticks[0]);
    mPerfScreenLast = ms * double(ticks[1] - ticks[22]);
    for (UINT i = 0; i < 4; ++i)
        mPerfTerrainParts[i] = ms * double(ticks[35 + i] - ticks[i == 0 ? 7 : 34 + i]);
    for (UINT i = 0; i < 6; ++i) mPerfScreenParts[i] = screenUpdated
        ? ms * double((ticks[23 + i] - ticks[22 + i]) + (ticks[29 + i] - ticks[28 + i])) : 0.0;
    mScreenReliefMs += mPerfScreenLast;
    mDrawMs += ms * double(ticks[2] - ticks[1]) - placement - objects;
    mObjectMs += placement;
    mObjectDrawMs += objects;
    mGpuFrameLastMs = ms * double(ticks[2] - ticks[0]);
    mCloudPassLastMs = ms * double(ticks[19] - ticks[18]);
    mCloudPassMs += mCloudPassLastMs;
    mDrawMinMs = std::min(mDrawMinMs, ms * double(ticks[2] - ticks[1]) - placement - objects);
    mOceanMs += ms * double(ticks[7] - ticks[6]);
    ++mTitleGpuFrames;
    if (mSettings.batch) { // in the order of the frame; tools/banc_perf.py names them
        const UINT marks[PerfGpu][2] = { { 6, 7 }, { 0, 1 }, { 1, 12 }, { 12, 13 }, { 13, 8 }, { 8, 9 }, { 3, 4 }, { 4, 5 },
                                            { 5, 11 }, { 11, 18 }, { 18, 20 }, { 18, 19 }, { 19, 2 }, { 0, 2 } };
        for (UINT i = 0; i < PerfGpu; ++i) mPerfLast[i] = ms * double(INT64(ticks[marks[i][1]] - ticks[marks[i][0]]));
        mPerfLast[PerfGpu + 5] = mPerfGpuEnd ? ms * double(INT64(ticks[0] - mPerfGpuEnd)) : 0.0; // idle since the last frame
        mPerfGpuEnd = ticks[2];
        mPerfLast[1] -= mPerfLast[0]; // the terrain's compute, less the sea's
        const double terrainShade = ms * double(INT64(ticks[21] - ticks[11])); // the terrain's colour, after the plants
        mPerfLast[6] += terrainShade;
        mPerfLast[9] -= terrainShade;
        const UINT subMarks[SubperfCount][2] = {
            {7, 68}, {68, 35}, {35, 69}, {69, 36},
            {1, 61}, {61, 62}, {62, 12},
            {12, 46}, {46, 47}, {47, 48}, {48, 49}, {49, 50}, {50, 51}, {51, 52},
            {3, 39}, {39, 70}, {70, 40}, {40, 41}, {42, 4}, {41, 42},
            {4, 63}, {63, 64}, {64, 65}, {65, 5},
            {10, 53}, {53, 14}, {14, 15}, {16, 17}, {17, 11},
            {80, 43}, {43, 44}, {44, 45}, {45, 21},
            {21, 66}, {66, 67}, {67, 18},
            {18, 54}, {54, 20}, {20, 19},
            {19, 55}, {55, 56}, {56, 57}, {57, 58}, {58, 59}, {59, 60}, {60, 2},
            {3, 71}, {71, 72}, {72, 39}, {42, 73}, {73, 74}, {21, 75}, {19, 76}, {76, 77}, {78, 79}
        };
        for (UINT i = 0; i < SubperfCount; ++i)
            mSubperfLast[i] = ms * double(INT64(ticks[subMarks[i][1]] - ticks[subMarks[i][0]]));
        mSubperfLast[50] += ms * double(INT64(ticks[80] - ticks[11])); // city after terrain and plant occlusion
    }
    CD3DX12_RANGE noWrite(0, 0);
    mTimestampBuffers[slot]->Unmap(0, &noWrite);
    UINT* counters = nullptr;
    const auto& meta = mSlots[slot];
    const bool rocks = meta.readBoulders && meta.teleportGen == mTeleportGen;
    CD3DX12_RANGE countersRange(0, (rocks ? ROVER_ROCK_END : ObjectCounters) * sizeof(UINT));
    if (SUCCEEDED(mObjectReadbacks[slot]->Map(0, &countersRange, reinterpret_cast<void**>(&counters)))) {
        std::copy(counters, counters + ObjectCounters, mObjectStats);
        if (rocks) ReadRoverBoulders(counters, meta.boulderCamera);
        mObjectReadbacks[slot]->Unmap(0, &noWrite);
    }
}

void D3DApp::UpdateTitle(float dt, double clearance, double halfWidth, UINT ringCount) {
    mTitleTimer += dt;
    ++mTitleFrames;
    // A fast lunar capture can finish before the first interactive title update.
    const bool captureFrame = !mSettings.capturePath.empty() && mFrameNumber == mSettings.captureFrame;
    if (mTitleTimer < 0.25f && !captureFrame) return;

    const std::wstring cameraSpeed = mView == View::Free ? L" | vitesse " + FormatDistance(mCameraSpeed) + L"/s" : L"";
    wchar_t grassMode[80] = {};
    if (mHabitatTrial == HabitatTrial::ColdLandscape) {
        swprintf_s(grassMode, L" | toundra et versants %s (%s) | graine %u", mHabitatAfter ? L"B HABITATS" : L"A AVANT",
                   mTests.size() < 12 ? L"F12" : L"Ctrl+F12", mSettings.seed);
    } else if (mHabitatTrial == HabitatTrial::CanopyHandoff) {
        swprintf_s(grassMode,L" | raccord %s (%s) | %02d/%02d | graine %u",mHabitatAfter ? L"B BANQUE" : L"A INITIAL",
            mTests.size()<12 ? L"F12" : L"Ctrl+F12",PlanetYear::DayOfMonth(mYearDay),PlanetYear::Month(mYearDay),mSettings.seed);
    } else if (mHabitatTrial == HabitatTrial::TreeCycle) {
        swprintf_s(grassMode, L" | feuillage %s (%s) | %02d/%02d | graine %u", mHabitatAfter ? L"B SAISON" : L"A ANNUEL",
                   mTests.size() < 12 ? L"F12" : L"Ctrl+F12", PlanetYear::DayOfMonth(mYearDay), PlanetYear::Month(mYearDay), mSettings.seed);
    } else if (mHabitatTrial == HabitatTrial::Formations || mHabitatTrial == HabitatTrial::AnnualCycle) {
        const bool calendar = mHabitatTrial == HabitatTrial::AnnualCycle;
        swprintf_s(grassMode, L" | %s %s (%s) | %02d/%02d | graine %u",
                   calendar ? L"saisons" : L"biomes", mHabitatAfter ? (calendar ? L"B CYCLE" : L"B FORMATIONS") : L"A AVANT",
                   mTests.size() < 12 ? L"F12" : L"Ctrl+F12", PlanetYear::DayOfMonth(mYearDay), PlanetYear::Month(mYearDay), mSettings.seed);
    } else if (mHabitatTrial == HabitatTrial::WoodlandLayout) {
        swprintf_s(grassMode, L" | bosquets %s (%s) | graine %u", mHabitatAfter ? L"B TROUEES" : L"A ACTUEL",
                   mTests.size() < 12 ? L"F12" : L"Ctrl+F12", mSettings.seed);
    } else if (mHabitatTrial == HabitatTrial::ShingleSorting) {
        swprintf_s(grassMode, L" | galets %s (%s)", mHabitatAfter ? L"B TRIES" : L"A RELIEF INITIAL",
                   mTests.size() < 12 ? L"F12" : L"Ctrl+F12");
    } else if (mHabitatTrial != HabitatTrial::Off) {
        const wchar_t* subject = mHabitatTrial == HabitatTrial::Crowns ? L"couronnes" :
                                 mHabitatTrial == HabitatTrial::BankFilter ? L"berges" :
                                 mHabitatTrial == HabitatTrial::ShingleRelief ? L"galets" : L"plages";
        const wchar_t* after = mHabitatTrial == HabitatTrial::Crowns ? L"B CLIMAT" :
                               mHabitatTrial == HabitatTrial::BankFilter ? L"B FILTRE" :
                               mHabitatTrial == HabitatTrial::ShingleRelief ? L"B RELIEF" : L"B SEDIMENTS";
        swprintf_s(grassMode, L" | %s %s (%s)", subject, mHabitatAfter ? after :
                   (mHabitatTrial == HabitatTrial::ShingleRelief ? L"A PLATS" : L"A AVANT"),
                   mTests.size() < 12 ? L"F12" : L"Ctrl+F12");
    } else if (mBiomeReview != BiomeReview::Off) {
        swprintf_s(grassMode, L" | biomes %s (%s)", mBiomeReview == BiomeReview::Season ? L"B SAISONS" : L"A AVANT",
                   mTests.size() < 12 ? L"F12" : L"Ctrl+F12");
    } else if (mShoreReview != ShoreReview::Off) {
        const wchar_t* name = mShoreReview == ShoreReview::ActiveBeach ? L"B PLAGE" :
                              mShoreReview == ShoreReview::PreviousBeach ? L"A HABITATS" :
                              mShoreReview == ShoreReview::Habitat ? L"B HABITATS" : L"A AVANT";
        swprintf_s(grassMode, L" | rives %s (%s)", name,
                   mTests.size() < 12 ? L"F12" : L"Ctrl+F12");
    } else if (mGrassPalette != MeadowPalette::Off) {
        const wchar_t* name = mGrassPalette == MeadowPalette::Original ? L"A ORIGINE"
                            : mGrassPalette == MeadowPalette::Pigment ? L"B PIGMENT" : L"C FEUILLE";
        swprintf_s(grassMode, L" | herbe %s (%s)", name, mTests.size() < 12 ? L"F12" : L"Ctrl+F12");
    } else if (mGrassReview != GrassReview::Off)
        swprintf_s(grassMode, L" | herbe %s (%s)", mGrassReview == GrassReview::Surface ? L"TAPIS"
                   : mGrassReview == GrassReview::Meadow ? (mGrassSurfaceRoute ? L"AVANT" : L"PRAIRIE") : L"TOUFFES",
                   mTests.size() < 12 ? L"F12" : L"Ctrl+F12");
    const double gpuFrames = double(std::max(mTitleGpuFrames, 1u));
    wchar_t title[2048];
    swprintf_s(title, L"MyPlanetEngine%s | hauteur %s | sol %s | face \u00B1%s (k=%g) | %u anneaux%s"
        L" | GPU calcul %.1f ms (FFT %.2f, ecran %.1f), rendu %.2f ms (min %.2f), objets %.2f + %.2f ms | %.0f fps%s",
        grassMode, FormatDistance(clearance).c_str(), FormatDistance(mGroundHeight).c_str(), FormatDistance(halfWidth).c_str(),
        mFaceFactor, ringCount, cameraSpeed.c_str(), mComputeMs / gpuFrames, mOceanMs / gpuFrames, mScreenReliefMs / gpuFrames, mDrawMs / gpuFrames, mDrawMinMs, mObjectMs / gpuFrames,
        mObjectDrawMs / gpuFrames,
        mTitleTimer > 0.0f ? mTitleFrames / mTitleTimer : 0.0f, mWireframe ? L" | fil de fer" : L"");
    wchar_t cloudTimes[96];
    swprintf_s(cloudTimes, L" | vent %.1f m/s, mer %.1f m | nuages+air %.2f ms", Length(ClimateWindAt(mCamPos)), mSeaHeight, mCloudPassMs / gpuFrames);
    wcscat_s(title, cloudTimes);
    if (mMeshFrozen) wcscat_s(title, L" | MAILLAGE FIG\u00C9 (G)");
    if (mFaceted) wcscat_s(title, L" | facettes (R)");
    if (!TemporalAA()) wcscat_s(title, L" | sans lissage (T)");
    if (mView == View::Walk) {
        wchar_t walk[256];
        if (Driving()) {
            swprintf_s(walk,L" | Rover %+.1f km/h | Fl\u00e8ches : conduite | Espace : frein | Tab : vue | E : descendre",
                       mMoonCity.Rover(mDriver.vehicle).speed*3.6);
        } else if (mWeapon.Ready() && mWeaponState.IsEquipped()) {
            swprintf_s(walk,L" | marche %.2f m/s | pistolet EM %d/%d (clic G : tir, clic D : vis\u00e9e, R : recharger, molette/2/X : ranger) | E : interagir | 0 : %s le casque",
                       Length(mWalkVelocity), mWeaponState.ammo, EmPistol::MaxAmmo, mHelmetWorn?L"retirer":L"mettre");
        } else if (mWeapon.Ready()) {
            swprintf_s(walk,L" | marche %.2f m/s | molette/2 : pistolet EM | E : interagir | Maj : courir | Ctrl : accroupir | H : balancement | 0 : %s le casque",
                       Length(mWalkVelocity),mHelmetWorn?L"retirer":L"mettre");
        } else {
            swprintf_s(walk,L" | marche %.2f m/s | E : interagir | Maj : courir | Ctrl : accroupir | H : balancement | 0 : %s le casque",
                       Length(mWalkVelocity),mHelmetWorn?L"retirer":L"mettre");
        }
        wcscat_s(title,walk);
    } else if (mView != View::Free) {
        wchar_t lever[64] = L"neutre";
        if (mFlightPilot.holding)
            wcscpy_s(lever, L"stationnaire");
        else if (mFlightPilot.deceleration > 1.5)
            wcscpy_s(lever, L"freinage");
        else if (mThrottle >= FlightDynamics::FirstBurnNotch)
            wcscpy_s(lever, L"pouss\u00e9e continue");
        else if (mThrottle > 0.0)
            swprintf_s(lever, L"croisi\u00e8re %.0f m/s", FlightDynamics::CruiseSpeed(mThrottle));
        wchar_t ship[256];
        swprintf_s(ship, L" | %s : %s, %.0f m/s, verticale %+.1f m/s, chauffe %.0f %% (Tab) | molette %g (%s), Haut : pleine pouss\u00e9e, Maj : boost, X : frein et vol stationnaire",
            mShip.Profile().name, mView == View::Cockpit ? L"cockpit" : mView == View::Chase ? L"poursuite" : L"sans vaisseau",
            Length(mShipVelocity), Dot(mShipVelocity, SurfaceUp(mShipPos)), 100.0 * mFlightCues.heat,
            mThrottle, lever);
        wcscat_s(title, ship);
        if (mShip.HasTransportRig()) {
            const auto& p=mTransport.position;
            swprintf_s(ship,L" | P Commandes  L Atterrir/partir | 2 Ailes %.0f%%  3 Train %.0f%%  4 Frein %.0f%%  5 Rampe %.0f%%  | 6 Auto (%s)",
                p[0]*100,p[1]*100,p[2]*100,p[3]*100,mTransport.ManualMask()?L"manuel":L"auto");
            wcscat_s(title,ship);
        }
    } else if (!mSettings.Automated()) {
        const wchar_t* camera = mCameraMode == CameraMode::Horizon ? L" | Cam\u00e9ra horizon (D\u00e9but)"
            : mCameraMode == CameraMode::FixedAltitude ? L" | Cam\u00e9ra altitude fixe (D\u00e9but)"
            : L" | Cam\u00e9ra libre (D\u00e9but)";
        wcscat_s(title, camera);
        if (mCameraMode != CameraMode::Free) {
            if (mCameraBody == Celestial::Exolune) wcscat_s(title, L" Exolune");
            else {
                wchar_t target[32];
                const bool lunar = mCameraBody < int(Celestial::MoonCount);
                swprintf_s(target, L" %s %d", lunar ? L"Lune" : L"Plan\u00e8te",
                    lunar ? mCameraBody + 1 : mCameraBody - int(Celestial::MoonCount) + 1);
                wcscat_s(title, target);
            }
        }
    }
    // The camera as the command line takes it: altitude, latitude, longitude, pitch down, heading.
    const Vec3d up = Normalize(mCamPos);
    const double lat = std::atan2(up.y, std::hypot(up.x, up.z)), lon = std::atan2(up.z, up.x);
    const Vec3d east = { -std::sin(lon), 0.0, std::cos(lon) }, north = Cross(east, up);
    const double toDegrees = 180.0 / XM_PI;
    wchar_t position[96];
    swprintf_s(position, L" | position %.1f %.5f %.5f %.1f %.1f", Length(mCamPos) - PlanetRadius, lat * toDegrees,
        lon * toDegrees, -std::asin(std::min(std::max(Dot(mCamForward, up), -1.0), 1.0)) * toDegrees,
        std::atan2(Dot(mCamForward, east), Dot(mCamForward, north)) * toDegrees);
    wcscat_s(title, position);
    wchar_t clouds[160];
    swprintf_s(clouds, L" | nuages | %s (C) | N : nuages %s | B : silhouette | Espace : pause | V : x5 | 1 : \u00E9rosion %s",
        mCloudsReference ? L"R\u00E9f\u00E9rence" : L"\u00C9co", mCloudsOn ? L"oui" : L"non",
        mErosionMode == 2 ? L"compl\u00E8te" : mErosionMode == 1 ? L"ravines" : L"sans");
    wcscat_s(title, clouds);
    if (!mLabel.empty()) { wcscat_s(title, L" | "); wcscat_s(title, mLabel.c_str()); }
    wchar_t weather[96];
    swprintf_s(weather, L" | date %02d/%02d | meteo %.1f s %s x%.0f", PlanetYear::DayOfMonth(mYearDay), PlanetYear::Month(mYearDay), mWeatherTime, mWeatherPaused ? L"pause" : L"", mWeatherRate);
    wcscat_s(title, weather);
    if (!mTestLabel.empty()) {
        wchar_t conditions[224];
        swprintf_s(conditions, L" | champ %.1f deg, pluie %.0f %%, neige %.0f %%, surface %.0f %%, convection %.0f %%, feuilles %.0f %%, eclair %.0f %% | test : ",
            ViewFov(), 100*mWeatherVisuals.airborne.x, 100*mWeatherVisuals.snowState.x, 100*mWeatherVisuals.snowState.w,
            mCloudsOn && mWorldValid ? 100*mHabitat[5].z : 0.0f,
            100*mWeatherVisuals.airborne.y, 100*mWeatherVisuals.lightning.w);
        wcscat_s(title,conditions); wcscat_s(title,mTestLabel.c_str());
        if (mStory.Active()) wcscat_s(title,(L" ["+FlightComputer::Wide(mStory.stage)+L"]").c_str());
    }
    wchar_t display[128];
    swprintf_s(display,L" | %ux%u %s | VSync %s%s",mClientWidth,mClientHeight,
        mFullscreen ? L"plein ecran" : L"fenetre",mSettings.vsync ? L"oui" : L"non",
        !mSettings.vsync && mAllowTearing ? L" (tearing autorise)" : L"");
    wcscat_s(title,display);
    wchar_t tectonics[320];
    swprintf_s(tectonics, L" | tectonique %.0f ms, %.0f Mo, %u volcans en %.0f ms | climat %.0f ms, %.1f Mo | meteo %.0f ms | erosion %.0f ms (reseau %.0f, couloirs %.0f, carte %.0f), %.0f Mo",
        mTectonicMs, mTectonicMb, mVolcanoCount, mVolcanoMs, mClimateMs, mClimateMb, mWeatherMapMs, mErosionMs, mErosionBuildMs, mErosionCoursesMs,
        mErosionRiverMapMs, mErosionMb);
    wcscat_s(title, tectonics);
    if (!mGpuName.empty()) { wcscat_s(title,L" | "); wcscat_s(title,mGpuName.c_str()); }
    mTitle = title;
    // Report the selected rendering paths for the same interval as displayed FPS.
    if(!mSettings.Automated()){
        wchar_t paths[224];
        const auto pct=[&](UINT frames){return UINT(std::lround(100.*frames/std::max(1u,mTitleFrames)));};
        const double gpu=(mComputeMs+mDrawMs+mObjectMs+mObjectDrawMs)/gpuFrames;
        swprintf_s(paths,L" | GPU total %.2f ms | images : reprojection sol %u %%, ombre locale vaisseau %u %%, anneaux tries %u %%, HiZ %u %%, nuages temporels %u %%, synchro contacts %u %%",
            gpu,pct(mRenderPaths.terrain),pct(mRenderPaths.shipMask),pct(mRenderPaths.rings),
            pct(mRenderPaths.hiZ),pct(mRenderPaths.clouds),pct(mRenderPaths.contactSync));
        mTitle+=paths;
    }
    mRenderPaths={};
    if (mPlanetFoliage.Enabled()) {
        wchar_t timings[96];
        swprintf_s(timings, L" | arbres GPU tri %.2f ms, dessin %.2f ms", mFoliagePlaceMs, mFoliageDrawMs);
        mTitle += timings;
        mTitle += mPlanetFoliage.StatsText();
        wchar_t overflow[128];
        swprintf_s(overflow, L" | pertes tuiles %u, plantes %u/%u", mObjectStats[37], mObjectStats[38], mObjectStats[39]);
        mTitle += overflow;
    }
    const std::wstring full = mTitle + ObjectStatsText();
    SetWindowText(mhMainWnd, full.c_str());
    if (!mSettings.capturePath.empty()) { // for the benches: the title, UTF-8, at <capture>.txt
        char utf8[2048];
        const int length = WideCharToMultiByte(CP_UTF8, 0, full.c_str(), -1, utf8, sizeof(utf8), nullptr, nullptr);
        FILE* f = nullptr;
        if (length > 0 && _wfopen_s(&f, (mSettings.capturePath + L".txt").c_str(), L"wb") == 0 && f) {
            fwrite(utf8, 1, length - 1, f);
            fclose(f);
        }
    }
    mTitleTimer = 0.0f;
    mTitleFrames = 0;
    mTitleGpuFrames = 0;
    mComputeMs = mDrawMs = mObjectMs = mObjectDrawMs = mCloudPassMs = mOceanMs = 0.0;
    mScreenReliefMs = 0.0;
    mCloudPassLastMs = mGpuFrameLastMs = 0.0;
    mDrawMinMs = 1e9;
}

// The objects of the last frame, and the gap between their feet and the ground the mesh draws.
std::wstring D3DApp::ObjectStatsText() const {
    const UINT* s = mObjectStats;
    wchar_t text[512];
    swprintf_s(text, L" | objets %u pierres, %u touffes sur %u candidats | \u00E9cart au sol : moyen %.2f mm, sous un pied %.1f mm"
        L" (%.0f %% de l'enfouissement, %u flottent), dessus %.1f mm (%.0f %% du visible), %.2f px au plus"
        L" | plantes %u + %u lointaines, %u flottent, de %.2f px au plus | bois mort %u",
        s[DrawInstances], s[TuftInstances], s[Evaluated], s[Measured] ? 0.01 * s[GapSum] / s[Measured] : 0.0, 0.01 * s[GapBelow], 0.1 * s[FloatRatio],
        s[Floating], 0.01 * s[GapAbove], 0.1 * s[SinkRatio], 0.01 * s[GapPixels], s[PlantsPlaced], s[PlantsCoarse], s[PlantFloating], 0.01 * s[PlantGap], s[DeadwoodArguments + 1]);
    if (mGrassReview != GrassReview::Off) {
        wchar_t grass[128];
        const UINT blades = TUFT_BLADES * s[TuftInstances] + (mGrassReview == GrassReview::Surface
                            ? (MEADOW_GROUP_BLADES - 1u) * s[MEADOW_GROUPS_DRAWN] : 0u);
        swprintf_s(grass, L" | herbe %u triangles, %u/%u groupes repartis, %u brins",
            (s[TuftArguments] / 3u) * s[TuftInstances], s[MEADOW_GROUPS_DRAWN], MEADOW_GROUPS * s[TuftInstances], blades);
        return std::wstring(text) + grass;
    }
    return text;
}

D3D12_GPU_DESCRIPTOR_HANDLE D3DApp::GpuDescriptor(UINT index) const {
    const UINT size = md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);
    return CD3DX12_GPU_DESCRIPTOR_HANDLE(mSrvHeap->GetGPUDescriptorHandleForHeapStart(), index, size);
}

void D3DApp::SelectFrameSlot(UINT slot) {
    slot &= 1u;
    mCommandAllocator = mCommandAllocators[slot];
    mConstantBuffer = mConstantBuffers[slot];
    mDownwashBuffer = mDownwashBuffers[slot];
    mDownwashGpu = mDownwashGpuSlots[slot];
    mNadirConstantBuffer = mNadirConstantBuffers[slot];
    mNadirConstants = mNadirConstantSlots[slot];
    mCloudConstantBuffer = mCloudConstantBuffers[slot];
    mShipCloudConstantBuffer = mShipCloudConstantBuffers[slot];
    mShipCloudConstants = mShipCloudConstantSlots[slot];
    mWaterGuardFrame = mWaterGuardFrames[slot];
    mWaterGuardConstants = mWaterGuardConstantSlots[slot];
    mReadbackBuffer = mReadbackBuffers[slot];
    mObjectReadback = mObjectReadbacks[slot];
    mTimestampBuffer = mTimestampBuffers[slot];
    if (mWorldReadbacks[slot]) mWorldReadback = mWorldReadbacks[slot];
#if TERRAIN_FOLD_REVIEW
    mFoldGridBuffer = mFoldGridBuffers[slot];
    mFoldGrid = mFoldGridSlots[slot];
#endif
    if (mOcean) mOcean->SetFrameSlot(slot);
    mPlanetFoliage.SetFrameSlot(slot);
    mShip.SetFrameSlot(slot);
    mCity.SetFrameSlot(slot);
    mMoonCity.SetFrameSlot(slot);
    mCharacters.SetFrameSlot(slot);
    mWeapon.SetFrameSlot(slot);
    mEmBallistics.SetFrameSlot(slot);
    mEmVfx.SetFrameSlot(slot);
    mDome.SetFrameSlot(slot);
    mTrail.SetFrameSlot(slot);
}

void D3DApp::WaitForSlot(UINT slot) {
    slot &= 1u;
    if (!mSlots[slot].pending) return;
    if (mFence->GetCompletedValue() < mSlots[slot].fence) {
        mFence->SetEventOnCompletion(mSlots[slot].fence, mFenceEvent);
        WaitForSingleObject(mFenceEvent, INFINITE);
    }
}

void D3DApp::RetireSlot(UINT slot) {
    slot &= 1u;
    SlotMeta& meta = mSlots[slot];
    if (!meta.pending) return;
    meta.pending = false;
    if (meta.readNadir && meta.teleportGen == mTeleportGen) {
        FaceVertex* nadir = nullptr;
        CD3DX12_RANGE readRange(0, sizeof(FaceVertex));
        if (SUCCEEDED(mReadbackBuffers[slot]->Map(0, &readRange, reinterpret_cast<void**>(&nadir)))) {
            if (std::isfinite(nadir->elevation)) {
                mGroundHeight = std::max({0.0, (double)nadir->elevation, (double)nadir->water.w});
                mOceanElevation = nadir->elevation;
#if TERRAIN_FOLD_REVIEW
                mFoldRoughness = nadir->roughness;
#endif
            }
            CD3DX12_RANGE noWrite(0, 0);
            mReadbackBuffers[slot]->Unmap(0, &noWrite);
        }
    }
    if (meta.ranOcean && mOcean) mOcean->RetireSlot(slot);
    if (meta.worldPending) ReadWorldSound(slot);
    mEmBallistics.ReadGpuRays(slot, mPendingWeaponImpacts);
    ReadGpuTimes(slot);
    if (meta.plantSeq > mRetiredPlantSeq) mRetiredPlantSeq = meta.plantSeq;
    if (meta.ranFoliage) mPlanetFoliage.ReadStats(slot);
    else mPlanetFoliage.ClearStats();
    SumBatchTimes(meta);
}

void D3DApp::WaitForPreviousFrame() {
    const UINT other = 1 - mFrameSlot;
    if (mSlots[other].pending && (!mSlots[mFrameSlot].pending || mSlots[other].fence < mSlots[mFrameSlot].fence)) {
        WaitForSlot(other);
        RetireSlot(other);
    }
    if (mSlots[mFrameSlot].pending) {
        WaitForSlot(mFrameSlot);
        RetireSlot(mFrameSlot);
    }
    if (mSlots[other].pending) {
        WaitForSlot(other);
        RetireSlot(other);
    }
    mFenceValue++;
    mCommandQueue->Signal(mFence.Get(), mFenceValue);

    if (mFence->GetCompletedValue() < mFenceValue) {
        mFence->SetEventOnCompletion(mFenceValue, mFenceEvent);
        WaitForSingleObject(mFenceEvent, INFINITE);
    }

    if (mSwapChain) mFrameIndex = mSwapChain->GetCurrentBackBufferIndex();
}

LRESULT CALLBACK D3DApp::WindowProc(HWND hwnd, UINT msg, WPARAM wParam, LPARAM lParam) {
    D3DApp* app = nullptr;
    if (msg == WM_NCCREATE) {
        app = static_cast<D3DApp*>(reinterpret_cast<CREATESTRUCT*>(lParam)->lpCreateParams);
        SetWindowLongPtr(hwnd, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(app));
    }
    else {
        app = reinterpret_cast<D3DApp*>(GetWindowLongPtr(hwnd, GWLP_USERDATA));
    }

    if (app) return app->MsgProc(hwnd, msg, wParam, lParam);
    else return DefWindowProc(hwnd, msg, wParam, lParam);
}

LRESULT D3DApp::MsgProc(HWND hwnd, UINT msg, WPARAM wParam, LPARAM lParam) {
    if (msg == WM_COPYDATA) {
        std::string request;
        return lParam && mComputerLink.Request(*reinterpret_cast<const COPYDATASTRUCT*>(lParam), request)
            ? mComputerLink.Reply(ComputerRequest(request)) : 0;
    }
    // E is also the physical right-roll key. Resolve the seat action before
    // the computer can interpret the keydown as a manual flight override.
    if (msg==WM_KEYDOWN && wParam=='E' && !mComputerOpen && !mPauseOpen && mCine.empty() &&
        mView==View::Cockpit && V9PilotAvailable() && (mTransport.GroundLocked() || CanLeavePilot())) {
        if (!(lParam & (1u<<30))) ToggleWalking();
        return 0;
    }
    if (!mComputerOpen && !mSettings.Automated() && mCine.empty() && !mFlightTake.Connected()) {
        if (mPauseOpen && msg==WM_INPUT) return DefWindowProc(hwnd,msg,wParam,lParam);
        if (PauseInput(msg,wParam,lParam)) return 0;
    }
    if (ComputerInput(msg, wParam, lParam)) return 0;
    if (!mCine.empty() && (msg == WM_INPUT || (msg >= WM_KEYFIRST && msg <= WM_KEYLAST) ||
        (msg >= WM_MOUSEFIRST && msg <= WM_MOUSELAST))) return DefWindowProc(hwnd, msg, wParam, lParam);
    const bool walkWeaponInput = (mView == View::Walk) && !Driving() && mMouseHeld && !mSeated && mSeatBlend == 0.0
        && !mTransfer.active && !mPauseOpen && !mComputerOpen && mCine.empty() && !mSettings.Automated();
    switch (msg) {
    case WM_LBUTTONDOWN:
        if (walkWeaponInput && mWeapon.Ready() && (GetTickCount64() - mMouseHoldTick >= 60)) {
            mWeaponFireHeld = true;
            mWeaponFireQueued = true;
            return 0;
        }
        break;
    case WM_LBUTTONUP: {
        mWeaponFireHeld = false;
        break;
    }
    case WM_INPUT: { // raw mouse motion, for the ship's views
        RAWINPUT input;
        UINT size = sizeof(input);
        if (GetRawInputData(reinterpret_cast<HRAWINPUT>(lParam), RID_INPUT, &input, &size, sizeof(RAWINPUTHEADER)) != UINT(-1)
            && input.header.dwType == RIM_TYPEMOUSE && !(input.data.mouse.usFlags & MOUSE_MOVE_ABSOLUTE) && mMouseHeld) {
            mRawDx += input.data.mouse.lLastX;
            mRawDy += input.data.mouse.lLastY;
        }
        break;
    }
    case WM_ACTIVATE: // the mouse is let go when another window takes the focus, held again when it comes back
        HoldMouse(LOWORD(wParam) != WA_INACTIVE && mView != View::Free && !mPauseOpen);
        break;
    case WM_SYSKEYDOWN: // Alt held lets the cursor go, to reach the tests' palette; not the window menu's key
        if (wParam==VK_F10 && !(lParam & (1u<<29))) {
            if (!(lParam & (1u<<30)) && mTests.size()>9) GoToTest(9);
            return 0;
        }
        if (wParam==VK_RETURN && (lParam & (1u<<29)) && !(lParam & (1u<<30))) { ToggleFullscreen(); return 0; }
        if (wParam == VK_MENU) { HoldMouse(false); return 0; }
        break;
    case WM_SYSKEYUP:
        if (wParam == VK_F10) return 0;
        if (wParam == VK_MENU) { HoldMouse(!mPauseOpen && mView != View::Free && GetForegroundWindow() == hwnd); return 0; }
        break;
    case WM_SYSCOMMAND:
        if ((wParam & 0xfff0u)==SC_KEYMENU) return 0; // Alt releases the mouse; F10 belongs to the route, not a modal menu
        break;
    case WM_RBUTTONDOWN:
        if (mView == View::Walk) {
            if (walkWeaponInput && mWeaponState.IsEquipped()) mWeaponAdsHeld = true;
            return 0;
        }
        mLooking = true;
        mHeadFree = false;
        mLastMouse = { GET_X_LPARAM(lParam), GET_Y_LPARAM(lParam) };
        if (mView == View::Free) SetCapture(hwnd);
        return 0;
    case WM_RBUTTONUP:
        if (mView == View::Walk) {
            mWeaponAdsHeld = false;
            return 0;
        }
        mLooking = false;
        mHeadKept = true; // released, the head stays where it looks and the mouse flies again; R brings it back
        if (mView == View::Free) ReleaseCapture();
        return 0;
    case WM_MOUSEMOVE:
        if (mLooking && mView == View::Free) {
            const POINT p = { GET_X_LPARAM(lParam), GET_Y_LPARAM(lParam) };
            mMouseDx += p.x - mLastMouse.x;
            mMouseDy += p.y - mLastMouse.y;
            mLastMouse = p;
        }
        return 0;
    case WM_MOUSEWHEEL:
        if (mView == View::Walk) {
            if (walkWeaponInput && mWeapon.Ready() && GET_WHEEL_DELTA_WPARAM(wParam) != 0)
                mWeaponToggleQueued = true;
            return 0;
        }
        if (mView != View::Free) { // the ship's gas, notch by notch; it stays where it is left
            CancelComputer("manual_throttle");
            MoveShipThrottle(GET_WHEEL_DELTA_WPARAM(wParam) / double(WHEEL_DELTA));
            return 0;
        }
        mCameraSpeed *= std::pow(1.5, GET_WHEEL_DELTA_WPARAM(wParam) / double(WHEEL_DELTA)); // smooth wheels send small deltas
        mCameraSpeed = std::min(std::max(mCameraSpeed, 0.1), 300'000'000.0);
        return 0;
    case WM_KEYDOWN: {
        if (lParam & (1 << 30)) break; // ignore auto-repeat
        if (CabinFlight() && (wParam==VK_TAB || wParam==VK_BACK)) return 0;
        if (mTransfer.active && (wParam==VK_TAB || wParam==VK_BACK || wParam==VK_SPACE ||
                                 wParam=='7' || wParam==VK_NUMPAD7)) return 0;
        if ((wParam == VK_F5 || wParam == VK_F6) && (GetKeyState(VK_SHIFT) & 0x8000)) {
            mYearDay = PlanetYear::StepMonth(mYearDay, wParam == VK_F6 ? 1 : -1);
            mOrbitalSun = true;
            UpdateSeasonSun();
            mHistoryValid = mCloudHistoryValid = false;
            return 0;
        }
        if (wParam == VK_F12 && (mGrassReview != GrassReview::Off || mHabitatTrial == HabitatTrial::ColdLandscape)
            && (mTests.size() < 12 || (GetKeyState(VK_CONTROL) & 0x8000))) {
            if (mHabitatTrial != HabitatTrial::Off) {
                mHabitatAfter = !mHabitatAfter;
                if (mHabitatTrial == HabitatTrial::BankFilter)
                    mTerrainKept = mScreenKept = false;
                if (mHabitatTrial == HabitatTrial::CanopyHandoff)
                    mPlanetPlantPlacement.Reset();
                if (mHabitatTrial == HabitatTrial::Crowns || mHabitatTrial == HabitatTrial::WoodlandLayout
                    || mHabitatTrial == HabitatTrial::Formations || mHabitatTrial == HabitatTrial::ColdLandscape) {
                    mPlanetPlantPlacement.Reset();
                    mForestCache.Reset();
                }
            } else if (mBiomeReview != BiomeReview::Off) {
                mBiomeReview = mBiomeReview == BiomeReview::Season ? BiomeReview::Original : BiomeReview::Season;
            } else if (mShoreReview != ShoreReview::Off) {
                if (mShoreReview == ShoreReview::ActiveBeach || mShoreReview == ShoreReview::PreviousBeach)
                    mShoreReview = mShoreReview == ShoreReview::ActiveBeach ? ShoreReview::PreviousBeach : ShoreReview::ActiveBeach;
                else
                    mShoreReview = mShoreReview == ShoreReview::Habitat ? ShoreReview::Original : ShoreReview::Habitat;
                mPlanetPlantPlacement.Reset();
                mForestCache.Reset();
            } else if (mGrassPalette != MeadowPalette::Off) {
                mGrassPalette = mGrassPalette == MeadowPalette::Original ? MeadowPalette::Pigment
                              : mGrassPalette == MeadowPalette::Pigment ? MeadowPalette::Light : MeadowPalette::Original;
            } else {
                const auto before = mGrassSurfaceRoute ? GrassReview::Meadow : GrassReview::Tufts;
                const auto after = mGrassSurfaceRoute ? GrassReview::Surface : GrassReview::Meadow;
                mGrassReview = mGrassReview == after ? before : after;
            }
            mHistoryValid = false;
            return 0;
        }
        // A quick throttle tap can begin and end between two rendered frames.
        if (TransportInView() && (wParam == VK_UP || wParam == VK_DOWN || wParam == 'X'))
            FlightDynamics::SelectTransportPower(mTransport, FlightDynamics::DensityAtAltitude(Length(mShipPos) - PlanetRadius),
                                                wParam != VK_UP, mThrottle);
        if (wParam == VK_HOME && mView == View::Free) {
            mCameraMode = FlightFrame::NextCameraMode(mCameraMode);
            if (mCameraMode == CameraMode::Horizon) {
                mCameraBody = -1; // acquire the local horizon once, then keep it when changing to fixed altitude
                mHistoryValid = mCloudHistoryValid = false;
            }
        }
        const WPARAM equipmentKey = wParam>=VK_NUMPAD2 && wParam<=VK_NUMPAD6 ? wParam-VK_NUMPAD0+'0' : wParam;
        if ((wParam=='7' || wParam==VK_NUMPAD7) && mCabin.seat>=0 && (mSeated || mSeatBlend>0)) return 0;
        if (MissionKey(wParam)) return 0; // a mission's checklist takes or refuses its own commands first
        if (wParam=='L' && TransportInView()) {
            if (mComputerPilot.mode!=FlightComputer::Mode::Manual) CancelComputer("manual_control");
            else TransportLandingCommand();
            return 0;
        }
        if ((wParam == '2' || wParam == VK_NUMPAD2 || wParam == 'X') && walkWeaponInput && mWeapon.Ready()) {
            mWeaponToggleQueued = true;
            return 0;
        }
        if (mShip.HasTransportRig() && mView!=View::Free && mView!=View::Walk && equipmentKey>='2' && equipmentKey<='6') {
            if (equipmentKey=='6') {
                mTransport.Automatic();
                TransportNotice(L"Gestion automatique des \u00e9quipements r\u00e9tablie.");
            } else TransportToggle(static_cast<TransportEquipment::Part>(equipmentKey-'2'));
            return 0;
        }
        if ((wParam == '7' || wParam == VK_NUMPAD7) && mShip.HasTransportRig() && mTransport.GroundLocked()
            && mCharacters.HasSequence(Gameplay::SequenceId::ShuttleBoarding)
            && (TransportInView() || Length(mShipPos - mCamPos) < 250.0)) {
            TriggerSequence(Gameplay::SequenceId::ShuttleBoarding);
            return 0;
        }
        // Temporary manual test key, like 7: release the seated passengers once the shuttle is parked.
        if ((wParam == '8' || wParam == VK_NUMPAD8) && mShip.HasTransportRig() && mTransport.GroundLocked()
            && mGameplay.Active(Gameplay::SequenceId::ShuttleBoarding)) {
            TriggerSequence(Gameplay::SequenceId::ShuttleDisembark);
            return 0;
        }
        if (wParam == '9') for (TrafficFlight& flight : mTraffic) if (flight.keyed && flight.begun < 0) flight.begun = mTrafficClock;
        if (Driving() && wParam == VK_TAB) {
            ToggleRoverCamera();
            return 0;
        }
        if (Driving() && !mDriver.direction && wParam=='R') {
            mDriver.yaw=0; mDriver.pitch=-.255;
            return 0;
        }
        if (wParam == 'J' && !mComputerOpen) { ToggleWalking(true); return 0; } // direct debug access
        if (wParam == 'Y') ToggleAudio();
        if (wParam == VK_RETURN) RequestRadio();
        if (wParam == 'E' && mView == View::Walk && !mComputerOpen && UseWalkAction()) return 0;
        if (wParam == VK_SPACE && mView == View::Walk) mWalkJump = true;
        if (wParam == 'H' && mView == View::Walk) mWalkBob = !mWalkBob;
        if ((wParam=='0' || wParam==VK_NUMPAD0) && mView==View::Walk) { mHelmetWorn=!mHelmetWorn; return 0; }
        if (wParam == 'F') mWireframe = !mWireframe;
        if (wParam == 'G') mMeshFrozen = !mMeshFrozen; // diagnostic: the mesh stops following the camera
        if (wParam == 'R' && mView == View::Free) mFaceted = !mFaceted; // compare with the faceted shading
        if (wParam == 'R' && mView != View::Free) {
            if(mTransfer.active){mTransfer.targetYaw=mTransfer.targetPitch=0; return 0;}
            if (mView == View::Walk) {
                if (walkWeaponInput && mWeaponState.IsEquipped()) mWeaponReloadQueued = true;
                return 0;
            }
            mPilotGrip.glance=false;
            mHeadFree = mHeadKept = false;
            if (mComputerPilot.mode != FlightComputer::Mode::Manual) {
                mRawDx = mRawDy = mHeadYaw = 0;
                mHeadPitch = RestingHeadPitch();
            }
        }
        if (wParam == 'T') mTaa = !mTaa;
        if (wParam == 'H' && mView == View::Free) // compare the trees' fade at the impostor-mesh relay with the hard switch;
            mFoliageFade = !mFoliageFade;          // in the ship's views H is the head's
        if (wParam == 'B') { // the ground's view under the clouds: their silhouette
            mDiagnosticView = mDiagnosticView > 0.5f ? 0.0f : 14.0f;
            mHistoryValid = false;
        }
        if (wParam == VK_SPACE && mView == View::Free) mWeatherPaused = !mWeatherPaused; // the ship climbs
        if (wParam == 'H' && mView != View::Free && mView != View::Walk) { // the mouse to the head and back; the head then stays put
            mHeadFree = !mHeadFree;
            mHeadKept = !mHeadFree;
        }
        if (wParam == 'U') mHud = !mHud; // the green head-up display
        if (wParam == 'I') {
            if (GetKeyState(VK_SHIFT) & 0x8000) mShowFps = !mShowFps;
            else mCoordinates = !mCoordinates;
        }
        if (wParam == 'M' && mView != View::Free) { // the cursor to Windows and back, for a screenshot
            mMouseFree = !mMouseFree;
            HoldMouse(GetForegroundWindow() == hwnd);
        }
        if (wParam == 'V') mWeatherRate = mWeatherRate == 1.0 ? 5.0 : 1.0;
        if (wParam == 'N') mCloudsOn = !mCloudsOn;
        if (wParam == '1') { // the erosion shown, to compare in flight: full, ravines only, none. The mesh's kept vertices,
            // keyed on the view (TerrainInputs), and the plants' kept ground are computed afresh: kept, they showed the
            // previous erosion up close, where only the per-pixel water followed the switch.
            mErosionMode = (mErosionMode + 2u) % 3u;
            mTerrainKept = false;
            mPlanetPlantPlacement.Reset();
            mPlanetFoliageSamples.clear();
            mHistoryValid = false;
        }
        if (wParam == 'C') mCloudsReference = !mCloudsReference;
        if (wParam == 'K' && !mComputerOpen && ToggleNearestPadDome()) return 0;
        if (wParam == 'K' || wParam == VK_SUBTRACT) mFaceFactor = std::max(mFaceFactor / 2.0, 0.25);
        if (wParam == 'L' || wParam == VK_ADD) mFaceFactor = std::min(mFaceFactor * 2.0, 64.0);
        if (wParam >= VK_F1 && wParam <= VK_F12 && size_t(wParam - VK_F1) < mTests.size()) GoToTest(wParam - VK_F1);
        if (V9RecallActive() && (wParam==VK_TAB || wParam==VK_BACK))return 0;
        if (wParam == VK_TAB && mShip.Ready()) // the cockpit, the chase view, the ship hidden
            SetView(mView == View::Cockpit ? View::Chase : mView == View::Chase ? View::Bare
                : mShip.Profile().cockpit ? View::Cockpit : View::Chase);
        if (wParam == VK_BACK && mShip.Ready()) // independent free camera and back to the cockpit
            SetView(mView == View::Free ? (mShip.Profile().cockpit ? View::Cockpit : View::Chase) : View::Free);
        }
        return 0;
    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProc(hwnd, msg, wParam, lParam);
}

void D3DApp::TriggerSequence(Gameplay::SequenceId id) {
    if (!mCharacters.HasSequence(id)) return;
    mGameplay.Trigger(id, true);
    mCharacters.ResetSequence(id);
    if (id == Gameplay::SequenceId::ShuttleBoarding) mGameplay.Stop(Gameplay::SequenceId::ShuttleDisembark);
    if (mShip.HasTransportRig()
        && mTransport.phase == TransportEquipment::Phase::Parked) {
        mTransport.manual[TransportEquipment::Hatch] = -1;
    }
    if (TransportInView())
        TransportNotice(id == Gameplay::SequenceId::ShuttleDisembark
            ? L"S\u00e9quence d\u00e9clench\u00e9e : d\u00e9barquement navette."
            : L"S\u00e9quence d\u00e9clench\u00e9e : embarquement navette.");
    ++mUiRevision;
}

// The bank's parking anchor in the world: the apron under the shuttle, the parked nose, the apron above the sea (m).
void D3DApp::SpaceportPark(Vec3d& ground, Vec3d& flatFwd, double& surfZ) const {
    double parkX = -198.0, parkY = -724.0, parkZ = 561.01, parkYaw = 0.78539816;
    const auto anchor = mCharacters.SequenceOrigin(Gameplay::SequenceId::ShuttleBoarding);
    if (anchor.valid) {
        parkX = anchor.x;
        parkY = anchor.y;
        parkZ = anchor.z;
        parkYaw = anchor.yaw;
    }
    const double latDeg = mCity.Ready() ? mCity.Latitude() : -11.00368;
    const double lonDeg = mCity.Ready() ? mCity.Longitude() : 63.67910;
    const double lat = latDeg * XM_PI / 180.0, lon = lonDeg * XM_PI / 180.0;
    const Vec3d up = { std::cos(lat) * std::cos(lon), std::sin(lat), std::cos(lat) * std::sin(lon) };
    const Vec3d east = { -std::sin(lon), 0.0, std::cos(lon) };
    const Vec3d north = { -std::sin(lat) * std::cos(lon), std::cos(lat), -std::sin(lat) * std::sin(lon) };
    surfZ = parkZ;
    if (mCity.Ready()) {
        double sampled = parkZ;
        if (mCity.Surface(parkX, parkY, parkZ, sampled) && std::abs(sampled - parkZ) < 3.0)
            surfZ = sampled;
        else {
            // Outside the apron mesh, the graded pad is the walkable surface.
            const double grade=mCity.Grade(parkX,parkY,parkZ);
            if(std::abs(grade-parkZ)<.5)surfZ=grade;
        }
    }
    const double R = PlanetRadius;
    const double u = (parkX * parkX + parkY * parkY) / (R * R);
    const Vec3d bent = { parkX * (1.0 + surfZ / R - 0.5 * u), parkY * (1.0 + surfZ / R - 0.5 * u), surfZ - 0.5 * u * (R + surfZ) };
    ground = up * R + east * bent.x + north * bent.y + up * bent.z;
    flatFwd = east * std::cos(parkYaw) + north * std::sin(parkYaw);
}

void D3DApp::ParkTransportAtSpaceport(bool resetHatch) {
    if (!mShip.HasTransportRig()) return;
    Vec3d ground = {}, flatFwd = {};
    double surfZ = 0;
    SpaceportPark(ground, flatFwd, surfZ);
    ParkTransport(ground, Normalize(ground), flatFwd, resetHatch);
    mTransportGroundKnown = true;
    mTransportGround = surfZ;
    mGroundHeight = surfZ;
}

// The transport at rest on `ground`, gear down and engines off, on any body.
void D3DApp::ParkTransport(Vec3d ground, Vec3d localUp, Vec3d flatFwd, bool resetHatch) {
    mCabin={};
    mTransfer={};
    mShip.ResetSurfaceWeather();
    mShipUp = localUp;
    mShipForward = flatFwd;
    FlightFrame::Orthonormalize(mShipForward, mShipUp);
    mShipPos = ground + mShipUp * TransportEquipment::PadDepth;
    mShipVelocity = mShipRate = mHeadSway = mHeadSwayRate = mEyeSpin = {};
    mShipContactImpulse = {};
    mFlightCues = {};
    mFlightPilot = {};
    mFlightLoads = {};
    mThrottle = mThrottleLever = 0.0;
    mPlume = 0.0;
    for (double& jet : mJets) jet = 0.0;
    mTransportExhaust = {};

    mTransport = {};
    mTransport.SetPhase(TransportEquipment::Phase::Parked);
    mTransport.initialized = true;
    mTransport.position[TransportEquipment::Gear] = 1.0;
    mTransport.position[TransportEquipment::Hatch] = resetHatch ? 0.0 : 1.0;
    mTransport.parkedTime = resetHatch ? 0.0 : 5.0;
    mPrevShipPos = mShipPos;
    mPrevShipForward = mShipForward;
    mPrevShipUp = mShipUp;
    mHistoryValid = false;
}

namespace {
    double Clamp01(double v) { return std::min(std::max(v, 0.0), 1.0); }
    double SmoothstepD(double e0, double e1, double x) {
        const double t = Clamp01((x - e0) / std::max(e1 - e0, 1e-9));
        return t * t * (3.0 - 2.0 * t);
    }
    std::string ReadSmallUtf8File(const std::wstring& path) {
        std::ifstream f(path.c_str(), std::ios::binary);
        if (!f) return {};
        return std::string((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    }
    // Extract every leaf JSON object `{ ... }` (containing no nested `{`) while respecting string literals.
    std::vector<std::string> ExtractLeafJsonObjects(const std::string& json) {
        std::vector<std::string> out;
        std::vector<size_t> openPos;
        std::vector<bool> hasChild;
        bool inStr = false, esc = false;
        for (size_t i = 0; i < json.size(); ++i) {
            const char c = json[i];
            if (inStr) {
                if (esc) esc = false;
                else if (c == '\\') esc = true;
                else if (c == '"') inStr = false;
                continue;
            }
            if (c == '"') { inStr = true; continue; }
            if (c == '{') {
                if (!hasChild.empty()) hasChild.back() = true;
                openPos.push_back(i);
                hasChild.push_back(false);
            } else if (c == '}' && !openPos.empty()) {
                const size_t start = openPos.back();
                const bool child = hasChild.back();
                openPos.pop_back();
                hasChild.pop_back();
                if (!child) out.push_back(json.substr(start, i - start + 1));
            }
        }
        return out;
    }
    size_t FindJsonKey(const std::string& obj, const char* key) {
        const std::string quoted = std::string("\"") + key + "\"";
        size_t pos = 0;
        while ((pos = obj.find(quoted, pos)) != std::string::npos) {
            size_t after = pos + quoted.size();
            while (after < obj.size() && (obj[after] == ' ' || obj[after] == '\t' || obj[after] == '\r' || obj[after] == '\n')) ++after;
            if (after < obj.size() && obj[after] == ':') {
                ++after;
                while (after < obj.size() && (obj[after] == ' ' || obj[after] == '\t' || obj[after] == '\r' || obj[after] == '\n')) ++after;
                return after;
            }
            pos += quoted.size();
        }
        return std::string::npos;
    }
    bool ParseJsonDouble(const std::string& obj, const char* key, double& out) {
        const size_t at = FindJsonKey(obj, key);
        if (at == std::string::npos) return false;
        char* end = nullptr;
        const double val = std::strtod(obj.c_str() + at, &end);
        if (end == obj.c_str() + at || !std::isfinite(val)) return false;
        out = val;
        return true;
    }
    bool ParseJsonString(const std::string& obj, const char* key, std::string& out) {
        const size_t at = FindJsonKey(obj, key);
        if (at == std::string::npos || at >= obj.size() || obj[at] != '"') return false;
        std::string s;
        for (size_t i = at + 1; i < obj.size(); ++i) {
            const char c = obj[i];
            if (c == '\\' && i + 1 < obj.size()) { s.push_back(obj[++i]); continue; }
            if (c == '"') { out = s; return true; }
            s.push_back(c);
        }
        return false;
    }
    bool ParseJsonVec3(const std::string& obj, const char* key, double out[3]) {
        const size_t at = FindJsonKey(obj, key);
        if (at == std::string::npos || at >= obj.size() || obj[at] != '[') return false;
        const char* p = obj.c_str() + at + 1;
        for (int i = 0; i < 3; ++i) {
            while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n' || *p == ',') ++p;
            char* end = nullptr;
            const double val = std::strtod(p, &end);
            if (end == p || !std::isfinite(val)) return false;
            out[i] = val;
            p = end;
        }
        return true;
    }
    void ComputePadDefaultConsole(double x, double y, double deckZ, double padYawDeg, double out[3]) {
        // Synced with lunar_landing_pad v2 exterior EVA Pad-Ops console: local (+16.60, -4.20, +1.45 above base).
        const double rad = padYawDeg * XM_PI / 180.0;
        const double c = std::cos(rad), s = std::sin(rad);
        const double lx = 16.60, ly = -4.20;
        out[0] = x + lx * c - ly * s;
        out[1] = y + lx * s + ly * c;
        out[2] = deckZ - 2.4823 + 1.45;
    }
    std::wstring Utf8ToWideSmall(const std::string& s) {
        if (s.empty()) return {};
        wchar_t buf[128] = {};
        const int n = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), int(s.size()), buf, 127);
        return n > 0 ? std::wstring(buf, size_t(n)) : std::wstring{};
    }
}

void D3DApp::LoadMoonDomes(const std::wstring& moonBankFolder) {
    mDomes.clear();
    mDomeEnvOverride = -1.0;
    for (UINT i = 0; i < Dome::Count; ++i) mDomeEnvValues[i] = -1.0;

    // Optional deterministic capture override: MYPLANETENGINE_DOME_OPEN=<0..1> (or ;-separated per dome).
    {
        char openEnv[128] = {};
        if (GetEnvironmentVariableA("MYPLANETENGINE_DOME_OPEN", openEnv, sizeof(openEnv)) > 0) {
            if (std::strchr(openEnv, ';')) {
                UINT idx = 0;
                for (const char* at = openEnv; at && idx < Dome::Count; at = std::strchr(at, ';') ? std::strchr(at, ';') + 1 : nullptr, ++idx) {
                    char* end = nullptr;
                    const double v = std::strtod(at, &end);
                    if (end != at && std::isfinite(v)) mDomeEnvValues[idx] = Clamp01(v);
                }
            } else {
                char* end = nullptr;
                const double v = std::strtod(openEnv, &end);
                if (end != openEnv && std::isfinite(v)) mDomeEnvOverride = Clamp01(v);
            }
        }
    }

    auto finalizeDome = [&](PadDome& dome, size_t index) {
        if (dome.name.empty()) dome.name = L"Pad " + std::to_wstring(index);
        if (!dome.hasConsole) {
            ComputePadDefaultConsole(dome.spec[0], dome.spec[1], dome.spec[2], dome.padYawDeg, dome.console);
            dome.hasConsole = true;
        }
        double initOpen = dome.spec[5] > 0.5 ? 1.0 : 0.0;
        if (dome.spec[5] > 0.0 && dome.spec[5] < 1.0) initOpen = Clamp01(dome.spec[5]);
        if (mDomeEnvOverride >= 0.0) initOpen = mDomeEnvOverride;
        else if (index < Dome::Count && mDomeEnvValues[index] >= 0.0) initOpen = mDomeEnvValues[index];
        dome.open = dome.target = initOpen;
        dome.soundVented = initOpen > 0.02;
    };

    // Priority 1: explicit MYPLANETENGINE_DOME override ("x y deck_z radius axis_deg initial_open;...").
    char spec[512] = {};
    if (GetEnvironmentVariableA("MYPLANETENGINE_DOME", spec, sizeof(spec)) > 0) {
        for (const char* at = spec; at && mDomes.size() < Dome::Count; at = std::strchr(at, ';') ? std::strchr(at, ';') + 1 : nullptr) {
            PadDome dome;
            if (sscanf_s(at, "%lf %lf %lf %lf %lf %lf", &dome.spec[0], &dome.spec[1], &dome.spec[2],
                         &dome.spec[3], &dome.spec[4], &dome.spec[5]) < 5) break;
            dome.footAboveDeck = DomeFootAboveDeck;
            dome.padYawDeg = dome.spec[4] + 90.0;
            finalizeDome(dome, mDomes.size());
            mDomes.push_back(dome);
        }
        return;
    }

    if (moonBankFolder.empty()) return;

    // Priority 2: native <moonBankDir>/domes.json emitted by the lunar base cooker.
    const std::wstring domesPath = moonBankFolder + L"\\domes.json";
    if (GetFileAttributesW(domesPath.c_str()) != INVALID_FILE_ATTRIBUTES) {
        const std::string text = ReadSmallUtf8File(domesPath);
        const std::vector<std::string> objs = ExtractLeafJsonObjects(text);
        for (size_t i = 0; i < objs.size() && mDomes.size() < Dome::Count; ++i) {
            const std::string& obj = objs[i];
            PadDome dome;
            if (!ParseJsonDouble(obj, "x", dome.spec[0]) ||
                !ParseJsonDouble(obj, "y", dome.spec[1]) ||
                !ParseJsonDouble(obj, "deck_z", dome.spec[2])) continue;
            dome.spec[3] = 14.35;
            dome.spec[4] = 0.0;
            dome.spec[5] = 0.0;
            ParseJsonDouble(obj, "radius", dome.spec[3]);
            ParseJsonDouble(obj, "axis_deg", dome.spec[4]);
            ParseJsonDouble(obj, "initial_open", dome.spec[5]);
            dome.footAboveDeck = DomeFootAboveDeck;
            ParseJsonDouble(obj, "foot_above_deck", dome.footAboveDeck);
            dome.padYawDeg = dome.spec[4] + 90.0;
            ParseJsonDouble(obj, "pad_yaw_deg", dome.padYawDeg);
            std::string nameUtf8;
            if (ParseJsonString(obj, "name", nameUtf8)) dome.name = Utf8ToWideSmall(nameUtf8);
            double cx = 0.0, cy = 0.0, cz = 0.0;
            if (ParseJsonVec3(obj, "console", dome.console)) {
                dome.hasConsole = true;
            } else if (ParseJsonDouble(obj, "console_x", cx) && ParseJsonDouble(obj, "console_y", cy)) {
                cz = dome.spec[2] - 2.4823 + 1.45;
                ParseJsonDouble(obj, "console_z", cz);
                dome.console[0] = cx; dome.console[1] = cy; dome.console[2] = cz;
                dome.hasConsole = true;
            }
            finalizeDome(dome, mDomes.size());
            mDomes.push_back(dome);
        }
        if (!mDomes.empty()) return;
    }

    // Priority 3: clean fallback reading lunar_landing_pad instances from <moonBankDir>/layout.json (works on shipped bank too).
    const std::wstring layoutPath = moonBankFolder + L"\\layout.json";
    if (GetFileAttributesW(layoutPath.c_str()) != INVALID_FILE_ATTRIBUTES) {
        const std::string text = ReadSmallUtf8File(layoutPath);
        const std::vector<std::string> objs = ExtractLeafJsonObjects(text);
        for (size_t i = 0; i < objs.size() && mDomes.size() < Dome::Count; ++i) {
            const std::string& obj = objs[i];
            std::string id;
            if (!ParseJsonString(obj, "id", id) || id != "lunar_landing_pad") continue;
            double pos[3] = {};
            if (!ParseJsonVec3(obj, "position", pos)) continue;
            double yawRad = XM_PI * 0.5;
            ParseJsonDouble(obj, "yaw", yawRad);
            PadDome dome;
            dome.spec[0] = pos[0];
            dome.spec[1] = pos[1];
            dome.spec[2] = pos[2] + 4.563 * 0.544; // exact DECK_FRACTION = 0.544 (2.4823 m above pad base)
            dome.spec[3] = 14.35;
            dome.padYawDeg = yawRad * 180.0 / XM_PI;
            dome.spec[4] = dome.padYawDeg - 90.0; // bearing drums on pad +-Y flanks (world +-X for yaw=90 deg)
            dome.spec[5] = mDomes.empty() ? 0.0 : 1.0; // Pad 0/1 closed & pressurised, second pad open for variety
            dome.footAboveDeck = DomeFootAboveDeck;
            finalizeDome(dome, mDomes.size());
            mDomes.push_back(dome);
        }
    }
}

void D3DApp::ShowDomeNotice(const wchar_t* notice) {
    if (!notice) return;
    mDomeNotice = notice;
    mDomeNoticeUntil = mClock + 5.0;
    if (TransportInView()) TransportNotice(notice);
    else ++mUiRevision;
}

bool D3DApp::TogglePadDome(size_t index) {
    if (index >= mDomes.size() || !mDomes[index].drawn) return false;
    PadDome& pad = mDomes[index];
    const bool opening = pad.target < 0.5;
    pad.target = opening ? 1.0 : 0.0;
    pad.manualOverride = true;
    pad.held = !opening && pad.held;
    mDomeTestOverride = -1.0;
    ShowDomeNotice(opening
        ? L"Verri\u00e8re du pad \u00b7 Ouverture\u2026"
        : L"Verri\u00e8re du pad \u00b7 Fermeture et pressurisation\u2026");
    if (mAudioReady && (!mSettings.Automated() || mFlightAudio)) {
        const double at[] = { pad.worldCentre.x, pad.worldCentre.y, pad.worldCentre.z };
        const double dist = Length(mCamPos - pad.worldCentre);
        const float airC = (mView == View::Cockpit && dist < 45.0) ? 0.85f
            : (dist < pad.spec[3] + 1.5 ? float(Clamp01(1.0 - pad.open / 0.35)) : 0.0f);
        const float structC = std::max(0.55f, float(Clamp01(1.0 - dist / 60.0)));
        mAudio.DomeCue(DomeCueKind::Warning, at, airC, structC, 0.95f);
        pad.soundMoving = true;
    }
    return true;
}

bool D3DApp::ToggleNearestPadDome() {
    if (mDomes.empty()) return false;
    size_t best = mDomes.size();
    double bestScore = 1e9;
    const Vec3d fwd = Normalize(mCamForward);
    for (size_t i = 0; i < mDomes.size(); ++i) {
        if (!mDomes[i].drawn) continue;
        const Vec3d delta = mDomes[i].worldCentre - mCamPos;
        const double dist = Length(delta);
        if (dist > 650.0) continue;
        // Prefer the dome closest to the player's gaze when looking out from the 28 m control tower.
        const double align = dist > 1.0 ? Clamp01(Dot(delta * (1.0 / dist), fwd)) : 1.0;
        const double score = dist * (1.25 - 0.55 * align);
        if (score < bestScore) { bestScore = score; best = i; }
    }
    if (best >= mDomes.size()) return false;
    return TogglePadDome(best);
}

bool D3DApp::TriggerDomeForTakeoff() {
    if (mDomes.empty() || !mShip.Ready() || !mShip.HasTransportRig()) return false;
    for (size_t i = 0; i < mDomes.size(); ++i) {
        PadDome& pad = mDomes[i];
        Vec3d deck, east, north, up;
        if (!CityPoint(int(MoonCityBody), pad.spec[0], pad.spec[1], pad.spec[2], deck, east, north, up)) continue;
        if (Length(mShipPos - deck) < pad.spec[3] + 2.0) {
            if (pad.open < 0.99) {
                pad.target = 1.0;
                pad.manualOverride = false;
                pad.held = false;
            }
            if (pad.open < 0.85) {
                ShowDomeNotice(L"Verri\u00e8re du pad \u00b7 D\u00e9pressurisation et ouverture avant d\u00e9collage\u2026");
                return true;
            }
        }
    }
    return false;
}

bool D3DApp::DomeBlockingTakeoff() {
    if (mDomes.empty() || !mShip.Ready() || !mShip.HasTransportRig()) return false;
    for (size_t i = 0; i < mDomes.size(); ++i) {
        PadDome& pad = mDomes[i];
        Vec3d deck, east, north, up;
        if (!CityPoint(int(MoonCityBody), pad.spec[0], pad.spec[1], pad.spec[2], deck, east, north, up)) continue;
        if (Length(mShipPos - deck) < pad.spec[3] + 2.0) {
            if (pad.open < 0.88) {
                pad.target = 1.0;
                pad.manualOverride = false;
                pad.held = false;
                if (mClock + 1.0 > mTransportNoticeUntil)
                    ShowDomeNotice(L"Verri\u00e8re du pad \u00b7 D\u00e9pressurisation et ouverture avant d\u00e9collage\u2026");
                return true;
            }
        }
    }
    return false;
}

void D3DApp::UpdateMoonDomes(float dt, const Vec3d& faceX, const Vec3d& faceY, const Vec3d& faceZ, const Vec3d& sun, double flux) {
    auto toLocal = [&](const Vec3d& p) { return XMVectorSet(float(Dot(p, faceX)), float(Dot(p, faceY)), float(Dot(p, faceZ)), 0.0f); };
    mWeaponDomeTargets.clear();
    const bool audioLive = mAudioReady && (!mSettings.Automated() || mFlightAudio);

    for (size_t i = 0; i < mDomes.size() && i < Dome::Count; ++i) {
        PadDome& pad = mDomes[i];
        Vec3d deck, east, north, up;
        const bool valid=CityPoint(int(MoonCityBody),pad.spec[0],pad.spec[1],pad.spec[2],deck,east,north,up);
        pad.drawn=valid && Length(deck-mCamPos)<6000.;
        // A departure can be on another moon. Its door still needs a clock.
        const bool ferry=valid && V9RecallActive() && mRecall.flight.stage!=V9Recall::Stage::Parked &&
            (Length(mShipPos-deck)<pad.spec[3]+2. || (mRecall.body==int(MoonCityBody) &&
             Length(deck-SurfaceCentre(deck)-mRecall.deck)<pad.spec[3]));
        if (!pad.drawn && !ferry) { pad.velocity = 0.0; continue; }

        pad.worldCentre = deck + up * pad.footAboveDeck;
        Vec3d conPt, ce, cn, cu;
        if (CityPoint(int(MoonCityBody), pad.console[0], pad.console[1], pad.console[2], conPt, ce, cn, cu))
            pad.worldConsole = conPt;
        else
            pad.worldConsole = deck;

        // Check deterministic test/env capture override first.
        double forced = -1.0;
        if (mDomeTestOverride >= 0.0) forced = mDomeTestOverride;
        else if (mDomeEnvOverride >= 0.0) forced = mDomeEnvOverride;
        else if (mDomeEnvValues[i] >= 0.0) forced = mDomeEnvValues[i];

        const double prevOpen = pad.open;
        double motionDir = 0.0;
        if (forced >= 0.0) {
            pad.open = pad.target = forced;
            pad.velocity = 0.0;
            // For intermediate deterministic capture frames (e.g. 0.35 / 0.70), display active opening VFX/LEDs.
            motionDir = (forced > 0.005 && forced < 0.995) ? 1.0 : 0.0;
        } else {
            const bool shipReady = mShip.Ready() && mShip.HasTransportRig();
            const double shipDist = shipReady ? Length(mShipPos - deck) : 1e9;
            const bool under = shipReady && shipDist < pad.spec[3] + 2.0;
            const double hatch = mTransport.position[TransportEquipment::Hatch];

            // 1. Auto-open on shuttle approach (< 260 m, airborne & slow/gear down/approaching).
            if (shipReady && !mTransport.GroundLocked() && shipDist < 260.0
                && (mTransport.phase == TransportEquipment::Phase::Approach
                    || mTransport.position[TransportEquipment::Gear] > 0.25
                    || Length(mShipVelocity) < 45.0)) {
                if (!pad.manualOverride) {
                    pad.target = 1.0;
                    pad.approachOpened = true;
                    pad.held = false;
                }
            }
            // 2. Parked under dome: auto-close & pressurise when hatch opens; auto-open when hatch seals or liftoff commanded!
            if (under && mTransport.phase == TransportEquipment::Phase::Parked) {
                if (hatch > 0.5) {
                    pad.held = true;
                    pad.approachOpened = false;
                    if (!pad.manualOverride) pad.target = 0.0;
                } else if (pad.held && hatch <= 0.02) {
                    pad.manualOverride = false;
                    pad.target = 1.0;
                }
            } else if (under && (mTransport.phase == TransportEquipment::Phase::Closing || mTransport.phase == TransportEquipment::Phase::Takeoff)) {
                pad.manualOverride = false;
                pad.held = false;
                pad.target = 1.0;
            } else if (pad.held && !under) {
                pad.target = 1.0;
                if (shipDist > 40.0) pad.held = false;
            }
            if (!under && shipDist > 300.0) {
                pad.approachOpened = false;
                pad.manualOverride = false;
            }
            // 3. Twin AI traffic shuttle compatibility.
            if (!under && !pad.held && !pad.manualOverride && mTwinDrawn && Length(mTwinPos - deck) < pad.spec[3] + 2.0) {
                pad.target = mTwinFlying ? 1.0 : 0.0;
            }

            // Smooth 7.0 s hydraulic travel toward target.
            if(ferry)pad.target=1.;
            const double step = double(dt) / Dome::OpenSeconds;
            if (pad.open < pad.target)      pad.open = std::min(pad.target, pad.open + step);
            else if (pad.open > pad.target) pad.open = std::max(pad.target, pad.open - step);

            const double delta = pad.open - prevOpen;
            pad.velocity = dt > 1e-6f ? delta / double(dt) : 0.0;
            motionDir = delta > 1e-6 ? 1.0 : delta < -1e-6 ? -1.0 : 0.0;

            // Spatialized mechanical & pneumatic audio cues (pressurised air vs vacuum structure-borne coupling).
            const bool nowMoving = std::abs(motionDir) > 0.5;
            if (audioLive) {
                const double dist = Length(mCamPos - pad.worldCentre);
                const bool inside = dist < pad.spec[3] + 1.5 && Dot(mCamPos - deck, up) > -1.2;
                const float domePressure = float(Clamp01(1.0 - pad.open / 0.34));
                const float airC = (mView == View::Cockpit && dist < 45.0) ? 0.85f
                    : (inside ? domePressure : 0.0f);
                const float structC = float(Clamp01(1.0 - dist / 46.0));
                const double at[] = { pad.worldCentre.x, pad.worldCentre.y, pad.worldCentre.z };

                if (nowMoving && !pad.soundMoving && dist < 240.0) {
                    mAudio.DomeCue(DomeCueKind::Warning, at, airC, std::max(structC, inside ? 0.45f : 0.0f));
                }
                if (motionDir > 0.5 && pad.open >= 0.008 && pad.open < 0.25 && !pad.soundVented && dist < 160.0) {
                    mAudio.DomeCue(DomeCueKind::Vent, at, std::max(airC, inside ? 0.92f : 0.18f), structC);
                    pad.soundVented = true;
                }
                if (!nowMoving && pad.soundMoving && dist < 180.0) {
                    const bool sealedClosed = pad.open <= 0.002;
                    mAudio.DomeCue(DomeCueKind::Seal, at, sealedClosed ? std::max(airC, inside ? 0.9f : 0.0f) : airC,
                                   structC, sealedClosed ? 1.0f : 0.72f);
                }
            }
            if (pad.open <= 0.001) pad.soundVented = false;
            pad.soundMoving = nowMoving;
        }

        if(!pad.drawn)continue;
        // Exact sphere target for EM pistol ballistics (pivot raised by DOME_PIVOT_Z = 0.52 m).
        mWeaponDomeTargets.push_back({ pad.worldCentre + up * 0.52, pad.spec[3], pad.open });

        // Eased hydraulic travel curve + pressurisation + depressurisation vapor plume intensity.
        const double turn = pad.spec[4] * XM_PI / 180.0;
        const double eased = pad.open * pad.open * (3.0 - 2.0 * pad.open);
        const double pressure = Clamp01(1.0 - pad.open / 0.32);
        // Vapor plume vents strongly across 0.01..0.28 while opening (with a clean feather tail to 0.38 for 35% capture).
        const double ventPlume = (motionDir >= 0.0)
            ? SmoothstepD(0.008, 0.055, pad.open) * (1.0 - SmoothstepD(0.22, 0.38, pad.open))
            : 0.0;

        Dome::Constants& dome = mDome.Frame(UINT(i));
        dome.viewProj = mConstants->viewProj;
        XMStoreFloat4(&dome.centre, toLocal(pad.worldCentre - mCamPos)); dome.centre.w = float(pad.spec[3]);
        XMStoreFloat4(&dome.up, toLocal(up)); dome.up.w = float(eased);
        XMStoreFloat4(&dome.axis, toLocal(east * std::cos(turn) + north * std::sin(turn))); dome.axis.w = float(std::fmod(mClock, 3600.0));
        XMStoreFloat4(&dome.sun, toLocal(sun)); dome.sun.w = float(pad.footAboveDeck);
        // Same visible solar disc as PortLighting, once per moving shell.
        const double cut=std::max(-1.,std::min(1.,-Dot(sun,up)/.004675));
        const double disc=(std::acos(cut)-cut*std::sqrt(1.-cut*cut))/XM_PI;
        // The pad has its own root signature. Supply the same planetshine
        // term as the airless incident meter for its lamps and reflections.
        const auto towardPlanet=Normalize(mCamPos)*(-1.);
        const double ratio=PlanetRadius/std::max(PlanetRadius,Length(mCamPos));
        const double bounce=.105*ratio*ratio*Celestial::Phase(-Dot(towardPlanet,mSunDir))
                           *std::max(0.,Dot(up,towardPlanet));
        dome.irradiance = {float(flux*disc),float(bounce),0,0};
        dome.state = { float(motionDir), float(pressure), float(pad.open), float(ventPlume) };
    }
}

void D3DApp::FillDomeAudio(WorldSound& sound) const {
    double bestDist = 180.0;
    const PadDome* best = nullptr;
    for (size_t i = 0; i < mDomes.size(); ++i) {
        const PadDome& pad = mDomes[i];
        if (!pad.drawn || std::abs(pad.velocity) < 0.01) continue;
        const double d = Length(mCamPos - pad.worldCentre);
        if (d < bestDist) { bestDist = d; best = &pad; }
    }
    if (!best) return;
    const double speedNorm = Clamp01(std::abs(best->velocity) * Dome::OpenSeconds);
    const double profile = 0.65 + 0.35 * std::sin(Clamp01(best->open) * XM_PI);
    const bool inside = bestDist < best->spec[3] + 1.5;
    const float domePressure = float(Clamp01(1.0 - best->open / 0.34));
    sound.domeDrive = float(speedNorm * profile);
    sound.domeAir = (mView == View::Cockpit && bestDist < 45.0) ? 0.85f : (inside ? domePressure : 0.0f);
    sound.domeStructure = float(Clamp01(1.0 - bestDist / 48.0));
    sound.domePosition[0] = best->worldCentre.x;
    sound.domePosition[1] = best->worldCentre.y;
    sound.domePosition[2] = best->worldCentre.z;
}
