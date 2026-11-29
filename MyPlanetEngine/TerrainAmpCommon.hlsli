// TerrainAmpCommon.hlsli - strictly per-frame, bit-exact watertight 8x8 cliff/ledge micro-geometry & complementary
// pixel-shader geological strata/crag field (docs/recherche-geometrie-proximite.md). Zero cross-frame caches.
#ifndef TERRAIN_AMP_COMMON_HLSLI
#define TERRAIN_AMP_COMMON_HLSLI

static const float AMP_MAX_CELL         = 4.5;   // active when cellSize < 4.5 m (~430 m from camera)
static const float AMP_FADE_CELL        = 2.4;   // full amplitude at cellSize <= 2.4 m
static const float AMP_MAX_DISPLACEMENT = 1.35;  // bounded outward displacement (m) to prevent self-folding
static const uint  AMP_MAX_QUADS        = 65536u;

struct CliffMicro
{
    float  displacement; // metres along outward wall direction D_wall (exact zero spatial mean)
    float3 gradPlanet;   // analytical gradient dR/dq in planet frame
    float  cavity;       // [0.58..1.0] undercut shadow beneath overhanging ledges & inside diaclase joints
};

float CliffBandWeight(float lambda, float subCell, float footprint, bool shadingPass)
{
    const float g = smoothstep(6.0 * subCell, 10.0 * subCell, lambda);
    if (!shadingPass)
        return g;
    const float s = smoothstep(2.0 * footprint, 4.0 * footprint, lambda);
    return s * (1.0 - g); // complementary partition: geom + shade == smoothstep(2*fp, 4*fp, lambda)
}

// Planet-lattice, anchor-invariant, zero-mean geological micro-relief (ledges + lenses + diaclase joints + angular crags).
// Shared by TerrainAmpVertex.hlsl (3D sub-vertex displacement) and PixelShader.hlsl (complementary normal & cavity).
CliffMicro EvalCliffMicro(float3 q, float elevation, float3 upPlanet, float geologyX,
                          float subCell, float footprint, bool shadingPass)
{
    CliffMicro r;
    r.displacement = 0.0;
    r.gradPlanet = 0.0;
    r.cavity = 1.0;

    // Early out when even the coarsest 8 m band cannot contribute.
    if (CliffBandWeight(8.0, subCell, footprint, shadingPass) <= 1e-4
        && CliffBandWeight(6.0, subCell, footprint, shadingPass) <= 1e-4
        && CliffBandWeight(3.2, subCell, footprint, shadingPass) <= 1e-4
        && CliffBandWeight(2.2, subCell, footprint, shadingPass) <= 1e-4)
        return r;

    const float unitLog = log2(detailOrigin.w); // 6.0 (64 m)
    const int uLog = (int)round(unitLog);

    // 1. Align ledges with rock colour strata via 2 coarse strata warp octaves (64 m, 16 m).
    float sShift = 0.0;
    float3 sGrad = 0.0;
    [unroll] for (int o = 0; o < 2; ++o)
    {
        const int j = uLog - (6 - 2 * o); // 64 m, 16 m
        const float lam = exp2(unitLog - (float)j);
        uint3 c; float3 w;
        LatticePoint(q, j, c, w);
        const float4 n = NoiseValueGradient(c + (uint)j * 0x9E3779B9u + 0x5713u, w);
        const float st = STRATA_SLOPE * (o == 0 ? 0.30 : 0.22);
        sShift += st * lam * n.w;
        sGrad  += st * n.xyz;
    }
    const float s = elevation - sShift;
    const float3 ds = upPlanet - sGrad;

    // 2. Lateral bed lenses (16 m) + vertical diaclase block joints (4 m): breaks up uniform horizontal stripes.
    uint3 cL, cB; float3 wL, wB;
    LatticePoint(q, uLog - 4, cL, wL);
    const float4 lensN = NoiseValueGradient(cL + 0x4E1Du, wL);
    const float lensMask = smoothstep(-0.28, 0.36, lensN.w);

    LatticePoint(q, uLog - 2, cB, wB);
    const float4 blkN = NoiseValueGradient(cB + 0x7A3Bu, wB);
    const float joint = 1.0 - exp(-16.0 * blkN.w * blkN.w); // narrow clefts where blkN.w ~ 0
    const float blockMod = lerp(0.35, 1.0, joint);

    // Rock-type modulation: bedded sediments (geologyX >= 0) favour overhanging ledges; crystalline/volcanic (< 0) favour angular crags.
    const float bedded = smoothstep(-0.35, 0.25, geologyX);

    // 3. Two asymmetric zero-mean stratigraphic ledge bands (6.0 m macro-ledges, 2.2 m micro-ribs).
    static const float periods[2] = { 6.0, 2.2 };
    static const float amps[2]    = { 0.62, 0.22 };
    [unroll] for (int b = 0; b < 2; ++b)
    {
        const float wBand = CliffBandWeight(periods[b], subCell, footprint, shadingPass) * lerp(0.38, 1.0, bedded);
        if (wBand > 1e-4)
        {
            const float u = s / periods[b], k = floor(u), f = u - k;
            const float hBed = frac(sin((k + (float)b * 173.0) * 127.1) * 43758.5453);
            const float hard = lerp(0.22, 1.0, hBed * hBed);
            // Zero-mean overhanging cornice profile: hard protruding upper lip (f ~ 0.72), concave undercut (f ~ 0.22).
            const float ph = 6.2831853 * f;
            const float prof = 0.76 * (sin(ph) - 0.34 * sin(2.0 * ph));
            const float dprof = 0.76 * (6.2831853 / periods[b]) * (cos(ph) - 0.68 * cos(2.0 * ph));
            const float env = wBand * amps[b] * hard * lensMask * blockMod;
            r.displacement += env * prof;
            r.gradPlanet   += env * dprof * ds;
            r.cavity       *= 1.0 - 0.26 * wBand * hard * lensMask * saturate(-prof);
        }
    }

    // 4. Two zero-mean angular crag / outcrop rib bands (8.0 m & 3.2 m) for granite faces, basalt cliffs & rocky hills.
    static const float cragLam[2] = { 8.0, 3.2 };
    static const float cragAmp[2] = { 0.48, 0.19 };
    const int cragJ[2] = { uLog - 3, uLog - 2 };
    [unroll] for (int m = 0; m < 2; ++m)
    {
        const float wBand = CliffBandWeight(cragLam[m], subCell, footprint, shadingPass) * lerp(1.0, 0.55, bedded);
        if (wBand > 1e-4)
        {
            uint3 c; float3 w;
            LatticePoint(q, cragJ[m], c, w);
            const float4 n = NoiseValueGradient(c + (m == 0 ? 0x91E3u : 0x2F59u), w);
            const float rad = sqrt(n.w * n.w + 0.045);
            const float crag = -(rad - 0.36); // zero-mean protruding angular ribs + sharp crevices
            const float dcrag = -(n.w / rad);
            const float env = wBand * cragAmp[m] * blockMod;
            r.displacement += env * crag;
            r.gradPlanet   += env * dcrag * (n.xyz / exp2(unitLog - (float)cragJ[m]));
            r.cavity       *= 1.0 - 0.16 * wBand * (1.0 - joint);
        }
    }

    r.displacement = clamp(r.displacement, -AMP_MAX_DISPLACEMENT, AMP_MAX_DISPLACEMENT);
    return r;
}

#ifdef TERRAIN_AMP_MESH_HELPERS
float3 AmpNeighbourPos(StructuredBuffer<FaceVertex> verts, uint id, float3 self)
{
    const float3 p = verts[id].pos;
    return (asuint(p.x) & 0x7fffffffu) > 0x7f800000u ? self : p;
}

bool AmpMeshSurface(StructuredBuffer<FaceVertex> verts, float2 xy, out float3 p)
{
    uint4 ids;
    float2 t;
    p = 0.0;
    if (!MeshCell(xy, ids, t))
        return false;
    const float3 a = verts[ids.x].pos, b = verts[ids.y].pos, c = verts[ids.z].pos, d = verts[ids.w].pos;
    if ((asuint(a.x) & 0x7fffffffu) > 0x7f800000u || (asuint(b.x) & 0x7fffffffu) > 0x7f800000u
        || (asuint(c.x) & 0x7fffffffu) > 0x7f800000u || (asuint(d.x) & 0x7fffffffu) > 0x7f800000u)
        return false;
    p = lerp(lerp(a, b, t.x), lerp(c, d, t.x), t.y);
    return true;
}

float2 AmpVertexPlaneXY(uint id)
{
    const uint n = (uint)faceParams.w;
    const uint faceCount = (n + 1u) * (n + 1u);
    const float2 chart = id < faceCount
        ? (float2(id % (n + 1u), id / (n + 1u)) / (float)n * 2.0 - 1.0) * faceParams.x
        : BorderPoint((id - faceCount) % (4u * n), n) * faceParams.x
          * pow(ringParams.y, (float)((id - faceCount) / (4u * n) + 1u));
    return MeshPlanePoint(chart);
}

// Per-vertex deterministic watertight gate: depends ONLY on vertex `id` and its mesh neighbours, so shared edges
// (including face <-> ring 0 and ring r <-> ring r+1) evaluate identically from both adjacent quads.
float4 VertexAmpData(StructuredBuffer<FaceVertex> verts, uint id, out float cellSize, out float3 unitNormal)
{
    const FaceVertex v = verts[id];
    const uint4 nb = MeshNeighbours(id, cellSize);
    unitNormal = v.dir;
    if ((asuint(v.pos.x) & 0x7fffffffu) > 0x7f800000u)
        return float4(v.dir, 0.0);

    const float3 pX0 = AmpNeighbourPos(verts, nb.x, v.pos), pX1 = AmpNeighbourPos(verts, nb.y, v.pos);
    const float3 pY0 = AmpNeighbourPos(verts, nb.z, v.pos), pY1 = AmpNeighbourPos(verts, nb.w, v.pos);
    const float3 nrm = cross(pX1 - pX0, pY1 - pY0);
    const float l2 = dot(nrm, nrm);
    unitNormal = l2 > 0.0 ? nrm * rsqrt(l2) : v.dir;
    if (dot(unitNormal, v.dir) < 0.0)
        unitNormal = -unitNormal;

    if (cellSize >= AMP_MAX_CELL || v.elevation <= 0.0 || v.waterCoverage >= 0.04 || screenRelief.z > 0.0)
        return float4(unitNormal, 0.0);

    // Quick local slope pre-check avoids 4 MeshSurface lookups on ~85% of gentle ground vertices!
    const float localSlope = sqrt(max(1.0 / max(dot(unitNormal, v.dir) * dot(unitNormal, v.dir), 1e-4) - 1.0, 0.0));
    if (localSlope < 0.28)
        return float4(unitNormal, 0.0);

    // Smoothed wall normal over max(6*cellSize, 10 m) baseline so micro-ledges orient to the cliff face cleanly.
    const float2 xy = AmpVertexPlaneXY(id);
    const float base = max(6.0 * cellSize, 10.0);
    float3 wallN = unitNormal;
    float3 px, mx, py, my;
    if (AmpMeshSurface(verts, xy + float2(base, 0.0), px) && AmpMeshSurface(verts, xy - float2(base, 0.0), mx)
        && AmpMeshSurface(verts, xy + float2(0.0, base), py) && AmpMeshSurface(verts, xy - float2(0.0, base), my))
    {
        const float3 w = cross(px - mx, py - my);
        const float wl2 = dot(w, w);
        if (wl2 > 0.0)
            wallN = w * rsqrt(wl2) * (dot(w, v.dir) < 0.0 ? -1.0 : 1.0);
    }

    const float wallSlope = sqrt(max(1.0 / max(dot(wallN, v.dir) * dot(wallN, v.dir), 1e-4) - 1.0, 0.0));
    const float curv = 1.0 - saturate(dot(unitNormal, wallN));
    const float3 upPlanet = v.dir.x * faceX.xyz + v.dir.y * faceY.xyz + v.dir.z * faceZ.xyz;
    float w = smoothstep(AMP_MAX_CELL, AMP_FADE_CELL, cellSize)
            * smoothstep(0.38, 0.72, wallSlope)              // zero on gentle ground (<21 deg), full on rock walls (>36 deg)
            * smoothstep(0.0, 1.8, v.elevation)              // zero at sea waterline
            * (1.0 - smoothstep(0.0, 0.04, v.waterCoverage)) // zero in rivers/lakes
            * (1.0 - CityBank(upPlanet, v.elevation))        // zero on graded city earthworks
            * smoothstep(0.28, 0.05, curv);                  // prevents folding across sharp plateau rims
    return float4(wallN, w);
}
#endif // TERRAIN_AMP_MESH_HELPERS

#endif
