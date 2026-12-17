// Nightshift for macOS. AppKit owns the window and input, Python owns the quiz.
#import <Python3/Python.h>
#import <AppKit/AppKit.h>
#import <CoreText/CoreText.h>
#import <QuartzCore/QuartzCore.h>

static PyObject *player;
#include "Palette.h"
static void ink(CGContextRef ctx, int col, double alpha) {
    CGFloat *p = palette[col & 255];
    CGContextSetRGBFillColor(ctx,p[0],p[1],p[2],alpha);
}

#include "Atmosphere.h"
#include "Orbit.h"

static BOOL startPlayer(NSString *root) {
    Py_IsolatedFlag=1;
    Py_DontWriteBytecodeFlag=1;
    Py_SetProgramName(L"/Library/Developer/CommandLineTools/usr/bin/python3");
    Py_Initialize();
    PyObject *path = PyUnicode_DecodeFSDefault(root.fileSystemRepresentation);
    PyList_Insert(PySys_GetObject("path"),0,path);
    Py_DECREF(path);
    PyObject *module = PyImport_ImportModule("mac_pixel");
    if (module) {
        player = PyObject_CallMethod(module,"Player",NULL);
        Py_DECREF(module);
    }
    if (!player) PyErr_Print();
    return player!=NULL;
}

static void stopPlayer(void) {
    if (!player) return;
    PyObject *result = PyObject_CallMethod(player,"close",NULL);
    if (!result) PyErr_Print();
    Py_XDECREF(result);
    Py_CLEAR(player);
}

@interface TerminalView : NSView <NSDraggingDestination>
- (void)installSky:(CALayer *)parent;
- (void)startClock;
- (void)stopClock;
@end

@implementation TerminalView {
    CALayer *_pages[2];
    CADisplayLink *_clock;
    NSTimer *_fallback;
    double _lastTick, _displayTime;
    int _cell;
    CTFontRef _font, _bold, _art, _wordmark;
    CGFloat _titleRow;
    CGGlyph _glyphs[65536];
    BOOL _known[65536];
    NSMutableDictionary<NSString *,id> *_fallbackLines;
    BOOL _failed;
    double _sheen;
    BOOL _logo;
    BOOL _reduce, _manualReduce, _stats, _idle, _canReplay;
    double _sampleStart, _sampleDrawTime, _lastDraw, _worstGap;
    unsigned _draws;
    NSTrackingArea *_tracking;
    NSMutableArray<NSValue *> *_targets;
    CGPoint _pointer;
    BOOL _pointing, _showHand;
    double _hoverSince;
    NSInteger _hoverIndex, _burstIndex;
}
- (instancetype)initWithFrame:(NSRect)frame {
    if ((self=[super initWithFrame:frame])) {
        _targets=[NSMutableArray array];
        _hoverIndex=-1;
        self.wantsLayer=YES;
        self.layerContentsRedrawPolicy=NSViewLayerContentsRedrawDuringViewResize;
        [self setCell:8];
        [self readMotionPreference:nil];
        [NSWorkspace.sharedWorkspace.notificationCenter addObserver:self
            selector:@selector(readMotionPreference:)
            name:NSWorkspaceAccessibilityDisplayOptionsDidChangeNotification object:nil];
        [self registerForDraggedTypes:@[NSPasteboardTypeFileURL]];
    }
    return self;
}
- (void)updateTrackingAreas {
    [super updateTrackingAreas];
    if(_tracking) [self removeTrackingArea:_tracking];
    _tracking=[[NSTrackingArea alloc] initWithRect:NSZeroRect
        options:NSTrackingMouseMoved|NSTrackingMouseEnteredAndExited|NSTrackingActiveInKeyWindow|NSTrackingInVisibleRect
        owner:self userInfo:nil];
    [self addTrackingArea:_tracking];
}
- (NSInteger)hitIndex:(CGPoint)point {
    for(NSUInteger i=0;i<_targets.count;i++)
        if(CGRectContainsPoint(_targets[i].rectValue,point)) {
            CGRect rect=_targets[i].rectValue;
            if((NSInteger)i==_burstIndex &&
               hypot(point.x-CGRectGetMidX(rect),point.y-CGRectGetMidY(rect))>rect.size.width/2) continue;
            return (NSInteger)i;
        }
    return -1;
}
- (void)mouseMoved:(NSEvent *)event {
    _pointing=YES;
    _pointer=[self convertPoint:event.locationInWindow fromView:nil];
    [self setNeedsDisplay:YES];
}
- (void)mouseEntered:(NSEvent *)event { [self mouseMoved:event]; }
- (void)mouseExited:(NSEvent *)event {
    _pointing=NO;
    if(_showHand) [NSCursor.arrowCursor set];
    _showHand=NO;
}
- (void)mouseDown:(NSEvent *)event {
    if(_failed || self.inLiveResize) return;
    NSInteger index=[self hitIndex:[self convertPoint:event.locationInWindow fromView:nil]];
    if(index<0 || (event.clickCount!=1 && index!=_burstIndex)) return;
    [_targets removeAllObjects];
    PyObject *result=PyObject_CallMethod(player,"click","id",(int)index,CACurrentMediaTime());
    if(!result) { [self pythonError]; return; }
    BOOL keep=PyObject_IsTrue(result);
    Py_DECREF(result);
    if(!keep) [NSApp terminate:nil];
    [self setNeedsDisplay:YES];
}
- (void)hover:(PyObject *)scene origin:(CGPoint)o time:(double)now context:(CGContextRef)ctx {
    _burstIndex=-1;
    PyObject *items=PyTuple_GET_ITEM(scene,SceneTargets);
    for(Py_ssize_t i=0;i<PyList_GET_SIZE(items);i++) {
        PyObject *v=PyList_GET_ITEM(items,i);
        CGRect rect=CGRectMake(o.x+num(v,0)*_cell,o.y-(num(v,1)+num(v,3))*2*_cell,
                               num(v,2)*_cell,num(v,3)*2*_cell);
        if(PyUnicode_CompareWithASCIIString(PyTuple_GET_ITEM(v,4),"burst")==0)
            _burstIndex=i;
        [_targets addObject:[NSValue valueWithRect:rect]];
    }
    NSInteger index=(_pointing && self.window.isKeyWindow) ? [self hitIndex:_pointer] : -1;
    if(index!=_hoverIndex) {
        _hoverIndex=index;
        _hoverSince=now;
    }
    if(index<0) return;
    if(!_showHand) [NSCursor.pointingHandCursor set];
    _showHand=YES;

}
- (void)readMotionPreference:(NSNotification *)note {
    _reduce=_manualReduce || NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion;
    [self setNeedsDisplay:YES];
}
- (void)setCell:(int)value {
    _cell = MAX(6, MIN(value,20));
    [_targets removeAllObjects];
    if (_font) CFRelease(_font);
    if (_bold) CFRelease(_bold);
    if (_art) CFRelease(_art);
    if (_wordmark) CFRelease(_wordmark);
    _art = CTFontCreateWithName(CFSTR("Menlo-Bold"),_cell/1.2041,NULL);
    _bold = CTFontCreateWithName(CFSTR("Menlo-Bold"),1.045*_cell/0.60205,NULL);
    _font = CTFontCreateWithName(CFSTR("Menlo"),1.045*_cell/0.60205,NULL);
    _wordmark = CTFontCreateWithName(CFSTR("Menlo"),1.15*_cell/0.60205,NULL);
    memset(_known,0,sizeof(_known));
    _fallbackLines=[NSMutableDictionary dictionary];
    [self setNeedsDisplay:YES];
}
- (void)dealloc {
    if (_font) CFRelease(_font);
    if (_bold) CFRelease(_bold);
    if (_art) CFRelease(_art);
    if (_wordmark) CFRelease(_wordmark);
}
- (BOOL)isOpaque { return NO; }
- (void)installSky:(CALayer *)parent {
    for(int i=0;i<2;i++) {
        _pages[i]=[CALayer layer];
        _pages[i].masksToBounds=YES;
        [_pages[i] addSublayer:[CALayer layer]];
        [parent addSublayer:_pages[i]];
    }
}
- (BOOL)acceptsFirstResponder { return YES; }
- (void)startClock {
    PyObject *result=PyObject_CallMethod(player,"warm","ii",
        (int)((self.bounds.size.width-12)/_cell),(int)((self.bounds.size.height-8)/(_cell*2)));
    if(!result) { [self pythonError]; return; }
    Py_DECREF(result);
    _clock = [self displayLinkWithTarget:self selector:@selector(refresh:)];
    _clock.preferredFrameRateRange=CAFrameRateRangeMake(30,60,60);
    [_clock addToRunLoop:NSRunLoop.mainRunLoop forMode:NSRunLoopCommonModes];
    // Some remote desktops provide no display link.
    _fallback = [NSTimer timerWithTimeInterval:1./60 target:self selector:@selector(refresh:) userInfo:nil repeats:YES];
    [NSRunLoop.mainRunLoop addTimer:_fallback forMode:NSRunLoopCommonModes];
}
- (void)stopClock {
    [_clock invalidate]; _clock=nil;
    [_fallback invalidate]; _fallback=nil;
}
- (void)refresh:(id)sender {
    double now = CACurrentMediaTime();
    if (sender==_clock) {
        _lastTick=now;
        _displayTime=_clock.targetTimestamp;
    }
    else if (now-_lastTick<.12) return;
    else _displayTime=now;
    // Keep polling pending saves and grading even when the sky is still.
    if ((_idle || _reduce) && now-_lastDraw<.1 && !_showHand) return;
    if (!_failed && self.window.isVisible && !self.window.isMiniaturized)
        [self setNeedsDisplay:YES];
}
- (void)pythonError {
    _failed=YES;
    PyErr_Print();
    dispatch_async(dispatch_get_main_queue(),^{
        NSAlert *error = [NSAlert new];
        error.messageText=@"Nightshift couldn't finish drawing.";
        error.informativeText=@"Close this window and reopen Nightshift. The terminal launcher is still available.";
        [error runModal];
        [NSApp terminate:nil];
    });
}
- (void)drawFallback:(PyObject *)ch at:(CGPoint)pos context:(CGContextRef)ctx {
    NSString *value=[NSString stringWithUTF8String:PyUnicode_AsUTF8(ch)];
    if (!value) return;
    CTLineRef line=(__bridge CTLineRef)_fallbackLines[value];
    if (!line) {
        NSDictionary *attrs=@{(__bridge NSString *)kCTFontAttributeName:(__bridge id)_font,
            (__bridge NSString *)kCTForegroundColorFromContextAttributeName:@YES};
        NSAttributedString *run=[[NSAttributedString alloc] initWithString:value attributes:attrs];
        line=CTLineCreateWithAttributedString((__bridge CFAttributedStringRef)run);
        if (_fallbackLines.count>1024) [_fallbackLines removeAllObjects];
        _fallbackLines[value]=CFBridgingRelease(line);
    }
    CGContextSetTextPosition(ctx,pos.x,pos.y);
    CTLineDraw(line,ctx);
}
- (void)paint:(PyObject *)commands context:(CGContextRef)ctx origin:(CGPoint)o {
    const CGFloat w=_cell,h=w*2;
    CGRect clip=CGContextGetClipBoundingBox(ctx);
    CGFloat first=CGRectGetMinX(clip)-2*w, lastX=CGRectGetMaxX(clip);
    CGFloat base = round((h-CTFontGetAscent(_font)-CTFontGetDescent(_font))*.5+CTFontGetDescent(_font));
    int last=-1;
    double opacity=-1;
    for (Py_ssize_t i=0;i<PyList_GET_SIZE(commands);i++) {
        PyObject *cmd=PyList_GET_ITEM(commands,i);
        CGFloat left=o.x+PyFloat_AsDouble(PyTuple_GET_ITEM(cmd,0))*w;
        if (left>lastX) continue;
        CGFloat row=num(cmd,1);
        CGFloat bottom=o.y-(row+1)*h;
        PyObject *ch=PyTuple_GET_ITEM(cmd,2);
        int fg=(int)PyLong_AsLong(PyTuple_GET_ITEM(cmd,3));
        int bg=(int)PyLong_AsLong(PyTuple_GET_ITEM(cmd,4));
        double a=PyFloat_AsDouble(PyTuple_GET_ITEM(cmd,5));
        if (bg<0) {
            // A tapered streak with a bright head and a dim tail. Clip
            // naturally at the viewport instead of snapping to the grid.
            CGFloat length=-bg*w*.01;
            if(left+length<first) continue;
            for(int j=0;j<8;j++) {
                double fade=1-j/8.;
                ink(ctx,fg,a*fade*fade);
                CGFloat thickness=.55+fade*w*.085;
                CGContextFillRect(ctx,CGRectMake(left+j*length/8,bottom+h*.5-thickness*.5,
                                                length/8+.25,thickness));
            }
            last=-1;
            continue;
        }
        if(left<first) continue;
        if (bg!=233) {
            ink(ctx,bg,a);
            CGContextFillRect(ctx,CGRectMake(left,bottom,w,h));
            last=-1;
        }
        if (!PyUnicode_GET_LENGTH(ch)) continue;
        Py_UCS4 c=PyUnicode_READ_CHAR(ch,0);
        if (c==' ') continue;
        if (last!=fg || opacity!=a) { ink(ctx,fg,a); last=fg; opacity=a; }
        if (c==0x2588) {
            // Keep adjacent blocks continuous at fractional page offsets.
            CGRect block=CGRectMake(left,bottom,w+.25,h);
            CGContextFillRect(ctx,block);
            if(_logo && !_reduce) {
                double d=(left-_sheen+.22*(o.y-bottom))/(w*7);
                if(fabs(d)<1) {
                    ink(ctx,231,.52*a*smooth(1-fabs(d)));
                    CGContextFillRect(ctx,block);
                    last=-1;
                }
            }
            continue;
        }
        if (c==0x2500 || c==0x2501) {
            CGFloat thick=c==0x2501 ? 1.2 : 1;
            CGContextFillRect(ctx,CGRectMake(left,bottom+h/2-thick/2,w,thick)); continue;
        }
        if (c==0x2502 || c==0x2503) {
            CGFloat thick=c==0x2503 ? 2 : 1;
            CGContextFillRect(ctx,CGRectMake(left+w/2-thick/2,bottom,thick,h)); continue;
        }
        // Match box corners to the continuous one-point rules at every zoom.
        if ((c>=0x256d && c<=0x2570) || c==0x251c || c==0x2524) {
            CGFloat midX=left+w/2, midY=bottom+h/2;
            BOOL toRight=(c==0x256d || c==0x2570 || c==0x251c);
            BOOL toTop=(c==0x256f || c==0x2570);
            if (c==0x251c || c==0x2524) {
                CGContextFillRect(ctx,CGRectMake(midX-.5,bottom,1,h));
                CGContextFillRect(ctx,CGRectMake(toRight ? midX : left,midY-.5,w/2,1));
            } else {
                CGFloat *rgb=palette[fg & 255];
                CGContextSetRGBStrokeColor(ctx,rgb[0],rgb[1],rgb[2],a);
                CGContextSetLineWidth(ctx,1);
                CGContextBeginPath(ctx);
                CGContextMoveToPoint(ctx,toRight ? left+w : left,midY);
                CGFloat edge=toTop ? bottom+h : bottom;
                CGContextAddArcToPoint(ctx,midX,midY,midX,edge,w*.38);
                CGContextAddLineToPoint(ctx,midX,edge);
                CGContextStrokePath(ctx);
            }
            continue;
        }
        CGPoint pos=CGPointMake(left,bottom+base);
        if (c<65536 && PyUnicode_GET_LENGTH(ch)==1) {
            if (!_known[c]) {
                UniChar u=(UniChar)c;
                CTFontGetGlyphsForCharacters(_font,&u,&_glyphs[c],1);
                _known[c]=YES;
            }
            if (_glyphs[c]) {
                // Only moving disaster letters supply angle and stretch.
                // Pivot on the glyph center and preserve its original font.
                if(PyTuple_GET_SIZE(cmd)==8) {
                    CGContextSaveGState(ctx);
                    CGContextTranslateCTM(ctx,left+.5*w,bottom+.5*h);
                    CGContextRotateCTM(ctx,num(cmd,6));
                    CGFloat stretch=num(cmd,7);
                    CGContextScaleCTM(ctx,1/sqrt(stretch),stretch);
                    CGPoint local=CGPointMake(-.575*w,base-.5*h-.06*w);
                    CTFontDrawGlyphs(_wordmark,&_glyphs[c],&local,1,ctx);
                    CGContextRestoreGState(ctx);
                    continue;
                }
                if(row==_titleRow && _titleRow>=0 && fg==231) {
                    if(_logo) {
                        pos.x-=.075*w;
                        pos.y-=.06*w;
                        CTFontDrawGlyphs(_wordmark,&_glyphs[c],&pos,1,ctx);
                        continue;
                    }
                    UniChar u=(UniChar)c;
                    CGGlyph bold;
                    if(CTFontGetGlyphsForCharacters(_bold,&u,&bold,1)) {
                        CTFontDrawGlyphs(_bold,&bold,&pos,1,ctx);
                        continue;
                    }
                }
                CTFontDrawGlyphs(_font,&_glyphs[c],&pos,1,ctx);
                continue;
            }
        }
        [self drawFallback:ch at:pos context:ctx];
        last=-1;
    }
}
- (void)render:(CGContextRef)ctx size:(CGSize)size time:(double)now {
    int cols=MAX(1,(int)((size.width-12)/_cell));
    int rows=MAX(1,(int)((size.height-8)/(_cell*2)));
    if(_pages[0]) CGContextClearRect(ctx,(CGRect){CGPointZero,size});
    else {
        ink(ctx,233,1);
        CGContextFillRect(ctx,(CGRect){CGPointZero,size});
    }
    if (_failed) return;
    PyObject *frames=PyObject_CallMethod(player,"frame","iidi",cols,rows,now,(int)_reduce);
    if (!frames) { [self pythonError]; return; }
    CGContextSetTextMatrix(ctx,CGAffineTransformIdentity);
    CGContextSetShouldSubpixelPositionFonts(ctx, true);
    CGContextSetShouldSubpixelQuantizeFonts(ctx, false);
    CGFloat x=round((size.width-cols*_cell)*.5);
    CGFloat top=round((size.height+rows*_cell*2)*.5);
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    [_targets removeAllObjects];
    _pages[1].hidden=PyList_GET_SIZE(frames)<2;
    _canReplay=NO;
    _idle=NO;
    for (Py_ssize_t i=0;i<MIN(2,PyList_GET_SIZE(frames));i++) {
        PyObject *page=PyList_GET_ITEM(frames,i);
        if(!PyTuple_Check(page) || (PyTuple_GET_SIZE(page)!=3 && PyTuple_GET_SIZE(page)!=4) ||
           !PyTuple_Check(PyTuple_GET_ITEM(page,2)) ||
           PyTuple_GET_SIZE(PyTuple_GET_ITEM(page,2))!=SceneCount) {
            PyErr_SetString(PyExc_RuntimeError,"Rebuild Nightshift.app to match mac_pixel.py");
            break;
        }
        CGFloat dx=PyFloat_AsDouble(PyTuple_GET_ITEM(page,0))*size.width;
        CGContextSaveGState(ctx);
        CGContextClipToRect(ctx,CGRectMake(dx,0,size.width,size.height));
        CGPoint origin=CGPointMake(x+dx,top);
        PyObject *scene=PyTuple_GET_ITEM(page,2);
        double zoom=num(scene,SceneZoom);
        if(zoom!=1) {
            CGContextTranslateCTM(ctx,size.width*.5*(1-zoom),size.height*.5*(1-zoom));
            CGContextScaleCTM(ctx,zoom,zoom);
        }
        _canReplay=PyObject_IsTrue(PyTuple_GET_ITEM(scene,SceneCanReplay));
        _idle=PyObject_IsTrue(PyTuple_GET_ITEM(scene,SceneIdle));
        _titleRow=num(scene,SceneTitleRow);
        origin.y-=num(scene,SceneRise)*_cell*2;
        _logo=num(scene,SceneRadius)>0;
        double sweep=fmod(num(scene,SceneTime)+5.1,8.4)/2.;
        _sheen=dx+size.width*(1.4*sweep-.22);
        atmosphere(ctx,scene,origin,_cell,size,_pages[i],dx);
        // A bounded subpixel glyph cache keeps the rotating microtype cheap.
        // Large UI glyphs still use fractional positions across the slide.
        CGContextSetShouldSubpixelQuantizeFonts(ctx,true);
        double scramble=PyTuple_GET_SIZE(page)==4 ? num(page,3) : 0;
        paintOrbit(ctx,scene,origin,_cell,_art,scramble);
        CGContextSetShouldSubpixelQuantizeFonts(ctx,num(scene,SceneOpening)<1 || PyList_GET_SIZE(PyTuple_GET_ITEM(scene,SceneLights))>10);
        if(PyList_GET_SIZE(frames)==1 && PyTuple_GET_SIZE(page)==3) [self hover:scene origin:origin time:now context:ctx];
        [self paint:PyTuple_GET_ITEM(page,1) context:ctx origin:origin];
        CGContextRestoreGState(ctx);
    }
    if(PyList_GET_SIZE(frames)==2) {
        // The light follows the actual seam, including accelerated switches.
        double offset=num(PyList_GET_ITEM(frames,0),0);
        double seam=size.width*(offset<0 ? 1+offset : offset);
        double strength=sin(M_PI*fabs(offset));
        int tint=offset<0 ? 123 : 183;
        glow(ctx,seam,size.height*.5,1.4*_cell,size.height*.93,tint,.32*strength);
        ink(ctx,tint,.72*strength);
        CGContextFillRect(ctx,CGRectMake(seam-.5,0,1,size.height));
    }
    if(_showHand && (!_pointing || _hoverIndex<0 || !_targets.count)) {
        if(self.window.isKeyWindow) [NSCursor.arrowCursor set];
        _showHand=NO;
    }
    [CATransaction commit];
    Py_DECREF(frames);
    if (PyErr_Occurred()) [self pythonError];
}
- (void)drawRect:(NSRect)rect {
    double now=CACurrentMediaTime();
    if(_stats && _lastDraw>0) _worstGap=MAX(_worstGap,now-_lastDraw);
    _lastDraw=now;
    [self render:NSGraphicsContext.currentContext.CGContext size:self.bounds.size time:MAX(_displayTime,now)];
    if(_stats) {
        _sampleDrawTime+=CACurrentMediaTime()-now;
        _draws++;
        double elapsed=now-_sampleStart;
        if(elapsed>=1) {
            self.window.title=[NSString stringWithFormat:@"Nightshift   ·   %.0f draws/s   ·   %.1f ms draw   ·   %.1f ms max gap",
                _draws/elapsed,1000*_sampleDrawTime/_draws,1000*_worstGap];
            _sampleStart=now;
            _sampleDrawTime=_worstGap=0;
            _draws=0;
        }
    }
}
- (void)send:(NSString *)kind text:(NSString *)text repeat:(BOOL)repeat {
    if (!text.length || _failed) return;
    _pointing=NO;
    [_targets removeAllObjects];
    [self setNeedsDisplay:YES];
    PyObject *arg=PyUnicode_FromString(text.UTF8String);
    if (!arg) { PyErr_Clear(); return; }
    PyObject *result=PyObject_CallMethod(player,"input","sOid",kind.UTF8String,arg,(int)repeat,CACurrentMediaTime());
    Py_DECREF(arg);
    if (!result) { [self pythonError]; return; }
    BOOL keep=PyObject_IsTrue(result);
    Py_DECREF(result);
    if (!keep) [NSApp terminate:nil];
}
- (void)keyDown:(NSEvent *)event {
    if (event.modifierFlags & NSEventModifierFlagCommand) return;
    NSString *text=event.characters;
    switch(event.keyCode) {
        case 123: text=@"left"; break;
        case 124: text=@"right"; break;
        case 125: text=@"down"; break;
        case 126: text=@"up"; break;
        case 115: text=@"home"; break;
        case 119: text=@"end"; break;
        case 116: text=@"pgup"; break;
        case 121: text=@"pgdn"; break;
        case 117: text=@"delete"; break;
        case 51: text=@"backspace"; break;
        case 53: text=@"esc"; break;
        case 36: case 76: text=@"enter"; break;
        case 48: text=@"tab"; break;
    }
    if (event.modifierFlags & NSEventModifierFlagControl) {
        NSDictionary *control=@{@"g":@"submit",@"r":@"previous",@"a":@"home",@"e":@"end",@"u":@"clear"};
        text=control[event.charactersIgnoringModifiers.lowercaseString];
    }
    [self send:@"key" text:text repeat:event.isARepeat];
}
- (void)paste:(id)sender {
    [self send:@"paste" text:[NSPasteboard.generalPasteboard stringForType:NSPasteboardTypeString] repeat:NO];
}
- (NSDragOperation)draggingEntered:(id<NSDraggingInfo>)sender { return NSDragOperationCopy; }
- (BOOL)performDragOperation:(id<NSDraggingInfo>)sender {
    NSURL *url=[sender.draggingPasteboard readObjectsForClasses:@[NSURL.class]
        options:@{NSPasteboardURLReadingFileURLsOnlyKey:@YES}].firstObject;
    if (!url.isFileURL) return NO;
    [self send:@"drop" text:url.path repeat:NO];
    return YES;
}
- (BOOL)validateMenuItem:(NSMenuItem *)item {
    if(item.action==@selector(replay:)) return !_reduce && _canReplay;
    if(item.action==@selector(reduceMotion:)) {
        item.state=_reduce ? NSControlStateValueOn : NSControlStateValueOff;
        return !NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion;
    }
    if(item.action==@selector(showStats:))
        item.state=_stats ? NSControlStateValueOn : NSControlStateValueOff;
    return YES;
}
- (void)shortcuts:(id)sender { [self send:@"key" text:@"help" repeat:NO]; }
- (void)replay:(id)sender {
    if(!_canReplay || _reduce || _failed) return;
    PyObject *result=PyObject_CallMethod(player,"replay","d",CACurrentMediaTime());
    if(!result) { [self pythonError]; return; }
    Py_DECREF(result);
    _canReplay=NO;
    [_targets removeAllObjects];
    [self setNeedsDisplay:YES];
}
- (void)reduceMotion:(id)sender {
    _manualReduce=!_manualReduce;
    [self readMotionPreference:nil];
}
- (void)showStats:(id)sender {
    _stats=!_stats;
    _sampleStart=CACurrentMediaTime();
    _draws=0;
    _sampleDrawTime=_worstGap=0;
    self.window.title=@"Nightshift";
}
- (void)bigger:(id)sender { [self setCell:_cell+1]; }
- (void)smaller:(id)sender { [self setCell:_cell-1]; }
- (void)resetZoom:(id)sender { [self setCell:8]; }
@end

@interface Delegate : NSObject <NSApplicationDelegate,NSWindowDelegate>
@property (strong) NSWindow *window;
@property (strong) TerminalView *view;
@end
@implementation Delegate
- (void)applicationDidFinishLaunching:(NSNotification *)note {
    NSMenu *menu = [NSMenu new];
    NSMenu *application = [[NSMenu alloc] initWithTitle:@"Nightshift"];
    [menu addItemWithTitle:@"Nightshift" action:nil keyEquivalent:@""].submenu=application;
    [application addItemWithTitle:@"Hide Nightshift" action:@selector(hide:) keyEquivalent:@"h"];
    [application addItemWithTitle:@"Quit Nightshift" action:@selector(terminate:) keyEquivalent:@"q"];
    NSMenu *edit=[[NSMenu alloc] initWithTitle:@"Edit"];
    [menu addItemWithTitle:@"Edit" action:nil keyEquivalent:@""].submenu=edit;
    [edit addItemWithTitle:@"Paste" action:@selector(paste:) keyEquivalent:@"v"];
    NSMenu *viewMenu=[[NSMenu alloc] initWithTitle:@"View"];
    [menu addItemWithTitle:@"View" action:nil keyEquivalent:@""].submenu=viewMenu;
    [viewMenu addItemWithTitle:@"Bigger Text" action:@selector(bigger:) keyEquivalent:@"="];
    [viewMenu addItemWithTitle:@"Smaller Text" action:@selector(smaller:) keyEquivalent:@"-"];
    [viewMenu addItemWithTitle:@"Actual Size" action:@selector(resetZoom:) keyEquivalent:@"0"];
    [viewMenu addItem:NSMenuItem.separatorItem];
    [viewMenu addItemWithTitle:@"Shortcuts" action:@selector(shortcuts:) keyEquivalent:@"/"];
    [viewMenu addItemWithTitle:@"Replay Launch" action:@selector(replay:) keyEquivalent:@"r"];
    [viewMenu addItemWithTitle:@"Reduce Motion" action:@selector(reduceMotion:) keyEquivalent:@""];
    [viewMenu addItemWithTitle:@"Show Frame Timing" action:@selector(showStats:) keyEquivalent:@"t"];
    [viewMenu addItem:NSMenuItem.separatorItem];
    [viewMenu addItemWithTitle:@"Minimize" action:@selector(performMiniaturize:) keyEquivalent:@"m"];
    [viewMenu addItemWithTitle:@"Close" action:@selector(performClose:) keyEquivalent:@"w"];
    NSApp.mainMenu=menu;
    NSApp.appearance=[NSAppearance appearanceNamed:NSAppearanceNameDarkAqua];
    NSRect available=NSScreen.mainScreen.visibleFrame;
    NSRect bounds=NSMakeRect(0,0,MIN(1240,available.size.width*.93),MIN(820,available.size.height-76));
    self.window=[[NSWindow alloc] initWithContentRect:bounds styleMask:NSWindowStyleMaskTitled |
        NSWindowStyleMaskClosable|NSWindowStyleMaskResizable|NSWindowStyleMaskMiniaturizable
        backing:NSBackingStoreBuffered defer:NO];
    self.window.title=@"Nightshift";
    self.window.titlebarAppearsTransparent=YES;
    self.window.titlebarSeparatorStyle=NSTitlebarSeparatorStyleNone;
    self.window.backgroundColor=[NSColor colorWithSRGBRed:8./255 green:10./255 blue:20./255 alpha:1];
    self.window.contentMinSize=NSMakeSize(412,288);
    self.window.delegate=self;
    self.window.releasedWhenClosed=NO;
    self.view=[[TerminalView alloc] initWithFrame:bounds];
    NSView *root=[[NSView alloc] initWithFrame:bounds];
    root.wantsLayer=YES;
    root.layer.backgroundColor=self.window.backgroundColor.CGColor;
    self.window.contentView=root;
    [self.view installSky:root.layer];
    self.view.autoresizingMask=NSViewWidthSizable|NSViewHeightSizable;
    [root addSubview:self.view];
    [self.window center];
    [self.window setFrameAutosaveName:@"NightshiftPixelWindow"];
    [self.window makeFirstResponder:self.view];
    [self.window makeKeyAndOrderFront:nil];
    [self.view startClock];
    [NSApp activate];
}
- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)application { return YES; }
- (void)applicationWillTerminate:(NSNotification *)note {
    [self.view stopClock];
    stopPlayer();
}
@end

int main(int argc,const char **argv) {
    @autoreleasepool {
        NSString *root=NSBundle.mainBundle.bundleURL.URLByDeletingLastPathComponent.path;
        NSApplication *app=[NSApplication sharedApplication];
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        setPalette();
        if (!startPlayer(root)) {
            NSAlert *alert=[NSAlert new];
            alert.messageText=@"Nightshift could not load the study app.";
            alert.informativeText=@"Keep this local tester inside the Nightshift project folder, next to mac_pixel.py.";
            [alert runModal];
            return 1;
        }
        Delegate *delegate=[Delegate new];
        app.delegate=delegate;
        [app run];
        (void)delegate.window;
    }
    return 0;
}
