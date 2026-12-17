"""Time-based transitions and non-blocking key responses."""
import math

from screen import BG, WHITE, MINT, LILAC, PEACH, PINK, Screen
from space import ICE, ease, flyby

BOOT_SECONDS = 3.0
SWITCH_SECONDS = .55
MOTION_FPS = 60


def compose(target, source, t, written, tick=0):
    """Move the entire viewport, including headings, hints and margins."""
    if t>=1 or target.w<40 or target.h<14:
        return target
    s = Screen(target.w,target.h)
    if source is None:
        flyby(s,target,t,tick)
        return s

    # Slide both complete screens by the same distance on every row.
    sky_start = max(getattr(target,'sky',(0,0))[0],getattr(source,'sky',(0,0))[0])
    sky_end = min(getattr(target,'sky',(0,0))[1],getattr(source,'sky',(0,0))[1])
    s.sky = (0,sky_end)
    s.wide = source.wide | target.wide
    shift = round(s.w*ease(t))
    offset = shift if written else s.w-shift
    colors = (231,159,80,37) if written else (231,219,177,99)
    for y,row in enumerate(target.lines):
        old = source.lines[y] if y<source.h and source.w==s.w else s.lines[y]
        left,right = (old,row) if written else (row,old)
        s.lines[y] = left[offset:]+right[:offset]
        # A wide glyph cut by either viewport edge needs a blank cell.
        if 0<offset<s.w:
            if not left[offset][0]:
                s.put(0,y,' ')
            if not right[offset][0]:
                s.put(s.w-1,y,' ')
        if sky_start<=y<sky_end and y%3 and .06<t<.94:
            head = shift+round(8*math.sin(y*17)*math.sin(t*math.pi))
            for j,ch in enumerate('*--...'):
                x = head-j if not written else s.w-1-head+j
                if 0<=x<s.w and s.lines[y][x][0]==' ':
                    s.put(x,y,ch,colors[min(j,3)])
    return s


class Timeline:
    MAX_SPEED = 2.5

    def __init__(self,start,duration,speed=1.0):
        self.start = self.next_frame = start
        self.duration = duration/speed
        self.end = start+self.duration
        self.speed = speed

    def accelerate(self,now):
        """Change the rate without moving the current frame or queuing a replay."""
        if now>=self.end or self.speed>=self.MAX_SPEED:
            return
        progress = (now-self.start)/self.duration
        speed = min(self.MAX_SPEED,self.speed+.5)
        self.duration *= self.speed/speed
        self.speed = speed
        self.start = now-progress*self.duration
        self.end = now+(1-progress)*self.duration
        self.next_frame = min(self.next_frame,self.end)

    def advance(self,now):
        # Keep deadlines on a grid so a late frame doesn't slow later frames.
        elapsed = now-self.start
        self.next_frame = min(self.end,self.start+(int(elapsed*MOTION_FPS)+1)/MOTION_FPS)
        return min(.999999,max(0,elapsed/self.duration))


class Transition(Timeline):
    """Slide two live libraries. Reuse frames only within one sky tick."""
    def __init__(self, start, source=None):
        super().__init__(start,BOOT_SECONDS if source is None else SWITCH_SECONDS)
        self.source = source
        self.cached = None

    def draw(self, app, dims, now, tick):
        if self.cached != (dims,tick):
            self.target = app.draw(*dims,tick)
            self.outgoing = self.source.draw(*dims,tick) if self.source else None
            self.cached = dims,tick
        if now>=self.end:
            return self.target
        return compose(self.target,self.outgoing,self.advance(now),app.written,tick)


class Pulse(Timeline):
    """A single interruptible accent. The underlying screen is already usable."""
    def __init__(self,kind,start,key=None,speed=1.0):
        self.kind = kind
        self.key = key
        self.pressed = start
        duration = {'type':.24,'select':.34,'flag':.36,'correct':.54,
                    'miss':.44,'score':.68,'scroll':.28}.get(kind,.38)
        super().__init__(start,duration,speed)

    @staticmethod
    def action(app,key):
        # Classify before dispatch, while Enter still refers to the old screen.
        if app.page=='quiz':
            if key==' ':
                return 'flag'
            if not app.round.feedback:
                q = app.deck.questions[app.round.current]
                n = len(q.options)
                if key=='enter' or (len(key)==1 and key in 'abcdef'[:n]+'123456'[:n]):
                    return 'answer'
                if key in ('up','down','j','k'):
                    return None
            elif len(key)==1 and key in 'abcdef123456':
                return 'repeat'
        if app.page=='home' or (app.page=='frq' and app.practice.mode=='list'):
            if key in ('up','down','j','k'):
                return 'select'
        if (app.writing or (app.page=='import' and key!='enter')) and key not in ('esc','submit','tab','previous'):
            return 'type'
        if key in ('pgup','pgdn','up','down','j','k'):
            return 'scroll'
        if key in ('esc','q'):
            return 'back'
        return 'open'

    @classmethod
    def after(cls,app,kind,now,previous=None,key=None):
        if app.small or kind is None:
            return None
        if kind=='answer':
            kind = 'correct' if app.round.results(app.deck)[-1] else 'miss'
        elif app.page=='done' or (kind=='open' and app.page=='frq' and app.practice.mode=='report'):
            kind = 'score'
        same_key = previous and key is not None and key==previous.key
        if previous and now<previous.end and (same_key or kind==previous.kind=='type'):
            previous.accelerate(now)
            if kind!='repeat':
                previous.kind = kind
            previous.key = key
            previous.pressed = now
            return previous
        if kind=='repeat':
            return previous if previous and now<previous.end else None
        # A held key can outlast a complete sweep. Preserve the faster pace
        # for subsequent sweeps until the user pauses or changes direction.
        if same_key and now-previous.pressed<.3:
            return cls(kind,now,key,min(cls.MAX_SPEED,previous.speed+.5))
        return cls(kind,now,key)

    def draw(self,s,app,now):
        if now>=self.end:
            return
        t = self.advance(now)
        if app.small:
            return
        kind = self.kind
        color = {'correct':MINT,'miss':PINK,'flag':PEACH,'score':MINT}.get(
            kind,ICE if app.written else LILAC)
        left,right = app.x,app.x+app.w-1
        focus = getattr(s,'focus',None)
        badge = getattr(s,'badge',None)
        if kind=='type':
            # The editor's ruled line doubles as a short-lived shooting star.
            y = getattr(s,'editor_line',None)
            if y is not None:
                for j,glyph in enumerate('*─··'):
                    x = left+15+round((app.w-28)*t)-j
                    if s.lines[y][x][0]=='─':
                        s.put(x,y,glyph,(WHITE,ICE,80,37)[j])
            else:
                s.put(left-1,s.h//2,'*+·'[int(t*3)],color)
            return
        if badge:
            x,y = badge
            theta = t*math.tau
            s.put(x+3+round(3*math.cos(theta)),y+1+round(math.sin(theta)),'*',color)
        if kind in ('select','correct','miss') and focus is not None:
            # A moving highlight follows the selection without moving its text.
            head = round((app.w+12)*t)
            for j in range(12):
                x = left+head-j
                if left<=x<=right:
                    c,fg,bg = s.lines[focus][x]
                    glow = {60:97,23:30,22:28,52:88}.get(bg,bg)
                    if c==' ' and j==1 and left+1<x<right-1 and all(
                            s.lines[focus][k][0]==' ' for k in (x-1,x+1)):
                        c,fg = '*',WHITE
                    s.lines[focus][x] = (c,fg,glow)
            for x in (left-1,right+1):
                s.put(x,focus,'┃' if t<.6 else '│',color)
        if kind in ('correct','miss','score','flag'):
            # Radiate sparks from both ends of the answer or the score.
            y = focus if focus is not None and kind in ('correct','miss') else s.h//2
            if kind=='flag' and badge:
                y = badge[1]+1
            for side in (-1,1):
                origin = left-1 if side<0 else right+1
                for i in range(10):
                    a = math.tau*i/10
                    x = origin+round(18*math.cos(a)*t)
                    row = y+round(5*math.sin(a)*t)
                    if 0<=x<s.w and 0<=row<s.h and all(
                            cell[0]==' ' and cell[2]==BG for cell in s.lines[row][max(0,x-1):x+2]):
                        s.put(x,row,'*+··'[int(t*4)],color if t<.72 else 61)
        if kind not in ('select','type'):
            reverse = kind=='back'
            # Two counter-rotating comets in the gutters, clear of study text.
            for side in (-1,1):
                x = left-2 if side<0 else right+2
                for j,c in enumerate('✦│··'):
                    p = round((s.h+3)*t)-j
                    y = s.h-1-p if (side>0)^reverse else p
                    if 0<=y<s.h and s.lines[y][x][0]==' ' and s.lines[y][x][2]==BG:
                        s.put(x,y,c,(WHITE,color,105,61)[j])
            # Streak across the free space above the header.
            if kind in ('open','back','score','flag') and not app.warning and s.h>=21:
                for j,c in enumerate('✦━━──···'):
                    p = round((app.w+8)*ease(t))-j
                    x = right-p if reverse else left+p
                    if left<=x<=right and s.lines[0][x][0]==' ' and s.lines[0][x][2]==BG:
                        s.put(x,0,c,(WHITE,color,color,147,105,63,61,60)[j])
