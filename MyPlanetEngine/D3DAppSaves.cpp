// Manual slots are independent from the companion's automatic story checkpoint.
// Re-enter the running simulation only after the whole record has been validated.
#include "D3DApp.h"
#include "CelestialSystem.h"
#include "../gameplay/SaveGame.h"
#include <fstream>
#include <shlobj.h>

namespace {
using SaveGame::Snapshot;
using SaveGame::Location;
using SaveGame::Vector;
using Equipment=TransportEquipment;

std::wstring SlotPath(const std::wstring& directory,uint32_t seed,int slot){
    const auto world=std::to_wstring(seed);
    return directory+(slot==0?L"\\programme-"+world+L"-releve.txt":
                L"\\partie-"+world+L"-"+std::to_wstring(slot)+L".sav");
}

uint64_t Stamp(const WIN32_FILE_ATTRIBUTE_DATA& file){
    return (uint64_t(file.ftLastWriteTime.dwHighDateTime)<<32)|file.ftLastWriteTime.dwLowDateTime;
}

std::wstring LocalDate(FILETIME time){
    FILETIME local{};
    SYSTEMTIME when{};
    if(!FileTimeToLocalFileTime(&time,&local) || !FileTimeToSystemTime(&local,&when))return {};
    wchar_t result[32]{};
    swprintf_s(result,L"%02u/%02u/%04u  %02u:%02u",when.wDay,when.wMonth,when.wYear,when.wHour,when.wMinute);
    return result;
}

bool StoreSlot(const std::wstring& path,const std::string& data,uint64_t expected){
    if(data.empty() || data.size()>SaveGame::MaxBytes)return false;
    const auto tmp=path+L"."+std::to_wstring(GetCurrentProcessId())+L"."+std::to_wstring(GetTickCount64())+L".tmp";
    HANDLE file=CreateFileW(tmp.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    if(file==INVALID_HANDLE_VALUE)return false;
    DWORD count=0;
    const bool ready=WriteFile(file,data.data(),DWORD(data.size()),&count,nullptr) &&
                     count==data.size() && FlushFileBuffers(file);
    CloseHandle(file);
    // A second running game may have filled the previously empty slot.
    WIN32_FILE_ATTRIBUTE_DATA current{};
    const bool replace=expected && GetFileAttributesExW(path.c_str(),GetFileExInfoStandard,&current) &&
                       Stamp(current)==expected;
    if(ready && (!expected || replace) && MoveFileExW(tmp.c_str(),path.c_str(),
            MOVEFILE_WRITE_THROUGH|(replace?MOVEFILE_REPLACE_EXISTING:0)))return true;
    DeleteFileW(tmp.c_str());
    return false;
}

Vector Copy(Vec3d v){return {v.x,v.y,v.z};}
Vec3d World(Vector v){return {v.x,v.y,v.z};}
double Height(const Location& location){
    const double radius=location.body<0?Celestial::PlanetRadius*1000.:Celestial::Moons[location.body].radius;
    return std::sqrt(location.offset.squared())-radius;
}
// Reject impossible grounded locations on both paths, before replacing a
// previous record or leaving the current game. Body indices are validated first.
bool PlausibleHeight(const Snapshot& save){
    if(!save.checkpoint.empty())return true;
    const double h=Height(save.ship);
    return h>=-50000 && (!save.parked || h<=50000) &&
           (!save.walking || std::abs(Height(save.foot))<=50000);
}

bool ReadSlot(const std::wstring& file,uint32_t seed,int index,const Story::Script& script,
              Snapshot& save,std::wstring& detail){
    std::ifstream input(file.c_str(),std::ios::binary);
    char bytes[SaveGame::MaxBytes+1];
    if(!input || input.read(bytes,sizeof(bytes)) || !input.eof() || input.gcount()<=0)return false;
    const std::string data(bytes,size_t(input.gcount()));
    if(!index){
        save.checkpoint=data.substr(0,data.find_last_not_of("\r\n")+1);
        if(save.checkpoint.empty())return false;
    }else if(!SaveGame::Read(data,seed,unsigned(Celestial::Moons.size()),save))return false;
    if(!save.checkpoint.empty()){
        if(script.id.empty())return false;
        Story::Run run;
        run.Begin(script,save.checkpoint);
        // Story::Begin normally falls back to the first scene for an invalid
        // checkpoint. Loading a named save must instead report the mismatch.
        if(run.Save()!=save.checkpoint)return false;
        detail=FlightComputer::Wide(run.Current().notice);
        return true;
    }
    const auto& here=save.walking?save.foot:save.ship;
    if(!PlausibleHeight(save))return false;
    detail=here.body<0?L"Exolune":L"Lune "+std::to_wstring(here.body+1);
    const auto h=Height(here);
    detail+=L"   ·   "+std::to_wstring(std::llround(h>=10000?h/1000:h))+(h>=10000?L" km":L" m");
    return true;
}
}

void D3DApp::ScanSaves(){
    const auto directory=FlightComputer::DataDirectory();
    Story::Script script;
    try{script=ReadProgramme("releve");}catch(const std::exception&){/* Free-play slots remain usable. */}
    for(int i=0;i<4;++i){
        auto& slot=mSaveSlots[i];
        slot={};
        if(directory.empty())continue;
        const auto path=SlotPath(directory,mSettings.seed,i);
        WIN32_FILE_ATTRIBUTE_DATA file{};
        if(!GetFileAttributesExW(path.c_str(),GetFileExInfoStandard,&file))continue;
        slot.stamp=Stamp(file);
        slot.occupied=true;
        slot.date=LocalDate(file.ftLastWriteTime);
        Snapshot save;
        if(!ReadSlot(path,mSettings.seed,i,script,save,slot.detail)){
            slot.title=L"Sauvegarde illisible";
            slot.detail=L"Fichier endommagé ou incompatible";
            continue;
        }
        slot.available=mShip.Ready() && mShip.HasTransportRig();
        slot.title=!save.checkpoint.empty()?L"La relève":
                   save.walking?L"Jeu libre · À pied":save.parked?L"Jeu libre · V9 posée":L"Jeu libre · En vol";
        if(!slot.available)slot.detail=L"Cette partie requiert la V9";
    }
}

std::wstring D3DApp::SaveHint() const {
    if(mStory.Active())return L"La relève reprend chez vous, au dernier point sûr.";
    if(mMission.Active())return L"Les missions de test n’ont pas de point de reprise.";
    if(mView==View::Free || !mShip.Ready() || !mShip.HasTransportRig())
        return L"Entrez en jeu à pied ou à bord de la V9.";
    if(Driving())return L"Descendez du rover avant de sauvegarder.";
    if(mTransfer.active || V9RecallActive() || mStartWalking || mTransport.phase==Equipment::Phase::Closing ||
       mTransport.Guided())return L"Attendez la fin de la manœuvre.";
    if(mView==View::Walk){
        if(!mWalker.grounded || OnShuttle() || !mTransport.GroundLocked())
            return L"Rejoignez le sol ou le siège pilote de la V9.";
        return L"Reprise debout, à votre emplacement actuel.";
    }
    return mTransport.GroundLocked()?L"Reprise à bord de la V9, au stationnement.":
                                   L"Reprise en vol à la vitesse actuelle, en pilotage manuel.";
}

bool D3DApp::StoreGame(int index,std::wstring& message){
    if(index<1 || index>3)return false;
    Snapshot save;
    if(mStory.Active()){
        save.checkpoint=mStory.Save();
    }else{
        save.walking=mView==View::Walk;
        save.parked=mTransport.phase==Equipment::Phase::Parked;
        if(mMission.Active() || mView==View::Free || !mShip.Ready() || !mShip.HasTransportRig() ||
           Driving() || mTransfer.active || V9RecallActive() || mStartWalking ||
           (!save.parked && mTransport.phase!=Equipment::Phase::Flight) ||
           (save.walking && (!mWalker.grounded || OnShuttle() || !save.parked))){
            message=SaveHint();
            return false;
        }
        const auto location=[&](Vec3d p){return Location{MoonAt(p),Copy(p-SurfaceCentre(p))};};
        save.ship=location(mShipPos);
        save.forward=Copy(mShipForward);
        save.up=Copy(mShipUp);
        save.speed=Copy(mShipVelocity);
        save.throttle=mThrottle;
        save.holding=mFlightPilot.holding;
        save.precisionHover=mTransport.precisionHover;
        const auto actuator=[&](Equipment::Part p){
            return SaveGame::Actuator{mTransport.position[p],mTransport.manual[p]};
        };
        save.hatch=actuator(Equipment::Hatch);
        save.gear=actuator(Equipment::Gear);
        save.wings=actuator(Equipment::Wings);
        save.brake=actuator(Equipment::Brake);
        save.camera=mView==View::Chase?1:mView==View::Bare?2:0;
        save.helmet=mHelmetWorn;
        if(save.walking){
            save.foot=location(mWalkFoot);
            save.look=Copy(mCamForward);
        }
        save.sun=Copy(mSunDir);
        save.day=mYearDay;
        save.weather=mWeatherTime;
        save.wind=mWindTime;
        save.rate=mWeatherRate;
        save.orbitalSun=mOrbitalSun;
        save.fixedDate=mFixedDate;
        save.weatherPaused=mWeatherPaused;
    }
    const auto data=SaveGame::Write(save,mSettings.seed,unsigned(Celestial::Moons.size()));
    if(data.empty() || !PlausibleHeight(save)){
        message=L"Position instable. Réessayez après la manœuvre.";
        return false;
    }
    const auto directory=FlightComputer::DataDirectory();
    if(!directory.empty()){
        SHCreateDirectoryExW(nullptr,directory.c_str(),nullptr);
        if(StoreSlot(SlotPath(directory,mSettings.seed,index),data,mSaveSlots[index].stamp)){
            ScanSaves();
            message=L"Partie sauvegardée.";
            return true;
        }
    }
    ScanSaves();
    message=L"Écriture impossible. Vérifiez le dossier et l’emplacement.";
    return false;
}

bool D3DApp::LoadGame(int index,std::wstring& message){
    if(index<0 || index>3)return false;
    const auto directory=FlightComputer::DataDirectory();
    const auto path=SlotPath(directory,mSettings.seed,index);
    Story::Script script;
    try{script=ReadProgramme("releve");}catch(const std::exception&){}
    Snapshot save;
    std::wstring detail;
    WIN32_FILE_ATTRIBUTE_DATA file{};
    if(directory.empty() || !mSaveSlots[index].available ||
       !GetFileAttributesExW(path.c_str(),GetFileExInfoStandard,&file) || Stamp(file)!=mSaveSlots[index].stamp ||
       !ReadSlot(path,mSettings.seed,index,script,save,detail)){
        ScanSaves();
        message=L"Sauvegarde indisponible ou modifiée.";
        return false;
    }
    if(!save.checkpoint.empty()){
        if(!GameStart(L"home")){
            message=L"Départ indisponible. Vérifiez gameplay/starts.txt.";
            return false;
        }
        StartDay(save.checkpoint);
        // A manual bookmark must not replace the automatic checkpoint merely
        // by opening it. ProgrammeEntered will save the next change of stage.
        if(mStory.Active())mStorySaved=save.checkpoint;
        return true;
    }

    // Use normal world entry to cancel old guidance and invalidate terrain probes.
    // The final pose is restored after the moon frame has caught up to the saved sky.
    TestView row{};
    row.label=L"Jeu libre";
    row.fixedLocation=true;
    row.walk=save.walking;
    row.cockpit=!save.walking;
    const auto& here=save.walking?save.foot:save.ship;
    const auto vertical=Normalize(World(here.offset));
    row.latitude=std::asin(vertical.y)*180./XM_PI;
    row.longitude=std::atan2(vertical.z,vertical.x)*180./XM_PI;
    row.altitude=here.body<0?Height(here):0.;
    row.moon=here.body;
    EnterWorld(row);
    mWeatherTime=save.weather;
    mWindTime=save.wind;
    mWeatherRate=save.rate;
    mWeatherPaused=save.weatherPaused;
    mSunDir=World(save.sun);
    mYearDay=save.day;
    mOrbitalSun=save.orbitalSun;
    mFixedDate=save.fixedDate;
    mCameraBody=-1;
    UpdateCelestialFrame();
    const auto position=[&](const Location& p){
        if(p.body<0)return World(p.offset);
        const auto centre=mMoonCentres[p.body];
        return Vec3d{centre.x,centre.y,centre.z}+World(p.offset);
    };
    const auto forward=World(save.forward),up=World(save.up),ship=position(save.ship);
    if(save.parked){
        const auto ground=ship-up*Equipment::PadDepth;
        ParkTransport(ground,up,forward,false);
        mTransportGround=SurfaceAltitude(ground);
        mTransportGroundKnown=true;
        if(!save.walking)mGroundHeight=mTransportGround;
    }else{
        mShipPos=mPrevShipPos=ship;
        mShipForward=mPrevShipForward=forward;
        mShipUp=mPrevShipUp=up;
        mShipVelocity=World(save.speed);
        mThrottle=save.throttle;
        mFlightPilot.holding=save.holding;
        mFlightPilot.heldNotch=save.throttle;
        mTransport.precisionHover=save.precisionHover;
        mTransport.initialized=true;
    }
    const auto restore=[&](Equipment::Part p,SaveGame::Actuator a){
        mTransport.position[p]=a.position;
        mTransport.manual[p]=a.manual;
    };
    restore(Equipment::Hatch,save.hatch);
    restore(Equipment::Gear,save.gear);
    restore(Equipment::Wings,save.wings);
    restore(Equipment::Brake,save.brake);
    mHelmetWorn=save.helmet;
    if(save.walking){
        // ToggleWalking re-samples the actual floor beneath the standing eye.
        mCamPos=position(save.foot)+vertical*Walker::Eye;
        mCamForward=World(save.look);
        mCamUp=vertical;
    }else{
        const View view=save.camera==1?View::Chase:save.camera==2?View::Bare:View::Cockpit;
        if(mView!=view)SetView(view);
        mChaseOffset=mShipForward*(-15.)+mShipUp*6.5;
        UpdateShipCamera(0);
    }
    mHistoryValid=mTerrainHistoryValid=mCloudHistoryValid=false;
    return true;
}
