// Planet.hlsli - shared by the terrain compute, vertex and pixel shaders.
// Must match D3DApp::FrameConstants and D3DApp::FaceVertex.
#ifndef PLANET_HLSLI
#define PLANET_HLSLI
#include "TerrainFoldSettings.h"

cbuffer Frame : register(b0)
{
    float4x4 viewProj;   // face-local frame, camera at the origin
    float4   faceX;      // xyz: face-local axis in planet coordinates; w: mesh offset in x (m)
    float4   faceY;      // w: mesh offset in y (m)
    float4   faceZ;      // xyz: nadir axis; w: inverse span of the shifted rings (1/m)
    float4   faceParams; // x: face half-width (m), y: planet radius (m), z: camera height above the face's tangent point (m), w: cells per face side n
    float4   lightDir;   // xyz: sun direction, face-local; w: shading, 0 smooth, 1 faceted (key R), 2 wireframe
    double4  nadir;      // xyz: nadir direction in double precision, for the noise
    float4   ringParams; // x: ring count, y: half-width growth from one ring to the next; z: weight of the fine
                         // grid's normals (docs/spec-rendu-lointain.md), w: its cells per mesh cell
    float4   camRight;   // camera axes, face-local; camRight.w and camUp.w: tangents of the half fields of view
    float4   camUp;
    float4   camForward; // w: 1 to retain nearby off-screen water reflectors, -1 when drawing them
    float4   camPlane;   // xy: camera projected on the face axes (m); z: 1 when the
                         // mesh is the previous frame's, its computed vertices kept (TerrainCompute.hlsl)
    float4   detailOrigin; // xyz: camera minus the detail anchor, planet frame (m); w: anchor unit (m)
    int4     detailAnchor; // xyz: the detail anchor, the multiple of the anchor unit closest to the camera; w: integer surface review flags (HabitatReview.hlsli)
    float4   camVertical;  // xyz: the camera's vertical, face-local; w: camera altitude above sea level (km)
    float4x4 reproject;    // face-local point (w 1) or direction (w 0) -> the previous frame's clip space
    float4   taa;          // x: temporal weight; y: diagnostic view; z: vegetation flags; w: pixel angle (rad)
    // Transported tangent plane for the FFT ocean; waveAxisX.w is its conservative culling margin.
    float4   waveAxisX;
    float4   waveAxisY;
    float4x4 reprojectShip; // the ship's pixels: face-local point -> previous frame's clip space, following the ship
    float4   shipSphere;    // xyz: the ship's centre, face-local from the camera (m); w: its radius, 0 without the ship
    float4x4 shipSunShadow; // face-local point -> the ship's map towards the sun, for its shadow on the ground
    uint4    coordinateInfo; // lengths of the two screenshot-coordinate lines; zero disables the overlay
    uint4    coordinateText[8]; // two rows of 64 ASCII bytes, packed little-endian
    float4   reliefGradients[256]; // immutable noise table; pixel contours use the same literals as compute
    float4   screenRelief; // the screen relief (ScreenRelief.hlsl): xy its texels across, z its weight (0: off),
                           // w the pixels per texel side
    uint4    erosionMode;  // x: the erosion shown, key 1 (Relief.hlsli, ErosionMode): 2 full, 1 ravines only, 0 none;
                           // y: 1 when the screen relief covers every pixel at full weight (FineTerrain.hlsl);
                           // z: 1 once the rivers' map is computed; w: nearby airless body index + 1, or 0 for Exolune
    float4   foliageWind; // xyz: local climate wind in the face frame (m/s); w: shared weather clock (s)
    float4   celestialPosition[7]; // camera-relative face frame, km; radius in w
    float4   celestialSurface[7]; // linear diffuse reflectance; body kind in w
    float4   celestialLight[7]; // direction to the finite sun; solar irradiance / pi in w
    float4   celestialFlux[7]; // received irradiance at the camera, including phase and planet eclipse; w: the same on
                               // Exolune's ground below the camera, per unit albedo (Moonlight, Celestial.hlsli)
    float4x4 cityFromFace,citySunShadow;
    float4 cityLandGrid; // xy origin, z cell size, w enabled
    uint4 cityLandBits[512]; // 256 x 256 occupied cells, natural-object exclusion only
    // City earthworks (CityGrade.hlsli): the anchor direction, east and north in the planet frame.
    double4 cityUp;       // w: edge rounding (m): the talus reaches its slope over this distance
    float4 cityEast;      // w: talus knee (m)
    float4 cityNorth;     // w: pad count, 0 without earthworks
    float4 cityGradeGrid; // xy: index origin (m, city frame), z: cell size (m), w: default talus slope
    float4 cityPads[1800]; // per pad: centre xy, yaw, talus slope; half extents, corner radius, height
    uint4 cityGradeCells[256]; // 32 x 32 cells: first index | count << 16
    uint4 cityGradeIndex[768]; // pad indices, 16 bits each
    // The guideway's corridor beyond the land grid (CityLand.hlsli): no tree within its half width of the line.
    float4 cityCorridorInfo;       // x: segment count, y: half width (m), z: box count
    float4 cityCorridorBoxes[24];  // per 8 segments: min xy, max xy (city frame), widened by the half width
    float4 cityCorridor[192];      // segments: start xy, end xy (city frame)
    float4x4 charSunShadow;        // face-local point -> local dynamic character shadow map
    float4 charShadowInfo;         // x: enabled (0 or 1), y: 1 / shadowSize
    float4x4 twinSunShadow;        // face-local point -> the parked twin shuttle's map towards the sun (Ship.h)
    float4 twinShadowInfo;         // x: 1 while the twin is drawn
    float4x4 foliageSunShadow[2];  // face-local point -> cascade 0 / 1 local foliage & rock shadow map
    float4 foliageShadowInfo;      // x: enabled (0 or 1), y: 1 / shadowSize, z: fadeStart (m), w: fadeEnd (m)
    float4 foliageShadowBias;      // x: c0 texel (m), y: c1 texel (m), z: c0 span (m), w: c1 span (m)
    int4 forestChart;
    uint4 forestClock;
    int4 forestBuildPages[2];      // ForestTiles::Frame, two packed page origins per vector
    float4 tuftProjection[2];       // mean overhead/side blade area for open, reed, tussock and woodland tufts
    float4 planetSeason;          // x,y: northern temperature and rain-response phases; w: zero for annual ground flora, otherwise 2 + northern late-spring wave
    float4 emLightPos[2];         // xyz: face-local camera-relative pos (m), w: 1/(range*range) (0 = disabled)
    float4 emLightColor[2];       // rgb: linear HDR intensity (exposure-scaled on CPU), w: soft core radius^2 (m^2)
};

struct FaceVertex
{
    float3 pos;       // relative to the camera, face-local (m)
    float  elevation; // raw noise elevation (m), negative under the sea
    float3 dir;       // unit direction from the planet centre, face-local
    float  roughness; // the relief's roughness, 0 smooth plains to 1 young mountains (Relief.hlsli)
    float  volcanic;  // the fresh volcanic ground, 0 to 1: bare lava, scoria and ash (Volcanoes.hlsli, gVolcanic)
    float  horizon;   // the terrain's horizon toward the sun (rad), for its cast shadow (Horizon.hlsl)
    float  shadow;    // its column's shadow height (m above the sea), for the sun's shafts in the air (Horizon.hlsl)
    float  skyVis;    // relief sky visibility above local tangent plane [0..1] (Horizon.hlsl)
    float4 water;     // xyz: downstream velocity, planet frame; w: water stage above sea level
    float waterDistance; // conservative candidate distance for contour refinement
    float waterDepth, waterCoverage; // mean depth and physical wet fraction of the footprint
    uint corniceSite;     // unsigned half2: rock weight and slope; bits 15/31 mark a tested/displaced vertex
    float corniceOffset;  // physical displacement already present in elevation (m)
    float barMobility;    // dry or submerged mobile river sediment
};

// One shared sample layout for the fine terrain and its normals. Water quantities are premultiplied by wet presence:
// dry mountain heights must never become lake stages, and a coarse dry vertex must not veto fine water.
struct FineSample
{
    float4 terrain; // xyz: position or normal; w: raw bed elevation
    float4 inland;  // wet presence, presence * stage/depth, candidate distance
    float4 flow;    // xyz: wet presence * velocity; decoded only after reconstruction
    float barMobility; // resolved mobile alluvium at the fine terrain sample
};

// The screen relief's texel (ScreenRelief.hlsl): the fine grid's sample, and the ground's own fields there, which the
// vertices carried before: interpolated on triangles sliding under the view, a feature smaller than them changed its
// shape as they slid.
struct ScreenSample
{
    float4 terrain;
    float4 inland;
    float4 flow;
    float4 ground; // x: roughness (gRoughness), sets the slopes hidden below the texel (SlopeSpread); z: river bar mobility; y: fresh volcanic
                   // ground (gVolcanic)
};

float3 InlandSample(float stage, float depth, float coverage)
{
    const float wet = stage > 0.0 && depth > 0.0 ? saturate(coverage) : 0.0;
    // Depth already includes dry area. Dividing this moment by wet gives depth conditional on water being present.
    return float3(wet, wet * stage, wet > 0.0 ? depth : 0.0);
}

struct PSInput
{
    float4 position  : SV_POSITION;
    float3 pos       : POSITION;
    float3 dir       : NORMAL;
    float  elevation : ELEVATION;
    float3 normal    : TEXCOORD1; // from the neighbouring vertices
    float  cellSize  : TEXCOORD2; // mesh cell size around the vertex (m)
    float3 chart     : TEXCOORD3; // spline normals: xy, coordinates in the mesh's chart; z, the chart, 0 the face, 1 the rings
    float  corner    : TEXCOORD4; // rings: cells to the ring's nearest corner
    float4 geology   : TEXCOORD5; // the rock's kind, iron and varnish, by region (Materials.hlsli, Geology); w the fresh
                                  // volcanic ground (FaceVertex)
    float  slopeSpread : TEXCOORD6; // how the slope spreads within the cell (Materials.hlsli, SlopeSpread)
    float3 decision  : TEXCOORD7; // the materials' normal, across DECISION_BASELINE at least (VertexShader.hlsl)
    float3 shore     : TEXCOORD8; // the beach's normal, across SHORE_BASELINE at least (VertexShader.hlsl)
    float shingleHeight : TEXCOORD17; // signed displacement above the supporting coastal terrain (m)
    float2 seaParam : TEXCOORD12;
    float seaHeight : TEXCOORD13;
    float4 water : TEXCOORD14; // xyz: downstream velocity times coverage; w: mobile river sediment
    float4 inland : TEXCOORD15; // premultiplied stage/depth and candidate distance, at shading resolution
    float2 horizon   : TEXCOORD11; // x: sun horizon (rad), y: relief sky visibility [0..1] (Shadows.hlsli)
    float4 cornice   : TEXCOORD9;  // weight, parent slope, offset in the mesh, extra offset after subdivision (m)
#if TERRAIN_FOLD_REVIEW
    float folded     : TEXCOORD10; // marks triangles touching a deformed bed
    float4 foldParent : TEXCOORD16; // applied parent displacement in face metres, uncut source height
#endif
};

#endif
