// Mesh.hlsli - the sliding mesh's layout (docs/log/spec-champ-de-vision.md): the face, then the rings. Shared by
// the vertex shader, the horizon pass, and the atmosphere. Needs Planet.hlsli.
#ifndef MESH_HLSLI
#define MESH_HLSLI

float2 MeshOffset() { return float2(faceX.w, faceY.w); }

float SquareRadius(float2 xy) { return max(abs(xy.x), abs(xy.y)); }

// Translate the face as a block. Along each side of the rings the taper is
// affine, so triangle interpolation remains in the same chart. The horizon
// envelope has zero offset and the last ring still encloses it if it overshoots.
float2 MeshPlanePoint(float2 chart)
{
    const float taper = 1.0 - max(0.0, SquareRadius(chart) - faceParams.x) * faceZ.w;
    return chart + taper * MeshOffset();
}

float2 MeshChartPoint(float2 plane)
{
    const float2 offset = MeshOffset();
    const float2 fromFace = plane - offset;
    if (SquareRadius(fromFace) <= faceParams.x || all(offset == 0.0)) return fromFace;
    const float2 shear = offset * faceZ.w;
    const float2 fromOrigin = fromFace - shear * faceParams.x;
    const float2 side = abs(fromOrigin) / (1.0 - sign(fromOrigin) * shear);
    const float radius = max(side.x, side.y);
    return fromFace + shear * (radius - faceParams.x);
}

// The same samples cover a margin beyond the face so the fine reconstruction
// can cross the mesh chart boundary without changing its sample count.
float FineGridHalfWidth() { return 1.16 * faceParams.x; }
float FineGridCell() { return 2.0 * FineGridHalfWidth() / (faceParams.w * ringParams.w); }
float2 FineGridIndex(float2 local)
{
    return (0.5 + local / (2.0 * FineGridHalfWidth())) * (faceParams.w * ringParams.w);
}
float FineGridShare(float2 local)
{
    // Separable fades keep the gradient continuous as a hillside crosses a corner.
    const float2 share = 1.0 - smoothstep(0.92, 1.14, abs(local) / faceParams.x);
    return share.x * share.y;
}

// Point number b of the border of the square [-1, 1]^2 cut in n cells per side, going round:
// bottom, right, top, left.
float2 BorderPoint(uint b, uint n)
{
    const uint side = b / n;
    const float t = (float)(b % n) / n * 2.0 - 1.0;
    return side == 0 ? float2(t, -1.0)
         : side == 1 ? float2(1.0, t)
         : side == 2 ? float2(-t, 1.0)
         :             float2(-1.0, -t);
}

// Vertex number b of the face's border, going round like the rings: bottom, right, top, left.
// Same as FaceBorderVertex in D3DApp.cpp.
uint FaceBorderVertex(uint b, uint n)
{
    const uint side = b / n, t = b % n;
    const uint i = side == 0 ? t : side == 1 ? n : side == 2 ? n - t : 0;
    const uint j = side == 0 ? 0 : side == 1 ? t : side == 2 ? n : n - t;
    return j * (n + 1) + i;
}

// Border number of the face vertex (i, j), which lies on the border: the inverse of FaceBorderVertex.
uint BorderNumber(uint i, uint j, uint n)
{
    return j == 0 && i < n ? i : i == n && j < n ? n + j : j == n && i > 0 ? 3 * n - i : 4 * n - j;
}

// Vertex number b of ring number ring, the face's border being ring 0.
uint RingVertex(uint ring, uint b, uint n)
{
    b %= 4 * n;
    return ring == 0 ? FaceBorderVertex(b, n) : (n + 1) * (n + 1) + (ring - 1) * 4 * n + b;
}

// The four vertices around the chart point and its bilinear weights between them: x, y along the row; z, w the
// next row. False beyond the outermost ring.
bool MeshChartCell(float2 xy, out uint4 ids, out float2 t)
{
    const uint n = (uint)faceParams.w;
    const float halfWidth = faceParams.x, s = SquareRadius(xy);
    ids = 0;
    t = 0.0;
    if (s <= halfWidth)
    {
        const float2 f = (xy / halfWidth + 1.0) * (0.5 * n);
        const uint2 c = (uint2)clamp(floor(f), 0.0, n - 1.0);
        t = f - c;
        const uint i = c.y * (n + 1) + c.x;
        ids = uint4(i, i + 1, i + n + 1, i + n + 2);
        return true;
    }
    const float ring = log2(s * rcp(halfWidth)) * rcp(log2(ringParams.y)); // 0 on the face's border
    if (ring >= ringParams.x)
        return false;
    // Along the square's border, as BorderPoint goes round: bottom, right, top, left.
    const float invS = rcp(s);
    const float b = 0.5 * n * (-xy.y >= abs(xy.x) ? 1.0 + xy.x * invS
                             : xy.x >= abs(xy.y)  ? 3.0 + xy.y * invS
                             : xy.y >= abs(xy.x)  ? 5.0 - xy.x * invS
                             :                      7.0 - xy.y * invS);
    const uint r = (uint)ring, k = (uint)b;
    t = float2(b - k, ring - r);
    const uint perim = 4u * n;
    const uint k0 = k >= perim ? 0u : k;
    const uint k1 = k0 + 1u >= perim ? 0u : k0 + 1u;
    const uint faceCount = (n + 1u) * (n + 1u);
    if (r > 0u)
    {
        const uint base0 = faceCount + (r - 1u) * perim;
        const uint base1 = base0 + perim;
        ids = uint4(base0 + k0, base0 + k1, base1 + k0, base1 + k1);
    }
    else
    {
        ids = uint4(FaceBorderVertex(k0, n), FaceBorderVertex(k1, n), faceCount + k0, faceCount + k1);
    }
    return true;
}

bool MeshCell(float2 xy, out uint4 ids, out float2 t)
{
    return MeshChartCell(MeshChartPoint(xy), ids, t);
}

float Bilinear(float4 v, float2 t)
{
    return lerp(lerp(v.x, v.y, t.x), lerp(v.z, v.w, t.x), t.y);
}

// The four neighbours of vertex id, two along each mesh direction: along the row and the column on the face;
// along the ring and from one ring to the next. A missing neighbour (outermost ring) is the vertex itself.
// x, y: one direction; z, w: the other. cellSize: the mesh cell there (m).
uint4 MeshNeighbours(uint id, out float cellSize)
{
    const uint n = (uint)faceParams.w;
    const uint ringCount = (uint)ringParams.x;
    const uint faceCount = (n + 1) * (n + 1);
    if (id < faceCount)
    {
        const uint i = id % (n + 1), j = id / (n + 1);
        const uint outward = ringCount > 0 ? RingVertex(1, BorderNumber(i, j, n), n) : id;
        cellSize = 2.0 * faceParams.x / n;
        return uint4(i > 0 ? id - 1 : outward, i < n ? id + 1 : outward,
                     j > 0 ? id - (n + 1) : outward, j < n ? id + (n + 1) : outward);
    }
    const uint perim = 4u * n;
    const uint rel = id - faceCount;
    const uint ring = rel / perim + 1u, b = rel - (ring - 1u) * perim;
    cellSize = 2.0 * faceParams.x * exp2(ring * log2(ringParams.y)) / n;
    const uint base = faceCount + (ring - 1u) * perim;
    const uint bPrev = b == 0u ? perim - 1u : b - 1u;
    const uint bNext = b + 1u >= perim ? 0u : b + 1u;
    const uint inward = ring == 1u ? FaceBorderVertex(b, n) : base - perim + b;
    const uint outward = ring < ringCount ? base + perim + b : id;
    return uint4(base + bPrev, base + bNext, inward, outward);
}

#endif
