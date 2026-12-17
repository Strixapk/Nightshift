// Static projection from mac_pixel.projection. Light is sampled at display
// time. Draw batches of equal ink in Core Text, independent of UI text size.
typedef struct {
    float x,y,kind,light,phase,rate,arrival,seed;
} Sample;

enum {Steps=81, Bins=4*Steps, Batch=48};
    static const int orbitTones[][11]={
        {17,54,61,63,99,141,177,183,219,225,231},
        {53,89,132,168,209,215,222,228,229,230,231},
        {17,18,25,31,37,44,45,87,123,159,231},
        // Stellar and label colors for Help on the black hole screen.
        {17,18,25,104,147,146,183,189,123,159,231}
    };
static void paintBatch(CGContextRef ctx, int bin, CGPoint *positions, int nGlyphs,
                       CGGlyph *glyphs, CTFontRef font) {
    CGGlyph run[Batch];
    const int (*tones)[11]=orbitTones;
    int k=bin/Steps,level=bin%Steps;
    double limb=level/8.;
    int j=MIN(9,(int)limb);
    double t=limb-j;
    CGFloat *p=palette[tones[k][j]],*q=palette[tones[k][j+1]];
    CGContextSetRGBFillColor(ctx,p[0]+t*(q[0]-p[0]),p[1]+t*(q[1]-p[1]),p[2]+t*(q[2]-p[2]),1);
    CGGlyph glyph=glyphs[MAX(1,(int)round(limb))];
    for(int i=0;i<nGlyphs;i++) run[i]=glyph;
    CTFontDrawGlyphs(font,run,positions,nGlyphs,ctx);
}

static const double rose[3]={1,.34,.74}, periwinkle[3]={.36,.53,1};

// Match the foreground disk in space._surface. Its moving gas occludes
// infalling fragments, even in the dark gap inside the bright circular rim.
static double diskVisibility(double u,double v,double radius,double seconds) {
    double tip=smooth((3.14-fabs(u))/1.08);
    double center=.072*u+.085*fmax(0,1-u*u)+.17*sin(2.6*u-1.25*seconds)*tip/radius;
    double width=fmax(1.15/(2*radius),.21-.042*fabs(u));
    return smooth((fabs(v-center)-1.8*width)*radius/.65);
}

// The circular rim is light, not an opaque annulus. The near-side spray
// crosses it before slipping behind it on the return. The foreground
// disk still covers both legs, including the longer, screen-space sparks.
static double frqParticleVisibility(double u,double v,double radius,double seconds,double fall) {
    double disk=diskVisibility(u,v,radius,seconds);
    double rim=smooth((.105-fabs(hypot(u,v)-.83))/.075);
    return disk*(1-rim*smooth(fall/.24));
}

// A fixed spray per pole. Evaluate the flight analytically so dropped frames
// and repeated key presses never shuffle the fragments or reset their motion.
static void scatterAir(CGContextRef ctx, Sample pole, const char *roots, int rootCount, bool written, CGFloat cx, CGFloat cy,
                       double radius, double tilt, double seconds, double titleOffset, int count, CGFloat w, CGFloat baseline,
                       CTFontRef font, CGGlyph *glyphs) {
    double age=fabs(pole.rate);
    if(!rootCount || age<.075 || age>1.56 || pole.light<=0) return;
    const double *hue=written ? periwinkle : rose;
    uint32_t state=1+(uint32_t)(pole.phase*1000000);
    double ct=cos(tilt),st=sin(tilt);
    for(int i=0;i<count;i++) {
        double rnd[5];
        for(int j=0;j<5;j++) {
            state=1664525u*state+1013904223u;
            rnd[j]=state/4294967296.;
        }
        Sample root;
        memcpy(&root,roots+(i%rootCount)*sizeof(Sample),sizeof(Sample));
        double delay=root.phase;
        double t=(age-delay)/(written ? .76+.32*rnd[2] : .56+.40*rnd[2]);
        if(t<=0 || t>=1) continue;
        // Each root is a unit surface normal. Its sky-plane component
        // shortens towards the viewer. A little tangent spread only appears
        // after liftoff so the first motion is always along that normal.
        double nx=root.x,ny=root.y,nz=root.light;
        double phi=2*M_PI*rnd[0],tx=cos(phi),ty=sin(phi);
        double dot=tx*nx+ty*ny;
        tx-=dot*nx; ty-=dot*ny;
        double flight=t*(1.65-.65*t);
        double fall=written ? fmax(0,(t-.28)/.72) : 0;
        if(written) flight=1-pow(fmax(0,1-t/.28),2);
        double height=(.14+.31*rnd[4])*(1-.27*ny*ny)*flight;
        double spread=(.08+.22*nz)*height*flight;
        double u=nx*(1+height)+tx*spread;
        double v=ny*(1+height)+ty*spread;
        double visibility=1;
        if(written) {
            // A near fragment accelerates ahead of its neighbors.
            // Integrate short filaments along the same path at successively
            // earlier times. Each one slips below a different part of the rim.
            double bend=(.62+2.34*rnd[3])*(rnd[0]<.18 ? -1 : 1);
            double stop=fmin(.89,(.25+.42*rnd[1])/fmax(.01,hypot(u,v)));
            int segments=fall>.06 && i%3==0 ? 5 : 0;
            for(int j=segments;j>=0;j--) {
                double f=fmax(0,fall-.018*j);
                double spin=bend*f*(.22+.78*f);
                double scale=1-(1-stop)*f*(.38+.62*f);
                double px=scale*(u*cos(spin)-v*sin(spin));
                double py=scale*(u*sin(spin)+v*cos(spin));
                if(!j) { u=px; v=py; break; }
                double a=pole.light*smooth((fall-.06)/.25)*smooth((1-t)/.19)
                         *(6-j)*.124*frqParticleVisibility(px,py,radius,seconds,f);
                if(a<.018) continue;
                CGPoint tail=CGPointMake(cx+w*(radius*(ct*px-st*py)-.25),
                                         cy-w*radius*(st*px+ct*py)+baseline);
                CGContextSetRGBFillColor(ctx,.45,.65,1,a);
                CTFontDrawGlyphs(font,&glyphs[j<=2 ? 2 : 1],&tail,1,ctx);
            }
            visibility=frqParticleVisibility(u,v,radius,seconds,fall);
        } else {
            // The near side of the rings also occludes passing sparks.
            double h=.28*u+.96*v;
            double ring=hypot(.96*u-.28*v,h/.245);
            if(h>0 && ring>1.28 && ring<2.36)
                visibility=smooth((nz*(1+height)-h*3.95+.04)/.12);
        }
        double x=radius*(ct*u-st*v),y=radius*(st*u+ct*v);
        // Leave the title and library controls clear even on compact screens.
        double space=written ? 1 : smooth((radius+6.5-fabs(y))/2.5);
        space*=smooth(fmax(fabs(x)-11,fabs(y+titleOffset)-1.6)/1.6);
        double alpha=visibility*space*pole.light*smooth(t/.10)*smooth((1-t)/(written?.19:.42));
        if(alpha<.01) continue;
        // Sparks brighten individually as they clear the softer rim.
        double glint=sin(M_PI*smooth((t-.04)/(.39+.35*rnd[0])));
        double hot=(1-t)*(.32+.52*rnd[2])+(.24+.22*nz)*glint;
        if(written) hot+=.36*smooth((t-.45)/.35);
        hot=fmin(1,hot);
        CGContextSetRGBFillColor(ctx,hue[0]+hot*(1-hue[0]),hue[1]+hot*(.9-hue[1]),
                                 hue[2]+hot*(1-hue[2]),alpha);
        CGPoint pos=CGPointMake(cx+w*(x-.25),cy-w*y+baseline);
        int index=1+(int)(5*rnd[3]*(1-t))+(written && t>.58);
        if(written && i%3==0) index=5;
        if(!written) {
            index+=t<.72 ? 2 : 1;
            if(i%13==0) {
                glow(ctx,pos.x+.25*w,pos.y+.19*w,1.28*w,1.28*w,219,.12*alpha);
                index=t<.67 ? 6 : 5;
            }
            double vx=u-nx,vy=v-ny;
            double trailSize=w*.56/fmax(.07,hypot(vx,vy));
            for(int j=(i%2 ? 1 : 2);j>0;j--) {
                CGPoint trail=CGPointMake(pos.x-trailSize*j*(ct*vx-st*vy),pos.y+trailSize*j*(st*vx+ct*vy));
                CGContextSetRGBFillColor(ctx,1,.44,.82,alpha*(3-j)*.24);
                CTFontDrawGlyphs(font,&glyphs[1],&trail,1,ctx);
            }
            // Near-facing sparks move mainly in depth. A darker trailing
            // edge keeps them readable over dense, sunlit ASCII cells.
            if(nz>.24 && u*u+v*v<1) {
                CGPoint shade=CGPointMake(pos.x+.10*w,pos.y-.13*w);
                CGContextSetRGBFillColor(ctx,.05,.02,.12,.76*nz*alpha);
                CTFontDrawGlyphs(font,&glyphs[index],&shade,1,ctx);
            }
            CGContextSetRGBFillColor(ctx,1,.42+.51*hot,.81+.19*hot,alpha);
        }
        CTFontDrawGlyphs(font,&glyphs[index],&pos,1,ctx);
    }
}

// Stable noise per surface glyph and per shot. A draw never resamples it.
static double grain(double n) {
    double h=sin(n)*43758.5453;
    return h-floor(h);
}

// A continuous random field around each magnetic pole. The lookup wraps at
// the seam and stays fixed for the whole press as the current moves through it.
typedef struct {
    double knot[128];
    double radiusXY;
} Current;

static void initCurrent(Current *field, Sample pole) {
    // Match Ribbon.make_sources so a spark leaves the fold at its birth time.
    uint32_t state=1+(uint32_t)(pole.phase*1048576);
    field->radiusXY=hypot(pole.x,pole.y);
    for(int i=0;i<128;i++) {
        state=1664525u*state+1013904223u;
        field->knot[i]=(state>>8)/16777216.;
    }
}

static inline double currentAt(const Current *field,double turn,int count,int start) {
    double pos=count*(turn-floor(turn));
    int i=(int)pos;
    double a=field->knot[start+i%count],b=field->knot[start+(i+1)%count];
    return a+(b-a)*smooth(pos-i);
}

static void paintOrbit(CGContextRef ctx,PyObject *scene,CGPoint o,CGFloat w,CTFontRef font,double scramble) {
    PyObject *buffer=PyTuple_GET_ITEM(scene,SceneMesh);
    double intro=num(scene,SceneOpening);
    if(!PyBytes_GET_SIZE(buffer) || intro<=.015) return;
    static const UniChar ramp[]={' ','.',':','-','=','+','o','x','%','#','@'};
    CGGlyph glyphs[11];
    CTFontGetGlyphsForCharacters(font,ramp,glyphs,11);
    CGPoint points[Bins][Batch];
    int count[Bins]={0};
    CGFloat cx=o.x+num(scene,SceneCenterX)*w,cy=o.y-num(scene,SceneCenterY)*2*w;
    CGFloat baseline=(CTFontGetDescent(font)-CTFontGetAscent(font))*.5;
    double seconds=num(scene,SceneOrbitTime),radius=num(scene,SceneRadius);
    double tilt=num(scene,SceneTilt),ct=cos(tilt),st=sin(tilt);
    double titleOffset=2*(num(scene,SceneCenterY)-num(scene,SceneTitleRow)-.5);
    char *data=PyBytes_AS_STRING(buffer);
    size_t n=PyBytes_GET_SIZE(buffer)/sizeof(Sample);
    CGRect clip=CGRectInset(CGContextGetClipBoundingBox(ctx),-w,-w);
    // Trailing kind-3 records describe a light field, not extra pixels.
    // At most 31 presses before the disaster (mac_bursts.LIMIT).
    enum {MaxBands=32};
    Sample poles[MaxBands];
    Current fields[MaxBands];
    double dissolve[MaxBands]={0};
    int countPoles=0;
    while(n && countPoles<MaxBands) {
        Sample pole;
        memcpy(&pole,data+(n-1)*sizeof(Sample),sizeof(Sample));
        if(pole.kind!=3) break;
        initCurrent(&fields[countPoles],pole);
        poles[countPoles++]=pole;
        n--;
    }
    // Screen-space embers precede the pole records and outlive their bands.
    Sample fx={0};
    if(n) {
        Sample tail;
        memcpy(&tail,data+(n-1)*sizeof(Sample),sizeof(Sample));
        if(tail.kind==8 || tail.kind==10 || tail.kind==11) { fx=tail; n--; }
    }
    const char *roots[MaxBands]={0};
    int rootCount[MaxBands]={0};
    for(int j=0;j<countPoles && n;j++){
        Sample header;
        memcpy(&header,data+(n-1)*sizeof(Sample),sizeof(Sample));
        if(header.kind!=13 || !(header.light>=1 && header.light<=64 && header.light<n)) break;
        dissolve[j]=header.x;
        rootCount[j]=(int)header.light;
        n-=rootCount[j]+1;
        roots[j]=data+n*sizeof(Sample);
    }
    size_t end=n;
    while(n) {
        Sample ember;
        memcpy(&ember,data+(n-1)*sizeof(Sample),sizeof(Sample));
        if(ember.kind!=6) break;
        n--;
    }
    // The moon is in screen space. Project its offset shadow back into
    // the tilted surface, only during a foreground transit.
    double angle=seconds*.57+.6;
    double mx=2.55*cos(angle)+.105,my=.8*sin(angle)+.065;
    bool transit=sin(angle)>0 && mx*mx+my*my<1.22;
    double storm=seconds*.39-1.37;
    double stormX=.87*sin(storm), visible=smooth(cos(storm)*3);
    double beat=fmod(seconds,5.37)-3.24;
    double lightning=visible*(smooth(1-fabs(beat)/.16)+.62*smooth(1-fabs(beat-.28)/.11));
    double spokes=smooth(.5+.5*sin(.88*seconds-.9));
    double scale=1;
    bool written=false;
    for(size_t i=0;i<n;i++){
        Sample s;
        memcpy(&s,data+sizeof(Sample)*i,sizeof(Sample));
        if(s.kind==9) {
            for(int bin=0;bin<Bins;bin++) if(count[bin]) {
                paintBatch(ctx,bin,points[bin],count[bin],glyphs,font);
                count[bin]=0;
            }
            scale=s.x;
            CGContextSetAlpha(ctx,s.light);
            continue;
        }
        double x=s.x*scale,y=s.y*scale,light=s.light;
        int k=(int)s.kind;
        bool shadowCell=k==7;
        if(shadowCell && countPoles) k=2;
        else if(k>2) continue;
        if(k==2) written=true;
        if(scramble>0) {
            double phase=scramble-.15-.10*x/radius-.07*y/radius-.055*s.seed;
            if(phase>.36) continue;
            if(phase>0) {
                int code=((int)(s.seed*173+500)+(int)(scramble*22)*7)%10;
                int level=(code+1)*8;
                // Scramble in colors already used by this world.
                int alternate=(code+(int)(s.seed*91+100))%2;
                int tone=k==2 ? 2+alternate : alternate;
                int bin=Steps*tone+level;
                if(phase>.12+.24*(.5+.5*s.seed)) continue;
                CGPoint pos=CGPointMake(cx+w*(ct*x-2*st*y-.25),cy-w*(st*x+2*ct*y)+baseline);
                points[bin][count[bin]++]=pos;
                if(count[bin]==Batch) {
                    paintBatch(ctx,bin,points[bin],Batch,glyphs,font);
                    count[bin]=0;
                }
                continue;
            }
        }
        double a=s.phase-s.rate*seconds;
        double u=x/radius,v=2*y/radius,d2=u*u+v*v;
        if(k==1) {
            double z=fmax(0,cos(a));
            z*=z; z*=z; z*=z; z*=z; z*=z;
            light+=.31*z+.08*sin(5*a);
            // Short-lived groups of dusty spokes cross the inner ring.
            double rho=hypot(.96*u-.28*v,(.28*u+.96*v)/.245);
            if(rho<1.90 && spokes>.001) {
                double phi=a+1.61+.14*(rho-1.6);
                double group=smooth((cos(phi)-.91)/.09)*smooth((1.90-rho)/.14);
                light+=spokes*group*(.17*cos(34*phi)+.08*cos(57*phi)-.07);
            }
        } else if(k==2 && !shadowCell) {
            // Fade the disk tips and the inside/outside of the light ring.
            // Modulate existing light so dark samples never flicker on.
            double d=hypot(x,2*y)/radius;
            double tip=smooth((3.14-fabs(x)/radius)/1.08);
            double rim=s.rate>2 ? 1 : smooth((d-.69)/.13)*smooth((1.22-d)/.26);
            light*=tip*rim*(1+.18*sin(a)+.08*cos(2*a));
            y+=.085*sin(2.6*x/radius-1.25*seconds)*tip;
        } else if(!shadowCell) {
            double depth=sqrt(fmax(0,1-d2));
            light=light*(.64+.36*depth)+.09*depth+.085*sin(a)+.04*cos(1.9*s.phase-seconds*.65);
            // Pulses diffuse through a moving patch of cloud. Neither
            // lightning nor the moon shadow paints over foreground rings.
            if(d2<1) {
                double h=.96*u-.28*v-stormX, lat=.28*u+.96*v+.47;
                if(visible>0 && fabs(h)<.36 && fabs(lat)<.15) {
                    double band=lat+.025*sin(21*h+seconds);
                    double patch=smooth(1-h*h*10-band*band*56);
                    light+=patch*(.09*visible*sin(40*band+8*h)
                           +lightning*(.48+.16*cos(52*h+20*band)));
                }
                if(transit) {
                    double dx=ct*u-st*v-mx,dy=st*u+ct*v-my;
                    light*=1-.89*smooth((.010-dx*dx-dy*dy)/.008);
                }
            }
        }
        double energy=0, strongest=0, overlap=0, loss=0;
        // Keep both the accretion disk and bright photon ring independent.
        const double edge=k==2 ? 1.085 : 1.10;
        bool atmosphere=d2<edge*edge && (k==0 ||
            (k==2 && s.rate<=2 && (d2>.90*.90 || d2<.73*.73)));
        if(countPoles && atmosphere) {
            double z=sqrt(fmax(0,1-d2));
            double d=sqrt(d2), angle=atan2(v,u);
            // Taper the entire launch site, including the early flash and
            // overlapping bands. Keep a soft connection to the first sparks.
            double taper=smooth((edge-d)/.085);
            for(int j=0;j<countPoles;j++) {
                Sample pole=poles[j];
                const Current *field=&fields[j];
                double age=fabs(pole.rate), drift=pole.rate;
                double dot=u*pole.x+v*pole.y;
                double dist=(d>=1 ? dot/d : dot+z*pole.arrival)-pole.seed;
                bool shadow=k==2 && d<.73;
                if(d<1 && shadow && pole.seed>.96) dist*=4.4;
                // Even the broadest fold has negligible haze this far out.
                // Skip noise lookups and transcendental functions off-band.
                if(fabs(dist)>.53 || pole.light<.002) continue;
                // Distance around the band in its own tangent plane keeps
                // the varying folds and gaps attached to the sphere.
                double turn=atan2(v*pole.x-u*pole.y,
                    dot*pole.arrival-z*field->radiusXY*field->radiusXY)/(2*M_PI);
                double coarse=currentAt(field,turn+.012*drift,7,0);
                double fine=currentAt(field,turn-.032*drift,18,7);
                double thread=currentAt(field,turn+.046*drift,43,25);
                double power=.38+.62*smooth(.97*coarse+.61*fine-.20);
                double fold=.13*(coarse-.5)+.084*(fine-.5)+.045*(thread-.5);
                double width=.55+.9*currentAt(field,turn-.011*drift,11,68);
                dist+=fold;
                if(fabs(dist)>.29*width) continue;
                double weight=1;
                if(d>=1) {
                    // Broken curtains rise at different heights around the limb.
                    double h=d-1;
                    double az=angle/(2*M_PI);
                    double spoke=currentAt(field,az+.012*drift-.05*h,49,79);
                    double tuft=currentAt(field,az+.008*drift,11,68);
                    double height=.055+.024*tuft+.021*spoke;
                    // Continue the actual crossing of the limb, without
                    // creating a second launch site at the pole's bearing.
                    dist=dot/d-pole.seed+fold;
                    weight*=(.26+.74*spoke)*smooth((height-h)/.051);
                }
                double w=dist/width;
                double core=fabs(w)>.12 ? 0 : exp(-w*w*(shadow?1350:670));
                double branch=w+.18*(fine-.5)+.055*(thread-.5);
                double fork=thread<.36 || fabs(branch)>.066 ? 0 : exp(-branch*branch*2550)*smooth((thread-.36)/.49);
                double haze=exp(-w*w*97)*(.16+.42*thread);
                // Retire dim folds first. Bright threads linger and cool
                // at their own pace, without changing an active curtain.
                if(dissolve[j]>0)
                    weight*=1-smooth((dissolve[j]-.53*thread-.18*fine)/.43);
                double local=weight*power*fmin(1,core+.86*fork+haze);
                // Preserve bright knots on the unlit side without flooding
                // the dark gaps between branches.
                double flux=pole.light*(shadow ? 1-(1-local)*(1-local) : local);
                double patch=local*smooth((d-.82)/.16);
                loss=fmax(loss,patch*smooth((age-.12)/.27)*smooth((1.19-age)/.62)*pole.light);
                // Leave a soft, irregular base while the sparks separate.
                double afterglow=.54*smooth((1.03-age)/.57);
                double launch=.46*smooth((.43-age)/.25)+afterglow;
                flux=fmin(1,flux*(1+.22*launch*patch));
                overlap=fmax(overlap,fmin(strongest,flux));
                strongest=fmax(strongest,flux);
                energy+=flux*(1-energy);
            }
            energy*=taper*(.86-.18*smooth((d-.94)/.12));
            overlap*=taper;
            loss*=taper;
        }
        if(k==2 && (energy>0 || loss>0)) {
            double d=sqrt(d2);
            double visible=diskVisibility(u,v,radius,seconds)*
                (d<.73 ? .97*smooth((.73-d)/.09) : smooth((d-.90)/.07));
            energy*=visible;
            loss*=visible;
        }
        // The outer lattice lifts and settles continuously with the light.
        if(d2>.88 && energy>.001) {
            double rise=energy*smooth((d2-.88)/.28)*.014;
            x+=radius*u*rise;
            y+=radius*v*rise*.5;
        }
        light*=1-.74*loss;
        energy*=1-.46*loss;
        if(fx.kind==8 && fx.light==0) {
            // Move the original glyphs away from the impact, preserving
            // their color and density until they fragment into fine dust.
            double dx=x-fx.x,dy=2*y-fx.y;
            double len=fmax(.45,hypot(dx,dy));
            // A rupture starts throughout the cracked globe. External
            // impacts still travel across it from their point of origin.
            bool rupture=fx.rate>0;
            double delay=rupture ? .008*(1+s.seed)+.024*fmax(0,len/radius-1)
                                : .045*s.seed+.085*(len-hypot(fx.x,fx.y))/radius;
            double t=fmax(0,fx.phase-delay);
            double key=fx.seed+x*13.73+y*74.31;
            double jitter=grain(key);
            double flight=rupture ? 2.35*t/(1+1.75*t) : t;
            double kick=radius*flight*(2-flight)*(.5+2.6*jitter);
            double lateral=(grain(key+1)-.5)*kick*1.25;
            x+=(kick*dx-lateral*dy)/len;
            y+=.5*(kick*dy+lateral*dx)/len;
            light=(light+.46*smooth(t/(rupture?.018:.06)))*(1-smooth(t/(.48+.35*jitter)));
            // Soften passing dust immediately behind the tumbling title.
            double tx=(ct*x-2*st*y)/17,ty=(st*x+2*ct*y+titleOffset+1.6)/5.5;
            light*=1-.87*smooth((1.5-tx*tx-ty*ty)/.93)*smooth(t/.065)
                       *smooth((.51-fx.phase)/.24);
        } else if(fx.kind==11) {
            // Only the disk and its lensed image radiate during FRQ events.
            double age=fx.phase, rise=smooth((age-.25)/.46);
            double distance=hypot(u,v);
            if(fx.light==3) {
                double du=u-fx.x,dv=v-fx.y;
                double gap=hypot(du,dv);
                double lens=fx.arrival*fx.arrival/(.16+gap*gap);
                x+=radius*du*lens;
                y+=.5*radius*dv*lens;
                light*=smooth((gap-fx.arrival*.69)/.14);
                double ripple=sin(22*age-5*distance)*smooth((age-1.03)/.31);
                x*=1+.057*ripple;
                y*=1-.057*ripple;
            } else {
                double pulse=fx.light==1 ? rise : smooth((age-.72)/.47);
                double a=fx.seed+fx.rate*age*6.3;
                double knot=smooth((cos(atan2(v,u)-a)+.12)/1.12);
                double band=exp(-pow((distance-1.3-.64*sin(age*5))/.64,2));
                light*=1+pulse*(1.24*band+.97*knot);
                if(s.rate>2) y+=radius*.027*pulse*sin(3*u-age*9);
            }
            light*=intro;
        } else if(fx.kind==10) {
            // Local patches coalesce at independent times. Neighboring glyphs
            // share a drift vector, then settle exactly onto the live surface.
            double key=fx.seed+13.2*x+72.67*y;
            // Warp the patch boundaries so no fixed square grid is visible.
            double patch=fx.seed+floor(4*u+.63*sin(7*v+fx.x))*17.7
                           +floor(4*v+.56*sin(8*u+fx.y))*53.1;
            double front=.5+.5*sin(2.6*u*fx.x+2.6*v*fx.y+fx.seed);
            double delay=.25*grain(patch)+.12*grain(key)+.14*front+.11*(k==1);
            double p=smooth((fx.phase-delay)/(1-delay)), q=1-p;
            double reach=radius*q*(.72+.48*grain(patch+5));
            x+=reach*(1.55*(grain(patch+2)-.5)+.78*(grain(key+5)-.5));
            y+=reach*(.87*(grain(patch+8)-.5)+.51*(grain(key+4)-.5));
            light*=smooth(p/.48)*(.32+.68*p);
            light+=.17*sin(M_PI*p);
            double gap=fmax(fabs(ct*x-2*st*y)-11,fabs(st*x+2*ct*y+titleOffset)-1.4);
            light*=1-(1-smooth(gap/2))*(1-smooth(p));
        } else if(intro<1){
            double p=smooth(intro/(.8+.2*s.arrival));
            // Flatten toward the plane of the ring as the world contracts.
            double plane=k==2 ? .07 : -.28;
            double stretch=1+.42*(1-p);
            double height=2*y-plane*x;
            x*=p*stretch;
            y=.5*(plane*x+height*p/stretch);
            light*=smooth(p/.48)*(.84+.16*p);
        }
        CGPoint pos=CGPointMake(cx+w*(ct*x-2*st*y-.25),cy-w*(st*x+2*ct*y)+baseline);
        if(!CGRectContainsPoint(clip,pos) || (light<.025 && energy<.055)) continue;
        light=fmax(0,light);
        if(energy>.005) {
            // Emit each occupied cell once. Keep local shading and the same
            // Menlo density ramp so the illuminated bands retain surface detail.
            double base=fmin(10,light*10);
            int j=MIN(9,(int)base);
            const int *tones=orbitTones[k];
            CGFloat *p=palette[tones[j]],*q=palette[tones[j+1]];
            const double *hue=k==2 ? periwinkle : rose;
            double peak=.73*smooth((energy-.7)/.3)+.27*smooth(overlap/.7);
            CGFloat rgb[3];
            double mix=sqrt(energy*sqrt(energy));
            for(int c=0;c<3;c++) {
                double original=p[c]+(base-j)*(q[c]-p[c]);
                double tint=hue[c]+peak*((c==1?.90:1)-hue[c]);
                rgb[c]=original+(tint-original)*mix;
            }
            CGContextSetRGBFillColor(ctx,rgb[0],rgb[1],rgb[2],1);
            int density=MIN(10,MAX(1,(int)round(base+(10-base)*energy*.88)));
            CTFontDrawGlyphs(font,&glyphs[density],&pos,1,ctx);
            continue;
        }
        int level=MIN(Steps-1,(int)round(light*(Steps-1)));
        int bin=k*Steps+level;
        points[bin][count[bin]++]=pos;
        if(count[bin]==Batch) {
            paintBatch(ctx,bin,points[bin],Batch,glyphs,font);
            count[bin]=0;
        }
    }
    for(int bin=0;bin<Bins;bin++){
        int nGlyphs=count[bin];
        if(!nGlyphs) continue;
        paintBatch(ctx,bin,points[bin],nGlyphs,glyphs,font);
    }

    CGContextSetAlpha(ctx,1);
    // Only the loose spray scales with taps. Keep the surface band,
    // flight distance and number of long-lived embers independent.
    int sprayCount=(written ? 160 : 240)+10*MAX(0,(int)fx.light-1);
    for(int j=0;j<countPoles;j++)
        scatterAir(ctx,poles[j],roots[j],rootCount[j],written,cx,cy,radius,tilt,seconds,titleOffset,sprayCount,w,baseline,font,glyphs);
    const double *ink=written ? periwinkle : rose;
    for(size_t i=n;i<end;i++) {
        Sample e;
        memcpy(&e,data+i*sizeof(Sample),sizeof(Sample));
        if(written) {
            double x=(o.x+w*(e.x+.5)-cx)/(radius*w);
            double y=(cy-o.y+w*(2*e.y+1))/(radius*w);
            double d=hypot(x,y);
            if(d<3.2) {
                e.light*=frqParticleVisibility(x*ct+y*st,y*ct-x*st,radius,seconds,e.rate);
            }
        }
        double glint=.2+.72*e.phase;
        CGContextSetRGBFillColor(ctx,ink[0]+(1-ink[0])*glint,ink[1]+(.9-ink[1])*glint,
                                 ink[2]+(1-ink[2])*glint,e.light);
        CGPoint pos=CGPointMake(o.x+w*(e.x+.25),o.y-w*(2*e.y+1)+baseline);
        CTFontDrawGlyphs(font,&glyphs[e.phase>.45 ? 5 : 2],&pos,1,ctx);
    }
}
