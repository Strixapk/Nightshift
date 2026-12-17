"""Procedural character art. Coordinates use two horizontal cells per row."""
from functools import lru_cache
import math
import random

from screen import BG, EMPTY, FPS, WHITE, LOGO, SMALL

TEAL, ICE = 23, 123
VIOLET = (17,54,61,63,99,141,177,183,219,225,231)
CYAN = (17,18,25,31,37,44,45,87,123,159,231)
GOLD = (53,89,132,168,209,215,222,228,229,230,231)
BLUE = (17,18,19,20,27,33,39,45,87,159,231)
RAMP = ' .:-=+ox%#@'


def ease(t):
    t = min(1,max(0,t))
    return t*t*(3-2*t)


@lru_cache(maxsize=12)
def _shades(palette):
    tint = 53 if palette is GOLD else 17
    return [(ch,palette[n],tint if n>=6 else BG) for n,ch in enumerate(RAMP)]


def lit(level,palette):
    return _shades(palette)[min(10,max(1,round(10*level)))]


@lru_cache(maxsize=12)
def _field(cols,rows):
    rng = random.Random(401)
    return [(x,y,rng.random()*math.tau,rng.choice('...·+'))
            for y in range(rows) for x in range(cols) if rng.random()<.058]


def stars(s,tick,flight=None):
    """One three-depth sky for the entire viewport, including the flight."""
    if hasattr(s, 'starfield'):
        return s.starfield(tick, flight)
    if not s.w or not s.h:
        return
    seconds = tick/FPS
    travel = streak = 0
    if flight is not None:
        # Approach the normal positions and speeds smoothly at the handoff.
        travel = .80*(1-ease(flight/.78))*s.w
        streak = 2*math.sin(math.pi*min(1,flight/.78))**2
    # A soft point of light moves along either edge. Blend between rows
    # so even a one-column gutter still shows motion beside a tall panel.
    if s.w>=40 and s.h>=14:
        for x,rate,phase in ((0,2.85,.21),(s.w-1,-2.25,.73)):
            head = (s.h*phase + rate*seconds) % s.h
            for j in (0,1):
                y = (int(head)+j)%s.h
                if s.lines[y][x] is EMPTY:
                    glow = 1-abs(head-int(head)-j)
                    ink = (237,239,60,61,63,105,147,183)[round(7*glow)]
                    s.lines[y][x] = ('+' if glow>.90 else '·',ink,BG)
    for i,(x,y,phase,glyph) in enumerate(_field(s.w,s.h)):
        layer = i%3
        drift = (.42,1.06,2.15)[layer]
        x = round(x + phase/math.tau - seconds*drift + travel*(.27,.81,1.7)[layer]) % s.w
        row = s.lines[y]
        if row[x] is not EMPTY:
            continue
        # Leave breathing space beside text. The edges stay open for stars
        # even when a narrow window puts borders one column from either side.
        if 0<x<s.w-1 and (row[x-1] is not EMPTY or row[x+1] is not EMPTY):
            continue
        shine = (.5+.5*math.cos(phase+seconds*(1.25+.19*layer)))**4
        color = (239,60,61,105,147,189)[round((3+layer)*shine)]
        row[x] = ('+' if shine>.95 else glyph,color,BG)
        if streak:
            for j in range(1,round(layer**2*streak)+1):
                if x+j>=s.w or row[x+j] is not EMPTY:
                    break
                row[x+j] = ('-',(147,105,61,60,239)[min(4,j-1)],BG)


@lru_cache(maxsize=32)
def _surface(radius,written):
    """Cache the projection and light direction. Only the texture drifts."""
    samples = []
    for j in range(-radius//2,radius//2+1):
        for i in range(-4*radius,4*radius+1):
            x,y = i/radius,2*j/radius
            d = math.hypot(x,y)
            if written:
                # A curved ribbon crosses the foreground. Behind the shadow
                # the light bends into a pair of arcs with a dark gap.
                a = abs(x)
                band = abs(y-.072*x-.085*max(0,1-x*x))
                thick = max(1.15/radius,.21-.042*a)
                if a<3.14 and band<thick*1.8:
                    level = (1.05-.20*a)*math.exp(-.8*(band/thick)**2)
                    samples.append((i,j,CYAN,level,4*x+12*band,2.8))
                elif d<.69:
                    samples.append((i,j,None,0,0,0))
                elif d<1.25:
                    halo = math.exp(-((d-.83)/.16)**2)
                    samples.append((i,j,CYAN,.09+.78*halo,math.atan2(y,x)*3,1.85))
                continue
            u,v = .96*x-.28*y,.28*x+.96*y
            ring = math.hypot(u,v/.245)
            if 1.28<ring<2.36 and (v>=0 or d>1):
                phase = math.atan2(v/.245,u)
                light = .63+.13*math.cos(ring*20)+(.12 if v>=0 else -.17)
                if 1.88<ring<2.02:
                    light *= .44
                samples.append((i,j,GOLD,light,phase,1.18))
            elif d<1:
                z = math.sqrt(1-d*d)
                light = .40+.52*(-.62*u-.46*v+.64*z)+.25*(1-z)**4
                samples.append((i,j,VIOLET,light,17*v-3*z+u,1.02))
            elif d<1.10:
                samples.append((i,j,VIOLET,.1,u,.6))
    return samples


def _draw_orbit(s,cx,cy,r,written,seconds):
    if hasattr(s,'orbit_surface'):
        return s.orbit_surface(cx,cy,r,written,seconds)
    for i,j,palette,value,phase,rate in _surface(r,written):
        x,y = cx+i,cy+j
        if not (0<=x<s.w and 0<=y<s.h):
            continue
        if palette is None:
            s.lines[y][x] = (' ',WHITE,BG)
            continue
        angle = phase-rate*seconds
        if palette is GOLD:
            value += .31*max(0,math.cos(angle))**32+.08*math.sin(5*angle)
        elif palette is CYAN:
            value += .16*math.sin(angle)+.08*math.cos(angle*2.0)
        else:
            value += .12*math.sin(angle)+.06*math.cos(1.9*phase-seconds*.65)
        s.lines[y][x] = lit(value,palette)


def scene(s,top,height,tick=0,written=False):
    title = LOGO if s.w>=77 and height>=16 else SMALL
    if height<9:
        title = ['*   N I G H T S H I F T   *']
    mid = s.w//2
    sky = height-len(title)
    cy = top+len(title)+sky//2
    r = max(2,min(28,sky-2,int(s.w/(6.7 if written else 5.1))))
    seconds = tick/FPS
    s.orbit = mid,cy,r,written
    s.sky = (top+len(title),top+height)
    palette = (195,159,123,86,79,37) if written else (225,219,183,177,141,99)
    for y,row in enumerate(title):
        for j,ch in enumerate(row):
            color = palette[y] if ch=='█' or title!=LOGO else 30 if written else 62
            s.put(mid-len(row)//2+j,top+y,ch,color)
    # A tiny ice moon travels behind the globe and then across its face.
    phase = seconds*.57+.6
    dx = min(mid-2,r*2.55)*math.cos(phase)
    dy = (sky-2)*.41*math.sin(phase)
    if not written and hasattr(s, 'moon'):
        s.moon(mid+dx,cy+dy,math.sin(phase)>=0)
        _draw_orbit(s,mid,cy,r,written,seconds)
        return
    if not written and math.sin(phase)<0:
        s.put(mid+round(dx),cy+round(dy),'o',105)
    _draw_orbit(s,mid,cy,r,written,seconds)
    if not written and math.sin(phase)>=0:
        x,y = mid+round(dx),cy+round(dy)
        s.put(x,y,'●',195)
        s.put(x-1,y,'·',81)


_HULL = (
    '    .::.',
    '     +%%x:.',
    '      =#@@%o-..',
    '  .:+x%####%%%@@@@#xo:.',
    '  |##@@=----=##[oo]###%x▶',
    '  .-=+xoooooxxx%%%%%+:. ',
    '      :xx%%x=..',
    '     =%%x-',
    '    .::.',
)


def _shuttle(s,x,y,t):
    """The engine light travels through the exhaust."""
    for j,row in enumerate(_HULL):
        for i,ch in enumerate(row):
            if ch==' ':
                continue
            ink = (105,147,189,231,231,147,105,99,61)[j]
            if j==4 and 15<=i<=18:
                ink = 87 if ch=='o' else 37
            elif i<6 and abs(j-4)<=1:
                ink = 159
            elif ch in '.:-':
                ink = 105
            elif ch=='%':
                ink = 177
            s.put(x+i,y+j-4,ch,ink)
    length = min(46,s.w*.36)*(1+.14*math.sin(38*t))
    for i in range(int(length)):
        age = i/length
        wave = math.sin(i*.55-48*t)
        for j in range(-3,4):
            dist = abs(j-.8*age*wave)
            light = (1-age)*max(0,1-dist/(1.7+age*2))
            light *= .91+.16*math.cos(55*t+i*.7+j)
            px,py = x+1-i,y+j
            if light>.09 and 0<=px<s.w and 0<=py<s.h:
                s.lines[py][px] = lit(light,BLUE)
    for j in range(22):
        age = (t*2.6+j*.618)%1
        s.put(x-round(length*age),y+round(age*math.sin(j*13)*5),
              '+' if age<.25 else '.',(159,81,69,61)[int(age*4)])


def flyby(s,target,t,tick):
    """A shuttle overtakes the starfield and its wake settles into orbit."""
    cx,cy,r,written = getattr(target,'orbit',(s.w//2,s.h//2,5,False))
    start,end = getattr(target,'sky',(0,s.h))
    s.sky = (0,end if t>.77 else s.h)
    stars(s,tick,t)
    if t>.39:
        # The sphere condenses first, followed by the foreground ring.
        for i,j,palette,_,phase,_ in _surface(r,written):
            if not palette:
                continue
            lag = .5+.5*math.sin(i*97+j*13)
            arrival = .39+.11*lag+(.10 if palette is GOLD else 0)
            p = ease((t-arrival)/.25)
            x,y = cx+i,cy+j
            if not p or not (0<=x<s.w and 0<=y<s.h):
                continue
            if p>=1:
                s.lines[y][x] = target.lines[y][x]
            else:
                drift = (1-p)*r
                dx = round(drift*(math.cos(phase+i+p*2)-.95))
                dy = round(drift*.76*math.sin(j+i+p*2))
                s.put(x+dx,y+dy,'.:+x#'[int(p*5)],palette[round(8*p)])
    if t<.62:
        x = -26+(cx+14)*ease(t/.34)+(s.w-cx+70)*ease((t-.34)/.28)
        y = s.h*(.60-.15*ease(t/.38)-.21*ease((t-.34)/.28))
        _shuttle(s,round(x),round(y),t)
    if t>.74:
        for y,row in enumerate(target.lines):
            if start<=y<end:
                if t>=.85:
                    s.lines[y][:] = row
            elif y<start:
                half = round(ease((t-.74)/.20)*s.w/2)
                s.lines[y][cx-half:cx+half+1] = row[cx-half:cx+half+1]
            elif y-end < (s.h-end)*ease((t-.82)/.18):
                s.lines[y][:] = row
        s.wide.update(target.wide)


def signal(s,cy,tick):
    """A comet swings around the event horizon while a grade is pending."""
    cx = s.w//2
    radius = min(12,2*(cy-1),(s.w-4)//7)
    s.sky = (0,cy+radius//2+1)
    seconds = tick/FPS
    _draw_orbit(s,cx,cy,radius,True,seconds)
    if hasattr(s, 'comet'):
        return s.comet(cx,cy,radius,seconds)
    for i in range(48,-1,-1):
        theta = 2.4*seconds-i*.028
        x = cx+round(2.24*radius*math.cos(theta))
        y = cy+round(.48*radius*math.sin(theta)-.08*(x-cx))
        if math.sin(theta)<0 and (x-cx)**2+4*(y-cy)**2<radius**2:
            continue
        s.lines[y][x] = lit(1-i/51,GOLD)
