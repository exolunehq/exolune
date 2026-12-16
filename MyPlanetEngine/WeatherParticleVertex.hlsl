#include "Planet.hlsli"
#include "WeatherVisuals.hlsli"
#include "WindGust.hlsli"

StructuredBuffer<float> localRoof : register(t61);

uint ParticleHash(uint x) {
    x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu;
    return x ^ (x >> 16);
}
float Unit(uint x) { return (ParticleHash(x) >> 8) * (1.0 / 16777216.0); }
#include "FlightStreaks.hlsli"
float StrikeWander(float t, uint salt) {
    float k = floor(t);
    return lerp(Unit(weatherSeed + salt + uint(k)), Unit(weatherSeed + salt + uint(k) + 1), frac(t)) - 0.5;
}
float3 Channel(float t, float3 up, float3 side, float3 back) {
    float x = 330.0 * (t - 0.5) + 235.0 * StrikeWander(t*5, 37) + 86.0 * StrikeWander(t*22, 107);
    float y = 110.0 * StrikeWander(t*7, 233);
    return lightning.xyz + up * (0.50-t)*940.0 + side*x + back*y;
}
float3 BranchPoint(uint branch, float t, float3 up, float3 side, float3 back) {
    if (branch == 0) return Channel(t,up,side,back);
    const float junction = branch == 1 ? 0.29 : 0.58;
    const float signX = branch == 1 ? -1.0 : 1.0;
    const float kink = StrikeWander(t*8, branch*191u)-StrikeWander(0, branch*191u);
    return Channel(junction,up,side,back) + t * (signX*270.0*side - 300.0*up + 120.0*back) + 50.0*kink*side;
}
WeatherParticle VSMain(uint vertex : SV_VertexID, uint id : SV_InstanceID) {
    WeatherParticle o = (WeatherParticle)0;
    o.position = float4(-3,-3,0,1);
    const float2 corners[6] = {float2(-1,-1),float2(1,-1),float2(-1,1),
                               float2(-1,1),float2(1,-1),float2(1,1)};
    const float2 uv = corners[vertex];
    if (weatherKind == 2) return FlightStreak(uv,id);
    const float3 up = camVertical.xyz;
    o.uv = uv;
    if (weatherKind == 3) {
        const uint branch = id/24u, segment = id%24u;
        const float3 reference = abs(up.y) < 0.85 ? float3(0,1,0) : float3(1,0,0);
        const float3 east = normalize(cross(up, reference)), north = cross(east,up);
        float s,c; sincos(6.2831853*Unit(weatherSeed), s,c);
        const float3 side = east*c+north*s, back = north*c-east*s;
        const float t = segment/24.0;
        const float3 a = BranchPoint(branch,t,up,side,back), b = BranchPoint(branch,t+1.0/24.0,up,side,back);
        const float3 widthAxis = cross(b-a, (a+b)*0.5);
        const float3 across = widthAxis * rsqrt(max(dot(widthAxis,widthAxis),1.e-10));
        const float width = max(branch == 0 ? 6.0 : 3.2, length(a)*taa.w*1.7);
        const float3 p = lerp(a,b,uv.x*0.5+0.5) + across*(width*uv.y);
        o.position = mul(float4(p,1),viewProj);
        const float ends = 0.24+0.76*smoothstep(0.0,0.12,min(t+0.02,1.0-t));
        o.material = float4(lightning.w*ends*(branch == 0 ? 1.0 : 0.48*(1.0-t)),0,0,1);
        return o;
    }

    const bool leaf = weatherKind == 1;
    const bool snow = weatherKind == 4;
    const bool farSnow = snow && ((id & 3u) == 3u || (id & 7u) == 5u); // ~62.5% near 16 m volume, ~37.5% mid 32 m volume
    // Periods divide the 64 m planet detail anchor and lifetimes divide the 4096 s clock.
    const float period = leaf ? 32.0 : snow ? (farSnow ? 32.0 : 16.0) : 64.0;
    const float life = leaf ? 4.0 : snow ? 8.0 : 2.0;
    const uint slot = ParticleHash(id + weatherKind*17431u);
    const float cycle = airborne.w/life + Unit(slot);
    const float age = frac(cycle)*life;
    const uint seed = ParticleHash(slot + (uint(floor(cycle)) % uint(4096.0/life))*65537u);
    const float rnd = Unit(seed), phase = Unit(seed+5)*6.2831853;
    const float3 wind = foliageWind.xyz;
    const float3 windHoriz = wind - up * dot(wind, up);
    const float windHorizLen = length(windHoriz);
    const float3 refAxis = abs(up.y) < 0.85 ? float3(0, 1, 0) : float3(1, 0, 0);
    const float3 fwdWind = windHorizLen > 1.e-3 ? windHoriz / windHorizLen : normalize(cross(up, refAxis));
    const float3 side = normalize(cross(up, fwdWind));
    const float dryness = snowState.y;
    const float fall = leaf ? 0.72
                     : snow ? lerp(lerp(1.55, 2.55, rnd), lerp(0.65, 1.30, rnd), dryness)
                     : lerp(6.2, 9.3, rnd);
    const float windCarry = snow ? lerp(0.78, 0.94, dryness) : 0.72;
    float3 drift = windCarry*wind*WindTravel(foliageWind.w,age) - up*(age*fall);
    const float flutterFreq = snow ? lerp(1.5, 3.1, rnd) : lerp(2.2, 5.8, rnd);
    const float tumble = phase + age*flutterFreq;
    float3 flutterVel = 0.0;
    if (leaf) {
        drift += side * (0.68*sin(tumble)+0.19*sin(tumble*2.7)) + up*(0.34*sin(tumble*1.6));
    } else if (snow) {
        const float swayAmp = lerp(0.16, 0.44, dryness) * (0.65 + 0.35 * Unit(seed+19u));
        drift += side * (swayAmp * (sin(tumble) + 0.26 * sin(tumble*2.3 + phase)))
               + fwdWind * (0.55 * swayAmp * cos(tumble*1.3 + phase))
               + up * (0.18 * swayAmp * sin(tumble*1.7));
        flutterVel = side * (swayAmp * flutterFreq * (cos(tumble) + 0.598 * cos(tumble*2.3 + phase)))
                   - fwdWind * (0.715 * swayAmp * flutterFreq * sin(tumble*1.3 + phase))
                   + up * (0.306 * swayAmp * flutterFreq * cos(tumble*1.7));
    }
    const float3 worldDrift = faceX.xyz*drift.x + faceY.xyz*drift.y + faceZ.xyz*drift.z;
    // Both periods divide the planet detail anchor. Camera translation and rotation maintain parallax at metre scale.
    const float3 randomPosition = float3(Unit(seed+11), Unit(seed+23), Unit(seed+41));
    const float3 localWorld = (frac(randomPosition + (worldDrift - detailOrigin.xyz)/period) - 0.5)*period;
    const float3 centre = float3(dot(localWorld,faceX.xyz),dot(localWorld,faceY.xyz),dot(localWorld,faceZ.xyz));
    const float distance = length(centre), z = dot(centre,camForward.xyz);
    if (z < 0.36 || distance > period*0.49) return o;
    float visible = farSnow
        ? smoothstep(4.2, 7.6, distance) * (1.0 - smoothstep(12.2, 15.6, distance))
        : smoothstep(0.55, 1.80, distance) * (1.0 - smoothstep(0.38, 0.49, distance/period));
    visible *= smoothstep(0, snow ? 0.35 : 0.08, age) * smoothstep(0, snow ? 0.55 : 0.18, life-age);
    if (shipSphere.w > 0) visible *= smoothstep(shipSphere.w,shipSphere.w+1.0,length(centre-shipSphere.xyz));
    // Test the particle, not the camera. A view through the window keeps the storm outside.
    [branch] if (roofGrid.z>0) {
        const float3 pCity = mul(float4(centre,1),cityFromFace).xyz;
        const float2 xy = pCity.xy*(1.0-pCity.z/faceParams.y);
        const int2 cell = (int2)floor((xy-roofGrid.xy)*roofGrid.z);
        if (all(cell>=0) && all(cell<(int)roofGrid.w)) {
            const float top=localRoof[cell.y*(int)roofGrid.w+cell.x];
            const float elevation=pCity.z+dot(xy,xy)*(.5/faceParams.y);
            visible *= smoothstep(.015,.20,elevation-top);
        }
    }
    const float height = observerMotion.w + dot(centre,up);
    if (leaf) visible *= smoothstep(0.1,0.7,height)*(1.0-smoothstep(leafCeiling-1.0,leafCeiling+2.0,height));
    if (visible < 0.001) return o;
    float3 p;
    if (leaf) {
        const float3 span = normalize(side*cos(tumble) + up*sin(tumble) + wind*(0.04*sin(phase)));
        const float3 hinge = normalize(cross(span,up + 0.43*side) + 0.0001);
        const float twist = phase*1.7 + age*(5.2+3.1*rnd);
        const float3 blade = hinge*cos(twist) + cross(span,hinge)*sin(twist);
        const float halfLength = lerp(0.038,0.086,rnd), halfWidth = halfLength*(0.34+0.13*Unit(seed+8));
        p = centre + span*(uv.x*halfLength) + blade*(uv.y*halfWidth);
        const float3 bladeNormal = normalize(cross(span,blade));
        o.material = float4(visible,rnd,dot(bladeNormal,lightDir.xyz),dot(bladeNormal,-centre/distance));
    } else if (snow) {
        const float3 ray = centre/distance;
        const float3 airMotion = windCarry*wind*WindGust(foliageWind.w) - up*fall + flutterVel - observerMotion.xyz;
        const float3 projected = airMotion - ray*dot(ray,airMotion);
        const float speed = length(projected);
        const float3 along = speed > 1.e-4 ? projected/speed : camUp.xyz;
        const float3 across = normalize(cross(along,ray) + 1.e-7);
        const float pixel = z*taa.w;
        const float baseRadius = lerp(lerp(0.010, 0.018, rnd), lerp(0.007, 0.014, rnd), dryness);
        const float radius = baseRadius * (farSnow ? 1.35 : 1.0);
        const float width = max(radius, 0.92*pixel);
        // Stay soft and fluffy on foot or hovering; elongate into translucent rushing streaks at flight speed.
        const float flightStretch = smoothstep(8.0, 60.0, length(observerMotion.xyz));
        const float shutter = lerp(0.0018, 0.0062, flightStretch) * lerp(0.85, 1.25, rnd);
        const float stretch = min(speed*shutter, distance*0.048);
        const float span = width + stretch;
        const float motionDilution = pow(saturate(width / max(span, 1.e-5)), 0.68);
        p = centre + along*(uv.x*span) + across*(uv.y*width);
        o.material = float4(visible, rnd, saturate(dot(ray, lightDir.xyz)), sqrt(saturate(radius/width)) * motionDilution);
    } else {
        const float3 ray = centre/distance;
        const float3 airMotion = 0.72*wind*WindGust(foliageWind.w) - up*fall - observerMotion.xyz;
        const float3 projected = airMotion - ray*dot(ray,airMotion);
        const float speed = length(projected);
        const float3 along = speed > 1.e-4 ? projected/speed : camUp.xyz;
        const float3 across = normalize(cross(along,ray) + 1.e-7);
        const float pixel = z*taa.w;
        const float radius = lerp(0.004,0.011,rnd);
        const float width = max(radius,0.78*pixel);
        const float shutter = lerp(0.007,0.014,rnd);
        const float span = max(width, min(speed*shutter, distance*0.085));
        p = centre + along*(uv.x*span) + across*(uv.y*width);
        o.material = float4(visible,rnd,saturate(dot(ray,lightDir.xyz)),saturate(radius/width));
    }
    o.position = mul(float4(p,1),viewProj);
    return o;
}
