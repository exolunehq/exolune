// D3DAppShip.cpp - D3DApp's ship (Ship.h): its flight, the views around it, and its frame for the shaders.
#include <string>
#include <sstream>
#include <fstream>
#include "D3DApp.h"
#include "V9Cabin.h"
#include "V9Armrest.h"
#include "Ocean.h"
#include <algorithm>

namespace
{
    // The selected profile supplies both pilot eye offsets.
    // The head rests 4.5 degrees down: the horizon through the canopy, the displays below it.
    const double kHeadRest = -0.08;
}

FlightDynamics::Field D3DApp::ShipField() const {
    FlightDynamics::Field field = {};
    field.planetRadius = PlanetRadius;
    if (Length(mShipPos) - PlanetRadius < ATMOSPHERE_HEIGHT_KM * 1000)
        field.wind = ClimateWindAt(mShipPos);
    field.moonsPlaced = mMoonFrameValid;
    for (size_t i = 0; i < field.moons.size(); ++i)
        field.moons[i] = {mMoonCentres[i].x, mMoonCentres[i].y, mMoonCentres[i].z};
    if (mFlightSlideBody == 1) {
        field.supportNormal = mFlightSlideNormal;
        field.supportOrigin = mFlightSlideOrigin;
    }
    return field;
}

double D3DApp::TransportClearance() const {
    const int moon=MoonAt(mShipPos);
    if (moon>=0) {
        const Vec3d p=mShipPos-SurfaceCentre(mShipPos);
        return Length(p)-SurfaceRadius(mShipPos)-Airless::MoonSurface(moon).Height({p.x,p.y,p.z});
    }
    const double ground=mTransportGroundKnown ? mTransportGround : mGroundHeight;
    return SurfaceAltitude(mShipPos) - (mCine.empty() ? ground : mCineShipGround);
}

Vec3d D3DApp::TransportPad(unsigned i, Vec3d origin, Vec3d forward, Vec3d up) const {
    return TransportLanding::Foot(i,origin,forward,up);
}

D3DApp::LandingSite D3DApp::SiteFromPads(const Vec3d (&points)[3], bool dry, Vec3d vertical) const {
    return TransportLanding::Fit(points,dry,vertical);
}

D3DApp::LandingSite D3DApp::CurrentLandingSite() const {
    const int moon=MoonAt(mShipPos);
    if (moon<0) return mLandingSite;
    if (TransportClearance()>600) return {};
    const Vec3d centre=SurfaceCentre(mShipPos);
    const auto surface=Airless::MoonSurface(moon);
    Vec3d points[3];
    for (unsigned i=0;i<3;++i) {
        const Vec3d d=Normalize(TransportPad(i,mShipPos-centre,mShipForward,mShipUp));
        points[i]=centre+d*(surface.radius+surface.Height({d.x,d.y,d.z}));
    }
    return SiteFromPads(points,true,Normalize(mShipPos-centre));
}

bool D3DApp::Landable(const LandingSite& site) const {
    return TransportLanding::Supported(site,mShipPos,SurfaceUp(mShipPos));
}

D3DApp::LandingReport D3DApp::TransportLandingReport() const {
    const auto vertical=SurfaceUp(mShipPos);
    if (mTransport.GroundLocked())
        return {"parked",0.,std::acos(FlightDynamics::Clamp(Dot(vertical,mShipUp),-1.,1.))/TransportLanding::Degree,true};
    if (TransportClearance()>=600) return {};
    const bool stoppedByHull=mFlightSlideBody==1 && Length(mFlightSlideNormal)>.5 &&
        Length(mShipPos-mFlightSlideOrigin)<.1 && Length(mShipVelocity)<.14;
    return TransportLanding::Measure(CurrentLandingSite(),mShipPos,mShipForward,mShipUp,vertical,
        Length(mShipVelocity),mTransport.position[TransportEquipment::Gear],mPadStallTime>=1. || stoppedByHull);
}

bool D3DApp::TransportInView() const {
    return mShip.HasTransportRig() && mView!=View::Free && mView!=View::Walk;
}

double D3DApp::PadGap(const LandingSite& site, Vec3d origin, Vec3d forward, Vec3d up) const {
    return TransportLanding::Lowest(site,origin,forward,up);
}

void D3DApp::TransportNotice(const wchar_t* notice) {
    mTransportNotice=notice;
    mTransportNoticeUntil=mClock+5;
    ++mUiRevision;
}

void D3DApp::TransportLandingCommand() {
    using Phase=TransportEquipment::Phase;
    switch (mTransport.phase) {
    case Phase::Flight:
        if (TransportClearance()-TransportEquipment::PadDepth>TransportEquipment::MaxApproachHeight ||
            Length(mShipVelocity)*3.6>TransportEquipment::MaxApproachKmh) {
            TransportNotice(L"Pour atterrir, passez sous 5 km et 1 200 km/h sol.");
            return;
        }
        mTransport.SetPhase(Phase::Approach);
        mSearchTime=mPadStallTime=0;
        break;
    case Phase::Approach:
        mTransport.SetPhase(Phase::Flight);
        mSearchTime=mPadStallTime=0;
        break;
    case Phase::Parked:
        if (!MissionMayTakeOff()) return; // a mission's departure checklist comes first
        mTransport.SetPhase(Phase::Closing);
        if (TriggerDomeForTakeoff()) {
            mThrottle=mStickX=mStickY=0; mShipRate={};
            mFlightPilot.holding=false;
            mFlightPilot.heldNotch=0;
            ++mUiRevision;
            return;
        }
        break;
    case Phase::Closing: mTransport.SetPhase(Phase::Parked); break;
    case Phase::Takeoff: return;
    }
    mTransportNoticeUntil=0;
    mThrottle=mStickX=mStickY=0; mShipRate={};
    mFlightPilot.holding=mTransport.phase==Phase::Flight && Length(mShipVelocity)<3;
    mFlightPilot.heldNotch=0;
    if (mTransport.phase==Phase::Flight)
        TransportNotice(mFlightPilot.holding ? L"Stationnaire. Vous avez les commandes." : L"Approche interrompue. Vous avez les commandes.");
    ++mUiRevision;
}

void D3DApp::TransportToggle(TransportEquipment::Part part) {
    if (mTransport.Toggle(part)) { mTransportNoticeUntil=0; ++mUiRevision; return; }
    if (part==TransportEquipment::Hatch) TransportNotice(L"L\u2019escalier se commande une fois la navette pos\u00e9e.");
    else if (mTransport.phase!=TransportEquipment::Phase::Flight) TransportNotice(L"\u00c9quipement verrouill\u00e9 pendant la man\u0153uvre ou au sol.");
    else TransportNotice(L"Ailes prot\u00e9g\u00e9es en vol spatial ou pendant la rentr\u00e9e.");
}

void D3DApp::GroundTransport(const LandingSite& site) {
    if (!Landable(site) || mTransport.position[TransportEquipment::Gear]!=1) return;
    const double gap=TransportLanding::CentreGap(site,mShipPos);
    const double lowest=PadGap(site,mShipPos,mShipForward,mShipUp);
    if (!TransportLanding::Touching(lowest,gap,Dot(mShipUp,site.normal),Length(mShipVelocity))) return;
    mShipPos=mShipPos-site.normal*gap;
    mShipUp=site.normal;
    mShipForward=Normalize(mShipForward-mShipUp*Dot(mShipForward,mShipUp));
    ShipSound(ShipCue::Touchdown,float(std::min(.55+Length(mShipVelocity)*.35,1.2)));
    mTransport.SetPhase(TransportEquipment::Phase::Parked);
    mSearchTime=mPadStallTime=0;
    ComputerTouchdown();
    mTransportExhaust={}; mFlightLoads={}; mFlightPilot={};
    mShipRate=mShipVelocity=mShipContactImpulse=mHeadSway=mHeadSwayRate=mEyeSpin={};
    mPlume=mStickX=mStickY=mThrottle=mHeadTilt=mHeadTiltRate=mFlightCues.engine=0;
    for (auto& jet:mJets) jet=0;
    ++mUiRevision;
}

double D3DApp::TransportDepth(Vec3d forward, Vec3d up, Vec3d vertical) const {
    return mShip.TransportDepth({float(Dot(Cross(forward,up),vertical)),-float(Dot(forward,vertical)),
                                 float(Dot(up,vertical))},mTransport);
}

void D3DApp::AdvanceEntryFlow(double dt) {
    if (mFlightCues.heat > 0)
        mEntryFlowPhase += dt * (1.0 + 2.8 * FlightDynamics::Smooth(80, 1100, mFlightCues.equivalentAirspeed));
    else mEntryFlowPhase = 0.0;
}

void D3DApp::MeasureShipAir(Vec3d position, Vec3d velocity, double altitude, double dt) {
    const double density = FlightDynamics::DensityAtAltitude(altitude);
    mFlightCues.Measure(density, velocity, density > 0 ? ClimateWindAt(position) : Vec3d{});
    mFlightCues.AdvanceHeat(altitude, Dot(position, velocity) / std::max(1.0, PlanetRadius + altitude), dt);
    mFlightPilot.surfaces.Advance(mFlightCues, 0, dt);
    AdvanceEntryFlow(dt);
}

void D3DApp::MoveShipThrottle(double detents) {
    if (detents == 0) return;
    auto* rig = TransportInView() ? &mTransport : nullptr;
    const double density = FlightDynamics::DensityAtAltitude(Length(mShipPos) - PlanetRadius);
    mThrottle = FlightDynamics::MoveThrottle(mThrottle, detents, rig, density);
}

// The wheel selects cruise speed, then sustained thrust. Atmospheric transports latch full power and the stop.
// In vacuum a stick turn carries the inertial course. Atmospheric lift curves a banked ship's heading.
void D3DApp::UpdateShip(float dt) {
    const bool passenger=CabinFlight();
    const double eyeAhead = mShip.Profile().eyeAhead;
    const bool focused = !mComputerOpen && GetForegroundWindow() == mhMainWnd;
    // A remote pilot sends the same raw mouse counts, wheel detents and buttons as the window.
    const auto& input = mFlightTake.input;
    if (!passenger && mFlightTake.Connected()) {
        mRawDx = input[FlightTake::MouseX];
        mRawDy = input[FlightTake::MouseY];
        MoveShipThrottle(input[FlightTake::Wheel]);
        const bool looking = input[FlightTake::Look] != 0;
        if (mLooking && !looking) mHeadKept = true;
        mLooking = looking;
        if (input[FlightTake::CentreHead] != 0) mHeadKept = false;
    }
    auto held = [&](UINT vk) -> double {
        if (passenger) return 0.;
        if (vk=='E' && mView==View::Cockpit && V9PilotAvailable() &&
            (mTransport.GroundLocked() || CanLeavePilot())) return 0.;
        if (!mFlightTake.Connected()) return focused && (GetAsyncKeyState(vk) & 0x8000) ? 1.0 : 0.0;
        if (vk == 'X') return input[FlightTake::Brake] != 0;
        if (vk == VK_UP) return input[FlightTake::Burn] != 0;
        if (vk == VK_SHIFT) return input[FlightTake::Boost] != 0;
        // A remote pilot may hold a roll key partly, as an analogue stick would: -1 to 1.
        if (vk == mMoveKeys[5]) return std::min(std::max(input[FlightTake::Roll], 0.0), 1.0);
        if (vk == mMoveKeys[4]) return std::min(std::max(-input[FlightTake::Roll], 0.0), 1.0);
        return 0.0;
    };
    const double dx = passenger ? 0. : mRawDx, dy = passenger ? 0. : mRawDy;
    if (!passenger) mRawDx = mRawDy = 0.0;
    const bool transport=TransportInView() || passenger;
    const bool automatic = mComputerPilot.mode != FlightComputer::Mode::Manual;
    const bool mouseLooks = automatic || mLooking || mHeadFree || (transport && mTransport.phase!=TransportEquipment::Phase::Flight);
    if (!passenger && (mComputerStarted || automatic) && !mComputerOpen &&
        ((!mouseLooks && std::abs(dx) + std::abs(dy) > 2) || held(VK_UP) || held(VK_DOWN) || held('X') || held(VK_SHIFT) ||
         held(VK_SPACE) || held(VK_CONTROL) || std::any_of(std::begin(mMoveKeys), std::end(mMoveKeys),
             [&](UINT key) { return held(key) != 0; }))) CancelComputer("manual_control");
    using Phase=TransportEquipment::Phase;
    const bool flying=transport && !mTransport.GroundLocked();
    const double clearance=flying ? TransportClearance() : 0;
    const auto site=flying && clearance<600 ? CurrentLandingSite() : LandingSite{};
    if (flying && mTransport.phase!=Phase::Takeoff && clearance<7) GroundTransport(site);
    const bool stationLook = mView == View::Cockpit && V9PilotAvailable();
    if (stationLook && (mLooking || mHeadFree || dx != 0 || dy != 0 ||
                        (mFlightTake.Connected() && input[FlightTake::CentreHead] != 0)))
        mPilotGrip.glance=false;
    // At a parking stand the mouse always looks. R must still return to the
    // flight sightline. Any new head movement immediately retakes control.
    if (mouseLooks && stationLook && (dx != 0 || dy != 0)) mHeadKept = true;
    if (stationLook && mPilotGrip.glance) {
        mHeadPitch=mPilotGrip.Pitch(RestingHeadPitch());
    } else if (!mHeadKept && (!mouseLooks || (stationLook && !mHeadFree && !mLooking))) {
        const double back = 1.0 - std::exp(-dt / 0.15);
        const double rest = RestingHeadPitch();
        mHeadYaw -= mHeadYaw * back;
        mHeadPitch += (rest - mHeadPitch) * back;
        // End the automatic return at subpixel precision. Its exponential
        // tail otherwise invalidates placement on an already stationary ship.
        if (std::abs(mHeadYaw) < 1.e-6) mHeadYaw = 0;
        if (std::abs(mHeadPitch - rest) < 1.e-6) mHeadPitch = rest;
    }
    if (mouseLooks) {
        if (mView == View::Chase) { // all around the ship, from below to above
            mHeadYaw = std::remainder(mHeadYaw + dx * 0.003, 2.0 * XM_PI);
            mHeadPitch = std::min(std::max(mHeadPitch - dy * 0.003, -1.45), 1.45);
        } else if (stationLook) {
            mHeadYaw+=dx*.003;
            mHeadPitch-=dy*.003;
            V9Station::LimitLook(mHeadYaw,mHeadPitch);
        } else {
            mHeadYaw = std::min(std::max(mHeadYaw + dx * 0.003, -2.6), 2.6);
            mHeadPitch = std::min(std::max(mHeadPitch - dy * 0.003, -1.2), 1.3);
        }
    } else {
        mStickX = std::min(std::max(mStickX + dx * 0.004, -1.0), 1.0);
        mStickY = std::min(std::max(mStickY + dy * 0.004, -1.0), 1.0);
    }
    const double centre = std::exp(-dt / 0.15);
    mStickX *= centre;
    mStickY *= centre;

    if (transport && mTransport.GroundLocked()) {
        MeasureShipAir(mShipPos,{},Length(mShipPos)-PlanetRadius,dt);
        mTransport.Advance(dt,TransportClearance(),0,0,mFlightCues.density,mFlightCues.equivalentAirspeed,
            mFlightCues.dynamicPressurePa,mFlightCues.heat,0,false);
        if (mTransport.phase==Phase::Closing && mTransport.position[TransportEquipment::Hatch]==0) {
            if (!DomeBlockingTakeoff()) {
                mTransport.SetPhase(Phase::Takeoff);
                if (!MissionEnginesRunning()) ShipSound(ShipCue::Ignition); // a mission's checklist has already lit them
            }
        }
        UpdateShipCamera(dt);
        return;
    }

    // The rates follow the stick and the keys within a tenth of a second.
    const bool guided=transport && mTransport.Guided();
    const double roll = guided ? 0 : held(mMoveKeys[5]) - held(mMoveKeys[4]);
    const double strafe = !passenger && mFlightTake.Connected() ? mFlightTake.strafe : held(mMoveKeys[3]) - held(mMoveKeys[2]);
    const double lift = !passenger && mFlightTake.Connected() ? mFlightTake.lift :
        std::min(std::max(held(mMoveKeys[0]) + held(VK_SPACE) - held(mMoveKeys[1]) - held(VK_CONTROL), -1.0), 1.0);
    TransportEquipment::Helm helm={-mStickY,mStickX,roll};
    if (transport) helm=mTransport.Steer(helm,lift,strafe);
    const Vec3d wantedRate = { helm.pitch * 1.3, helm.yaw, helm.roll * 1.8 };
    const Vec3d eyeBefore = mShipForward * eyeAhead + mShipUp * mShip.Profile().eyeUp;
    const Vec3d rateBefore = mShipRate;
    mShipRate =mShipRate + (wantedRate - mShipRate) * (1.0 - std::exp(-dt / 0.1));
    // The pilot works on the unassisted frame. Apply the bank again about the updated nose.
    mShipUp = Rotate(mShipUp, mShipForward, mFlightPilot.bank);
    FlightFrame::Turn(mShipForward,mShipUp,mShipRate.y*dt,-mShipRate.x*dt,mShipRate.z*dt);
    mShipUp = Rotate(mShipUp, mShipForward, -mFlightPilot.bank);

    const bool levelHover = transport && mTransport.brakeToHover && Length(mShipVelocity) < 18 &&
        std::abs(mStickY) < .05 && std::abs(roll) < .05;
    const bool manualSettle=transport && !guided && !mComputerServo && mTransport.position[TransportEquipment::Gear]==1
        && (mTransport.precisionHover || lift<0) && clearance<TransportLanding::FinalHeight
        && Length(mShipVelocity)<TransportLanding::FinalSpeed && std::abs(roll)<.05 && std::abs(mStickY)<.05;
    if (guided || levelHover || manualSettle) {
        const Vec3d vertical=SurfaceUp(mShipPos);
        Vec3d targetUp=vertical;
        if ((mTransport.phase==Phase::Approach || manualSettle) &&
            clearance<TransportLanding::FinalHeight && Landable(site)) targetUp=site.normal;
        const Vec3d axis=Cross(mShipUp,targetUp);
        const double angle=std::atan2(Length(axis),Dot(mShipUp,targetUp));
        if (angle>1e-7) {
            const Vec3d turn=Length(axis)>1e-7 ? Normalize(axis) : mShipForward;
            const double step=std::min(angle,double(dt)*1.5);
            mShipUp=Rotate(mShipUp,turn,step); mShipForward=Rotate(mShipForward,turn,step);
        }
        mFlightPilot.bank=0;
        if (guided) mFlightPilot.holding=false;
    }

    FlightDynamics::Controls controls = {mShipForward, Normalize(Cross(mShipUp, mShipForward)), mShipUp,
                                         mThrottle, strafe, lift, held(VK_SHIFT) > 0, held('X') > 0 || (transport && held(VK_DOWN) > 0), held(VK_UP) > 0,
                                         mShipRate.y, mShipRate.z};
    if (mShip.HasTransportRig()) {
        controls.transport = &mTransport;
        controls.hasControlSurfaces = mShip.HasTransportControls();
        controls.terrainClearance = clearance;
        controls.descentRate = -Dot(mShipVelocity,SurfaceUp(mShipPos));
        controls.localUp=SurfaceUp(mShipPos);
        if (guided) {
            controls.throttle=controls.lift=controls.strafe=0;
            controls.brake=controls.boost=controls.fullThrust=false;
            controls.landingSite=Landable(site);
            if (mTransport.phase==Phase::Approach && mSearchTime==0) {
                if (mComputerLandingHandoff && !mComputerPilot.route.empty()) {
                    const Vec3d delta=ComputerTarget().point-mShipPos;
                    controls.landingDrift=FlightDynamics::Limited((delta-controls.localUp*Dot(delta,controls.localUp))*.5,12);
                } else if (!mComputerLandingHandoff) controls.landingDrift=MissionPadDrift(controls.localUp);
            }
            if (mTransport.phase==Phase::Approach) {
                // A ledge near a wing may block descent even though all
                // three pads see dry ground. Search once the sink has stalled.
                const bool low=clearance<12 && Length(mShipVelocity)<9;
                const bool stalled=low && controls.landingSite && Length(mShipVelocity)<.14 &&
                    mTransport.position[TransportEquipment::Gear]==1;
                mPadStallTime=stalled ? mPadStallTime+dt : 0.;
                const Vec3d relative=mShipPos-SurfaceCentre(mShipPos);
                const bool seek=low && (!controls.landingSite || mPadStallTime>1.5);
                if (seek && mSearchTime==0) mSearchOrigin=relative;
                if (seek || mSearchTime>0) mSearchTime+=dt;
                // Stay clear long enough to leave the obstructed footprint.
                // After finding a dry site, stop drifting back to the original waypoint.
                if (seek || (mSearchTime>0 && mSearchTime<3.)) {
                    controls.landingSite=false;
                    const double angle=std::sqrt(1+1.3*mSearchTime)-1, radius=2.8*angle;
                    const Vec3d target=mSearchOrigin+(mShipForward*std::cos(angle)+controls.right*std::sin(angle))*radius;
                    const Vec3d offset=target-relative;
                    controls.landingDrift=FlightDynamics::Limited(offset-controls.localUp*Dot(offset,controls.localUp),2);
                }
                if (mSearchTime>=TransportLanding::SearchLimit) {
                    mTransport.SetPhase(Phase::Flight);
                    mFlightPilot.holding=true; mFlightPilot.heldNotch=0;
                    TransportNotice(L"Aucun sol praticable proche. Stationnaire, pilotage manuel.");
                }
            }
        }
    }
    Vec3d newPos = mShipPos;
    if (mComputerServo && !guided) {
        controls.velocityCommand = true;
        controls.wantedVelocity = mComputerVelocity;
        controls.localUp = SurfaceUp(mShipPos);
        controls.brake = controls.fullThrust = controls.boost = false;
        mFlightPilot.holding = false;
        if (Length(mComputerVelocity) > 1)
            controls.forward = FlightDynamics::TurnCourse(controls.forward, Normalize(mComputerVelocity),
                controls.right, -std::expm1(-2.2 * dt), 1.5 * dt);
        Vec3d level = controls.localUp - controls.forward * Dot(controls.localUp, controls.forward);
        if (Length(level) > .05)
            controls.up = FlightDynamics::TurnCourse(controls.up, Normalize(level), controls.right,
                -std::expm1(-2.2 * dt), 1.5 * dt);
        FlightFrame::Orthonormalize(controls.forward, controls.up);
        controls.right = Normalize(Cross(controls.up, controls.forward));
    }
    // A cached slide from the gear-wide envelope must not survive the
    // switch to measured feet. The contact pass still sweeps every move.
    if (transport && mFlightSlideBody==1 && TransportLanding::Final(site,mShipPos,mShipUp,controls.localUp,
            Length(mShipVelocity),clearance,mTransport.position[TransportEquipment::Gear]))
        mFlightSlideNormal={};
    mFlightLoads = FlightDynamics::Advance(mSettings.Automated() && !SimulatedRoute() ? 0 : dt, newPos, mShipVelocity,
                                           mFlightCues, controls, mFlightPilot, ShipField());
    AdvanceEntryFlow(dt);
    const auto& loads = mFlightLoads;
    mShipForward = controls.forward;
    mShipUp = controls.up;
    const Vec3d right = controls.right;
    mPlume += (loads.mainJet - mPlume) * (1.0 - std::exp(-dt / .18));
    if (controls.transport) {
        mThrottle = controls.throttle;
        mTransport.Deflect({mShipRate.x/1.3,mShipRate.y,(mShipRate.z+loads.bankAssistRate)/1.8});
        mTransportExhaust.Advance(dt, loads.axialJet, loads.liftJet, loads.sideJet, false, loads.trimJet);
        if (mTransport.phase==Phase::Takeoff && Length(mShipVelocity)<.25 &&
            std::abs(controls.terrainClearance-TransportEquipment::PadDepth-TransportEquipment::HoverHeight)<.12) {
            mTransport.SetPhase(Phase::Flight);
            mFlightPilot.holding=true; mFlightPilot.heldNotch=0;
            TransportNotice(automatic ? L"Stationnaire \u00e9tabli. Pilotage automatique." : L"Stationnaire \u00e9tabli. Vous avez les commandes.");
        }
    }
    // The flight corridor sweeps the hull before this candidate pose is accepted. Keep only the sea floor here.
    const double keel=mShip.HasTransportRig() && TransportClearance()<10000
        ? TransportDepth(mShipForward,mShipUp,SurfaceUp(mShipPos)) : 2.5;
    const bool resting = mShip.HasTransportRig() && mTransportGroundKnown &&
        Length(mShipVelocity)<TransportLanding::FinalSpeed && TransportClearance()<TransportLanding::FinalHeight;
    const double groundFloor = resting ? mTransportGround : (mFlightContactPSO ? 0.0 : mGroundHeight);
    double minRadius = PlanetRadius + groundFloor + keel;
    if (resting && MoonAt(mShipPos)<0 && TransportLanding::Final(site,mShipPos,mShipUp,controls.localUp,
            Length(mShipVelocity),clearance,mTransport.position[TransportEquipment::Gear])) {
        // The leg tips have their own radial stop. The corridor separately
        // tests the swept belly. Preserve sea and wave clearance at all times.
        const auto axis=Normalize(newPos);
        const double gap=PadGap(site,newPos,mShipForward,mShipUp);
        minRadius=std::max(PlanetRadius+keel,Length(newPos)-gap/Dot(axis,site.normal));
    }
    if (mOcean && !mWaveReset && mGroundHeight <= 0.0)
        minRadius = std::max(minRadius, PlanetRadius + double(mOcean->SurfaceHeight()) + keel);
    const double newRadius = Length(newPos);
    if (newRadius < minRadius) {
        const Vec3d n = newRadius > 0 ? newPos * (1 / newRadius) : Normalize(mShipPos);
        newPos = n * minRadius;
        const double into = Dot(mShipVelocity, n);
        if (into < 0.0) {
            mShipContactImpulse = mShipContactImpulse - n * into;
            mShipVelocity = mShipVelocity - n * into;
        }
    }
    mShipPos = newPos;

    // The head spring feels the seat load and the displaced eye's rotation. Free fall carries the pilot with the ship.
    // Logarithmic compression keeps near-ground acceleration visible and bounds the response to a fast transfer.
    if (dt > 0.0f) {
        const Vec3d spin = (mShipForward * eyeAhead + mShipUp * mShip.Profile().eyeUp - eyeBefore) * (1.0 / dt);
        const Vec3d a = loads.seatAcceleration + (spin - mEyeSpin + mShipContactImpulse) * (1.0 / dt);
        mShipContactImpulse = {};
        mEyeSpin = spin;
        const Vec3d local = { Dot(a, right), Dot(a, mShipUp), Dot(a, mShipForward) };
        const double felt = Length(local);
        const double push = felt > 1e-6 ? std::tanh(std::log1p(felt / 2.0) / 3.0) / felt : 0.0;
        const Vec3d sway = { -local.x * push * 0.03, -local.y * push * 0.03, -local.z * push * 0.06 };
        const double w = 2.0 * XM_PI * 1.4, zeta = 0.6; // 1.4 Hz, slightly underdamped
        mHeadSwayRate = mHeadSwayRate + ((sway - mHeadSway) * (w * w) - mHeadSwayRate * (2.0 * zeta * w)) * dt;
        mHeadSway = mHeadSway + mHeadSwayRate * dt;
        const Vec3d turning = (mShipRate - rateBefore) * (1.0 / dt); // pitch up, yaw right, roll right (rad/s2)
        const double tilt = std::copysign(0.05 * std::tanh(std::log1p(std::abs(turning.z) / 2.0) / 3.0), turning.z);
        mHeadTiltRate += ((tilt - mHeadTilt) * (w * w) - mHeadTiltRate * (2.0 * zeta * w)) * dt;
        mHeadTilt += mHeadTiltRate * dt;

        // Translational jets follow manoeuvring and station keeping. Rotational jets follow angular acceleration.
        const double jets[5] = { loads.sideJet, loads.liftJet, turning.z / 6.0, turning.x / 6.0, turning.y / 6.0 };
        for (int k = 0; k < 5; ++k) mJets[k] = std::min(std::max(jets[k], -1.0), 1.0);
    }

    UpdateShipCamera(dt);
}

double D3DApp::RestingHeadPitch() const {
    return mView == View::Cockpit || mView == View::Bare ? (mShip.HasTransportRig() ? -.265 : kHeadRest) : 0.0;
}

bool D3DApp::V9PilotAvailable() const {
    if(!mShip.Ready()||!mShip.HasTransportRig()||!mCharacters.HasPilotBody())return false;
    const auto& stick=mShip.pivots[0].point;
    const auto& lever=mShip.pivots[1].point;
    return V9Station::Matches({stick.x,stick.y,stick.z},{lever.x,lever.y,lever.z},
                              mShip.Profile().eyeAhead,mShip.Profile().eyeUp);
}

// The lever pivots within its carrier. Apply the carrier motion last, in
// ship space, so the mesh and the target read by the hand stay together.
static void SetArmrestPose(DirectX::XMFLOAT4X4& lever,DirectX::XMFLOAT4X4& carrier,double open) {
    using namespace DirectX;
    if(open<=0.)return;
    const auto p=V9Armrest::Pivot;
    const auto a=V9Armrest::Axis;
    const auto hinge=XMMatrixTranslation(float(-p.x),float(-p.y),float(-p.z))*
        XMMatrixRotationAxis(XMVectorSet(float(a.x),float(a.y),float(a.z),0),float(V9Armrest::Angle(open)))*
        XMMatrixTranslation(float(p.x),float(p.y),float(p.z));
    XMStoreFloat4x4(&carrier,XMMatrixTranspose(hinge));
    XMStoreFloat4x4(&lever,XMMatrixTranspose(XMMatrixTranspose(XMLoadFloat4x4(&lever))*hinge));
}

PlayerBodyFrame D3DApp::PilotFrame() const {
    PlayerBodyFrame f;
    if(!V9PilotAvailable())return f;
    using namespace V9Station;
    // The control matrices have already been pivoted and smoothed by
    // UpdateShipFrame. Read the very same frame as the opaque draw.
    auto grasp=[&](int slot,Vec3d point,Vec3d reach,Vec3d inward){
        const auto matrix=DirectX::XMMatrixTranspose(DirectX::XMLoadFloat4x4(&mShip.Frame().pose[slot]));
        auto transform=[&](Vec3d v,float w){
            DirectX::XMFLOAT3 out;
            DirectX::XMStoreFloat3(&out,DirectX::XMVector4Transform(
                DirectX::XMVectorSet(float(v.x),float(v.y),float(v.z),w),matrix));
            return Vec3d{out.x,out.y,out.z};
        };
        return Contact(transform(point,1.f),transform(reach,0.f),transform(inward,0.f));
    };
    f.active=f.pilot.active=true;
    f.pilot.grasp=mPilotGrip.progress;
    f.pilot.posture=mPilotPose;
    f.up=mShipUp; f.look=mCamForward;
    f.seat=1; f.seatForward=mShipForward;
    f.seatBase=mShipPos+Cross(mShipForward,mShipUp)*Pelvis.x-mShipForward*Pelvis.y+mShipUp*Pelvis.z;
    f.foot=f.seatBase;
    f.pilot.hands[0]=grasp(1,LeverGrip,LeverReach,LeverInward);
    f.pilot.hands[1]=grasp(0,StickGrip,StickReach,StickInward);
    f.pilot.feet[0]=Contact(PedalLeft,PedalTangent,PedalNormal);
    f.pilot.feet[1]=Contact(PedalRight,PedalTangent,PedalNormal);
    return f;
}

void D3DApp::UpdateShipCamera(float dt) {
    if (CabinFlight()) return; // the deck animates the eye after the ship has moved
    const double eyeAhead=mShip.Profile().eyeAhead;
    Vec3d look = Rotate(mShipForward, mShipUp, mHeadYaw);
    const Vec3d headRight = Normalize(Cross(mShipUp, look));
    look = Rotate(look, headRight, -mHeadPitch);
    const Vec3d headUp = Rotate(mShipUp, headRight, -mHeadPitch);
    if (mView != View::Chase) {
        if(mView==View::Cockpit && V9PilotAvailable()){
            mPilotPose=V9Station::ResolvePosture(mHeadYaw,mHeadPitch,mHeadSway,mHeadTilt,mPilotGrip.Lift());
            mCamPos=V9Station::EyePosition(mPilotPose,mShipPos,mShipForward,mShipUp);
        }else{
            mCamPos = mShipPos + mShipForward * (eyeAhead + mHeadSway.z) + mShipUp * (mShip.Profile().eyeUp + mHeadSway.y)
                    + Normalize(Cross(mShipUp, mShipForward)) * mHeadSway.x;
        }
        mCamForward = look;
        mCamUp = Rotate(headUp, look, mHeadTilt); // towards the left: behind a roll to the right
    } else {
        const Vec3d wantedOffset = look * -15.0 + headUp * 6.5;
        mChaseOffset = mChaseOffset + (wantedOffset - mChaseOffset) * (1.0 - std::exp(-dt / 0.12));
        mCamPos = mShipPos + mChaseOffset;
        const double cameraFloor=PlanetRadius+(mFlightContactPSO?0.0:mGroundHeight)+1.0;
        if (Length(mCamPos) < cameraFloor) mCamPos=Normalize(mCamPos)*cameraFloor;
        if (mMission.phase != Mission::Phase::Departure || !mTransport.GroundLocked())
            mChaseAim += (2. - mChaseAim) * (1. - std::exp(-dt / .65));
        mCamForward = Normalize(mShipPos + mShipForward * mChaseAim - mCamPos);
        mCamUp = Normalize(headUp - mCamForward * Dot(headUp, mCamForward));
    }
}

// The ship takes the camera's position and attitude, including roll.
void D3DApp::PlaceShipAtCamera() {
    mShip.ResetSurfaceWeather();
    mPilotGrip={};
    mTransfer={};
    mCabin={};
    mFlightFovOffset = 0.0;
    mShipForward=mCamForward;mShipUp=mCamUp;
    FlightFrame::Orthonormalize(mShipForward,mShipUp);
    mShipPos = mCamPos - mShipForward * mShip.Profile().eyeAhead - mShipUp * mShip.Profile().eyeUp;
    mShipVelocity = mShipRate = mHeadSway = mHeadSwayRate = mEyeSpin = {};
    mShipContactImpulse = {};
    mFlightCues = {};
    mTransport = {};
    mTransportExhaust = {};
    mTransportGroundKnown = false;
    mLandingSite={}; mSearchTime=mPadStallTime=0; mTransportNoticeUntil=0; ++mUiRevision;
    mEntryFlowPhase = 0.0;
    mFlightPilot = {};
    mFlightLoads = {};
    mThrottleLever = 0.0f;
    mHeadTilt = mHeadTiltRate = mPlume = 0.0;
    for (double& jet : mJets) jet = 0.0;
    mStickX = mStickY = mHeadYaw = mThrottle = 0.0;
    mHeadPitch = RestingHeadPitch();
    mChaseOffset = mShipForward * -15.0 + mShipUp * 6.5;
    mPrevShipPos = mShipPos;
    mPrevShipForward = mShipForward;
    mPrevShipUp = mShipUp;
    mHistoryValid = false;
}

// The ship's views hold the mouse: hidden, kept in the window, read raw.
void D3DApp::HoldMouse(bool hold) {
    hold = hold && !mMouseFree && !mPauseOpen && !mComputerOpen;
    if (hold == mMouseHeld) return;
    mMouseHeld = hold;
    if (hold) {
        mMouseHoldTick = GetTickCount64();
        RECT r;
        GetClientRect(mhMainWnd, &r);
        MapWindowPoints(mhMainWnd, nullptr, reinterpret_cast<POINT*>(&r), 2);
        ClipCursor(&r);
        while (ShowCursor(FALSE) >= 0) {}
    } else {
        mWeaponAdsHeld = false;
        mWeaponFireHeld = false;
        mWeaponFireQueued = false;
        ClipCursor(nullptr);
        while (ShowCursor(TRUE) < 0) {}
    }
    mRawDx = mRawDy = 0.0;
}

void D3DApp::SetView(View view,bool continuous) {
    ParkRover();
    mTransfer={};
    const bool aboard=continuous && mCabin.attached;
    mCabin.attached=aboard && view==View::Walk;
    if (!aboard) {
        if (view == View::Free || view == View::Walk) CancelComputer("left_helm", true);
        ResetFlightContact();
    }
    mCameraBody = -1;
    if (view == View::Cockpit && !mShip.Profile().cockpit) view = View::Chase;
    mSeatAvailable=mSeated=false; mSeatBlend=mSeatYaw=0;
    mCabin.door=mCabin.pilot=false; mCabin.seat=-1;
    if (mView == View::Walk || view != View::Walk) HolsterWeapon(true);
    if (!continuous) {
        mEmBallistics.Reset();
        mEmVfx.Reset();
        mPendingWeaponImpacts.clear();
    }
    mLooking = false;
    if (mView == View::Walk) {
        mWalkProbePending=mWalkPatchValid=false; mWalkJump=false;
        mVisorWater = mVisorCondensation = 0;
        mVisorBreathPhase = 0;
        mVisorRainReset = true;
        if (!aboard) {
            mFlightPilot = {};
            mFlightLoads = {};
        }
    }
    if (view != View::Free && view != View::Walk && mView == View::Free) PlaceShipAtCamera(); // the ship comes to the free camera
    const bool boarding=mView==View::Walk && view==View::Cockpit;
    if(view==View::Free || view==View::Walk)mPilotGrip={};
    else if(boarding && V9PilotAvailable())mPilotGrip.Sit();
    else if(view!=View::Cockpit)mPilotGrip.glance=false;
    mView = view;
    mHeadYaw = 0.0;
    mHeadPitch = RestingHeadPitch();
    mHeadFree = mHeadKept = false;
    mChaseAim = 2.;
    if (view == View::Chase && mMission.phase == Mission::Phase::Departure && mTransport.CanWalk() &&
        mMission.Current() == Mission::Step::Passengers && mGameplay.Active(Gameplay::SequenceId::ShuttleBoarding)) {
        // Tab at an open ramp frames both the queue and the top step.
        // Keep the normal orbit controls and ease back to the nose at launch.
        mHeadYaw = -.95;
        mHeadPitch = .23;
        mChaseAim = -5.;
    }
    FlightFrame::Orthonormalize(mCamForward,mCamUp);
    if(!continuous)mHistoryValid = false;
    HoldMouse(view != View::Free && GetForegroundWindow() == mhMainWnd && !(GetAsyncKeyState(VK_MENU)&0x8000));
}

// The ship's frame for its shaders, in the face-local frame of the camera (faceX, faceY, faceZ), and its shadow on the
void D3DApp::LoadShuttleTraffic() {
    wchar_t path[MAX_PATH] = {};
    if (GetEnvironmentVariableW(L"MYPLANETENGINE_SHUTTLE_TRAFFIC", path, MAX_PATH) == 0) return;
    std::ifstream file(path);
    std::string line;
    while (std::getline(file, line)) {
        std::istringstream row(line);
        std::string word, start, after;
        row >> word;
        if (word == "flight") {
            TrafficFlight flight;
            row >> flight.bank >> start >> flight.ground >> after;
            flight.keyed = start == "key";
            if (!flight.keyed) flight.start = std::stod(start);
            flight.leaves = after == "leave";
            mTraffic.push_back(flight);
        } else if (word == "at" && !mTraffic.empty()) {
            TrafficPoint p = {};
            row >> p.t >> p.x >> p.y >> p.h >> p.heading >> p.pitch >> p.ahead >> p.lift;
            if (row) mTraffic.back().path.push_back(p);
        }
    }
    mTraffic.erase(std::remove_if(mTraffic.begin(), mTraffic.end(), [](const TrafficFlight& f) { return f.path.size() < 2; }), mTraffic.end());
}

// The second shuttle: the player's model again (Ship.h, the twin), on a written flight. Its pose is a function of the
// time since the flight began: a cubic through the rows, level where a row repeats. Nothing is simulated. It stands on its
// gear at height 0, lights its jets from the rows' thrust, and its main engines leave a trail in air (Trail.h).
void D3DApp::UpdateShuttleTwin(float dt, const Vec3d& faceX, const Vec3d& faceY, const Vec3d& faceZ) {
    mConstants->twinShadowInfo = {};
    mTwinDrawn = mTwinFlying = mTwinPlumes = mTrailDrawn = false;
    mTrafficClock += dt;
    if ((!mEncounter.active && mTraffic.empty()) || !mShip.Ready() || !mShip.HasTransportRig() || mView == View::Bare) return;
    auto toLocal = [&](const Vec3d& v) {
        return XMVectorSet((float)Dot(v, faceX), (float)Dot(v, faceY), (float)Dot(v, faceZ), 0.0f);
    };
    struct Sample { double x, y, h, heading, pitch, ahead, lift, speed, turning; };
    auto sample = [](const TrafficFlight& f, double time) {
        const auto& p = f.path;
        const size_t n = p.size();
        time = std::max(p.front().t, std::min(p.back().t, time));
        size_t i = 0;
        while (i + 2 < n && time >= p[i + 1].t) ++i;
        const double span = p[i + 1].t - p[i].t, u = span > 0 ? (time - p[i].t) / span : 0;
        const double u2 = u * u, u3 = u2 * u;
        double rate = 0;
        auto cubic = [&](double TrafficPoint::*m) {
            // A monotone tangent: level at a row that repeats or turns back, so a wait stays a wait.
            auto tangent = [&](size_t k) {
                if (k == 0 || k + 1 >= n) return 0.0;
                const double before = p[k].*m - p[k - 1].*m, after = p[k + 1].*m - p[k].*m;
                return before * after <= 0 ? 0.0 : (p[k + 1].*m - p[k - 1].*m) / (p[k + 1].t - p[k - 1].t);
            };
            const double a = p[i].*m, b = p[i + 1].*m, ma = tangent(i) * span, mb = tangent(i + 1) * span;
            rate = span > 0 ? ((6 * u2 - 6 * u) * a + (3 * u2 - 4 * u + 1) * ma + (6 * u - 6 * u2) * b + (3 * u2 - 2 * u) * mb) / span : 0;
            return (2 * u3 - 3 * u2 + 1) * a + (u3 - 2 * u2 + u) * ma + (3 * u2 - 2 * u3) * b + (u3 - u2) * mb;
        };
        Sample s = {};
        s.x = cubic(&TrafficPoint::x); const double vx = rate;
        s.y = cubic(&TrafficPoint::y); const double vy = rate;
        s.h = std::max(0.0, cubic(&TrafficPoint::h)); const double vh = rate;
        s.heading = cubic(&TrafficPoint::heading); s.turning = rate;
        s.pitch = cubic(&TrafficPoint::pitch);
        s.ahead = p[i].ahead + (p[i + 1].ahead - p[i].ahead) * u;
        s.lift = p[i].lift + (p[i + 1].lift - p[i].lift) * u;
        s.speed = std::sqrt(vx * vx + vy * vy + vh * vh);
        return s;
    };
    // One twin is drawn: the flight nearest the camera on its body.
    TransportEquipment gearDown;
    gearDown.position[TransportEquipment::Gear] = 1;
    const double rest = double(mShip.TransportDepth({0, 0, 1}, gearDown));
    using Pose = ShuttleEncounter::Pose;
    auto poseOf = [&](const TrafficFlight& f, const Sample& s, Pose& pose) {
        Vec3d origin, east, north, cityUp;
        if (!CityPoint(f.bank, s.x, s.y, f.ground + s.h + rest, origin, east, north, cityUp)) return false;
        const Vec3d up = f.bank < 0 ? SurfaceUp(origin) : cityUp;
        const double turn = s.heading * XM_PI / 180.0, pitch = s.pitch * XM_PI / 180.0;
        Vec3d level = east * cos(turn) + north * sin(turn);
        level = Normalize(level - up * Dot(level, up));
        const Vec3d side = Cross(level, up);
        // Banked into its turns once it flies: the lift tilts with the turn rate and the speed.
        const double bank = std::max(-0.6, std::min(0.6, std::atan(s.speed * s.turning * XM_PI / 180.0 / 9.81))) * std::min(1.0, s.speed / 40.0);
        pose.forward = level * cos(pitch) + up * sin(pitch);
        const Vec3d over = up * cos(pitch) - level * sin(pitch);
        pose.up = over * cos(bank) + side * sin(bank);
        pose.left = Cross(pose.forward, pose.up);
        pose.position = origin;
        return true;
    };
    const TrafficFlight* flight = nullptr;
    Sample now = {};
    Pose pose = {};
    double time = 0, nearest = 20000.0;
    for (TrafficFlight& f : mTraffic) {
        if (!f.keyed && f.begun < 0 && mTrafficClock >= f.start) f.begun = f.start;
        const double t = f.begun < 0 ? f.path.front().t : f.path.front().t + (mTrafficClock - f.begun);
        if (f.leaves && t > f.path.back().t + 70.0) continue; // gone, and its trail with it
        const Sample s = sample(f, t);
        Pose p;
        if (!poseOf(f, s, p)) continue;
        const double distance = Length(p.position - mCamPos);
        if (distance < nearest) { nearest = distance; flight = &f; now = s; pose = p; time = t; }
    }
    if (mEncounter.active) {
        // The escort shares the traffic hull, lighting, glass and exhaust.
        // It is above the atmosphere, so it leaves no condensation trail.
        flight = nullptr;
        pose = mEncounter.At(mShipPos);
        now = {};
        now.h = Length(pose.position) - PlanetRadius;
        now.speed = std::max(45., Length(mShipVelocity));
        now.ahead = .14 + .75 * ShuttleEncounter::Ease((mEncounter.age - ShuttleEncounter::Split) / 2.);
    } else if (!flight) return;
    const bool gone = flight && flight->leaves && time > flight->path.back().t;
    mTwinFlying = !flight || (flight->begun >= 0 && time < flight->path.back().t);
    mTwinPos = pose.position;

    // The trail: one parcel a second from the main engines, the youngest at the nozzles. Air only.
    if (flight && flight->bank < 0 && flight->begun >= 0) {
        ShuttleTrail::Constants& trail = mTrail.Frame();
        trail.viewProj = mConstants->viewProj;
        const Vec3d vertical = SurfaceUp(pose.position);
        XMStoreFloat4(&trail.sun, toLocal(mSunDir)); trail.sun.w = float(Dot(mSunDir, vertical));
        XMStoreFloat4(&trail.up, toLocal(vertical));
        UINT count = 0;
        Vec3d previous = {};
        const double first = flight->path.front().t, last = std::min(time, flight->path.back().t);
        auto add = [&](double born) {
            if (count >= ShuttleTrail::Points || born < first) return;
            const Sample s = sample(*flight, born);
            Pose p;
            if (s.ahead < 0.2 || !poseOf(*flight, s, p)) return;
            const double age = time - born, formed = std::min(1.0, age / 0.6);
            const double half = 5.0 + std::sqrt(36.0 * age); // a film's plume: it spreads faster than a jet's own turbulence would
            const double fade = std::max(0.0, std::min(1.0, (70.0 - age) / 20.0)) * std::exp(-age / 20.0); // gone in a minute
            // A ribbon needs its points apart: where the shuttle still hovers, parcels closer than their own width merge.
            const Vec3d nozzle = p.position - p.forward * 7.0;
            if (count && Length(nozzle - previous) < 0.7 * half) return;
            previous = nozzle;
            XMStoreFloat4(&trail.point[count], toLocal(nozzle - mCamPos));
            trail.point[count].w = float(half * (0.35 + 0.65 * formed));
            trail.state[count] = { float(5.0 * s.ahead * (5.0 / half) * fade * formed), float(born), 0, 0 };
            ++count;
        };
        if (!gone) add(last);
        for (double born = std::floor(last); born >= first && count < ShuttleTrail::Points; born -= 1.0) add(born);
        if (count) trail.state[count - 1].x = 0; // its oldest end thins out to nothing
        trail.up.w = float(count);
        mTrailDrawn = count >= 2;
    }
    if (gone) return;
    mTwinDrawn = true;
    mTwinPlumes = mTwinFlying && (now.ahead > 0.01 || now.lift > 0.01);

    TransportEquipment equipment;
    equipment.phase = mTwinFlying ? TransportEquipment::Phase::Flight : TransportEquipment::Phase::Parked;
    equipment.position[TransportEquipment::Gear] = std::max(0.0, std::min(1.0, (45.0 - now.h) / 20.0));
    equipment.position[TransportEquipment::Wings] = std::max(0.0, std::min(1.0, (now.speed - 25.0) / 17.0));
    Ship::Constants& twin = mShip.TwinFrame();
    twin = mShip.Frame();
    // Traffic has its own pilot. Do not copy a folded or deflected lever
    // onto a carrier that is down on the other ship.
    XMStoreFloat4x4(&twin.pose[0], XMMatrixIdentity());
    XMStoreFloat4x4(&twin.pose[V9Armrest::Lever-1], XMMatrixIdentity());
    const Vec3d back = pose.forward * -1.0;
    const XMMATRIX model(toLocal(pose.left), toLocal(back), toLocal(pose.up), XMVectorSetW(toLocal(pose.position - mCamPos), 1.0f));
    XMStoreFloat4x4(&twin.model, XMMatrixTranspose(model));
    auto inShip = [&](const Vec3d& v) { return XMFLOAT3((float)Dot(v, pose.left), (float)Dot(v, back), (float)Dot(v, pose.up)); };
    const Vec3d vertical = !flight || flight->bank < 0 ? SurfaceUp(pose.position) : pose.up;
    const XMFLOAT3 sunInShip = inShip(mSunDir), upInShip = inShip(vertical);
    mShip.SetTwinLights(sunInShip, upInShip);
    XMStoreFloat4x4(&mConstants->twinSunShadow, XMMatrixTranspose(XMMatrixInverse(nullptr, model)
                                                * XMMatrixTranspose(XMLoadFloat4x4(&twin.shadow[0]))));
    mConstants->twinShadowInfo = { 1, 0, 0, 0 };
    twin.sun = { sunInShip.x, sunInShip.y, sunInShip.z, 0.0f };
    twin.up = { upInShip.x, upInShip.y, upInShip.z, twin.up.w };
    twin.options.x = twin.options.y = 0;
    twin.air.x = float(now.speed);
    twin.velocity = { 0, 0, 0, float(now.speed) };
    twin.airflow = { 0, 1, 0, 0 };
    twin.gauges = twin.radio = {};
    twin.turn.x = twin.turn.y = 0;
    // The jets as the player's (UpdateShipFrame): the main exhausts vector between forward burn and hover.
    const double trim = now.lift * TransportExhaust::TrimShare, carried = std::max(0.0, now.lift - trim);
    twin.thrust = { float(std::sqrt(std::min(1.0, std::hypot(now.ahead, carried)))), 0, float(now.lift), 0 };
    twin.automation = { 0, 1, float(std::atan2(carried, std::max(0.0, now.ahead))), float(now.lift) };
    twin.supportExhaust = { 0, 0, -1, float(1.0 - equipment.position[TransportEquipment::Wings]) };
    twin.airframe = {};
    twin.equipment = { float(equipment.position[TransportEquipment::Wings]), float(equipment.position[TransportEquipment::Gear]), 0, 0 };
    mShip.SetTwinPose(equipment);
}

// ground in the frame's constants.
void D3DApp::UpdateShipFrame(float dt, const Vec3d& faceX, const Vec3d& faceY, const Vec3d& faceZ) {
    auto toLocal = [&](const Vec3d& v) {
        return XMVectorSet((float)Dot(v, faceX), (float)Dot(v, faceY), (float)Dot(v, faceZ), 0.0f);
    };
    // The planet frame is left-handed (east x north = down): Cross(up, forward) is the right, as for the camera.
    const Vec3d shipLeft = Cross(mShipForward, mShipUp), shipBack = mShipForward * -1.0;
    // Blender's x the pilot's left, y aft, z up.
    Ship::Constants& ship = mShip.Frame();
    const XMFLOAT4& strike = mWeatherVisuals.lightning;
    const float distance = std::max(1.0f, std::sqrt(strike.x*strike.x + strike.y*strike.y + strike.z*strike.z));
    ship.lightning = {strike.x/distance, strike.y/distance, strike.z/distance, strike.w};
    const XMMATRIX model(toLocal(shipLeft), toLocal(shipBack), toLocal(mShipUp), XMVectorSetW(toLocal(mShipPos - mCamPos), 1.0f));
    XMStoreFloat4x4(&ship.model, XMMatrixTranspose(model));
    auto inShip = [&](const Vec3d& v) { return XMFLOAT3((float)Dot(v, shipLeft), (float)Dot(v, shipBack), (float)Dot(v, mShipUp)); };
    const XMFLOAT3 sunInShip = inShip(mSunDir), upInShip = inShip(SurfaceUp(mShipPos));
    mShip.SetLights(sunInShip, upInShip);
    // The ground's points into that map, through the ship's frame: its shadow on the ground (PixelShader.hlsl).
    XMStoreFloat4x4(&mConstants->shipSunShadow, XMMatrixTranspose(XMMatrixInverse(nullptr, model)
                                                * XMMatrixTranspose(XMLoadFloat4x4(&ship.shadow[0]))));
    const bool recall=V9RecallActive();
    const float fade=mView==View::Walk && mShip.HasTransportRig()?
        V9Arrival::Fade(Length(mShipPos-mCamPos),mShip.EnvelopeRadius(),ViewFov()*XM_PI/180.,mClientHeight):0.f;
    ship.sun = { sunInShip.x, sunInShip.y, sunInShip.z, fade };
    ship.up = { upInShip.x, upInShip.y, upInShip.z, (float)((Length(mShipPos) - PlanetRadius) / 1000.0) };
    const double speed = Length(mShipVelocity);
    ship.air = { float(mFlightCues.equivalentAirspeed), dt, (float)std::fmod(mClock, 3600.0), mSettings.glassTest };
    // The inside of the pane remains visible while walking to the chair.
    // Changing who owns the controls must not switch the glass coating.
    bool inside=false;
    const bool cabin=mView==View::Cockpit || mTransfer.active || (OnShuttle(&inside) && inside);
    ship.options = { mHud ? 1.0f : 0.0f, cabin ? 1.0f : 0.0f, float(mShip.Profile().model), float(mFlightCues.density) };
    const double airspeed = Length(mFlightCues.airVelocity);
    const XMFLOAT3 flow = inShip(airspeed > 0.01 ? mFlightCues.airVelocity * (-1.0 / airspeed) : Vec3d{});
    ship.airflow = { flow.x, flow.y, flow.z, float(mFlightCues.heat) };
    ship.thrust = { (float)mPlume,(float)mJets[2], (float)mJets[1], (float)mJets[0] };
    ship.turn = { (float)mJets[3], (float)mJets[4], (float)std::fmod(mClock, 3600.0), (float)mEntryFlowPhase };
    // The dashboard's screens: the heading from the north, the place, the ground under the ship, the gas.
    const Vec3d vertical = SurfaceUp(mShipPos), pole = kNorth - vertical * Dot(kNorth, vertical);
    const Vec3d north = Length(pole) > 1e-6 ? Normalize(pole) : Vec3d{ 1.0, 0.0, 0.0 }, east = Cross(vertical, north);
    const double deg = 180.0 / XM_PI;
    ship.course = { (float)(std::atan2(Dot(mShipForward, east), Dot(mShipForward, north)) * deg),
                    (float)(std::asin(vertical.y) * deg), (float)(std::atan2(vertical.z, vertical.x) * deg), (float)((mCine.empty() ? mGroundHeight : mCineShipGround) / 1000.0) };
    const float lever = float(mThrottle / FlightDynamics::ThrottleNotches);
    ship.gauges = { lever, float(SurfaceAltitude(mShipPos)*.001), NearMoon(mShipPos)?1.0f:0.0f, float(mFlightCues.engine) };
    const float rx = mFlightTake.radioLevel >= 0 ? mFlightTake.radioLevel :
                     (RadioAvailable() ? mAudio.RadioLevel() : -1.0f);
    const float amplitude = std::max(rx, 0.0f);
    mRadioLamp += ((rx >= 0 ? 1.0f : 0.0f) - mRadioLamp) * -std::expm1(-dt / .12f);
    mRadioEnvelope += (amplitude - mRadioEnvelope) * -std::expm1(-dt / (amplitude > mRadioEnvelope ? .028f : .095f));
    ship.radio = {mRadioLamp, mRadioEnvelope, 0, 0};
    const auto& surfaces = mFlightPilot.surfaces;
    ship.airframe = {float(surfaces.wings), float(surfaces.airbrakes), float(mFlightLoads.retroJet),
                     mFlightPilot.holding ? 1.0f : 0.0f};
    const double support = Length(mFlightLoads.supportThrust);
    const XMFLOAT3 exhaust = support > 1e-6 ? inShip(mFlightLoads.supportThrust * (-1 / support)) : XMFLOAT3(0, 0, -1);
    ship.supportExhaust = {exhaust.x, exhaust.y, exhaust.z,
        mShip.Profile().surfaces.span > 0 ? float(FlightDynamics::Clamp(support / 14, 0, 1)) : 0.0f};
    // The stick and the throttle (ShipPose): the stick leans back 12 degrees as the nose pitches up, aside with the roll,
    // and twists 15 degrees with the yaw; the throttle swings 40 degrees over its notches, forwards with the gas.
    auto pivoted = [](const Ship::Pivot& p, const XMMATRIX& r) {
        const XMVECTOR c = XMLoadFloat3(&p.point);
        return XMMatrixTranspose(XMMatrixTranslationFromVector(-c) * r * XMMatrixTranslationFromVector(c));
    };
    for (auto& pose : ship.pose) XMStoreFloat4x4(&pose, XMMatrixIdentity());
    const Ship::Pivot* pivots = mShip.pivots;
    if (mShip.HasTransportRig()) {
        const float roll=float(FlightDynamics::Clamp(mShipRate.z/1.8,-1,1));
        XMStoreFloat4x4(&ship.pose[0],pivoted(pivots[0], XMMatrixRotationZ(-.19f*float(mStickX)) *
            XMMatrixRotationX(.30f*float(mStickY)) * XMMatrixRotationY(-.28f*roll-.15f*float(mStickX))));
        const float response = mCine.empty() ? -std::expm1(-dt/.085f) : 1.0f;
        mThrottleLever += (lever-mThrottleLever)*response;
        XMStoreFloat4x4(&ship.pose[1],pivoted(pivots[1],XMMatrixRotationX(.64f*(mThrottleLever-.5f))));
    } else if (mShip.Profile().model == ShipModel::Navette) {
        const float bank = float(FlightDynamics::Clamp((mShipRate.z + mFlightPilot.bank) / 1.8, -1, 1));
        XMStoreFloat4x4(&ship.pose[0], pivoted(pivots[0], XMMatrixRotationAxis(XMLoadFloat3(&pivots[0].axis), -.31f * bank)
            * XMMatrixTranslation(0, -.018f * float(mStickY), 0)));
        const float response = mCine.empty() ? -std::expm1(-dt / .085f) : 1.0f;
        mThrottleLever += (lever - mThrottleLever) * response;
        const auto stops = mShip.throttleStops;
        const auto& throttle = pivots[SHIP_PACK_POSES - 1];
        const float angle = stops.x + (stops.y - stops.x) * mThrottleLever;
        XMStoreFloat4x4(&ship.pose[SHIP_PACK_POSES - 1],
            pivoted(throttle, XMMatrixRotationAxis(XMLoadFloat3(&throttle.axis), angle)));
    } else if (mShip.Profile().pivotCount >= 2) {
        XMStoreFloat4x4(&ship.pose[0], pivoted(pivots[0], XMMatrixRotationAxis(XMLoadFloat3(&pivots[0].axis), -0.26f * (float)mStickX)
            * XMMatrixRotationX(0.21f * (float)mStickY) * XMMatrixRotationY(-0.21f * (float)(mShipRate.z / 1.8))));
        XMStoreFloat4x4(&ship.pose[1], pivoted(pivots[1], XMMatrixRotationAxis(XMLoadFloat3(&pivots[1].axis), 0.7f * (lever - 0.5f))));
    }
    // The elevons (design_chasseur.py), inner and outer on each wing: the pitch and the roll mixed, as the ship turns,
    // both ways, 20 degrees at most. Trailing edge up for the nose up, and on the side the ship rolls towards. Their
    // hinges run outwards: a positive turn lifts the left's trailing edge and lowers the right's.
    const double pitchUp = mShipRate.x / 1.3, rollRight = mShipRate.z / 1.8;
    const double elevon[2] = { std::min(std::max(pitchUp - rollRight, -1.0), 1.0), std::min(std::max(pitchUp + rollRight, -1.0), 1.0) };
    for (int side = 0; mShip.Profile().model == ShipModel::Chasseur && side < 2; ++side) { // the pilot's left, then right
        const float angle = (side == 0 ? 0.35f : -0.35f) * (float)elevon[side];
        for (int k : { 2 + side, 4 + side })
            XMStoreFloat4x4(&ship.pose[k], pivoted(pivots[k], XMMatrixRotationAxis(XMLoadFloat3(&pivots[k].axis), angle)));
    }
    XMStoreFloat4(&ship.velocity, toLocal(speed > 1e-3 ? mShipVelocity * (1.0 / speed) : mShipForward));
    ship.velocity.w = (float)speed;
    ship.equipment = ship.automation = {};
    WriteMissionGlass(ship, shipLeft, shipBack);
    if (mShip.HasTransportRig()) {
        if (!recall && (!mCine.empty() || (mView == View::Walk && !CabinFlight()) || (mView == View::Free && mTransport.GroundLocked())))
            mTransport.Advance(dt, TransportClearance(), -Dot(mShipVelocity,vertical), speed, mFlightCues.density,
                mFlightCues.equivalentAirspeed, mFlightCues.dynamicPressurePa, mFlightCues.heat, 0, false);
        const auto& p=mTransport.position;
        ship.equipment={float(p[0]),float(p[1]),float(p[2]),float(p[3])};
        ship.automation={float(mTransport.ManualMask()),1,float(mTransportExhaust.Deflection()),
                         float(mTransportExhaust.trim / TransportExhaust::TrimShare)};
        ship.thrust.x = float(mTransportExhaust.MainPower());
        ship.thrust.z = float(mTransportExhaust.lift);
        ship.thrust.w = float(mTransportExhaust.side);
        ship.supportExhaust.w = float(1-mTransport.airAuthority);
        ship.airframe.z = float(std::max(0.0, -mTransportExhaust.ahead));
        if(recall){
            // The station is empty. Do not reuse the last pilot's RCS keys
            // or re-entry heating when rendering a remotely flown approach.
            ship.turn.x=ship.turn.y=ship.thrust.y=0.f;
            ship.airflow.w=0.f;
            ship.options.w=NearMoon(mShipPos)?0.f:float(FlightDynamics::DensityAtAltitude(SurfaceAltitude(mShipPos)));
            ship.air.x=float(speed*std::sqrt(ship.options.w));
            ship.gauges.w=ship.thrust.x;
        }
        mShip.SetTransportPose(mTransport);
        static_assert(SHIP_POSE_COUNT>=V9Armrest::Slot);
        if(mTransfer.active && mShip.HasTransportPose(V9Armrest::Slot))
            SetArmrestPose(ship.pose[V9Armrest::Lever-1],ship.pose[V9Armrest::Slot-1],mTransfer.Current().open);
        // VSX slots 93 and 94 slide within the fixed bulkhead.
        static_assert(SHIP_POSE_COUNT>=94,"V9 door leaf slots");
        const float slide=float(V9Cabin::DoorTravel*mCabin.Open());
        XMStoreFloat4x4(&ship.pose[92],XMMatrixTranspose(XMMatrixTranslation(-slide,0,0)));
        XMStoreFloat4x4(&ship.pose[93],XMMatrixTranspose(XMMatrixTranslation( slide,0,0)));
    } else mShip.SetFlightSurfaces(ship.airframe.x, ship.airframe.y);
}
