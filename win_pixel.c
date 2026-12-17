// Window and bitmap adapter for the shared ASCII projection in mac/Orbit.h.
#define UNICODE
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <stdbool.h>
#include <math.h>
#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif
#include <string.h>
#define API __declspec(dllexport)
#define MIN min
#define MAX max
typedef double CGFloat;
#include "mac/Palette.h"
typedef struct {double x,y;} CGPoint;
typedef RECT CGRect;
typedef unsigned short UniChar,CGGlyph;
typedef int CTFontRef,CGContextRef;
typedef struct {const char *bytes; size_t len; const double *v;} PyObject;
enum {SceneCenterX=1,SceneCenterY,SceneRadius,SceneOpening=5,SceneTitleRow=9,
      SceneMesh=12,SceneOrbitTime,SceneTilt};
#define num(t,i) ((t)->v[i])
#define PyTuple_GET_ITEM(t,i) (t)
#define PyBytes_GET_SIZE(t) ((t)->len)
#define PyBytes_AS_STRING(t) ((char*)(t)->bytes)
#define CGPointMake(x,y) ((CGPoint){x,y})
#define CGRectInset(r,x,y) (r)
#define CGContextGetClipBoundingBox(ctx) bounds
#define CGRectContainsPoint(rect,pos) ((pos).x>=-16 && (pos).y>=-16 && (pos).x<W+16 && (pos).y<H+16)
#define CTFontGetDescent(f) 0
#define CTFontGetAscent(f) 0
#define CTFontGetGlyphsForCharacters(f,r,g,n) memcpy(g,r,n*sizeof(*g))
static HWND window;
static HDC dc;
static RECT bounds;
static int W,H;
static uint32_t *pixels,mask[128][8][5],color;
static double opacity=1,alpha,zoom;
static HFONT font;
static double smooth(double v){v=fmin(1,fmax(0,v));return v*v*(3-2*v);}
static int byte(double x){return (int)(255*fmin(1,fmax(0,x)));}
static uint32_t rgb(double r,double g,double b){return byte(r)*65536+byte(g)*256+byte(b);}
static uint32_t tone(int i){double *p=palette[i&255];return rgb(p[0],p[1],p[2]);}
static void CGContextSetAlpha(int ctx,double a){opacity=a;}
static void CGContextSetRGBFillColor(int ctx,double r,double g,double b,double a){
    color=rgb(r,g,b);alpha=a*opacity;
}
static void blend(int x,int y,uint32_t c,double a){
    if((unsigned)x>=(unsigned)W || (unsigned)y>=(unsigned)H || a<=0)return;
    uint32_t *p=pixels+(size_t)y*W+x, d=*p;
    unsigned f=(unsigned)(256*fmin(1,a));
    *p=((((c&0xff00ff)*f+(d&0xff00ff)*(256-f))>>8)&0xff00ff) |
       ((((c&0xff00)*f+(d&0xff00)*(256-f))>>8)&0xff00);
}
static void glow(int ctx,double x,double y,double rx,double ry,int ink,double a){
    if(rx<=0 || ry<=0 || a<.005)return;
    uint32_t c=tone(ink);y=H-y;
    int l=max(0,(int)(x-rx)),r=min(W,(int)(x+rx));
    for(int j=max(0,(int)(y-ry));j<min(H,(int)(y+ry));j++){
        double v=(j-y)/ry;
        for(int i=l;i<r;i++){
            double u=(i-x)/rx,k=1-u*u-v*v;
            if(k>0)blend(i,j,c,a*k*k*k*k);
        }
    }
}
static void CTFontDrawGlyphs(int f,CGGlyph *glyph,CGPoint *pos,int n,int ctx){
    for(int i=0;i<n;i++){
        int x=(int)round(pos[i].x),y=(int)round(H-pos[i].y)-4;
        for(int v=0;v<8;v++)for(int u=0;u<5;u++){
            unsigned m=mask[glyph[i]&127][v][u];
            if(m)blend(x+u,y+v,color,alpha*m/255.);
        }
    }
}
#include "mac/Orbit.h"

static LRESULT CALLBACK proc(HWND h,UINT msg,WPARAM w,LPARAM l){
    if(msg==WM_CLOSE){PostQuitMessage(0);return 0;}
    if(msg==WM_ERASEBKGND)return 1;
    return DefWindowProcW(h,msg,w,l);
}
static HFONT face(int height,int width){
    return CreateFontW(-height,width,0,0,FW_NORMAL,0,0,0,DEFAULT_CHARSET,0,0,
                       ANTIALIASED_QUALITY,FIXED_PITCH,L"Consolas");
}
static HBITMAP bitmap(int w,int h){
    BITMAPINFO info={0};
    info.bmiHeader=(BITMAPINFOHEADER){sizeof(BITMAPINFOHEADER),w,-h,1,32,BI_RGB};
    return CreateDIBSection(dc,&info,DIB_RGB_COLORS,(void**)&pixels,NULL,0);
}
static HGDIOBJ stockBitmap,stockFont;
static HBITMAP back;
API int ns_open(int hidden){
    setPalette();
    WNDCLASSW cls={.lpfnWndProc=proc,.hInstance=GetModuleHandleW(NULL),
        .hCursor=LoadCursorW(NULL,IDC_ARROW),.lpszClassName=L"NightshiftPixel"};
    if(!RegisterClassW(&cls))return 0;
    window=CreateWindowW(cls.lpszClassName,L"Nightshift",WS_OVERLAPPEDWINDOW,
        CW_USEDEFAULT,CW_USEDEFAULT,min(1220,GetSystemMetrics(0)*9/10),
        min(840,GetSystemMetrics(1)*9/10),NULL,NULL,cls.hInstance,NULL);
    dc=CreateCompatibleDC(NULL);
    if(!window || !dc)return 0;
    HBITMAP atlas=bitmap(640,8);
    if(!atlas)return 0;
    stockBitmap=SelectObject(dc,atlas);
    HFONT small=face(8,5);
    stockFont=SelectObject(dc,small);
    SetTextColor(dc,RGB(255,255,255));SetBkColor(dc,0);
    for(WCHAR i=32;i<127;i++)TextOutW(dc,i*5,0,&i,1);
    GdiFlush();
    for(int i=32;i<127;i++)for(int y=0;y<8;y++)for(int x=0;x<5;x++)
        mask[i][y][x]=pixels[y*640+i*5+x]&255;
    SelectObject(dc,stockBitmap);DeleteObject(atlas);
    font=face(16,9);SelectObject(dc,font);DeleteObject(small);
    SetBkMode(dc,TRANSPARENT);
    if(!hidden)ShowWindow(window,SW_SHOWNORMAL);
    return 1;
}
API void ns_close(void){
    if(dc){if(stockBitmap)SelectObject(dc,stockBitmap);if(stockFont)SelectObject(dc,stockFont);DeleteDC(dc);}
    if(back)DeleteObject(back);
    if(font)DeleteObject(font);
    if(window)DestroyWindow(window);
}
API int ns_event(int *a){
    MSG m;
    while(PeekMessageW(&m,NULL,0,0,PM_REMOVE)){
        if(m.message==WM_QUIT)return -1;
        a[0]=(int)m.wParam;a[1]=(m.lParam>>30)&1;
        if(m.message==WM_LBUTTONDOWN){
            a[0]=LOWORD(m.lParam);a[1]=HIWORD(m.lParam);return 3;
        }
        if(m.message==WM_CHAR)return 2;
        if(m.message==WM_KEYDOWN){
            if(m.wParam==VK_ESCAPE || (m.wParam>=VK_PRIOR && m.wParam<=VK_DOWN) ||
               m.wParam==VK_DELETE || m.wParam==VK_F1 || m.wParam==VK_F5)return 1;
        }
        TranslateMessage(&m);DispatchMessageW(&m);
    }
    if(IsIconic(window))return 4;
    GetClientRect(window,&bounds);a[0]=bounds.right;a[1]=bounds.bottom;
    return 0;
}
API int ns_paste(WCHAR *dst,int cap){
    if(!OpenClipboard(window))return 0;
    HANDLE h=GetClipboardData(CF_UNICODETEXT);
    const WCHAR *s=h?GlobalLock(h):NULL;
    if(s){lstrcpynW(dst,s,cap);GlobalUnlock(h);}
    CloseClipboard();return s!=NULL;
}
typedef struct {double x,y,a; int ch,fg,bg;} Mark;
API int ns_draw(const double *v,const char *data,size_t len,Mark *marks,int n,
                const double *lights,int lightCount,int cols,int rows){
    if(bounds.right!=W || bounds.bottom!=H){
        HBITMAP next=bitmap(bounds.right,bounds.bottom);
        if(!next)return 0;
        SelectObject(dc,next);if(back)DeleteObject(back);back=next;
        W=bounds.right;H=bounds.bottom;
    }
    GdiFlush();
    double fade=1-v[17];
    uint32_t bg=tone(233);
    if(fade<1)bg=rgb(.032*fade,.04*fade,.08*fade);
    for(size_t i=0;i<(size_t)W*H;i++)pixels[i]=bg;
    zoom=v[18];
    double w=9*zoom,ox=(W-cols*w)*.5,oy=(H+rows*2*w)*.5-2*w*v[10];
    double r=v[3]*w;
    if(r>0)glow(0,ox+v[1]*w,oy-2*v[2]*w,3.4*r,2*r,v[0]?37:99,.2*v[5]*fade);
    for(int i=0;i<lightCount;i++,lights+=5)
        glow(0,ox+(lights[0]+.5)*w,oy-(lights[1]+.5)*2*w,lights[2]*w,lights[2]*w,lights[3],lights[4]);
    PyObject scene={data,len,v};
    opacity=1;
    paintOrbit(0,&scene,CGPointMake(ox,oy),w,0,v[19]);
    for(int i=0;i<n;i++){
        Mark m=marks[i];if(m.a<.015)continue;
        int x=(int)round(ox+m.x*w),y=(int)round(H-oy+m.y*2*w);
        if(x<0||x>=W||y<0||y>=H)continue;
        if(m.bg<0){
            for(int j=0;j<(-m.bg*w*.01) && x+j<W;j++)blend(x+j,y+8,tone(m.fg),m.a);
            continue;
        }
        double *p=palette[m.fg&255];
        SetTextColor(dc,RGB(byte(p[0]*m.a),byte(p[1]*m.a),byte(p[2]*m.a)));
        if(m.bg!=233){
            p=palette[m.bg&255];SetBkColor(dc,RGB(byte(p[0]),byte(p[1]),byte(p[2])));
            SetBkMode(dc,OPAQUE);
        }
        WCHAR text[2]={(WCHAR)m.ch,0};
        if(m.ch>65535){text[0]=0xd800+((m.ch-65536)>>10);text[1]=0xdc00+(m.ch&1023);}
        TextOutW(dc,x,y,text,text[1]?2:1);
        if(m.bg!=233)SetBkMode(dc,TRANSPARENT);
    }
    HDC screen=GetDC(window);BitBlt(screen,0,0,W,H,dc,0,0,SRCCOPY);ReleaseDC(window,screen);
    return 1;
}
