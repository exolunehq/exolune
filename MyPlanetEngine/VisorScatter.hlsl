// Angularly filtered, already exposed scene light for the eye focused beyond the glass.
Texture2D<float4> scene : register(t0);
SamplerState linearClamp : register(s0);
cbuffer FilterFrame : register(b2) { float2 texel; }
float4 PSMain(float4 pixel : SV_Position) : SV_Target {
    float3 light = 0;
    [unroll] for (int y=0;y<4;++y)
    [unroll] for (int x=0;x<4;++x) {
        const float2 tap = ((float2(x,y)+0.5)/4.0-0.5)*texel;
        light += scene.SampleLevel(linearClamp,pixel.xy*texel+tap,0).rgb;
    }
    return float4(min(light/16.0,65000.0),1);
}
