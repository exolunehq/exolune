// The menu owns navigation. Mission rules and coordinates stay in gameplay/.
#include "D3DApp.h"
#include "GpuHelpers.h"
#include <algorithm>

const D3DApp::TestView* D3DApp::GameStart(const wchar_t* name) const {
    for(const auto& row:mStarts)if(row.label==name)return &row;
    return nullptr;
}

void D3DApp::TitleCamera() {
    // Aim off the planet's centre. Keep the limb on the right at any aspect ratio.
    mCameraMode=CameraMode::Free;
    PlaceCamera(-.5,-18.225,90,0,7700000);
    const Vec3d radial=Normalize(mCamPos);
    const Vec3d north=Normalize(kNorth-radial*Dot(kNorth,radial));
    const Vec3d right=Normalize(Cross(north,radial*(-1)));
    const double aspect=double(mClientWidth)/mClientHeight;
    mCamForward=Normalize(radial*(-1)-right*std::min(.66,.249*aspect)+north*.07);
    mCamUp=north;
    FlightFrame::Orthonormalize(mCamForward,mCamUp);
    mSunDir=Normalize(north*.73-right*.68-radial*.17);
    mOrbitalSun=false;
    mDiagnosticView=0;
    mTestShower=false;
    mTestLabel.clear();
    mHistoryValid=mTerrainHistoryValid=mCloudHistoryValid=false;
    ++mTeleportGen;
}

void D3DApp::OpenTitle() {
    mAtTitle=true;
    mStartWalking=mStartSeated=false;
    mRecall={};
    mTransfer={};
    mVoiceActivityUntil=0;
    SetView(View::Free);
    mMission.Stop();
    BeginProgramme(TestView{});
    mGameplay.Stop(Gameplay::SequenceId::ShuttleBoarding);
    mGameplay.Stop(Gameplay::SequenceId::ShuttleDisembark);
    if(mComputerLink.Running())mComputerInbox.push_back("silence");
    if(mTestsWnd)ShowWindow(mTestsWnd,SW_HIDE);
    TitleCamera();
    SetPauseMenu(true);
    SetWindowTextW(mhMainWnd,L"Exolune");
}

void D3DApp::EnterWorld(const TestView& row) {
    mStartWalking=mStartSeated=false;
    mRecall={};
    SetView(View::Free);
    mCameraMode=CameraMode::Free;
    mHelmetWorn=false;
    mComputerLines.clear();
    mComputerInput.clear();
    mVoiceActivityUntil=0;
    mComputerNoticeUntil=mTransportNoticeUntil=mDomeNoticeUntil=mWalkNoticeUntil=mMissionFarUntil=0;
    if(mComputerLink.Running())mComputerInbox.push_back("silence");
    mGameplay.Stop(Gameplay::SequenceId::ShuttleBoarding);
    mGameplay.Stop(Gameplay::SequenceId::ShuttleDisembark);
    if(row.keepShip)mTransportGroundKnown=false;
    ApplyView(row);
    if(!mFullscreen){
        if(!mTestsWnd)CreateTestsWindow();
        else ShowWindow(mTestsWnd,SW_SHOWNOACTIVATE);
    }
}

void D3DApp::StartDay(const std::string& checkpoint) {
    const auto* start=GameStart(L"home");
    if(!start){mMenuMessage=L"Départ indisponible. Vérifiez gameplay/starts.txt.";return;}
    TestView row=*start;
    row.programme="releve";
    row.checkpoint=checkpoint;
    EnterWorld(row);
}

void D3DApp::ShowMenu(MenuScreen screen,int preferred) {
    using A=MenuAction;
    using S=MenuScreen;
    mScreen=screen;
    mMenuHover=mMenuPressed=mMenuFocus=-1;
    mMenuMessage.clear();
    auto& rows=mMenuChoices;
    rows.clear();
    ++mUiRevision;
    auto add=[&](A a,const std::wstring& name,const std::wstring& label,
                 const std::wstring& heading,const std::wstring& desc,int slot=-1,const std::wstring& sub=L"") {
        rows.push_back({a,name,sub,label,heading,desc,slot});
    };
    if(screen==S::Home || screen==S::Load || screen==S::Save)ScanSaves();
    if(screen==S::Home) {
        int last=-1;
        for(int i=0;i<4;i++)if(mSaveSlots[i].available &&
            (last<0 || mSaveSlots[i].stamp>mSaveSlots[last].stamp))last=i;
        if(last>=0){
            const auto& save=mSaveSlots[last];
            add(A::Continue,L"Continuer",L"DERNIÈRE PARTIE",save.title,save.detail+L"\n"+save.date,last);
        }
        add(A::NewDay,L"Nouvelle mission",L"MISSION   /   01",L"La relève",
            L"Chez vous, la montre s’allume. Huit personnes attendent à l’aire 43. À vous de les conduire jusqu’à la station lunaire.");
        add(A::Free,L"Jeu libre",L"EXPLORATION",L"À votre rythme",
            L"Partez à pied, prenez les commandes au spatioport ou découvrez Exolune depuis l’espace.");
    }
    if(screen==S::Pause) {
        const auto place=Driving()?L"Rover lunaire":CabinFlight()?L"Cabine de la V9":
                         mView==View::Walk?L"À pied":mView==View::Free?L"Caméra libre":L"Aux commandes";
        add(A::Resume,L"Reprendre",L"EN PAUSE",mStory.Active()?FlightComputer::Wide(mStory.script.title):place,
            mStory.Active()?FlightComputer::Wide(ProgrammeObjective()):L"Votre partie est en pause.");
        if(mShip.HasTransportRig())add(A::Save,L"Sauvegarder",L"PARTIE EN COURS",L"Sauvegarder",SaveHint());
    }
    if(screen==S::Home || screen==S::Pause){
        if(mShip.HasTransportRig())add(A::Load,L"Charger",L"SAUVEGARDES",L"Vos parties",
            L"Retrouvez une partie enregistrée ou le point de reprise de votre mission.");
        add(A::Controls,L"Commandes",L"CLAVIER ET SOURIS",L"Commandes",
            L"Consultez les raccourcis à pied, en vol ou au volant du rover.");
        if(screen==S::Pause && mShip.HasTransportRig())add(A::Home,L"Menu principal",L"PARTIE EN COURS",L"Retour à l’accueil",
            L"Sauvegardez votre progression avant de quitter la partie.");
        add(A::Exit,L"Quitter le jeu",L"EXOLUNE",L"Quitter le jeu",L"Fermer Exolune et revenir au bureau.");
    } else if(screen==S::Free) {
        add(A::Walk,L"À la maison",L"À PIED   /   EXOLUNE",L"À flanc de colline",
            L"Commencez chez vous. Descendez en ville à pied ou appelez votre navette.");
        add(A::Port,L"Au spatioport",L"NAVETTE V9   /   AIRE 43",L"Prêt au départ",
            L"Installez-vous aux commandes de la navette, sur son aire de décollage.");
        add(A::Orbit,L"En orbite",L"NAVETTE V9   /   650 KM",L"Au-dessus d’Exolune",
            L"Prenez les commandes en plein vol, face à la courbure de la planète.");
    } else if(screen==S::Load || screen==S::Save){
        for(int i=screen==S::Load?0:1;i<=3;i++){
            const auto& s=mSaveSlots[i];
            const std::wstring num=i?L"EMPLACEMENT   0"+std::to_wstring(i):L"REPRISE AUTOMATIQUE";
            const std::wstring title=s.available?s.title:s.occupied?L"Sauvegarde illisible":L"Emplacement libre";
            add(A::ChooseSlot,title,num,title,screen==S::Save?SaveHint():
                s.available?s.detail+L"\n"+s.date:s.occupied?L"Cette partie ne peut pas être chargée.":
                L"Enregistrez une partie depuis le menu de pause.",i,num+(s.date.empty()?L"":L"    ·    "+s.date));
        }
    }
    if(screen==S::Free || screen==S::Save || screen==S::Load)
        add(A::Back,L"Retour",L"",L"",L"");
    if(screen==S::Confirm){
        const auto action=mPendingChoice.action;
        const bool quit=action==A::Exit, start=action==A::NewDay, save=mPreviousScreen==S::Save;
        const std::wstring question=quit?L"Quitter Exolune ?":start?L"Recommencer la mission ?":
            save?L"Remplacer la sauvegarde ?":action==A::Home?L"Revenir à l’accueil ?":L"Charger cette partie ?";
        const std::wstring notice=start?L"Le point de reprise automatique de La relève sera remplacé. Vos sauvegardes manuelles seront conservées.":
            save?L"La partie de l’emplacement 0"+std::to_wstring(mPendingChoice.slot)+L" sera remplacée.":
            mAtTitle?L"Vous allez revenir au bureau.":L"La progression non sauvegardée sera perdue.";
        add(A::Cancel,L"Annuler",L"CONFIRMATION",question,notice);
        add(A::Confirm,quit?L"Quitter":start?L"Recommencer":save?L"Remplacer":action==A::Home?L"Menu principal":L"Charger",
            L"CONFIRMATION",question,notice);
    }
    mMenuIndex=std::max(0,std::min(int(rows.size())-1,preferred));
}

void D3DApp::BackMenu() {
    using S=MenuScreen;
    if(mScreen==S::Confirm){ShowMenu(mPreviousScreen,mPreviousIndex);return;}
    if(mScreen==S::Pause){SetPauseMenu(false);return;}
    if(mScreen==S::Home){
        ChooseMenu(mMenuChoices.back());
        return;
    }
    ShowMenu(mAtTitle?S::Home:S::Pause,mRootIndex);
}

void D3DApp::ChooseMenu(MenuChoice choice,bool confirmed) {
    using S=MenuScreen;
    using A=MenuAction;
    const auto action=choice.action;
    mMenuPressed=-1;
    ++mUiRevision;
    if(action==A::Back || action==A::Cancel){BackMenu();return;}
    if(action==A::Confirm){
        mScreen=mPreviousScreen;
        mMenuIndex=mPreviousIndex;
        ChooseMenu(mPendingChoice,true);
        return;
    }
    if(action==A::Resume){SetPauseMenu(false);return;}
    const int slot=choice.slot;
    const bool saving=mScreen==S::Save;
    if(slot>=0){
        const auto before=mSaveSlots[slot];
        ScanSaves();
        const auto& now=mSaveSlots[slot];
        if(before.stamp!=now.stamp || before.occupied!=now.occupied || (!saving && !now.available)){
            ShowMenu(mScreen,mMenuIndex);
            mMenuMessage=now.occupied?L"Partie modifiée ou indisponible. Vérifiez votre sélection.":L"Emplacement vide.";
            return;
        }
    }
    if(!confirmed && (action==A::Exit || action==A::Home ||
        (action==A::NewDay && mSaveSlots[0].occupied) ||
        (slot>=0 && (saving?mSaveSlots[slot].occupied:!mAtTitle)))) {
        mPendingChoice=choice;
        mPreviousScreen=mScreen;
        mPreviousIndex=mMenuIndex;
        ShowMenu(S::Confirm);
        return;
    }
    if(action==A::Exit){PostMessageW(mhMainWnd,WM_CLOSE,0,0);return;}
    if(action==A::Home){OpenTitle();return;}
    if(action==A::NewDay){
        try{ReadProgramme("releve");}
        catch(const std::exception&){ShowMenu(S::Home);mMenuMessage=L"Le scénario de La relève est indisponible.";return;}
        StartDay("");
        return;
    }
    if(action==A::ChooseSlot || action==A::Continue){
        std::wstring message;
        if(saving){
            const bool ok=StoreGame(slot,message);
            ShowMenu(S::Save,slot-1);
            mMenuMessage=ok?L"Partie sauvegardée.":message;
        }else if(!LoadGame(slot,message)){
            ShowMenu(mScreen,mMenuIndex);
            mMenuMessage=message;
        }
        return;
    }
    if(action==A::Walk || action==A::Port || action==A::Orbit){
        const auto* row=GameStart(action==A::Walk?L"home":action==A::Port?L"port":L"orbit");
        if(row)EnterWorld(*row);
        else mMenuMessage=L"Départ indisponible. Vérifiez gameplay/starts.txt.";
        return;
    }
    mRootIndex=mMenuIndex;
    ShowMenu(action==A::Free?S::Free:action==A::Controls?S::Controls:action==A::Save?S::Save:S::Load);
}
