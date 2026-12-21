#ifndef EXOLUNE_DISPLAY_RESPONSE_HLSLI
#define EXOLUNE_DISPLAY_RESPONSE_HLSLI
#include "Coordinates.hlsli"

// Naka-Rushton response through the 18% grey card. Apply the shoulder to the peak to preserve hue.
float3 FilmCurve(float3 color)
{
    const float peak = max(color.r, max(color.g, color.b));
    if (peak <= 0.0)
        return 0.0;
    const float z = pow(peak, FILM_CONTRAST), newPeak = z / (z + pow(0.18, FILM_CONTRAST) * (1.0 / 0.18 - 1.0));
    color *= newPeak / peak;
    const float g = 1.0 - 1.0 / (0.15 * max(peak - newPeak, 0.0) + 1.0);
    return lerp(color, newPeak.xxx, g);
}

ByteAddressBuffer transportPanel : register(t60);

// The corner mark only lives during a local voice turn. One rounded stroke per
// pixel, evaluated inside its tiny footprint. The phase wraps every eight seconds.
float3 VoiceMark(float3 scene, int2 pixel, int2 size)
{
    const uint state=coordinateInfo.z;
    [branch] if (!state || any(pixel < size - int2(168,108))) return scene;
    const float scale=clamp(size.y/900.0,0.9,2.0);
    const float2 p=(float2(pixel-size)+0.5)/scale+float2(43,34);
    [branch] if (any(abs(p)>float2(28,16))) return scene;
    const float beat=coordinateInfo.w*(6.2831853/1000.0);
    const float capsule=length(float2(max(0,abs(p.x)-12),p.y))-14;
    const float3 base=lerp(scene,float3(.006,.013,.019),.72*saturate(.5-capsule*scale));
    const float k=round(p.x/5.0);
    const float wave=sin(beat*2.0-k*1.35)*.5+.5;
    const float envelope=saturate(1.0-abs(k)*.23);
    const float high=state==2u ? 1.0+2.6*pow(wave,3)
        : 1.0+envelope*(2.5+5*wave+1.5*sin(3*beat+k*.85));
    const float lineDistance=length(float2(p.x-5*k,max(0,abs(p.y)-high)))-1.22;
    const float3 tint=state==1u ? float3(.99,.69,.32) :
                      state==2u ? float3(.71,.81,.9) : float3(.21,.91,.77);
    return lerp(base,tint,abs(k)<=3 ? saturate(.5-lineDistance*scale) : 0);
}

// The menu uses the live world behind the typography. Keep ink at native
// resolution and evaluate the orbital mark analytically, including on HiDPI.
float3 MenuOverlay(float3 scene, int2 pixel, int2 size, uint4 rect, int2 p, bool title)
{
    const float2 uv=(pixel+.5)/float2(size);
    const float scale=rect.w/900.0;
    const float2 q=(p+.5)/scale;
    const float left=floor(rect.z/scale*.07);
    const float field=smoothstep(left+270,left+700,q.x);
    const float lower=smoothstep(0.52,0.87,uv.y);
    const float3 night=lerp(float3(.0018,.0042,.008),float3(.006,.019,.027),1-uv.y);
    const float visibility=(title?1.0:.42)*lerp(.035,1.,field)*(1.-lower*.97);
    // Grade only the title. Project the limb from the same radius and
    // eye frame as the world so the light follows the globe at any aspect.
    [branch] if(title) {
        const float2 ndc=uv*float2(2,-2)+float2(-1,1);
        const float3 ray=normalize(camForward.xyz+camRight.xyz*(ndc.x*camRight.w)+camUp.xyz*(ndc.y*camUp.w));
        const float3 normal=camVertical.xyz-ray*dot(ray,camVertical.xyz);
        const float dist=length(normal);
        const float radius=faceParams.y/(faceParams.y+1000*camVertical.w);
        const float edge=dist-radius;
        const float3 day=normalize(lightDir.xyz-camVertical.xyz*dot(lightDir.xyz,camVertical.xyz));
        const float lit=saturate(dot(normal,day)/max(.001,dist));
        const float energy=lit*lit;
        const float halo=.19*exp(-abs(edge)*114)+.032*exp(-abs(edge)*16);
        const float dawn=exp(-abs(edge)*44-120*(1-lit));
        scene=scene*float3(.88,1.08,1.37)+float3(.26,.64,1.)*energy*halo+float3(1.,.68,.37)*dawn*.37;
    }
    float3 col=lerp(night,scene,visibility);
    // Keep the context text legible even with the bright instrument panel behind it.
    if(!title)col=lerp(col,night,.72*smoothstep(.48,.65,uv.y)*field);
    [branch] if(any(p<0) || any(p>=int2(rect.zw)))return col;

    const uint4 box=transportPanel.Load4(16);
    const float2 pos=q-float2(left,box.x);
    if(pos.x>=0 && pos.x<box.w && pos.y>=0 && pos.y<box.y)
        col+=float3(.012,.065,.076)*(1.-smoothstep(.0,1.0,pos.x/box.w));
    const float2 d=q-float2(left+39,134);
    [branch] if(all(abs(d)<54)) {
        const float2 r=float2(dot(d,float2(.865,-.502)),dot(d,float2(.502,.865)));
        const float moon=length(r);
        const float cut=length(r-float2(7,-4));
        const float crescent=saturate(.5-scale*max(moon-29,29-cut));
        const float ring=abs(length(float2(r.x,r.y*3.1))-46);
        const float track=saturate(.5+(1.45-ring)*scale*.55)*saturate(.5+scale*max(moon-29,r.y));
        col=lerp(col,float3(.82,.93,.97),crescent);
        col=lerp(col,float3(.18,.84,.73),track);
        const float phase=coordinateInfo.w*(6.2831853/60000.)+1.6;
        const float2 sat=r-float2(46*cos(phase),14.84*sin(phase));
        col=lerp(col,float3(1,.66,.34),saturate(.5+(3.8-length(sat))*scale));
    }
    const uint bgra=transportPanel.Load(32+4*(uint(p.y)*rect.z+uint(p.x)));
    const float3 ink=float3((bgra>>16)&255,(bgra>>8)&255,bgra&255)/255.0;
    return col*(1.-saturate(ink.g*2.))+pow(ink,2.2);
}

float3 InterfaceOverlay(float3 scene, int2 pixel, int2 size)
{
    scene=VoiceMark(scene,pixel,size);
    const uint4 rect=transportPanel.Load4(0);
    [branch] if (rect.z==0) return scene;
    const int2 p=pixel-int2(rect.xy);
    // Closed panels and the FPS counter leave the rest of the world untouched.
    const uint kind=transportPanel.Load(24);
    [branch] if(kind==3u || kind==4u) return MenuOverlay(scene,pixel,size,rect,p,kind==3u);
    const bool counter=kind==2u;
    [branch] if (any(p<0) || any(p>=int2(rect.zw))) return counter ? scene : scene*.24;
    const uint bgra=transportPanel.Load(32+4*(uint(p.y)*rect.z+uint(p.x)));
    const float3 ink=pow(float3((bgra>>16)&255,(bgra>>8)&255,bgra&255)/255.0,2.2);
    const float2 halfExtent=float2(rect.zw)*.5;
    const float radius=counter ? halfExtent.y : min(14.0,halfExtent.y*.022);
    const float2 edge=abs(float2(p)+.5-halfExtent)-(halfExtent-radius);
    const float mask=saturate(.5+radius-length(max(0,edge)));
    if (counter) return lerp(scene,scene*.24*(1-saturate(ink.g*2))+ink,mask);
    return lerp(scene*.24,ink,mask);
}


float4 DisplayPixel(float3 light, int2 pixel, int2 size, bool diagnostic)
{
    float3 screen = light;
    if (!diagnostic) {
        // Fixed sub-code-value dither in display space keeps dark sky gradients smooth.
        float3 encoded = pow(max(FilmCurve(light),0.0),1.0/2.2);
        encoded += (CelestialRandom(uint(pixel.x)+uint(pixel.y)*65537u)-0.5)/255.0;
        screen = pow(saturate(encoded),2.2);
    }
    screen = CoordinateOverlay(screen,pixel,size);
    return float4(InterfaceOverlay(screen,pixel,size),1);
}
#endif
