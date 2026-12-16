#ifndef CITY_LAND_HLSLI
#define CITY_LAND_HLSLI
// The guideway's corridor: segments in groups of 8, each group behind its box; a tree within the half width of a
// segment gives way, so no crown crosses the line far from the city. Ground flora and stones stay.
bool CityCorridor(float3 facePoint){
    if(cityLandGrid.w<.5||cityCorridorInfo.x<.5)return false;
    const float2 xy=mul(float4(facePoint,1),cityFromFace).xy;
    const uint boxes=(uint)cityCorridorInfo.z,count=(uint)cityCorridorInfo.x;
    for(uint b=0;b<boxes;++b){
        const float4 box=cityCorridorBoxes[b];
        if(any(xy<box.xy)||any(xy>box.zw))continue;
        for(uint k=b*8;k<min(b*8+8,count);++k){
            const float4 s=cityCorridor[k];const float2 d=s.zw-s.xy;
            const float t=saturate(dot(xy-s.xy,d)/max(dot(d,d),1e-6));
            if(length(xy-s.xy-d*t)<cityCorridorInfo.y)return true;
        }
    }
    return false;
}
// CITYGRD2. Each 11.6 m cell of the original review site becomes 32 intervals.
// Four samples share one 33x33 page even on the last interval across a page.
// x: clearance (m), y: maintenance, z: mixed border, w: local tree allowance.
ByteAddressBuffer cityGardens : register(t97);
float4 GardenNode(uint packed) {
    return float4((packed >> uint4(0,8,16,24)) & 255u) * float4(.1,1./255,1./255,1./255);
}
float4 CityGarden(float3 facePoint) {
    const float4 wild=float4(25.5,0,0,1);
    [branch] if(cityLandGrid.w<1.5)return wild;
    const float3 p=mul(float4(facePoint,1),cityFromFace).xyz;
    // The projected grid also faces the antipode. Only its near hemisphere
    // can be occupied, and this guard keeps the division below well defined.
    [branch] if(p.z < -.5 * faceParams.y) return wild;
    // Invert the horizontal part of CityBend. Altitude alone would shift a
    // path edge by up to a few decimetres near the limits of a hilly bank.
    const float2 xy=p.xy/(1.0+p.z/faceParams.y);
    const float2 uv=(xy-cityLandGrid.xy)/cityLandGrid.z;
    [branch] if(any(uv<0)||any(uv>=256))return wild;
    const uint2 tile=(uint2)uv;
    const uint page=cityGardens.Load((tile.y*256u+tile.x)*4u);
    [branch] if(page==0u)return wild;
    const float2 q=frac(uv)*32.0;
    const uint2 ij=(uint2)q;
    const uint address=(page+ij.y*33u+ij.x)*4u;
    const uint2 a=cityGardens.Load2(address),b=cityGardens.Load2(address+132u);
    return lerp(lerp(GardenNode(a.x),GardenNode(a.y),frac(q.x)),
                lerp(GardenNode(b.x),GardenNode(b.y),frac(q.x)),frac(q.y));
}
bool CityLegacyOccupied(float3 facePoint){
    if(cityLandGrid.w<.5)return false;
    float2 xy=mul(float4(facePoint,1),cityFromFace).xy;
    int2 cell=(int2)floor((xy-cityLandGrid.xy)/cityLandGrid.z);
    if(any(cell<0)||any(cell>=256))return false;
    uint bit=(uint)(cell.y*256+cell.x),word=bit/32;
    return (cityLandBits[word/4][word%4]&(1u<<(bit%32)))!=0;
}
bool CityOccupied(float3 facePoint){
    if(cityLandGrid.w>1.5)return CityGarden(facePoint).x<.52;
    return CityLegacyOccupied(facePoint);
}
bool CityPlantBlocked(float3 facePoint,float height) {
    if(cityLandGrid.w<1.5)return CityLegacyOccupied(facePoint);
    float4 site=CityGarden(facePoint);
    return site.x<min(21.0,.48+.68*height) || (height>3.0 && site.w<.001);
}
float GardenCut(float4 site) {
    return site.y * (1.-.86*site.z);
}
float GardenGravel(float4 site) {
    return site.y * (1.-smoothstep(.42,1.12,site.x));
}
#endif
