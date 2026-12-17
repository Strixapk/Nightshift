// SceneField matches Canvas.page in mac_pixel.py.
typedef NS_ENUM(int, SceneField) {
    SceneWritten, SceneCenterX, SceneCenterY, SceneRadius, SceneTime,
    SceneOpening, SceneCards, SceneLights, SceneReveal, SceneTitleRow,
    SceneRise, SceneTargets, SceneMesh, SceneOrbitTime, SceneTilt,
    SceneCanReplay, SceneIdle, SceneBlack, SceneZoom, SceneCount
};

// All coordinates arrive in cells. Light radii use the horizontal advance.
static CGFloat num(PyObject *t,int i) {
    return PyFloat_AsDouble(PyTuple_GET_ITEM(t,i));
}
static double smooth(double t) {
    t=fmin(1,fmax(0,t));
    return t*t*(3-2*t);
}
static void glow(CGContextRef ctx, CGFloat x,CGFloat y,CGFloat rx,CGFloat ry,int color,double power) {
    // Cache a soft, premultiplied falloff. Only the transform and intensity
    // change as a highlight or its parent page moves.
    static CGImageRef images[256];
    if (power<=0 || rx<=0 || ry<=0) return;
    if (!images[color]) {
        const int n=128;
        CGColorSpaceRef space=CGColorSpaceCreateDeviceRGB();
        CGContextRef bitmap=CGBitmapContextCreate(NULL,n,n,8,n*4,space,kCGImageAlphaPremultipliedFirst|kCGBitmapByteOrder32Little);
        CGColorSpaceRelease(space);
        if (!bitmap) return;
        unsigned char *p=CGBitmapContextGetData(bitmap);
        for(int j=0;j<n;j++) for(int i=0;i<n;i++) {
            double dx=(2.*i+1)/n-1,dy=(2.*j+1)/n-1;
            double d=dx*dx+dy*dy;
            double a=255*fmax(0,(exp(-5*d)-.00674));
            for(int k=0;k<3;k++) *p++=round(a*palette[color][2-k]);
            *p++=round(a);
        }
        images[color]=CGBitmapContextCreateImage(bitmap);
        CGContextRelease(bitmap);
    }
    CGContextSaveGState(ctx);
    CGContextSetAlpha(ctx,power);
    CGContextSetInterpolationQuality(ctx,kCGInterpolationNone);
    CGContextDrawImage(ctx,CGRectMake(x-rx,y-ry,2*rx,2*ry),images[color]);
    CGContextRestoreGState(ctx);
}

static void atmosphere(CGContextRef ctx, PyObject *scene, CGPoint o, CGFloat w, CGSize size, CALayer *page, CGFloat dx) {
    BOOL written=PyObject_IsTrue(PyTuple_GET_ITEM(scene,SceneWritten));
    double x=o.x+num(scene,SceneCenterX)*w,y=o.y-num(scene,SceneCenterY)*2*w,r=num(scene,SceneRadius)*w;
    double sec=num(scene,SceneTime),intro=num(scene,SceneOpening);
    // Precompose the slow light field into an opaque texture for each
    // library. The positions move with the page and orbital highlights.
    static CGImageRef skies[4];

    int index=2*written+(r>0);

    double width=r>0 ? 6.8*r : size.width*1.44;
    double height=r>0 ? 3.9*r : size.height*.96;
    if (!skies[index]) {
        int tint=written ? 37 : 99;
        CGColorSpaceRef space=CGColorSpaceCreateDeviceRGB();
        CGContextRef sky=CGBitmapContextCreate(NULL,320,200,8,0,space,
            kCGImageAlphaNoneSkipFirst|kCGBitmapByteOrder32Little);
        CGColorSpaceRelease(space);
        if(!sky) return;
        ink(sky,233,1);
        CGContextFillRect(sky,CGRectMake(0,0,320,200));
        glow(sky,160,100,160,100,tint,r>0?.24:.085);
        if(r>0){
            CGContextTranslateCTM(sky,160,100);
            CGContextScaleCTM(sky,320./6.8,200./3.9);
            if (written) {
                glow(sky,0,0,3.4,.5,87,.18);
                glow(sky,0,0,1.12,1.12,233,1);
            } else {
                glow(sky,-.36,.28,1.35,1.35,141,.24);
                glow(sky,.32,-.22,1.2,1.2,233,.84);
            }
        }

        skies[index]=CGBitmapContextCreateImage(sky);

        CGContextRelease(sky);
    }
    CGRect region=CGRectMake(x-width/2,y-height/2,width,height);
    // Let diffuse light follow the orbit at a slower depth than the glyphs.
    double intensity=smooth(intro/.91);
    if(r>0) {
        region.origin.x+=.046*r*sin(.58*sec);
        region.origin.y+=.032*r*cos(.72*sec);
        intensity*=.925+.075*cos(.93*sec);
    }
    if(page) {
        // Let the compositor scale the cached sky. Clip both live skies to
        // their own moving page, including when a window is resized mid-slide.
        page.frame=CGRectMake(dx,0,size.width,size.height);
        CALayer *sky=page.sublayers.firstObject;
        sky.contents=(__bridge id)skies[index];
        double zoom=num(scene,SceneZoom);
        region.origin.x+=(size.width*.5-region.origin.x)*(1-zoom);
        region.origin.y+=(size.height*.5-region.origin.y)*(1-zoom);
        region.size.width*=zoom;
        region.size.height*=zoom;
        sky.frame=CGRectOffset(region,-dx,0);
        sky.opacity=intensity;
    } else {
        // Bitmap renders have no window compositor.
        CGContextSaveGState(ctx);
        CGContextSetAlpha(ctx,intensity);
        CGContextDrawImage(ctx,region,skies[index]);
        CGContextRestoreGState(ctx);
    }
    double black=num(scene,SceneBlack);
    if(black>0) {
        CGContextSetRGBFillColor(ctx,0,0,0,black);
        CGContextFillRect(ctx,CGContextGetClipBoundingBox(ctx));
    }
    PyObject *lights=PyTuple_GET_ITEM(scene,SceneLights);
    for(Py_ssize_t i=0;i<PyList_GET_SIZE(lights);i++){
        PyObject *v=PyList_GET_ITEM(lights,i);
        double radius=num(v,2)*w;
        glow(ctx,o.x+(num(v,0)+.5)*w,o.y-(num(v,1)+.5)*2*w,radius,radius,num(v,3),num(v,4));
    }
    PyObject *cards=PyTuple_GET_ITEM(scene,SceneCards);
    for(Py_ssize_t i=0;i<PyList_GET_SIZE(cards);i++) {
        PyObject *v=PyList_GET_ITEM(cards,i);
        double row=num(v,1),height=num(v,3);
        int bg=num(v,4),accent=num(v,5);
        BOOL key=accent==-1;
        double alpha=smooth(num(scene,SceneReveal)-row);
        if(intro>=1) alpha=1;
        if(alpha<=0) continue;
        CGRect rect=CGRectMake(o.x+num(v,0)*w,o.y-(row+height)*2*w,num(v,2)*w,height*2*w);
        double radius=w*(key?.47:.83);
        CGPathRef path=CGPathCreateWithRoundedRect(rect,radius,radius,NULL);
        CGContextSaveGState(ctx);
        CGContextSetAlpha(ctx,alpha);
        ink(ctx,bg,1);
        CGContextAddPath(ctx,path); CGContextFillPath(ctx);
        int edge=key ? (bg==60 ? 183 : bg==23 ? 123 : 146) : (accent ?: 146);
        CGFloat *p=palette[edge];
        CGContextSetRGBStrokeColor(ctx,p[0],p[1],p[2],key?.25:accent?.46:.34);
        CGContextSetLineWidth(ctx,.8);
        CGContextAddPath(ctx,path); CGContextStrokePath(ctx);
        if(accent>0){
            CGContextAddPath(ctx,path); CGContextClip(ctx);
            glow(ctx,rect.origin.x,CGRectGetMidY(rect),MIN(rect.size.width*.4,w*21),rect.size.height*1.7,accent,.055);
            glow(ctx,rect.origin.x+rect.size.width*(.5+.47*sin(sec*.84)),
                 CGRectGetMaxY(rect),9*w,w*.32,accent,.23);
        }
        CGContextRestoreGState(ctx);
        CGPathRelease(path);
    }
}
