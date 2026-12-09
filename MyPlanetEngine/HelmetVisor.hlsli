// Optical paths through the clear pressure visor. Coordinates are metres in the wearer's head frame.
#include "VisorGlassSurface.hlsli"
Texture2D<float4> visorSky : register(t6);
Texture2D<float4> visorEnvironment : register(t11);
Texture2D<float4> visorSoftScene : register(t14);

float4 VisorIncidentLight(float3 headRay) {
    const float3 faceRay = headRay.x*camRight.xyz + headRay.y*camUp.xyz + headRay.z*camForward.xyz;
    const float3 d = PlanetDirection(faceRay);
    uint width,height;
    visorEnvironment.GetDimensions(width,height);
    const float u = dot(d.xz,d.xz) > 1.e-12 ? atan2(d.z,d.x)/(2.0*PI)+0.5 : 0.5;
    return visorEnvironment.SampleLevel(linearClamp,float2((1.0+u*(width-2))/width,acos(clamp(d.y,-1.0,1.0))/PI),0);
}

float3 VisorBackground(float2 uv) {
    return visorScene.SampleLevel(linearClamp,uv,0).rgb;
}

// A finite entrance pupil integrates a cone of rays through water or mist in front of the focal plane.
float3 VisorDiffuse(float2 uv, float2 radius) {
    float3 light = 0.36*visorSoftScene.SampleLevel(linearClamp,uv,0).rgb;
    light += 0.16*(visorSoftScene.SampleLevel(linearClamp,uv+float2(radius.x,0),0).rgb
                 + visorSoftScene.SampleLevel(linearClamp,uv-float2(radius.x,0),0).rgb
                 + visorSoftScene.SampleLevel(linearClamp,uv+float2(0,radius.y),0).rgb
                 + visorSoftScene.SampleLevel(linearClamp,uv-float2(0,radius.y),0).rgb);
    return light;
}

float3 VisorRefractedScene(float3 direction, float2 projection, float cone, float exposure) {
    const float2 uv = 0.5+0.5*direction.xy/(max(direction.z,0.01)*projection);
    const float2 margin = min(uv,1.0-uv);
    const float inside = direction.z>0.0 ? smoothstep(0.0,0.018,min(margin.x,margin.y)) : 0.0;
    const float3 filtered = VisorDiffuse(uv,0.5*cone/abs(projection));
    if (inside>=1.0) return filtered;
    return lerp(VisorIncidentLight(normalize(direction)).rgb*exposure,filtered,inside);
}

float VisorHighlight(float3 reflected, float3 source, float roughness) {
    const float3 delta = reflected-source;
    const float a2 = dot(delta,delta);
    const float width = SUN_ANGULAR_RADIUS*SUN_ANGULAR_RADIUS + roughness*roughness;
    return (0.00024/width)*exp2(-a2/width);
}

float VisorSunVisibility(float3 source, float2 projection) {
    const float fallback = VisorIncidentLight(source).a;
    const float2 uv = 0.5+0.5*source.xy/(max(source.z,0.01)*projection);
    const float2 edge = min(uv,1.0-uv);
    const float observed = source.z>0.0 ? smoothstep(0.0,0.025,min(edge.x,edge.y)) : 0.0;
    if (observed<=0) return fallback;
    // The high-resolution sky path also accounts for a solar disc intercepted by terrain or branches.
    const float2 radius = 0.33*SUN_ANGULAR_RADIUS/(max(source.z,0.12)*abs(projection));
    const float4 sunBody = celestialPosition[CELESTIAL_SUN];
    const float nearSun = length(sunBody.xyz)-1.01*sunBody.w;
    const float2 offsets[3] = { float2(0,-1),float2(0.866,0.5),float2(-0.866,0.5) };
    float light = 0;
    [unroll] for (int i=0;i<3;++i) {
        const float2 p = uv+radius*offsets[i];
        const float distance = abs(visorScene.SampleLevel(linearClamp,p,0).a);
        const float4 path = visorSky.SampleLevel(linearClamp,p,0);
        if (distance==0 || distance>=nearSun) light += max(dot(path.rgb,CELESTIAL_LUMA),path.a);
    }
    return lerp(fallback,saturate(light/3.0),observed);
}

float3 HelmetOptics(float2 uv, float distanceMetres, float exposure) {
    const float2 projection = float2(camRight.w,-camUp.w);
    const float3 ray = normalize(float3((2.0*uv-1.0)*projection,1));
    const float radius = VISOR_INNER_RADIUS, thickness = VISOR_WALL_METRES, ior = 1.5;
    const float3 centre = float3(0,0.008,0.068);
    const float along = dot(centre,ray);
    const float3 inner = ray*(along + sqrt(radius*radius - dot(centre,centre) + along*along)) - centre;
    const float3 normal = inner/radius;
    const float2 q = radius*float2(atan2(normal.x,normal.z), -asin(clamp(normal.y,-1.0,1.0)));
    const float footprint = max(length(ddx(q)),length(ddy(q)));

    // Trace air -> visor -> air. Taking the small root as a quotient retains the millimetre wall thickness.
    const float3 inGlass = refract(ray,-normal,1.0/ior);
    const float shell = thickness*(2.0*radius+thickness);
    const float b = dot(inner,inGlass);
    const float3 outer = inner + inGlass*(shell/(b+sqrt(b*b+shell)));
    const float3 outerNormal = outer/(radius+thickness);
    const float3 transmitted = refract(inGlass,-outerNormal,ior);
    const float3 exitPoint = outer + centre;
    const float inverseRange = distanceMetres > 0 ? 1.0/max(distanceMetres,0.35) : 0.0;
    const float3 sightline = transmitted + inverseRange*(exitPoint-transmitted*dot(exitPoint,transmitted));
    const float2 dryUv = saturate(0.5+0.5*sightline.xy/(sightline.z*projection));

    // From inside, an outer-surface return first crosses the inner wall again. The two reflected
    // directions separate optically, particularly when a compact light crosses the curved side.
    const float3 innerReturn = reflect(ray,normal);
    const float3 backInGlass = reflect(inGlass,outerNormal);
    const float backB = -dot(outer,backInGlass);
    const float3 backPoint = outer + backInGlass*(shell/(backB+sqrt(max(backB*backB-shell,0.0))));
    const float3 outerReturn = refract(backInGlass,normalize(backPoint),ior);
    const float3 farSide = (inner-innerReturn*(2.0*dot(inner,innerReturn)))/radius;
    const float sideTransmission = smoothstep(-0.74,0.12,farSide.z);
    const float3 innerF = VisorCoating(saturate(dot(ray,normal)));
    const float outerF = GlassFresnel(dot(inGlass,outerNormal));
    const float3 outerShare = (1.0-innerF)*(1.0-innerF)*outerF/(1.0-innerF*outerF);
    const float3 transmission = 1.0-innerF-outerShare;

    const bool lunar = erosionMode.w != 0;
    const uint body = max(erosionMode.w,1u)-1u;
    const float3 sun = normalize(celestialPosition[CELESTIAL_SUN].xyz);
    const float3 up = lunar ? -normalize(celestialPosition[body].xyz) : camVertical.xyz;
    const float3 source = float3(dot(sun,camRight.xyz),dot(sun,camUp.xyz),dot(sun,camForward.xyz));
    const float3 solar = lunar ? celestialLight[body].w.xxx : SunTransmittance(max(camVertical.w,0),dot(up,sun),0);
    const float visibleSun = VisorSunVisibility(source,projection)*smoothstep(-0.012,0.025,dot(up,sun));
    const float3 sunLight = min(exposure,4.0)*visibleSun * solar / max(max(solar.r,solar.g),0.012);
    const float3 towardFlash = lightning.xyz/max(length(lightning.xyz),1.0);
    const float3 flash = float3(dot(towardFlash,camRight.xyz),dot(towardFlash,camUp.xyz),dot(towardFlash,camForward.xyz));
    const float residue = VisorResidue(q,footprint);
    const float rough = 0.009+0.19*residue;
    const float3 innerLight = VisorIncidentLight(innerReturn).rgb*exposure + sunLight*VisorHighlight(innerReturn,source,rough);
    const float3 outerLight = VisorIncidentLight(outerReturn).rgb*exposure + sunLight*VisorHighlight(outerReturn,source,rough*1.35);
    const float3 stroke = STROKE_TINT*lightning.w*pow(saturate(dot(innerReturn,flash)),10.0);
    const float3 reflection = sideTransmission*(innerF*innerLight + outerShare*outerLight + (innerF+outerShare)*stroke);
    const float3 background = VisorBackground(dryUv);
    float3 through = background*transmission + reflection;

    if (visor.z>0.002) {
        const float2 waterQ = (radius+thickness)*float2(atan2(outerNormal.x,outerNormal.z),-asin(clamp(outerNormal.y,-1.0,1.0)));
        const float4 bead = VisorWaterNormal(waterQ);
        if (bead.z>0.002) {
            const float3 tangentX = normalize(float3(outerNormal.z,0,-outerNormal.x));
            const float3 tangentDown = cross(tangentX,outerNormal);
            const float3 cap = normalize(outerNormal + bead.x*tangentX/max(length(outerNormal.xz),0.15) + bead.y*tangentDown);
            const float3 inWater = refract(inGlass,-outerNormal,ior/1.333);
            const float3 wetRay = refract(inWater,-cap,1.333);
            const float3 bounced = reflect(inWater,cap);
            const float3 waterLight = VisorIncidentLight(bounced).rgb*exposure
                                    + sunLight*VisorHighlight(bounced,source,0.013)
                                    + STROKE_TINT*lightning.w*pow(saturate(dot(bounced,flash)),12.0);
            float3 water = waterLight;
            if (dot(wetRay,wetRay)>0.5) {
                const float f = 0.0204+0.9796*pow(1.0-saturate(dot(wetRay,cap)),5.0);
                const float3 wetSight = wetRay+inverseRange*(exitPoint-wetRay*dot(exitPoint,wetRay));
                const float cone = 0.008+0.070*saturate(length(bead.xy));
                water = lerp(VisorRefractedScene(wetSight,projection,cone,exposure),waterLight,f);
            }
            // Index matching at a wet outer face suppresses the bright dry air/glass return beneath the bead.
            const float3 underWater = (1.0-innerF)*0.9965*water + sideTransmission*(innerF*innerLight+0.0035*outerLight);
            const float pupil = lerp(950.0,1800.0,smoothstep(0.0,6.0,log2(max(exposure,1.0))));
            const float coverage = lerp(0.31,0.79,smoothstep(55.0,pupil,bead.w));
            through = lerp(through,underWater,coverage*bead.z*smoothstep(0.002,0.04,visor.z));
        }
    }

    // Thin surface deposits take light out of the sharp transmitted ray and redirect nearby light into it.
    // Backlit polish can brighten a dark ridge and appear darker against the bright sky above it.
    const float3 surroundings = VisorDiffuse(dryUv,0.012/abs(projection));
    const float incidence = saturate(dot(normal,source));
    const float forward = 1.0-saturate(dot(ray,source));
    const float scatter = residue*(1.0+0.70*(1.0-saturate(dot(ray,normal))));
    const float sunLobe = 2.8*exp2(-forward/0.032)+0.13*exp2(-forward/0.14);
    const float3 scattered = min(surroundings,4.0) + incidence*sunLight*sunLobe
                           + STROKE_TINT*lightning.w*pow(saturate(dot(ray,flash)),6.0);
    through = lerp(through,scattered,scatter);
    const float polishingMark = GlassHairline(q+float2(0.019,0.042),max(footprint,0.00024));
    through += polishingMark*(0.12*sunLight*incidence*sunLobe + 0.05*min(innerLight,2.0)*sideTransmission);

    // Moisture on the inside diffuses the scene in two rising plumes. Exhalation builds it and ventilation clears it.
    if (visor.y>0.002) {
        const float side = abs(q.x+0.009);
        const float plume = smoothstep(0.035,0.115,q.y+0.25*side)
                          + 0.36*smoothstep(0.095,0.185,side)*smoothstep(-0.035,0.055,q.y);
        const float mist = saturate(plume)*visor.y*(0.38+0.42*VisorNoise(q*42.0+float2(2.4,-1.3)));
        if (mist>0.003) {
            const float2 blur = (0.003+0.020*mist)*float2(camUp.w/camRight.w,1.0);
            const float3 diffuse = VisorDiffuse(dryUv,blur);
            through = lerp(through,0.65*diffuse+0.35*min(surroundings,3.0)+0.30*incidence*sunLight*sunLobe,mist);
        }
    }
    return max(through,0.0);
}
