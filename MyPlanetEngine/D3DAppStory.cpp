// Exolune's adapter from the running world to authored programmes.
#include "D3DApp.h"
#include "GpuHelpers.h"
#include <fstream>
#include <iomanip>
#include <shlobj.h>

namespace {
using FlightComputer::Wide;

bool Checkpoint(const std::wstring& path,const std::string& value){
    const auto temp=path+L"."+std::to_wstring(GetCurrentProcessId())+L".tmp";
    std::ofstream out(temp.c_str(),std::ios::binary);
    out<<value<<"\n";
    out.close();
    if(out && MoveFileExW(temp.c_str(),path.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH))return true;
    DeleteFileW(temp.c_str());
    return false;
}
}

Story::Script D3DApp::ReadProgramme(const std::string& id) const {
    if(!Story::Identifier(id))throw std::runtime_error("invalid id");
    const auto file=FindAbove(L"gameplay\\stories\\"+Wide(id)+L".story");
    std::ifstream in(file.c_str(),std::ios::binary);
    if(!in)throw std::runtime_error("file missing");
    auto script=Story::Read(in,{"transport_ready","departed","beyond_atmosphere","salute_seen","routes_split","landed","delivered"},
                               {"accept","defer","decline"});
    if(script.id!=id || !Mission::Find(Wide(script.route)))throw std::runtime_error("unknown programme or route");
    return script;
}

void D3DApp::BeginProgramme(const TestView& row){
    if(mStory.Active()){
        mComputerInbox.erase(std::remove_if(mComputerInbox.begin(),mComputerInbox.end(),
            [](const std::string& op){return op.rfind("announcement\t",0)==0;}),mComputerInbox.end());
        if(mComputerLink.Running())mComputerInbox.push_back("silence");
        mComputerNoticeUntil=0;
        ++mUiRevision;
    }
    mStory.stage.clear();
    mStoryRoute=nullptr;
    mStorySave.clear();
    mStorySaved.clear();
    mStoryPending=false;
    mEncounter={};
    if(row.programme.empty())return;
    try{
        auto script=ReadProgramme(row.programme);
        const auto* route=Mission::Find(Wide(script.route));
        if(!route || script.id!=row.programme || (row.mission && std::wstring(row.mission->id)!=route->id))
            throw std::runtime_error("unknown or conflicting route");
        std::string saved=row.checkpoint;
        if(!row.storyScene.empty()){
            if(!script.scenes.count(row.storyScene))throw std::runtime_error("unknown review scene");
        }else{
            const auto directory=FlightComputer::DataDirectory();
            if(!directory.empty()){
                SHCreateDirectoryExW(nullptr,directory.c_str(),nullptr);
                mStorySave=directory+L"\\programme-"+std::to_wstring(mSettings.seed)+L"-"+Wide(script.id)+L".txt";
                if(row.storyResume)std::getline(std::ifstream(mStorySave.c_str()),saved);
            }
        }
        mStory.Begin(std::move(script),saved);
        if(!row.storyScene.empty())mStory.stage=row.storyScene;
        mStoryRoute=route;
        const auto boarding=Gameplay::SequenceId::ShuttleBoarding;
        if(!mGameplay.Active(boarding))mCharacters.ResetSequence(boarding);
        mStoryPending=true;
        mStoryAt=mClock+.8;
    } catch(const std::exception& e){
        mComputerNotice=L"Programme indisponible · Inser";
        mComputerNoticeUntil=mClock+12;
        ComputerLine(L"Programme",Wide(e.what()));
    }
}

bool D3DApp::ProgrammeQueue() const {
    return mStory.Active() && !mMission.Active() && !mStory.Current().terminal &&
        mStoryRoute->origin.air && mCharacters.HasSequence(Gameplay::SequenceId::ShuttleBoarding) &&
        AtTransportPad(mStoryRoute->origin);
}

std::string D3DApp::ProgrammeObjective() const {
    auto goal=mStory.Current().objective;
    if(!mStory.Listens("transport_ready"))return goal;
    if(!mCharacters.HasSequence(Gameplay::SequenceId::ShuttleBoarding) && mStoryRoute->origin.air)
        return "Les passagers de cette ville sont indisponibles. Vérifie la banque de personnages.";
    if(!AtTransportPad(mStoryRoute->origin))return "Ramène la V9 sur "+std::string(mStoryRoute->origin.name)+
        " et ouvre la passerelle avant l’embarquement.";
    if(!mTransport.CanWalk())return "Ouvre la passerelle avec 5 pour permettre à l’équipe de monter.";
    if(mView==View::Walk){
        const auto delta=mShipPos-mCamPos,up=Normalize(mCamPos);
        const auto north=Mission::Detail::Level(kNorth,up,{1,0,0});
        const auto bearing=std::fmod(360.+180./Mission::Pi*std::atan2(Dot(delta,Cross(up,north)),Dot(delta,north)),360.);
        if(Length(delta)>10)goal+=" V9 à "+std::to_string(int(Length(delta)+.5))+" m, cap "+
            std::to_string(int(bearing+.5)%360)+"° à vol d’oiseau.";
    }
    return goal;
}

std::string D3DApp::ProgrammeSnapshot() const {
    if(!mStory.Active())return "ok\t{\"active\":false}";
    const auto& scene=mStory.Current();
    std::ostringstream s;
    s<<"ok\t{\"active\":true,\"id\":"<<std::quoted(mStory.script.id)<<",\"revision\":"<<mStory.revision
     <<",\"title\":"<<std::quoted(mStory.script.title)<<",\"stage\":"<<std::quoted(mStory.stage)
     <<",\"briefing\":"<<std::quoted(scene.line)<<",\"objective\":"<<std::quoted(ProgrammeObjective())
     <<",\"choices\":[";
    for(size_t i=0;i<scene.choices.size();++i)s<<(i?",":"")<<std::quoted(scene.choices[i].id);
    s<<"]";
    if(ProgrammeQueue())
        s<<",\"passengers_waiting\":"<<mCharacters.SequenceState(Gameplay::SequenceId::ShuttleBoarding).passengers;
    if(mMission.Active())s<<",\"passengers_total\":"<<mMission.seats<<",\"passengers_aboard\":"<<mMission.aboard;
    if(mEncounter.active){
        const auto delta=mEncounter.At(mShipPos).position-mShipPos;
        s<<",\"traffic\":{\"vehicle\":\"V9\",\"destination\":\"deuxième lune\",\"distance_m\":"<<Length(delta)
         <<",\"bearing_deg\":"<<std::atan2(Dot(delta,Cross(mShipUp,mShipForward)),Dot(delta,mShipForward))*180/Mission::Pi
         <<",\"separating\":"<<(mEncounter.age>=ShuttleEncounter::Split?"true":"false")<<"}";
    }
    s<<",\"observer\":"<<ComputerObserver()<<"}";
    return s.str();
}

void D3DApp::ProgrammeEntered(bool speak){
    mStoryPending=false;
    if(mStory.Listens("salute_seen") && mMission.phase==Mission::Phase::Enroute && mMoonCentres.size()>1){
        const auto& moon=mMoonCentres[1];
        mEncounter.Begin(mShipForward,mShipUp,Vec3d{moon.x,moon.y,moon.z}-mShipPos);
    }
    const auto& scene=mStory.Current();
    mComputerNotice=Wide(scene.notice);
    mComputerNoticeUntil=mClock+12;
    ComputerLine(Wide(mStory.script.title),Wide(scene.line));
    if(!scene.terminal && scene.choices.empty())ComputerLine(L"Objectif",Wide(ProgrammeObjective()));
    if(!mStorySave.empty() && mStorySaved!=mStory.Save()){
        if(Checkpoint(mStorySave,mStory.Save()))mStorySaved=mStory.Save();
        else ComputerLine(L"Programme",L"Impossible d’enregistrer la reprise de cette journée.");
    }
    if(speak && mSettings.audioMaster>0 && !mSettings.Automated() && mCine.empty() && !mFlightTake.Connected()){
        StartComputer(true);
        if(mComputerLink.Running() && !mComputerRecording)mComputerInbox.push_back("announcement\t"+scene.line);
    }
}

void D3DApp::AdvanceProgramme(double dt){
    if(mStoryPending && (mStartWalking || mClock<mStoryAt))return;
    if(mStory.Listens("transport_ready") && TryStartTransport(*mStoryRoute)){
        mStory.Observe("transport_ready");
        ProgrammeEntered(true);
        return;
    }
    if(mStoryPending){ProgrammeEntered(true);return;}
    if(mMission.phase!=Mission::Phase::Enroute)mEncounter={};
    if(mStory.Current().terminal)return;
    if(!mMission.Active() || wcscmp(mMission.definition->id,mStoryRoute->id)!=0)return;
    // Passing traffic cannot delay touchdown or unloading.
    using Phase=Mission::Phase;
    bool changed=false;
    if(mMission.phase==Phase::Complete){
        changed=mStory.Observe("delivered");
        if(changed && mStory.Current().terminal)mMission.Stop();
    }else if(mMission.phase==Phase::Arrived)changed=mStory.Observe("landed");
    else if(mMission.phase==Phase::Enroute){
        changed=mStory.Observe("departed");
        if(!changed && Length(mShipPos)>PlanetRadius+100000.)
            changed=mStory.Observe("beyond_atmosphere");
        if(!changed && mEncounter.active){
            const auto target=mEncounter.At(mShipPos).position-mCamPos;
            const bool looking=mTwinDrawn && !mComputerOpen && (mView==View::Cockpit || mView==View::Chase || CabinFlight())
                && ShuttleEncounter::InFrame(target,mCamForward,mCamUp,std::tan(ViewFov()*Mission::Pi/360.),
                                             double(mClientWidth)/std::max(1u,mClientHeight));
            mEncounter.Advance(dt,looking);
            if(mEncounter.age>=ShuttleEncounter::Split && mStory.Listens("routes_split")){
                const auto& moon=mMoonCentres[1];
                const Vec3d course=Vec3d{moon.x,moon.y,moon.z}-mShipPos;
                if(Length(course)>0)mEncounter.outbound=Normalize(course);
                changed=mStory.Observe("routes_split");
            }
            else if(mEncounter.SawWave())changed=mStory.Observe("salute_seen");
        }
    }
    if(changed)ProgrammeEntered(true);
}

bool D3DApp::ProgrammeAutopilotAvailable() const{
    return mStory.Active() && (mMission.phase==Mission::Phase::Departure || mMission.phase==Mission::Phase::Enroute)
        && (mView==View::Cockpit || mView==View::Chase || CabinFlight()) && !mTransfer.active;
}

void D3DApp::ProgrammeButton(size_t index){
    if(!mStory.Active() || mComputerRecording)return;
    const auto& choices=mStory.Current().choices;
    if(!choices.empty()){
        // A suggested reply enters the same conversation as free text.
        if(index<choices.size())SendComputerTurn(Wide(choices[index].label));
    }else if(index==0){
        ComputerLine(Wide(mStory.script.title),Wide(ProgrammeObjective()));
    }else if(index==1 && ProgrammeAutopilotAvailable()){
        // Reuse the same pilot and all flight interlocks as an explicit voice request.
        const auto place=MissionPlace(mMissionPads[1]);
        std::ostringstream request;
        request<<std::setprecision(16)<<"route "<<++mComputerEpoch<<" 1 1 "<<place.body<<" "
               <<std::asin(place.up.y)*180./Mission::Pi<<" "<<std::atan2(place.up.z,place.up.x)*180./Mission::Pi
               <<" "<<Length(place.point-place.centre)-place.radius;
        const auto result=ComputerRequest(request.str());
        ComputerLine(L"Exolune",result.rfind("ok\t",0)==0?L"Guidage engagé vers la destination du vol, atterrissage inclus.":
                     L"Guidage indisponible pour le moment.");
    }
}
