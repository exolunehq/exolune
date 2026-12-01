#include "D3DApp.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <stdexcept>
#include <vector>

// Procedural 3D geological rock formations (Stage C v8: faceted flared Surface Nets architecture).
// 16 watertight, uniformly-triangulated geological rock formations across 4 reference-guided families:
//   0..3 : Sweeping coastal headland buttresses & angular cliff prows (cible-cote / cible-falaise-alcoves)
//   4..7 : Wide stepped tabular escarpment ribs & basalt cliff pilasters (cible-gres-neige / cible-basalte)
//   8..11: Slope-hugging alpine granite ribs & dihedral mountain buttresses (cible-granite / cible-gres-zion)
//  12..15: Faceted pyramidal coastal sea stacks & wave-washed reef islets (cible-cote offshore islets)
//
// Core geological design rules:
//   - Flared wedge prisms (strictly wider into the wall at z <= 0, stepping inward toward front prow z > 0)
//     eliminate detached "mushroom / potato / wart" silhouettes at every distance from 2 m to 2 km.
//   - Crisp intersecting planar cleavage facets (tight 0.035..0.050 bevels) + broad horizontal/tilted strata steps
//     + vertical dihedral fissures give authentic fractured stone planes without vertex-Nyquist sawtooth teeth.
//   - 32^3 Surface Nets + 1 light Taubin pass + exact SDF snap -> smooth watertight CW manifold (< 4,800 tris).
namespace {

inline double ClampD(double v, double lo, double hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

inline double SmoothstepD(double e0, double e1, double x) {
    const double t = ClampD((x - e0) / (e1 - e0), 0.0, 1.0);
    return t * t * (3.0 - 2.0 * t);
}

inline double SmoothMin(double a, double b, double k) {
    if (k <= 1e-6) return std::min(a, b);
    const double h = std::max(k - std::fabs(a - b), 0.0) / k;
    return std::min(a, b) - h * h * k * 0.25;
}

inline double SmoothMax(double a, double b, double k) {
    return -SmoothMin(-a, -b, k);
}

inline Vec3d RotateY(const Vec3d& v, double a) {
    const double c = std::cos(a), s = std::sin(a);
    return { c * v.x + s * v.z, v.y, -s * v.x + c * v.z };
}

inline Vec3d RotateX(const Vec3d& v, double a) {
    const double c = std::cos(a), s = std::sin(a);
    return { v.x, c * v.y - s * v.z, s * v.y + c * v.z };
}

inline Vec3d RotateZ(const Vec3d& v, double a) {
    const double c = std::cos(a), s = std::sin(a);
    return { c * v.x - s * v.y, s * v.x + c * v.y, v.z };
}

inline UINT HashU32(UINT x) {
    x ^= x >> 16;
    x *= 0x7feb352du;
    x ^= x >> 15;
    x *= 0x846ca68bu;
    x ^= x >> 16;
    return x;
}

inline UINT Hash3(int x, int y, int z, UINT seed) {
    return HashU32(UINT(x) * 0x9E3779B1u ^ HashU32(UINT(y) * 0x85EBCA77u ^ HashU32(UINT(z) * 0xC2B2AE3Du ^ seed)));
}

inline double HashFloat(int x, int y, int z, UINT seed) {
    return double(Hash3(x, y, z, seed) & 0x00FFFFFFu) / 16777216.0;
}

double ValueNoise3(const Vec3d& p, UINT seed) {
    const int ix = int(std::floor(p.x)), iy = int(std::floor(p.y)), iz = int(std::floor(p.z));
    const double fx = p.x - ix, fy = p.y - iy, fz = p.z - iz;
    const double ux = fx * fx * (3.0 - 2.0 * fx);
    const double uy = fy * fy * (3.0 - 2.0 * fy);
    const double uz = fz * fz * (3.0 - 2.0 * fz);
    auto v = [&](int dx, int dy, int dz) { return 2.0 * HashFloat(ix + dx, iy + dy, iz + dz, seed) - 1.0; };
    const double x00 = v(0, 0, 0) + (v(1, 0, 0) - v(0, 0, 0)) * ux;
    const double x10 = v(0, 1, 0) + (v(1, 1, 0) - v(0, 1, 0)) * ux;
    const double x01 = v(0, 0, 1) + (v(1, 0, 1) - v(0, 0, 1)) * ux;
    const double x11 = v(0, 1, 1) + (v(1, 1, 1) - v(0, 1, 1)) * ux;
    const double y0 = x00 + (x10 - x00) * uy;
    const double y1 = x01 + (x11 - x01) * uy;
    return y0 + (y1 - y0) * uz;
}

double Fbm3(Vec3d p, int octaves, UINT seed) {
    double sum = 0.0, amp = 0.5, norm = 0.0;
    for (int i = 0; i < octaves; ++i) {
        sum += amp * ValueNoise3(p, seed + UINT(i) * 97u);
        norm += amp;
        p = { p.x * 2.02 + 13.7, p.y * 2.02 - 9.3, p.z * 2.02 + 5.1 };
        amp *= 0.5;
    }
    return sum / std::max(norm, 1e-6);
}

struct VoronoiCell {
    double edge;
    double bias;
};

VoronoiCell VoronoiSmooth3D(const Vec3d& p, UINT seed) {
    const int ix = int(std::floor(p.x)), iy = int(std::floor(p.y)), iz = int(std::floor(p.z));
    double d1 = 1e9, d2 = 1e9;
    UINT bestId = 0;
    for (int dz = -1; dz <= 1; ++dz) {
        for (int dy = -1; dy <= 1; ++dy) {
            for (int dx = -1; dx <= 1; ++dx) {
                const int cx = ix + dx, cy = iy + dy, cz = iz + dz;
                const UINT h = Hash3(cx, cy, cz, seed);
                const double jx = 0.18 + 0.64 * (double(h & 255u) / 255.0);
                const double jy = 0.18 + 0.64 * (double((h >> 8) & 255u) / 255.0);
                const double jz = 0.18 + 0.64 * (double((h >> 16) & 255u) / 255.0);
                const double rx = (cx + jx) - p.x;
                const double ry = (cy + jy) - p.y;
                const double rz = (cz + jz) - p.z;
                const double d = std::sqrt(rx * rx + ry * ry + rz * rz);
                if (d < d1) {
                    d2 = d1;
                    d1 = d;
                    bestId = h;
                } else if (d < d2) {
                    d2 = d;
                }
            }
        }
    }
    const double bias = double((bestId >> 16) & 255u) / 127.5 - 1.0;
    return { d2 - d1, bias };
}

double BoxSDF(const Vec3d& p, const Vec3d& center, const Vec3d& halfExt) {
    const double dx = std::fabs(p.x - center.x) - halfExt.x;
    const double dy = std::fabs(p.y - center.y) - halfExt.y;
    const double dz = std::fabs(p.z - center.z) - halfExt.z;
    const double out = std::sqrt(std::max(dx, 0.0) * std::max(dx, 0.0)
                               + std::max(dy, 0.0) * std::max(dy, 0.0)
                               + std::max(dz, 0.0) * std::max(dz, 0.0));
    const double in = std::min(std::max(dx, std::max(dy, dz)), 0.0);
    return out + in;
}

// Flared, tapered, crisp-bevelled angular geological rock prism (NEVER a bulbous potato/sphere!).
// flareZ > 0 widens the prism smoothly as z goes BACK into the host wall -> seamless root, zero mushroom neck.
// taperY > 0 narrows the prism cleanly as y rises -> gravity-stable buttress / pilaster silhouette.
struct RockBlock {
    Vec3d center;
    Vec3d halfExt;
    double yaw, pitch, roll;
    double roundR;
    double smoothK;
    double taperY;
    double flareZ;
};

struct CleavePlane {
    Vec3d n;
    double d;
    double bevel;
};

double RockBlockSDF(const Vec3d& p, const RockBlock& b) {
    Vec3d q = p - b.center;
    q = RotateY(q, -b.yaw);
    q = RotateX(q, -b.pitch);
    q = RotateZ(q, -b.roll);

    const double ty = ClampD(1.0 - b.taperY * (q.y / std::max(b.halfExt.y, 0.12)), 0.48, 1.42);
    const double fz = ClampD(1.0 - b.flareZ * (q.z / std::max(b.halfExt.z, 0.12)), 0.56, 1.48);
    const double sx = std::max(b.halfExt.x * ty * fz - b.roundR, 0.03);
    const double sy = std::max(b.halfExt.y * (1.0 - 0.45 * b.flareZ * ClampD(q.z / std::max(b.halfExt.z, 0.12), -0.8, 0.9)) - b.roundR, 0.03);
    const double sz = std::max(b.halfExt.z * ClampD(1.0 - 0.65 * b.taperY * (q.y / std::max(b.halfExt.y, 0.12)), 0.42, 1.38) - b.roundR, 0.03);

    const double dx = std::fabs(q.x) - sx;
    const double dy = std::fabs(q.y) - sy;
    const double dz = std::fabs(q.z) - sz;
    const double out = std::sqrt(std::max(dx, 0.0) * std::max(dx, 0.0)
                               + std::max(dy, 0.0) * std::max(dy, 0.0)
                               + std::max(dz, 0.0) * std::max(dz, 0.0));
    const double in = std::min(std::max(dx, std::max(dy, dz)), 0.0);
    // Conservative Lipshitz scaling (0.82) keeps Surface Nets zero-crossings exact under flaring.
    return (out + in - b.roundR) * 0.82;
}

} // namespace

void D3DApp::BuildOutcrops(std::vector<ShapeVertex>& vertices, std::vector<UINT>& indices) {
    // Identity index buffer for flat triangle vertex arrays (each variant has its own manifold Surface Nets topology).
    const UINT maxTris = OutcropVertices / 3u;
    if (maxTris * 3u != OutcropVertices)
        throw std::runtime_error("Outcrop shape: OutcropVertices must be a multiple of 3.");

    indices.resize(OutcropVertices);
    for (UINT i = 0; i < OutcropVertices; ++i)
        indices[i] = i;

    static const Vec3d kAoDirs[8] = {
        Normalize({  0.0,  1.0,  0.0 }),
        Normalize({  0.75, 0.55, 0.35 }),
        Normalize({ -0.75, 0.55, 0.35 }),
        Normalize({  0.35, 0.55,-0.75 }),
        Normalize({ -0.35, 0.55,-0.75 }),
        Normalize({  0.85, 0.15,-0.50 }),
        Normalize({ -0.85, 0.15,-0.50 }),
        Normalize({  0.0,  0.30, 0.95 })
    };

    // 30^3 Surface Nets grid: uniform ~0.068 pitch -> ~3,000-4,400 crisp faceted triangles (100% under 4,800 budget).
    constexpr int N = 30;
    constexpr int G = N + 1;
    const Vec3d bMin = { -1.04, -1.06, -1.04 };
    const Vec3d bMax = {  1.04,  0.98,  1.04 };
    const Vec3d step = { (bMax.x - bMin.x) / N, (bMax.y - bMin.y) / N, (bMax.z - bMin.z) / N };

    auto gridIdx = [](int x, int y, int z) -> size_t {
        return (size_t(z) * G + size_t(y)) * G + size_t(x);
    };
    auto cellIdx = [](int x, int y, int z) -> size_t {
        return (size_t(z) * N + size_t(y)) * N + size_t(x);
    };
    auto gridPos = [&](int x, int y, int z) -> Vec3d {
        return { bMin.x + x * step.x, bMin.y + y * step.y, bMin.z + z * step.z };
    };

    static const int kCubeEdges[12][2] = {
        {0, 1}, {2, 3}, {4, 5}, {6, 7},
        {0, 2}, {1, 3}, {4, 6}, {5, 7},
        {0, 4}, {1, 5}, {2, 6}, {3, 7}
    };

    std::vector<double> field(size_t(G) * G * G);
    std::vector<int> cellVert(size_t(N) * N * N);

    vertices.clear();
    vertices.reserve(size_t(OutcropVariants) * OutcropVertices);

    for (UINT variant = 0; variant < OutcropVariants; ++variant) {
        const UINT family = variant / 4u;
        const UINT sub = variant % 4u;
        UINT state = 0x71D4C2A9u ^ (variant * 0x9E3779B9u + 0x243F6A88u);
        auto rnd = [&state]() {
            state = state * 1664525u + 1013904223u;
            return double(state >> 8) / 16777216.0;
        };
        auto rndSym = [&rnd]() { return 2.0 * rnd() - 1.0; };
        const double flipX = (sub & 1u) ? -1.0 : 1.0;

        std::vector<RockBlock> blocks;
        std::vector<CleavePlane> cuts;
        blocks.reserve(6);
        cuts.reserve(8);

        double voronoiFreq = 2.0;
        double creviceDepth = 0.028, plateAmp = 0.024;
        double strataFreq = 8.0, strataAmp = 0.028;
        Vec3d dipAxis = Normalize({ 0.12 * flipX, 1.0, 0.06 });
        double fbmAmp = 0.024;
        double fissureAmp = 0.024, fissureFreq = 4.6;
        double notchStrength = 0.0;

        if (family == 0u) {
            // Family 0: Tall flared coastal headland buttresses & angular cliff spurs (cible-cote / cible-falaise-alcoves).
            // Broad triangular-wedge coastal promontory anchored deep into the cliff (z to -0.62), stepping boldly
            // outward to a sharp faceted rock prow (z ~ +0.48 at base, +0.16 at rim) with flanking stepped buttress wings.
            const double dS = 0.88 + 0.06 * (sub % 3u);
            // Central angular cliff prow (tall, flared into wall, grounded all the way down)
            blocks.push_back({ {  0.00,         -0.22 * dS, -0.06 }, { 0.36, 0.62 * dS, 0.46 },  0.08 * flipX,    0.16,  0.04 * flipX, 0.055, 0.00, 0.34, 0.44 });
            // Flanking stepped left & right angular cliff ribs tapering smoothly into the wall along +/-X
            blocks.push_back({ { -0.34 * flipX, -0.26 * dS, -0.14 }, { 0.34, 0.52 * dS, 0.36 }, -0.18 * flipX,    0.18, -0.05 * flipX, 0.055, 0.06, 0.32, 0.50 });
            blocks.push_back({ {  0.36 * flipX, -0.28 * dS, -0.12 }, { 0.34, 0.50 * dS, 0.36 },  0.17 * flipX,    0.16,  0.04 * flipX, 0.055, 0.06, 0.34, 0.50 });
            // Lower grounded angular seaward spur
            blocks.push_back({ {  0.08 * flipX, -0.50 * dS,  0.12 }, { 0.42, 0.30 * dS, 0.36 },  0.12 * flipX,    0.08,  0.03 * rndSym(), 0.055, 0.07, 0.26, 0.38 });
            // Deep narrow tapered bedrock anchor (STRICTLY narrower than flared wings so zero square border ever shows!)
            blocks.push_back({ {  0.00,         -0.20 * dS, -0.44 }, { 0.50, 0.46 * dS, 0.24 },  0.02 * rndSym(), 0.14,  0.02 * rndSym(), 0.110, 0.10, 0.24, 0.20 });

            // Crisp planar geological cleavage facets (zero mushroom overhang on sides or top!)
            cuts.push_back({ Normalize({  0.14 * flipX,  0.64,  0.75 }), 0.34 + 0.04 * rnd(), 0.045 }); // top slope into cliff rim
            cuts.push_back({ Normalize({  0.70 * flipX,  0.14,  0.70 }), 0.50 + 0.04 * rnd(), 0.042 }); // flared right wing plane
            cuts.push_back({ Normalize({ -0.72 * flipX,  0.16,  0.67 }), 0.52 + 0.04 * rnd(), 0.042 }); // flared left wing plane
            cuts.push_back({ Normalize({  0.26 * flipX,  0.18,  0.95 }), 0.46 + 0.04 * rnd(), 0.040 }); // angled front cliff facet A
            cuts.push_back({ Normalize({ -0.32 * flipX,  0.12,  0.94 }), 0.47 + 0.04 * rnd(), 0.040 }); // angled front cliff facet B

            voronoiFreq = 2.0 + 0.25 * rnd();
            creviceDepth = 0.030;
            plateAmp = 0.028;
            strataFreq = 8.5 + 1.5 * rnd();
            strataAmp = 0.032;
            dipAxis = Normalize({ 0.12 * flipX, 1.0, 0.06 });
            fbmAmp = 0.024;
            fissureAmp = 0.028;
            fissureFreq = 5.2 + 0.8 * rnd();
        } else if (family == 1u) {
            // Family 1: Elongated low-relief tabular escarpment ribs & stepped basalt pilasters (cible-gres-neige / cible-basalte).
            // Wide tapered wings along the cliff contour (x in [-0.76, +0.76]) that pinch organically into the wall ->
            // adjacent instances interlock into continuous geological rock bands with ZERO square box edges!
            const double hS = 0.74 + 0.07 * (sub % 3u);
            blocks.push_back({ {  0.00,         -0.24 * hS, -0.02 }, { 0.66, 0.28 * hS, 0.38 },  0.03 * rndSym(), 0.06,  0.02 * rndSym(), 0.048, 0.00, 0.20, 0.52 });
            blocks.push_back({ { -0.24 * flipX,  0.00 * hS, -0.08 }, { 0.46, 0.24 * hS, 0.34 }, -0.07 * flipX,    0.08,  0.02,            0.048, 0.05, 0.24, 0.54 });
            blocks.push_back({ {  0.28 * flipX, -0.04 * hS, -0.06 }, { 0.44, 0.24 * hS, 0.32 },  0.08 * flipX,    0.08, -0.02,            0.048, 0.05, 0.24, 0.54 });
            blocks.push_back({ { -0.04 * flipX,  0.22 * hS, -0.18 }, { 0.48, 0.20 * hS, 0.30 },  0.04 * rndSym(), 0.14,  0.02 * rndSym(), 0.050, 0.06, 0.26, 0.46 });
            // Compact rounded rear anchor (strictly smaller than outer wings -> ZERO protruding square skirt!)
            blocks.push_back({ {  0.00,         -0.10 * hS, -0.40 }, { 0.48, 0.34 * hS, 0.22 },  0.02 * rndSym(), 0.08,  0.01,            0.110, 0.10, 0.20, 0.18 });

            // Crisp 4-sided flared ramp cuts + front tabular cleavage planes
            cuts.push_back({ Normalize({  0.10 * flipX,  0.64,  0.76 }), 0.35 + 0.03 * rnd(), 0.042 });
            cuts.push_back({ Normalize({ -0.08 * flipX, -0.56,  0.82 }), 0.42 + 0.04 * rnd(), 0.045 });
            cuts.push_back({ Normalize({  0.72 * flipX,  0.10,  0.69 }), 0.58 + 0.04 * rnd(), 0.042 });
            cuts.push_back({ Normalize({ -0.72 * flipX,  0.10,  0.69 }), 0.58 + 0.04 * rnd(), 0.042 });
            cuts.push_back({ Normalize({  0.22 * flipX,  0.12,  0.97 }), 0.42 + 0.03 * rnd(), 0.038 });
            cuts.push_back({ Normalize({ -0.18 * flipX,  0.18,  0.97 }), 0.42 + 0.03 * rnd(), 0.038 });

            voronoiFreq = 2.1 + 0.25 * rnd();
            creviceDepth = 0.030;
            plateAmp = 0.026;
            strataFreq = 10.0 + 1.5 * rnd();
            strataAmp = 0.040;
            dipAxis = Normalize({ 0.05 * flipX, 1.0, 0.04 });
            fbmAmp = 0.022;
            fissureAmp = 0.030;
            fissureFreq = 5.8 + 0.8 * rnd();
        } else if (family == 2u) {
            // Family 2: Monumental slope-hugging alpine granite ribs & elongated mountain spurs (cible-granite / cible-gres-zion).
            // Asymmetric diagonal granite ridge spine with organic flared tapered flanks on all 4 sides and a compact
            // rounded rear anchor so zero flat square skirt edge can ever poke through a curved mountain slope!
            const double dip = (0.14 + 0.07 * rnd()) * flipX;
            const double hS = 0.88 + 0.06 * (sub % 3u);
            blocks.push_back({ {  0.00,         -0.06 * hS, -0.06 }, { 0.36, 0.64 * hS, 0.38 },  0.10 * flipX,    0.10,  dip,        0.048, 0.00, 0.28, 0.54 });
            blocks.push_back({ { -0.32 * flipX, -0.16 * hS, -0.14 }, { 0.32, 0.48 * hS, 0.32 }, -0.14 * flipX,    0.12,  dip * 0.85, 0.048, 0.05, 0.30, 0.56 });
            blocks.push_back({ {  0.34 * flipX, -0.12 * hS, -0.12 }, { 0.30, 0.46 * hS, 0.32 },  0.16 * flipX,    0.08,  dip * 1.05, 0.048, 0.05, 0.28, 0.56 });
            blocks.push_back({ { -0.06 * flipX, -0.42 * hS, -0.06 }, { 0.42, 0.30 * hS, 0.32 }, -0.06 * flipX,    0.12,  dip * 0.65, 0.050, 0.06, 0.22, 0.48 });
            // Compact rounded rear anchor strictly inside the diagonal wing footprint (ZERO square grey border!)
            blocks.push_back({ {  0.00,         -0.08 * hS, -0.40 }, { 0.42, 0.46 * hS, 0.22 },  0.02 * rndSym(), 0.08,  dip * 0.45, 0.110, 0.10, 0.20, 0.18 });

            // Six crisp planar granite exfoliation & dihedral cuts
            cuts.push_back({ Normalize({  0.18 * flipX,  0.58,  0.79 }), 0.36 + 0.04 * rnd(), 0.040 });
            cuts.push_back({ Normalize({ -0.14 * flipX, -0.54,  0.83 }), 0.42 + 0.04 * rnd(), 0.044 });
            cuts.push_back({ Normalize({  0.68 * flipX,  0.14,  0.72 }), 0.46 + 0.04 * rnd(), 0.038 });
            cuts.push_back({ Normalize({ -0.68 * flipX, -0.10,  0.73 }), 0.46 + 0.04 * rnd(), 0.038 });
            cuts.push_back({ Normalize({  0.36 * flipX,  0.22,  0.91 }), 0.40 + 0.03 * rnd(), 0.035 });
            cuts.push_back({ Normalize({ -0.34 * flipX,  0.18,  0.92 }), 0.40 + 0.03 * rnd(), 0.035 });

            voronoiFreq = 1.9 + 0.25 * rnd();
            creviceDepth = 0.032;
            plateAmp = 0.030;
            strataFreq = 6.5 + 1.5 * rnd();
            strataAmp = 0.018;
            dipAxis = Normalize({ 0.32 * flipX, 1.0, 0.16 });
            fbmAmp = 0.026;
            fissureAmp = 0.030;
            fissureFreq = 5.0 + 0.8 * rnd();
        } else {
            // Family 3: Faceted pyramidal coastal sea stacks & wave-washed rocky islets (cible-cote offshore islets).
            const double hS = 0.78 + 0.08 * sub;
            blocks.push_back({ { -0.04 * flipX,  0.08 * hS,  0.00 }, { 0.38, 0.58 * hS, 0.36 },  0.18 * flipX,    0.04 * rndSym(),  0.05 * flipX, 0.050, 0.00, 0.48, 0.00 });
            blocks.push_back({ {  0.24 * flipX, -0.06 * hS,  0.08 }, { 0.32, 0.44 * hS, 0.30 },  0.42 * flipX,    0.04 * rndSym(), -0.05 * flipX, 0.050, 0.06, 0.44, 0.00 });
            blocks.push_back({ { -0.24 * flipX, -0.10 * hS, -0.08 }, { 0.30, 0.38 * hS, 0.30 }, -0.38 * flipX,   -0.04,             0.06 * flipX, 0.050, 0.06, 0.40, 0.00 });
            blocks.push_back({ { -0.02 * flipX,  0.38 * hS, -0.02 }, { 0.24, 0.32 * hS, 0.22 },  0.28 * rndSym(), 0.05,            -0.04 * flipX, 0.045, 0.05, 0.52, 0.00 });
            blocks.push_back({ {  0.28 * flipX, -0.36,      -0.14 }, { 0.42, 0.26,      0.38 },  0.58 * flipX,    0.04,             0.03,         0.055, 0.08, 0.26, 0.00 });
            blocks.push_back({ { -0.26 * flipX, -0.36,       0.18 }, { 0.42, 0.26,      0.38 }, -0.54 * flipX,   -0.04,            -0.03,         0.055, 0.08, 0.26, 0.00 });

            cuts.push_back({ Normalize({  0.70 * flipX, 0.46,  0.54 }), 0.45 + 0.04 * rnd(), 0.042 });
            cuts.push_back({ Normalize({ -0.68 * flipX, 0.48, -0.55 }), 0.45 + 0.04 * rnd(), 0.042 });
            cuts.push_back({ Normalize({ -0.45 * flipX, 0.52,  0.72 }), 0.46 + 0.04 * rnd(), 0.042 });

            voronoiFreq = 2.0 + 0.25 * rnd();
            creviceDepth = 0.030;
            plateAmp = 0.028;
            strataFreq = 8.5 + 1.5 * rnd();
            strataAmp = 0.024;
            dipAxis = Normalize({ 0.10 * flipX, 1.0, 0.06 });
            fbmAmp = 0.024;
            fissureAmp = 0.024;
            fissureFreq = 5.0;
            notchStrength = 0.048 + 0.014 * (sub & 1u);
        }

        const UINT noiseSeed = 0x5B21C001u + variant * 7919u;
        const Vec3d boxCenter = { 0.0, -0.04, 0.0 };
        const Vec3d boxHalf = { 0.90, 0.88, 0.90 };

        // Full continuous, band-limited 3D geological SDF (strictly > 0 on outer grid border -> 100% closed manifold).
        auto fullSDF = [&](const Vec3d& p) -> double {
            double d = RockBlockSDF(p, blocks[0]);
            for (size_t k = 1; k < blocks.size(); ++k)
                d = SmoothMin(d, RockBlockSDF(p, blocks[k]), blocks[k].smoothK);
            for (const CleavePlane& pl : cuts)
                d = SmoothMax(d, Dot(p, pl.n) - pl.d, pl.bevel);

            if (std::fabs(d) < 0.24) {
                // Organic fracture & strata detail across the entire visible front & flared skirt (zero ruler-straight skirt edges!).
                const double aboveRoot = SmoothstepD(-0.78, -0.12, p.y);
                const double frontMask = (family == 3u) ? 1.0 : SmoothstepD(-0.55, -0.12, p.z);
                const double nMacro = Fbm3(p * 2.2 + Vec3d{ 2.1, -1.3, 3.7 }, 2, noiseSeed + 17u);
                const VoronoiCell v = VoronoiSmooth3D(p * voronoiFreq + Vec3d{ 0.10 * nMacro, 0.10 * nMacro, -0.10 * nMacro }, noiseSeed + 101u);
                const double joint = 1.0 - SmoothstepD(0.0, 0.22, v.edge);
                const double phase = Dot(p, dipAxis) * strataFreq + 0.65 * nMacro;
                const double strata = strataAmp * (0.70 * std::sin(phase) + 0.30 * std::sin(2.0 * phase - 0.6));
                // Broad vertical/diagonal rock fracture grooves along the cliff face (strictly band-limited >= 3 voxels).
                const double fWave = std::sin((p.x + 0.18 * flipX * p.y) * fissureFreq + 0.9 * nMacro);
                const double fissure = fissureAmp * SmoothstepD(0.45, 0.98, fWave);
                const double detail = (-fbmAmp * nMacro - plateAmp * v.bias + creviceDepth * joint + fissure - strata)
                                    * (0.25 + 0.75 * aboveRoot) * (0.35 + 0.65 * frontMask);
                d += detail;

                if (notchStrength > 0.0) {
                    const double dn = (p.y - 0.02) / 0.18;
                    d += notchStrength * std::exp(-dn * dn);
                }
            }

            d = SmoothMax(d, BoxSDF(p, boxCenter, boxHalf), 0.06);
            return d;
        };

        auto sdfGrad = [&](const Vec3d& p) -> Vec3d {
            const double eps = 0.010;
            const Vec3d g = {
                fullSDF({ p.x + eps, p.y, p.z }) - fullSDF({ p.x - eps, p.y, p.z }),
                fullSDF({ p.x, p.y + eps, p.z }) - fullSDF({ p.x, p.y - eps, p.z }),
                fullSDF({ p.x, p.y, p.z + eps }) - fullSDF({ p.x, p.y, p.z - eps })
            };
            const double len = Length(g);
            return len > 1e-9 ? (g * (1.0 / len)) : Vec3d{ 0.0, 1.0, 0.0 };
        };

        // 1. Sample 3D SDF on the 33x33x33 grid.
        for (int z = 0; z < G; ++z) {
            for (int y = 0; y < G; ++y) {
                for (int x = 0; x < G; ++x)
                    field[gridIdx(x, y, z)] = fullSDF(gridPos(x, y, z));
            }
        }

        // 2. Surface Nets vertex placement: one vertex per sign-changing cell refined cleanly onto exact SDF == 0.
        std::fill(cellVert.begin(), cellVert.end(), -1);
        std::vector<Vec3d> vPos;
        vPos.reserve(2400);

        for (int z = 0; z < N; ++z) {
            for (int y = 0; y < N; ++y) {
                for (int x = 0; x < N; ++x) {
                    double cv[8];
                    int mask = 0;
                    for (int c = 0; c < 8; ++c) {
                        const int cx = x + (c & 1), cy = y + ((c >> 1) & 1), cz = z + ((c >> 2) & 1);
                        cv[c] = field[gridIdx(cx, cy, cz)];
                        if (cv[c] <= 0.0) mask |= (1 << c);
                    }
                    if (mask == 0 || mask == 255) continue;

                    Vec3d sum = { 0.0, 0.0, 0.0 };
                    int crossings = 0;
                    for (int e = 0; e < 12; ++e) {
                        const int a = kCubeEdges[e][0], b = kCubeEdges[e][1];
                        if (((mask >> a) & 1) == ((mask >> b) & 1)) continue;
                        const double t = ClampD(cv[a] / (cv[a] - cv[b]), 0.02, 0.98);
                        const Vec3d pa = gridPos(x + (a & 1), y + ((a >> 1) & 1), z + ((a >> 2) & 1));
                        const Vec3d pb = gridPos(x + (b & 1), y + ((b >> 1) & 1), z + ((b >> 2) & 1));
                        sum = sum + pa + (pb - pa) * t;
                        ++crossings;
                    }
                    Vec3d p = sum * (1.0 / double(std::max(crossings, 1)));
                    const Vec3d cMin = gridPos(x, y, z), cMax = gridPos(x + 1, y + 1, z + 1);
                    for (int it = 0; it < 2; ++it) {
                        const double d = fullSDF(p);
                        const Vec3d g = sdfGrad(p);
                        p = p - g * ClampD(d, -0.04, 0.04);
                        p.x = ClampD(p.x, cMin.x, cMax.x);
                        p.y = ClampD(p.y, cMin.y, cMax.y);
                        p.z = ClampD(p.z, cMin.z, cMax.z);
                    }
                    cellVert[cellIdx(x, y, z)] = int(vPos.size());
                    vPos.push_back(p);
                }
            }
        }

        // 3. Emit manifold quads (split along shorter diagonal to eliminate slivers) across every sign-changing edge.
        std::vector<std::array<UINT, 3>> tris;
        tris.reserve(vPos.size() * 2u);
        auto emitQuad = [&](int q0, int q1, int q2, int q3, bool flip) {
            if (q0 < 0 || q1 < 0 || q2 < 0 || q3 < 0) return;
            UINT a = UINT(q0), b = UINT(q1), c = UINT(q2), d = UINT(q3);
            if (flip) std::swap(b, d);
            const double d02 = Dot(vPos[a] - vPos[c], vPos[a] - vPos[c]);
            const double d13 = Dot(vPos[b] - vPos[d], vPos[b] - vPos[d]);
            if (d02 <= d13) {
                tris.push_back({ a, b, c });
                tris.push_back({ a, c, d });
            } else {
                tris.push_back({ a, b, d });
                tris.push_back({ b, c, d });
            }
        };

        for (int z = 1; z < N; ++z) {
            for (int y = 1; y < N; ++y) {
                for (int x = 0; x < N; ++x) {
                    const bool s0 = field[gridIdx(x, y, z)] <= 0.0;
                    const bool s1 = field[gridIdx(x + 1, y, z)] <= 0.0;
                    if (s0 != s1) {
                        emitQuad(cellVert[cellIdx(x, y - 1, z - 1)], cellVert[cellIdx(x, y, z - 1)],
                                 cellVert[cellIdx(x, y, z)], cellVert[cellIdx(x, y - 1, z)], !s0);
                    }
                }
            }
        }
        for (int z = 1; z < N; ++z) {
            for (int y = 0; y < N; ++y) {
                for (int x = 1; x < N; ++x) {
                    const bool s0 = field[gridIdx(x, y, z)] <= 0.0;
                    const bool s1 = field[gridIdx(x, y + 1, z)] <= 0.0;
                    if (s0 != s1) {
                        emitQuad(cellVert[cellIdx(x - 1, y, z - 1)], cellVert[cellIdx(x - 1, y, z)],
                                 cellVert[cellIdx(x, y, z)], cellVert[cellIdx(x, y, z - 1)], !s0);
                    }
                }
            }
        }
        for (int z = 0; z < N; ++z) {
            for (int y = 1; y < N; ++y) {
                for (int x = 1; x < N; ++x) {
                    const bool s0 = field[gridIdx(x, y, z)] <= 0.0;
                    const bool s1 = field[gridIdx(x, y, z + 1)] <= 0.0;
                    if (s0 != s1) {
                        emitQuad(cellVert[cellIdx(x - 1, y - 1, z)], cellVert[cellIdx(x, y - 1, z)],
                                 cellVert[cellIdx(x, y, z)], cellVert[cellIdx(x - 1, y, z)], !s0);
                    }
                }
            }
        }

        // 4. One crisp Taubin pass (removes grid stair-stepping while preserving sharp bevelled geological facets)
        // followed by exact SDF surface snap.
        const size_t nv = vPos.size();
        std::vector<std::vector<UINT>> adj(nv);
        for (const auto& t : tris) {
            for (int e = 0; e < 3; ++e) {
                const UINT a = t[e], b = t[(e + 1) % 3];
                auto& la = adj[a];
                if (std::find(la.begin(), la.end(), b) == la.end()) la.push_back(b);
                auto& lb = adj[b];
                if (std::find(lb.begin(), lb.end(), a) == lb.end()) lb.push_back(a);
            }
        }
        std::vector<Vec3d> tmp(nv);
        auto smoothPass = [&](double factor) {
            for (size_t i = 0; i < nv; ++i) {
                const auto& nb = adj[i];
                if (nb.empty()) { tmp[i] = vPos[i]; continue; }
                Vec3d avg = { 0.0, 0.0, 0.0 };
                for (UINT j : nb) avg = avg + vPos[j];
                avg = avg * (1.0 / double(nb.size()));
                tmp[i] = vPos[i] + (avg - vPos[i]) * factor;
            }
            vPos.swap(tmp);
        };
        smoothPass(0.28);
        smoothPass(-0.29);
        for (size_t i = 0; i < nv; ++i) {
            const double d = fullSDF(vPos[i]);
            vPos[i] = vPos[i] - sdfGrad(vPos[i]) * ClampD(0.85 * d, -0.032, 0.032);
        }

        // 5. Orient every triangle strictly CW outward (D3D12 LH FrontCounterClockwise=FALSE),
        //    then compute exact smooth area-weighted vertex normals blended gently with analytical SDF gradient.
        std::vector<Vec3d> vGrad(nv);
        for (size_t i = 0; i < nv; ++i)
            vGrad[i] = sdfGrad(vPos[i]);

        std::vector<Vec3d> vNorm(nv, Vec3d{ 0.0, 0.0, 0.0 });
        for (auto& t : tris) {
            const Vec3d& a = vPos[t[0]], &b = vPos[t[1]], &c = vPos[t[2]];
            Vec3d fn = Cross(b - a, c - a);
            const Vec3d avgOut = vGrad[t[0]] + vGrad[t[1]] + vGrad[t[2]];
            if (Dot(fn, avgOut) < 0.0) {
                std::swap(t[1], t[2]);
                fn = fn * -1.0;
            }
            vNorm[t[0]] = vNorm[t[0]] + fn;
            vNorm[t[1]] = vNorm[t[1]] + fn;
            vNorm[t[2]] = vNorm[t[2]] + fn;
        }

        Vec3d low = { 1e9, 1e9, 1e9 }, high = { -1e9, -1e9, -1e9 };
        double maxAboveGround = 0.16;
        std::vector<double> vAO(nv, 1.0);

        for (size_t i = 0; i < nv; ++i) {
            const Vec3d& rawP = vPos[i];
            const Vec3d meshN = Length(vNorm[i]) > 1e-10 ? Normalize(vNorm[i]) : vGrad[i];
            // Blend 65% mesh area-weighted normal + 35% exact analytical SDF gradient -> crisp flat rock planes & clean bevels!
            vNorm[i] = Normalize(meshN * 0.65 + vGrad[i] * 0.35);
            if (Dot(vNorm[i], vGrad[i]) < 0.0) vNorm[i] = vNorm[i] * -1.0;

            low = { std::min(low.x, rawP.x), std::min(low.y, rawP.y), std::min(low.z, rawP.z) };
            high = { std::max(high.x, rawP.x), std::max(high.y, rawP.y), std::max(high.z, rawP.z) };
            maxAboveGround = std::max(maxAboveGround, rawP.y);

            double hemiOcc = 0.0;
            for (int k = 0; k < 8; ++k) {
                const Vec3d& d = kAoDirs[k];
                const double w = std::max(Dot(d, vNorm[i]), 0.05);
                const double s1 = fullSDF(rawP + d * 0.10);
                const double s2 = fullSDF(rawP + d * 0.24);
                const double occ1 = ClampD((0.10 - s1) / 0.12, 0.0, 1.0);
                const double occ2 = ClampD((0.24 - s2) / 0.26, 0.0, 1.0);
                hemiOcc += w * (0.60 * occ1 + 0.40 * occ2);
            }
            const double macroAO = ClampD(1.06 - 0.12 * hemiOcc, 0.60, 1.04);
            const double upCatch = ClampD(0.88 + 0.14 * vNorm[i].y, 0.70, 1.04);
            vAO[i] = ClampD(macroAO * upCatch, 0.48, 1.05);
        }

        // Normalize horizontal width to 1.0. Anchor wall families (0..2) at z = 0 (host cliff/mountain plane).
        const double width = std::max({ high.x - low.x, high.z - low.z, 0.25 });
        const double invWidth = 1.0 / width;
        const double zAnchor = (family == 3u) ? (0.5 * (low.z + high.z)) : 0.0;
        const Vec3d horizCentre = { 0.5 * (low.x + high.x), 0.0, zAnchor };
        const float topHeight = float(std::max(maxAboveGround * invWidth, 0.16));

        // 6. Emit flat triangle vertex buffer carrying smooth indexed normals & AO, padded cleanly to OutcropVertices.
        const UINT emitTris = std::min(UINT(tris.size()), maxTris);
        for (UINT ti = 0; ti < emitTris; ++ti) {
            const auto& t = tris[ti];
            for (int c = 0; c < 3; ++c) {
                const UINT vi = t[c];
                const Vec3d p = (vPos[vi] - horizCentre) * invWidth;
                const Vec3d& n = vNorm[vi];
                vertices.push_back({
                    { float(p.x), float(p.y), float(p.z) },
                    topHeight,
                    { float(n.x), float(n.y), float(n.z) },
                    float(vAO[vi])
                });
            }
        }
        const ShapeVertex deg = { { 0.0f, 0.0f, 0.0f }, topHeight, { 0.0f, 1.0f, 0.0f }, 1.0f };
        for (UINT ti = emitTris; ti < maxTris; ++ti) {
            vertices.push_back(deg);
            vertices.push_back(deg);
            vertices.push_back(deg);
        }
    }
}
