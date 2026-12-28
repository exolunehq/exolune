// Bounded, current-frame contact lighting. AO removes indirect light only;
// short sun rays remove direct light only. No temporal history or scene colour
// is used to choose an occluder. Posed limbs supplement the depth samples.
#include "Planet.hlsli"

float3 ContactRay(float2 pixel,float2 dimensions) {
    const float2 ndc=(pixel+0.5)/dimensions*float2(2,-2)+float2(-1,1);
    return normalize(camForward.xyz+camRight.xyz*(ndc.x*camRight.w)+camUp.xyz*(ndc.y*camUp.w));
}

#ifndef CONTACT_RESOLVE
#include "AirlessRockShadow.hlsli"
Texture2D<float4> contactScene:register(t0);
RWTexture2D<float2> contactOutput:register(u2);

cbuffer CharacterContacts:register(b1) {
    uint4 contactInfo;
    float4 contactJoints[12*8];
};

// Project the nearest section of a tapered capsule onto the receiving
// hemisphere. The cosine term rejects the inside of a boot on its own skin.
float LimbOcclusion(float3 p,float3 n,float4 a,float4 b) {
    float3 axis=b.xyz-a.xyz;
    float t=saturate(dot(p-a.xyz,axis)/max(1e-6,dot(axis,axis)));
    float4 c=lerp(a,b,t);
    float3 v=c.xyz-p;
    float invD=rsqrt(max(dot(v,v),1e-6));
    float r=c.w*invD;
    return saturate(dot(n,v)*invD)*saturate(r*r);
}
float CharacterVisibility(float3 p,float3 n) {
    float occlusion=0;
    [loop] for(uint i=0;i<contactInfo.x;++i) {
        uint j=i*8;
        float4 hip=contactJoints[j];
        float3 v=hip.xyz-p;
        float d2=dot(v,v);
        [branch] if(d2<2.89) {
            float w=(1-smoothstep(1.44,2.89,d2))*(1-smoothstep(144.,324.,dot(hip.xyz,hip.xyz)));
            float body=.64*LimbOcclusion(p,n,hip,contactJoints[j+1]);
            [unroll] for(uint side=0;side<2;++side) {
                uint k=j+2+side*3;
                float4 knee=contactJoints[k],heel=contactJoints[k+1],ball=contactJoints[k+2];
                body+=.42*LimbOcclusion(p,n,hip,knee)
                    +.58*LimbOcclusion(p,n,knee,heel)
                    +1.25*LimbOcclusion(p,n,heel,ball);
            }
            occlusion+=body*w;
        }
    }
    return max(.23,exp2(-1.6*occlusion));
}

float3 ContactPoint(int2 pixel,uint2 dimensions) {
    pixel=clamp(pixel,int2(0,0),int2(dimensions)-1);
    return ContactRay(pixel,dimensions)*(abs(contactScene.Load(int3(pixel,0)).a)*1000.0);
}

[numthreads(8,8,1)]
void CSMain(uint2 id:SV_DispatchThreadID) {
    uint width,height;contactScene.GetDimensions(width,height);
    const uint2 dimensions=uint2(width,height);
    if (any(id>=(dimensions+1)/2)) return;
    const int2 pixel=min(int2(id*2+1),int2(dimensions)-1);
    contactOutput[id]=1.0;
    const float signedDepth=contactScene.Load(int3(pixel,0)).a;
    const float depth=signedDepth*1000.0;
    if (depth<=0.1 || depth>=192.0) return; // sky, water and distant scene
    const float3 p=ContactRay(pixel,dimensions)*depth;
    const float3 left=ContactPoint(pixel-int2(2,0),dimensions)-p,right=ContactPoint(pixel+int2(2,0),dimensions)-p;
    const float3 above=ContactPoint(pixel-int2(0,2),dimensions)-p,below=ContactPoint(pixel+int2(0,2),dimensions)-p;
    const float3 dx=dot(left,left)<dot(right,right)?-left:right;
    const float3 dy=dot(above,above)<dot(below,below)?-above:below;
    float3 normal=cross(dy,dx);const float length2=dot(normal,normal);
    // Thin alpha silhouettes with unrelated depth neighbours cannot establish
    // a surface normal; keep them neutral instead of making a black fringe.
    if (length2<1e-12 || max(length(dx),length(dy))>max(0.10,0.08*depth)) return;
    normal*=rsqrt(length2);if (dot(normal,p)>0.0) normal=-normal;
    const float radius=clamp(0.65+0.04*depth,0.75,2.2);
    const float pixelRadius=min(radius/max(depth*taa.w,1e-4),128.0);
    const float2 directions[8]={float2(1,0),float2(.7071,.7071),float2(0,1),float2(-.7071,.7071),
        float2(-1,0),float2(-.7071,-.7071),float2(0,-1),float2(.7071,-.7071)};
    const float rot=frac(dot(float2(id),float2(0.06711056,0.00583715))*52.9829189)*0.39269908;
    float sr,cr; sincos(rot,sr,cr);
    const float stepFractions[3]={0.14,0.42,1.0};
    float obscurance=0.0;
    [unroll] for (uint direction=0;direction<8;++direction) {
        const float2 baseDir=directions[direction];
        const float2 dir=float2(baseDir.x*cr-baseDir.y*sr,baseDir.x*sr+baseDir.y*cr);
        float horizon=0.0;
        [unroll] for (uint step=0;step<3;++step) {
            const float fraction=stepFractions[step];
            const int2 samplePixel=pixel+int2(round(dir*max(2.0,pixelRadius*fraction)));
            if (any(samplePixel<0) || any(samplePixel>=int2(dimensions))) continue;
            const float sampleDepth=contactScene.Load(int3(samplePixel,0)).a*1000.0;
            if (sampleDepth<=0.1) continue;
            const float3 delta=ContactRay(samplePixel,dimensions)*sampleDepth-p;
            const float distance2=dot(delta,delta);
            if (distance2<1e-6 || distance2>radius*radius) continue;
            const float angle=max(dot(normal,delta)*rsqrt(distance2)-0.05,0.0);
            horizon=max(horizon,angle*sqrt(saturate(1.0-distance2/(radius*radius))));
        }
        obscurance+=horizon*horizon;
    }
    float ao=saturate(1.0-0.85*obscurance/8.0),sunVisibility=1.0;
    [branch] if(depth<20 && contactInfo.x>0)ao*=CharacterVisibility(p,normal);
    const float bias=max(0.015,depth*taa.w*0.5);
    // Inside the lunar rock map, long, isolated probes duplicate the cast
    // shadow as detached dark spots. Spend the same six probes on pebble feet.
    float4 rockClip;
    const float rockWeight=AirlessRockWeight(p,depth,rockClip);
    [unroll] for (uint step=0;step<6;++step) {
        const float distance=lerp(0.04*pow(2.18,float(step)),.025+.035*step,rockWeight);
        const float3 probe=p+normal*bias+lightDir.xyz*distance;
        const float4 clip=mul(float4(probe,1),viewProj);
        const float2 uv=clip.xy/max(clip.w,1e-6)*float2(0.5,-0.5)+0.5;
        if (clip.w<=0 || any(uv<=0) || any(uv>=1)) continue;
        const int2 samplePixel=int2(uv*dimensions);
        const float sceneDepth=contactScene.Load(int3(samplePixel,0)).a*1000.0;
        if (sceneDepth<=0.1) continue;
        const float delta=length(probe)-sceneDepth,thickness=0.04+distance*0.06;
        const float blocked=smoothstep(bias,bias+0.02,delta)*(1.0-smoothstep(thickness,thickness*2.0,delta));
        const float border=min(min(uv.x,1-uv.x)*width,min(uv.y,1-uv.y)*height);
        sunVisibility=min(sunVisibility,1.0-blocked*saturate(border/12.0));
    }
    const float fade=1.0-smoothstep(96.0,192.0,depth);
    contactOutput[id]=lerp(1.0,float2(ao,sunVisibility),fade);
}
#else
Texture2D<float2> contactInput:register(t1);
RWTexture2D<float4> contactHdr:register(u0);
RWTexture2D<float4> contactSun:register(u1);

[numthreads(8,8,1)]
void CSMain(uint2 pixel:SV_DispatchThreadID) {
    uint width,height;contactHdr.GetDimensions(width,height);
    if (pixel.x>=width || pixel.y>=height) return;
    const float4 scene=contactHdr[pixel];const float depth=scene.a*1000.0;
    if (depth<=0.1 || depth>=192.0) return;
    uint cw,ch;contactInput.GetDimensions(cw,ch);
    const float2 uv=(float2(pixel)+0.5)*0.5-0.5;
    const int2 base=int2(floor(uv));const float2 fraction=frac(uv);
    float2 visibility=0;float total=0;
    [unroll] for (uint y=0;y<2;++y) [unroll] for (uint x=0;x<2;++x) {
        const int2 q=clamp(base+int2(x,y),int2(0,0),int2(cw,ch)-1);
        const uint2 sourcePixel=min(uint2(q)*2+1,uint2(width,height)-1);
        // Alpha is immutable in this pass. Threads read neighbours' distance
        // only; each thread alone reads and writes its own RGB values.
        const float neighbour=contactHdr[sourcePixel].a*1000.0;
        const float spatial=(x?fraction.x:1-fraction.x)*(y?fraction.y:1-fraction.y);
        const float weight=spatial*exp2(-abs(neighbour-depth)/max(0.03,0.015*depth));
        visibility+=contactInput.Load(int3(q,0))*weight;total+=weight;
    }
    visibility=total>1e-5?saturate(visibility/total):1.0;
    const float4 solar=contactSun[pixel];
    const float3 direct=min(max(solar.rgb,0.0),max(scene.rgb,0.0));
    const float3 indirect=max(scene.rgb-direct,0.0);
    contactHdr[pixel]=float4(indirect*visibility.x+direct*visibility.y,scene.a);
    contactSun[pixel]=float4(solar.rgb*visibility.y,solar.a);
}
#endif
