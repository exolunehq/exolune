#pragma once
#include <windows.h>
#include <thread>
#include <atomic>
#include <cmath>
#include <algorithm>

// Loading the world and compiling the pipelines can take a minute. Give the
// title its own responsive window until the first frame is ready. This thread
// never touches the game window, the engine or the graphics device.
class StartupScreen {
    std::atomic<bool> done{false},cancelled{false};
    std::thread worker;

    static void Paint(HWND hwnd) {
        PAINTSTRUCT paint{};
        HDC screen=BeginPaint(hwnd,&paint);
        RECT client{};
        GetClientRect(hwnd,&client);
        const int w=client.right,h=client.bottom;
        if(!w || !h){EndPaint(hwnd,&paint);return;}
        const float k=std::min(w/1240.f,h/900.f);
        const int x=w/2,y=h/2;
        const int height=std::max(1,int(8*k));
        const int line=y+int(123*k);
        // Only redraw the moving line on timer ticks.
        if(paint.rcPaint.top<line || paint.rcPaint.bottom>line+height){
            HDC dc=CreateCompatibleDC(screen);
            HBITMAP image=CreateCompatibleBitmap(screen,w,h);
            const auto prior=SelectObject(dc,image);
            for(int i=0;i<h;i++){
                const float f=1-float(i)/h;
                const RECT strip={0,i,w,i+1};
                SetDCBrushColor(dc,RGB(9+10*f,17+23*f,25+23*f));
                FillRect(dc,&strip,(HBRUSH)GetStockObject(DC_BRUSH));
            }
            unsigned seed=13849;
            auto random=[&](){seed=1664525u*seed+1013904223u;return seed>>8;};
            for(int i=0;i<1200;i++){
                const int a=random()%w,b=random()%h,light=40+random()%95;
                if(abs(a-x)<320*k && abs(b-y)<160*k)continue;
                SetPixelV(dc,a,b,RGB(light,light+10,light+20));
            }
            SetBkMode(dc,TRANSPARENT);
            SetTextAlign(dc,TA_CENTER|TA_TOP);
            auto text=[&](int dy,int size,int gap,int weight,COLORREF color,const wchar_t* label){
                HFONT font=CreateFontW(-int(size*k),0,0,0,weight,0,0,0,DEFAULT_CHARSET,OUT_DEFAULT_PRECIS,
                    CLIP_DEFAULT_PRECIS,ANTIALIASED_QUALITY,DEFAULT_PITCH,L"Segoe UI");
                const auto old=SelectObject(dc,font);
                SetTextCharacterExtra(dc,int(k*gap));
                SetTextColor(dc,color);
                TextOutW(dc,x+int(k*gap/2),y+int(dy*k),label,int(wcslen(label)));
                SelectObject(dc,old);
                DeleteObject(font);
            };
            text(-97,80,15,FW_LIGHT,RGB(237,244,246),L"EXOLUNE");
            text(52,15,4,FW_SEMIBOLD,RGB(123,230,207),L"CHARGEMENT");
            BitBlt(screen,0,0,w,h,dc,0,0,SRCCOPY);
            SelectObject(dc,prior);
            DeleteObject(image);
            DeleteDC(dc);
        }
        const int width=int(114*k),r=std::max(1,int(2*k));
        const int offset=int((width-r)*std::sin((GetTickCount64()%3200)*.0019634954));
        const RECT track={x-width,line,x+width,line+height};
        SetDCBrushColor(screen,RGB(12,25,33));
        FillRect(screen,&track,(HBRUSH)GetStockObject(DC_BRUSH));
        const RECT rule={x-width,line+height/2,x+width,line+height/2+1};
        SetDCBrushColor(screen,RGB(58,90,98));
        FillRect(screen,&rule,(HBRUSH)GetStockObject(DC_BRUSH));
        const RECT point={x+offset-r,line+height/2-r,x+offset+r,line+height/2+r};
        SetDCBrushColor(screen,RGB(156,247,226));
        FillRect(screen,&point,(HBRUSH)GetStockObject(DC_BRUSH));
        EndPaint(hwnd,&paint);
    }

    static LRESULT CALLBACK Proc(HWND hwnd,UINT msg,WPARAM key,LPARAM data){
        if(msg==WM_PAINT){Paint(hwnd);return 0;}
        if(msg==WM_DESTROY){PostQuitMessage(0);return 0;}
        return DefWindowProcW(hwnd,msg,key,data);
    }

    void Run(RECT rect){
        WNDCLASSW cls{};
        cls.lpfnWndProc=Proc;
        cls.hCursor=LoadCursor(nullptr,IDC_ARROW);
        cls.hInstance=GetModuleHandleW(nullptr);
        cls.lpszClassName=L"ExoluneStartup";
        if(!RegisterClassW(&cls))return;
        const int w=rect.right-rect.left,h=rect.bottom-rect.top;
        HWND hwnd=CreateWindowW(cls.lpszClassName,L"Exolune",WS_POPUP|WS_VISIBLE,
            rect.left,rect.top,w,h,nullptr,nullptr,cls.hInstance,nullptr);
        if(hwnd){
            const float k=std::min(w/1240.f,h/900.f);
            const int line=h/2+int(123*k),half=int(114*k);
            RECT track={w/2-half,line,w/2+half,line+std::max(1,int(8*k))};
            while(!done){
                MSG msg{};
                while(PeekMessageW(&msg,nullptr,0,0,PM_REMOVE)){
                    if(msg.message==WM_QUIT){cancelled=true;break;}
                    TranslateMessage(&msg);
                    DispatchMessageW(&msg);
                }
                if(cancelled)break;
                InvalidateRect(hwnd,&track,FALSE);
                UpdateWindow(hwnd);
                MsgWaitForMultipleObjects(0,nullptr,FALSE,32,QS_ALLINPUT);
            }
            if(IsWindow(hwnd))DestroyWindow(hwnd);
        }
        UnregisterClassW(cls.lpszClassName,cls.hInstance);
    }
public:
    void Start(HWND game){
        RECT rect{};
        if(GetWindowRect(game,&rect))worker=std::thread([this,rect]{Run(rect);});
    }
    bool Cancelled() const {return cancelled;}
    ~StartupScreen(){
        done=true;
        if(worker.joinable())worker.join();
    }
};
