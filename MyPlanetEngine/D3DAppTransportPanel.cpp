// The quiet HUD, pause menu and conversation share one final-pass surface.
// The rectangles below are used both for painting and for mouse hit testing.
#include "D3DApp.h"
#include "GameControls.h"
#include "GpuHelpers.h"
#include <algorithm>
#include <cstring>
#include <windowsx.h>

namespace {
    using namespace GameControls;
    constexpr int MenuW=1080, MenuH=678, ChatW=810, ChatH=608, FpsW=84, FpsH=28;
    enum { None=-1, Resume=pageCount, FpsToggle, Quit, Cancel, Confirm };
    enum : UINT { Hidden=0, Modal=1, Counter=2 };
    constexpr COLORREF Back=RGB(14,23,31), Band=RGB(28,42,52), Rule=RGB(44,60,70);
    constexpr COLORREF Ink=RGB(237,244,246), Muted=RGB(161,182,193), Accent=RGB(123,230,207);
    constexpr COLORREF Shade=RGB(19,31,40), Hover=RGB(40,61,72), Copper=RGB(252,167,136);

    struct Box {
        int x,y,w,h;
        bool contains(int px,int py) const {return px>=x && px<x+w && py>=y && py<y+h;}
    };
    constexpr Box resume={40,600,206,48}, toggle={285,600,220,48}, quit={860,600,180,48};
    constexpr Box cancel={292,379,236,48}, confirm={552,379,236,48};
    Box tab(int i) {
        const int x=40+i*1000/pageCount;
        return {x,155,40+(i+1)*1000/pageCount-x,50};
    }
    int hit(int x,int y,bool prompt) {
        if(prompt) return cancel.contains(x,y)?Cancel:confirm.contains(x,y)?Confirm:None;
        for(int i=0;i<pageCount;++i) if(tab(i).contains(x,y)) return i;
        return resume.contains(x,y)?Resume:toggle.contains(x,y)?FpsToggle:quit.contains(x,y)?Quit:None;
    }

    struct Canvas {
        HDC dc=CreateCompatibleDC(nullptr);
        HBITMAP bitmap=nullptr;
        HGDIOBJ oldBitmap=nullptr, oldFont=nullptr;
        HFONT fonts[9]={};
        void* pixels=nullptr;
        Canvas(int w,int h,int dw,int dh) {
            BITMAPINFO info={};
            info.bmiHeader.biSize=sizeof(BITMAPINFOHEADER);
            info.bmiHeader.biWidth=dw; info.bmiHeader.biHeight=-dh;
            info.bmiHeader.biPlanes=1; info.bmiHeader.biBitCount=32; info.bmiHeader.biCompression=BI_RGB;
            bitmap=CreateDIBSection(dc,&info,DIB_RGB_COLORS,&pixels,nullptr,0);
            if (!pixels) return;
            oldBitmap=SelectObject(dc,bitmap);
            SetMapMode(dc,MM_ANISOTROPIC);
            SetWindowExtEx(dc,w,h,nullptr);
            SetViewportExtEx(dc,dw,dh,nullptr);
            oldFont=GetCurrentObject(dc,OBJ_FONT);
            SetBkMode(dc,TRANSPARENT);
            fill(0,0,w,h,Back);
        }
        ~Canvas() {
            if (oldFont) SelectObject(dc,oldFont);
            if (oldBitmap) SelectObject(dc,oldBitmap);
            for (HFONT font:fonts) if (font) DeleteObject(font);
            if (bitmap) DeleteObject(bitmap);
            DeleteDC(dc);
        }
        void font(int i){
            static const int sizes[]={15,17,20,30,40,18,14,16,12};
            if(!fonts[i]) fonts[i]=CreateFontW(-sizes[i],0,0,0,i==1||i==5?FW_NORMAL:FW_SEMIBOLD,
                FALSE,FALSE,FALSE,DEFAULT_CHARSET,OUT_DEFAULT_PRECIS,CLIP_DEFAULT_PRECIS,
                ANTIALIASED_QUALITY,DEFAULT_PITCH,L"Segoe UI");
            SelectObject(dc,fonts[i]);
        }
        void fill(int x,int y,int w,int h,COLORREF color) {
            const RECT r={x,y,x+w,y+h};
            SetDCBrushColor(dc,color);
            FillRect(dc,&r,(HBRUSH)GetStockObject(DC_BRUSH));
        }
        void shape(Box b,COLORREF color,int corner=8) {
            const auto brush=SelectObject(dc,GetStockObject(DC_BRUSH));
            const auto pen=SelectObject(dc,GetStockObject(NULL_PEN));
            SetDCBrushColor(dc,color);
            RoundRect(dc,b.x,b.y,b.x+b.w,b.y+b.h,corner,corner);
            SelectObject(dc,pen);
            SelectObject(dc,brush);
        }
        void text(Box b,const std::wstring& value,int f=1,COLORREF color=Ink,UINT align=DT_LEFT) {
            RECT r={b.x,b.y,b.x+b.w,b.y+b.h};
            font(f);
            SetTextColor(dc,color);
            DrawTextW(dc,value.c_str(),int(value.size()),&r,DT_SINGLELINE|DT_VCENTER|DT_END_ELLIPSIS|DT_NOPREFIX|align);
        }
        void line(int x,int y,int w,const std::wstring& value,int f=1,COLORREF color=Ink) {
            RECT r={x,y,x+w,y+42};
            font(f);
            SetTextColor(dc,color);
            DrawTextW(dc,value.c_str(),int(value.size()),&r,DT_SINGLELINE|DT_END_ELLIPSIS|DT_NOPREFIX);
        }
        int width(const std::wstring& value,int f) {
            font(f);
            SIZE size{};
            GetTextExtentPoint32W(dc,value.c_str(),int(value.size()),&size);
            return int(size.cx);
        }
        void key(int x,int y,int w,const std::wstring& value) {
            shape({x,y,w,28},RGB(59,79,91),10);
            shape({x+1,y+1,w-2,25},RGB(29,44,55),8);
            text({x,y-1,w,28},value,0,Ink,DT_CENTER);
        }
        void button(Box b,const wchar_t* label,bool on,bool primary=false,bool danger=false) {
            const COLORREF color=danger?Copper:Accent;
            shape(b,on?color:(primary?color:Rule),14);
            if(!primary) shape({b.x+1,b.y+1,b.w-2,b.h-2},on?Hover:Shade,12);
            else if(on)shape({b.x+1,b.y+1,b.w-2,b.h-2},RGB(166,246,225),12);
            text(b,label,7,primary?Back:(on||danger?color:Ink),DT_CENTER);
        }
    };

    void PausePage(Canvas& c,int page,int active,bool showFps,bool prompt,const std::wstring& context) {
        // Crescent and satellite, with the same mint accent as the ship's instruments.
        c.shape({40,25,30,30},Accent,30);
        c.shape({47,21,28,28},Back,28);
        c.shape({62,29,7,7},Ink,7);
        c.text({86,19,240,40},L"E X O L U N E",7);
        c.fill(922,34,4,13,Accent); c.fill(930,34,4,13,Accent);
        c.text({947,19,93,42},L"EN PAUSE",6,Accent,DT_RIGHT);
        c.fill(40,76,1000,1,Rule);
        if(prompt) {
            c.text({50,220,980,60},L"Quitter Exolune ?",4,Ink,DT_CENTER);
            c.text({50,289,980,38},L"La progression depuis le dernier point de reprise sera perdue.",5,Muted,DT_CENTER);
            c.button(cancel,L"Annuler",active==Cancel,true);
            c.button(confirm,L"Quitter le jeu",active==Confirm,false,true);
            return;
        }
        c.text({39,83,292,62},L"Commandes",4);
        c.text({337,95,702,42},context,1,Muted,DT_RIGHT);
        c.fill(40,204,1000,1,Rule);
        for(int i=0;i<pageCount;++i) {
            const auto b=tab(i);
            if(i==page || i==active) c.fill(b.x,b.y,b.w,b.h-1,i==page?RGB(22,48,53):Band);
            c.text(b,pages[i].title,7,i==page?Accent:i==active?Ink:Muted,DT_CENTER);
            if(i==page) c.fill(b.x,b.y+b.h-3,b.w,3,Accent);
        }
        c.fill(540,230,1,322,Rule);
        const auto& group=pages[page];
        for(int i=0;i<group.count;++i) {
            const auto& entry=group.bindings[i];
            const int x=i<8?42:571,y=222+(i%8)*42;
            if(i%8) c.fill(x,y,467,1,RGB(29,43,53));
            const int keyWidth=std::max(36,c.width(entry.key,0)+24);
            c.text({x,y,453-keyWidth,42},entry.action,5);
            c.key(x+467-keyWidth,y+7,keyWidth,entry.key);
        }
        c.fill(40,576,1000,1,Rule);
        c.button(resume,L"Reprendre    ·    Échap",active==Resume,true);
        const COLORREF toggleColor=showFps?Accent:Muted;
        c.shape({toggle.x,613,40,22},active==FpsToggle?Ink:toggleColor,22);
        c.shape({toggle.x+(showFps?21:3),616,16,16},Back,16);
        c.text({toggle.x+53,600,165,48},L"Compteur FPS",7,active==FpsToggle?Accent:Ink);
        c.text({520,600,300,48},L"←   →     Changer de rubrique",0,Muted,DT_CENTER);
        c.button(quit,L"Quitter le jeu",active==Quit,false,true);
    }
}

void D3DApp::SetPauseMenu(bool open) {
    mPauseOpen=open;
    mMenuFocus=mMenuHover=mMenuPressed=None;
    mConfirmQuit=false;
    mPanelRect={};
    ++mUiRevision;
    if(open) {
        FinishRecording(false);
        mMenuPage=Driving()?3:mView==View::Free?5:OnShuttle() || TransportInView()?1:mView==View::Walk?0:2;
        if(GetCapture()==mhMainWnd) ReleaseCapture();
        mWeaponFireQueued=mWeaponToggleQueued=mWeaponHolsterQueued=mWeaponReloadQueued=false;
    }
    mMouseDx=mMouseDy=mRawDx=mRawDy=0;
    mLooking=false;
    HoldMouse(!open && mView!=View::Free && GetForegroundWindow()==mhMainWnd);
}

bool D3DApp::PauseInput(UINT msg,WPARAM key,LPARAM flags) {
    const bool escape=key==VK_ESCAPE;
    if(!mPauseOpen) {
        if(msg!=WM_KEYDOWN || (!escape && !(key=='P' && TransportInView())))return false;
        if(!(flags&(1u<<30))) SetPauseMenu(true);
        return true;
    }
    auto activate=[&](int item) {
        mMenuHover=mMenuPressed=None;
        ++mUiRevision;
        if(item==Resume) SetPauseMenu(false);
        else if(item==FpsToggle) mShowFps=!mShowFps;
        else if(item==Quit || item==Cancel) {
            mConfirmQuit=item==Quit;
            mMenuFocus=mConfirmQuit?Cancel:Resume;
        } else if(item==Confirm && mConfirmQuit) PostMessageW(mhMainWnd,WM_CLOSE,0,0);
        else if(item>=0 && item<GameControls::pageCount) { mMenuPage=item; mMenuFocus=None; }
    };
    auto cycle=[&](int step) {
        if(mConfirmQuit){
            mMenuHover=None;
            mMenuFocus=mMenuFocus==Confirm?Cancel:Confirm;
            ++mUiRevision;
        } else activate((mMenuPage+step+GameControls::pageCount)%GameControls::pageCount);
    };
    if(msg==WM_KEYDOWN) {
        if(flags&(1u<<30)) return true;
        if(escape) activate(mConfirmQuit?Cancel:Resume);
        else if(key=='P' && TransportInView() && !mConfirmQuit) activate(Resume);
        else if(key==VK_LEFT || key==VK_RIGHT) cycle(key==VK_LEFT?-1:1);
        else if(key==VK_TAB || key==VK_DOWN || key==VK_UP) {
            if(mConfirmQuit) cycle(1);
            else {
                const bool reverse=key==VK_UP || (key==VK_TAB && GetKeyState(VK_SHIFT)<0);
                if(mMenuFocus==None) mMenuFocus=reverse?Quit:Resume;
                else mMenuFocus=Resume+(mMenuFocus-Resume+(reverse?2:1))%3;
                mMenuHover=None;
                ++mUiRevision;
            }
        } else if(key==VK_RETURN || key==VK_SPACE) {
            activate(mMenuFocus==None?(mConfirmQuit?Cancel:Resume):mMenuFocus);
        }
        return true;
    }
    if(msg==WM_ACTIVATE && LOWORD(key)==WA_INACTIVE) mMenuPressed=None;
    if(msg==WM_SYSKEYDOWN && key==VK_F10)return true;
    if(msg==WM_MOUSEWHEEL && !mConfirmQuit) cycle(GET_WHEEL_DELTA_WPARAM(key)>0?-1:1);
    if(msg==WM_MOUSEMOVE || msg==WM_LBUTTONDOWN || msg==WM_LBUTTONUP) {
        const auto& r=mPanelRect;
        const int x=GET_X_LPARAM(flags),y=GET_Y_LPARAM(flags);
        const int item=PtInRect(&r,POINT{x,y})?hit((x-r.left)*MenuW/(r.right-r.left),
            (y-r.top)*MenuH/(r.bottom-r.top),mConfirmQuit):None;
        if(mMenuHover!=item) {mMenuHover=item; ++mUiRevision;}
        if(msg==WM_LBUTTONDOWN) mMenuPressed=item;
        if(msg==WM_LBUTTONUP) {
            if(item!=None && mMenuPressed==item)activate(item);
            mMenuPressed=None;
        }
    }
    return msg==WM_KEYUP || msg==WM_CHAR || (msg>=WM_MOUSEFIRST && msg<=WM_MOUSELAST);
}

void D3DApp::DrawInterface() {
    const bool interactive=mCine.empty() && !mSettings.Automated() && !mFlightTake.Connected();
    const bool pause=interactive && mPauseOpen, chat=interactive && mComputerOpen;
    const UINT kind=pause||chat?Modal:mVisibleFps?Counter:Hidden;
    const int w=pause?MenuW:chat?ChatW:FpsW, h=pause?MenuH:chat?ChatH:FpsH;
    // Rasterise at the display resolution. The shader never magnifies a bitmap font.
    const double scale=kind==Counter?std::max(.9,std::min(2.,mClientHeight/960.)):
        std::min({(mClientWidth-24.)/w,(mClientHeight-24.)/h,
                  std::max(1.,mClientHeight/830.),1.8});
    const int dw=std::max(1,std::min(int(mClientWidth),int(std::round(w*scale))));
    const int dh=std::max(1,std::min(int(mClientHeight),int(std::round(h*scale))));
    const int margin=int(std::round(19*scale));
    const int x=kind==Counter?std::max(0,int(mClientWidth)-dw-margin):(int(mClientWidth)-dw)/2;
    const int y=kind==Counter?std::min(margin,int(mClientHeight)-dh):(int(mClientHeight)-dh)/2;
    mPanelRect=kind==Modal?RECT{x,y,x+dw,y+dh}:RECT{};
    auto& slot=mUiUpload[mFrameSlot];
    const UINT64 bytes=32+(kind==Hidden?0:4ull*dw*dh);
    if (!slot.buffer || slot.buffer->GetDesc().Width<bytes) {
        slot.buffer=CreateBuffer(md3dDevice.Get(),bytes,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
        slot.revision=0;
    }
    mCommandList->SetGraphicsRootShaderResourceView(10,slot.buffer->GetGPUVirtualAddress());
    if (slot.kind==kind && slot.revision && slot.width==mClientWidth && slot.height==mClientHeight &&
        (kind==Modal?slot.revision==mUiRevision:slot.fps==mVisibleFps))return;
    slot.kind=kind; slot.width=mClientWidth; slot.height=mClientHeight;
    slot.revision=mUiRevision; slot.fps=mVisibleFps;
    UINT* out=nullptr; CD3DX12_RANGE noRead(0,0);
    Check(slot.buffer->Map(0,&noRead,reinterpret_cast<void**>(&out)),"Interface map failed.");
    UINT header[8]={UINT(x),UINT(y),kind==Hidden?0u:UINT(dw),UINT(dh),0,0,kind,0};
    if(kind!=Hidden) {
        Canvas c(w,h,dw,dh);
        if (!c.pixels) { header[2]=0; slot.revision=0; }
        else if(kind==Counter) {
            c.text({6,0,34,27},std::to_wstring(mVisibleFps),7,Ink,DT_RIGHT);
            c.text({47,1,34,27},L"FPS",8,Accent);
        } else if(pause) {
            std::wstring context;
            if(mClock<mTransportNoticeUntil && TransportInView()) context=mTransportNotice;
            else if(mClock<mDomeNoticeUntil) context=mDomeNotice;
            else if(mClock<mMissionFarUntil) context=L"Rejoins la navette pour monter à bord.";
            else if(mClock<mWalkNoticeUntil) context=L"Déplacement à pied indisponible ici.";
            else if(mClock<mComputerNoticeUntil) context=mComputerNotice;
            else if(TransportInView() && MissionHint())context=MissionHint();
            else if(mStory.Active()) context=FlightComputer::Wide(mStory.Current().notice);
            else if(Driving()) context=FlightComputer::Wide(mMoonCity.Rover(mDriver.vehicle).Name());
            else if(mComputerPilot.mode!=FlightComputer::Mode::Manual) context=L"Pilote automatique";
            PausePage(c,mMenuPage,mMenuHover==None?mMenuFocus:mMenuHover,mShowFps,mConfirmQuit,context);
        } else {
            c.fill(0,0,w,64,Band);
            c.line(24,12,w-180,Driving()?L"Exolune   /   "+FlightComputer::Wide(mMoonCity.Rover(mDriver.vehicle).Name()):
                CabinFlight()?L"Exolune   /   Cabine V9":mView==View::Walk?L"Exolune   /   Exploration":
                mView==View::Free?L"Exolune   /   Carte":L"Exolune   /   Vol",3);
            c.line(w-155,22,145,L"Échap · Fermer",0,Accent);
            c.line(24,76,w-48,mComputerStatus,1,Accent);
            auto shortcut=[&](int i,const std::wstring& label,int y=109){
                c.fill(24+256*i,y,248,34,Band);
                c.line(36+256*i,y+7,226,label,1,Accent);
            };
            shortcut(0,L"Position et conditions");
            if(mView==View::Walk && !CabinFlight()){
                shortcut(1,Driving()?L"Retour au stationnement":L"Appeler un rover");
                shortcut(2,Driving()?L"Freiner le rover":L"Appeler la V9");
            }
            if(mStory.Active()){
                const auto& choices=mStory.Current().choices;
                for(int i=0;i<int(choices.size());++i)
                    shortcut(i,std::to_wstring(i+1)+L"   "+FlightComputer::Wide(choices[i].label),150);
                if(choices.empty()){
                    shortcut(0,L"1   Mon programme",150);
                    if(ProgrammeAutopilotAvailable())shortcut(1,L"2   Vol automatique",150);
                }
            }
            const int top=mStory.Active()?195:153;
            int bottom=443;
            c.font(1);
            for (auto it=mComputerLines.rbegin();it!=mComputerLines.rend() && bottom>top+23;++it) {
                RECT measure={0,0,w-48,0};
                const std::wstring entry=it->first+L"   "+it->second;
                DrawTextW(c.dc,entry.c_str(),-1,&measure,DT_CALCRECT|DT_WORDBREAK|DT_NOPREFIX);
                const int height=std::min(int(measure.bottom)+2,bottom-top);
                RECT area={24,bottom-height,w-24,bottom};
                SetTextColor(c.dc,it->first==L"Pilote"?Muted:Ink);
                DrawTextW(c.dc,entry.c_str(),-1,&area,DT_WORDBREAK|DT_NOPREFIX|DT_WORD_ELLIPSIS);
                bottom-=height+13;
            }
            c.fill(16,458,w-32,68,Band);
            c.line(28,462,w-56,L"Message à Exolune",0,Accent);
            const auto& draft=mComputerInput;
            c.line(28,489,w-56,(draft.size()>75?L"…"+draft.substr(draft.size()-75):draft)+L"│",2);
            c.line(24,539,w-48,L"Entrée  Envoyer     ·     Fin  Parler / interrompre     ·     Ctrl+K  Services IA",1);
            c.line(24,572,w-48,L"Suppr  Reprendre les commandes     ·     Inser  Afficher ou masquer la console",0,Muted);
        }
        if(c.pixels) {
            GdiFlush();
            std::memcpy(out+8,c.pixels,size_t(dw)*dh*4);
        }
    }
    std::memcpy(out,header,sizeof(header));
    const CD3DX12_RANGE written(0,bytes);
    slot.buffer->Unmap(0,&written);
}
