#include "Dome.hlsli"

// Direction B AAA aerospace titanium, bolted armor, sequential telemetry LED strips & hydraulic drums.
// Outputs HDR radiance (with km distance in alpha) + direct solar share for the scene compositor.
struct Output { float4 radiance : SV_TARGET0; float4 sunPart : SV_TARGET1; };

static const float3 TITANIUM_DARK = float3(0.115, 0.128, 0.148);
static const float3 TITANIUM_MID  = float3(0.245, 0.268, 0.296);
static const float3 TITANIUM_HI   = float3(0.480, 0.505, 0.540);
static const float3 ARMOR_SLATE   = float3(0.075, 0.084, 0.098);
static const float3 HAZARD        = float3(0.860, 0.560, 0.040);
static const float3 CARBON_SEAL   = float3(0.024, 0.027, 0.032);
static const float3 GOLD_MLI      = float3(0.760, 0.535, 0.135);
static const float3 LED_WARM      = float3(1.000, 0.830, 0.580);
static const float3 LED_AMBER     = float3(1.000, 0.500, 0.065);
static const float3 LED_CYAN      = float3(0.140, 0.860, 0.940);
static const float3 LED_GREEN     = float3(0.180, 0.940, 0.440);

float Band(float x, float halfWidth, float pixel)
{
    return saturate((halfWidth - abs(x)) / max(pixel, 1e-4) + 0.5);
}

float Disc(float2 d, float radius, float pixel)
{
    return saturate((radius - length(d)) / max(pixel, 1e-4) + 0.5);
}

// Brushed aerospace titanium longitudinal micro-grain [0.90 .. 1.10].
float BrushedGrain(float uAlong, float uCross)
{
    const float g1 = DomeNoise2(float2(uAlong * 2.6, uCross * 34.0));
    const float g2 = DomeNoise2(float2(uAlong * 9.5 + 17.0, uCross * 82.0));
    return 0.91 + 0.18 * (0.65 * g1 + 0.35 * g2);
}

Output PSMain(DomePoint input)
{
    const float3 n = normalize(input.normal);
    const float3 v = normalize(-input.pos);
    const float3 toSun = normalize(sun.xyz);
    const float3 u = up.xyz;
    const float pixel = max(0.7 * length(fwidth(input.pos)), 1e-4);
    const uint shell = input.id.x, face = input.id.y, piece = input.id.z;
    const uint k = shell % DOME_SHELLS;

    const float rawOpen = state.z;
    const bool moving = (abs(state.x) > 0.05) || (rawOpen > 0.004 && rawOpen < 0.996);
    const float moveSign = state.x >= 0.0 ? 1.0 : -1.0;
    const bool isOpen = rawOpen >= 0.996;
    const float clk = axis.w;

    float3 albedo = TITANIUM_DARK;
    float3 emission = 0.0;
    float metal = 0.72;
    float specPower = 64.0;
    float gloss = 0.42;

    if (domePart == DOME_BEAMS)
    {
        const float along = input.uv.x;
        const float tNorm = input.uv.y; // [0..1] across beam width
        const float dNorm = input.uv.z; // [0..1] outer cap -> inner face
        const float joint = DomeShellRadius(k) * 2.0 * DOME_REACH / float(DOME_ALONG);
        const float grain = BrushedGrain(along, tNorm * DOME_BEAM + dNorm * 0.25);

        albedo = TITANIUM_DARK * grain;
        metal = 0.78;
        gloss = 0.48;
        specPower = 72.0;

        // Machined anodized splice flange + twin forged titanium hex bolt heads at every geodesic node.
        const float cellFrac = frac(along / joint + 0.5) - 0.5;
        const float cellM = cellFrac * joint;
        const float flange = Band(cellM, 0.115, pixel);
        const float seam = Band(cellM, 0.012, pixel);
        albedo = lerp(albedo, TITANIUM_MID * grain, 0.82 * flange);
        albedo *= 1.0 - 0.45 * seam;
        // Twin hex bolt heads flanking each splice seam.
        const float bOff = abs(tNorm - 0.5) * DOME_BEAM;
        const float bolt = max(Disc(float2(cellM - 0.055, bOff - 0.075), 0.018, pixel),
                               Disc(float2(cellM + 0.055, bOff - 0.075), 0.018, pixel));
        albedo = lerp(albedo, TITANIUM_HI, 0.85 * bolt * flange);

        // Apex mating seam: crisp yellow/black diagonal chevron safety stripe + carbon vacuum gasket.
        if (k == DOME_SHELLS - 1u && piece == 1u)
        {
            if (face == 1u || face == 0u)
            {
                const float diag = frac(along / 0.88 + (face == 0u ? tNorm * 0.45 : dNorm * 0.45));
                const float chevronMask = face == 0u ? step(0.62, tNorm) : step(0.18, dNorm) * step(dNorm, 0.84);
                const float3 chev = diag < 0.5 ? HAZARD : CARBON_SEAL;
                albedo = lerp(albedo, chev, chevronMask);
                metal = lerp(metal, 0.15, chevronMask);
            }
            if (face == 1u)
            {
                const float gasket = step(dNorm, 0.16);
                albedo = lerp(albedo, CARBON_SEAL, gasket);
                metal = lerp(metal, 0.05, gasket);
            }
        }
        else if (piece == 0u && k > 0u && (face == 1u || face == 2u))
        {
            // Lower weather-lap pressure gasket lip.
            const float seal = smoothstep(0.66, 0.80, dNorm);
            albedo = lerp(albedo, CARBON_SEAL, seal);
            metal = lerp(metal, 0.06, seal);
        }

        // Integrated sequential LED guide strips recessed along the inner face of every primary arch.
        if (face == 0u)
        {
            const float stripCenter = (k == DOME_SHELLS - 1u && piece == 1u) ? 0.34 : 0.50;
            const float ledRecess = Band((tNorm - stripCenter) * DOME_BEAM, 0.032, pixel);
            const float ledCore = Band((tNorm - stripCenter) * DOME_BEAM, 0.016, pixel) * (1.0 - flange * 0.85);
            albedo = lerp(albedo, ARMOR_SLATE, ledRecess);
            if (moving)
            {
                // Sequential directional chase wave + pulsing cyan telemetry ticks while telescoping!
                const float chase = pow(0.5 + 0.5 * cos((along / 1.45 - moveSign * clk * 3.8 + float(k) * 0.9) * 2.0 * DOME_PI), 4.0);
                const float tick = Band(cellM, 0.045, pixel) * (0.45 + 0.55 * sin(clk * 7.0 + float(k)));
                emission += ledCore * (LED_AMBER * (0.55 + 3.4 * chase) + LED_CYAN * 1.1 * tick);
            }
            else if (isOpen)
            {
                // Emerald-green takeoff clearance glow when shells are fully nested & clear!
                const float pulse = 0.78 + 0.22 * sin(clk * 2.0 + along * 0.35);
                emission += ledCore * LED_GREEN * 2.1 * pulse;
            }
            else
            {
                // Steady warm-white + cyan pressurised cabin status along the closed dome arches!
                const float cyanTick = Band(cellM, 0.09, pixel);
                const float3 statusCol = lerp(LED_WARM * 1.35, LED_CYAN * 2.1, cyanTick);
                emission += ledCore * statusCol;
            }
        }
        else if (face == 3u)
        {
            // Exterior titanium arch spine: subtle machined dark bevel + faint outer status ticks.
            const float centerGroove = Band((tNorm - 0.5) * DOME_BEAM, 0.014, pixel);
            albedo *= 1.0 - 0.32 * centerGroove;
            if (moving)
            {
                const float extChase = pow(0.5 + 0.5 * cos((along / 1.8 - moveSign * clk * 3.5) * 2.0 * DOME_PI), 6.0);
                emission += centerGroove * LED_AMBER * 2.2 * extChase * (1.0 - flange);
            }
        }
    }
    else if (domePart == DOME_RIBS)
    {
        const float across = input.uv.x;
        const float uW = input.uv.y;
        const float dNorm = input.uv.z;
        const bool isEnd = input.uv.w > 0.5;
        const float grain = BrushedGrain(across * 6.0, uW * 0.25 + dNorm * 0.2);

        albedo = (isEnd ? TITANIUM_MID * 0.85 : TITANIUM_DARK) * grain;
        metal = 0.76;
        gloss = 0.45;
        specPower = 68.0;

        // Machined steel node gusset plates & 4-bolt clusters at ends and mid-span.
        const float nodeDist = min(min(across, 1.0 - across), abs(across - 0.5));
        const float gusset = smoothstep(0.055, 0.038, nodeDist);
        albedo = lerp(albedo, TITANIUM_MID * 1.08 * grain, 0.78 * gusset);
        const float bCross = abs(uW - 0.5) * (isEnd ? 2.15 * DOME_RIB : DOME_RIB);
        const float bAlong = abs(nodeDist - 0.022) * 5.4;
        const float bolt = Disc(float2(bAlong, bCross - 0.042), 0.015, pixel);
        albedo = lerp(albedo, TITANIUM_HI, 0.9 * bolt * gusset);

        // End-frames next to bearing drums get a subtle gold-MLI thermal insulation accent strip.
        if (isEnd && face != 0u)
        {
            const float mliBand = Band(dNorm - 0.42, 0.14, pixel * 3.0) * (1.0 - gusset);
            albedo = lerp(albedo, GOLD_MLI * (0.88 + 0.24 * DomeNoise2(float2(across * 28.0, dNorm * 14.0))), 0.65 * mliBand);
            gloss = lerp(gloss, 0.78, mliBand);
        }

        // Subtle inner rib telemetry dashes syncing with the primary arches.
        if (face == 0u)
        {
            const float dash = Band((uW - 0.5) * DOME_RIB, 0.012, pixel) * Band(frac(across * 4.0) - 0.5, 0.18, pixel * 0.5) * (1.0 - gusset);
            if (moving)
            {
                const float wave = pow(0.5 + 0.5 * sin(clk * 6.0 - float(k) * 1.2 + across * 4.0), 4.0);
                emission += dash * LED_AMBER * (0.4 + 2.0 * wave);
            }
            else if (isOpen) emission += dash * LED_GREEN * 1.1;
            else             emission += dash * LED_CYAN * 1.25;
        }
    }
    else if (domePart == DOME_RING)
    {
        const float turn = input.uv.x;
        const float arc = turn * centre.w;
        const float height = input.uv.y;
        const float radialOff = input.uv.z;
        const float grain = BrushedGrain(arc, height * 2.5 + radialOff);

        albedo = TITANIUM_DARK * 1.05 * grain;
        metal = 0.78;
        gloss = 0.46;
        specPower = 60.0;

        if (face == 0u || face == 1u)
        {
            // Inner wall + recessed floodlight cove: 48 warm-amber aerospace bay floodlight fixtures!
            const float segArc = (frac(turn / (2.0 * DOME_PI) * 48.0) - 0.5) * (2.0 * DOME_PI * centre.w / 48.0);
            const float panelSeam = Band(frac(turn / (2.0 * DOME_PI) * 24.0 + 0.5) - 0.5, 0.004, pixel / 4.0);
            albedo *= 1.0 - 0.40 * panelSeam;
            if (face == 1u)
            {
                const float housing = Band(segArc, 0.44, pixel) * Band(height - 0.27, 0.105, pixel);
                const float lens = Band(segArc, 0.34, pixel) * Band(height - 0.27, 0.062, pixel);
                const float louver = 0.80 + 0.20 * sin(segArc * 38.0);
                albedo = lerp(albedo, ARMOR_SLATE, housing);
                emission += LED_WARM * (isOpen ? 2.6 : 4.2) * lens * louver;
                // Subtle cyan status pilot LED beside every second floodlight bezel.
                const float pilot = Disc(float2(segArc - 0.52, height - 0.27), 0.024, pixel);
                emission += pilot * (moving ? LED_AMBER * 3.0 : isOpen ? LED_GREEN * 2.4 : LED_CYAN * 2.4);
            }
        }
        else if (face == 2u)
        {
            // Inner top hazard coping bevel: crisp yellow/black diagonal aerospace chevron!
            const float diag = frac(arc / 0.78 + input.uv.w * 0.4);
            albedo = diag < 0.5 ? HAZARD : CARBON_SEAL;
            metal = 0.14;
            gloss = 0.24;
        }
        else if (face == 3u)
        {
            // Top 4-tier telescoping shell track deck: machined rail channels + illuminated guide strips + bolts!
            const float trackPos = (radialOff - 0.35) / DOME_NEST;
            const float trackFrac = frac(trackPos);
            const float channel = step(0.18, trackFrac) * step(trackFrac, 0.56) * step(0.0, trackPos) * step(trackPos, 4.0);
            const float railLine = Band(trackFrac - 0.37, 0.06, pixel * 3.0) * step(0.0, trackPos) * step(trackPos, 4.0);
            albedo = lerp(TITANIUM_MID * grain, ARMOR_SLATE, channel);
            const float tiePlate = Band(frac(turn / (2.0 * DOME_PI) * 48.0 + 0.5) - 0.5, 0.012, pixel / 2.0);
            albedo = lerp(albedo, TITANIUM_HI * 0.8, 0.45 * tiePlate * (1.0 - channel));
            const float3 trackLed = moving ? LED_AMBER * (1.0 + 1.6 * sin(clk * 6.0 + turn * 8.0))
                                           : isOpen ? LED_GREEN * 1.4 : LED_CYAN * 1.1;
            emission += railLine * trackLed * 0.75;
        }
        else
        {
            // Outer armored cornice, gusset ribs, hex bolts & subtle lunar regolith skirt near the parapet seam.
            const float ribPhase = frac(turn / (2.0 * DOME_PI) * 48.0 + 0.5) - 0.5;
            const float rib = Band(ribPhase, 0.095, pixel / 1.2);
            const float panelJoint = Band(frac(turn / (2.0 * DOME_PI) * 24.0 + 0.5) - 0.5, 0.006, pixel / 2.0);
            albedo = lerp(TITANIUM_DARK * grain, TITANIUM_MID * 1.05 * grain, 0.75 * rib);
            albedo *= 1.0 - 0.42 * panelJoint;
            // Forged titanium hex bolts along top & bottom of every outer gusset rib.
            const float ribM = ribPhase * (2.0 * DOME_PI * (centre.w + 1.1) / 48.0);
            const float bolt = max(Disc(float2(ribM, height - 0.38), 0.028, pixel),
                                   Disc(float2(ribM, height - 0.11), 0.028, pixel));
            albedo = lerp(albedo, TITANIUM_HI, 0.88 * bolt);
            // Subtle horizontal amber perimeter clearance bar embedded mid-wall.
            if (face == 5u)
            {
                const float slit = Band(height - 0.25, 0.018, pixel) * (1.0 - rib);
                emission += slit * (moving ? LED_AMBER * 2.8 : LED_AMBER * 0.75);
            }
            // Regolith dust accumulation along the lowest 12 cm anchor flange.
            const float dust = smoothstep(0.08, -0.08, height) * 0.55;
            albedo = lerp(albedo, DOME_REGOLITH * 1.45, dust);
            metal = lerp(metal, 0.05, dust);
        }
    }
    else // DOME_DRUMS (sub-parts: 0 barrel, 1 end-caps, 2 gusset fins, 3 base saddle, 4 beacon housing, 5 beacon lens)
    {
        const float drumR = DomeDrumRadius();
        albedo = TITANIUM_DARK;
        metal = 0.80;
        gloss = 0.50;
        specPower = 72.0;

        if (face == 0u)
        {
            const float turn = input.uv.x;
            const float along = input.uv.y;
            const float qy = input.uv.z;
            const float grain = BrushedGrain(along * 2.0, turn * drumR);
            albedo = TITANIUM_DARK * grain;

            if (piece == 0u)
            {
                // Concentric geared drive ring — teeth physically rotate with opening up.w!
                const float gearPhase = frac((turn / DOME_PI) * 18.0 + up.w * 12.0 * (shell == 0u ? 1.0 : -1.0));
                const float tooth = smoothstep(0.35, 0.45, gearPhase) * smoothstep(0.88, 0.78, gearPhase);
                albedo = lerp(ARMOR_SLATE, TITANIUM_HI * 0.92 * grain, tooth);
                const float glowGroove = Band(qy - 0.82, 0.08, pixel * 2.0);
                emission += glowGroove * (moving ? LED_AMBER * 3.0 : isOpen ? LED_GREEN * 1.8 : LED_CYAN * 2.0);
            }
            else if (piece == 2u)
            {
                // Hydraulic piston collar + gold-MLI thermal jacket + machined chrome sleeve!
                const float mli = Band(qy - 0.50, 0.24, pixel * 2.0);
                const float crinkle = 0.82 + 0.36 * DomeNoise2(float2(turn * 26.0, along * 28.0));
                albedo = lerp(TITANIUM_HI * 0.95 * grain, GOLD_MLI * crinkle, mli);
                gloss = lerp(0.80, 0.72, mli);
                specPower = 96.0;
            }
            else if (piece == 3u)
            {
                // Main armored housing barrel: heavy machined ribs & panel bolts.
                const float seam = Band(frac(turn / DOME_PI * 6.0 + 0.5) - 0.5, 0.015, pixel / 2.0);
                const float midBand = Band(qy - 0.5, 0.14, pixel * 2.0);
                albedo = lerp(TITANIUM_DARK * grain, TITANIUM_MID * grain, 0.55 * midBand) * (1.0 - 0.4 * seam);
            }
            else if (piece == 5u || piece == 6u)
            {
                // Outer bolted end flange collar.
                albedo = TITANIUM_MID * 0.92 * grain;
                const float boltArc = (frac((turn + 0.5 * DOME_PI) / DOME_PI * 12.0) - 0.5) * (DOME_PI * drumR / 12.0);
                const float bolt = Disc(float2(boltArc, (qy - 0.5) * 0.34), 0.036, pixel);
                albedo = lerp(albedo, TITANIUM_HI, 0.9 * bolt);
            }
            else
            {
                albedo = TITANIUM_MID * 0.78 * grain;
            }
        }
        else if (face == 1u)
        {
            // Inner & outer bolted semicircular end-caps with hazard rim, concentric bearing rings & 16 hex bolts.
            const float turn = input.uv.x;
            const float rho = input.uv.y;
            const float rhoN = input.uv.z;
            const float grain = BrushedGrain(rho * 2.0, turn * 2.0);
            albedo = (rhoN < 0.28 ? TITANIUM_MID : rhoN < 0.62 ? TITANIUM_DARK : ARMOR_SLATE) * grain;

            // Concentric machined bearing seal grooves.
            const float grooves = max(Band(rhoN - 0.28, 0.016, pixel * 0.5),
                                      max(Band(rhoN - 0.56, 0.014, pixel * 0.5), Band(rhoN - 0.84, 0.014, pixel * 0.5)));
            albedo *= 1.0 - 0.55 * grooves;

            // Outer yellow/black industrial safety ring.
            if (rhoN > 0.86)
            {
                const float stripe = frac((turn + 0.5 * DOME_PI) / DOME_PI * 12.0);
                albedo = stripe < 0.5 ? HAZARD : CARBON_SEAL;
                metal = 0.14;
            }
            // Forged titanium hex bolts on R = 0.72 * maxRho & R = 0.42 * maxRho.
            const float boltArc1 = (frac((turn + 0.5 * DOME_PI) / DOME_PI * 12.0) - 0.5) * (DOME_PI * rho / 12.0);
            const float bolt1 = Disc(float2(boltArc1, (rhoN - 0.72) * drumR), 0.055, pixel);
            const float boltArc2 = (frac((turn + 0.5 * DOME_PI) / DOME_PI * 6.0) - 0.5) * (DOME_PI * rho / 6.0);
            const float bolt2 = Disc(float2(boltArc2, (rhoN - 0.42) * drumR), 0.048, pixel);
            albedo = lerp(albedo, TITANIUM_HI, 0.92 * max(bolt1, bolt2));

            // Glowing status ring around the central hydraulic bearing hub!
            const float hubRing = Band(rhoN - 0.24, 0.022, pixel * 0.6);
            emission += hubRing * (moving ? LED_AMBER * 3.4 : isOpen ? LED_GREEN * 2.2 : LED_CYAN * 2.2);
        }
        else if (face == 2u)
        {
            // Radial stiffening gusset fins: anodized mid-titanium web + dark spine + recessed bolts.
            const float grain = BrushedGrain(input.uv.x * 2.0, input.uv.y * 2.0);
            albedo = (input.uv.z > 0.5 ? TITANIUM_MID * 1.06 : TITANIUM_DARK * 1.15) * grain;
            const float edgeHi = Band(input.uv.y - 0.92, 0.07, pixel * 3.0);
            albedo = lerp(albedo, TITANIUM_HI * 0.85, 0.5 * edgeHi);
        }
        else if (face == 3u)
        {
            // Armored trunnion base saddle plinth seated in pad's +-Y pocket.
            const float grain = BrushedGrain(input.uv.x * 4.0, input.uv.y * 2.0);
            albedo = (piece == 1u ? ARMOR_SLATE : TITANIUM_DARK) * grain;
            const float dust = smoothstep(0.35, 0.0, input.uv.y) * 0.45 * float(piece);
            albedo = lerp(albedo, DOME_REGOLITH * 1.4, dust);
            metal = lerp(metal, 0.1, dust);
        }
        else if (face == 4u)
        {
            // Strobe beacon armored pedestal & weather cap.
            albedo = ARMOR_SLATE * 1.25;
            metal = 0.82;
        }
        else // face == 5u: dual pulsing/rotating amber warning strobe beacon lenses!
        {
            const float bPhase = input.uv.x; // azimuth around lens
            const float bIdx = input.uv.w;
            const float rotBeam = pow(0.5 + 0.5 * cos(bPhase - clk * (moving ? 9.5 : 2.2) + float(shell) * 1.6 + bIdx * DOME_PI), 3.0);
            const float doubleFlash = step(0.55, frac(clk * 2.1 + bIdx * 0.5 + float(shell) * 0.25))
                                    + 0.65 * step(0.82, frac(clk * 2.1 + bIdx * 0.5 + float(shell) * 0.25));
            const float standby = 0.22 + 0.35 * pow(0.5 + 0.5 * sin(clk * 2.5 + bIdx * DOME_PI), 4.0);
            const float intensity = moving ? (1.8 + 8.5 * rotBeam * (0.45 + 0.55 * saturate(doubleFlash)))
                                           : (0.6 + 2.8 * rotBeam * standby);
            albedo = LED_AMBER * 0.35;
            metal = 0.05;
            gloss = 0.85;
            // Subtle protective vertical lens cage bars.
            const float cage = Band(frac(bPhase / (2.0 * DOME_PI) * 4.0 + 0.5) - 0.5, 0.045, pixel * 1.5);
            albedo = lerp(albedo, ARMOR_SLATE, cage);
            emission = LED_AMBER * intensity * (1.0 - cage);
        }
    }

    // Physically grounded Moon 1 lighting: crisp harsh solar direct + dual-lobe metallic specular +
    // sunlit regolith upward bounce + warm interior bay floodlight fill (zero blue Earth sky on Moon 1).
    const float nl = saturate(dot(n, toSun));
    const float muS = saturate(dot(u, toSun));
    const float nu = dot(n, u);
    const float3 h = normalize(toSun + v);
    const float nh = saturate(dot(n, h));
    const float nv = saturate(dot(n, v));
    const float fres = pow(1.0 - nv, 5.0);
    const float3 f0 = lerp(float3(0.04, 0.04, 0.04), max(albedo, float3(0.18, 0.19, 0.21)), metal);
    const float3 specCol = f0 + (1.0 - f0) * fres;
    const float specLobe = gloss * (0.75 * pow(nh, specPower) + 0.22 * pow(nh, 14.0));
    const float3 diffuseAlbedo = albedo * (1.0 - 0.52 * metal);
    const float3 direct = (diffuseAlbedo + specCol * specLobe) * nl * irradiance.x;

    // Subtle regolith bounce on downward/side faces + warm interior pad floodlight bounce on inward faces.
    const float3 regBounce = DOME_REGOLITH * (irradiance.x * 1.40 * muS) * (0.48 - 0.44 * nu);
    const float3 bayFill = LED_WARM * 0.060 * saturate(0.65 - 0.35 * nu) * (0.65 + 0.35 * state.y);
    const float3 rimAmbient = float3(0.012, 0.014, 0.018) * (0.5 + 0.5 * fres);
    const float3 fill = (albedo + specCol * .35) * regBounce + (albedo * bayFill + specCol * rimAmbient) * PadGain();

    Output o;
    o.radiance = float4(direct + fill + emission * PadGain(), length(input.pos) / 1000.0);
    o.sunPart = float4(direct, 0.0);
    return o;
}
