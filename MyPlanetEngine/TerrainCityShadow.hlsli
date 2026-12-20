// Both terrain profiles sample the same directional maps in camera-relative metres.
Texture2D<float> citySunMap : register(t53);
Texture2D<float> charSunMap : register(t54);
float CityShadowOn(float3 p){
    [branch] if(cityLandGrid.w<.5)return 1;
    float4 c=mul(float4(p,1),citySunShadow);float3 q=c.xyz/c.w;
    float2 uv=q.xy*float2(.5,-.5)+.5;
    if(any(uv<0)||any(uv>1)||q.z<0||q.z>1)return 1;
    float lit=0;
    [unroll]for(int y=-1;y<=1;++y)[unroll]for(int x=-1;x<=1;++x){
        int2 t=int2(uv*4096)+int2(x,y);
        float d=all(t>=0)&&all(t<4096)?citySunMap.Load(int3(t,0)):1;
        lit+=smoothstep(q.z-.00012,q.z-.00002,d);
    }
    float edge=min(min(uv.x,uv.y),min(1-uv.x,1-uv.y));
    return lerp(1,lit/9,smoothstep(0,.045,edge));
}
float CharShadowOn(float3 p){
    [branch] if(charShadowInfo.x<.5)return 1;
    float4 c=mul(float4(p,1),charSunShadow);float3 q=c.xyz/max(c.w,1e-6);
    float2 uv=q.xy*float2(.5,-.5)+.5;
    if(any(uv<0)||any(uv>1)||q.z<0||q.z>1)return 1;
    // A box centred on the nearest texel produces visible squares under
    // the boots. Reconstruct comparison *coverage*, not depth. This
    // quadratic B-spline keeps the existing nine taps and has continuous
    // value and slope as a footprint crosses a shadow texel boundary.
    const int side=int(round(1.0/max(charShadowInfo.y,1e-5)));
    const float2 texel=uv*side;
    const int2 base=int2(floor(texel));
    const float2 f=frac(texel);
    const float2 l=.5*(1.-f)*(1.-f),r=.5*f*f,m=1.-l-r;
    const float3 wx=float3(l.x,m.x,r.x),wy=float3(l.y,m.y,r.y);
    const float footprint=charShadowInfo.y/max(length(float3(charSunShadow[0][0],charSunShadow[1][0],charSunShadow[2][0])),1.e-6);
    const float bias=clamp(footprint*.038,.000073,.00045);
    float lit=0;
    [unroll]for(int y=0;y<3;++y)[unroll]for(int x=0;x<3;++x){
        const int2 t=clamp(base+int2(x-1,y-1),0,side-1);
        const float d=charSunMap.Load(int3(t,0));
        lit+=wx[x]*wy[y]*smoothstep(q.z-1.44*bias,q.z-.56*bias,d);
    }
    float edge=min(min(uv.x,uv.y),min(1-uv.x,1-uv.y));
    return lerp(1,lit,smoothstep(0,.045,edge));
}
