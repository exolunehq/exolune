#include "D3DApp.h"
#include <algorithm>
#include <cmath>

// One index list serves the fallen trunks, forked branches and hollow stumps.
// Each side branch starts inside its bole. The inner rings on a stump form a recessed opening.
void D3DApp::BuildDeadwood(std::vector<ShapeVertex>& vertices, std::vector<UINT>& indices) {
    constexpr UINT pieces = 4, rings = 8, sides = 12;
    static_assert(pieces * rings * sides == DeadwoodVertices, "ObjectVertex shape stride");
    constexpr double tau = 6.283185307179586;
    for (UINT piece = 0; piece < pieces; ++piece) {
        for (UINT ring = 0; ring + 1 < rings; ++ring) {
            for (UINT side = 0; side < sides; ++side) {
                const UINT a = (piece * rings + ring) * sides + side;
                const UINT b = (piece * rings + ring) * sides + (side + 1) % sides;
                indices.insert(indices.end(), {a, b, a + sides, b, b + sides, a + sides});
            }
        }
    }
    const double stumpHeight[rings] = {0, 0.015, 0.10, 0.32, 0.47, 0.45, 0.32, 0.23};
    const double stumpRadius[rings] = {0, 0.32, 0.26, 0.20, 0.18, 0.125, 0.10, 0};
    const double along[rings] = {0, 0.012, 0.16, 0.38, 0.64, 0.84, 0.985, 1};
    const double taper[rings] = {0, 1.0, 0.98, 0.91, 0.82, 0.77, 0.65, 0};

    for (UINT variant = 0; variant < DeadwoodVariants; ++variant) {
        const bool stump = variant == 3 || variant == 4;
        const bool twig = variant >= 5;
        const double phase = 1.8 * variant;
        const double trunkRadius = twig ? 0.04 : 0.115 + 0.012 * variant;
        const size_t first = vertices.size();
        double top = 0;
        for (UINT piece = 0; piece < pieces; ++piece) {
            const double angle = phase + (piece - 1.0) * tau / 3.0;
            const Vec3d radial = {std::cos(angle), 0, std::sin(angle)};
            Vec3d start, end;
            double radius;
            if (piece == 0 && stump) {
                start = {0, 0, 0}; end = {0.04, 0.48, 0.03}; radius = 1;
            } else if (piece == 0) {
                start = {-0.5, trunkRadius, 0}; end = {0.5, trunkRadius * 0.78, 0}; radius = trunkRadius;
            } else if (stump) {
                start = radial * 0.08 + Vec3d{0, 0.23, 0};
                end = radial * (0.40 + 0.035 * piece) + Vec3d{0, 0.015, 0};
                radius = 0.105;
            } else {
                start = {-0.46 + 0.20 * piece, trunkRadius, 0};
                const double direction = (piece % 2 ? 1.0 : -1.0);
                end = start + Vec3d{0.075 + 0.07 * std::cos(angle), trunkRadius * (0.45 + 0.22 * piece),
                                     direction * ((twig ? 0.28 : 0.17) + 0.07 * std::sin(angle))};
                radius = trunkRadius * (twig ? 0.54 : 0.40);
            }
            const Vec3d axis = Normalize(end - start);
            const Vec3d across = Normalize(Cross(axis, std::abs(axis.y) > 0.8 ? Vec3d{0,0,1} : Vec3d{0,1,0}));
            const Vec3d other = Cross(axis, across);
            for (UINT ring = 0; ring < rings; ++ring) {
                const double u = along[ring];
                const bool hollow = stump && piece == 0;
                Vec3d centre = start + (end - start) * u;
                if (hollow)
                    centre = {0.05 * u, stumpHeight[ring] * (0.92 + 0.10 * (variant - 3)), 0.025 * u};
                else
                    centre.z += std::sin(u * 3.14159) * (piece == 0 ? 0.045 : 0.018) * std::cos(angle);
                const double r = hollow ? stumpRadius[ring] : radius * taper[ring];
                for (UINT side = 0; side < sides; ++side) {
                    const double theta = tau * side / sides;
                    const Vec3d outward = across * std::cos(theta) + other * std::sin(theta);
                    const double flute = 0.08 * std::sin(3 * theta + phase) + 0.035 * std::cos(5 * theta - u);
                    Vec3d p = centre + outward * (r * (1 + flute));
                    if (hollow && (ring == 4 || ring == 5))
                        p.y += 0.045 * std::sin(3 * theta + phase) + 0.024 * std::cos(5 * theta);
                    Vec3d normal = hollow && ring >= 5 ? outward * -1.0 : outward;
                    if (ring == 0 || ring == rings - 1) normal = hollow && ring > 0 ? Vec3d{0,1,0} : axis * (ring == 0 ? -1.0 : 1.0);
                    if (hollow && (ring == 4 || ring == 5)) normal = Normalize(normal * 0.45 + Vec3d{0,1,0});
                    const float shade = hollow && ring >= 6 ? 0.27f :
                        ((hollow && (ring == 4 || ring == 5)) || (!hollow && (ring == 0 || ring == rings - 1))) ?
                        2.0f : float(0.90 + flute);
                    vertices.push_back({{float(p.x), float(p.y), float(p.z)}, 0.0f,
                                        {float(normal.x), float(normal.y), float(normal.z)}, shade});
                    top = std::max(top, p.y);
                }
            }
        }
        for (size_t i = first; i < vertices.size(); ++i) vertices[i].height = float(top);
    }
}
