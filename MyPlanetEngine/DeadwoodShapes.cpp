#include "D3DApp.h"
#include <algorithm>
#include <array>
#include <cmath>

// Procedural forest deadwood geometry shared by fallen nurse logs (0..2), hollow decaying stumps (3..4),
// and crooked fallen branches / driftwood (5..7). All 8 variants share one closed-tube index layout:
//   - Piece 0 (22 rings x 24 sides = 528 verts): curved, bark-fluted, root-flared main bole or shattered hollow stump
//     with razor-creased jagged splintered ends (shade = 2.0) and recessed dark rotted cavities (shade >= 2.8).
//   - Pieces 1..3 (3 x 12 rings x 12 sides = 432 verts): Bezier-curved broken limb stubs with flared bark collars and
//     splintered diagonal tips, grounding buttress root spurs, acute-angled forks, or ground-diving stump roots.
void D3DApp::BuildDeadwood(std::vector<ShapeVertex>& vertices, std::vector<UINT>& indices) {
    constexpr UINT mainRings = 22, mainSides = 24;
    constexpr UINT subPieces = 3, subRings = 12, subSides = 12;
    constexpr UINT mainVerts = mainRings * mainSides;
    constexpr UINT subVerts = subRings * subSides;
    static_assert(mainVerts + subPieces * subVerts == DeadwoodVertices, "ObjectVertex shape stride");
    constexpr double tau = 6.283185307179586;
    constexpr double pi = 3.141592653589793;

    auto addTubeIndices = [&](UINT base, UINT rings, UINT sides) {
        for (UINT ring = 0; ring + 1 < rings; ++ring) {
            for (UINT side = 0; side < sides; ++side) {
                const UINT a = base + ring * sides + side;
                const UINT b = base + ring * sides + (side + 1) % sides;
                indices.insert(indices.end(), {a, b, a + sides, b, b + sides, a + sides});
            }
        }
    };
    addTubeIndices(0, mainRings, mainSides);
    for (UINT sp = 0; sp < subPieces; ++sp)
        addTubeIndices(mainVerts + sp * subVerts, subRings, subSides);

    auto clamp01 = [](double x) { return std::max(0.0, std::min(1.0, x)); };
    auto safeNormalize = [](const Vec3d& v, const Vec3d& fallback) {
        const double len = Length(v);
        return len > 1e-10 ? v * (1.0 / len) : fallback;
    };

    // Asymmetric jagged wood cleavage: diagonal snap + stepped grain shelf + crisp splinter teeth.
    auto jaggedSplinter = [](double theta, double p, double amp) {
        const double tilt = 0.52 * std::cos(theta + p);
        const double step = 0.28 * std::tanh(3.0 * std::sin(2.0 * theta - 0.65 * p));
        const double teeth = 0.26 * std::sin(5.0 * theta + 1.35 * p)
                           + 0.19 * std::cos(7.0 * theta - 2.05 * p)
                           + 0.13 * std::sin(11.0 * theta + 0.55 * p);
        const double ridge = 0.15 * (std::abs(std::sin(3.0 * theta + 0.9 * p)) - 0.5);
        return amp * (tilt + step + teeth + ridge);
    };

    // Organic longitudinal bark fluting, trunk eccentricity, spiral twist, healed knot burls & buttress flare.
    auto barkFlute = [&](double theta, double u, double p, double flareStrength, bool isTwig) {
        const double uc = clamp01(u);
        const double tw = theta + (isTwig ? 0.25 : 0.42) * uc;
        const double oval = 0.055 * std::cos(2.0 * theta + 0.8 * p);
        const double ribs = 0.055 * std::sin(3.0 * tw + p)
                          + 0.044 * std::cos(5.0 * tw - 1.5 * uc + 0.7 * p)
                          + 0.028 * std::sin(8.0 * tw + 2.3 * uc - 0.4 * p);
        // Two healed bark burls/knots along the trunk body.
        const double k1 = std::exp(-std::pow((uc - 0.34) / 0.075, 2.0))
                        * std::pow(std::max(0.0, std::cos(theta - (1.1 + p))), 4.0);
        const double k2 = std::exp(-std::pow((uc - 0.67) / 0.070, 2.0))
                        * std::pow(std::max(0.0, std::cos(theta - (4.2 + p))), 4.0);
        const double burl = (isTwig ? 0.04 : 0.095) * (k1 + 0.85 * k2);
        // Asymmetric root buttress lobes flaring toward the butt end (u -> 0).
        const double flareEnv = flareStrength * std::pow(clamp01(1.0 - uc / 0.30), 1.8);
        const double lobe = std::pow(0.5 + 0.5 * std::cos(5.0 * theta + p + 0.45 * std::sin(2.0 * theta)), 2.0);
        const double flare = flareEnv * (0.14 + 0.30 * lobe);
        return oval + ribs + burl + flare;
    };

    // Area-weighted smooth-group vertex normals: smooth along curved fluted bark, razor-creased across fracture lips.
    auto appendTubeWithNormals = [&](const std::vector<Vec3d>& pos, const std::vector<Vec3d>& fallbacks,
                                     const std::vector<float>& shades, const std::vector<int>& ringGroup,
                                     UINT rings, UINT sides, double& top) {
        std::vector<Vec3d> acc(rings * sides, {0, 0, 0});
        auto ringCollapsed = [&](UINT r) {
            const Vec3d& p0 = pos[r * sides];
            for (UINT s = 1; s < sides; ++s) {
                if (Length(pos[r * sides + s] - p0) > 1e-6)
                    return false;
            }
            return true;
        };
        for (UINT ring = 0; ring + 1 < rings; ++ring) {
            if (ringGroup[ring] != ringGroup[ring + 1])
                continue;
            const bool c0 = ringCollapsed(ring), c1 = ringCollapsed(ring + 1);
            for (UINT side = 0; side < sides; ++side) {
                const UINT next = (side + 1) % sides;
                const UINT ia = ring * sides + side;
                const UINT ib = ring * sides + next;
                const UINT ic = (ring + 1) * sides + side;
                const UINT id = (ring + 1) * sides + next;
                const Vec3d n1 = Cross(pos[ib] - pos[ia], pos[ic] - pos[ia]);
                const Vec3d n2 = Cross(pos[id] - pos[ib], pos[ic] - pos[ib]);
                if (c0) {
                    acc[ia] = acc[ia] + n2;
                    acc[ib] = acc[ib] + n2;
                    acc[ic] = acc[ic] + n2;
                    acc[id] = acc[id] + n2;
                } else if (c1) {
                    acc[ia] = acc[ia] + n1;
                    acc[ib] = acc[ib] + n1;
                    acc[ic] = acc[ic] + n1;
                    acc[id] = acc[id] + n1;
                } else {
                    acc[ia] = acc[ia] + n1;
                    acc[ib] = acc[ib] + n1 + n2;
                    acc[ic] = acc[ic] + n1 + n2;
                    acc[id] = acc[id] + n2;
                }
            }
        }
        // Unify pole normal across all collapsed pole vertices for seam-free shading at end tips & hollow centers.
        for (UINT r : {0u, rings - 1}) {
            if (ringCollapsed(r)) {
                Vec3d sum = {0, 0, 0};
                for (UINT s = 0; s < sides; ++s)
                    sum = sum + acc[r * sides + s];
                for (UINT s = 0; s < sides; ++s)
                    acc[r * sides + s] = sum;
            }
        }
        for (UINT i = 0; i < rings * sides; ++i) {
            const Vec3d n = safeNormalize(acc[i], safeNormalize(fallbacks[i], {0, 1, 0}));
            vertices.push_back({{float(pos[i].x), float(pos[i].y), float(pos[i].z)}, 0.0f,
                                {float(n.x), float(n.y), float(n.z)}, shades[i]});
            top = std::max(top, pos[i].y);
        }
    };

    // Quadratic Bezier secondary tube (flared-collar broken limb stubs, natural forks, buttress root spurs, stump roots).
    auto buildSecondaryTube = [&](const Vec3d& p0, const Vec3d& p1, const Vec3d& p2,
                                  double baseR, double tipR, double pPhase,
                                  bool collarFlare, bool splinterTip, bool rootFlange, double& top) {
        std::vector<Vec3d> pos(subVerts), fb(subVerts);
        std::vector<float> shades(subVerts);
        std::vector<int> groups(subRings, 1);
        groups[0] = 0;
        if (splinterTip) {
            groups[9] = 2;
            groups[10] = 2;
            groups[11] = 2;
        } else {
            // Buried/tapered root tip stays smooth bark all the way to the point.
            groups[9] = 1;
            groups[10] = 1;
            groups[11] = 1;
        }

        auto bezPos = [&](double t) {
            const double omt = 1.0 - t;
            return p0 * (omt * omt) + p1 * (2.0 * omt * t) + p2 * (t * t);
        };
        auto bezTan = [&](double t) {
            return safeNormalize((p1 - p0) * (2.0 * (1.0 - t)) + (p2 - p1) * (2.0 * t), safeNormalize(p2 - p0, {1, 0, 0}));
        };

        // Precompute parallel-transport frames along the spline so curved limbs never kink or twist.
        auto evalFrame = [&](double t, Vec3d& T, Vec3d& A, Vec3d& B) {
            T = bezTan(t);
            const Vec3d ref = std::abs(T.y) > 0.85 ? Vec3d{0, 0, 1} : Vec3d{0, 1, 0};
            A = safeNormalize(Cross(T, ref), {1, 0, 0});
            B = safeNormalize(Cross(T, A), {0, 0, 1});
        };

        auto radiusAt = [&](double t) {
            const double tc = clamp01(t);
            double r = baseR + (tipR - baseR) * std::pow(tc, 0.85);
            if (collarFlare) {
                // Organic flared bark collar where branch emerges from the main trunk.
                const double collar = std::exp(-std::pow((tc - 0.14) / 0.13, 2.0));
                r *= 1.0 + 0.36 * collar;
            }
            return std::max(r, 0.002);
        };

        for (UINT ring = 0; ring < subRings; ++ring) {
            for (UINT side = 0; side < subSides; ++side) {
                const double theta = tau * side / subSides;
                const double jag = splinterTip ? jaggedSplinter(theta, pPhase + 1.4, 0.12) : 0.0;
                double t = 0.0;
                double rScale = 1.0;
                float shade = 0.94f;
                bool isCapFace = false;

                if (ring == 0) {
                    t = -0.02;
                    rScale = 0.0;
                    shade = 0.85f;
                } else if (ring <= 8) {
                    const double s = double(ring - 1) / 7.0; // 0..1 along bark body
                    t = s + s * s * jag;
                    rScale = 1.0;
                    const double fl = 0.07 * std::sin(3.0 * theta + pPhase) + 0.04 * std::cos(5.0 * theta - 2.0 * s);
                    rScale *= (1.0 + fl);
                    shade = float(0.90 + 0.75 * fl - (rootFlange ? 0.08 * s : 0.0));
                } else if (splinterTip) {
                    isCapFace = true;
                    shade = 2.0f; // exposed splintered heartwood on broken limb stub
                    if (ring == 9) {
                        t = 1.0 + jag;
                        rScale = 0.97;
                    } else if (ring == 10) {
                        t = 1.0 + 0.72 * jag + 0.035;
                        rScale = 0.48 * (1.0 + 0.08 * std::sin(3.0 * theta + pPhase));
                    } else {
                        t = 1.0 + 0.085;
                        rScale = 0.0;
                    }
                } else {
                    // Ground-diving root tip tapers smoothly to a point in bark.
                    const double s = double(ring - 8) / 3.0;
                    t = 1.0 + 0.10 * s;
                    rScale = ring == 11 ? 0.0 : (1.0 - 0.85 * s);
                    shade = 0.82f;
                }

                Vec3d T, A, B;
                evalFrame(clamp01(t), T, A, B);
                Vec3d centre = bezPos(t);
                const double rBase = radiusAt(t);
                double r = rBase * rScale;

                Vec3d outward = A * std::cos(theta) + B * std::sin(theta);
                // Buttress roots flare vertically into a taller dorsal ridge near the stump.
                if (rootFlange && r > 0.0) {
                    const double flangeW = clamp01(1.0 - clamp01(t) / 0.62);
                    const double upPart = Dot(outward, {0, 1, 0});
                    if (upPart > 0.0)
                        r *= 1.0 + 0.42 * flangeW * upPart * upPart;
                }

                const UINT idx = ring * subSides + side;
                pos[idx] = centre + outward * r;
                fb[idx] = isCapFace ? T : (ring == 0 ? T * -1.0 : outward);
                shades[idx] = shade;
            }
        }
        appendTubeWithNormals(pos, fb, shades, groups, subRings, subSides, top);
    };

    for (UINT variant = 0; variant < DeadwoodVariants; ++variant) {
        const bool stump = (variant == 3 || variant == 4);
        const bool twig = (variant >= 5);
        const double phase = 1.73 * variant + 0.4;
        const size_t first = vertices.size();
        double top = 0.0;

        if (stump) {
            // ================= HOLLOW DECAYING FOREST STUMPS (variants 3, 4) =================
            const bool wideOld = (variant == 4);
            const double scaleR = wideOld ? 1.12 : 1.00;
            const double stumpH = wideOld ? 0.43 : 0.50;
            const double leanX = wideOld ? -0.025 : 0.035;
            const double leanZ = wideOld ? 0.020 : -0.018;

            std::vector<Vec3d> pos(mainVerts), fb(mainVerts);
            std::vector<float> shades(mainVerts);
            std::vector<int> groups(mainRings, 1);
            groups[0] = 0; // buried bottom closure
            for (UINT r = 1; r <= 12; ++r) groups[r] = 1;  // flared outer bark wall
            for (UINT r = 13; r <= 16; ++r) groups[r] = 2; // shattered jagged heartwood rim
            for (UINT r = 17; r <= 21; ++r) groups[r] = 3; // recessed dark rotted hollow cavity

            // Outer wall height & radius profile from buried skirt up to shattered crown.
            const double outerY[12] = {-0.03, 0.01, 0.06, 0.12, 0.18, 0.24, 0.30, 0.36, 0.42, 0.48, 0.54, 1.00};
            const double outerR[12] = {0.36, 0.34, 0.30, 0.265, 0.238, 0.218, 0.205, 0.198, 0.195, 0.192, 0.190, 0.188};

            for (UINT ring = 0; ring < mainRings; ++ring) {
                for (UINT side = 0; side < mainSides; ++side) {
                    const double theta = tau * side / mainSides;
                    const Vec3d radial = {std::cos(theta), 0.0, -std::sin(theta)}; // matches (+Y, across=+X, other=-Z)
                    // Dramatic storm-shattered asymmetric rim: tall jagged peaks on one side, deep cleft opposite.
                    const double rimJag = jaggedSplinter(theta, phase + 0.6, wideOld ? 0.095 : 0.125)
                                        + 0.035 * std::cos(2.0 * theta - phase);
                    const double rimY = stumpH + rimJag;
                    // Five asymmetric flaring root-buttress lobes around the lower stump skirt.
                    const double buttressWave = 0.5 + 0.5 * std::cos(5.0 * theta + phase + 0.5 * std::sin(2.0 * theta + 0.3));
                    const double buttressLobe = std::pow(buttressWave, 1.9);
                    const double barkRib = 0.055 * std::sin(3.0 * theta + phase)
                                         + 0.042 * std::cos(7.0 * theta - 0.5 * phase)
                                         + 0.025 * std::sin(11.0 * theta + 0.8);

                    Vec3d p = {0, 0, 0};
                    Vec3d fallback = radial;
                    float shade = 0.94f;

                    if (ring == 0) {
                        p = {0.0, -0.04, 0.0};
                        fallback = {0, -1, 0};
                        shade = 0.78f;
                    } else if (ring <= 12) {
                        const UINT k = ring - 1;
                        const double s = double(k) / 11.0;
                        const double y = (k < 11)
                            ? (outerY[k] * (stumpH / 0.58) + s * s * s * rimJag)
                            : rimY;
                        const double flareEnv = std::pow(clamp01(1.0 - s / 0.68), 1.65);
                        const double r = outerR[k] * scaleR * (1.0 + barkRib + flareEnv * (0.08 + 0.34 * buttressLobe));
                        p = {leanX * s + radial.x * r, y, leanZ * s + radial.z * r};
                        fallback = radial;
                        // Darken deep buttress valleys for rich geometric AO.
                        shade = float(0.88 + 0.65 * barkRib + flareEnv * (0.14 * buttressLobe - 0.10));
                    } else if (ring <= 16) {
                        // Shattered splintered heartwood rim turning into the hollow cavity.
                        const double rimR = outerR[11] * scaleR * (1.0 + barkRib);
                        const double fracR[4] = {0.96, 0.85, 0.73, 0.62};
                        const double stepY[4] = {0.000, 0.012 * std::sin(5.0 * theta + phase), -0.010, -0.022};
                        const UINT k = ring - 13;
                        const double r = rimR * fracR[k];
                        const double y = rimY + stepY[k] - (k >= 2 ? 0.18 * std::max(0.0, rimJag) : 0.0);
                        p = {leanX + radial.x * r, y, leanZ + radial.z * r};
                        fallback = {0, 1, 0};
                        shade = 2.0f; // crisp splintered heartwood rim
                    } else if (ring <= 20) {
                        // Deep recessed dark rotted hollow wall.
                        const double rimR = outerR[11] * scaleR * (1.0 + 0.5 * barkRib);
                        const double holR[4] = {0.60, 0.54, 0.42, 0.24};
                        const double holT[4] = {0.0, 0.36, 0.72, 0.96};
                        const UINT k = ring - 17;
                        const double topHolY = rimY - 0.026 - 0.18 * std::max(0.0, rimJag);
                        const double botHolY = 0.12;
                        const double y = topHolY + (botHolY - topHolY) * holT[k];
                        const double r = rimR * holR[k] * (1.0 + 0.10 * std::sin(4.0 * theta - phase));
                        const double sCenter = 1.0 - 0.5 * holT[k];
                        p = {leanX * sCenter + radial.x * r, y, leanZ * sCenter + radial.z * r};
                        fallback = radial * -1.0;
                        shade = (k == 0) ? 2.75f : 3.0f; // dark rotted interior (3.0 -> clean heartwood-to-hollow transition)
                    } else {
                        // Bottom center of dark hollow.
                        p = {leanX * 0.45, 0.10, leanZ * 0.45};
                        fallback = {0, 1, 0};
                        shade = 3.0f;
                    }
                    const UINT idx = ring * mainSides + side;
                    pos[idx] = p;
                    fb[idx] = fallback;
                    shades[idx] = shade;
                }
            }
            appendTubeWithNormals(pos, fb, shades, groups, mainRings, mainSides, top);

            // 3 asymmetric curving gnarled buttress surface roots arching out and diving down into the soil.
            const double rootAngles[3] = {phase + 0.15, phase + 2.28, phase + 4.38};
            for (UINT sp = 0; sp < subPieces; ++sp) {
                const double ang = rootAngles[sp];
                const double reach = (wideOld ? 0.48 : 0.43) + 0.055 * std::sin(ang * 2.3);
                const Vec3d dir = {std::cos(ang), 0.0, std::sin(ang)};
                const Vec3d perp = {-dir.z, 0.0, dir.x};
                const double wander = (sp == 1 ? -0.07 : 0.06);
                const Vec3d p0 = dir * 0.09 + Vec3d{0.0, 0.23, 0.0};
                const Vec3d p1 = dir * (reach * 0.56) + perp * wander + Vec3d{0.0, 0.17, 0.0};
                const Vec3d p2 = dir * reach + perp * (wander * 0.35) + Vec3d{0.0, 0.005, 0.0};
                buildSecondaryTube(p0, p1, p2, 0.098 * scaleR, 0.024 * scaleR,
                                   phase + 1.9 * sp, false, false, true, top);
            }
        } else {
            // ================= FALLEN NURSE LOGS (0..2) & BRANCHES / DRIFTWOOD (5..7) =================
            const double trunkR = twig
                ? (0.052 - 0.004 * (variant - 5))
                : (variant == 0 ? 0.128 : variant == 1 ? 0.136 : 0.112);
            const bool hollowButt = (variant == 1); // Variant 1: iconic hollowed-out old decaying forest nurse log
            const double halfLen = twig ? 0.50 : 0.52;
            const double buttFlare = twig ? 0.12 : (variant == 0 ? 1.05 : variant == 1 ? 0.85 : 0.65);

            // Organic taper along the fallen trunk or crooked bough.
            auto radiusProfile = [&](double u) {
                const double uc = clamp01(u);
                const double baseTaper = twig ? (1.12 - 0.56 * uc) : (1.05 - 0.27 * uc);
                const double undulate = 0.045 * std::sin(uc * 3.2 * pi + phase);
                return trunkR * std::max(baseTaper + undulate, 0.32);
            };

            // Curved natural spine: organic lateral bow/S-curve + terrain-hugging bottom profile.
            auto spinePos = [&](double u) -> Vec3d {
                const double x = -halfLen + (2.0 * halfLen) * u;
                const double uc = clamp01(u);
                double z = 0.0;
                double yArch = 0.0;
                if (!twig) {
                    if (variant == 0) {
                        z = 0.062 * std::sin(uc * pi) + 0.020 * std::sin(uc * 2.0 * pi + 0.35);
                        yArch = 0.006 * std::sin(uc * pi);
                    } else if (variant == 1) {
                        z = -0.052 * std::sin(uc * pi) + 0.034 * std::sin(uc * 2.0 * pi - 0.45);
                        yArch = 0.004 * std::sin(uc * pi);
                    } else {
                        z = 0.082 * std::sin(uc * pi - 0.25) - 0.024 * std::cos(uc * pi);
                        yArch = 0.014 * std::sin(uc * pi);
                    }
                } else {
                    const double sign = (variant % 2 == 0) ? 1.0 : -1.0;
                    z = sign * (0.075 * std::sin(uc * pi) + 0.042 * std::sin(uc * 2.2 * pi + phase));
                    yArch = 0.010 * std::sin(uc * pi + 0.4);
                }
                // Keep bottom of trunk seated evenly along y ~ 0 so neither end hovers above the forest floor.
                const double y = radiusProfile(uc) + yArch;
                return {x, y, z};
            };

            auto spineTangent = [&](double u) -> Vec3d {
                const double eps = 0.004;
                return safeNormalize(spinePos(u + eps) - spinePos(u - eps), {1, 0, 0});
            };

            // Smooth cross-section frame along the curved spine.
            auto spineFrame = [&](double u, Vec3d& T, Vec3d& A, Vec3d& B) {
                T = spineTangent(u);
                A = safeNormalize(Cross(T, {0, 1, 0}), {0, 0, 1});
                B = safeNormalize(Cross(T, A), {0, -1, 0});
            };

            std::vector<Vec3d> pos(mainVerts), fb(mainVerts);
            std::vector<float> shades(mainVerts);
            std::vector<int> groups(mainRings, 1);
            // Smooth groups: [0..3] left fracture/cavity, [4..17] fluted bark body, [18..21] right fracture.
            for (UINT r = 0; r <= 3; ++r) groups[r] = 0;
            for (UINT r = 4; r <= 17; ++r) groups[r] = 1;
            for (UINT r = 18; r <= 21; ++r) groups[r] = 2;

            const double leftJagAmp = twig ? 0.048 : (hollowButt ? 0.068 : 0.062);
            const double rightJagAmp = twig ? 0.055 : 0.082;

            for (UINT ring = 0; ring < mainRings; ++ring) {
                for (UINT side = 0; side < mainSides; ++side) {
                    const double theta = tau * side / mainSides;
                    const double jL = jaggedSplinter(theta, phase + 0.3, leftJagAmp);
                    const double jR = jaggedSplinter(theta, phase + 2.7, rightJagAmp);

                    double u = 0.0;
                    double rFactor = 1.0;
                    float shade = 0.94f;
                    bool isLeftCap = false, isRightCap = false;

                    if (ring <= 3) {
                        isLeftCap = true;
                        if (hollowButt) {
                            // Deep dark rotted hollow cavity inside the wide -x end of Variant 1!
                            if (ring == 0) {
                                u = 0.21; rFactor = 0.0; shade = 3.0f;
                            } else if (ring == 1) {
                                u = 0.125 + 0.25 * jL; rFactor = 0.54; shade = 2.95f;
                            } else if (ring == 2) {
                                u = 0.024 + 0.84 * jL; rFactor = 0.78; shade = 2.0f;
                            } else {
                                u = jL; rFactor = 0.985; shade = 2.0f;
                            }
                        } else {
                            // Jagged stepped splintered broken end (never a flat laser-cut disc!).
                            const double coreShift = (variant == 0) ? 0.036 : -0.026;
                            if (ring == 0) {
                                u = coreShift; rFactor = 0.0; shade = (variant == 0) ? 2.85f : 2.0f;
                            } else if (ring == 1) {
                                u = 0.016 + 0.55 * jL; rFactor = 0.44; shade = 2.0f;
                            } else if (ring == 2) {
                                u = -0.010 + 0.88 * jL; rFactor = 0.78; shade = 2.0f;
                            } else {
                                u = jL; rFactor = 0.988; shade = 2.0f;
                            }
                        }
                    } else if (ring <= 17) {
                        // Main curved fluted bark body: monotone u blend guarantees zero quad folding.
                        const double s = double(ring - 4) / 13.0;
                        const double oms = 1.0 - s;
                        u = s + (oms * oms * oms) * jL + (s * s * s) * jR;
                        rFactor = 1.0;
                    } else {
                        isRightCap = true;
                        const bool rottedRightPith = hollowButt;
                        if (ring == 18) {
                            u = 1.0 + jR; rFactor = 0.988; shade = 2.0f;
                        } else if (ring == 19) {
                            u = 1.0 + 0.92 * jR + 0.014; rFactor = 0.73; shade = 2.0f;
                        } else if (ring == 20) {
                            u = 1.0 + 0.62 * jR - 0.012; rFactor = 0.40; shade = rottedRightPith ? 2.75f : 2.0f;
                        } else {
                            u = 1.0 + (rottedRightPith ? -0.055 : 0.028); rFactor = 0.0; shade = rottedRightPith ? 3.0f : 2.0f;
                        }
                    }

                    Vec3d T, A, B;
                    spineFrame(u, T, A, B);
                    const Vec3d centre = spinePos(u);
                    const double fl = barkFlute(theta, u, phase, buttFlare, twig);
                    const double rOuter = radiusProfile(u) * (1.0 + fl);
                    const double r = rOuter * rFactor;
                    const Vec3d outward = A * std::cos(theta) + B * std::sin(theta);

                    if (!isLeftCap && !isRightCap) {
                        // Subtle baked crevice occlusion in deep bark flutes & buttress valleys.
                        shade = float(std::max(0.76, std::min(1.10, 0.93 + 0.60 * fl)));
                    }

                    const UINT idx = ring * mainSides + side;
                    pos[idx] = centre + outward * r;
                    fb[idx] = isLeftCap ? (T * -1.0) : isRightCap ? T : outward;
                    shades[idx] = shade;
                }
            }
            appendTubeWithNormals(pos, fb, shades, groups, mainRings, mainSides, top);

            // Secondary pieces 1..3: organic forward-sweeping broken limb stubs, gnarled snags,
            // grounding buttress root spurs, or acute-angled natural branch forks (ZERO blunt sausages!).
            if (!twig) {
                for (UINT sp = 0; sp < subPieces; ++sp) {
                    if (sp == 2 && (variant == 0 || variant == 1)) {
                        // Grounding buttress root spur flaring off the -x butt end into the forest floor.
                        const double uAtt = (variant == 0) ? 0.08 : 0.10;
                        const Vec3d rootStart = spinePos(uAtt);
                        const double sideSign = (variant == 0) ? 1.0 : -1.0;
                        const Vec3d p0 = rootStart + Vec3d{0.0, -0.015, 0.0};
                        const Vec3d p1 = rootStart + Vec3d{-0.08, -0.02, sideSign * 0.14};
                        const Vec3d p2 = rootStart + Vec3d{-0.17, -trunkR * 1.15, sideSign * 0.24};
                        buildSecondaryTube(p0, p1, p2, trunkR * 0.34, trunkR * 0.10,
                                           phase + 2.1 * sp, true, false, true, top);
                    } else {
                        // Broken limb stubs / weathered low side forks sweeping naturally FORWARD along the trunk!
                        const double uAtt = (sp == 0) ? (0.31 + 0.04 * variant)
                                          : (sp == 1) ? (0.61 + 0.03 * variant)
                                                      : 0.74;
                        const Vec3d att = spinePos(uAtt);
                        const double localR = radiusProfile(uAtt);
                        const double sideSign = ((sp + variant) % 2 == 0) ? 1.0 : -1.0;
                        const bool shortSnag = (sp == 1 && variant != 1);
                        const double reachX = shortSnag ? 0.12 : (sp == 2 ? 0.26 : 0.21);
                        const double reachZ = sideSign * (shortSnag ? 0.14 : (sp == 2 ? 0.17 : 0.22));
                        // Keep stubs naturally low so they hug the log envelope & never turn into tall antennas.
                        const double liftY = shortSnag ? 0.048 : (sp == 2 ? 0.015 : 0.068);
                        const Vec3d p0 = att;
                        const Vec3d p1 = att + Vec3d{reachX * 0.45, liftY * 0.78, reachZ * 0.58};
                        const Vec3d p2 = att + Vec3d{reachX, liftY, reachZ};
                        const double bR = localR * (shortSnag ? 0.30 : (sp == 2 ? 0.34 : 0.33));
                        const double tR = bR * (shortSnag ? 0.34 : 0.38);
                        buildSecondaryTube(p0, p1, p2, bR, tR,
                                           phase + 2.3 * sp, true, true, false, top);
                    }
                }
            } else {
                // Fallen branches & coastal/river driftwood: 3 graceful acute-angled forward forks resting low.
                const double attachU[3] = {0.26, 0.52, 0.72};
                for (UINT sp = 0; sp < subPieces; ++sp) {
                    const double uAtt = attachU[sp];
                    const Vec3d att = spinePos(uAtt);
                    const double localR = radiusProfile(uAtt);
                    const double sideSign = ((sp + variant) % 2 == 0) ? 1.0 : -1.0;
                    const double len = (sp == 0) ? 0.28 : (sp == 1) ? 0.24 : 0.19;
                    const double forkAngle = (0.46 + 0.14 * (sp % 2)) * sideSign; // ~26..35 deg natural forward fork
                    const Vec3d T = spineTangent(uAtt);
                    const Vec3d dir = safeNormalize(Rotate(T, {0, 1, 0}, forkAngle), T);
                    const Vec3d perp = safeNormalize(Cross({0, 1, 0}, dir), {0, 0, 1});
                    const double lift = (sp == 1) ? 0.032 : 0.014;
                    const Vec3d p0 = att;
                    const Vec3d p1 = att + dir * (len * 0.52) + perp * (sideSign * 0.025) + Vec3d{0, lift * 0.85, 0};
                    const Vec3d p2 = att + dir * len + Vec3d{0, lift * 0.65, 0};
                    buildSecondaryTube(p0, p1, p2, localR * 0.54, localR * 0.18,
                                       phase + 1.7 * sp, true, true, false, top);
                }
            }
        }

        const float effHeight = float(std::max(top, 0.06));
        for (size_t i = first; i < vertices.size(); ++i)
            vertices[i].height = effHeight;
    }
}
