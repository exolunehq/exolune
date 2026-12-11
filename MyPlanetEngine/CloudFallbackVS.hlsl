// Emits one point per deferred cloud fallback pixel compacted by PSCloudResolve.
ByteAddressBuffer cloudFallbackList : register(t55);

cbuffer CloudFallbackScreen : register(b2)
{
    float2 invScreenSize;
};

struct CloudFallbackVSOut
{
    float4 position : SV_POSITION;
    nointerpolation uint4 item0 : TEXCOORD0;
    nointerpolation float4 item1 : TEXCOORD1;
};

CloudFallbackVSOut VSMain(uint vid : SV_VertexID)
{
    CloudFallbackVSOut o;
    if (vid >= 1048576u)
    {
        o.position = float4(2.0, 2.0, 0.0, 1.0);
        o.item0 = 0u;
        o.item1 = 0.0;
        return o;
    }
    const uint4 item0 = cloudFallbackList.Load4(32u * vid);
    const float4 item1 = asfloat(cloudFallbackList.Load4(32u * vid + 16u));
    const float px = float(item0.x & 0xFFFu) + 0.5;
    const float py = float((item0.x >> 12u) & 0xFFFu) + 0.5;
    o.position = float4(px * invScreenSize.x * 2.0 - 1.0, 1.0 - py * invScreenSize.y * 2.0, 0.0, 1.0);
    o.item0 = item0;
    o.item1 = item1;
    return o;
}
