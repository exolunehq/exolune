// D3DAppTests.cpp - D3DApp's test views, to judge a change in flight (D3DApp.h): a "Tests" palette beside the render
// window, a button for each, and F1 to F12.
#include "D3DApp.h"
#include "Ocean.h"
#include "PlanetYear.h"
#include <fstream>
#include <sstream>

namespace {
// "a,b[,c[,d]]": how many numbers were read, 0 unless the text is a list of two to four.
int ReadList(const std::wstring& text, double out[4]) {
    std::wistringstream in(text);
    int count = 0;
    wchar_t comma = 0;
    while (count < 4 && in >> out[count]) {
        ++count;
        if (!(in >> comma)) break;
        if (comma != L',') return 0;
    }
    return count >= 2 && in.eof() ? count : 0;
}
}

// The test views' file, MYPLANETENGINE_TESTS: one per line, UTF-8, "label | altitude latitude longitude pitchDown heading
// [view] [v=initialShipSpeedMps] [depuis-espace] [| sunLatitude sunLongitude [| windSpeed windDirection swellHeight]]".
// depuis-espace supplies the preceding steady atmospheric approach for this review pose.
// mission=<id> starts a transport mission (Mission.h's catalogue; D3DApp::StartMission): on its departure pad, the
// row's own place unused, or in flight where the row puts the ship when it has v=. depart= and vers= replace the
// departure or arrival pad: latitude,longitude[,heading[,altitude]], on the pad's own body.
void D3DApp::ReadTests() {
    ReadViews(mSettings.tests,mTests);
    for (const auto& t:mTests) {
        mGrassReviewRoute |= t.grass != GrassReview::Off;
        mGrassSurfaceRoute |= t.grass == GrassReview::Surface;
    }
}

void D3DApp::ReadViews(const std::wstring& path,std::vector<TestView>& rows) {
    if (path.empty()) return;
    std::ifstream file(path.c_str(), std::ios::binary);
    for (std::string bytes; std::getline(file, bytes);) {
        if (bytes.size() >= 3 && bytes.compare(0, 3, "\xEF\xBB\xBF") == 0) bytes.erase(0, 3); // a BOM
        wchar_t wide[1024] = {};
        MultiByteToWideChar(CP_UTF8, 0, bytes.c_str(), -1, wide, 1024);
        std::wstring line(wide);
        const size_t bar = line.find(L'|');
        if (line.empty() || line[0] == L'#' || bar == std::wstring::npos) continue;
        TestView t = {};
        t.label = line.substr(0, bar);
        t.label.erase(t.label.find_last_not_of(L" \t") + 1);
        t.label.erase(0, t.label.find_first_not_of(L" \t"));
        const size_t sunBar = line.find(L'|', bar + 1);
        std::wistringstream place(line.substr(bar + 1, sunBar == std::wstring::npos ? std::wstring::npos : sunBar - bar - 1));
        if (!(place >> t.altitude >> t.latitude >> t.longitude >> t.pitchDown >> t.heading)) continue;
        std::wstring view;
        while (place >> view) {
            if(view==L"marche")t.walk=true;
            else if(view==L"assis")t.walk=t.seated=true;
            else if (view == L"toundra-a" || view == L"toundra-b") {
                t.habitat = HabitatTrial::ColdLandscape;
                t.habitatAfter = view.back() == L'b';
            }
            else if (view == L"couronnes-a" || view == L"couronnes-b" ||
                     view == L"berges-a" || view == L"berges-b" ||
                     view == L"sediments-a" || view == L"sediments-b" ||
                     view == L"galets-a" || view == L"galets-b" ||
                     view == L"depot-a" || view == L"depot-b" ||
                     view == L"formations-a" || view == L"formations-b" ||
                     view == L"cycle-a" || view == L"cycle-b" ||
                     view == L"raccord-a" || view == L"raccord-b" ||
                     view == L"feuilles-a" || view == L"feuilles-b" ||
                     view == L"peuplements-a" || view == L"peuplements-b") {
                t.habitat = view.compare(0,7,L"raccord") == 0 ? HabitatTrial::CanopyHandoff :
                            view.compare(0,8,L"feuilles") == 0 ? HabitatTrial::TreeCycle :
                            view.compare(0,5,L"cycle") == 0 ? HabitatTrial::AnnualCycle :
                            view[0] == L'f' ? HabitatTrial::Formations :
                            view[0] == L'c' ? HabitatTrial::Crowns :
                            view[0] == L'b' ? HabitatTrial::BankFilter :
                            view[0] == L'g' ? HabitatTrial::ShingleRelief :
                            view[0] == L'd' ? HabitatTrial::ShingleSorting :
                            view[0] == L'p' ? HabitatTrial::WoodlandLayout : HabitatTrial::BeachMaterial;
                t.habitatAfter = view.back() == L'b';
                t.biome = BiomeReview::Season;
                t.shore = ShoreReview::ActiveBeach;
                t.grass = GrassReview::Surface;
                t.grassPalette = MeadowPalette::Light;
            }
            else if (view == L"plage-active-a" || view == L"plage-active-b") {
                t.shore = view == L"plage-active-a" ? ShoreReview::PreviousBeach : ShoreReview::ActiveBeach;
                t.grass = GrassReview::Surface;
                t.grassPalette = MeadowPalette::Light;
            }
            else if (view == L"biomes-a" || view == L"biomes-b") {
                t.biome = view == L"biomes-a" ? BiomeReview::Original : BiomeReview::Season;
                t.grass = GrassReview::Surface;
                t.grassPalette = MeadowPalette::Light;
            }
            else if (view == L"rives-a" || view == L"rives-b") {
                t.shore = view == L"rives-a" ? ShoreReview::Original : ShoreReview::Habitat;
                t.grass = GrassReview::Surface;
                t.grassPalette = MeadowPalette::Light;
            }
            else if(view==L"herbe-prairie")t.grass=GrassReview::Meadow;
            else if(view==L"herbe-tapis")t.grass=GrassReview::Surface;
            else if (view == L"herbe-teinte-a" || view == L"herbe-teinte-b" || view == L"herbe-teinte-c") {
                t.grass = GrassReview::Surface;
                t.grassPalette = view == L"herbe-teinte-a" ? MeadowPalette::Original
                               : view == L"herbe-teinte-b" ? MeadowPalette::Pigment : MeadowPalette::Light;
            }
            else if(view==L"herbe-touffes")t.grass=GrassReview::Tufts;
            else if (view == L"soleil-orbital") t.orbitalSun = true;
            else if (view.compare(0,5,L"mois=") == 0) {
                std::wistringstream month(view.substr(5));
                int number;
                if (month >> number && month.eof() && number >= 1 && number <= 12) t.month = number;
            }
            else if(view==L"sol-fixe")t.fixedLocation=true;
            else if(view==L"averse")t.shower=true;
            else if(view==L"depuis-espace")t.incoming=true;
            else if(view.compare(0,9,L"sequence=")==0 && Gameplay::ParseSequence(view.substr(9),t.sequence))t.hasSequence=true;
            else if(Gameplay::ParseSequence(view,t.sequence))t.hasSequence=true;
            else if(view==L"navette-fixe")t.keepShip=true;
            else if(view.compare(0,10,L"programme=")==0)t.programme=FlightComputer::Utf8(view.substr(10));
            else if(view.compare(0,10,L"reprendre=")==0){t.programme=FlightComputer::Utf8(view.substr(10));t.storyResume=true;}
            else if(view.compare(0,6,L"scene=")==0)t.storyScene=FlightComputer::Utf8(view.substr(6));
            else if(view==L"cockpit")t.cockpit=true;
            else if(view==L"lune" || view==L"lune1")t.moon=0;
            else if(view==L"lune2")t.moon=1;
            else if(view==L"lune3")t.moon=2;
            else if(view.compare(0,8,L"mission=")==0)t.mission=Mission::Find(view.substr(8));
            else if(view.compare(0,7,L"depart=")==0)t.missionPadValues[0]=ReadList(view.substr(7),t.missionPad[0]);
            else if(view.compare(0,5,L"vers=")==0)t.missionPadValues[1]=ReadList(view.substr(5),t.missionPad[1]);
            else if(view.compare(0,5,L"dome=")==0) {
                std::wistringstream val(view.substr(5));
                double frac = -1.0;
                if (val >> frac && val.eof() && std::isfinite(frac))
                    t.domeOpen = std::min(std::max(frac, 0.0), 1.0);
            }
            else if(view.compare(0,2,L"v=")==0) {
                std::wistringstream value(view.substr(2));
                double speed;
                // Test inputs must fit the native squared-speed telemetry sent to the renderer.
                if (value >> speed && value.eof() && std::isfinite(float(speed * speed))) {
                    t.initialSpeed=speed;
                    t.airborne=true;
                }
            }
            else t.view=DiagnosticView(view.c_str());
        }
        if (sunBar != std::wstring::npos) {
            std::wistringstream sun(line.substr(sunBar + 1));
            t.sun = static_cast<bool>(sun >> t.sunLatitude >> t.sunLongitude);
        }
        const size_t windBar=sunBar==std::wstring::npos?std::wstring::npos:line.find(L'|',sunBar+1);
        if(windBar!=std::wstring::npos) {
            std::wistringstream wind(line.substr(windBar+1));
            t.wind=static_cast<bool>(wind>>t.windSpeed>>t.windDirection>>t.swellHeight);
        }
        rows.push_back(t);
    }
}

// The "Tests" palette: a small tool window owned by the render window, on its right, one button per test view.
void D3DApp::CreateTestsWindow() {
    if (mTests.empty() || mFullscreen || mAtTitle) return;
    WNDCLASS wc = {};
    wc.lpfnWndProc = TestsProc;
    wc.hInstance = mhAppInst;
    wc.hCursor = LoadCursor(nullptr, IDC_ARROW);
    wc.hbrBackground = reinterpret_cast<HBRUSH>(COLOR_BTNFACE + 1);
    wc.lpszClassName = L"MyPlanetEngineTests";
    RegisterClass(&wc);
    const int width = 380, button = 30, gap = 6;
    const DWORD style = WS_CAPTION | WS_SYSMENU;
    RECT r = { 0, 0, width, gap + int(mTests.size()) * (button + gap) };
    AdjustWindowRectEx(&r, style, FALSE, WS_EX_TOOLWINDOW);
    RECT main = {};
    GetWindowRect(mhMainWnd, &main);
    mTestsWnd = CreateWindowEx(WS_EX_TOOLWINDOW, wc.lpszClassName, L"Tests", style, main.right + 4, main.top,
        r.right - r.left, r.bottom - r.top, mhMainWnd, nullptr, mhAppInst, this);
    if (!mTestsWnd) return;
    const HFONT font = static_cast<HFONT>(GetStockObject(DEFAULT_GUI_FONT));
    for (size_t i = 0; i < mTests.size(); ++i) {
        const std::wstring text = (i < 12 ? L"F" + std::to_wstring(i + 1) + L"   " : L"") + mTests[i].label;
        HWND b = CreateWindow(L"BUTTON", text.c_str(), WS_CHILD | WS_VISIBLE | BS_PUSHBUTTON | BS_LEFT, gap, gap + int(i) * (button + gap),
            width - 2 * gap, button, mTestsWnd, reinterpret_cast<HMENU>(static_cast<INT_PTR>(100 + i)), mhAppInst, nullptr);
        SendMessage(b, WM_SETFONT, reinterpret_cast<WPARAM>(font), TRUE);
    }
    ShowWindow(mTestsWnd, SW_SHOWNOACTIVATE);
}

// The camera at test `index`: its place, its sun or the startup one (the previous test's could leave it in the
// night); the smoothing starts afresh; the focus back to fly.
void D3DApp::GoToTest(size_t index) {
    ApplyView(mTests[index]);
}

void D3DApp::ApplyView(const TestView& t) {
    CancelComputer("changed_location", true);
    mComputerContactTime = 0;
    mComputerSettled = false;
    if (mPauseOpen) SetPauseMenu(false);
    if((mStory.Active() || mMission.Active()) && !t.mission && !t.hasSequence){
        // A non-mission row can keep the V9 without inheriting the last flight's cast.
        mGameplay.Stop(Gameplay::SequenceId::ShuttleBoarding);
        mGameplay.Stop(Gameplay::SequenceId::ShuttleDisembark);
    }
    if(!t.walk || t.mission || t.hasSequence || !t.programme.empty())mRecall={};
    mPilotGrip={};
    mTransfer={};
    mCabin={};
    const bool walking = mView==View::Walk;
    if (walking) SetView(mWalkReturnView);
    // A route row is reproducible even after driving away from its start.
    if(t.walk && t.fixedLocation && !t.keepShip && mMoonCity.RoverCount()){
        mMoonCity.RestoreParking();
        GroundRovers();
    }
    // A fixed walking row names the standing point, even when the previous
    // test was a cockpit. Preserve the normal exit for parked ship missions.
    if(t.walk&&t.fixedLocation&&!t.mission&&!t.hasSequence&&mView!=View::Free)
        SetView(View::Free);
    if(t.cockpit&&!t.keepShip&&!t.hasSequence&&mView!=View::Cockpit&&mShip.Ready())
        SetView(View::Cockpit);
    mGroundHeight = 0.0; // the previous place's ground is not a valid collision sample at this one
    mOceanElevation = -1000.0f;
    mOceanSet = t.wind || mSettings.oceanSet; // a row without its own sea takes the weather's
    if (t.wind) {
        mOceanSpeed = t.windSpeed; mOceanDirection = t.windDirection; mOceanSwell = t.swellHeight;
        mOcean->SetWind(mOceanSpeed, mOceanDirection, mOceanSwell);
    }
    else if (mSettings.oceanSet) mOcean->SetWind(mOceanSpeed = mSettings.oceanSpeed, mOceanDirection = mSettings.oceanDirection,
        mOceanSwell = mSettings.oceanSwell);
    // The test palette follows the shared cloud wind, without resetting the weather clock (fixed landmark tests stay pinned).
    const double windLongitude = (t.fixedLocation || t.hasSequence || t.keepShip || t.mission) ? 0.0
        : mWeatherTime * kWeatherWindSpeed / PlanetRadius * 180.0 / XM_PI;
    mSunDir = t.sun ? LatLonToDir(t.sunLatitude, t.sunLongitude) : mStartSunDir;
    if (t.hasSequence || t.keepShip) {
        if (t.hasSequence) {
            if (!t.walk) SetView(View::Free);
            ParkTransportAtSpaceport(true);
            if(t.sequence==Gameplay::SequenceId::ShuttleDisembark){
                // A standalone descent review starts from the same seated
                // manifest as an airborne save. Never inherit another row.
                const auto boarding=Gameplay::SequenceId::ShuttleBoarding;
                mCharacters.ResetSequence(boarding,true);
                mGameplay.Trigger(boarding);
                mGameplay.Advance(boarding,0,true);
                const auto cast=mCharacters.SequenceState(boarding);
                mGameplay.SyncProgress(boarding,cast.done,cast.total);
            }
            TriggerSequence(t.sequence);
        } else {
            // Switching out of free view places the ship at the previous eye.
            // Resolve the parked pose afterwards, before placing this row's camera.
            if (t.cockpit && mShip.Ready()) SetView(View::Cockpit);
            else if (!t.walk) SetView(View::Free);
            if (!t.programme.empty()) {
                // Only loading the day restores the departure setup. Accepting never moves anyone.
                mGameplay.Stop(Gameplay::SequenceId::ShuttleBoarding);
                mGameplay.Stop(Gameplay::SequenceId::ShuttleDisembark);
                if(t.walk)mHelmetWorn=false;
            }
            if (!V9RecallActive() && (!t.programme.empty() || !mShip.HasTransportRig() ||
                                      !mTransport.GroundLocked() || !mTransportGroundKnown))
                ParkTransportAtSpaceport(false);
        }
    }
    if(t.moon>=0)PlaceMoonCamera(t.latitude,t.longitude,t.pitchDown,t.heading,t.altitude,unsigned(t.moon));
    else PlaceCamera(t.latitude, t.longitude + windLongitude, t.pitchDown, t.heading, t.altitude);
    if (t.keepShip && t.cockpit && mShip.Ready()) UpdateShip(0);
    if (!t.hasSequence && !t.keepShip && mView != View::Free) {
        mGameplay.Stop(Gameplay::SequenceId::ShuttleBoarding);
        mGameplay.Stop(Gameplay::SequenceId::ShuttleDisembark);
        PlaceShipAtCamera();
        if (!t.walk) {
            mShipVelocity = mShipForward * t.initialSpeed;
            if (t.incoming && t.moon < 0) {
                const double radius = Length(mShipPos), altitude = radius - PlanetRadius;
                const Vec3d wind = altitude < FlightDynamics::EntrySpace ? ClimateWindAt(mShipPos) : Vec3d{};
                mFlightCues.ReplayIncoming(altitude, Dot(mShipVelocity, mShipPos) / std::max(radius, 1.0), mShipVelocity, wind);
            }
        }
    }
    mStartSeated = t.seated;
    mStartWalking = t.walk; // each route row selects its own mode, including after an inter-body teleport
    StartMission(t); // a mission row parks the shuttle on its pad, the pilot at its ramp; any other row ends the mission
    BeginProgramme(t);
    if(t.cockpit && !t.airborne && mTransport.GroundLocked() && V9PilotAvailable())mPilotGrip.Sit();
    mSunDir = t.sun ? LatLonToDir(t.sunLatitude, t.sunLongitude) : mStartSunDir;
    mFixedDate = t.month != 0;
    mYearDay = mFixedDate ? PlanetYear::MidMonth(t.month) : mStartYearDay;
    mOrbitalSun = t.orbitalSun || (!t.sun && std::abs(mSettings.sunLatitude) <= PlanetYear::Tilt);
    if (mOrbitalSun) UpdateSeasonSun();
    mDiagnosticView = t.view;
    if (mGrassReview == GrassReview::Off && t.grass != GrassReview::Off)
        mCameraSpeed = 4.0; // enter at grass-review speed, then keep the pilot's wheel setting between these stops
    mGrassReview = t.grass;
    mGrassPalette = t.grassPalette;
    if (mShoreReview != t.shore || mHabitatTrial != t.habitat || mHabitatAfter != t.habitatAfter)
        mForestCache.Reset();
    if ((mHabitatTrial == HabitatTrial::BankFilter && !mHabitatAfter) !=
        (t.habitat == HabitatTrial::BankFilter && !t.habitatAfter))
        mTerrainKept = mScreenKept = false;
    mHabitatTrial = t.habitat;
    mHabitatAfter = t.habitatAfter;
    mShoreReview = t.shore;
    mBiomeReview = t.biome;
    ++mTeleportGen;
    mHistoryValid = mTerrainHistoryValid = mCloudHistoryValid = false;
    mPlanetPlantPlacement.Reset();
    mTestShower=t.shower && t.moon<0;
    mTestShowerOrigin=mCamPos;
    mDomeTestOverride = t.domeOpen;
    if (mDomeTestOverride >= 0.0) {
        for (PadDome& pad : mDomes) {
            pad.open = pad.target = mDomeTestOverride;
            pad.velocity = 0.0;
            pad.soundMoving = false;
            pad.soundVented = mDomeTestOverride > 0.02;
        }
    }
    mTestLabel = t.label;
    if(!mSettings.Automated() && !mFlightTake.Connected())SetForegroundWindow(mhMainWnd);
}

LRESULT CALLBACK D3DApp::TestsProc(HWND hwnd, UINT msg, WPARAM wParam, LPARAM lParam) {
    if (msg == WM_NCCREATE)
        SetWindowLongPtr(hwnd, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(reinterpret_cast<CREATESTRUCT*>(lParam)->lpCreateParams));
    D3DApp* app = reinterpret_cast<D3DApp*>(GetWindowLongPtr(hwnd, GWLP_USERDATA));
    if (app && msg == WM_COMMAND && LOWORD(wParam) >= 100 && size_t(LOWORD(wParam) - 100) < app->mTests.size()) {
        app->GoToTest(LOWORD(wParam) - 100);
        return 0;
    }
    if (msg == WM_CLOSE) { ShowWindow(hwnd, SW_HIDE); return 0; } // the palette hides; the app goes on
    return DefWindowProc(hwnd, msg, wParam, lParam);
}
