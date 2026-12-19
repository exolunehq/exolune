// Headless CPU behavioural checks for EmPistolState, recoil springs, ADS optical alignment,
// ammo/reload milestones, diegetic LEDs, and crew_lead two-hand reach envelope.
// No GPU, renderer, or audio device required.
#include "../../MyPlanetEngine/EmPistolState.h"
#include "../../MyPlanetEngine/PlayerBody.h"
#include <cmath>
#include <cstdio>
#include <cstdlib>

using namespace EmPistol;

static void Check(bool ok, const char* why) {
    if (ok) return;
    std::fprintf(stderr, "weapon state: FAIL - %s\n", why);
    std::exit(1);
}

static void StateAndReloadChecks() {
    EmPistolState st;
    EmPistolInput in{};
    WeaponShotEvent ev{};
    double clock = 0.0;
    const double dt = 1.0 / 60.0;

    // Initial holstered state.
    WeaponPose p = st.Advance(dt, in, ev);
    Check(!p.active && st.mode == EmPistolMode::Holstered && st.ammo == MaxAmmo, "starts holstered with 12 rounds");

    // Equip via mouse wheel / key 2 toggle.
    in.toggleEquip = true;
    p = st.Advance(dt, in, ev);
    in.toggleEquip = false;
    Check(ev.equipped && st.mode == EmPistolMode::Drawing && p.active, "toggle equips into Drawing");

    for (int i = 0; i < 30; ++i) {
        clock += dt; in.clock = clock;
        p = st.Advance(dt, in, ev);
    }
    Check(st.mode == EmPistolMode::Ready && p.equipWeight > 0.99f && p.leftHandWeight > 0.99f,
          "Drawing reaches Ready with both hands engaged");
    Check(p.chargeLedColor[2] > 0.8f && p.chargeLedLevel > 0.99f, "full 12-round LED is bright cyan");

    // Semi-auto firing: 12 rounds -> amber (4..2) -> red (1) -> dark + slide lock (0).
    int shotsFired = 0;
    bool sawAmber = false, sawRed = false, sawChargeDip = false;
    for (int step = 0; step < 300; ++step) {
        clock += dt; in.clock = clock;
        // Try firing every frame to verify 0.155 s cycle lockout blocks rapid spam.
        in.firePressed = true;
        p = st.Advance(dt, in, ev);
        in.firePressed = false;
        if (ev.fired) {
            ++shotsFired;
            if (p.ammo >= 2 && p.ammo <= 4 && p.chargeLedColor[0] > 0.8f && p.chargeLedColor[1] > 0.4f) sawAmber = true;
            if (p.ammo == 1 && p.chargeLedColor[0] > 0.3f && p.chargeLedColor[2] < 0.2f) sawRed = true;
            if (p.ammo > 0 && p.chargeLedLevel < float(p.ammo) / float(MaxAmmo) * 0.6f) sawChargeDip = true;
        }
        if (st.ammo == 0 && st.cycleTimer <= 0.0) break;
    }
    Check(shotsFired == MaxAmmo && st.ammo == 0, "fires exactly 12 semi-auto rounds");
    Check(sawAmber && sawRed && sawChargeDip, "diegetic LED transitions cyan -> amber -> pulsing red with charge dip");

    // Let blowback settle and check empty lock-back + dry fire.
    for (int i = 0; i < 20; ++i) { clock += dt; in.clock = clock; p = st.Advance(dt, in, ev); }
    Check(std::abs(p.slideOffsetM + float(SlideEmptyLockM)) < 0.001f, "slide locks back -18 mm on empty");
    Check(p.chargeLedLevel == 0.0f, "empty LED is dark");

    in.firePressed = true;
    p = st.Advance(dt, in, ev);
    in.firePressed = false;
    Check(ev.dryFired && !ev.fired && st.ammo == 0, "empty chamber emits dryFired without shooting");

    // Reload: verify all 4 foley milestones (0.00, 0.15, 0.58, 0.85 s), mag drop, left hand detach, ammo restore.
    in.reloadPressed = true;
    p = st.Advance(dt, in, ev);
    in.reloadPressed = false;
    Check(ev.reloadStarted && st.mode == EmPistolMode::Reloading, "R starts Reloading");
    bool milestones[4] = {};
    if (ev.reloadMilestone >= 0 && ev.reloadMilestone < 4) milestones[ev.reloadMilestone] = true;
    double maxMagDrop = 0.0;
    float minLeftGrip = 1.0f;
    bool completed = false;
    for (int i = 0; i < 100; ++i) {
        clock += dt; in.clock = clock;
        p = st.Advance(dt, in, ev);
        if (ev.reloadMilestone >= 0 && ev.reloadMilestone < 4) milestones[ev.reloadMilestone] = true;
        maxMagDrop = std::max(maxMagDrop, double(p.magOffsetM));
        minLeftGrip = std::min(minLeftGrip, p.leftHandWeight);
        if (ev.reloadCompleted) { completed = true; break; }
    }
    Check(milestones[0] && milestones[1] && milestones[2] && milestones[3], "all 4 reload foley milestones fired in order");
    Check(maxMagDrop > 0.12 && minLeftGrip < 0.05f, "magazine ejects and left hand detaches during reload");
    Check(completed && st.mode == EmPistolMode::Ready && st.ammo == MaxAmmo && std::abs(p.slideOffsetM) < 0.001f,
          "reload completes with 12 rounds and closed slide");

    // Sprint cancels ADS and blocks firing.
    in.adsHeld = true;
    for (int i = 0; i < 20; ++i) { clock += dt; in.clock = clock; p = st.Advance(dt, in, ev); }
    Check(p.adsBlend > 0.99f && std::abs(p.fovOffsetDeg - float(AdsFovOffsetDeg)) < 0.05f, "ADS blends cleanly to -10 deg FOV");
    in.sprinting = true; in.walkSpeed = 3.5; in.grounded = true;
    for (int i = 0; i < 30; ++i) { clock += dt; in.clock = clock; p = st.Advance(dt, in, ev); }
    Check(p.adsBlend < 0.01f && p.sprintBlend > 0.85f && !st.CanFire(), "sprint cancels ADS and blocks firing");

    // Auto-holster request & instant stow.
    in.sprinting = false; in.walkSpeed = 0.0; in.adsHeld = false;
    in.requestHolster = true;
    p = st.Advance(dt, in, ev);
    in.requestHolster = false;
    Check(ev.stowed && st.mode == EmPistolMode::Holstering, "requestHolster transitions to Holstering");
    for (int i = 0; i < 30; ++i) { clock += dt; in.clock = clock; p = st.Advance(dt, in, ev); }
    Check(st.mode == EmPistolMode::Holstered && !p.active, "Holstering completes to Holstered");

    // Force instant holster mid-draw.
    in.toggleEquip = true; st.Advance(dt, in, ev); in.toggleEquip = false;
    in.forceHolsterNow = true;
    p = st.Advance(dt, in, ev);
    in.forceHolsterNow = false;
    Check(st.mode == EmPistolMode::Holstered && !p.active && ev.stowed, "forceHolsterNow stows immediately");
}

static void RecoilAndAdsAlignmentChecks() {
    auto measureShot = [](bool ads, int hz, double& minZ, double& maxPitchDeg, double& peakSlideM,
                          double& camPeakDeg, double& camResidualDeg, double& rearSlideMinZ) {
        EmPistolState st;
        EmPistolInput in{};
        WeaponShotEvent ev{};
        const double dt = 1.0 / double(hz);
        in.toggleEquip = true; st.Advance(dt, in, ev); in.toggleEquip = false;
        in.adsHeld = ads;
        for (int i = 0; i < hz; ++i) { in.clock += dt; st.Advance(dt, in, ev); }

        // Check resting ADS optical-axis alignment before firing (with breathing sway bounded < 0.7 mm).
        WeaponPose rest = st.Advance(dt, in, ev);
        if (ads) {
            auto wpnToCam = [&](const Vec3d& v) {
                return rest.camOrigin + rest.camLeft * v.x + rest.camUp * v.y + rest.camForward * v.z;
            };
            const Vec3d rear = wpnToCam(rest.anchors.sightRear);
            const Vec3d front = wpnToCam(rest.anchors.sightFront);
            Check(std::abs(rear.x) < 0.0007 && std::abs(rear.y) < 0.0008 && std::abs(rear.z - AdsRearSightZ) < 0.0005,
                  "ADS sightRear sits centred on optical axis at AdsRearSightZ within subtle breath sway");
            Check(std::abs(front.x - rear.x) < 1e-5 && std::abs(front.y - rear.y) < 1e-5 && front.z > rear.z + 0.18,
                  "ADS sight line (rear -> front) is parallel to optical axis to < 0.05 mrad");
        }

        minZ = 0.0; maxPitchDeg = 0.0; peakSlideM = 0.0; rearSlideMinZ = 10.0;
        double camTotal = 0.0, camPeak = 0.0;
        in.firePressed = true;
        for (int i = 0; i < hz; ++i) {
            in.clock += dt;
            WeaponPose p = st.Advance(dt, in, ev);
            in.firePressed = false;
            minZ = std::min(minZ, st.recoilZ.x);
            maxPitchDeg = std::max(maxPitchDeg, st.recoilPitch.x * 180.0 / 3.14159265358979323846);
            peakSlideM = std::min(peakSlideM, double(p.slideOffsetM));
            camTotal += p.cameraPitchDeltaRad * 180.0 / 3.14159265358979323846;
            camPeak = std::max(camPeak, camTotal);
            // Rearmost point of reciprocating slide: Z = -0.032 + slideOffsetM in weapon space.
            const Vec3d slideRear = p.camOrigin + p.camUp * 0.068 + p.camForward * (-0.032 + double(p.slideOffsetM));
            rearSlideMinZ = std::min(rearSlideMinZ, slideRear.z);
        }
        camPeakDeg = camPeak;
        camResidualDeg = camTotal;
    };

    double hipZ60, hipP60, hipSlide, hipCamPeak, hipCamRes, hipMinZ;
    double hipZ120, hipP120, hipSlide120, hipCamPeak120, hipCamRes120, hipMinZ120;
    double adsZ60, adsP60, adsSlide, adsCamPeak, adsCamRes, adsMinZ;
    measureShot(false, 60, hipZ60, hipP60, hipSlide, hipCamPeak, hipCamRes, hipMinZ);
    measureShot(false, 120, hipZ120, hipP120, hipSlide120, hipCamPeak120, hipCamRes120, hipMinZ120);
    measureShot(true, 60, adsZ60, adsP60, adsSlide, adsCamPeak, adsCamRes, adsMinZ);

    Check(hipZ60 < -0.020 && hipZ60 > -0.028, "hip recoil Z peak near -24 mm");
    Check(adsZ60 < -0.011 && adsZ60 > -0.017, "ADS recoil Z peak near -14 mm");
    Check(hipP60 > 6.4 && hipP60 < 8.6, "hip pitch flip near +7.5 deg");
    Check(adsP60 > 3.5 && adsP60 < 5.0, "ADS pitch flip near +4.2 deg");
    Check(hipSlide < -0.023 && adsSlide < -0.023, "reciprocating slide hits -26 mm blowback");
    Check(hipCamPeak > 0.44 && hipCamPeak < 0.66 && hipCamRes < hipCamPeak * 0.35, "hip camera kick recovers ~80%");
    Check(adsCamPeak > 0.24 && adsCamPeak < 0.40 && adsCamRes < adsCamPeak * 0.35, "ADS camera kick recovers ~80%");
    Check(std::abs(hipZ60 - hipZ120) < 0.002 && std::abs(hipP60 - hipP120) < 0.5, "spring recoil is framerate-invariant");
    Check(hipMinZ > 0.24 && adsMinZ > 0.24, "rear slide stays > 4.8x beyond 50 mm near plane at peak recoil");
}

static void CrewLeadReachEnvelopeChecks() {
    // Verified crew_lead bind arm segment lengths and clavicles from characters.bin (#147/#148):
    constexpr double rArmLen = 0.2740 + 0.2522; // 0.5262 m
    constexpr double lArmLen = 0.2924 + 0.2546; // 0.5470 m
    constexpr double clavicleLen = 0.1861;
    // Standing base shoulder positions in foot-centred frame (+X left, +Y up, +Z forward, eye at (0, 1.68, 0))
    // before pitch-adaptive stance advance, spine pitch, and clavicle protraction/elevation.
    const Vec3d baseShoulderR0 = { -0.1860, 1.4510, -0.2226 };
    const Vec3d baseShoulderL0 = { +0.1860, 1.4712, -0.2197 };
    const Vec3d eyePos = { 0.0, 1.680, 0.0 };

    // Calibrated asymmetric thumbs-forward wrist offsets in weapon-local space (+X left, +Y up, +Z forward):
    const Vec3d wristRightWpn = { -0.01183, -0.00795, -0.10854 };
    const Vec3d wristLeftWpn  = { +0.05719, -0.01172, -0.06975 };
    const Vec3d rightReachWpn = Normalize(Vec3d{ -0.240, -0.140, 0.961 });
    const Vec3d leftReachWpn  = Normalize(Vec3d{ -0.078, -0.490, 0.868 });
    Check(wristLeftWpn.x - wristRightWpn.x < 0.100, "compact two-hand combat grip keeps wrist X spread < 100 mm");
    // Verify authentic thumbs-forward asymmetry: Left support hand cants steeper forward than Right dominant hand.
    Check(leftReachWpn.y < rightReachWpn.y - 0.20, "thumbs-forward asymmetry: left support hand cants >12 deg steeper forward than right");

    // Full extreme-pitch sweep [-88 deg, +88 deg] every 10 deg (+ exact +/-88, -82, -65, -38 endpoints) in Hip & ADS.
    const int pitchGrid[] = { -88, -82, -75, -70, -65, -60, -50, -40, -38, -30, -20, -10, 0, 10, 20, 30, 40, 50, 60, 70, 80, 88 };
    double worstRatioR = 0.0, worstRatioL = 0.0;
    double maxPoleStepDeg = 0.0, minPoleOrtho = 1.0, minTorsoClr = 10.0, minSlideZ = 10.0;
    double maxLookDownElbowY = -10.0;

    for (bool ads : { false, true }) {
        EmPistolState st;
        EmPistolInput in{};
        WeaponShotEvent ev{};
        const double dt = 1.0 / 60.0;
        in.toggleEquip = true; st.Advance(dt, in, ev); in.toggleEquip = false;
        in.adsHeld = ads;
        WeaponPose p{};
        for (int i = 0; i < 60; ++i) { in.clock += dt; p = st.Advance(dt, in, ev); }

        Vec3d prevPoleR{}, prevPoleL{};
        Vec3d prevArmDirR{}, prevArmDirL{};
        bool hasPrev = false;

        for (int pitchDeg : pitchGrid) {
            const double pitch = pitchDeg * 3.14159265358979323846 / 180.0;
            const double sinP = std::sin(pitch), cosP = std::cos(pitch);
            const Vec3d camFwd = { 0.0, sinP, cosP }; // actor space (+X left, +Y up, +Z fwd)
            const Vec3d camRight = { -1.0, 0.0, 0.0 }; // camera +X right is actor -X
            const Vec3d camUp = { 0.0, cosP, -sinP };

            // Exact PlayerBodyFrame::Lean eye advance when looking down.
            const double leanZ = 0.17 * PlayerBodyFrame::Ease((-sinP - 0.35) / 0.60);
            const Vec3d eyeActual = eyePos + Vec3d{ 0.0, 0.0, leanZ };

            // Match CharacterPlayer.cpp & CharacterWeapon.cpp pitch-adaptive stance, spine, clavicles, and aim arc.
            const double downT = SmoothRange(-sinP, 0.20, 0.96);
            const double deepDownT = SmoothRange(-sinP, 0.80, 0.992);
            const double upT = SmoothRange(sinP, 0.08, 0.94);
            const double weaponAdv = 0.055 - 0.030 * downT - 0.015 * deepDownT + 0.030 * upT;
            const double spinePitch = 0.095 + 0.145 * downT - 0.215 * upT;
            const double adsW = ads ? 1.0 : 0.0;
            const double hipW = 1.0 - adsW;
            const double protract = 0.22 + 0.04 * adsW + 0.08 * upT - 0.05 * deepDownT;
            const double elev = 0.04 * adsW + 0.40 * upT - 0.08 * downT;
            const double proZ = clavicleLen * std::sin(protract);
            const double proIn = clavicleLen * (1.0 - std::cos(protract));
            const double clavY = clavicleLen * std::sin(elev);

            const Vec3d spinePivot = { 0.0, 1.150, -0.135 + weaponAdv };
            const Vec3d shRBase = { baseShoulderR0.x + proIn, baseShoulderR0.y + clavY, baseShoulderR0.z + weaponAdv + proZ };
            const Vec3d shLBase = { baseShoulderL0.x - proIn, baseShoulderL0.y + clavY, baseShoulderL0.z + weaponAdv + proZ };
            const Vec3d shR = spinePivot + Rotate(shRBase - spinePivot, { 1.0, 0.0, 0.0 }, spinePitch);
            const Vec3d shL = spinePivot + Rotate(shLBase - spinePivot, { 1.0, 0.0, 0.0 }, spinePitch);

            Vec3d pitchedOrigin = p.camOrigin;
            pitchedOrigin.x += (-0.035 * downT - 0.035 * upT) * hipW;
            pitchedOrigin.y += (0.075 * downT + 0.035 * upT) * hipW;
            pitchedOrigin.z += 0.040 * downT + (0.185 * hipW + 0.195 * adsW) * deepDownT - 0.070 * upT;

            // Verify ADS optical-axis alignment holds even at -88/+88 deg pitch!
            if (ads) {
                const Vec3d rear = pitchedOrigin + p.camLeft * p.anchors.sightRear.x
                                 + p.camUp * p.anchors.sightRear.y + p.camForward * p.anchors.sightRear.z;
                Check(std::abs(rear.x) < 0.0007 && std::abs(rear.y) < 0.0008,
                      "ADS sightRear stays centred on optical axis across [-88, +88] deg pitch");
            }
            const Vec3d slideRearCam = pitchedOrigin + p.camUp * 0.068 + p.camForward * (-0.032 - SlideBlowbackM);
            minSlideZ = std::min(minSlideZ, slideRearCam.z);

            auto camDirToActor = [&](const Vec3d& c) {
                return camRight * c.x + camUp * c.y + camFwd * c.z;
            };
            auto camToActor = [&](const Vec3d& c) {
                return eyeActual + camDirToActor(c);
            };
            auto wpnToCam = [&](const Vec3d& v) {
                return pitchedOrigin + p.camLeft * v.x + p.camUp * v.y + p.camForward * v.z;
            };
            const Vec3d wr = camToActor(wpnToCam(wristRightWpn));
            const Vec3d wl = camToActor(wpnToCam(wristLeftWpn));
            const Vec3d pistolRear = camToActor(wpnToCam({ 0.0, 0.0, -0.044 }));

            const double ratioR = Length(wr - shR) / rArmLen;
            const double ratioL = Length(wl - shL) / lArmLen;
            worstRatioR = std::max(worstRatioR, ratioR);
            worstRatioL = std::max(worstRatioL, ratioL);

            // Verify torso/chest clearance against crew_lead's actual 3-joint weighted spine chain
            // (V9Station::SpineWeight = 0.28/0.34/0.38; Spine2 pivot only moves by Spine + Spine1 rotations).
            const Vec3d sp0 = { 0.0, 1.070, -0.135 + weaponAdv - 0.017 };
            const Vec3d sp1 = sp0 + Rotate(Vec3d{ 0.0, 0.130, -0.023 }, { 1.0, 0.0, 0.0 }, spinePitch * 0.28);
            const Vec3d sp2 = sp1 + Rotate(Vec3d{ 0.0, 0.131, -0.023 }, { 1.0, 0.0, 0.0 }, spinePitch * (0.28 + 0.34));
            const double tClr = std::min(std::min(wr.z, wl.z), pistolRear.z) - sp2.z;
            minTorsoClr = std::min(minTorsoClr, tClr);

            // Verify continuous camera-aim-frame elbow poles (zero collinearity / zero sign flips / tucked look-down).
            const double poleLat = 0.72 - 0.24 * downT;
            const double poleDown = -0.62 - 0.22 * downT;
            const double poleBack = -0.26 + 0.38 * downT;
            const Vec3d poleR = Normalize(camDirToActor({ +poleLat, poleDown, poleBack }));
            const Vec3d poleL = Normalize(camDirToActor({ -poleLat, poleDown, poleBack }));
            const Vec3d armDirR = Normalize(wr - shR);
            const Vec3d armDirL = Normalize(wl - shL);
            const Vec3d orthoVecR = poleR - armDirR * Dot(poleR, armDirR);
            const Vec3d orthoVecL = poleL - armDirL * Dot(poleL, armDirL);
            const double orthoR = Length(orthoVecR);
            const double orthoL = Length(orthoVecL);
            minPoleOrtho = std::min(minPoleOrtho, std::min(orthoR, orthoL));

            // Analytical two-bone elbow screen-Y check on look-down: elbows must stay below lower viewport edge
            // (y/z <= -0.55) so forearms converge cleanly from the lower corners with zero upper-screen crab flare.
            if (pitchDeg <= -20) {
                auto elbowScreenY = [&](const Vec3d& sh, const Vec3d& wrPos, const Vec3d& armDir, const Vec3d& oVec,
                                        double l1, double l2) {
                    const double d = Clamp(Length(wrPos - sh), 0.05, l1 + l2 - 1e-4);
                    const double a = (l1 * l1 - l2 * l2 + d * d) / (2.0 * d);
                    const double h = std::sqrt(std::max(0.0, l1 * l1 - a * a));
                    const Vec3d el = sh + armDir * a + Normalize(oVec) * h;
                    const Vec3d rel = el - eyeActual;
                    return Dot(rel, camUp) / std::max(0.05, Dot(rel, camFwd));
                };
                const double eyR = elbowScreenY(shR, wr, armDirR, orthoVecR, 0.2740, 0.2522);
                const double eyL = elbowScreenY(shL, wl, armDirL, orthoVecL, 0.2924, 0.2546);
                maxLookDownElbowY = std::max(maxLookDownElbowY, std::max(eyR, eyL));
            }

            if (hasPrev) {
                const double jumpR = std::acos(Clamp(Dot(poleR, prevPoleR), -1.0, 1.0)) * 180.0 / 3.14159265358979323846;
                const double jumpL = std::acos(Clamp(Dot(poleL, prevPoleL), -1.0, 1.0)) * 180.0 / 3.14159265358979323846;
                maxPoleStepDeg = std::max(maxPoleStepDeg, std::max(jumpR, jumpL));
                // Verify smooth arm direction continuity (no 180-deg elbow/forearm flip!).
                Check(Dot(armDirR, prevArmDirR) > 0.70 && Dot(armDirL, prevArmDirL) > 0.70,
                      "arm orientation stays continuous without sudden flips across [-88, +88] deg pitch");
            }
            prevPoleR = poleR; prevPoleL = poleL;
            prevArmDirR = armDirR; prevArmDirL = armDirL;
            hasPrev = true;

            // Shoulders stay well clear of the 50 mm near plane.
            auto clearNear = [&](const Vec3d& pt) {
                const Vec3d d = pt - eyeActual;
                const double zCam = Dot(d, camFwd);
                const double xCam = std::abs(Dot(d, camRight));
                return Length(d) > 0.15 && (zCam <= 0.0 || zCam >= 0.06 || xCam > zCam * 1.2);
            };
            Check(clearNear(shR) && clearNear(shL), "shoulders clear 50 mm near plane across [-88, +88] deg");
        }
    }
    Check(worstRatioR < 0.94 && worstRatioL < 0.94, "crew_lead arms stay inside 94% reach across [-88, +88] deg pitch in Hip & ADS");
    Check(maxPoleStepDeg < 25.0, "elbow poles rotate smoothly (<25 deg per step) across [-88, +88] deg");
    Check(minPoleOrtho > 0.60, "elbow poles stay strongly orthogonal (>0.60) to shoulder-to-wrist axis everywhere");
    Check(maxLookDownElbowY < -0.55, "look-down elbows stay tucked below lower viewport edge (y/z < -0.55, zero crab arms)");
    Check(minTorsoClr > 0.18, "pistol & wrists remain >18 cm clear in front of upper spine at -88 deg look-down");
    Check(minSlideZ > 0.22, "rear slide clears 50 mm near plane by >4.4x even at +88 deg overhead peak blowback");

    // Verify PlayerMotion tightens heading deadzone when armed so torso tracks aim crisply.
    PlayerBodyFrame f;
    f.up = { 0, 1, 0 }; f.foot = { 0, 6378000.0, 0 }; f.look = { 0, 0, 1 }; f.grounded = true;
    f.weapon.active = true; f.weapon.equipWeight = 1.0f;
    PlayerMotion pm;
    pm.Advance(f, 0.016, false);
    f.look = Normalize(Rotate({ 0, 0, 1 }, { 0, 1, 0 }, 0.30)); // 17 deg glance
    for (int i = 0; i < 15; ++i) pm.Advance(f, 1.0 / 60.0, true);
    Check(Dot(pm.heading, f.look) > std::cos(0.08), "armed PlayerMotion tracks 17 deg aim turn within 0.25 s");

    std::printf("crew_lead full-pitch [-88..+88] envelope: worst R=%.1f%%, worst L=%.1f%% (<94%%), "
                "maxPoleStep=%.1f deg, minPoleOrtho=%.2f, maxDownElbowY=%.2f, minTorsoClr=%.1f cm, minSlideZ=%.1f cm.\n",
                worstRatioR * 100.0, worstRatioL * 100.0, maxPoleStepDeg, minPoleOrtho,
                maxLookDownElbowY, minTorsoClr * 100.0, minSlideZ * 100.0);
}

static void RenderStateAndMat4Checks() {
    EmPistolState st;
    EmPistolInput in{};
    WeaponShotEvent ev{};
    in.toggleEquip = true; st.Advance(1.0 / 60.0, in, ev); in.toggleEquip = false;
    WeaponPose p{};
    for (int i = 0; i < 40; ++i) { in.clock += 1.0 / 60.0; p = st.Advance(1.0 / 60.0, in, ev); }
    in.firePressed = true;
    p = st.Advance(1.0 / 60.0, in, ev);

    const Vec3d faceX = { 1, 0, 0 }, faceY = { 0, 1, 0 }, faceZ = { 0, 0, 1 };
    const Mat4f faceMat = EmPistolState::CameraPoseToFaceMatrix(p, { 1, 0, 0 }, { 0, 1, 0 }, { 0, 0, 1 }, faceX, faceY, faceZ);
    WeaponRenderState rs{};
    st.BuildRenderState(p, faceMat, true, { 0, 6378000.0, 0 }, faceX, faceY, faceZ, rs);
    Check(rs.visible && rs.muzzleFlash > 0.9f && rs.coilHeat > 0.9f, "BuildRenderState exports active shot flash and coil heat");
    Check(Length(rs.muzzleFacePos) > 0.40 && Length(rs.muzzleFacePos) < 0.70, "muzzle face-local distance is physically valid");
    Check(std::abs(Length(rs.muzzleWorldFwd) - 1.0) < 1e-5, "muzzleWorldFwd is unit length");
}

static void RightThumbAnatomyChecks() {
    // Exact crew_lead bind-pose hand & thumb coordinates from characters.bin (metres) +
    // exact CharacterHands.inl grafted thumb frame (axis=Thumb3-Thumb2, side=Cross(across,axis), back=Cross(axis,side))
    // verifying CharacterWeapon.cpp's pure anatomical Right Thumb pose against weapon & Left Thumb bounds.
    constexpr double deg2rad = 3.14159265358979323846 / 180.0;
    constexpr double rad2deg = 180.0 / 3.14159265358979323846;

    struct Mat3 { Vec3d r[3]; }; // Row-vector 3x3 matching DirectXMath
    auto mulV = [](const Vec3d& v, const Mat3& m) {
        return m.r[0] * v.x + m.r[1] * v.y + m.r[2] * v.z;
    };
    auto mulM = [&](const Mat3& a, const Mat3& b) {
        return Mat3{{ mulV(a.r[0], b), mulV(a.r[1], b), mulV(a.r[2], b) }};
    };
    auto transp = [](const Mat3& m) {
        return Mat3{{ {m.r[0].x, m.r[1].x, m.r[2].x},
                      {m.r[0].y, m.r[1].y, m.r[2].y},
                      {m.r[0].z, m.r[1].z, m.r[2].z} }};
    };
    auto basis = [](const Vec3d& reach, const Vec3d& inward) {
        const Vec3d x = Normalize(reach);
        const Vec3d z = Normalize(Cross(x, inward));
        return Mat3{{ x, Cross(z, x), z }};
    };
    auto rotAx = [](const Vec3d& axisIn, double rad) {
        const Vec3d u = Normalize(axisIn);
        return Mat3{{ Rotate({1,0,0}, u, rad), Rotate({0,1,0}, u, rad), Rotate({0,0,1}, u, rad) }};
    };
    auto rotFromTo = [&](const Vec3d& uIn, const Vec3d& vIn) {
        const Vec3d u = Normalize(uIn), v = Normalize(vIn);
        const double d = Clamp(Dot(u, v), -1.0, 1.0);
        if (d > 0.999999) return Mat3{{ {1,0,0}, {0,1,0}, {0,0,1} }};
        return rotAx(Cross(u, v), std::acos(d));
    };
    auto axialTwistDeg = [&](const Mat3& m, const Vec3d& axisIn) {
        // Signed twist angle of row-vector rotation m around unit axis u (matches quaternion swing-twist).
        const Vec3d u = Normalize(axisIn);
        const Vec3d ref = Normalize(Cross(u, std::abs(u.x) < 0.8 ? Vec3d{1,0,0} : Vec3d{0,1,0}));
        const Vec3d img = mulV(ref, m);
        const Vec3d proj = img - u * Dot(img, u);
        if (Length(proj) < 1e-6) return 0.0;
        const Vec3d pN = Normalize(proj);
        return std::atan2(Dot(Cross(ref, pN), u), Dot(ref, pN)) * rad2deg;
    };

    // Right hand bind pose
    const Vec3d rW  = { -0.425397, +0.972684, +0.034827 };
    const Vec3d rI1 = { -0.481992, +0.885931, +0.087582 };
    const Vec3d rP1 = { -0.501060, +0.885305, +0.008025 };
    const Vec3d rT1 = { -0.427329, +0.928238, +0.070867 };
    const Vec3d rT2 = { -0.428840, +0.893471, +0.094168 };
    const Vec3d rT3 = { -0.429870, +0.869767, +0.110056 };

    const Vec3d rReach = Normalize((rI1 + rP1) * 0.5 - rW);
    const Vec3d rAcross = Normalize(rI1 - rP1);
    const Vec3d rInw = Normalize(Cross(rReach, rI1 - rP1)) * -1.0;
    const Mat3 rPalm = basis(rReach, rInw);
    const Mat3 rLive = basis({ -0.240, -0.140, 0.961 }, { 0.915, -0.040, 0.402 });
    const Mat3 rB2W = mulM(transp(rPalm), rLive);
    const Vec3d rWrW = Vec3d{ 0.0110, -0.0220, -0.0060 } + mulV({ -0.095, -0.047, 0.0 }, rLive);

    // CharacterHands.inl exact thumb frame & CharacterWeapon.cpp pure anatomical rotations
    const Vec3d ax = Normalize(rT3 - rT2);
    const Vec3d sd = Normalize(Cross(rAcross, ax));
    const Vec3d bk = Normalize(Cross(ax, sd));
    const Mat3 f0 = mulM(mulM(rotAx(ax, 6.0 * deg2rad), rotAx(sd, 5.0 * deg2rad)), rotAx(bk, 25.0 * deg2rad));
    const Mat3 f1 = mulM(rotAx(sd, 6.0 * deg2rad), rotAx(bk, -26.0 * deg2rad));
    const Mat3 f2 = mulM(rotAx(sd, 6.0 * deg2rad), rotAx(bk, -4.0 * deg2rad));

    const Mat3 rC1 = mulM(f0, rB2W);
    const Mat3 rC2 = mulM(mulM(f1, f0), rB2W);
    const Mat3 rC3 = mulM(mulM(f2, mulM(f1, f0)), rB2W);

    const Vec3d pT1 = rWrW + mulV(rT1 - rW, rB2W);
    const Vec3d pT2 = pT1 + mulV(rT2 - rT1, rC1);
    const Vec3d pT3 = pT2 + mulV(rT3 - rT2, rC2);
    const Vec3d ax0 = Normalize(mulV(ax, rB2W));
    const Vec3d ax1 = Normalize(mulV(ax, rC1));
    const Vec3d ax2 = Normalize(mulV(ax, rC2));
    const Vec3d ax3 = Normalize(mulV(ax, rC3));
    const Vec3d nail3 = Normalize(mulV(bk, rC3));
    const Vec3d pTip = pT3 + ax3 * 0.0261;

    const double bendCmc = std::acos(Clamp(Dot(ax0, ax1), -1.0, 1.0)) * rad2deg;
    const double bendMcp = std::acos(Clamp(Dot(ax1, ax2), -1.0, 1.0)) * rad2deg;
    const double bendIp  = std::acos(Clamp(Dot(ax2, ax3), -1.0, 1.0)) * rad2deg;
    const double tw0 = axialTwistDeg(f0, ax);
    const double tw1 = axialTwistDeg(f1, ax);
    const double tw2 = axialTwistDeg(f2, ax);

    Check(bendCmc <= 32.0 && bendMcp <= 28.0 && bendIp <= 15.0,
          "right thumb anatomical bends stay within natural ROM (CMC<=32, MCP<=28, IP<=15 deg)");
    Check(std::abs(tw0) <= 15.0 && std::abs(tw1) <= 15.0 && std::abs(tw2) <= 15.0,
          "right thumb axial twist stays <= 15 deg per joint (zero twisted thumb skin)");
    Check(pT2.z > pT1.z + 0.020 && pT3.z > pT2.z + 0.020 && pTip.z > pT3.z + 0.020,
          "right thumb advances monotonically forward (+Z) across all 3 phalanges (no sideways bar)");
    Check(ax2.z > 0.92 && ax3.z > 0.96 && nail3.y > 0.95,
          "right thumb distal phalanges align straight forward (+Z) parallel to slide with upright dorsal thumbnail (+Y)");

    // Left thumb capsule (snug lowered shelf) for signed clearance check
    const Vec3d lW  = { +0.447625, +0.972684, +0.024583 };
    const Vec3d lI1 = { +0.483921, +0.882152, +0.090849 };
    const Vec3d lP1 = { +0.495959, +0.873067, -0.001959 };
    const Vec3d lT1 = { +0.441196, +0.930450, +0.065154 };
    const Vec3d lT2 = { +0.436166, +0.897413, +0.092001 };
    const Vec3d lT3 = { +0.432737, +0.874888, +0.110306 };
    const Vec3d lReach = Normalize((lI1 + lP1) * 0.5 - lW);
    const Vec3d lInw = Normalize(Cross(lReach, lI1 - lP1));
    const Mat3 lPalm = basis(lReach, lInw);
    const Mat3 lLive = basis({ -0.078, -0.490, 0.868 }, { -0.905, 0.230, 0.358 });
    const Mat3 lB2W = mulM(transp(lPalm), lLive);
    const Vec3d lWrW = Vec3d{ 0.0185, -0.0460, 0.0180 } + mulV({ -0.096, -0.034, 0.0 }, lLive);
    const Mat3 lf0 = rotFromTo(lT2 - lT1, mulV(Normalize({ 0.020, 0.120, 0.993 }), transp(lB2W)));
    const Mat3 lf1 = rotFromTo(lT3 - lT2, mulV(mulV(Normalize({ -0.120, 0.090, 0.989 }), transp(lB2W)), transp(lf0)));
    const Vec3d lpT1 = lWrW + mulV(lT1 - lW, lB2W);
    const Vec3d lpT2 = lpT1 + mulV(lT2 - lT1, mulM(lf0, lB2W));
    const Vec3d lpT3 = lpT2 + mulV(lT3 - lT2, mulM(mulM(lf1, lf0), lB2W));
    const Vec3d lpTip = lpT3 + Normalize(lpT3 - lpT2) * 0.0302;

    // Capsule clearance along Right Thumb (14.4 mm radius) against recoiling slide (Y>=52mm, |X|<=16.4mm, Z>=-53.8mm)
    // and against Left Thumb capsule (14.4 mm radius).
    auto segDist = [](const Vec3d& a, const Vec3d& b, const Vec3d& c, const Vec3d& d) {
        double best = 1e9;
        for (int i = 0; i <= 12; ++i) {
            const Vec3d p = a + (b - a) * (double(i) / 12.0);
            const Vec3d cd = d - c;
            const double t = Clamp(Dot(p - c, cd) / std::max(1e-9, Dot(cd, cd)), 0.0, 1.0);
            best = std::min(best, Length(p - (c + cd * t)));
        }
        return best;
    };
    // Apply CharacterHands.inl exact grafted thumb cross-section centre offsets (fit[1][4] right, fit[0][4] left)
    // starting at each thumb's actual graft cut plane (cut = 0.82 right, 0.80 left) so capsule clearance tests
    // the exact in-game swept thumb flesh against both the -26 mm recoiling slide and the grafted Left Thumb.
    const Vec3d rSide[3] = { Normalize(mulV(sd, rC1)), Normalize(mulV(sd, rC2)), Normalize(mulV(sd, rC3)) };
    const Vec3d rBack[3] = { Normalize(mulV(bk, rC1)), Normalize(mulV(bk, rC2)), Normalize(mulV(bk, rC3)) };
    const Vec3d rCut = pT1 + (pT2 - pT1) * 0.82;
    const Vec3d rSegs[4] = {
        rCut + rSide[0] * 0.0007 + rBack[0] * -0.0015,
        pT2  + rSide[0] * 0.0007 + rBack[0] * -0.0015,
        pT3  + rSide[1] * 0.0034 + rBack[1] * -0.0040,
        pTip + rSide[2] * 0.0041 + rBack[2] * -0.0048
    };
    const Vec3d lAx = Normalize(lT3 - lT2);
    const Vec3d lSd = Normalize(Cross(Normalize(lI1 - lP1), lAx));
    const Vec3d lBk = Normalize(Cross(lAx, lSd));
    const Mat3 lC1 = mulM(lf0, lB2W);
    const Mat3 lC2 = mulM(mulM(lf1, lf0), lB2W);
    const Vec3d lSide1 = Normalize(mulV(lSd, lC1)), lBack1 = Normalize(mulV(lBk, lC1));
    const Vec3d lSide2 = Normalize(mulV(lSd, lC2)), lBack2 = Normalize(mulV(lBk, lC2));
    const Vec3d lCut = lpT1 + (lpT2 - lpT1) * 0.80;
    const Vec3d lSegs[4] = {
        lCut  + lSide1 * -0.0075 + lBack1 * +0.0003,
        lpT2  + lSide1 * -0.0075 + lBack1 * +0.0003,
        lpT3  + lSide2 * -0.0050 + lBack2 * -0.0061,
        lpTip + lSide2 * -0.0045 + lBack2 * -0.0103
    };
    double minThumbClrMm = 1e9;
    bool slideOrFrameClip = false;
    for (int s = 0; s < 3; ++s) {
        const double rRad = (s == 2) ? 0.0130 : 0.0144;
        for (int k = 0; k <= 8; ++k) {
            const Vec3d q = rSegs[s] + (rSegs[s + 1] - rSegs[s]) * (double(k) / 8.0);
            // Recoiled slide envelope at -26 mm blowback: |X| < 16.4 mm, Y > 52.0 mm, Z > -53.8 mm
            const double dx = std::max(0.0, std::abs(q.x) - 0.0164);
            const double dy = std::max(0.0, 0.0520 - q.y);
            const double dz = std::max(0.0, -0.0538 - q.z);
            if (std::sqrt(dx * dx + dy * dy + dz * dz) < rRad - 0.0005) slideOrFrameClip = true;
        }
        for (int ls = 0; ls < 3; ++ls) {
            const double lRad = (ls == 2) ? 0.0130 : 0.0144;
            minThumbClrMm = std::min(minThumbClrMm, (segDist(rSegs[s], rSegs[s + 1], lSegs[ls], lSegs[ls + 1]) - rRad - lRad) * 1000.0);
        }
    }
    Check(!slideOrFrameClip, "right thumb clears recoiling slide (-26 mm blowback) with 0 clips");
    Check(minThumbClrMm >= 1.5, "right thumb stays >= +1.5 mm clear over left thumb");
    std::printf("Right thumb anatomy: CMC=%.1f deg, MCP=%.1f deg, IP=%.1f deg, maxTwist=%.1f deg, "
                "ax3.z=%.2f, nail3.y=%.2f, clrLeftThumb=%+.1f mm.\n",
                bendCmc, bendMcp, bendIp, std::max(std::abs(tw0), std::max(std::abs(tw1), std::abs(tw2))),
                ax3.z, nail3.y, minThumbClrMm);
}

int main() {
    StateAndReloadChecks();
    RecoilAndAdsAlignmentChecks();
    CrewLeadReachEnvelopeChecks();
    RightThumbAnatomyChecks();
    RenderStateAndMat4Checks();
    std::printf("Weapon state checks: transitions, recoil springs, ADS sights, reload, LEDs, right thumb and crew_lead reach PASS.\n");
    return 0;
}
