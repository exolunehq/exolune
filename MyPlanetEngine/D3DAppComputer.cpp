#include "D3DApp.h"
#include "GpuHelpers.h"
#include "FlightComputerGuidance.h"
#include "PlanetMap.h"
#include "V9Cabin.h"
#include <ctime>
#include <iomanip>
#include <set>
#include <sstream>

namespace {
using Mode = FlightComputer::Mode;
using Phase = TransportEquipment::Phase;
const char* Modes[] = {"manual","hold","departure","route","landing","heading","direct"};
const char* Phases[] = {"flight","approach","parked","closing","takeoff"};
constexpr const char* Views[] = {"free","cockpit","chase","bare","walk"};
constexpr double Degrees = 180.0 / Mission::Pi;
constexpr const char* Checklist[] = {"board","passengers","hatch","cabin","engines","clearance","takeoff","complete"};
static_assert(sizeof(Checklist)/sizeof(*Checklist)==Mission::Steps+1,"Publish each checklist step");
bool EndOf(std::istringstream& in) { in >> std::ws; return in.eof(); }

size_t AvailableRover(const City& city,const ComputerSurface::Fleet& fleet,double x,double y){
    double closest=16000.;
    size_t index=city.RoverCount();
    for(size_t i=0;i<city.RoverCount();++i){
        const auto& r=city.Rover(i);
        const double distance=std::hypot(r.x-x,r.y-y);
        if(!fleet.Find(i) && r.CanExit() && distance<closest){closest=distance;index=i;}
    }
    return index;
}

double Bearing(double east,double north){
    return std::fmod(360.+Degrees*std::atan2(east,north),360.);
}
}

void D3DApp::ComputerLine(const std::wstring& who, const std::wstring& line) {
    if (mComputerLines.size() >= 60) mComputerLines.pop_front();
    mComputerLines.emplace_back(who, line.substr(0, 4000));
    if (who==L"Vol" && mComputerLink.Running())
        mComputerInbox.push_back("event\t"+FlightComputer::Utf8(line));
    ++mUiRevision;
}

bool D3DApp::SendComputerTurn(const std::wstring& text) {
    if (!mComputerLink.Running() || mComputerInbox.size() >= 8) {
        mComputerStatus = L"Service indisponible ou occupé. Réessayez après la connexion.";
        ++mUiRevision;
        return false;
    }
    ComputerLine(L"Pilote", text);
    FinishRecording(false);
    mComputerAmbient=false;
    mComputerInbox.push_back("turn\t" + std::to_string(++mComputerEpoch) + "\t" + FlightComputer::Utf8(text));
    return true;
}

void D3DApp::FinishRecording(bool submit) {
    if(!mComputerRecording)return;
    mComputerRecording=false;
    // A cold start may outlast the first press. Never open the mic
    // after release or transmit an interrupted recording on focus loss.
    const auto pending=std::find_if(mComputerInbox.begin(),mComputerInbox.end(),
        [](const std::string& op){return op.rfind("record\t",0)==0;});
    if(pending!=mComputerInbox.end()){
        mComputerInbox.erase(pending);
        mVoiceActivityUntil=0;
        if(submit)mComputerStatus=L"Micro en préparation. Maintenez Fin après la connexion.";
    }else mComputerInbox.push_back(submit?"release\t"+std::to_string(mComputerEpoch):"discard");
    ++mUiRevision;
}

void D3DApp::StartComputer(bool ambient) {
    if (mComputerLink.Running()) return;
    mComputerInbox.clear();
    mComputerAmbient=ambient;
    mComputerStarted=mComputerLink.Start(mhMainWnd,FindAbove(L"tools\\ordinateur\\bootstrap.py"),ambient);
    mComputerStatus = mComputerStarted ? L"Connexion au service de dialogue…" :
        L"Installez Python 3.10+ avec le lanceur Windows « py », puis rouvrez la console.";
}

void D3DApp::OpenComputer(bool open) {
    mComputerOpen = open;
    mPanelRect={}; // invalidate hit testing until the new panel has actually been painted
    if (!mComputerInput.empty()) SecureZeroMemory(&mComputerInput[0], mComputerInput.size()*sizeof(wchar_t));
    mComputerInput.clear();
    FinishRecording(false);
    if (open) StartComputer(false);
    mRawDx = mRawDy = 0;
    mLooking = false;
    HoldMouse(!open && mView != View::Free && GetForegroundWindow() == mhMainWnd);
    ++mUiRevision;
}

bool D3DApp::ComputerInput(UINT msg, WPARAM key, LPARAM flags) {
    if (mSettings.Automated() || !mCine.empty() || mFlightTake.Connected()) return false;
    if (msg == WM_KEYDOWN && key == VK_INSERT) {
        if (!(flags & (1u << 30))) {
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
            // End is voice only, including the first time the worker starts.
            if (!mComputerLink.Running()) StartComputer(false);
            if (mComputerLink.Running() && !mComputerRecording && mComputerInbox.size()<8) {
                mComputerRecording=true;
                mComputerAmbient=false;
                // Pending until the audio worker confirms that the microphone is open.
                mVoiceActivity=2;
                mVoiceActivityUntil=GetTickCount64()+2000;
                mComputerInbox.push_back("record\t"+std::to_string(++mComputerEpoch));
            }
        }
        return true;
    }
    if (mComputerRecording && ((msg==WM_KEYUP && key==VK_END) || (msg==WM_ACTIVATE && LOWORD(key)==WA_INACTIVE))) {
        FinishRecording(msg==WM_KEYUP);
        if (msg==WM_KEYUP) return true;
    }
    if (!mComputerOpen) {
        if ((mComputerStarted || mSurfaceFleet.Active()) && (Driving() || (mView!=View::Walk && mView!=View::Free)) &&
            msg==WM_KEYDOWN && !(flags & (1u<<30)) &&
            (key==VK_UP || key==VK_DOWN || key==VK_LEFT || key==VK_RIGHT || key=='X' || key==VK_SPACE || key==VK_CONTROL ||
             std::find(std::begin(mMoveKeys),std::end(mMoveKeys),key)!=std::end(mMoveKeys)))
            CancelComputer("manual_control");
        return false;
    }
    if (msg==WM_LBUTTONUP && !IsRectEmpty(&mPanelRect)){
        const auto& r=mPanelRect;
        const int x=(int(short(LOWORD(flags)))-r.left)*810/std::max(1,int(r.right-r.left));
        const int y=(int(short(HIWORD(flags)))-r.top)*608/std::max(1,int(r.bottom-r.top));
        if(y>=0 && y<64 && x>=650 && x<810)OpenComputer(false);
        else if(y>=109 && y<143 && x>=24 && x<786){
            const int column=(x-24)/256;
            if((x-24)%256<248 && (!column || (mView==View::Walk && !CabinFlight())))ComputerQuickAction(column);
        }else if(y>=150 && y<184 && x>=24 && x<786 && (x-24)%256<248){
            ProgrammeButton((x-24)/256);
        }
        return true;
    }
    if (msg == WM_KEYDOWN) {
        if (key>=VK_F1 && key<=VK_F12) return false;
        if (!(flags & (1u << 30))) {
            if (key == VK_ESCAPE) OpenComputer(false);
            if (key>='1' && key<='3' && (GetKeyState(VK_CONTROL)&0x8000))
                ProgrammeButton(size_t(key-'1'));
            ++mUiRevision;
        }
        return true;
    }
    if (msg == WM_CHAR) {
        constexpr size_t limit = 1600;
        if (key == 11 && !(flags & (1u << 30))) { // Ctrl+K
            if (mComputerLink.Running() && mComputerInbox.size() < 8) {
                FinishRecording(false);
                mComputerInbox.push_back("settings");
            }
        } else if (key == L'\r' && !mComputerInput.empty()) {
            if (SendComputerTurn(mComputerInput)) mComputerInput.clear();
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
        ++mUiRevision;
        return true;
    }
    return msg == WM_KEYUP || (msg >= WM_MOUSEFIRST && msg <= WM_MOUSELAST);
}

FlightComputer::Waypoint D3DApp::ComputerSite() const {
    const Vec3d radial = Normalize(mShipPos - SurfaceCentre(mShipPos));
    return {MoonAt(mShipPos), std::asin(FlightDynamics::Clamp(radial.y,-1,1)) * Degrees,
            std::atan2(radial.z, radial.x) * Degrees, SurfaceAltitude(mShipPos) - TransportClearance()};
}

std::string D3DApp::ComputerObserver() const {
    // Surface coordinates follow the player, even while the ship is on a different body.
    const bool walk=mView==View::Walk && !CabinFlight(), free=mView==View::Free;
    const auto position=walk?mWalkFoot:free?mCamPos:mShipPos;
    if(Length(position)<1.)return "null";
    const auto up=SurfaceUp(position);
    const int body=MoonAt(position);
    const double altitude=SurfaceAltitude(position);
    const auto* rover=Driving()?&mMoonCity.Rover(mDriver.vehicle):nullptr;
    const auto mode=mTransfer.active || mDriver.direction?"boarding":rover?"rover":free?"free":
        CabinFlight()?"shuttle_cabin":!walk?"ship":OnShuttle()?"shuttle_cabin":"walk";
    const double speed=rover?std::hypot(rover->speed,rover->lateral):walk?Length(mWalkVelocity):Length(mShipVelocity);
    const double ground=walk?mWalker.elevation:free?mGroundHeight:altitude-TransportClearance();
    const auto bearing=rover?mDriver.forward:walk || free?mCamForward:mShipForward;
    const auto north=Mission::Detail::Level(kNorth,up,{1,0,0});
    const auto east=Cross(up,north);
    std::ostringstream s;
    s<<std::setprecision(14)<<std::boolalpha<<"{\"mode\":\""<<mode<<"\",\"seed\":"<<mSettings.seed
        <<",\"body\":"<<body<<",\"lat\":"<<Degrees*std::asin(FlightDynamics::Clamp(up.y,-1.,1.))
        <<",\"lon\":"<<Degrees*std::atan2(up.z,up.x)<<",\"altitude_m\":"<<altitude<<",\"ground_m\":"<<ground
        <<",\"heading_deg\":"<<std::fmod(360.+Degrees*std::atan2(Dot(bearing,east),Dot(bearing,north)),360.)
        <<",\"clearance_m\":"<<altitude-ground<<",\"speed_mps\":"<<(free?"null":std::to_string(speed))
        <<",\"day\":"<<PlanetYear::DayOfMonth(mYearDay)<<",\"month\":"<<PlanetYear::Month(mYearDay)
        <<",\"airless\":"<<(body>=0)<<",\"season\":";
    if(body>=0)s<<"null,\"gravity_mps2\":"<<Celestial::Moons[body].gravity;
    else {
        static constexpr const char* seasons[]={"spring","summer","autumn","winter"};
        s<<"\""<<seasons[ComputerSurface::Quarter(mYearDay,up.y)]<<"\"";
        const auto weather=ReadComputerMap("weather here 0");
        if(weather.rfind("ok\t",0)==0)s<<",\"surface_weather\":"<<weather.substr(3);
    }
    Vec3d anchor,e,n,v;
    if((body==-1 || body==int(MoonCityBody)) && CityPoint(body,0.,0.,0.,anchor,e,n,v)){
        const auto range=SurfaceRadius(position)*std::acos(FlightDynamics::Clamp(Dot(up,v),-1.,1.));
        s<<",\"settlement\":{\"kind\":\""<<(body<0?"city":"lunar_base")<<"\",\"surface_distance_m\":"<<range<<'}';
    }
    if(rover)s<<",\"vehicle\":\""<<rover->Name()<<"\",\"rover_id\":"<<(mDriver.vehicle+1)
        <<",\"can_exit\":"<<(!mDriver.direction && rover->CanExit())
        <<",\"grade_deg\":"<<rover->pitch*Degrees<<",\"reverse\":"<<(rover->speed<0.);
    double x,y;
    if(walk && !rover && SurfaceTarget(position,x,y)){
        // Keep tracking the dispatched vehicle even if the player walks
        // closer to another bay. A stationary candidate need not be nearby.
        const auto* pickup=mSurfaceFleet.Pickup();
        const bool dispatched=pickup!=nullptr;
        const auto index=dispatched?pickup->index:AvailableRover(mMoonCity,mSurfaceFleet,x,y);
        if(index<mMoonCity.RoverCount()){
            const auto& r=mMoonCity.Rover(index);
            Vec3d origin,ex,ny,normal;
            if(CityPoint(body,r.x,r.y,r.z,origin,ex,ny,normal)){
                const auto axis=SurfaceUp(origin);
                s<<",\"nearby_rover\":{\"vehicle\":\""<<r.Name()<<"\",\"rover_id\":"<<(index+1)
                 <<",\"body\":"<<body<<",\"lat\":"<<Degrees*std::asin(FlightDynamics::Clamp(axis.y,-1.,1.))
                 <<",\"lon\":"<<Degrees*std::atan2(axis.z,axis.x)
                 <<",\"distance_m\":"<<std::hypot(r.x-x,r.y-y)<<",\"bearing_deg\":"<<Bearing(r.x-x,r.y-y)
                 <<",\"speed_mps\":"<<std::hypot(r.speed,r.lateral)<<",\"dispatched\":"<<dispatched
                 <<",\"can_board\":"<<(!dispatched && mDriver.nearby==int(index))<<'}';
            }
        }
    }
    const auto* pilot=rover?mSurfaceFleet.Find(mDriver.vehicle):mSurfaceFleet.Pickup();
    if(pilot)s<<",\"surface_guidance\":{\"mode\":\""<<pilot->Mode()<<"\",\"range_m\":"<<pilot->range<<"}";
    s<<'}';
    return s.str();
}

std::string D3DApp::ComputerFleet() const {
    std::ostringstream s;
    s<<std::setprecision(12)<<std::boolalpha<<"ok\t{\"ship\":";
    if(mShip.Ready()){
        s<<"{\"name\":"<<std::quoted(FlightComputer::Utf8(mShip.Profile().name))
         <<",\"at_helm\":"<<(mView!=View::Walk && mView!=View::Free && !mTransfer.active && !mPilotGrip.leaving)
         <<",\"autopilot\":\""<<Modes[int(mComputerPilot.mode)]<<"\",\"recall\":"<<V9RecallActive()<<"}";
    }else s<<"null";
    s<<",\"rovers\":[";
    double x,y;
    if(mView==View::Walk && !CabinFlight() && SurfaceTarget(mWalkFoot,x,y)){
        bool comma=false;
        for(size_t i=0;i<mMoonCity.RoverCount();++i){
            const auto& r=mMoonCity.Rover(i);
            Vec3d origin,east,north,local;
            if(!CityPoint(MoonCityBody,r.x,r.y,r.z,origin,east,north,local))continue;
            const auto up=SurfaceUp(origin);
            const auto* pilot=mSurfaceFleet.Find(i);
            s<<(comma?",":"")<<"{\"rover_id\":"<<(i+1)<<",\"name\":\""<<r.Name()<<"\",\"occupied\":"<<(mDriver.vehicle==int(i))
             <<",\"lat\":"<<Degrees*std::asin(FlightDynamics::Clamp(up.y,-1.,1.))<<",\"lon\":"<<Degrees*std::atan2(up.z,up.x)
             <<",\"distance_m\":"<<std::hypot(r.x-x,r.y-y)<<",\"bearing_deg\":"<<Bearing(r.x-x,r.y-y)
             <<",\"heading_deg\":"<<Bearing(std::cos(r.yaw),std::sin(r.yaw))<<",\"speed_mps\":"<<r.speed
             <<",\"guidance\":\""<<(pilot?pilot->Mode():"idle")<<"\"";
            if(pilot && pilot->task==ComputerSurface::Guidance::Task::Direct)
                s<<",\"remaining_s\":"<<pilot->deadline-pilot->elapsed;
            s<<"}";
            comma=true;
        }
    }
    return s.str()+"]}";
}

std::string D3DApp::ComputerInstruments() const {
    if((mView==View::Walk && !CabinFlight() && !CanDelegateFromCabin()) || mView==View::Free){
        const auto observer=ComputerObserver();
        if(observer=="null")return "error\tposition unavailable";
        std::ostringstream result;
        result<<std::setprecision(14)<<std::boolalpha<<"ok\t"<<observer.substr(0,observer.size()-1)<<",\"observer\":"<<observer
              <<",\"at_helm\":false,\"chart\":\""<<mComputerChart<<"\",\"view\":\""<<Views[int(mView)]<<"\"";
        if(mShip.Ready() && Length(mShipPos)>1.){
            const auto site=ComputerSite();
            const auto position=mView==View::Walk?mWalkFoot:mCamPos;
            const auto up=SurfaceUp(position),north=Mission::Detail::Level(kNorth,up,{1,0,0});
            const auto delta=mShipPos-position;
            const bool rig=mShip.HasTransportRig();
            result<<",\"remote_ship\":{\"body\":"<<site.body<<",\"lat\":"<<site.latitude
                  <<",\"lon\":"<<site.longitude<<",\"name\":\""<<FlightComputer::Utf8(mShip.Profile().name)
                  <<"\",\"phase\":\""<<(rig?Phases[int(mTransport.phase)]:(mComputerSettled?"parked":"flight"))
                  <<"\",\"altitude_m\":"<<SurfaceAltitude(mShipPos)<<",\"speed_mps\":"<<Length(mShipVelocity)
                  <<",\"distance_m\":"<<Length(delta)<<",\"ramp_open\":"<<(rig && mTransport.CanWalk());
            if(rig)WriteV9Recall(result);
            if(site.body==MoonAt(position)){
                result<<",\"bearing_deg\":"<<Bearing(Dot(delta,Cross(up,north)),Dot(delta,north));
                if(rig && mTransport.CanWalk()){
                    const auto approach=CabinPoint({0,V9Cabin::StairEnd+1.,V9Cabin::Ground})-position;
                    result<<",\"stair_distance_m\":"<<Length(approach)
                          <<",\"stair_bearing_deg\":"<<Bearing(Dot(approach,Cross(up,north)),Dot(approach,north));
                }
            }
            result<<'}';
        }
        return result.str()+"}";
    }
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
      << FlightComputer::Utf8(mShip.Profile().name) << "\",\"at_helm\":" << (mView!=View::Walk && !mTransfer.active && !mPilotGrip.leaving)
      << ",\"can_delegate_route\":" << (!mTransfer.active && !mPilotGrip.leaving && !mPauseOpen && mShip.Ready() &&
          (!mShip.HasTransportRig() || rig.phase==Phase::Parked || rig.phase==Phase::Flight))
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
    if (mShip.HasTransportRig()) {
        const auto report=TransportLandingReport();
        s << ",\"landing_status\":\"" << report.status << "\"";
        if(report.sampled)s << ",\"pad_gap_m\":" << report.gap << ",\"slope_deg\":" << report.slope;
        else s << ",\"pad_gap_m\":null,\"slope_deg\":null";
    }
    const auto& pilot=mComputerPilot;
    if(pilot.mode==Mode::Direct)s<<",\"remaining_s\":"<<pilot.remaining;
    if(pilot.mode==Mode::Heading || !pilot.route.empty()){
        if(pilot.mode==Mode::Heading)s << ",\"target_heading_deg\":" << pilot.heading;
        else {
            const auto& fix=pilot.route[pilot.leg];
            s << ",\"land_at_end\":" << pilot.land << ",\"target_body\":" << fix.body
              << ",\"target_lat\":" << fix.latitude << ",\"target_lon\":" << fix.longitude;
        }
        s << ",\"target_clearance_m\":" << (pilot.height>0?pilot.height:FlightComputer::RouteHeight)
          << ",\"speed_override\":" << pilot.unlocked;
        if(pilot.speed>0 || pilot.mode==Mode::Heading)s << ",\"target_speed_mps\":" << pilot.speed;
        if(pilot.mode==Mode::Heading || pilot.mode==Mode::Route) {
            const auto guide=ComputerGuidance();
            s << ",\"guidance_clearance_m\":" << guide.clearance << ",\"guidance_speed_mps\":" << Length(guide.velocity)
              << ",\"speed_limit_mps\":" << guide.speedLimit << ",\"physical_speed_limit_mps\":" << guide.physicalLimit
              << ",\"speed_limit_reason\":\"" << guide.limiting << "\"";
        }
    }
    if(mView==View::Walk)s<<",\"mode\":\""<<(mTransfer.active?"boarding":"shuttle_cabin")<<"\"";
    s<<",\"observer\":"<<ComputerObserver();
    if (mMission.Active()) {
        const auto place = MissionPlace(mMissionPads[1]);
        s << ",\"mission\":{\"name\":\"" << mMission.definition->title
          << "\",\"destination_name\":\"" << mMission.definition->destination.name << "\",\"body\":" << place.body
          << ",\"lat\":" << std::asin(place.up.y)*Degrees << ",\"lon\":" << std::atan2(place.up.z,place.up.x)*Degrees
          << ",\"ground_m\":" << Length(place.point-place.centre)-place.radius << ",\"checklist_step\":" << int(mMission.Current())
          << ",\"checklist_action\":\"" << Checklist[size_t(mMission.Current())] << "\""
          << ",\"checklist_running\":" << (mMission.Current()!=Mission::Step::Count &&
                mMission.At(mMission.Current())==Mission::Mark::Running)
          << ",\"passengers_total\":" << mMission.seats << ",\"passengers_aboard\":" << mMission.aboard << "}";
    }
    s << "}";
    return s.str();
}

std::string D3DApp::ComputerRequest(const std::string& line) {
    if (line == "poll" || line == "poll_voice") {
        // Acknowledge local playback capability on the existing idle poll.
        // Only a voice turn asks for listener updates. Commands take priority.
        if (mComputerInbox.empty()) {
            if(line=="poll")return "wait\tvoice+state";
            bool inside=false;
            const bool rover=Driving() && (!mDriver.direction || mDriver.progress>.55);
            const bool ship=mView==View::Cockpit || mView==View::Bare || mView==View::Chase ||
                            mTransfer.active || (OnShuttle(&inside) && inside);
            const bool helmet=mView==View::Walk && mHelmetWorn;
            const char* profile=rover?"rover":ship?"shuttle":helmet?"helmet":mView==View::Walk?"watch":"neutral";
            double pan=0,room=0;
            const Vec3d lateral=Cross(mCamUp,mCamForward);
            const Vec3d right=Length(lateral)>.001?Normalize(lateral):Vec3d{};
            if(rover || ship){
                // A fixed dashboard emitter moves across the stereo field
                // when the listener turns, even at a V9 passenger seat.
                Vec3d source=rover?mDriver.forward:mShipForward;
                if(!rover && mShip.HasTransportRig() && mView!=View::Chase)
                    source=CabinPoint({0,V9Cabin::PilotBack-.68,V9Cabin::Deck+1.00})-mCamPos;
                if(Length(source)>.001)pan=.45*Dot(right,Normalize(source));
            } else if(!helmet && mView==View::Walk){
                // The watch follows the left forearm. The seated torso
                // stays put while the head can turn independently.
                pan=-.29;
                if(mSeated)pan=Dot(right,mSeatForward*.20-Cross(mCamUp,mSeatForward)*.29);
                room=mCityShelter.y;
                double x,y;
                if(NearMoon(mCamPos)){
                    room=SurfaceTarget(mCamPos,x,y)?
                        mMoonCity.Shelter({float(x),float(y),float(SurfaceAltitude(mCamPos))}).y:0.;
                }
            }
            auto percent=[](double value){return std::to_string(int(std::round(value*100)));};
            return std::string("wait\t")+profile+" "+percent(pan)+" "+percent(room)+" "+
                   percent(mAudioMuted?0:mSettings.audioMaster)+"+state";
        }
        auto item = std::move(mComputerInbox.front());
        mComputerInbox.pop_front();
        return item;
    }
    auto separator = line.find('\t');
    const auto op = line.substr(0, separator);
    if (op=="voice_state") {
        if (line.size()!=op.size()+2 || line.back()<'0' || line.back()>'3') return "error\tvoice_state";
        mVoiceActivity=UINT(line.back()-'0');
        mVoiceActivityUntil=GetTickCount64()+2000;
        return "ok";
    }
    if (op=="status" || op=="answer" || op=="heard" || op=="notice") {
        if (separator==std::string::npos) return "error\tmissing text";
        const auto content = FlightComputer::Wide(line.substr(separator+1));
        if (op=="notice") {
            mComputerNotice=content.substr(0,240);
            mComputerNoticeUntil=mClock+7.;
        } else if (op=="status") mComputerStatus = content;
        else ComputerLine(op=="answer"?L"Ordinateur":L"Pilote", content);
        ++mUiRevision;
        return "ok";
    }
    if (line == "instruments") return ComputerInstruments();
    if (line == "programme") return ProgrammeSnapshot();
    if (line == "vehicles") return ComputerFleet();
    if (line == "observer") {
        const auto observer=ComputerObserver();
        return observer=="null"?"error\tPosition indisponible.":"ok\t"+observer;
    }
    if (line.rfind("map ", 0) == 0) return ReadComputerMap(line.substr(4));
    if (line.rfind("survey ", 0) == 0) return SurveyTerrain(line.substr(7));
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
    if(verb=="decision"){
        std::string offer,choice;
        uint64_t revision;
        if(!(args>>offer>>revision>>choice) || !EndOf(args) || !mStory.Decide(offer,revision,choice))
            return "error\tProgramme modifié ou choix indisponible. Relis le programme.";
        ProgrammeEntered(false); // The ongoing conversation supplies its own reply.
        return ProgrammeSnapshot();
    }
    if(verb=="summon" || verb=="rover")return ComputerVehicle(args,verb);
    if(verb=="cancel" && EndOf(args) && mSurfaceFleet.Active()){
        CancelComputer("cancelled");
        return ComputerInstruments();
    }
    if(mTransfer.active || mPilotGrip.leaving || mDriver.direction)
        return "error\tAttendez la fin de l’installation ou de la descente.";
    if (mPauseOpen) return "error\tLe jeu est en pause.";
    if (!mShip.Ready()) return "error\tVaisseau indisponible.";
    const bool fromCabin=verb=="route" && CanDelegateFromCabin();
    if (mView == View::Free || (mView == View::Walk && !CabinFlight() && !fromCabin))
        return "error\tPrenez le siège du pilote. Un trajet peut aussi être confié depuis l’intérieur de la cabine, debout, à distance de la rampe.";
    auto& pilot = mComputerPilot;
    if(CabinFlight() && verb=="throttle")return "error\tadjust course instead";
    const bool rig = mShip.HasTransportRig();
    const bool parked = rig ? mTransport.phase==Phase::Parked : mComputerSettled;
    if (verb=="cancel" && EndOf(args)) {
        if(rig && mTransport.phase==Phase::Approach)TransportLandingCommand();
        CancelComputer("cancelled");
    } else if (verb=="velocity") {
        double forward,right,climb,seconds;
        if(!(args>>forward>>right>>climb>>seconds) || !EndOf(args) ||
            !(std::hypot(std::hypot(forward,right),climb)<=50. && seconds>=.1 && seconds<=5.))
            return "error\tConsigne de vitesse ou de durée hors limites.";
        if(CabinFlight() || parked || (rig && mTransport.phase!=Phase::Flight))
            return "error\tLe pilotage direct nécessite un vol en cours au poste de pilotage.";
        // Resolve local axes once. A sideways command must not turn into a circle as the nose turns.
        const auto up=SurfaceUp(mShipPos),ahead=Mission::Detail::Level(mShipForward,up,kNorth);
        pilot.End("accepted",Mode::Direct);
        pilot.velocity=ahead*forward+Cross(up,ahead)*right+up*climb;
        pilot.remaining=seconds;
    } else if (verb=="heading") {
        double course, height, speed;
        int unlock=0;
        if (!(args>>course>>height>>speed) || (!EndOf(args) && (!(args>>unlock) || !EndOf(args))) ||
            !(course>=0 && course<=360 && height>=15 && height<=1e6 && speed>=0 &&
              speed<=FlightComputer::MaxGuidedSpeed && (unlock==0 || unlock==1))) return "error\tinvalid course";
        if (parked || (rig && mTransport.phase!=Phase::Flight)) return "error\ttake off before setting course";
        if(!unlock && speed>FlightComputer::HeadingCruise)return "error\tspeed override required";
        pilot.End("tracking_course",Mode::Heading);
        pilot.heading=course; pilot.height=height; pilot.speed=speed; pilot.unlocked=unlock!=0;
    } else if (verb=="adjust") {
        double height, speed;
        int land, unlock=-1;
        if (!(args>>height>>speed>>land) || (!EndOf(args) && (!(args>>unlock) || !EndOf(args))) ||
            !(height==-1 || (height>=15 && height<=1e6)) ||
            !(speed==-1 || (speed>0 && speed<=FlightComputer::MaxGuidedSpeed)) ||
            land< -1 || land>1 || unlock< -1 || unlock>1 ||
            (height==-1 && speed==-1 && land==-1 && unlock==-1))return "error\tinvalid adjustment";
        if(pilot.mode!=Mode::Heading && pilot.mode!=Mode::Route &&
           !(pilot.mode==Mode::Departure && !pilot.route.empty()))return "error\tno active course";
        if(pilot.mode==Mode::Heading && land>=0)return "error\tarrival requires route";
        const bool unlocked=unlock<0?pilot.unlocked:unlock!=0;
        if(!unlocked && pilot.mode==Mode::Heading && speed>FlightComputer::HeadingCruise)
            return "error\tspeed override required";
        if(height>0)pilot.height=height;
        if(speed>0)pilot.speed=speed;
        if(land>=0)pilot.land=land!=0;
        pilot.unlocked=unlocked;
        pilot.outcome="adjusted";
    } else if (verb=="checklist") {
        std::string action;
        const auto step=mMission.Current();
        if(!(args>>action) || !EndOf(args) || !rig || CabinFlight() || !parked ||
            mMission.phase!=Mission::Phase::Departure || action!=Checklist[size_t(step)] ||
            (step!=Mission::Step::Passengers && step!=Mission::Step::Cabin && step!=Mission::Step::Engines))
            return "error\tÉtape indisponible sur la liste de départ actuelle.";
        if(!RequestMissionStep(step))return "error\tCette étape est déjà en cours.";
        return "ok\t{\"started\":\""+action+"\"}";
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
        if (mMission.phase==Mission::Phase::Departure) {
            if(!RequestMissionStep(Mission::Step::Clearance))return "error\tAutorisation déjà demandée.";
        } else RequestRadio();
    } else if (verb=="throttle") {
        double pct;
        if (!(args>>pct) || !EndOf(args) || !std::isfinite(pct) || pct<0 || pct>100) return "error\tpercent outside 0..100";
        if (rig && mTransport.phase!=Phase::Flight) return "error\tthrottle interlock";
        if (pilot.mode==Mode::Route || pilot.mode==Mode::Heading) return "error\tadjust course instead";
        pilot.End("throttle_set");
        mComputerServo = false;
        MoveShipThrottle(pct * FlightDynamics::ThrottleNotches / 100 - mThrottle);
    } else if ((verb=="hold" || verb=="land" || verb=="takeoff") && EndOf(args)) {
        if (verb=="hold" && rig && mTransport.phase==Phase::Approach)TransportLandingCommand();
        if (rig && mTransport.phase!=Phase::Flight && !parked) return "error\tmanoeuvre in progress";
        if (verb=="takeoff" && !parked) return "error\talready airborne";
        // A repeated launch order acknowledges the departure already in progress.
        // Only a new course or an explicit cancellation can replace its destination.
        if (verb=="takeoff" && pilot.mode==Mode::Departure) return ComputerInstruments();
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
        if (fromCabin) AttachCabinWalker(CabinLocal(mWalkFoot-mShipPos));
        pilot.End("accepted", parked?Mode::Departure:Mode::Route);
        pilot.route=std::move(points);
        pilot.land=land!=0;
        pilot.range=ComputerGuidance().range;
        mComputerLandingHandoff=false;
        mComputerApproachTime=0;
    } else return "error\tunknown or malformed flight command";
    return ComputerInstruments();
}

void D3DApp::CancelComputer(const char* reason, bool discardVoice) {
    ++mComputerEpoch;
    if(mSurfaceFleet.Active()){
        for(const auto& item:mSurfaceFleet.orders){
            if(!item.second.Uncrewed() || item.first>=mMoonCity.RoverCount())continue;
            auto r=mMoonCity.Rover(item.first);
            r.Park();
            mMoonCity.SetRover(item.first,r);
        }
        mSurfaceFleet.orders.clear();
        NotifyComputer(L"Guidage de surface interrompu.");
    }
    if (discardVoice) FinishRecording(false);
    if (mComputerPilot.mode != Mode::Manual) {
        mRawDx=mRawDy=0; // Pending look motion belongs to the guided view.
        if (mComputerLandingHandoff && mTransport.phase==Phase::Approach) TransportLandingCommand();
        if (mComputerPilot.mode==Mode::Departure && mTransport.phase==Phase::Closing) TransportLandingCommand();
        if (mComputerPilot.mode==Mode::Departure && mTransport.phase==Phase::Takeoff) {
            mTransport.SetPhase(Phase::Flight);
            mTransport.brakeToHover=true;
        }
        mThrottle=0;
        const bool hover=CabinFlight() && !mTransport.GroundLocked();
        mComputerPilot.End(reason,hover?Mode::Hold:Mode::Manual);
        ComputerLine(L"Vol",hover?L"Vol stationnaire en attendant votre retour aux commandes.":
                    L"Pilotage automatique interrompu.");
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
    if(p.body<0 && ground==0. && mComputerElevation.size()==PlanetMap::Cells){
        const auto up=Mission::Direction(p.latitude,p.longitude);
        const double axis[]={up.x,up.y,up.z};
        // A coordinate-only fix carries no surveyed elevation. Use the
        // planetary map for the distant gate, then fly by local clearance.
        ground=std::max(0.,PlanetMap::SurfaceAt(mComputerElevation,axis).elevation);
    }else if (p.body>=0) {
        const auto& c=mMoonCentres[p.body]; centre={c.x,c.y,c.z};
        const auto surface=Airless::MoonSurface(p.body);
        const Vec3d up=Mission::Direction(p.latitude,p.longitude);
        radius=surface.radius;
        ground=surface.Height({up.x,up.y,up.z});
    }
    return Mission::Resolve(site,centre,radius,ground);
}

FlightComputer::Guidance D3DApp::ComputerGuidance() const {
    const auto& p=mComputerPilot;
    const Vec3d up=SurfaceUp(mShipPos);
    const double clearance=TransportClearance();
    if(p.mode==Mode::Heading)
        return FlightComputer::HeadingTrack(p.heading,p.height,p.speed,up,clearance,
                                            SurfaceAltitude(mShipPos)-clearance,p.unlocked,p.scan);
    if(p.route.empty())return {};
    const FlightComputer::Plan plan={p.height,p.speed,p.unlocked,p.leg+1==p.route.size(),p.land};
    return FlightComputer::FlyLeg(MissionWorld(),ComputerTarget(),MoonAt(mShipPos),mShipPos,mShipVelocity,
        mShipForward,Cross(mShipUp,mShipForward),up,clearance,plan,p.scan);
}

void D3DApp::ComputerDeparture() {
    if (mTransport.phase!=Phase::Parked) return;
    if (mMission.phase==Mission::Phase::Departure) {
        const auto step=mMission.Current();
        if (step!=Mission::Step::Count && mMission.At(step)==Mission::Mark::Running) return;
        switch(step) {
        case Mission::Step::Board: return;
        case Mission::Step::Passengers:
        case Mission::Step::Cabin:
        case Mission::Step::Engines:
        case Mission::Step::Clearance: RequestMissionStep(step); return;
        case Mission::Step::Hatch:
            if (mTransport.manual[TransportEquipment::Hatch]!=0 && !MissionKey('5')) TransportToggle(TransportEquipment::Hatch);
            return;
        default: break;
        }
    }
    TransportLandingCommand();
}

bool D3DApp::SurfaceTarget(Vec3d position,double& x,double& y) const {
    Vec3d anchor,east,north,up;
    if(MoonAt(position)!=int(MoonCityBody) ||
        !CityPoint(int(MoonCityBody),0.,0.,0.,anchor,east,north,up))return false;
    const auto radial=SurfaceUp(position);
    x=Dot(radial,east)*mMoonCity.Radius();
    y=Dot(radial,north)*mMoonCity.Radius();
    return Dot(radial,up)>0. && std::hypot(x,y)<16000.;
}

void D3DApp::NotifyComputer(const std::wstring& line){
    mComputerNotice=line;
    mComputerNoticeUntil=mClock+5.;
    ComputerLine(L"Exolune",line);
}

RoverDynamics::Input D3DApp::ComputerRoverInput(double dt,RoverDynamics::Input controls){
    auto& orders=mSurfaceFleet.orders;
    auto it=orders.find(mDriver.vehicle);
    if(mDriver.direction || it==orders.end() || it->second.Uncrewed())return controls;
    auto& pilot=it->second;
    if(pilot.DriverOverride(mDriver.vehicle,controls)){
        CancelComputer("manual_control");
        return controls;
    }
    const auto& current=mMoonCity.Rover(pilot.index);
    const auto input=pilot.Advance(dt,current,0.);
    if(!pilot.Active()){
        NotifyComputer(FlightComputer::Wide(current.Name())+(pilot.blocked?
            L" arrêté devant un obstacle.":L" à l’arrêt. À vous les commandes."));
        orders.erase(it);
    }
    return input;
}

void D3DApp::AdvanceCompanion(double dt){
    using Station=ComputerSurface::Station;
    const auto station=mTransfer.active || mDriver.direction ? Station::Transfer :
        Driving()?Station::Rover:(mView==View::Walk && !CabinFlight()) || mView==View::Free || !mShip.Ready()?Station::Outside:Station::Ship;
    bool inside=false;
    const bool aboard=station==Station::Ship || (mTransfer.active && mComputerInShip)
        || (station==Station::Outside && OnShuttle(&inside) && inside);
    if(station!=mComputerStation || aboard!=mComputerInShip){
        ++mComputerEpoch;
        mComputerStation=station;
        if(station==Station::Rover || (aboard && !mComputerInShip)){
            const auto vehicle=station==Station::Rover?L" du "+FlightComputer::Wide(mMoonCity.Rover(mDriver.vehicle).Name()):
                std::wstring(mShip.Profile().model==ShipModel::Navette?L" de la V9":L"");
            NotifyComputer(L"Bienvenue à bord"+vehicle+L". Que fait-on maintenant ?");
        }else if(!aboard)mComputerNoticeUntil=0.;
        mComputerInShip=aboard;
        ++mUiRevision;
    }
    if(!mSurfaceFleet.Active())return;
    double x,y;
    if((station!=Station::Outside && station!=Station::Rover) || aboard || mView!=View::Walk ||
        !SurfaceTarget(mWalkFoot,x,y)){
        CancelComputer("station_changed");
        return;
    }
    auto& orders=mSurfaceFleet.orders;
    for(auto it=orders.begin();it!=orders.end();){
        auto& pilot=it->second;
        const auto index=it->first;
        const bool seated=mDriver.vehicle==int(index);
        if(index>=mMoonCity.RoverCount() || seated==pilot.Uncrewed()){
            CancelComputer("station_changed");
            return;
        }
        if(seated){++it;continue;} // DriveRover consumes the occupied vehicle's input.
        auto r=mMoonCity.Rover(index);
        const double separation=std::hypot(x-r.x,y-r.y);
        const bool pickup=pilot.task==ComputerSurface::Guidance::Task::Pickup;
        const auto input=pilot.Advance(dt,r,separation);
        if(pilot.Active()){
            AdvanceSurfaceRover(index,r,dt,input);
            ++it;
        }else{
            r.Park();
            mMoonCity.SetRover(index,r);
            NotifyComputer(FlightComputer::Wide(r.Name())+(pilot.blocked?L" arrêté devant un obstacle." :
                pickup && separation<12.?L" à proximité. Rejoignez le marchepied du pilote." : L" à l’arrêt."));
            it=orders.erase(it);
        }
    }
}

// The same authenticated request path serves both tool calls and local
// console buttons. Entering a different station invalidates pending orders.
bool D3DApp::FindV9Pickup(int body,V9Pickup::Pose& pose){
    if(body<0 && !SurveyPickupGround())return false;
    const auto centre=SurfaceCentre(mWalkFoot),vertical=SurfaceUp(mWalkFoot);
    const double radius=SurfaceRadius(mWalkFoot);
    const auto ahead=Mission::Detail::Level(mCamForward,vertical,kNorth);
    const auto moon=body>=0?Airless::MoonSurface(unsigned(body)):Airless::Surface{};
    Vec3d origin,east,north,localUp;
    const City* city=nullptr;
    if(CityPoint(body,0.,0.,0.,origin,east,north,localUp) && Dot(vertical,localUp)>.9999)
        city=body<0?&mCity:&mMoonCity;
    auto probe=[&](Vec3d& point){
        const auto n=Normalize(point-centre);
        const auto base=centre+n*radius;
        double height=0.;
        if(body>=0)height=moon.Height({n.x,n.y,n.z});
        else if(!mPickupSurvey.Read(base,height))return false;
        if(city){
            const double x=Dot(base-origin,east),y=Dot(base-origin,north);
            if(body<0)height=city->Grade(x,y,height);
            double street;
            if(city->StreetSurface(x,y,street))return false;
        }
        point=base+n*height;
        return std::isfinite(height);
    };
    auto occupied=[&](Vec3d point,double extent){
        if(mTwinDrawn && Length(point-mTwinPos)<extent+V9Pickup::Footprint)return true;
        for(const auto& rock:mPickupRocks){
            const auto delta=point-centre-rock.point;
            if(Length(delta-vertical*Dot(delta,vertical))<extent+rock.radius)return true;
        }
        if(!city)return false;
        const double x=Dot(point-origin,east),y=Dot(point-origin,north);
        if(city->PickupOccupied(x,y,extent))return true;
        if(body>=0)for(const auto& dome:mDomes)
            if(std::hypot(x-dome.spec[0],y-dome.spec[1])<extent+dome.spec[3])return true;
        return false;
    };
    const double belly=TransportEquipment::PadDepth-mShip.TransportDepth({0,0,1},{})-.08;
    return V9Pickup::Find(pose,mWalkFoot,vertical,ahead,belly,probe,occupied);
}

std::string D3DApp::ComputerVehicle(std::istringstream& args,const std::string& verb){
    using Task=ComputerSurface::Guidance::Task;
    if(mDriver.direction || mTransfer.active || mPilotGrip.leaving)
        return "error\tAttendez la fin de l’installation ou de la descente.";
    if(mPauseOpen || mView!=View::Walk)return "error\tCette commande demande un accès au sol.";
    std::string what;
    if(!(args>>what))return "error\tCommande incomplète.";
    std::ostringstream result;
    result<<std::setprecision(12);
    if(verb=="summon"){
        std::string place;
        if(what!="rover" && what!="shuttle")return "error\tVéhicule inconnu.";
        if(!EndOf(args) && (what!="shuttle" || !(args>>place) || !EndOf(args) ||
            (place!="terrain" && place!="pad")))return "error\tLieu de rappel inconnu.";
        if(Driving() || CabinFlight() || OnShuttle() || mSeated || mSeatBlend>0 || !mWalker.grounded)
            return "error\tSortez du véhicule et placez-vous debout sur le sol.";
        if(what=="rover"){
            if(mSurfaceFleet.Pickup())return "error\tUn rover est déjà en approche.";
            double x,y;
            if(!SurfaceTarget(mWalkFoot,x,y))return "error\tLes rovers desservent les environs de la base de la lune 1.";
            const auto index=AvailableRover(mMoonCity,mSurfaceFleet,x,y);
            if(index>=mMoonCity.RoverCount())return "error\tAucun rover stationné disponible.";
            const auto& r=mMoonCity.Rover(index);
            const auto closest=std::hypot(r.x-x,r.y-y),bearing=Bearing(r.x-x,r.y-y);
            if(closest>11.){
                mDriver.boulders.clear();
                mSurfaceFleet.orders[index].Begin(Task::Pickup,index,r,x,y,4.2);
            }
            NotifyComputer(FlightComputer::Wide(r.Name())+(closest>11.?L" en approche":L" sur place")+
                L" · "+std::to_wstring(std::lround(closest))+L" m · cap "+std::to_wstring(std::lround(bearing)%360)+L"°");
            result<<"ok\t{\"vehicle\":\""<<r.Name()<<"\",\"rover_id\":"<<(index+1)
                  <<",\"status\":\""<<(closest>11.?"en_route":"nearby")
                  <<"\",\"distance_m\":"<<closest<<",\"bearing_deg\":"<<bearing<<"}";
            return result.str();
        }
        // The unique player ship stays put until a local site is verified.
        if(V9RecallActive())return V9RecallReply();
        if(!mShip.Ready() || !mShip.HasTransportRig())return "error\tLa navette V9 n’est pas chargée dans cette partie.";
        if(mMission.Active() || mTransport.Guided() || mTransport.phase==Phase::Closing)
            return "error\tNavette indisponible pendant une mission ou une manœuvre.";
        const int body=MoonAt(mWalkFoot);
        Vec3d deck={},forward={},up={};
        double distance=1.e30;
        auto candidate=[&](Vec3d point,Vec3d nose){
            const auto range=Length(point-mWalkFoot);
            if(range>=distance || (mTwinDrawn && Length(mTwinPos-point)<20.))return;
            distance=range;
            deck=point;
            forward=nose;
            up=SurfaceUp(point);
        };
        auto berth=[&](double x,double y,double z,double yaw){
            Vec3d centre,e,n,normal;
            if(!CityPoint(body,x,y,z,centre,e,n,normal))return;
            if(body==int(MoonCityBody)){
                for(size_t i=0;i<mMoonCity.RoverCount();++i){
                    const auto& r=mMoonCity.Rover(i);
                    if(std::hypot(r.x-x,r.y-y)<12.)return;
                }
            }
            candidate(centre,e*std::cos(yaw)+n*std::sin(yaw));
        };
        // Take over the parked V9 in place. Preserve its yaw, including
        // when calling from beside the aft staircase rather than afar.
        if(body<0 && mCity.Ready()){
            for(const auto& q:mCity.ShuttleBerths())berth(q.x,q.y,q.z,q.w);
            Vec3d point,nose;
            double grid=0.;
            SpaceportPark(point,nose,grid);
            candidate(point,nose);
        }else if(body==int(MoonCityBody)){
            for(const auto& q:mMoonCity.ShuttleBerths())berth(q.x,q.y,q.z,q.w);
            // Older banks may have a dome on a vacant landing pad.
            for(const auto& pad:mDomes){
                const auto& sites=mMoonCity.ShuttleBerths();
                if(std::none_of(sites.begin(),sites.end(),[&](const XMFLOAT4& q){
                    return std::hypot(q.x-pad.spec[0],q.y-pad.spec[1])<.5;
                }))berth(pad.spec[0],pad.spec[1],pad.spec[2],pad.padYawDeg/Degrees);
            }
        }
        bool offPad=false;
        if(place=="terrain" || (place.empty() && distance>V9Pickup::AutoPad)){
            V9Pickup::Pose field;
            if(FindV9Pickup(body,field)){
                deck=field.deck;forward=field.forward;up=field.up;
                distance=Length(deck-mWalkFoot);
                offPad=true;
            }else if(place=="terrain" || distance>5000.)
                return "error\tPas de terrain sec et dégagé avec accès à la rampe près de vous. Rejoignez un espace plus plat et ouvert.";
        }
        if(distance>5000.)return "error\tAucune aire d’accueil vérifiée dans un rayon de cinq kilomètres.";
        if(distance<12.){
            const auto delta=mWalkFoot-deck;
            const auto sample=V9Cabin::Sample(Dot(delta,Cross(forward,up)),-Dot(delta,forward),
                V9Cabin::Ground+Dot(delta,up),true,0.);
            if(sample.blocked || sample.support || sample.ceiling<V9Cabin::Ground+Walker::Eye)
                return "error\tÉloignez-vous du vaisseau pour libérer la rampe.";
        }
        return RequestV9Recall(body,deck,up,forward,offPad);
    }
    int id=mDriver.vehicle+1;
    if(what=="id" && !(args>>id>>what))return "error\tIdentifiant de rover manquant.";
    if(id<=0 || size_t(id)>mMoonCity.RoverCount())return "error\tSélectionne un rover accessible ou installe-toi au volant.";
    const auto index=size_t(id-1);
    const bool remote=mDriver.vehicle!=id-1;
    double ox,oy;
    if(remote && (CabinFlight() || !SurfaceTarget(mWalkFoot,ox,oy) || (!Driving() && (OnShuttle() || !mWalker.grounded))))
        return "error\tCommande à distance disponible au sol près de la base lunaire.";
    const auto& rover=mMoonCity.Rover(index);
    if(what=="drive"){
        double power,right,seconds;
        if(!(args>>power>>right>>seconds) || !EndOf(args) ||
            !(std::abs(power)<=1 && std::abs(right)<=1 && seconds>=.1 && seconds<=5.))
            return "error\tCommande directe du rover hors limites.";
        mSurfaceFleet.orders[index].Drive(index,rover,remote,{power,-right,false},seconds);
        return ComputerFleet();
    }
    double x=rover.x,y=rover.y,cruise=0;
    if(what=="go"){
        double lat,lon;
        if(!(args>>lat>>lon>>cruise) || !EndOf(args) || !(std::abs(lat)<=90 && std::abs(lon)<=180 && cruise>=1 && cruise<=6.))
            return "error\tCoordonnées ou vitesse du rover hors limites.";
        const auto point=SurfaceCentre(mWalkFoot)+Mission::Direction(lat,lon)*mMoonCity.Radius();
        if(!SurfaceTarget(point,x,y))return "error\tDestination au-delà de la zone du rover.";
    }else if(what=="home" && EndOf(args)){
        const auto parking=mMoonCity.RoverParking(index);
        x=parking.x;y=parking.y;cruise=5.;
    }else if(what!="stop" || !EndOf(args))return "error\tCommande de rover inconnue.";
    mSurfaceFleet.orders[index].Begin(what=="stop"?Task::Stop:Task::Navigate,index,rover,x,y,cruise,remote);
    return remote?ComputerFleet():ComputerInstruments();
}

void D3DApp::ComputerQuickAction(int button){
    if(button==0){
        const auto pos=mView==View::Walk && !CabinFlight()?mWalkFoot:mView==View::Free?mCamPos:mShipPos;
        if(Length(pos)<1.){NotifyComputer(L"Position indisponible.");return;}
        const auto up=SurfaceUp(pos);
        const int body=MoonAt(pos);
        std::wostringstream info;
        info<<std::fixed<<std::setprecision(4)<<(body<0?std::wstring(L"Exolune"):L"Lune "+std::to_wstring(body+1))
            <<L" · "<<Degrees*std::asin(FlightDynamics::Clamp(up.y,-1.,1.))<<L"° · "<<Degrees*std::atan2(up.z,up.x)
            <<L"° · altitude "<<std::setprecision(1)<<SurfaceAltitude(pos)<<L" m. ";
        if(body>=0)info<<L"Sol sans atmosphère. Pesanteur "<<std::setprecision(3)<<Celestial::Moons[body].gravity<<L" m/s².";
        else{
            static constexpr const wchar_t* names[]={L"printemps",L"été",L"automne",L"hiver"};
            info<<PlanetYear::DayOfMonth(mYearDay)<<L"/"<<PlanetYear::Month(mYearDay)<<L" · "
                <<names[ComputerSurface::Quarter(mYearDay,up.y)]<<L". ";
            if(!mClimateCpu.cells.empty() && !mComputerElevation.empty()){
                const double dir[]={up.x,up.y,up.z};
                const auto terrain=PlanetMap::SurfaceAt(mComputerElevation,dir);
                float climate[Climate::Channels]={};
                Climate::At(mClimateCpu,dir,climate);
                info<<L"Moyenne annuelle au sol "<<climate[Climate::Temperature]-.0065*std::max(0.,terrain.elevation)
                    <<L" °C, "<<int(std::lround(climate[Climate::Precipitation]))<<L" mm/an.";
                info<<L" Vent dominant "<<std::hypot(climate[Climate::WindEast],climate[Climate::WindNorth])*3.6<<L" km/h.";
            }
            if(mCloudsOn && mWorldValid && Length(pos-mWorldMeasuredPos)<250.)
                info<<(mHabitat[5].w>0?L" Neige mesurée.":mHabitat[2].x>0?L" Pluie mesurée.":L" Pas de précipitations mesurées.");
        }
        ComputerLine(L"Exolune",info.str());
        return;
    }
    const auto epoch=std::to_string(++mComputerEpoch);
    std::string command=Driving()?"rover "+epoch+(button==1?" home":" stop"):
                                 "summon "+epoch+(button==1?" rover":" shuttle");
    const auto result=ComputerRequest(command);
    if(result.rfind("error\t",0)==0)ComputerLine(L"Exolune",FlightComputer::Wide(result.substr(6)));
    else if(Driving())NotifyComputer(FlightComputer::Wide(mMoonCity.Rover(mDriver.vehicle).Name())+
        (button==1?L" en retour vers sa place de départ.":L" en cours de freinage."));
}

void D3DApp::AdvanceComputer(double dt) {
    if(V9RecallActive())AdvanceV9Recall(dt);
    AdvanceCompanion(dt);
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
        mVoiceActivityUntil=0;
        FinishRecording(false);
        // Local surface buttons work even if Python setup fails during a pickup.
        // A route already acknowledged by the ship runs independently of the dialogue.
        if(mSurfaceFleet.Active() || mComputerAmbient || !p.route.empty())++mComputerEpoch;
        else CancelComputer("service_disconnected");
        if(mComputerAmbient && mComputerOpen)StartComputer(false);
        else mComputerStatus=L"Service arrêté. Inser pour fermer puis reconnecter.";
        ++mUiRevision;
    }
    if (mView==View::Free || (mView==View::Walk && !CabinFlight()) || !mShip.Ready()) return;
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
    if(p.mode==Mode::Direct){
        p.remaining-=dt;
        if(p.remaining<=0)p.End("accepted",Mode::Hold);
        else {
            mComputerVelocity=p.velocity;
            return;
        }
    }
    if (p.mode==Mode::Hold) {
        mThrottle=0;
        if (speed<.25 && p.outcome=="accepted") p.outcome="holding";
        return;
    }
    if (p.mode==Mode::Route || p.mode==Mode::Heading) {
        const auto guide=ComputerGuidance();
        p.range=guide.range;
        mComputerVelocity=guide.velocity;
        // Keep the last complete survey for instrument queries while the
        // next asynchronous contact frame is in flight.
        p.requestedScan={};
        if(clearance<FlightContact::MaximumHeight && !guide.reached){
            // Exolune reads the next scan from the GPU contact corridor.
            // Airless bodies expose the same physical surface on the CPU.
            const int moon=MoonAt(mShipPos);
            auto& survey=moon>=0?p.scan:p.requestedScan;
            survey.Aim(up,SurfaceRadius(mShipPos),mShipVelocity,guide.velocity,guide.trackRemaining);
            if(moon>=0 && survey.points[0].distance>0.){
                const auto surface=Airless::MoonSurface(moon);
                for(auto& q:survey.points)q.elevation=surface.Height({q.up.x,q.up.y,q.up.z});
                survey.valid=true;
            }
            if(survey.points[0].distance==0.)p.scan={};
        }else p.scan={};
        if (guide.reached) {
            if (p.leg+1<p.route.size()) { ++p.leg; p.outcome="next_waypoint"; p.range=ComputerGuidance().range; }
            else if (p.land) { p.mode=Mode::Landing; p.outcome="approaching"; }
            else { p.End("arrived",Mode::Hold); ComputerLine(L"Vol",L"Dernière étape atteinte. Stationnaire."); }
        }
    }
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
