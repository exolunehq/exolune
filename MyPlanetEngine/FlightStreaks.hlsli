#ifndef EXOLUNE_FLIGHT_STREAKS
#define EXOLUNE_FLIGHT_STREAKS

#define FLIGHT_GRID_SIDE 11u
#define FLIGHT_GRID_COUNT (FLIGHT_GRID_SIDE * FLIGHT_GRID_SIDE * FLIGHT_GRID_SIDE)
#define FLIGHT_LAYER_SPEED 75.0f

#ifndef __cplusplus
// One grain per jittered world cell. The 64 m detail anchor keeps sub-cell positions precise
// on a moon or in orbit. Neighbouring LODs have independent grains and cross-fade in log speed.
WeatherParticle FlightStreak(float2 uv, uint id) {
    WeatherParticle o = (WeatherParticle)0;
    o.position = float4(-3,-3,0,1);
    const float speed = length(observerMotion.xyz);
    const float lod = clamp(log2(max(speed/FLIGHT_LAYER_SPEED,1.0)),0.0,20.0);
    const uint layer = id / FLIGHT_GRID_COUNT;
    const float mix = smoothstep(0.0,1.0,frac(lod));
    const float weight = layer == 0 ? 1.0-mix : mix;
    if (weight < 0.005) return o;

    const uint level = uint(lod)+layer;
    const float cellSize = 8.0*exp2(float(level));
    const uint shift = uint(max(int(level)-3,0));
    const int mask = int((1u<<shift)-1u);
    const int3 anchorCell = (detailAnchor.xyz >> shift) * int(1u << uint(max(3-int(level),0)));
    const float3 subCell = (detailOrigin.xyz + float3(detailAnchor.xyz & mask)*detailOrigin.w)/cellSize;
    const int3 eyeCell = int3(floor(subCell));
    const uint i = id % FLIGHT_GRID_COUNT;
    const int3 offset = int3(i % FLIGHT_GRID_SIDE,(i/FLIGHT_GRID_SIDE) % FLIGHT_GRID_SIDE,
                             i/(FLIGHT_GRID_SIDE*FLIGHT_GRID_SIDE)) - int(FLIGHT_GRID_SIDE/2u);
    const uint3 cell = asuint(anchorCell + eyeCell + offset);
    const uint seed = ParticleHash(cell.x*1597334677u ^ cell.y*3812015801u ^ cell.z*2798796415u ^ level*2246822519u);
    const float amount = airborne.z*(1.0-0.85*smoothstep(0.02,0.88,max(airborne.x,snowState.x)));
    const float present = smoothstep(0.0,0.13,amount-0.86*Unit(seed+1u));
    if (present*weight < 0.005) return o;
    const float3 jitter = float3(Unit(seed+5u),Unit(seed+13u),Unit(seed+29u));
    const float3 displacement = float3(offset) + jitter - frac(subCell);
    const float radius = length(displacement);
    const float shell = 1.0-smoothstep(4.0,5.0,radius);
    if (shell <= 0.0) return o;
    const float3 world = displacement*cellSize;
    const float3 centre = float3(dot(world,faceX.xyz),dot(world,faceY.xyz),dot(world,faceZ.xyz));
    const float distance = radius*cellSize, z = dot(centre,camForward.xyz);
    if (z < 1.0) return o;
    const float2 ndc = float2(dot(centre,camRight.xyz)/camRight.w,dot(centre,camUp.xyz)/camUp.w)/z;
    const float peripheral = smoothstep(0.12,0.76,length(ndc));
    const float3 ray = centre/max(distance,1.0), course = observerMotion.xyz/max(speed,0.01);
    const float3 lateral = cross(course,ray);
    const float sine = length(lateral);
    if (sine < 0.003 || peripheral <= 0.0) return o;

    const float variety = Unit(seed+43u);
    const float shutter = lerp(0.018,0.054,airborne.z)*lerp(0.65,1.35,variety);
    const float travel = min(speed*shutter,distance*lerp(0.022,0.14,airborne.z)/sine);
    // Both endpoints are in space. Looking across the course produces horizontal flow,
    // and flying backwards carries the bright leading tip towards the vanishing point.
    const float3 head = centre-course*(0.5*travel), tail = centre+course*(0.5*travel);
    if (min(dot(head,camForward.xyz),dot(tail,camForward.xyz)) < 0.4) return o;
    const float safeDistance = max(0.0,distance-0.5*travel);
    float visibility = smoothstep(2.0,5.0,safeDistance);
    if (shipSphere.w > 0) {
        const float3 toHull = shipSphere.xyz-head;
        const float3 closest = head+course*clamp(dot(toHull,course),0.0,travel);
        visibility *= smoothstep(shipSphere.w,shipSphere.w+1.5,length(closest-shipSphere.xyz));
    }
    const float halfWidth = z*max(0.84*taa.w,lerp(0.00072,0.00155,variety));
    const float3 p = lerp(head,tail,uv.x*0.5+0.5) + lateral*(uv.y*halfWidth/sine);
    o.position = mul(float4(p,1),viewProj);
    o.uv = uv;
    o.material = float4(present*weight*shell*peripheral*visibility,variety,0,0);
    return o;
}
#endif
#endif
