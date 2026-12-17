"""Local Mac library effects. Coordinates use two cell widths per row."""
from functools import lru_cache
import math
import random
import struct

from screen import BG, WHITE, LILAC, PEACH
from space import ICE, ease

LIMIT=32
GAP=1.0


class Infall:
    """Cast a fragment into the text field, then arc back into the shadow."""
    def __init__(self,view,band,i):
        r=view.orbit[2]
        self.x,self.y,dx,dy,self.start=band.launch(view,i)
        speed=random.uniform(13,25)
        self.vx,self.vy=dx*speed,dy*speed*.5
        self.last=self.start
        self.turn=self.start+min(random.uniform(.30,.53),max(5,.51*r)/speed)
        self.spin=random.uniform(.7,2.95)
        # Different projected capture radii, fixed for the entire flight.
        self.capture=.26+.39*((band.phase*7.13+i*.61803399)%1)
        self.hit=-10
        self.end=self.turn+.86
        self.size=view.w,view.h
        self.origin=None

    def sample(self,view,now,blocked):
        if now<=self.start:
            return b''
        cx,cy,r,_=view.orbit
        cx+=view.shift[0]
        cy+=view.shift[1]
        while self.last<min(now,self.turn):
            dt=min(1/120,min(now,self.turn)-self.last)
            self.last+=dt
            x=self.x+dt*self.vx
            y=self.y+dt*self.vy
            if blocked(view,x,y) or not (0<x<view.w-1 and 0<y<view.h-1):
                self.turn=self.hit=self.last
                self.end=self.turn+.86
                break
            self.x,self.y=x,y
        t=min(1,max(0,(now-self.turn)/.86))
        if now>=self.turn:
            if self.origin is None:
                self.origin=(self.x-cx,2*(self.y-cy))
            u,v=self.origin
            a=self.spin*t*(.22+.78*t)
            stop=min(.91,self.capture*r/max(.01,math.hypot(u,v)))
            scale=1-(1-stop)*t*(.38+.62*t)
            self.x=cx+scale*(u*math.cos(a)-v*math.sin(a))
            self.y=cy+.5*scale*(v*math.cos(a)+u*math.sin(a))
        alpha=ease((now-self.start)/.08)*ease((1-t)/.18)
        if blocked(view,self.x,self.y):
            alpha=0
        flash=1-ease((now-self.hit)/.12)
        # Return progress drives the same rim fade as the native spray.
        return struct.pack('=8f',self.x,self.y,6,alpha,flash,t,0,0)


def wordmark(view,progress=1):
    """One fixed baseline and letter spacing for typing and the live screen."""
    if progress<=0 or not hasattr(view,'orbit'):
        return []
    start=(view.w-1)*.5-9*1.08
    y=view.title_row
    count=min(10,int(progress*12))
    result=[(start+i*2.16,y,c,WHITE,BG,1) for i,c in enumerate('NIGHTSHIFT'[:count])]
    if progress<1:
        result.append((start+count*2.16,y,'_',WHITE,BG,ease((1-progress)/.12)))
    return result


@lru_cache(maxsize=5)
def gas(seed):
    """Soft independent knots, with fixed velocities and birth times per shot."""
    rng=random.Random(seed)
    clouds=[]
    for i in range(rng.randint(19,32)):
        x,y=rng.gauss(0,.88),rng.gauss(0,.46)
        dx,dy=rng.uniform(-.73,.73),rng.uniform(-.4,.4)
        size=rng.uniform(.16,.59)
        cloud=[(rng.gauss(0,size),rng.gauss(0,size*.55),rng.random())
               for _ in range(rng.randint(10,26))]
        clouds.append((x,y,dx,dy,size,rng.uniform(0,.40),cloud))
    return clouds


def title_clearance(x,y,cx,row):
    return ease(max((abs(x-cx)-11)/3,(abs(y-row)-.85)/1.35))


def condense(scene,out,cx,cy,r,p,written,seed):
    if not 0<p<1:
        return
    direction=seed*2.39996323
    scene[12]+=struct.pack('=8f',math.cos(direction),math.sin(direction),10,0,p,0,0,seed)
    tones=(104,147,123,159) if written else (99,141,183,225)
    for x,y,dx,dy,size,delay,cloud in gas(seed):
        t=ease((p-delay)/(1-delay))**(.75+size)
        alpha=4*t*(1-t)
        if alpha<.002:
            continue
        u=cx+r*(x+dx*(1-t))
        v=cy+.5*r*(y+dy*(1-t)-.2*x)
        scene[7].append((u,v,r*size*1.7,tones[1],alpha*.22))
        for a,b,heat in cloud:
            d=r*(1.25-t*heat)
            px,py=u+a*d,v+.5*b*d
            clear=title_clearance(px,py,cx,scene[10])
            out.append((px,py,'.·:+'[int(heat*4)],tones[int(heat*4)],BG,
                        clear*alpha*(.18+.54*heat)))


@lru_cache(maxsize=5)
def fractures(seed):
    """Short, branching faults in unit-sphere coordinates, fixed for one shot."""
    rng=random.Random(seed)
    paths=[]
    def trace(x,y,heading,born,length,branch=False):
        angle=heading
        fork=rng.randint(4,10)
        for j in range(length):
            angle=.66*angle+.34*heading+rng.uniform(-.54,.54)
            step=rng.uniform(.038,.075)
            x+=step*math.cos(angle)
            y+=step*math.sin(angle)
            if x*x+y*y>1:
                break
            born+=step*rng.uniform(.065,.095)
            paths.append((x,y,born,rng.choice('.:+' if branch else '+*+#'),branch))
            if not branch and j==fork:
                trace(x,y,angle+rng.choice((-1,1))*rng.uniform(.68,1.2),
                      born,rng.randint(5,13),True)
    heading=rng.random()*math.tau
    for _ in range(rng.randint(5,7)):
        trace(0,0,heading,rng.uniform(.016,.044),23)
        heading+=rng.uniform(.63,1.39)
    return paths


@lru_cache(maxsize=5)
def debris(seed,kind):
    """Fixed trajectories for one shot, with dense knots and isolated dust."""
    rng=random.Random(seed)
    rays=[]
    bang=kind=='bang'
    # Sample individual velocities in the image plane. A few broad clumps
    # fragment into smaller clumps, each with its own launch time and drag.
    for i in range(rng.randint(16,26) if bang else 17):
        vx,vy=rng.gauss(0,.40),rng.gauss(0,.40)
        if kind=='asteroid' and rng.random()<.68:
            # Project the rim of an ejecta cone along the impact normal.
            side=-1 if seed&1 else 1
            angle=.73+.59*math.cos(rng.random()*math.tau)
            speed=rng.uniform(.28,.82)
            vx,vy=side*speed*math.cos(angle),-speed*math.sin(angle)
        born=rng.uniform(0,.14)
        breadth=rng.uniform(.025,.21)
        if kind=='asteroid':
            breadth*=.4
        for _ in range(rng.randint(2,6)):
            u,v=rng.gauss(vx,breadth),rng.gauss(vy,breadth)
            delay=born+rng.uniform(0,.09)
            width=rng.uniform(.012,.092)
            for j in range(rng.randint(5,23 if bang else 13)):
                speed=rng.uniform(.44,1.35)
                rays.append((rng.gauss(u*speed,width),rng.gauss(v*speed,width),
                             delay+rng.uniform(0,.05),rng.random(),rng.uniform(1.5,4.6),
                             rng.uniform(.38,.85),rng.randrange(2,6) if j==0 else 0))
    for _ in range(420 if bang else 130):
        rays.append((rng.gauss(0,.51),rng.gauss(0,.51),rng.uniform(0,.16),
                     rng.random()**2,rng.uniform(1.6,5),rng.uniform(.32,.88),0))
    return rays


def scatter(out,lights,x,y,span,t,kind,seed,ink):
    if not 0<t<1:
        return
    bang=kind=='bang'
    rupture=kind=='rupture'
    heat=ease(t/(.016 if rupture else .072))*ease((.59-t)/.51)
    lights.extend([(x,y,span*(.07+.47*t),ink,heat*.69),
                   (x,y,span*(.028+.10*t),WHITE,heat*.95)])
    palette=(104,141,183,159,225,WHITE) if bang else (104,147,ink,ink,189,WHITE)
    if kind=='supernova':
        palette=(104,147,159,211,215,WHITE)
    for vx,vy,delay,f,drag,life,trail in debris(seed,kind):
        # Fire the hot debris together, leaving a slower tail of cool dust.
        if rupture:
            delay*=.18
            drag*=.72+1.34*f
            life+=.25*(1-f)
        age=t-delay
        if not 0<age<life:
            continue
        d=span*(1-math.exp(-drag*age))
        px,py=x+vx*d,y+vy*d*.5
        alpha=ease(age/(.016 if rupture else .058))*ease((life-age)/(.64*life))*ease((1-t)/.22)*(.32+.68*f)
        if alpha<.009:
            continue
        hot=f*(1-.45*age/life)
        glyph='..·:+*'[int(hot*5.99)]
        tone=palette[int(5.99*hot)]
        out.append((px,py,glyph,tone,BG,alpha))
        if trail:
            for j in range(1,trail+1):
                tail=span*(1-math.exp(-drag*max(0,age-.009*j)))
                out.append((x+vx*tail,y+.5*vy*tail,':' if j==1 else '·',ink,BG,
                            alpha*(1-j/(trail+1))))
            if f>.73:
                lights.append((px,py,span*(.034+.056*f),tone,alpha*.17))


def big_bang(view,t,seed=0):
    cx,cy,r,written=view.orbit
    cx+=view.shift[0]
    cy+=view.shift[1]
    if t>=1:
        return view.page(0,written)
    _,commands,scene=view.page(0,written,brand=False)
    scene=list(scene)
    p=ease((t-.54)/.46)
    scene[5]=p
    scene[17]=1-ease((t-.27)/.34)
    scene[7]=[(x,y,s,c,a*ease((p-.55)/.45)) for x,y,s,c,a in scene[7] if p>.55]
    out=[]
    scatter(out,scene[7],cx,cy,view.w*.96,(t-.055)/.39,'bang',seed,141)
    if .225<t<.445:
        mask=ease((t-.225)/.04)
        out=[(x,y,c,f,b,a*(1-mask+mask*title_clearance(x,y,cx,view.title_row)))
             for x,y,c,f,b,a in out]
    if t>.50:
        for i,(x,y,c,f,b,a) in enumerate(commands):
            appear=ease((t-.50-.16*((i*47)%97)/97)/.21) if i<len(view.dust) else ease((p-.67)/.33)
            out.append((x,y,c,f,b,a*appear))
        condense(scene,out,cx,cy,r,p,written,seed)
    out.extend(wordmark(view,(t-.225)/.32))
    return 0,out,tuple(scene)


class Disaster:
    """One continuous camera shot. All effects are transient draw commands."""
    duration=3.73
    rupture_time=.17
    impact_time=.255

    @staticmethod
    def choose(written=False):
        roll=random.random()
        if written:
            return 'merger' if roll<.05 else 'disruption' if roll<.40 else 'flare'
        return 'supernova' if roll<.05 else 'asteroid' if roll<.40 else 'rupture'


    def __init__(self,now,kind):
        self.start=now
        self.kind=kind
        self.curtain_end=self.rupture_time if kind=='rupture' else .14 if kind=='asteroid' else .25
        self.seed=random.randrange(1<<20)

    def shock_letters(self,view,out,lights,ox,oy,t,tint,speed):
        """A passing front carries glyphs and shears off their strokes."""
        rng=random.Random(self.seed)
        for x,y,ch,fg,bg,a in wordmark(view):
            dx,dy=x-ox,2*(y-oy)
            d=max(1,math.hypot(dx,dy))
            dt=t-speed*d/view.w
            spin=rng.uniform(-1,1)
            force=rng.uniform(.7,1.3)
            # Sample once per glyph even before impact so the random
            # stream doesn't advance differently on a later frame.
            bits=[(rng.gauss(0,1),rng.gauss(0,1)) for _ in range(8)]
            if dt<=0:
                out.append((x,y,ch,fg,bg,a))
                continue
            if dt>=.63:
                continue
            p=1-math.exp(-3.85*dt)
            vx,vy=dx/d*8*force+spin*1.25+(x-view.w*.5)*.48,dy/d*4*force
            xx,yy=x+p*vx,y+.5*p*vy
            flash=ease(dt/.037)*ease((.21-dt)/.17)
            if flash>.01:
                lights.append((xx,yy,2.1,tint,.36*flash))
            if dt<.39:
                out.append((xx,yy,ch,fg,bg,ease((.39-dt)/.19),spin*p*2,1+.26*flash))
            dust=ease((dt-.14)/.16)*ease((.63-dt)/.36)
            if dust>.001:
                for j,(u,v) in enumerate(bits):
                    f=p*p*(.32+.16*j)
                    out.append((xx+f*u*3,yy+f*v*1.7,'|+-.·:·.'[j],
                                WHITE if j<2 else tint,bg,dust*(1-.07*j)))

    def tidal_letters(self,view,out,cx,cy,r,age,sign,mode,bx,by,mass):
        """Resolve a stretched letter into a stream along its previous path."""
        for i,(x,y,ch,fg,bg,a) in enumerate(wordmark(view)):
            dx,dy=x-cx,2*(y-cy)
            theta=math.atan2(dy,dx)
            distance=math.hypot(dx,dy)
            # Release the leading edge first so successive glyphs peel
            # away from the word instead of crossing the previous one.
            delay=(9-i if sign>0 else i)*(.025 if mode==1 else .044)
            phase=(age-.22-delay)/.88
            if phase<=0:
                out.append((x,y,ch,fg,bg,a))
                continue
            for j in range(12):
                p=min(1,max(0,phase-j*.018))
                warp=p*p
                angle=theta+sign*(.76+.42*mode)*warp
                radius=distance+(.73*r-distance)*warp
                xx,yy=cx+radius*math.cos(angle),cy+.5*radius*math.sin(angle)
                # The companion lenses the type and the sky together.
                if mass:
                    u,v=(xx-cx)/r-bx,2*(yy-cy)/r-by
                    lens=ease(p/.19)*mass*mass/(.18+u*u+v*v)
                    xx+=r*lens*u
                    yy+=.5*r*lens*v
                if j==0:
                    if p<.82:
                        out.append((xx,yy,ch,fg,bg,ease((.82-p)/.28),
                                    -sign*warp*1.74,1+2.4*warp))
                elif 0<p<1:
                    alpha=ease((p-.17)/.45)*ease((1-p)/.23)*(1-j/13)
                    if alpha>.005:
                        out.append((xx,yy,'·:.'[j%3],159 if j<4 else ICE,bg,alpha))

    def horizon(self,view,scene,commands,age,cx,cy,r):
        """The gas and the light change. The central shadow stays dark."""
        out=[]
        mode={'flare':1,'disruption':2,'merger':3}[self.kind]
        fade=1-ease((age-1.19)/.56)
        onset=ease((age-.22)/.48)
        scene[5]=fade
        scene[7]=[(x,y,s,c,a*fade) for x,y,s,c,a in scene[7]]
        scene[17]=ease((age-1.32)/.47)
        scene[18]=1-(.16 if mode==3 else .075)*onset
        # The primary lens can pull light inward by up to .57 radii
        # beyond the camera zoom. Include those stars before deflection.
        commands.extend(view.sky_margin(scene[18],.58*r*onset))
        sign=-1 if self.seed%2 else 1
        start=(self.seed%997)*math.tau/997
        # A projected companion crosses the line of sight, accelerating
        # as separation decreases. The renderer masks the far-side disk.
        orbit=ease((age-.06)/1.29)
        angle=start+sign*(2.6*age+6.1*orbit*orbit)
        separation=2.45*(1-orbit)
        bx=separation*math.cos(angle)
        by=.67*separation*math.sin(angle)
        mass=.43*ease(age/.26)*ease((1.42-age)/.33) if mode==3 else 0
        if mode==3:
            # Use the same projected separation for both bodies. Ease into
            # the primary's reflex motion as the companion comes into view.
            fraction=.23*ease(age/.37)
            sx,sy=-fraction*bx*r,-fraction*by*r*.5
            cx+=sx
            cy+=sy
            scene[1]+=sx
            scene[2]+=sy
        if age>=.25:
            scene[12]+=struct.pack('=8f',bx,by,11,mode,age,sign,mass,start)
        for x,y,ch,ink,bg,a in commands:
            dx,dy=(x-cx)/r,2*(y-cy)/r
            # Differential deflection is strongest close to either shadow.
            d2=dx*dx+dy*dy
            shift=onset*(.13+.65*ease((age-1.05)/.58))/(.48+d2)
            u,v=dx-bx,dy-by
            lens=mass*mass/(.18+u*u+v*v)
            visibility=fade*ease((math.hypot(u,v)-mass)/.13) if mass else fade
            if visibility>.002:
                sx,sy=r*(lens*u-shift*dx),.5*r*(lens*v-shift*dy)
                out.append((x+sx,y+sy,ch,ink,bg,a*visibility))
                if ch in '.·+' and abs(sx)+2*abs(sy)>1:
                    for j in range(1,4):
                        f=1-.075*j
                        out.append((x+sx*f,y+sy*f,'·',ICE,bg,a*visibility*(4-j)*.14))
        self.tidal_letters(view,out,cx,cy,r,age,sign,mode,bx,by,mass)

        def point(x,y,ch,ink,alpha):
            alpha*=fade
            if alpha>.01:
                out.append((cx+x*r,cy+.5*y*r,ch,ink,BG,min(1,alpha)))

        def light(x,y,size,ink,alpha):
            scene[7].append((cx+x*r,cy+.5*y*r,size*r,ink,alpha*fade))

        if mode==1:
            # Clumps drift at different rates in the disk. The approaching
            # side is brighter. Hide the far arc behind the shadow.
            for i in range(210):
                lag=(i%70)/70
                ring=1.35+.48*(i//70)
                a=start+sign*(age*9/ring**1.5-lag*1.78)
                x=ring*math.cos(a)
                y=.20*math.sin(a)+.072*x+.04*math.sin(i*73)
                if math.sin(a)<0 and abs(x)<.85:
                    continue
                # Faint flickering between the larger infrared flares.
                flicker=.82+.11*math.sin(16*age+ring*start)+.07*math.sin(25*age+ring)
                peak=ease(1-abs(age-.46-.24*ring)/.19)
                power=onset*(1-lag)**1.8*(.76-.25*sign*math.sin(a))*(flicker+.65*peak)
                point(x,y,'*+:.'[int(4*lag)],WHITE if lag<.2 else ICE,power)
                if i%70==0:
                    light(x,y,.64,159,power*.61)
        elif mode==2:
            # The leading side of a star falls faster. Successive slices
            # stretch into a long tidal stream that joins the disk.
            approach=math.copysign(.92+.28*abs(math.sin(start)),math.cos(start))
            for i in range(210):
                f=i/210
                q=ease((age-.63*f*onset)/1.01)
                size=.17*(1-.94*q)*math.sqrt(f)
                a=i*2.39996+start
                x=sign*(2.42-1.52*q)+size*math.cos(a)
                y=.072*x+approach*(1-q+.24*math.sin(math.pi*q))+size*math.sin(a)
                alpha=ease(age/.17)*(1-ease((q-.85)/.15))
                point(x,y,'@o+:.'[min(4,int(4*f+q))],WHITE if f<.44 else 222,alpha)
                if i%35==0:
                    light(x,y,.56,222,.32*alpha)
            light(.93*sign,.07*sign,1.25,159,ease((age-.82)/.38)*.68)
        elif mass>.001:
            # A smaller lensed disk, foreshortened across the near side.
            # Gas gets stripped as the companion approaches the main shadow.
            bright=ease(mass/.31)
            slope=.29*math.sin(start+age)
            for i in range(144):
                a=i*math.tau/144
                u,v=math.cos(a),math.sin(a)
                arc=.82+.18*math.cos(3*a+angle)
                power=bright*arc*(.6+.34*sign*u)
                point(bx+mass*u,by+mass*v,'·:+.'[i%4],159,power)
                for j in (-1,1):
                    x=1.91*u
                    y=slope*x+.19*v+j*.043
                    if v<0 and x*x+y*y<1:
                        continue
                    point(bx+mass*x,by+mass*y,'·:+.'[i%4],
                          159 if j==1 else ICE,power*(1-u*u)**.45)
            light(bx+sign*mass,by+sign*slope*mass,mass*.67,159,.32*bright)
        return 0,out,tuple(scene)

    def page(self,view,now):
        age=max(0,now-self.start)
        cx,cy,r,written=view.orbit
        cx+=view.shift[0]
        cy+=view.shift[1]
        tint=ICE if written else LILAC
        # Impact point and time determine the direction of the shock front.
        ox,oy=cx,cy
        color=tint
        rupture=self.kind=='rupture'
        impact=self.rupture_time if rupture else .49
        # Hold the approach and impact point fixed for the whole shot.
        side=-1 if self.seed&1 else 1
        offset=math.sin(self.seed*2.39996)
        if self.kind=='asteroid':
            ox,oy=cx+side*(.62+.12*offset)*r,cy-(.27-.07*offset)*r
            color=PEACH
            impact=self.impact_time
        elif self.kind=='supernova':
            ox,oy=(.5+side*.32)*view.w,max(2,cy-(.19+.18*offset)*r)
            color=159
            impact=.70
        t=age-impact
        front=math.hypot(cx-ox,2*(cy-oy))/view.w
        elapsed=t-front*.64
        restore=ease((age-2.46)/1.27)
        presence=1-ease((elapsed-.29)/.59)+restore
        view.targets=[]
        _,commands,scene=view.page(0,written,brand=False)
        scene=list(scene)
        if written and age<1.81:
            return self.horizon(view,scene,commands,age,cx,cy,r)
        if self.kind=='supernova':
            pull=ease(age/.59)*(1-ease((age-1.49)/.32))
            recoil=.038*ease(t/.085)*ease((.38-t)/.29)
            scene[18]=1-.21*pull+recoil
        scene[5]=min(1,presence)
        scene[17]=ease((age-1.39)/.41)*(1-ease((age-1.88)/.53))
        scene[7]=[(x,y,s,c,a*presence) for x,y,s,c,a in scene[7] if presence>.001]
        if age>=self.curtain_end and elapsed<.88:
            # Kind 8 drives the actual orbital mesh, including the rings.
            scene[12]+=struct.pack('=8f',ox-cx,2*(oy-cy),8,0,elapsed,rupture,0,self.seed)
        out=[]
        def emit(x,y,ch,ink,a):
            if a>.003:
                out.append((x,y,ch,ink,BG,min(1,a)))
        def glow(x,y,size,ink,a):
            if a>.003:
                scene[7].append((x,y,size,ink,a))
        if scene[18]<1:
            commands.extend(view.sky_margin(scene[18]))
        speed=.28 if rupture else .64
        if age<1.81:
            self.shock_letters(view,out,scene[7],ox,oy,t,color,speed)
        for x,y,ch,ink,bg,a in commands:
            dx,dy=x-ox,2*(y-oy)
            d=max(1,math.hypot(dx,dy))
            hit=t-speed*d/view.w
            p=ease(hit/(.23 if rupture else .54))
            fade=(1-ease((hit-.03)/(.22 if rupture else .44)))*(1-ease((age-1.32)/.38))
            if restore:
                fade=ease((restore-.22*y/view.h)/.78) if ch in ".·+" else ease((restore-.56-.14*y/view.h)/.30)
                p=-(1-fade)*.14
            if fade>.002:
                shift=p*(7+4*math.sin(x*37+y*13))/d
                xx,yy=x+dx*shift,y+.5*dy*shift
                if ch in '.·+' and 0<hit<.36:
                    # A moving flash of starlight traces the shock front.
                    flash=ease(hit/.048)*ease((.36-hit)/.31)*fade
                    out.append((xx,yy,'+' if ch=='+' else '·',WHITE,bg,flash*.82))
                    for j in range(1,4):
                        f=.15*j*shift
                        out.append((xx-dx*f,yy-.5*dy*f,'.',color,bg,flash*(4-j)*.16))
                out.append((xx,yy,ch,ink,bg,a*fade))
        if self.kind=='asteroid' and t<.12:
            # Cross at speed from the first frame. Let the wake burn off
            # at the impact point instead of erasing it on contact.
            travel=min(1,age/impact)
            p=travel*(.74+.26*travel)
            wake=ease((.12-t)/.12)
            origin=view.w+4 if side>0 else -4
            entry=1+(.1+.08*offset)*view.h
            x=ox*p+origin*(1-p)
            y=oy*p+entry*(1-p)
            heading=math.atan2(2*(oy-entry),ox-origin)
            for i in range(145):
                f=i/145
                d=f*(21+28*p)
                a=heading+.092*math.sin(i*43)+.038*math.sin(f*8-age*15)
                emit(x-d*math.cos(a),y-.5*d*math.sin(a),'*+:.·'[int(f*5)],
                     (WHITE,PEACH,215,132)[i%4],wake*(1-f)**1.55)
            for j,line in enumerate((' .o+.','(@%#o)',' *xo')):
                for i,ch in enumerate(line):
                    if t<0 and ch!=' ':
                        emit(x+i-3,y+j-1,ch,WHITE if (i-3)*side<0 else PEACH,1)
            # Occasionally a train of smaller fragments follows the leader.
            if t<0 and self.seed&2:
                for j in range(1,6):
                    gap=(j*4+.4*j*j)*(1-p**5)
                    xx=x-gap*math.cos(heading)
                    yy=y-.5*gap*math.sin(heading)+.09*gap*math.sin(j+self.seed)
                    emit(xx,yy,'o*+·.'[j-1],215,1-.10*j)
            glow(x,y,8,215,.74*wake)
            if t>0:
                glow(ox,oy,r*.84,WHITE,.95*ease(t/.018)*wake)
        if self.kind=='supernova' and t<.69:
            # The star collapses into a bright pinprick just before ignition.
            rise=ease(age/.50)
            collapse=ease((t+.19)/.16)
            flash=ease((t+.025)/.067)*ease((.52-t)/.48)
            f=rise*(1-.86*collapse)+flash
            for j in range(8):
                angle=j*math.pi/4
                for i in range(1,23):
                    d=i*f*(1 if j%2==0 else .48)
                    emit(ox+d*math.cos(angle),oy+.5*d*math.sin(angle),
                         '-\\|/'[j%4],WHITE if i<9 else color,min(1,f)*(1-i/23))
            emit(ox,oy,'*',WHITE,rise)
            glow(ox,oy,4+19*f,color,.64*f)
            glow(ox,oy,2+6*f,WHITE,.94*rise*ease((.36-t)/.31))
            if t>0:
                # Two hot jets pierce the wider ejecta from the stellar core.
                reach=view.w*(1-math.exp(-6*t))
                for side in (-1,1):
                    for i in range(110):
                        u=(i+1)/110
                        d=side*reach*u
                        spread=(.5+abs(d)*.055)*math.sin(i*191+self.seed)
                        emit(ox+d*.945,oy-.16*d+spread*.5,
                             '*+:.·'[min(4,int(5*u))],WHITE if u<.26 else 159,
                             flash*(1-u*u))
                glow(ox,oy,view.w*.57,159,.59*flash)
                glow(ox,oy,view.w*.28,WHITE,.88*flash)
        if rupture and t<.095:
            # A short fracture, a single local flash, then free flight.
            flash=ease((t+.036)/.045)*ease((.095-t)/.086)
            fade=ease((.035-t)/.042)
            for u,v,born,ch,branch in fractures(self.seed):
                # Keep the foreground ring intact until the blast reaches it.
                h=.28*u+.96*v
                if h>0 and 1.28<math.hypot(.96*u-.28*v,h/.245)<2.36:
                    continue
                strength=ease((age-born)/.019)*fade
                emit(cx+r*u,cy+.5*r*v,ch,225 if branch else WHITE,
                     strength*(.59 if branch else .95))
            glow(cx,cy,r*.84,225,.42*ease(age/.12)*fade)
            glow(cx,cy,r*1.65,WHITE,.86*flash)
        scatter(out,scene[7],ox,oy,view.w*1.08,t/(1.39 if rupture else 1.09),
                self.kind,self.seed,color)
        if age>1.85:
            condense(scene,out,cx,cy,r,restore,written,self.seed)
            out.extend(wordmark(view,(age-1.85)/.66))
        return 0,out,tuple(scene)
