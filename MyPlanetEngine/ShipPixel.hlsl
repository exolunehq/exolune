// The ship's opaque surfaces: the pack's materials, lit like the objects near the camera (ObjectPixel.hlsl) by the sun
// through the air and the whole sky, with a specular lobe for paint and metal. The ship's own maps shade them: the sun's
// for its cast shadows, the overhead one for the sky the hull hides from the cockpit. The sun's share goes to the second
// target, so that the clouds shade the ship as they shade the ground (AtmospherePass.hlsl).
#include "Planet.hlsli"
#include "PlanetSettings.hlsli"
#include "Atmosphere.hlsli"
#include "SceneExposure.hlsli"
#include "EmLight.hlsli"
#include "Ship.hlsli"
#include "ShipEntry.hlsli"
#include "ShipHeat.hlsli"
#include "ShipScreens.hlsli"
#include "ShipNavigator.hlsli"
#ifdef SHIP_SCENE_REFLECTIONS
#include "ShipReflections.hlsli"
#endif

// Diffuse spill from the two rows of cabin lamps and the amber stair edges.
// Bound it to the liner and stair well in the deployed ship's own frame.
float3 ShuttleWalkLight(float3 p, float3 n, float3 v, float3 albedo, float metallic, float roughness)
{
    const float stair = smoothstep(3.35, 3.98, p.y);
    const float floorZ = -1.24 + 0.09*smoothstep(2.45,3.38,p.y) - 0.784*max(p.y-4.0675,0.0);
    const float width = lerp(1.25,0.59,smoothstep(-0.4,0.24,p.y)) - 0.18*stair;
    const float mask = smoothstep(-4.05,-3.48,p.y) * (1-smoothstep(5.73,5.84,p.y))
        * (1-smoothstep(width-.055,width,abs(p.x))) * smoothstep(floorZ-.19,floorZ-.035,p.z)
        * (1-smoothstep(.70,.84,p.z)) * (1-stair*smoothstep(.14,.46,p.z-floorZ));
    if (mask<=0) return 0;
    const float3 f = lerp(.04,albedo,metallic);
    float3 light=0;
    [unroll] for (int side=-1;side<=1;side+=2) {
        const float3 delta=float3(side*lerp(.34,.32,stair)-p.x,
            clamp(p.y,-3.42,3.44)-p.y, .59-p.z);
        const float3 l=normalize(lerp(delta,float3(side*.34-p.x,.1,floorZ+.22-p.z),stair));
        const float falloff=1/(.64+dot(delta,delta)*.42);
        const float lambert=saturate(dot(l,n)*.76+.24);
        const float sheen=pow(saturate(dot(n,normalize(l+v))),lerp(64.,10.,roughness));
        light+=(albedo*(1-.77*metallic)*(.065+.48*lambert)+f*(.078+.24*sheen))
            * lerp(falloff,.42,stair);
    }
    return light * lerp(float3(1,.84,.68),float3(1,.54,.22),stair) * (mask*NightInstrumentGain());
}

struct Output
{
    float4 radiance : SV_Target0; // alpha: distance (km), for the atmosphere and the temporal smoothing
#ifndef SHIP_SCENE_REFLECTIONS
    float4 sunPart  : SV_Target1;
#endif
};

Output PSMain(ShipPixel input)
{
    ShipCoverage(input.position.xy);
    const ShipMaterial m = shipMaterials[shipMaterial];
    // The dashboard's screens and dials show the flight (ShipScreens.hlsli), in their colour and their light alike.
    const bool screen = ShipIsScreen(m.role);
    const float4 base = ShipImage(m.image[0], m.uv[0], input.uv, 1.0);
    if (m.mode == 3) clip(base.a - m.color.a);
    float3 image = base.rgb;
    [branch] if (screen) {
        image = ShipScreen(m.role, input.uv.xy, image);
        // Only the two outboard repeaters lie beyond the inboard bezel (|x| < .44 m).
        if (ShipShuttle() && shipAutomation.y < .5 && abs(input.local.x) > .55 && shipRadio.x > .001)
            image = ShuttleReceiver(input.uv.xy * float2(640,512), image);
    }
    float3 albedo = m.color.rgb * image;
    float3 instrumentEmission = 0.0;
    const bool navigatorDial = ShipNavigator() && m.role == 12;
    [branch] if (navigatorDial)
        NavigatorInstrument(input.local, albedo, instrumentEmission);
    const float4 metalRough = ShipImage(m.image[1], m.uv[1], input.uv, 1.0);
    const float roughness = clamp(m.roughness * metalRough.g, 0.05, 1.0), metallic = saturate(m.metallic * metalRough.b);
    const float occlusion = lerp(1.0, ShipImage(m.image[3], m.uv[3], input.uv, 1.0).r, m.occlusion);

    // Faces are seen from both sides, the cockpit's tub from inside, thin parts from behind: the normal faces the eye.
    const bool front = dot(input.normal, input.pos) < 0.0;
    float3 n = normalize(front ? input.normal : -input.normal);
    [branch] if (m.image[2] >= 0)
    {
        const float3 t = normalize(input.tangent.xyz - n * dot(n, input.tangent.xyz));
        // glTF's bitangent, cross(n, t) w in its right-handed frame: the left-handed planet frame turns the cross over.
        const float3 b = cross(n, t) * input.tangent.w * (front ? -1.0 : 1.0);
        const float3 bump = (ShipImage(m.image[2], m.uv[2], input.uv, 0.5).xyz * 2.0 - 1.0) * float3(m.normalScale, m.normalScale, 1.0);
        n = normalize(bump.x * t + bump.y * b + bump.z * n);
    }

    // The cockpit shares the pane's incident light. The planet's radial direction
    // can still point into daylight when the ship is on the night side of a moon.
    const bool lunar = shipGauges.z > 0.5 && erosionMode.w != 0u;
    const uint body = max(erosionMode.w, 1u) - 1;
    const float3 sun = lunar ? celestialLight[body].xyz : lightDir.xyz;
    const float3 up = lunar ? mul(float4(shipUp.xyz, 0.0), shipModel).xyz : camVertical.xyz;
    const float3 v = normalize(-input.pos);
    float3 transmission, sky;
    ShipPaneLight(up, sun, lunar, body, transmission, sky);
    const float3 beam = SUN_ILLUMINANCE * transmission;

    // The sun: Lambert and GGX (Smith-Schlick visibility, Schlick's Fresnel), in the ship's own shadow.
    const float nl = saturate(dot(n, sun)), nv = saturate(dot(n, v)) + 1e-4;
    const float3 f0 = lerp(0.04, albedo, metallic), diffuse = albedo * (1.0 - metallic) / PI;
    const float3 hv = normalize(sun + v);
    const float a = roughness * roughness, a2 = a * a, nh = saturate(dot(n, hv));
    const float d = a2 / (PI * pow(nh * nh * (a2 - 1.0) + 1.0, 2.0));
    const float k = (roughness + 1.0) * (roughness + 1.0) / 8.0;
    const float visibility = 1.0 / ((nl * (1.0 - k) + k) * (nv * (1.0 - k) + k) * 4.0);
    const float3 fresnel = f0 + (1.0 - f0) * pow(1.0 - saturate(dot(hv, v)), 5.0);
    // The relief's shadow too, from the weather pass (ShipWeather.hlsl), one frame late.
    const float shadow = nl > 0.0 ? ShipLight(0, input.local, 0.0004, 1.5) * shipWeather[2].y : 0.0;
    float3 sunLit = (diffuse + d * visibility * fresnel) * beam * nl * shadow;
#ifdef SHIP_SCENE_REFLECTIONS
    sunLit *= shipWeather[2].z;
#endif

    // The sky: from above where the hull does not hide it, the ground's light from below, as on the objects. Under the
    // hull, a fifth of it still comes in, bounced by the cockpit itself.
    const float open = lerp(0.2, 1.0, ShipLight(1, input.local, 0.003, 5.0)), nu = dot(n, up);
    const float3 soil = lunar ? celestialSurface[body].rgb : GROUND_ALBEDO.xxx;
    const float3 ground = soil * (beam * saturate(dot(up, sun)) + sky);
    const float3 skyE = (sky * (0.5 + 0.5 * nu) * open + ground * (0.5 - 0.5 * nu) * lerp(0.4, 1.0, open)) * occlusion;
    const float3 sheen = f0 + (max(1.0 - roughness, f0) - f0) * pow(saturate(1.0 - nv), 5.0);
    // saturate: nv carries 1e-4 more, and pow of a negative is NaN, a black disc where a panel faces the eye
    // The sky's mirror image along the reflection, as on the canopy (ShipGlass.hlsl): brighter towards the horizon, the
    // ground below it. Rough surfaces blur it into the sky's light; under the hull it dims with the sky.
    const float3 r = reflect(-v, n);
    const float ru = dot(r, up);
    const float3 hemisphere = lerp(ground / PI, sky / PI * (1.4 - 0.9 * saturate(ru)), smoothstep(-0.08, 0.08, ru));
#ifdef SHIP_SCENE_REFLECTIONS
    const float3 fallback = lunar ? hemisphere : ReflectionPlanet(input.pos, r);
    const float3 env = ShipReflectedEnvironment(input.pos, n, r, roughness, fallback);
    const float3 skyLit = diffuse * skyE + sheen * env * occlusion * (1.0 - 0.28 * roughness);
#else
    const float3 env = hemisphere;
    const float3 skyLit = diffuse * skyE
                        + sheen * lerp(env * lerp(0.2, 1.0, open) * occlusion, skyE / PI, sqrt(roughness)) * (1.0 - 0.5 * roughness);
#endif

    // The lights that the flight animates (Ship.hlsli's roles): the nozzles' cores with the gas, the white strobes'
    // double flash every 1.3 s, the red beacons' pulse, the top and the bottom one in turn.
    float glow = 1.0;
    const float clock = shipTurn.z;
    float3 emission = m.emission;
    if (m.role == SHIP_ROLE_HOT) {
        const float power = saturate(shipThrust.x);
        if (ShipShuttle()) emission = ExhaustRadiance(power, emission.r);
        else glow = 0.04 + 0.96 * pow(power, 1.5);
    }
    else if (m.role == SHIP_ROLE_STROBE)
    {
        const float t = frac(clock / 1.3);
        glow = step(t, 0.035) + step(abs(t - 0.14), 0.0175);
    }
    else if (m.role == SHIP_ROLE_BEACON)
        glow = 0.03 + pow(saturate(sin(2.0 * PI * (clock * 0.8 + (input.local.z < 0.0 ? 0.5 : 0.0)))), 6.0);

    Output o;
    const bool dimmable=screen || navigatorDial || (m.role==0 && shipOptions.y>.5) || (ShipNavigator() && m.role==11);
    const float panelGain=dimmable?NightInstrumentGain():1.0;
    o.radiance = float4(sunLit + skyLit + panelGain*(instrumentEmission + glow * emission * (screen ? image : ShipImage(m.image[4], m.uv[4], input.uv, 1.0).rgb)),
                        length(input.pos) / 1000.0);
    [branch] if (ShipShuttle() && shipAutomation.y>.5 && !screen) {
        const float3 localN = float3(dot(n,shipModel[0].xyz),dot(n,shipModel[1].xyz),dot(n,shipModel[2].xyz));
        const float3 localV = float3(dot(v,shipModel[0].xyz),dot(v,shipModel[1].xyz),dot(v,shipModel[2].xyz));
        o.radiance.rgb+=ShuttleWalkLight(input.local,localN,localV,albedo,metallic,roughness)*occlusion;
    }
    const float heat = EntryIntensity();
    if (heat > 0.002 && !screen && !navigatorDial && m.role != SHIP_ROLE_HOT) {
        const bool innerField = ShipNavigator() && m.role == 11;
        const float3 localN = float3(dot(n, shipModel[0].xyz), dot(n, shipModel[1].xyz), dot(n, shipModel[2].xyz));
        const float3 localV = float3(dot(v, shipModel[0].xyz), dot(v, shipModel[1].xyz), dot(v, shipModel[2].xyz));
        const float3 heatLight = EntryRetainerLight(input.local, localN, localV, albedo, roughness, innerField, heat);
        o.radiance.rgb += heatLight * min(1.0, 1.3 / max(Exposure(), 1.0));
    }
    if (ShipNavigator() && (m.role == 11 || navigatorDial))
    {
        const float3 localN = float3(dot(n, shipModel[0].xyz), dot(n, shipModel[1].xyz), dot(n, shipModel[2].xyz));
        const float3 localV = float3(dot(v, shipModel[0].xyz), dot(v, shipModel[1].xyz), dot(v, shipModel[2].xyz));
        o.radiance.rgb += panelGain*NavigatorCabinLights(input.local, localN, localV, albedo, metallic, roughness);
    }
    o.radiance.rgb += EmDynamicLight(input.pos, n, v, albedo, roughness, metallic);
#ifdef SHIP_SCENE_REFLECTIONS
    if (!lunar) o.radiance.rgb = ReflectionAerial(o.radiance.rgb, input.pos);
    o.radiance.a = -max(o.radiance.a, 1e-6); // opaque overlay, included in the ship's temporal reprojection
#else
    // Alpha follows opaque raster coverage through the depth test, including at ground contact.
    o.sunPart = float4(sunLit, 1.0);
#endif
    return o;
}
