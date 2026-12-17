"""Mac presentation layer. Keep the study layout in cells and animate at fractional positions."""
from copy import copy
from functools import lru_cache
from itertools import chain
from random import Random
import math
import struct
import random

from mac_bursts import Disaster, Infall, GAP, LIMIT, big_bang, wordmark
from quiz import Round
from student_workspace import Workspace
from motion import Pulse, Transition, Timeline
from nightshift import App, KEYS, QUIET_TIME, WINDOWS
from screen import BG, EMPTY, FPS, PANEL, LILAC, MINT, PEACH, PINK, WHITE, Screen, fit, wrap, width, MUTED
from space import ICE, GOLD, CYAN, VIOLET, _surface, ease, lit


@lru_cache(maxsize=24)
def projection(radius,written):
    """One immutable buffer per silhouette. Orbit.h consumes eight floats
    per sample, with coordinates expressed in ordinary terminal cells."""
    record=struct.Struct('=8f')
    samples=[]
    for i,j,palette,light,phase,rate in _surface(radius*2,written):
        if palette is None:
            # Dormant half-cells in the shadow, behind the foreground disk.
            if written:
                samples.append(record.pack(i*.5,j*.5,7,0,0,0,0,0))
            continue
        kind=1 if palette is GOLD else 2 if palette is CYAN else 0
        arrival=.445+.055*math.sin(i*97+j*13)+(.10 if kind==1 else 0)
        samples.append(record.pack(i*.5,j*.5,kind,light,phase,rate,arrival,
                                   math.sin(i*11+j*31)))
    # The existing halo already extends beyond the visible limb. The
    # separate particle pass is the only thing that needs to travel farther.
    return b''.join(samples)


class MacApp(App):
    reveal=0.0

    def canvas(self,cols,rows):
        return Canvas(cols,rows,self)

    def header(self,s,title,subtitle,color=LILAC):
        s.badge=None
        y=max(1,(s.h-24)//2) if self.page=='quiz' else min(5,s.h//10)
        if self.page=='frq' and self.practice.mode=='list':
            y=max(y,(s.h-2*len(self.practice.deck.questions)-7)//2)
        elif self.page=='import':
            y=max(1,(s.h-12)//2)
        elif self.page=='error':
            y=min(2,y)
        s.title_row=y
        ink=ICE if self.written and color==LILAC else color
        study=self.page=='quiz' or (self.page=='frq' and self.practice.mode!='failed')
        if self.page=='quiz' and self.round.mode=='Study':
            subtitle=subtitle.split(None,1)[1]
        elif self.page=='frq':
            if self.practice.mode=='list':
                subtitle=f'FRQ  {self.practice.index+1} / {len(self.practice.deck.questions)}'
            elif self.practice.mode=='report':
                subtitle=subtitle.removeprefix('PRACTICE SCORE').strip()
        if (study or self.page in ('prompt','import')) and width(title)+width(subtitle)+4<=self.w:
            s.put(self.x,y,title,WHITE)
            s.put(self.x+self.w-width(subtitle),y,subtitle,ink)
            return y+1+int(s.h>=21)
        s.put(self.x,y,fit(title,self.w),WHITE)
        s.put(self.x,y+1,fit(subtitle,self.w),ink)
        return y+2+int(s.h>=21)

    def summary(self,s):
        results=self.round.results(self.deck)
        correct=sum(results)
        missed=len(results)-correct
        flagged=sum(ok and i in self.round.flags for i,ok in zip(self.round.order,results))
        keys=[('R','Retry')] if missed or flagged else []
        end=s.hints(keys+[('Enter','Full quiz'),('S','Shuffle'),('Esc','Library'),('Q','Quit')])
        r=min(12,(s.w-3)//5,end-10)
        y=(end-4)//2
        if r>=5:
            s.title_row=max(0,(end-r-10)//2)
            cy=s.title_row+3+r//2
            y=cy+(r+1)//2+3
            s.sky=(s.title_row+1,y-1)
            s.orbit_surface(s.w//2,cy,r,False,self.frame/FPS)
        s.center(y,fit(self.deck.title,self.w),WHITE)
        s.center(y+2,f'{correct} / {len(results)}   ·   {correct/len(results):.0%}',MINT)
        details=[f'{n} {label}' for n,label in ((missed,'missed'),(flagged,'flagged')) if n]
        s.center(y+3,'   ·   '.join(details) or 'Perfect round',MUTED)

    def home(self,s,tick):
        actions=[('↑ ↓','Show / select decks'),('-','Hide decks'),('F','Inspect planet'),('Enter','Open'),('← → / Tab','Switch library')]
        if not self.written:
            actions.append(('S','Shuffle'))
        actions.extend([('I','Import'),('P','Prompt'),('Space','Resume sky' if self.paused else 'Pause sky'),
                        ('⌘R','Replay launch'),('Q','Quit')])
        if WINDOWS and self.written:
            actions.append(('G','Grader setup'))
        actions.append(('W','Workspace'))
        s.library_alpha=ease((self.reveal-.46)/.54)
        end=s.hints(actions)
        self.w=min(self.w,62)
        self.x=x=(s.w-self.w)//2
        count=len(self.decks)
        shown=min(count,max(1,(end-8)//2),8)
        first=max(0,min(self.index-shown//2,count-shown))
        height=min(15,end-2*max(1,shown)-3)
        top=max(0,(end-height-2*max(shown,3)-4)//2)
        # Allocate the gap from spare rows, keeping every visible deck
        # and the footer inside the window at the smallest supported size.
        tabs=height+int(height>=9)
        gap=min(2,max(0,end-tabs-2*max(1,shown)-1))
        top=max(0,top-gap//2)
        mid=s.w//2
        accent=ICE if self.written else LILAC
        compact=max(2,min(height-4,int(s.w/6.8)))
        full=max(compact,min(int(s.h*.53),int((s.w-3)/(6.5 if self.written else 5.4))))
        r=full+(compact-full)*self.reveal
        cy=(s.h-1)*.5+(top+height//2-(s.h-1)*.5)*self.reveal
        s.sky=(1,s.h-2) if self.reveal==0 else (top+1,top+height)
        s.detail=(full,compact)
        seconds=self.frame/FPS
        if not self.written:
            angle=seconds*.57+.6
            mx,my=2.55*math.cos(angle),.80*math.sin(angle)
            if my>=0 or mx*mx+my*my>1:
                s.moon(mid+r*mx,cy+.5*r*my,my>=0)
        s.orbit_surface(mid,cy,r,self.written,seconds)
        above=max(.4,(s.h-1-full)*.5-3)
        s.title_row=above+(top-above)*self.reveal
        s.put(mid-11,round(s.title_row),' '*23)
        if not s.library_alpha:
            return
        y=top+tabs+gap
        for i,label in enumerate(('MCQ','FRQ')):
            pos=mid-6+i*9
            active=i==self.written
            s.put(pos-2,y,('> ' if active else '  ')+label,accent if active else MUTED)
            if not active:
                s.targets.append((pos-2,y-.2,6,1.4,'tab',0))
        y+=2
        if not count:
            s.center(y,'I   Import a deck',MUTED)
        for i in range(first,first+shown):
            deck,error=self.decks[i]
            active=i==self.index
            if active:
                s.focus=y
            s.put(x,y,' '*self.w)
            if active:
                s.put(x,y,'>',accent)
            status=''
            if deck:
                status=str(len(deck.questions))
                if self.written:
                    state,_=self.practice.status(deck)
                    if state!='NEW':
                        status=state.lower()
                else:
                    saved=Round.restore(deck,self.data.get(deck.key))
                    if saved:
                        status=(f'{sum(saved.results(deck))}/{len(saved.order)} ✓' if saved.finished
                                else f'{saved.position+1}/{len(saved.order)}')
            s.put(x+3,y,fit(deck.title if deck else error,self.w-6-width(status)),
                  WHITE if active else MUTED)
            s.put(x+self.w-width(status),y,status,accent if active else MUTED)
            s.targets.append((x-.5,y-.4,self.w+1,1.8,'deck',i))
            y+=2
        if self.note:
            s.center(min(y,end),fit(self.note,self.w),MINT)


@lru_cache(maxsize=512)
def sky_tile(tx,ty,layer):
    """Five stars per 32 by 16 cells per depth, stable across all cameras."""
    rng=Random(f'nightshift:{tx}:{ty}:{layer}')
    return tuple(((tx+rng.random())*32,(ty+rng.random())*16,
                  rng.random()*math.tau,rng.choice('...·+')) for _ in range(5))


OCCUPIED=(' ',WHITE,BG)


@lru_cache(maxsize=48)
def silhouette(radius,written):
    """Cache solid horizontal spans while preserving gaps between the rings."""
    spans=[]
    for i,j,*_ in _surface(radius,written):
        if spans and spans[-1][0]==j and spans[-1][2]==i:
            spans[-1][2]+=1
        else:
            spans.append([j,i,i+1])
    return tuple((j,left,right,[OCCUPIED]*(right-left)) for j,left,right in spans)


class Canvas(Screen):
    """Glyphs use terminal colors, with one floating-point cell as the unit of length."""
    def __init__(self, w, h, app=None):
        super().__init__(w, h)
        self.app = app
        self.title_row = -1
        self.can_replay = self.idle = False
        self.mesh = b""
        self.tilt = 0.
        self.targets = []
        self.shortcuts = []
        self.footer = h
        self.rise = 0
        self.caret = None
        self.dust = []
        self.overlay = []
        self.shift = (0,0)
        self.cards = []
        self.card_rows = set()
        self.lights = []
        self.time = 0

    def hints(self,items):
        self.shortcuts=list(items)
        self.footer=self.h-2-int(self.h>=21)
        typing=self.app.writing or self.app.page=='import' or getattr(self,'typing',False)
        label=('F1' if WINDOWS else '⌘/') if typing else '?'
        x=self.w-width(label)-2
        self.put(x,self.footer+1,label,MUTED)
        self.targets.append((x-.5,self.footer+.9,width(label)+1,1.2,'help',0))
        return self.footer

    def help_page(self):
        page=Canvas(self.w,self.h)
        items=self.shortcuts[:]
        if self.app.limit:
            items.append(('PgUp / PgDn','Scroll'))
        if self.app.writing or self.app.page=='import':
            items.append(('⌘V','Paste'))
        if len(items)>self.h-4 and hasattr(self,'library_alpha'):
            items=[('↑ ↓','Show / select decks'),('-','Hide decks'),('Enter','Open'),
                   ('← → / Tab','Switch library'),('F','Inspect planet'),('I / P','Import / prompt'),
                   ('W','Workspace'),('Space','Pause sky'),('⌘R','Replay launch'),('Q','Quit')]
        if WINDOWS:
            items=[({'⌘V':'Ctrl+V','⌘R':'F5'}.get(k,k),v) for k,v in items]
        elif self.h>=20:
            items.extend([('⌘+ / ⌘−','Text size'),('⌘0','Reset size'),('⌘T','Frame timing')])
        key_width=max((width(k) for k,_ in items),default=0)
        span=min(self.w-4,key_width+4+max((width(label) for _,label in items),default=0))
        x=(self.w-span)//2
        step=2 if self.h>=len(items)*2+6 else 1
        top=max(0,(self.h-step*len(items)-4)//2)
        page.center(top,'Shortcuts',WHITE)
        for i,(key,label) in enumerate(items):
            y=top+2+i*step
            page.put(x+key_width-width(key),y,key,ICE if self.app.written else LILAC)
            page.put(x+key_width+4,y,fit(label,span-key_width-4),189)
        page.center(self.h-2,'Esc   Back',MUTED)
        page.targets.append(((self.w-10)//2,self.h-2,11,1,'help',0))
        return page

    def prepare(self):
        app=self.app
        if not app or app.small:
            return
        if app.page=='frq' and app.practice.mode=='list':
            self.lines[self.footer]=[EMPTY]*self.w
        if hasattr(self,'orbit'):
            return
        if self.title_row>=0:
            # Preserve a quiet reading column, including short line endings
            # and blank lines between paragraphs. The side margins stay live.
            x,w=self.column if hasattr(self,'column') else (app.x,app.w)
            last=max((i for i,row in enumerate(self.lines[:self.footer])
                      if any(cell is not EMPTY for cell in row)),default=self.title_row)
            for row in self.lines[self.title_row:last+1]:
                for i in range(x-1,x+w+1):
                    if row[i] is EMPTY:
                        row[i]=(' ',WHITE,BG)
            if self.badge and w>=60:
                bx,by=self.badge
                for i in range(5):
                    opacity=(.5+.24*math.sin(6*self.time-i))*(1-i/5)
                    self.overlay.append((bx-i*.66,by+1,'·',ICE if app.written else LILAC,BG,opacity))
                self.lights.append((bx+1,by+1,3,ICE if app.written else LILAC,.19))
        if app.page=='frq' and app.practice.mode=='report' and self.title_row>=0:
            points=app.practice.entry['grade']['points']
            if self.badge and len(points)*2<app.w-10:
                for i,point in enumerate(points):
                    self.put(app.x+i*2,self.title_row+2,'━',MINT if point['earned'] else PINK)

    def orbit_surface(self,cx,cy,r,written,seconds):
        full,compact=getattr(self,'detail',(round(r),round(r)))
        if r==full or r==compact:
            self.mesh=projection(round(r),written)
        else:
            # Blend resolutions at the same physical radius so the smaller
            # planet doesn't flare white when full-size letters overlap.
            blend=ease(((full-r)/(full-compact)-.08)/.78)
            self.mesh=b''.join(struct.pack('=8f',r/detail,0,9,alpha,0,0,0,0)
                               +projection(detail,written)
                               for detail,alpha in ((full,(1-blend)*(r/full)**1.5),
                                                    (compact,blend)) if alpha>.001)
        self.orbit = (cx,cy,r,written)
        self.orbit_time = seconds
        # The compact occupancy mask keeps the dust behind solid surfaces.
        for j,left,right,cells in silhouette(round(r),written):
            y=round(cy+j)
            if 0<=y<self.h:
                a,b=cx+left,cx+right
                if 0<=a and b<=self.w:
                    self.lines[y][a:b]=cells
                elif a<self.w and b>0:
                    self.lines[y][max(0,a):min(b,self.w)]=cells[max(0,-a):self.w-a]

    def outline(self,x,w,panels,clip=None):
        # Reserve the same whitespace as Terminal. AppKit paints one continuous
        # surface per answer, including multi-line and partially scrolled rows.
        if hasattr(self,'editor_line'):
            y,n,_ = panels[0]
            self.cards.append((x-.45,y-.25,w+.9,n+.6,235,ICE))
            self.card_rows.update(range(y,y+n))
            self.put(x-1,y-1,' '*(w+2))
            return
        start,end = clip or (0,self.h)
        app=self.app
        focus=next((i for i,(_,_,ink) in enumerate(panels) if ink),0)
        for i,(y,n,accent) in enumerate(panels):
            lo,hi = max(y,start),min(y+n,end)
            if hi<=lo:
                continue
            for row in range(max(start,y-1),min(end,y+n+1)):
                self.put(x-1,row,' ',BG)
                self.put(x+w,row,' ',BG)
                if row<y or row>=y+n:
                    self.put(x,row,' '*w,BG)
            self.card_rows.update(range(lo,hi))
            rect=(x-.45,lo-.32,w+.9,hi-lo+.64)
            if accent:
                if app and app.page=='frq' and app.practice.mode=='list':
                    self.caret_light=len(self.lights)
                self.lights.append((x+1,lo,3,accent,.18))
            if app and app.page=='home':
                self.targets.append((*rect,'deck',app.index+i-focus))
            elif app and app.page=='frq' and app.practice.mode=='list':
                self.targets.append((*rect,'question',app.practice.index+i-focus))
            elif app and app.page=='quiz' and not app.round.feedback:
                self.targets.append((*rect,'choice',i))

    def page(self,offset,written,opening=1,brand=True):
        surfaces=list(self.cards)
        cmds=self.commands(surfaces,brand)
        cx,cy,r,_=getattr(self,'orbit',(self.w/2,self.h*.18,0,written))
        # Tuple order matches SceneField in mac/Atmosphere.h.
        return (offset,cmds,(written,cx+self.shift[0]+.5,cy+self.shift[1]+.5,
                             r,self.time,opening,surfaces,self.lights,
                             getattr(self,'reveal',self.h+1),self.title_row,self.rise,self.targets,
                             self.mesh,getattr(self,'orbit_time',self.time),self.tilt,
                             self.can_replay,self.idle,0.,1.))

    def visibility(self,x,y):
        # Interpolate the clear space mask so a moving star fades at a
        # text boundary, even if the star is much slower than one cell/s.
        left=math.floor(x)
        t=x-left
        # Beyond the viewport there are no UI masks. Never fade the sky
        # at a crop boundary that can move into view on the next frame.
        if not isinstance(y,int):
            y=round(y)
        if not 0<=y<self.h:
            return 1.
        if 1<=left<self.w-2:
            row=self.lines[y]
            if row[left] is not EMPTY or row[left+1] is not EMPTY:
                return 0.
            return (1-t)*(row[left-1] is EMPTY)+t*(row[left+2] is EMPTY)
        a=not 0<=left<self.w or self.free(left,y)
        b=not 0<=left+1<self.w or self.free(left+1,y)
        return (1-t)*a+t*b

    def free(self, x, y):
        i, j = round(x), round(y)
        if not (0 <= j < self.h and 0 <= i < self.w):
            return False
        row = self.lines[j]
        return row[i] is EMPTY and (i == 0 or i == self.w-1 or
                                    (row[i-1] is EMPTY and row[i+1] is EMPTY))

    def starfield(self, tick, flight=None):
        seconds = self.time = tick/FPS
        self.prepare()
        # Move the planet, its rings and moon as one finely positioned layer.
        # Use only the slack around the silhouette so it never enters the UI.
        if hasattr(self,'orbit') and self.orbit[2]>=5:
            dx,dy = .55*math.sin(.68*seconds),.24*math.sin(.92*seconds)
            self.shift = dx,dy
            self.overlay = [(x+dx,y+dy,*v) for x,y,*v in self.overlay]
            self.dust = [(x+dx,y+dy,*v) for x,y,*v in self.dust]
            self.lights = [(x+dx,y+dy,*v) for x,y,*v in self.lights]
        # A pair of glints follow the projected ring. Hide the far arc
        # behind the globe, with a tapered trail in fractional cells.
        if hasattr(self,'orbit') and self.orbit[2]>=5 and flight is None and self.sky[0]>0:
            cx,cy,r,written = self.orbit
            self.tilt=(.048 if written else .061)*math.sin(seconds*.51)
            ct,st=math.cos(self.tilt),math.sin(self.tilt)
            for k in range(2):
                angle = seconds*(.72+.32*k)+k*3.4
                for j in range(26):
                    a = angle-j*.012
                    if written:
                        x,y = .83*math.cos(a),.83*math.sin(a)
                        if k:
                            x,y = 2.48*math.sin(a),.18*math.sin(a)+.06
                    else:
                        radius = 1.55+.57*k
                        u,v = radius*math.cos(a),radius*.245*math.sin(a)
                        x,y = .96*u+.28*v,-.28*u+.96*v
                        if v<0 and x*x+y*y<1:
                            continue
                    px,py = cx+(ct*x-st*y)*r+dx,cy+(st*x+ct*y)*r/2+dy
                    fade = (1-j/26)**2
                    if not j:
                        self.lights.append((px,py,4,87 if written else 215,.46))
                    self.overlay.append((px,py,'✦' if not j else '·',
                                         231 if j<3 else 123 if written else 222,BG,fade))
        if hasattr(self,'orbit') and flight is None and self.w>=70:
            # One short meteor every few seconds, fully faded before wrap.
            cycle = seconds/7.6
            p = (cycle%1)*14.5
            if p<1:
                strength=math.sin(math.pi*p)**2
                for j in range(24):
                    x = self.w*(.94 if int(cycle)%2 else .34)-p*self.w*.32+j*.56
                    y = self.sky[0]+p*min(8,self.h*.26)-j*.14
                    a = self.visibility(x,y)*strength*(1-j/24)**2
                    if a>0:
                        self.dust.append((x,y,'✦' if j==0 else '·',195,BG,a))
                        if not j:
                            self.lights.append((x,y,3,123,.45*a))
        self.stars()

    def sky_margin(self,zoom,extra=0):
        """Extra stars for the inverse camera bounds plus lens displacement."""
        if zoom>=1 and not extra:
            return ()
        return self.sky_stars((1/zoom-1)*.5,extra)

    def sky_stars(self,margin=0,extra=0):
        # Keep the camera centered when the window or font size changes.
        # Coordinates never wrap at the viewport or at tile boundaries.
        cx,cy=(self.w-1)*.5,(self.h-1)*.5
        outer=margin>0 or extra>0
        width=self.w*(.5+margin)+2+extra
        height=self.h*(.5+margin)+1+.5*extra
        for layer,speed in enumerate((.92,2.1,4.1)):
            drift=self.time*speed
            dy=.22*layer*math.sin(.37*self.time)
            for tx in range(math.floor((drift-width)/32),math.floor((drift+width)/32)+1):
                for ty in range(math.floor((-height-1)/16),math.floor((height+1)/16)+1):
                    for u,v,phase,glyph in sky_tile(tx,ty,layer):
                        dx=u-drift
                        if abs(dx)>width:
                            continue
                        offset=v+dy+.32*math.sin(.56*self.time+phase)
                        if abs(offset)>height:
                            continue
                        # Partition by current position, so the same star
                        # crosses the old screen edge exactly once.
                        outside=abs(dx)>self.w*.5+2 or abs(offset)>self.h*.5+1
                        if outside!=outer:
                            continue
                        x,y=cx+dx,cy+offset
                        clear=1
                        if not outside:
                            low=math.floor(y)
                            clear=(1-y+low)*self.visibility(x,low)+(y-low)*self.visibility(x,low+1)
                            if not clear:
                                continue
                        shine=(.5+.5*math.cos(phase+self.time*(1.25+.19*layer)))**4
                        alpha=clear*(.18+(.32+.09*layer)*shine)
                        yield x,y,glyph,(104,147,189)[layer],BG,alpha

    def stars(self):
        self.dust.extend(self.sky_stars())
        if hasattr(self,'orbit'):
            return
        # Keep a little motion in the narrow margins of reading panels.
        for x,rate,phase in ((0,2.85,.21),(self.w-1,-2.25,.73)):
            y = (self.h*phase+rate*self.time) % self.h
            lo=math.floor(y)
            alpha=(1-y+lo)*self.free(x,lo)+(y-lo)*self.free(x,lo+1)
            if alpha:
                self.dust.append((x,y,'·',183,BG,.88*alpha))

    def moon(self,x,y,front):
        if front:
            self.lights.append((x,y,3,159,.46))
            self.overlay.extend([(x-1,y,'·',81,BG,.9),(x,y,'●',195,BG,1)])
        else:
            self.dust.append((x,y,'o',105,BG,1))

    def comet(self,cx,cy,r,seconds):
        for i in range(48,-1,-1):
            theta = 2.4*seconds-i*.028
            x = 2.24*r*math.cos(theta)
            y = .48*r*math.sin(theta)-.08*x
            if math.sin(theta)<0 and x*x+4*y*y<r*r:
                continue
            if i==0:
                self.lights.append((cx+x,cy+y,4,222,.52))
            glyph,color,_ = lit(1-i/51,GOLD)
            self.overlay.append((cx+x,cy+y,glyph,color,BG,1-i/56))

    def grid(self,surfaces=None):
        start,end = getattr(self,'sky',(0,0))
        if hasattr(self,'orbit') and getattr(self,'library_alpha',None)==0:
            # Inspect has a single shortcut hint. The orbit lives in the mesh.
            rows=((self.footer+1,self.lines[self.footer+1]),)
        else:
            rows=enumerate(self.lines)
        for y,row in rows:
            dx,dy = self.shift if start<=y<end else (0,0)
            card = y in self.card_rows
            run = 0
            for x,cell in enumerate(row):
                if cell is EMPTY or cell is OCCUPIED:
                    continue
                c,fg,bg=cell
                if card and bg==PANEL and fg==WHITE and not hasattr(self,'editor_line'):
                    fg=189
                if bg in (17,53) or (card and bg!=MINT):
                    bg=BG
                elif bg in (237,235,60,23) and surfaces is not None:
                    if x>=run:
                        run=x+1
                        while run<self.w and row[run][2]==bg:
                            run+=1
                        surfaces.append((x+.06,y-.06,run-x-.12,1.12,bg,-1))
                    bg=BG
                if bg!=BG or c not in (' ',''):
                    a=getattr(self,'library_alpha',1) if y!=self.footer+1 else 1
                    glyph_y=self.caret[2] if self.caret and (x,y)==self.caret[:2] else y
                    yield (x+dx,glyph_y+dy+.7*(1-a),c,fg,bg,a)

    def commands(self,surfaces=None,brand=True):
        return self.dust + list(self.grid(surfaces)) + self.overlay + (wordmark(self) if brand else [])


def event(target,t,source,direction=1):
    """Only the central object collapses. The sky keeps its velocity."""
    incoming=t>=.5
    view=target if incoming else source
    cx,cy,r,written=view.orbit
    cx+=view.shift[0]
    cy+=view.shift[1]
    # Keep the singularity continuous even with unequal deck counts.
    other=source if incoming else target
    ox,oy=other.orbit[:2]
    blend=.5*ease(1-abs(2*t-1))
    view.shift=(view.shift[0]+blend*(ox+other.shift[0]-cx),
                view.shift[1]+blend*(oy+other.shift[1]-cy))
    cx=view.orbit[0]+view.shift[0]
    cy=view.orbit[1]+view.shift[1]
    phase=2*t-1
    unfold=abs(phase)
    visibility=ease(unfold/.84)
    opening=unfold
    offset,cmds,scene=view.page(0,written,opening,brand=False)
    out=[]
    # Crossfade only differences in the text and orbit masks. Common
    # stars keep full brightness without doubling their composited alpha.
    blend=ease(t)
    sky={}
    for layer,weight in ((source,1-blend),(target,blend)):
        for x,y,c,f,b,a in layer.dust:
            key=(x,y,c,f,b)
            sky[key]=sky.get(key,0)+a*weight
    # A smooth tidal bend passes through the entire field. Stars retain
    # their depth and momentum on both sides of the central flash.
    strength=math.sin(math.pi*t)**2
    # A rotating field can expose a corner even without a camera zoom.
    reach=strength*(.16*math.hypot(view.w,2*view.h)+7)
    for x,y,c,f,b,a in view.sky_margin(1,reach):
        sky[x,y,c,f,b]=a
    for (x,y,c,f,b),a in sky.items():
        dx,dy=x-cx,2*(y-cy)
        dist=math.hypot(dx,dy)
        depth={104:.58,147:.79,189:1.0}.get(f,.73)
        bend=strength*(.082+.22*math.exp(-dist/42))*depth
        radial=bend*math.sin(math.tau*t-.025*dist)
        # Top-of-frame motion follows the pressed arrow. Deeper stars
        # move less. The underlying sky clock continues through the lens.
        bend*=direction
        sx=x+dx*radial-dy*bend
        sy=y+(dy*radial+dx*bend)/2
        out.append((sx,sy,c,f,b,min(1,a*(1+1.2*strength))))
        # Trace the bend across the whole field, with a continuous fade at
        # each endpoint. Keep the underlying star alive throughout.
        if strength>.02:
            for j in range(1,5):
                lag=(.11+.09*depth)*j*strength
                out.append((sx+lag*dy*bend,sy-lag*dx*bend/2,'·',
                            ICE if target.orbit[3] else LILAC,BG,
                            strength*a*(1-j/5)**1.4))
    if visibility:
        for x,y,c,fg,bg,a in cmds[len(view.dust):]:
            out.append((x+(cx-x)*.08*(1-visibility),y+(cy-y)*.12*(1-visibility),
                        c,fg,bg,a*visibility))
    # The nearer letters accelerate first. Preserve the baseline on both
    # ends, bend toward the shared center, and fade at the point of capture.
    for x,y,c,fg,bg,a in wordmark(view):
        dx,dy=x-cx,2*(y-cy)
        distance=math.hypot(dx,dy)
        delay=.13*min(1,abs(dx)/10)
        travel=ease((1-unfold-delay)/(1-delay))
        fall=travel**(1.65+.055*distance)
        pinch=1-fall**1.35
        opacity=ease((1-fall)/.46)
        bend=direction*.34*fall*(1-fall)
        out.append((cx+dx*pinch-dy*bend,cy+.5*(dy*(1-fall)+dx*bend),c,fg,bg,opacity))
    lights=scene[7]
    lights[:]=[(x,y,l,c,a*visibility) for x,y,l,c,a in lights]
    # A compressed, tilted line of light carries color between the worlds.
    # Use the same center, scale and tilt on both sides of the handoff.
    mix=ease(t)
    radius=source.orbit[2]*(1-mix)+target.orbit[2]*mix
    slope=(-.28+.35*mix) if target.orbit[3] else (.07-.35*mix)
    flare=math.exp(-24*phase*phase)
    cool=ICE if target.orbit[3] else LILAC
    warm=LILAC if target.orbit[3] else ICE
    lights.extend([(cx,cy,1.15*radius,189,.29*strength),
                   (cx,cy,2+.31*radius,WHITE,.8*flare)])
    if strength>.001:
        # Narrow caustics trace the outer edge, strongest at grazing angles.
        for i in range(2):
            side=2*i-1
            tint=warm if i==0 else cool
            for j in range(45):
                f=(j+.5)/45
                a=math.pi*(f-.5)
                dx=side*radius*(.16+.95*unfold)*math.cos(a)
                dy=radius*(.04+unfold)*math.sin(a)
                glint=math.exp(-65*(f-.5-direction*side*phase*.69)**2)
                alpha=strength*(.16+.72*glint)*math.cos(a)**2
                out.append((cx+dx,cy+.5*(dy+slope*dx),'+' if glint>.96 else '·',
                            WHITE if glint>.79 else tint,BG,alpha))
            # The narrow flash only appears as the last light collapses.
            for j in range(1,33):
                f=j/33
                dx=side*radius*(.95+.88*flare)*f
                alpha=flare*(1-f)**2
                out.append((cx+dx,cy+.5*dx*slope,'-' if j<9 else '·',
                            231 if j<6 else tint,BG,alpha))
        out.append((cx,cy,'✦',WHITE,BG,flare))
    return offset,out,scene


def accents(canvas, app, pulse, now):
    """Leave the type and answer rows fixed while the accents travel around them."""
    t = pulse.advance(now)
    kind = pulse.kind
    color = {'correct':MINT,'miss':PINK,'flag':PEACH,'score':MINT}.get(kind,ICE if app.written else LILAC)
    left,right = app.x,app.x+app.w-1
    focus = getattr(canvas,'focus',None)
    badge = getattr(canvas,'badge',None)
    emit = canvas.overlay.append
    fade = min(1,6*(1-t))
    if kind=='type':
        y = getattr(canvas,'editor_line',None)
        if y is not None:
            for j,c in enumerate('*─··'):
                x = left+15+(app.w-28)*t-j
                if canvas.lines[y][round(x)][0]==' ':
                    emit((x,y,c,(WHITE,ICE,80,37)[j],BG,fade))
        else:
            emit((left-1,canvas.h/2,'*',color,BG,fade))
        return
    if badge:
        x,y = badge
        emit((x+3+3*math.cos(t*math.tau),y+1+math.sin(t*math.tau),'*',color,BG,fade))
    if kind in ('correct','miss') and focus is not None:
        head = left+(app.w+12)*t
        for x in range(max(left,int(head)-12),min(right+1,int(head)+1)):
            c,fg,bg = canvas.lines[focus][x]
            glow = color
            if c==' ':
                emit((x,focus,' ',fg,glow,.12*math.sin((head-x)*math.pi/13)))
        if left+1<=head<right-1 and all(c[0]==' ' for c in canvas.lines[focus][int(head)-1:int(head)+2]):
            emit((head,focus,'*',WHITE,BG,fade))
    if kind in ('correct','miss','score','flag'):
        y = focus if focus is not None and kind in ('correct','miss') else canvas.h/2
        if kind=='flag' and badge:
            y = badge[1]+1
        for origin in (left-1,right+1):
            for i in range(10):
                a = math.tau*i/10
                x,row = origin+18*math.cos(a)*t,y+5*math.sin(a)*t
                if canvas.free(x,row):
                    emit((x,row,'*+··'[int(t*4)],color,BG,1-t))


class Ember:
    """Free flight in screen cells, with two cell widths per row."""
    def __init__(self,canvas,band,i):
        self.x,self.y,dx,dy,self.start=band.launch(canvas,i)
        speed=4.5+1.7*i
        self.vx=dx*speed
        self.vy=dy*speed/2
        self.last=self.start
        self.end=self.start+2.25+.12*i
        self.hit=-10
        self.size=(canvas.w,canvas.h)

    @staticmethod
    def blocked(canvas,x,y):
        # The tracked title uses fractional glyph positions outside the grid.
        if hasattr(canvas,'orbit') and abs(y-canvas.title_row)<.66:
            column=(x-(canvas.w-1)*.5)/2.16+4.5
            if 0<=round(column)<10 and abs(column-round(column))<.36:
                return True
        # Check the footprint against actual glyphs, leaving spaces permeable.
        for row in {round(y-.16),round(y+.16)}:
            if 0<=row<canvas.h:
                for col in {round(x-.22),round(x+.22)}:
                    if 0<=col<canvas.w and canvas.lines[row][col][0].strip():
                        return True
        return False

    def advance(self,canvas,now):
        # Bound each sweep so even a delayed frame cannot skip a character.
        while self.last<now:
            dt=min(now-self.last,1/120)
            self.last+=dt
            self.vy+=12*dt
            x=self.x+self.vx*dt
            if self.blocked(canvas,x,self.y):
                self.vx*=-.72
                self.hit=self.last
            else:
                self.x=x
            y=self.y+self.vy*dt
            if self.blocked(canvas,self.x,y):
                if abs(self.vy)>1:
                    self.hit=self.last
                    self.vy*=-.69
                    self.vx*=.92
                else:
                    self.vy=0
            else:
                self.y=y

    def sample(self,canvas,now):
        if now<=self.start:
            return b''
        self.advance(canvas,now)
        alpha=ease((now-self.start)/.12)*ease((self.end-now)/.72)
        cx,cy,r,_=canvas.orbit
        d=math.hypot(self.x-cx-canvas.shift[0],2*(self.y-cy-canvas.shift[1]))
        alpha*=ease((r+max(6,.61*r)-d)/max(2,.21*r))
        flash=1-ease((now-self.hit)/.16)
        return struct.pack('=8f',self.x,self.y,6,alpha,flash,0,0,0)


class Ribbon:
    lifetime=1.65
    fade_time=.91

    def __init__(self,now,direction,previous,written=False):
        self.start=now
        self.end=now+self.lifetime
        self.fade=None
        self.direction=direction
        # Uniform depth and bearing sample equal areas on the visible sphere.
        # Separate successive centers a little, while allowing bands to cross.
        for _ in range(8):
            self.phase=random.uniform(0,math.tau)
            z=random.uniform(.16,1)
            r=math.sqrt(1-z*z)
            self.pole=(r*math.cos(self.phase),r*math.sin(self.phase),z)
            if previous is None or math.dist(self.pole,previous.pole)>.48:
                break
        self.radius=random.uniform(.36,.64) if written else random.uniform(.46,.76)
        if written:
            # Mix broad projected bands with tight loops in the exposed
            # crescents. The foreground disk would hide most of a large oval.
            if random.random()<.48:
                x=random.uniform(-.32,.32)
                y=random.uniform(.455,.54)*(-1 if self.pole[1]<0 else 1)
                self.pole=(x,y,math.sqrt(1-x*x-y*y))
                self.radius=random.uniform(.16,.23)
                self.phase=math.atan2(y,x)%math.tau
        self.sources=self.make_sources(written)
        # A small circle can fall entirely behind the foreground disk.
        # Recenter it on an exposed crescent before committing this shot.
        if not self.sources:
            self.phase=math.pi*(.5 if self.pole[1]>0 else 1.5)
            self.pole=(0,math.copysign(.53,self.pole[1]),math.sqrt(1-.53**2))
            self.radius=.19
            self.sources=self.make_sources(written)
        self.emitters=b''.join(struct.pack('=8f',x,y,12,z,delay,0,0,0)
                               for x,y,z,delay in self.sources)
        self.shed=False

    def make_sources(self,written):
        """Invert the native ribbon's dot product at each spark's birth time.

        The two tangent axes have the same orientation as Orbit.h's turn.
        Rotating in their plane and adding the pole component gives both
        the point on the unit sphere and the outward normal at that point.
        """
        px,py,pz=self.pole
        q=math.hypot(px,py)
        a,b=(px/q,py/q) if q else (1,0)
        # Match initCurrent's 32-bit sequence and float32 phase exactly.
        self.phase=struct.unpack('=f',struct.pack('=f',self.phase))[0]
        state=1+int(self.phase*1048576)
        rng=Random(state)
        knots=[]
        for _ in range(128):
            state=(1664525*state+1013904223)&0xffffffff
            knots.append((state>>8)/16777216)

        def noise(turn,n,start):
            pos=(turn%1)*n
            i=int(pos)
            v=knots[start+i]
            return v+(knots[start+(i+1)%n]-v)*ease(pos-i)

        sources=[]
        base=math.cos(self.radius)
        for i in range(180):
            turn=(i+rng.random())/180
            delay=rng.uniform(.075,.44)
            drift=delay*self.direction
            coarse=noise(turn+.012*drift,7,0)
            fine=noise(turn-.032*drift,18,7)
            thread=noise(turn+.046*drift,43,25)
            fold=.13*(coarse-.5)+.084*(fine-.5)+.045*(thread-.5)
            az=turn*math.tau
            for shadow in ((True,False) if written and base>.96 else (False,)):
                dot=base-fold/(4.4 if shadow else 1)
                if abs(dot)>=1:
                    continue
                radial=math.sqrt(1-dot*dot)
                u,v=radial*math.cos(az),radial*math.sin(az)
                x=dot*px+u*a*pz-v*b
                y=dot*py+u*b*pz+v*a
                z=dot*pz-u*q
                if z<0:
                    continue
                if written:
                    d=math.hypot(x,y)
                    if .70<d<.94 or (base>.96 and shadow!=(d<.73)):
                        continue
                    if abs(y-.072*x-.085*(1-x*x))<1.8*(.21-.042*abs(x))+.018:
                        continue
                else:
                    # The foreground section of the gold ring hides the globe.
                    h=.28*x+.96*y
                    if h>=0 and 1.28<math.hypot(.96*x-.28*y,h/.245)<2.36:
                        continue
                power=.38+.62*ease(.97*coarse+.61*fine-.20)
                if rng.random()<power or not sources:
                    sources.append((x,y,z,delay))
        rng.shuffle(sources)
        return sources[:64]

    def launch(self,view,i):
        x,y,z,delay=self.sources[i%len(self.sources)]
        cx,cy,r,_=view.orbit
        c,s=math.cos(view.tilt),math.sin(view.tilt)
        dx,dy=c*x-s*y,s*x+c*y
        return (cx+view.shift[0]+r*dx,cy+view.shift[1]+.5*r*dy,
                dx,dy,self.start+delay)

    def retire(self,now,delay):
        # Fade from the current brightness without resetting the wave phase.
        if self.fade is None:
            self.fade=now+delay
            self.end=min(self.end,self.fade+self.fade_time)

    def strength(self,now):
        age=now-self.start
        power=ease(age/.10)*ease((self.lifetime-age)/.68)
        return power*(1-self.dissolve(now))

    def dissolve(self,now):
        return 0 if self.fade is None else ease((now-self.fade)/self.fade_time)


def aurora(canvas,bursts,now,charge=1,gain=1):
    """Pass magnetic poles to the surface shader, never a second glyph layer."""
    mesh=bytearray(canvas.mesh)
    # One variable-size block per band. Read them backwards, like poles.
    for band in bursts:
        mesh.extend(band.emitters)
        mesh.extend(struct.pack('=8f',band.dissolve(now),0,13,len(band.sources),0,0,0,0))
    mesh.extend(struct.pack('=8f',0,0,8,charge,0,0,0,0))
    for band in bursts:
        x,y,z=band.pole
        phase=band.phase
        signed_age=(now-band.start)*band.direction
        mesh.extend(struct.pack('=8f',x,y,
                                3,gain*band.strength(now),phase,signed_age,
                                z,math.cos(band.radius)))
    canvas.mesh=bytes(mesh)


def glitch_color(colors,seed,frame):
    # Stable per glyph and time step, including when a reveal reverses.
    h=(seed*2654435761+frame*2246822519)&0xffffffff
    return colors[((h^(h>>16))*3266489917 & 0xffffffff)%len(colors)]


def decode(page,t,colors):
    """Each character cycles on a stable clock before its final glyph locks."""
    symbols='01#%/<>+*@$&'
    for y,row in enumerate(page.lines):
        for x,(c,fg,bg) in enumerate(row):
            if not c or c==' ':
                continue
            seed=x*71+y*137
            finish=.14+.48*y/page.h+.23*x/page.w+.12*(seed%17)/17
            if t<finish:
                row[x]=(symbols[(seed+int(t*15))%len(symbols)],glitch_color(colors,seed,int(t*15)),bg)
            elif t<finish+.07:
                row[x]=(c,glitch_color(colors,seed,16),bg)


def rewrite(source,help_view,written,t):
    """Run a replacement wave over the old screen before locking new text."""
    _,commands,scene=source.page(0,written)
    symbols='01#%/<>+*@$&'
    frame=int(t*22)
    inks=[fg for _,_,c,fg,_,_ in commands if c.strip()]
    if source.mesh:
        inks.extend(CYAN[4:] if written else VIOLET[4:]+GOLD[4:])
    colors=tuple(dict.fromkeys(inks)) or (WHITE,)
    # Sample the same moving sky with only the shortcut text masked.
    # The old view's dust has holes for the globe, title and library rows.
    help_view.time=source.time
    if source.app:
        help_view.dust.extend(help_view.sky_stars())
    if t>=1:
        return help_view.page(0,written,opening=0)
    blend=ease(t/.64)
    out=[(x,y,c,f,b,a*(1-blend)) for x,y,c,f,b,a in source.dust if blend<1]
    out.extend((x,y,c,f,b,a*blend) for x,y,c,f,b,a in help_view.dust)
    for x,y,c,fg,bg,a in commands[len(source.dust):]:
        seed=int(x*71+y*137)
        phase=t-.18*y/source.h-.11*x/source.w-.09*(seed%17)/17
        if phase>0 and c.strip():
            c=symbols[(seed+frame)%len(symbols)]
            fg=glitch_color(colors,seed,frame)
        if phase<.36:
            out.append((x,y,c,fg,bg,a*(1-ease((phase-.13)/.23))))
    scene=list(scene)
    scene[6]=[]
    scene[11]=help_view.targets
    scene[15]=False
    scene[5]=1-blend
    scene[7]=[(x,y,size,c,a*(1-blend)) for x,y,size,c,a in scene[7] if blend<1]
    if t>.34:
        progress=(t-.34)/.66
        decode(help_view,progress,colors)
        out.extend((x,y,c,f,b,a*ease(progress/.36)) for x,y,c,f,b,a in help_view.grid())
    return 0,out,tuple(scene),t


class Teleport:
    """A short chain of visual jumps. Never switch decks during the effect."""
    taps=8
    gap=.44
    beats=(0,.32,.58,.79,.96,1.10,1.22,1.32)

    def __init__(self,start,seed,direction):
        self.direction=direction
        self.start=start
        self.end=start+self.beats[-1]
        rng=random.Random(seed)
        side=direction
        self.stops=[(0,0)]
        for i in range(1,len(self.beats)-2):
            self.stops.append((side*rng.uniform(.095,.18),rng.uniform(-.105,.105)))
            side=-side
        self.stops.extend([(0,0),(0,0)])

    def page(self,view,now):
        age=max(0,now-self.start)
        i=sum(age>=end for end in self.beats[1:-1])
        t=(age-self.beats[i])/(self.beats[i+1]-self.beats[i])
        cx,cy,r,written=view.orbit
        cx+=view.shift[0]
        cy+=view.shift[1]
        midx,midy=(view.w-1)*.5,(view.h-1)*.5
        # Leave the sky on the live clock. Only the silhouette changes
        # worlds, at the narrowest point of each jump.
        a,b=self.stops[i:i+2]
        jump=ease((t-.21)/.58)
        last=i==len(self.beats)-2
        hop=i+int(t>=.5 and not last)
        fade=ease(age/.25)
        close=ease((age-1.04)/.28)
        x=midx+(cx-midx)*(1-fade)+view.w*(a[0]+jump*(b[0]-a[0]))
        y=midy+(cy-midy)*(1-fade)+view.h*(a[1]+jump*(b[1]-a[1]))
        opening=(1-ease(t)) if last else ease(abs(2*t-1)**.68)
        _,commands,scene=view.page(0,written,opening)
        scene=list(scene)
        scene[0]=written ^ bool(hop%2)
        scene[1],scene[2]=x+.5,y+.5
        if hop:
            radius=max(2,round(min(r,view.w*.104)*(1-.06*hop)))
            scene[3]=radius
            scene[12]=projection(radius,scene[0])
        scene[7]=[(lx,ly,size,c,alpha*(1-fade)) for lx,ly,size,c,alpha in scene[7]]
        scene[11]=[]
        scene[17]=close
        out=[]
        # Keep angular momentum through each jump. Follow an inner
        # star faster than a distant one, with short curved exposure trails.
        extent=.5*math.hypot(view.w,2*view.h)
        twist=self.direction*(.76*age+1.48*age*age)
        for sx,sy,ch,c,bg,alpha in chain(view.dust,view.sky_margin(1-.28*fade,extent*.27*fade)):
            depth={104:.52,147:.72,189:1}.get(c,.65)
            dx,dy=sx-midx,2*(sy-midy)
            d=math.hypot(dx,dy)/extent
            spin=twist*depth/(1+3.8*d*d)
            scale=(1-.28*fade*depth)*(1-close)
            for j in range(4):
                power=1 if not j else fade*(1-j/4)**2
                angle=spin*(1-.026*j)
                ct,st=scale*math.cos(angle),scale*math.sin(angle)
                out.append((midx+ct*dx-st*dy,midy+.5*(st*dx+ct*dy),
                            ch if not j else '·',c,bg,alpha*power*(1-close)))
        if fade<1:
            for sx,sy,ch,c,bg,alpha in commands[len(view.dust):]:
                out.append((sx+(cx-sx)*fade,sy+(cy-sy)*fade,ch,c,bg,alpha*(1-fade)))
        # A single luminous thread connects departure and arrival, then
        # draws into the same point that ignites the next Big Bang.
        energy=math.sin(math.pi*t)**2*(1-close)
        tone=ICE if scene[0] else LILAC
        scene[7].append((x,y,4,189,.48*energy))
        for j in range(48):
            u=(j+.5)/48
            px=x+view.w*(b[0]-a[0])*(u-jump)
            py=y+view.h*(b[1]-a[1])*(u-jump)
            power=energy*math.sin(math.pi*u)
            out.append((px,py,'·:+.'[j%4],tone,BG,power))
        return 0,out,tuple(scene)


# Keep the terminal timings and the Inspect choreography independent.
STUDY_PACE=.88
REVEAL_SECONDS=.57*STUDY_PACE


class StudyPulse(Pulse):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.duration*=STUDY_PACE
        self.end=self.start+self.duration


class CaretMotion(Timeline):
    """Move just the pointer. Selection, text and hit targets update immediately."""
    kind='select'

    def __init__(self,now,origin,fast):
        super().__init__(now,.096,1.5 if fast else 1)
        self.origin=origin

    def position(self,layout,row,now):
        if not self.origin or now>=self.end:
            return row
        previous,old_row,y=self.origin
        # Never sweep through unrelated rows on wrap, scroll or resize.
        if layout!=previous or abs(row-old_row)>2 or abs(row-y)>2.6:
            return row
        return row+(y-row)*(1-self.advance(now))**3


class Player:
    """One animation clock for a native display link. All input runs on its main thread."""
    def __init__(self):
        self.app = MacApp()
        self.workspace=Workspace()
        self.changed_section=-1
        self.caret=None
        self.transition = self.pulse = self.last = None
        self.started = self.paused_at = None
        self.quiet = self.last_wait = 0
        self.paused_time = 0
        self.closed = False
        self.reduced = False
        self.help_open = False
        self.help_started=-10
        self.curtain=None
        self.embers=[]
        self.infall=[]
        self.charge=0
        self.last_burst=-10
        self.arrow_taps=0
        self.last_arrow=-10
        self.teleport=None
        self.disaster=None
        self.launch_seed=random.randrange(1<<20)
        self.selecting=False
        self.select_started=-10
        self.targets = []

    def library_progress(self,now):
        t=1. if self.reduced else min(1,max(0,(now-self.select_started)/REVEAL_SECONDS))
        return t if self.selecting else 1-t

    def help_duration(self):
        inspect=self.app.page=='home' and self.workspace.section is None and not self.selecting
        return .56 if inspect else .56*STUDY_PACE

    def help_progress(self,now):
        if self.reduced:
            return float(self.help_open)
        t=max(0,min(1,(now-self.help_started)/self.help_duration()))
        return t if self.help_open else 1-t

    def warm(self,cols,rows):
        # Prepare both common library projections before the first display
        # timestamp. No deck changes, state saves or network work.
        if cols<40 or rows<14:
            return
        self.app.draw(cols,rows,0)
        projection(max(2,min(int(rows*.53),int((cols-3)/6.5))),True)

    def replay(self,now):
        if not self.teleport and not self.disaster and self.workspace.section is None and not self.help_open and not self.help_progress(now) and self.app.page=='home' and not self.transition and not self.reduced and not self.app.small:
            self.arrow_taps=0
            self.launch_seed=random.randrange(1<<20)
            self.selecting=False
            self.select_started=-10
            self.transition=Transition(now)
            self.pulse=self.last=None
            self.targets=[]

    def frame(self,cols,rows,now,reduced=False):
        # A pending display-link frame may predate the triggering input.
        now=max(now,getattr(self,'clock',now))
        self.clock=now
        self.reduced = bool(reduced)
        if self.started is None:
            self.started = now
            self.transition = Transition(now)
        app = self.app
        if self.reduced or cols<40 or rows<14:
            self.teleport=None
            self.arrow_taps=0
        if self.teleport and now>=self.teleport.end:
            self.transition=Transition(self.teleport.end)
            self.teleport=None
            self.selecting=False
            self.select_started=-10
        app.reveal=ease(self.library_progress(now))
        if self.reduced:
            self.transition = self.pulse = None
        waiting = app.practice.job is not None
        if app.practice.poll() and waiting and app.practice.job is None:
            self.help_open=False
            self.help_started=-10
            self.pulse = StudyPulse('score' if app.practice.mode=='report' else 'miss',now)
            self.quiet = max(self.quiet,self.last_wait+QUIET_TIME)
        tick = (now-self.started-self.paused_time)*FPS
        workspace=self.workspace
        if workspace.section is not None and cols>=40 and rows>=14:
            app.small=False
            target=Canvas(cols,rows,app)
            target.typing=workspace.draft is not None
            workspace.draw(target)
            if not app.paused:
                app.frame=0 if self.reduced else tick
            target.starfield(app.frame)
            if not self.reduced:
                target.rise=.45*(1-ease((now-self.changed_section)/(.21*STUDY_PACE)))
        else:
            target = app.draw(cols,rows,0 if self.reduced else tick)
        self.targets = []
        self.caret=None
        slide = self.transition
        if slide and now>=slide.end:
            self.transition = None
            slide = None
        if slide or self.teleport or self.help_open or self.reduced or app.page!='home' or not hasattr(target,'orbit'):
            self.embers.clear()
            self.infall.clear()
            self.charge=0
            self.disaster=None
            self.curtain=None
        if self.disaster:
            if now-self.disaster.start<Disaster.duration:
                if now-self.disaster.start<self.disaster.curtain_end and self.curtain:
                    remaining=1-(now-self.disaster.start)/self.disaster.curtain_end
                    aurora(target,self.curtain,now,LIMIT,ease(remaining*2))
                else:
                    self.curtain=None
                return [self.disaster.page(target,now)]
            self.disaster=None
        if slide and not app.small:
            t = slide.advance(now)
            if slide.source is None:
                return [big_bang(target,t,self.launch_seed)]
            slide.source.reveal=app.reveal
            old = slide.source.draw(cols,rows,tick)
            return [event(target,t,old,slide.direction)]
        if self.teleport:
            return [self.teleport.page(target,now)]
        progress=self.help_progress(now)
        if (self.help_open or progress>0) and not app.small:
            page=target.help_page()
            if not self.help_open:
                page.targets=[]
            self.targets=page.targets
            return [rewrite(target,page,app.written,progress)]
        if self.curtain or self.embers or self.infall:
            self.curtain=[v for v in self.curtain or () if now<v.end] or None
            for band in self.curtain or ():
                if band.shed:
                    continue
                if app.written:
                    self.infall.extend(Infall(target,band,i) for i in range(6+self.charge//5))
                else:
                    self.embers.extend(Ember(target,band,i) for i in range(5))
                band.shed=True
            self.embers=[e for e in self.embers if now<e.end and e.size==(cols,rows)][-15:]
            target.mesh+=b''.join(e.sample(target,now) for e in self.embers)
            self.infall=[e for e in self.infall if now<e.end and e.size==(cols,rows)][-48:]
            target.mesh+=b''.join(e.sample(target,now,Ember.blocked) for e in self.infall)
            if self.curtain:
                aurora(target,self.curtain,now,self.charge)
        if self.pulse and not self.reduced and now < self.pulse.end and not app.small:
            if self.pulse.kind!='select':
                accents(target,app,self.pulse,now)
            if self.pulse.kind in ('open','back','score') and not app.writing:
                t=max(0,1-(now-self.pulse.start)/(.20*STUDY_PACE/self.pulse.speed))
                target.rise=(.52 if self.pulse.kind!='back' else -.52)*t**3
        else:
            self.pulse = None
        if not app.small:
            if hasattr(target,'focus') and (app.page=='home' or
                    (app.page=='frq' and app.practice.mode=='list')):
                layout=cols,rows,app.page,app.written
                row=target.focus
                y=row
                if isinstance(self.pulse,CaretMotion):
                    y=self.pulse.position(layout,row,now)
                    target.caret=(app.x+int(app.page=='frq'),row,y)
                    if hasattr(target,'caret_light'):
                        x,_,size,ink,alpha=target.lights[target.caret_light]
                        target.lights[target.caret_light]=(x,y,size,ink,alpha)
                self.caret=(layout,row,y)
            if app.page=='home' and app.reveal<1:
                target.targets[:]=[v for v in target.targets if v[-2] not in ('deck','tab')]
            self.targets=target.targets
            if hasattr(target,'orbit') and not self.reduced and app.page=='home':
                cx,cy,r,_=target.orbit
                target.targets.append((cx+.5+target.shift[0]-r,cy+.5+target.shift[1]-r/2,
                                       2*r,r,'burst',0))
            target.can_replay=workspace.section is None and app.page=='home' and not self.reduced
            target.idle=app.paused and app.reveal in (0,1) and not self.pulse and not self.curtain and not self.embers and not self.infall and not app.practice.job
        return [target.page(0,app.written)]

    def click(self,index,now):
        """Never map a pointer event to grading, shuffle, or an MCQ submission."""
        if self.transition or self.teleport or now<self.quiet or not 0<=index<len(self.targets):
            return True
        *_,key,i=self.targets[index]
        self.targets=[]
        app=self.app
        if key=='burst':
            return self.input('key','f',False,now)
        if key=='deck' and app.page=='home' and 0<=i<len(app.decks):
            app.index=i
            key='enter'
        elif key=='question' and app.page=='frq' and app.practice.mode=='list':
            app.practice.index=i
            key='enter'
        elif key=='choice' and app.page=='quiz' and not app.round.feedback:
            app.choice=i
            app.follow_choice=True
            self.pulse=self.last=None
            return True
        elif key not in ('help','tab','w'):
            return True
        return self.input('key',key,False,now)

    def input(self,kind,text,repeat,now):
        self.clock=max(now,getattr(self,'clock',now))
        self.targets=[]
        app = self.app
        k = KEYS.get(text,text) if kind=='key' else ''
        if not app.writing and app.page!='import' and self.workspace.draft is None:
            k = k.lower()
        if self.disaster and now-self.disaster.start>=Disaster.duration:
            self.disaster=None
        if self.disaster:
            if k=='esc' and not repeat:
                self.disaster=None
            return True
        if self.teleport:
            if k=='esc' and not repeat:
                self.teleport=self.transition=None
            return True
        # Count deliberate taps even during a guarded switch. Never queue
        # app actions or turn keyboard autorepeat into another sequence.
        direction={'left':-1,'right':1}.get(k)
        if not direction:
            self.arrow_taps=0
        elif (not repeat and not self.reduced and not app.small and app.page=='home'
              and self.workspace.section is None and not self.help_progress(now)
              and not self.help_open and self.started is not None
              and (not self.transition or self.transition.source is not None)):
            self.arrow_taps=1 if now-self.last_arrow>Teleport.gap else self.arrow_taps+1
            self.last_arrow=now
            if self.arrow_taps>=Teleport.taps:
                self.arrow_taps=0
                self.launch_seed=random.randrange(1<<20)
                start=max(now,self.transition.end) if self.transition else now
                self.teleport=Teleport(start,self.launch_seed,direction)
                self.pulse=self.last=None
                return True
        if self.started is None or self.transition or now < self.quiet:
            if self.transition and self.transition.source and (direction or k=='tab'):
                self.transition.accelerate(now)
            self.quiet = now+QUIET_TIME
            return True
        help_key=k=='help' or (k=='?' and not app.writing and app.page!='import' and self.workspace.draft is None)
        if self.help_open or self.help_progress(now)>0 or (help_key and not app.small):
            if not repeat and (help_key or k=='esc'):
                progress=self.help_progress(now)
                if not self.help_open and k=='esc':
                    return True
                self.help_open=not self.help_open
                self.help_started=now-self.help_duration()*(progress if self.help_open else 1-progress)
                self.curtain=None
                self.pulse=self.last=None
            return True
        if app.page=='home' and self.workspace.section is None and not app.small:
            if (k in ('up','down') and not self.selecting) or (k=='-' and self.selecting):
                progress=self.library_progress(now)
                self.selecting=not self.selecting
                self.select_started=now-REVEAL_SECONDS*(progress if self.selecting else 1-progress)
                self.pulse=self.last=None
                return True
            if k=='-' or (k in ('enter','s','j','k') and not self.selecting):
                return True
        # Translate only home-screen arrows. Writing, answer F, planner
        # navigation and the Terminal client retain their own key meanings.
        if direction and app.page=='home' and self.workspace.section is None:
            k='tab'
        if k=='f' and app.page=='home' and self.workspace.section is None:
            if repeat or self.reduced or app.small:
                return True
            self.charge=1 if now-self.last_burst>=GAP else self.charge+1
            self.last_burst=now
            if self.charge>=LIMIT:
                self.disaster=Disaster(now,Disaster.choose(app.written))
                self.charge=0
                self.embers.clear()
                self.infall.clear()
                for band in self.curtain or ():
                    band.retire(now,0)
                self.pulse=self.last=None
                return True
            active=[v for v in self.curtain or () if now<v.end]
            for rank,older in enumerate(reversed(active)):
                older.retire(now,.075 if rank==0 else 0)
            active.append(Ribbon(now,random.choice((-1,1)),active[-1] if active else None,app.written))
            # LIMIT bounds the run before the disaster. Don't evict a
            # visible ribbon on the ninth keypress.
            self.curtain=active
            self.pulse=self.last=None
            return True
        ws=self.workspace
        if ws.section is not None:
            if app.small:
                return True
            if kind=='paste' and ws.draft is not None:
                ws.draft+=''.join(c if c.isprintable() else ' ' for c in text)[:512-len(ws.draft)]
            elif kind=='key' and not (repeat and k in ('enter','esc','w',' ') and ws.draft is None):
                previous=ws.section
                ws.handle(k,app)
                if ws.section!=previous:
                    self.changed_section=now
            return True
        if not app.small and app.page=='home' and k in ('w','1','2','3','4','5'):
            if not repeat:
                ws.open(1 if k=='w' else int(k)-1,app)
                self.changed_section=now
                self.pulse=self.last=None
            return True
        if repeat and k in ('tab','f','enter','submit','esc') and not (app.writing and len(k)==1):
            return True
        if kind=='drop':
            if app.page in ('home','import'):
                app.page = 'import'
                app.path = text
                app.add(text)
            return True
        if kind=='paste':
            if app.writing:
                value = ''.join(c if c.isprintable() or c=='\n' else ' '
                                for c in text.replace('\r\n','\n').replace('\r','\n'))
                editor = app.practice.editor
                editor.replace(editor.cursor,editor.cursor,value)
                app.practice.changed()
            elif app.page=='import':
                app.path += ''.join(c for c in text if c.isprintable())
            return True
        if not k:
            return True
        was_paused = app.paused
        prev = copy(app) if app.page=='home' and k=='tab' else None
        waiting = app.practice.job is not None
        action = Pulse.action(app,k)
        if not app.handle(k):
            return False
        if was_paused!=app.paused:
            if app.paused:
                self.paused_at = now
            else:
                self.paused_time += now-self.paused_at
        if prev and prev.written!=app.written:
            self.curtain=None
            self.transition = None if self.reduced else Transition(now,prev)
            if self.transition:
                self.transition.direction=direction or (1 if app.written else -1)
            if self.transition and self.selecting:
                self.transition.duration*=STUDY_PACE
                self.transition.end=now+self.transition.duration
            self.pulse = self.last = None
        elif not self.reduced and (not waiting or app.practice.job is None):
            if action=='select':
                fast=repeat or (isinstance(self.pulse,CaretMotion) and now<self.pulse.end)
                self.pulse=CaretMotion(now,self.caret,fast)
                self.last=None
            elif k in ('left','right') or (k==' ' and app.page=='home'):
                self.pulse = self.last = None
            else:
                self.pulse = self.last = StudyPulse.after(app,action,now,self.last,k)
        if waiting:
            self.last_wait = now
            if app.practice.job is None:
                self.quiet = now+QUIET_TIME
        return True

    def close(self):
        if not self.closed:
            self.app.practice.stop()
            self.closed = True
