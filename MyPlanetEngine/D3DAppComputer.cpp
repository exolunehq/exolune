#include "D3DApp.h"
#include "GpuHelpers.h"
#include "FlightComputerGuidance.h"
#include <ctime>
#include <iomanip>
#include <set>
#include <sstream>

namespace {
using Mode = FlightComputer::Mode;
using Phase = TransportEquipment::Phase;
const char* Modes[] = {"manual","hold","departure","route","landing","heading"};
const char* Phases[] = {"flight","approach","parked","closing","takeoff"};
constexpr const char* Views[] = {"free","cockpit","chase","bare","walk"};
constexpr double Degrees = 180.0 / Mission::Pi;
bool EndOf(std::istringstream& in) { in >> std::ws; return in.eof(); }
}

void D3DApp::ComputerLine(const std::wstring& who, const std::wstring& line) {
    if (mComputerLines.size() >= 60) mComputerLines.pop_front();
    mComputerLines.emplace_back(who, line.substr(0, 4000));
    if (who==L"Vol" && mComputerLink.Running())
        mComputerInbox.push_back("event\t"+FlightComputer::Utf8(line));
    mTransportPanelRefresh = -1;
}

void D3DApp::OpenComputer(bool open) {
    mComputerOpen = open;
    if (!mComputerInput.empty()) SecureZeroMemory(&mComputerInput[0], mComputerInput.size()*sizeof(wchar_t));
    mComputerInput.clear();
    if (mComputerRecording) { mComputerInbox.push_back("release\t"+std::to_string(mComputerEpoch)); mComputerRecording = false; }
    if (open && !mComputerLink.Running()) {
        mComputerInbox.clear();
        mComputerStarted = mComputerLink.Start(mhMainWnd, FindAbove(L"tools\\ordinateur\\bootstrap.py"));
        mComputerStatus = mComputerStarted ? L"Connexion au service de bord…" :
            L"Installez Python 3.10+ avec le lanceur Windows « py », puis rouvrez la console.";
    }
    mRawDx = mRawDy = 0;
    mLooking = false;
    HoldMouse(!open && mView != View::Free && GetForegroundWindow() == mhMainWnd);
    mTransportPanelRefresh = -1;
}

bool D3DApp::ComputerInput(UINT msg, WPARAM key, LPARAM flags) {
    if (mSettings.Automated() || !mCine.empty() || mFlightTake.Connected()) return false;
    if (msg == WM_KEYDOWN && key == VK_INSERT) {
        if (!(flags & (1u << 30))) {
            if (mTransportMenu) SetTransportMenu(false);
            OpenComputer(!mComputerOpen);
        }
        return true;
    }
    if (msg == WM_KEYDOWN && key == VK_DELETE) {
        if (!(flags & (1u << 30))) CancelComputer("manual_control", true);
        return true;
    }
    if (msg == WM_KEYDOWN && key == VK_END) {
        if (!(flags & (1u<<30))) {
            if (!mComputerLink.Running()) OpenComputer(true);
            else if (!mComputerRecording && mComputerInbox.size()<8) {
                mComputerRecording=true;
                mComputerInbox.push_back("record\t"+std::to_string(++mComputerEpoch));
            }
        }
        return true;
    }
    if (mComputerRecording && ((msg==WM_KEYUP && key==VK_END) || (msg==WM_ACTIVATE && LOWORD(key)==WA_INACTIVE))) {
        mComputerRecording=false;
        mComputerInbox.push_back("release\t"+std::to_string(mComputerEpoch));
        if (msg==WM_KEYUP) return true;
    }
    if (!mComputerOpen) {
        if (mComputerStarted && msg==WM_KEYDOWN && !(flags & (1u<<30)) &&
            (key==VK_UP || key==VK_DOWN || key=='X' || key==VK_SPACE || key==VK_CONTROL ||
             std::find(std::begin(mMoveKeys),std::end(mMoveKeys),key)!=std::end(mMoveKeys)))
            CancelComputer("manual_control");
        return false;
    }
    if (msg == WM_KEYDOWN) {
        if (key>=VK_F1 && key<=VK_F12) return false;
        if (!(flags & (1u << 30))) {
            if (key == VK_ESCAPE) OpenComputer(false);
            mTransportPanelRefresh = -1;
        }
        return true;
    }
    if (msg == WM_CHAR) {
        constexpr size_t limit = 1600;
        if (key == 11 && !(flags & (1u << 30))) { // Ctrl+K
            if (mComputerLink.Running() && mComputerInbox.size() < 8) {
                if (mComputerRecording) { mComputerRecording=false; mComputerInbox.push_back("discard"); }
                mComputerInbox.push_back("settings");
            }
        } else if (key == L'\r' && !mComputerInput.empty()) {
            if (mComputerLink.Running() && mComputerInbox.size() < 8) {
                ComputerLine(L"Pilote", mComputerInput);
                mComputerRecording=false;
                mComputerInbox.push_back("turn\t" + std::to_string(++mComputerEpoch) + "\t" + FlightComputer::Utf8(mComputerInput));
            } else {
                mComputerStatus = L"Service indisponible ou occupé. Réessayez après la connexion.";
                mTransportPanelRefresh = -1;
                return true;
            }
            mComputerInput.clear();
        } else if (key == 22 && OpenClipboard(mhMainWnd)) { // Ctrl+V
            if (HANDLE data = GetClipboardData(CF_UNICODETEXT)) {
                if (const auto* p = static_cast<const wchar_t*>(GlobalLock(data))) {
                    for (size_t i = 0; p[i] && mComputerInput.size() < limit; ++i)
                        if (p[i] >= 32) mComputerInput.push_back(p[i]);
                    GlobalUnlock(data);
                }
            }
            CloseClipboard();
        } else if (key == L'\b' && !mComputerInput.empty()) mComputerInput.pop_back();
        else if (key >= 32 && key != 127 && mComputerInput.size() < limit) mComputerInput.push_back(wchar_t(key));
        mTransportPanelRefresh = -1;
        return true;
    }
    return msg == WM_KEYUP || (msg >= WM_MOUSEFIRST && msg <= WM_MOUSELAST);
}

FlightComputer::Waypoint D3DApp::ComputerSite() const {
    const Vec3d radial = Normalize(mShipPos - SurfaceCentre(mShipPos));
    return {MoonAt(mShipPos), std::asin(FlightDynamics::Clamp(radial.y,-1,1)) * Degrees,
            std::atan2(radial.z, radial.x) * Degrees, SurfaceAltitude(mShipPos) - TransportClearance()};
}

std::string D3DApp::ComputerInstruments() const {
    if (Length(mShipPos) < 1) return "error\tship unavailable";
    const auto site = ComputerSite();
    const Vec3d up = SurfaceUp(mShipPos), north = Mission::Detail::Level(kNorth, up, {1,0,0});
    const Vec3d east = Cross(up, north), right = Cross(mShipUp, mShipForward);
    const double vertical = Dot(mShipVelocity, up);
    const auto& rig = mTransport;
    std::ostringstream s;
    s << std::setprecision(15) << std::boolalpha;
    s << "ok\t{\"seed\":" << mSettings.seed << ",\"chart\":\"" << mComputerChart << "\",\"body\":" << site.body << ",\"lat\":" << site.latitude
      << ",\"lon\":" << site.longitude << ",\"ground_m\":" << site.ground << ",\"altitude_m\":" << SurfaceAltitude(mShipPos)
      << ",\"clearance_m\":" << TransportClearance() << ",\"speed_mps\":" << Length(mShipVelocity)
      << ",\"vertical_mps\":" << vertical << ",\"horizontal_mps\":" << Length(mShipVelocity-up*vertical)
      << ",\"view\":\"" << Views[int(mView)] << "\",\"look_yaw_deg\":" << Degrees*mHeadYaw << ",\"look_pitch_deg\":" << Degrees*mHeadPitch
      << ",\"heading_deg\":" << std::fmod(360+Degrees*std::atan2(Dot(mShipForward,east),Dot(mShipForward,north)),360)
      << ",\"pitch_deg\":" << Degrees*std::asin(FlightDynamics::Clamp(Dot(mShipForward,up),-1,1))
      << ",\"roll_deg\":" << Degrees*std::atan2(-Dot(right,up),Dot(mShipUp,up))
      << ",\"indicated_airspeed_mps\":" << mFlightCues.equivalentAirspeed << ",\"density_ratio\":" << mFlightCues.density
      << ",\"dynamic_pressure_pa\":" << mFlightCues.dynamicPressurePa << ",\"heat_ratio\":" << mFlightCues.heat
      << ",\"engine_ratio\":" << mFlightCues.engine << ",\"throttle_percent\":" << 100*mThrottle/FlightDynamics::ThrottleNotches
      << ",\"seat_load_mps2\":" << Length(mFlightLoads.seatAcceleration) << ",\"ship\":\""
      << FlightComputer::Utf8(mShip.Profile().name) << "\",\"at_helm\":" << (mView!=View::Walk && mView!=View::Free)
      << ",\"phase\":\"" << (mShip.HasTransportRig() ? Phases[int(rig.phase)] : (mComputerSettled ? "parked" : "flight"))
      << "\",\"autopilot\":\"" << Modes[int(mComputerPilot.mode)] << "\",\"outcome\":\"" << mComputerPilot.outcome
      << "\",\"leg\":" << (mComputerPilot.route.empty()?0:mComputerPilot.leg+1) << ",\"legs\":" << mComputerPilot.route.size()
      << ",\"distance_m\":" << mComputerPilot.range << ",\"radio_available\":" << RadioAvailable()
      << ",\"wings\":" << (mShip.HasTransportRig()?rig.position[TransportEquipment::Wings]:mFlightPilot.surfaces.wings)
      << ",\"airbrakes\":" << (mShip.HasTransportRig()?rig.position[TransportEquipment::Brake]:mFlightPilot.surfaces.airbrakes)
      << ",\"gear\":" << (mShip.HasTransportRig()?std::to_string(rig.position[TransportEquipment::Gear]):"null")
      << ",\"hatch\":" << (mShip.HasTransportRig()?std::to_string(rig.position[TransportEquipment::Hatch]):"null")
      << ",\"main_jet\":" << mFlightLoads.mainJet << ",\"retro_jet\":" << mFlightLoads.retroJet
      << ",\"side_jet\":" << mFlightLoads.sideJet << ",\"lift_jet\":" << mFlightLoads.liftJet
      << ",\"equipment_manual_mask\":" << rig.ManualMask()
      << ",\"velocity_xyz_mps\":[" << mShipVelocity.x << "," << mShipVelocity.y << "," << mShipVelocity.z << "]"
      << ",\"air_relative_xyz_mps\":[" << mFlightCues.airVelocity.x << "," << mFlightCues.airVelocity.y << "," << mFlightCues.airVelocity.z << "]"
      << ",\"mission_active\":" << mMission.Active();
    if (mShip.HasTransportRig())
        s << ",\"equipment_targets\":{\"wings\":" << rig.target[0] << ",\"gear\":" << rig.target[1]
          << ",\"airbrake\":" << rig.target[2] << ",\"hatch\":" << rig.target[3] << "},\"wing_protected\":" << rig.wingProtected
          << ",\"equipment_switches\":[" << rig.manual[0] << "," << rig.manual[1] << "," << rig.manual[2] << "," << rig.manual[3] << "]";
    if (mComputerPilot.mode==Mode::Heading)
        s << ",\"target_heading_deg\":" << mComputerPilot.heading << ",\"target_clearance_m\":" << mComputerPilot.height
          << ",\"target_speed_mps\":" << mComputerPilot.speed;
    if (mView==View::Walk || mView==View::Free) {
        const Vec3d pos=mView==View::Walk?mWalkFoot:mCamPos;
        const Vec3d radial=Normalize(pos-SurfaceCentre(pos));
        s << ",\"observer\":{\"seed\":" << mSettings.seed << ",\"body\":" << MoonAt(pos)
          << ",\"lat\":" << std::asin(FlightDynamics::Clamp(radial.y,-1,1))*Degrees
          << ",\"lon\":" << std::atan2(radial.z,radial.x)*Degrees
          << ",\"altitude_m\":" << SurfaceAltitude(pos) << ",\"ground_m\":" << mGroundHeight << "}";
    }
    if (mMission.Active()) {
        const auto place = MissionPlace(mMissionPads[1]);
        s << ",\"mission\":{\"name\":\"" << mMission.definition->title << "\",\"body\":" << place.body
          << ",\"lat\":" << std::asin(place.up.y)*Degrees << ",\"lon\":" << std::atan2(place.up.z,place.up.x)*Degrees
          << ",\"ground_m\":" << Length(place.point-place.centre)-place.radius << ",\"checklist_step\":" << int(mMission.Current())
          << ",\"passengers_aboard\":" << mMission.aboard << "}";
    }
    s << "}";
    return s.str();
}

std::string D3DApp::ComputerRequest(const std::string& line) {
    if (line == "poll") {
        if (mComputerInbox.empty()) return "wait";
        auto item = std::move(mComputerInbox.front());
        mComputerInbox.pop_front();
        return item;
    }
    auto separator = line.find('\t');
    const auto op = line.substr(0, separator);
    if (op=="status" || op=="answer" || op=="heard") {
        if (separator==std::string::npos) return "error\tmissing text";
        const auto content = FlightComputer::Wide(line.substr(separator+1));
        if (op=="status") mComputerStatus = content;
        else ComputerLine(op=="answer"?L"Ordinateur":L"Pilote", content);
        mTransportPanelRefresh = -1;
        return "ok";
    }
    if (line == "instruments") return ComputerInstruments();
    if (line.rfind("map ", 0) == 0) return ReadComputerMap(line.substr(4));
    if (line == "ports") {
        std::ostringstream result;
        result << std::setprecision(15) << "ok\t[";
        std::set<std::pair<int,std::string>> seen;
        for (const auto& mission:Mission::Catalogue) for (const auto* site:{&mission.origin,&mission.destination}) {
            if (!seen.emplace(site->body,site->name).second) continue;
            const auto pad=MissionPlace(ResolveMissionPad(*site));
            const Vec3d radial=Normalize(pad.point-pad.centre);
            if (seen.size()>1) result << ",";
            result << "{\"name\":\"" << site->name << "\",\"body\":" << pad.body
                   << ",\"lat\":" << Degrees*std::asin(radial.y) << ",\"lon\":" << Degrees*std::atan2(radial.z,radial.x)
                   << ",\"ground_m\":" << Length(pad.point-pad.centre)-pad.radius << "}";
        }
        return result.str()+"]";
    }
    std::istringstream args(line);
    std::string verb;
    unsigned long long epoch;
    if (!(args >> verb >> epoch) || epoch != mComputerEpoch) return "error\tpilot intervened; request expired";
    if (mView == View::Free || mView == View::Walk || mTransportMenu || !mShip.Ready())
        return "error\tship controls unavailable; take the pilot seat and close the flight handbook";
    auto& pilot = mComputerPilot;
    const bool rig = mShip.HasTransportRig();
    const bool parked = rig ? mTransport.phase==Phase::Parked : mComputerSettled;
    if (verb=="cancel" && EndOf(args)) {
        CancelComputer("cancelled");
    } else if (verb=="heading") {
        double course, height, speed;
        if (!(args>>course>>height>>speed) || !EndOf(args) || !(course>=0 && course<=360 && height>=15 && height<=1e6 &&
            speed>=0 && speed<=5000)) return "error\tcourse 0..360 degrees, clearance 15..1000000 m, speed 0..5000 m/s";
        if (parked || (rig && mTransport.phase!=Phase::Flight)) return "error\ttake off before setting course";
        pilot.End("tracking_course",Mode::Heading);
        pilot.heading=course; pilot.height=height; pilot.speed=speed;
    } else if (verb=="equipment") {
        int index, state;
        if (!(args>>index>>state) || !EndOf(args) || index<0 || index>=TransportEquipment::Count ||
            state<0 || state>1 || !rig) return "error\tequipment unavailable";
        const auto part=static_cast<TransportEquipment::Part>(index);
        const bool current=mTransport.manual[index]>=0?mTransport.manual[index]!=0:mTransport.target[index];
        if (current!=bool(state)) {
            if (part==TransportEquipment::Hatch && !mMission.MayMoveHatch(state==0)) return "error\tmission hatch interlock";
            if (!mTransport.Toggle(part)) return "error\tequipment interlock";
        }
    } else if (verb=="radio" && EndOf(args)) {
        if (mMission.phase==Mission::Phase::Departure && mMission.Current()!=Mission::Step::Clearance)
            return "error\tmission clearance is not the current checklist item";
        if (!RadioAvailable()) return "error\tradio unavailable";
        if (!MissionKey(VK_RETURN)) RequestRadio();
    } else if (verb=="throttle") {
        double pct;
        if (!(args>>pct) || !EndOf(args) || !std::isfinite(pct) || pct<0 || pct>100) return "error\tpercent outside 0..100";
        if (rig && mTransport.phase!=Phase::Flight) return "error\tthrottle interlock";
        pilot.End("throttle_set");
        mComputerServo = false;
        MoveShipThrottle(pct * FlightDynamics::ThrottleNotches / 100 - mThrottle);
    } else if ((verb=="hold" || verb=="land" || verb=="takeoff") && EndOf(args)) {
        if (rig && mTransport.phase!=Phase::Flight && !parked) return "error\tmanoeuvre in progress";
        if (verb=="takeoff" && !parked) return "error\talready airborne";
        if (verb=="land" && parked) return "error\talready landed";
        if (verb=="hold" && parked) return "error\talready parked";
        pilot.End("accepted", verb=="hold"?Mode::Hold:verb=="land"?Mode::Landing:Mode::Departure);
        mComputerApproachTime = 0;
        mComputerLandingHandoff = false;
    } else if (verb=="route") {
        int count, land;
        if (!(args>>land>>count) || (land!=0 && land!=1) || count<1 || count>32) return "error\tinvalid route length or arrival";
        std::vector<FlightComputer::Waypoint> points(count);
        for (auto& p:points) {
            if (!(args>>p.body>>p.latitude>>p.longitude>>p.ground) || p.body < -1 || p.body >= int(Celestial::Moons.size()) ||
                !std::isfinite(p.latitude) || !std::isfinite(p.longitude) || !std::isfinite(p.ground) ||
                std::abs(p.latitude)>90 || std::abs(p.longitude)>180 || std::abs(p.ground)>100000)
                return "error\tinvalid waypoint";
        }
        if (!EndOf(args) || (rig && mTransport.phase!=Phase::Flight && !parked)) return "error\tflight phase or extra data";
        pilot.End("accepted", parked?Mode::Departure:Mode::Route);
        pilot.route=std::move(points);
        pilot.land=land!=0;
        mComputerLandingHandoff=false;
        mComputerApproachTime=0;
    } else return "error\tunknown or malformed flight command";
    return ComputerInstruments();
}

void D3DApp::CancelComputer(const char* reason, bool discardVoice) {
    ++mComputerEpoch;
    if (discardVoice && mComputerRecording) {
        mComputerRecording=false;
        mComputerInbox.push_back("discard");
    }
    if (mComputerPilot.mode != Mode::Manual) {
        mRawDx=mRawDy=0; // Pending look motion belongs to the guided view.
        if (mComputerLandingHandoff && mTransport.phase==Phase::Approach) TransportLandingCommand();
        if (mComputerPilot.mode==Mode::Departure && mTransport.phase==Phase::Closing) TransportLandingCommand();
        if (mComputerPilot.mode==Mode::Departure && mTransport.phase==Phase::Takeoff) {
            mTransport.SetPhase(Phase::Flight);
            mTransport.brakeToHover=true;
        }
        mThrottle=0;
        mComputerPilot.End(reason);
        ComputerLine(L"Vol",L"Pilotage automatique interrompu.");
    }
    mComputerServo=mComputerLandingHandoff=false;
}

void D3DApp::ComputerTouchdown() {
    if (mSettings.Automated() || mFlightTake.Connected() || !mCine.empty() || mComputerSettled) return;
    mComputerSettled=true;
    mComputerGroundOrigin=mShipPos-SurfaceCentre(mShipPos);
    mComputerLandings.push_back({mSettings.seed, ComputerSite(), SurfaceAltitude(mShipPos), std::time(nullptr)});
    if (mComputerPilot.mode==Mode::Landing) {
        bool atTarget=true;
        if (!mComputerPilot.route.empty()) {
            const auto target=ComputerTarget();
            const Vec3d delta=mShipPos-target.point;
            atTarget=MoonAt(mShipPos)==target.body && Length(delta-target.up*Dot(delta,target.up))<=Mission::ArrivalRadius;
        }
        mComputerPilot.End(atTarget?"landed":"landed_off_target");
        mComputerLandingHandoff=mComputerServo=false;
        ComputerLine(L"Vol",atTarget?L"Contact confirmé. Vaisseau posé.":L"Vaisseau posé hors de la zone demandée.");
    } else if (mComputerPilot.mode!=Mode::Manual) {
        mComputerPilot.End("unplanned_landing");
        mComputerLandingHandoff=mComputerServo=false;
        ComputerLine(L"Vol",L"Contact au sol. Pilotage automatique terminé.");
    }
}

Mission::Place D3DApp::ComputerTarget() const {
    const auto& p=mComputerPilot.route[mComputerPilot.leg];
    Mission::Site site={"",p.body,p.latitude,p.longitude,p.ground,0,false,false};
    Vec3d centre={};
    double radius=PlanetRadius, ground=p.ground;
    if (p.body>=0) {
        const auto& c=mMoonCentres[p.body]; centre={c.x,c.y,c.z};
        const auto surface=Airless::MoonSurface(p.body);
        const Vec3d up=Mission::Direction(p.latitude,p.longitude);
        radius=surface.radius;
        ground=surface.Height({up.x,up.y,up.z});
    }
    return Mission::Resolve(site,centre,radius,ground);
}

void D3DApp::ComputerDeparture() {
    if (mTransport.phase!=Phase::Parked) return;
    if (mMission.phase==Mission::Phase::Departure) {
        const auto step=mMission.Current();
        if (step!=Mission::Step::Count && mMission.At(step)==Mission::Mark::Running) return;
        switch(step) {
        case Mission::Step::Board: return;
        case Mission::Step::Passengers: MissionKey('7'); return;
        case Mission::Step::Hatch:
            if (mTransport.manual[TransportEquipment::Hatch]!=0 && !MissionKey('5')) TransportToggle(TransportEquipment::Hatch);
            return;
        case Mission::Step::Cabin: MissionKey('8'); return;
        case Mission::Step::Engines: MissionKey('9'); return;
        case Mission::Step::Clearance: MissionKey(VK_RETURN); return;
        default: break;
        }
    }
    TransportLandingCommand();
}

void D3DApp::AdvanceComputer(double dt) {
    auto& p=mComputerPilot;
    mComputerServo=false;
    mComputerVelocity={};
    if (!mComputerLandings.empty() && mClock>=mComputerRetry) {
        if (FlightComputer::RecordTouchdown(mComputerLandings.front())) mComputerLandings.pop_front();
        else {
            mComputerStatus=L"Écriture du carnet en attente.";
            mComputerRetry=mClock+1;
        }
    }
    if (mComputerStarted && !mComputerLink.Running()) {
        mComputerStarted=false;
        CancelComputer("service_disconnected");
        mComputerStatus=L"Service arrêté. Inser pour fermer puis reconnecter.";
        mTransportPanelRefresh=-1;
    }
    if (mView==View::Free || mView==View::Walk || !mShip.Ready()) return;
    const bool rig=mShip.HasTransportRig();
    if (rig) {
        if (mTransport.phase==Phase::Takeoff || mTransport.phase==Phase::Flight) mComputerSettled=false;
    } else {
        const bool supported=mFlightSlideBody==1 && Dot(mFlightSlideNormal,mFlightSlideNormal)>.5 &&
            Length(mShipPos-mFlightSlideOrigin)<1 && Dot(mFlightSlideNormal,SurfaceUp(mShipPos))>.65;
        mComputerContactTime=supported && Length(mShipVelocity)<1.6 ? mComputerContactTime+dt : 0;
        if (mComputerSettled && !supported && Length(mShipPos-SurfaceCentre(mShipPos)-mComputerGroundOrigin)>1)
            mComputerSettled=false;
        if (mComputerContactTime>.4 && !mComputerSettled) ComputerTouchdown();
    }
    if (p.mode==Mode::Manual) return;
    const Vec3d up=SurfaceUp(mShipPos);
    const double clearance=TransportClearance(), speed=Length(mShipVelocity);
    if (p.mode==Mode::Departure) {
        if (rig) {
            ComputerDeparture();
            if (mTransport.phase!=Phase::Flight) return;
        } else if (clearance<22) {
            mComputerServo=true; mComputerVelocity=up*4;
            return;
        }
        p.mode=p.route.empty()?Mode::Hold:Mode::Route;
        p.outcome="airborne";
        ComputerLine(L"Vol",L"Décollage terminé.");
    }
    mComputerServo=true;
    if (p.mode==Mode::Hold) {
        mThrottle=0;
        if (speed<.25 && p.outcome=="accepted") p.outcome="holding";
        return;
    }
    if (p.mode==Mode::Route) {
        const auto target=ComputerTarget();
        const auto guide=FlightComputer::FlyLeg(MissionWorld(),target,MoonAt(mShipPos),mShipPos,mShipVelocity,
            mShipForward,Cross(mShipUp,mShipForward),up,clearance);
        p.range=guide.range;
        mComputerVelocity=guide.velocity;
        if (guide.reached) {
            if (p.leg+1<p.route.size()) { ++p.leg; p.outcome="next_waypoint"; }
            else if (p.land) { p.mode=Mode::Landing; p.outcome="approaching"; }
            else { p.End("arrived",Mode::Hold); ComputerLine(L"Vol",L"Dernière étape atteinte. Stationnaire."); }
        }
    }
    if (p.mode==Mode::Heading) mComputerVelocity=FlightComputer::FlyHeading(p.heading,p.height,p.speed,up,clearance);
    if (p.mode==Mode::Landing) {
        if (mComputerLandingHandoff) {
            mComputerServo=false;
            if (mTransport.phase==Phase::Flight) {
                p.End("no_landing_site",Mode::Hold);
                ComputerLine(L"Vol",L"Aucun sol praticable. Stationnaire.");
            }
            return;
        }
        if (rig && clearance<85 && speed<18) {
            TransportLandingCommand();
            mComputerLandingHandoff=mTransport.phase==Phase::Approach;
            mComputerServo=!mComputerLandingHandoff;
            return;
        }
        mComputerVelocity=up*(-FlightDynamics::Clamp(.32*std::max(0.0,clearance-10),1.0,600000));
        if (!rig && clearance<30) {
            mComputerApproachTime+=dt;
            if (mComputerApproachTime>45) { p.End("no_landing_site",Mode::Hold); mComputerVelocity={}; }
        }
    }
    const double demand=Length(mComputerVelocity);
    mThrottle=demand<.1?0:FlightDynamics::Clamp(15+std::log(std::max(demand,1.0)/100)/std::log(1.35),1,30);
}
