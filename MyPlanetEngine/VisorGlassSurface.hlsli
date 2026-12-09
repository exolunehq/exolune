#ifndef EXOLUNE_VISOR_GLASS_SURFACE_HLSLI
#define EXOLUNE_VISOR_GLASS_SURFACE_HLSLI
#include "VisorRainLayout.h"

Texture2D<uint> visorWaterHeight : register(t12); // deposit height in micrometres in the high word
Texture2D<float> visorWaterFilm : register(t13);

// Interference between the two returns of a low-index coating. Resolve s and p polarisation separately.
float3 FilmPower(float a, float b, float3 phase) {
    const float ab = a*b;
    return (a*a+b*b+2.0*ab*phase)/(1.0+ab*ab+2.0*ab*phase);
}
float3 VisorCoating(float incidence) {
    const float film = 1.38, glass = 1.5;
    const float s2 = saturate(1.0-incidence*incidence);
    const float c1 = sqrt(1.0-s2/(film*film)), c2 = sqrt(1.0-s2/(glass*glass));
    const float3 phase = cos((4.0*PI*film*99.0*c1)/float3(610,545,460)); // nm
    const float s01 = (incidence-film*c1)/(incidence+film*c1);
    const float s12 = (film*c1-glass*c2)/(film*c1+glass*c2);
    const float p01 = (film*incidence-c1)/(film*incidence+c1);
    const float p12 = (glass*c1-film*c2)/(glass*c1+film*c2);
    return 0.5*(FilmPower(s01,s12,phase)+FilmPower(p01,p12,phase));
}

// Hash integer lattice corners identically from either neighbouring cell. A tiny seam in the
// optical thickness becomes conspicuous over a dark surface when the glass catches the sun.
float VisorLattice(int2 cell) {
    const uint bits = AbrasionHash(asuint(cell.x)*1597334677u ^ asuint(cell.y)*3812015801u);
    return float(bits>>8)*(1.0/16777216.0);
}
float VisorNoise(float2 p) {
    const int2 cell = int2(floor(p));
    const float2 f = frac(p), w = f*f*(3.0-2.0*f);
    const float a = lerp(VisorLattice(cell),VisorLattice(cell+int2(1,0)),w.x);
    const float b = lerp(VisorLattice(cell+int2(0,1)),VisorLattice(cell+int2(1,1)),w.x);
    return lerp(a,b,w.y);
}

// Residual surface film after polishing. Tangential fibres leave broken, curved strokes at several widths.
// The fine layer is filtered in metres, including the near-plane defocus of an eye focused on the world.
float VisorResidue(float2 q, float footprint) {
    const float2 arc = (q-float2(-0.109,0.095))*float2(0.94,1.04);
    const float bend = length(arc) + 0.0018*VisorNoise(q*49.0);
    const float zone = VisorNoise(q*24.0+float2(8.7,1.6));
    const float patch = smoothstep(0.36,0.80,zone)*smoothstep(0.25,0.73,VisorNoise(q*48.0-2.7));
    const float along = dot(q,float2(-0.74,0.67));
    const float broad = VisorNoise(float2(390.0*bend,46.0*along)+3.6);
    const float fibres = lerp(0.5,VisorNoise(float2(1350.0*bend,108.0*along)+5.2),
                              1.0-smoothstep(0.00055,0.00145,footprint));
    const float2 grid = q/0.0093+float2(2.7,9.3), cell = floor(grid);
    const float seed = GlassHash(cell+4.9);
    const float2 dust = (frac(grid)-0.25-0.50*float2(GlassHash(cell+2.2),GlassHash(cell-5.8)))*0.0093;
    const float width = max(footprint,0.00032);
    const float speck = smoothstep(0.89,0.97,seed)*exp(-dot(dust,dust)/(2.0*width*width))
                      * min(1.0,0.00032*0.00032/(width*width));
    return 0.0012 + patch*(0.0035+0.021*broad*broad+0.023*fibres*fibres) + 0.020*speck;
}

// Cubic height and its analytic slope. The smooth meniscus gives each bead an optical normal at display resolution.
float4 VisorSpline(float f) {
    const float g=1.0-f;
    return float4(g*g*g,4.0-6.0*f*f+3.0*f*f*f,1.0+3.0*f+3.0*f*f-3.0*f*f*f,f*f*f)/6.0;
}
float4 VisorSplineSlope(float f) {
    return 0.5*float4(-(1.0-f)*(1.0-f),-4.0*f+3.0*f*f,1.0+2.0*f-3.0*f*f,f*f);
}
float4 VisorWaterNormal(float2 q) {
    const float2 size = float2(VISOR_ATLAS_WIDTH,VISOR_ATLAS_HEIGHT);
    const float2 uv = q/(VISOR_TEXEL_METRES*size)+0.5;
    if (any(uv<0) || any(uv>1)) return 0;
    const float film = visorWaterFilm.SampleLevel(linearClamp,uv,0);
    if (film<=0.5 && all((visorWaterHeight.GatherRed(linearClamp,uv)>>16)==0)) return 0;
    const float2 texel = uv*size-0.5, f = frac(texel);
    const int2 first = int2(floor(texel))-1;
    const float4 wx = VisorSpline(f.x), wy = VisorSpline(f.y);
    const float4 gx = VisorSplineSlope(f.x), gy = VisorSplineSlope(f.y);
    float z=0.0; float2 slope=0.0;
    [unroll] for (int y=0;y<4;++y) {
        float4 row;
        [unroll] for (int x=0;x<4;++x) row[x] = float(visorWaterHeight.Load(int3(first+int2(x,y),0))>>16);
        const float h = dot(row,wx);
        z += h*wy[y];
        slope += float2(dot(row,gx)*wy[y],h*gy[y]);
    }
    if (film>0.5) {
        const float4 surround = float4(visorWaterFilm.SampleLevel(linearClamp,uv,0,int2(1,0)),
                                      visorWaterFilm.SampleLevel(linearClamp,uv,0,int2(-1,0)),
                                      visorWaterFilm.SampleLevel(linearClamp,uv,0,int2(0,1)),
                                      visorWaterFilm.SampleLevel(linearClamp,uv,0,int2(0,-1)));
        slope += 0.5*float2(surround.x-surround.y,surround.z-surround.w);
    }
    return float4(-slope*(1.e-6/VISOR_TEXEL_METRES),smoothstep(4.0,115.0,z+film),z);
}
#endif
