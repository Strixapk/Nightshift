// Use the same renderer, AppKit font setup and Python bridge as the app.
// A bitmap captures drawing costs. The window compositor is outside this test.
#define main nightshift_main
#import "main.m"
#undef main

static int compare(const void *a,const void *b) {
    double x=*(const double *)a, y=*(const double *)b;
    return (x>y)-(x<y);
}

static void check(PyObject *result) {
    if(!result) { PyErr_Print(); exit(1); }
    Py_DECREF(result);
}

typedef struct {
    const char *label;
    const char *key;
    int frames;
    const char *expectedPage;
} Phase;

static void measure(int width,int height) {
    static const Phase path[]={
        {"Launch",NULL,180,"home"}, {"Inspect",NULL,60,"home"},
        {"MCQ spray","f",90,"home"}, {"To FRQ","right",60,"home"},
        {"FRQ spray","f",90,"home"}, {"To MCQ","left",60,"home"},
        {"Library","down",60,"home"},
        {"To FRQ","tab",34,"home"}, {"FRQ library",NULL,161,"home"},
        {"To MCQ","tab",34,"home"}, {"Question","enter",60,"quiz"},
        {"Feedback","c",60,"quiz"}, {"Return","esc",60,"home"},
        {"To FRQ","tab",34,"home"}, {"List","enter",60,"frq"},
        {"Editor","enter",60,"frq"}
    };
    CGSize size=CGSizeMake(width,height);
    TerminalView *view=[[TerminalView alloc] initWithFrame:(CGRect){CGPointZero,size}];
    CALayer *root=[CALayer layer];
    [view installSky:root];
    CGColorSpaceRef colors=CGColorSpaceCreateDeviceRGB();
    CGContextRef ctx=CGBitmapContextCreate(NULL,width*2,height*2,8,0,colors,
        kCGImageAlphaPremultipliedFirst|kCGBitmapByteOrder32Little);
    CGColorSpaceRelease(colors);
    if(!ctx) exit(1);
    CGContextScaleCTM(ctx,2,2);
    check(PyObject_CallMethod(player,"warm","ii",(width-12)/8,(height-8)/16));
    int frame=0;
    for(size_t j=0;j<sizeof(path)/sizeof(path[0]);j++){
        Phase phase=path[j];
        if(phase.key)
            check(PyObject_CallMethod(player,"input","ssid","key",phase.key,0,frame/60.));
        double total=0;
        double *samples=calloc(phase.frames,sizeof(double));
        if(!samples) exit(1);
        int over=0;
        for(int i=0;i<phase.frames;i++,frame++) {
            @autoreleasepool {
                double start=CACurrentMediaTime();
                if(phase.key && phase.key[0]=='f' && i && i%6==0)
                    check(PyObject_CallMethod(player,"input","ssid","key","f",0,frame/60.));
                [view render:ctx size:size time:frame/60.];
                samples[i]=(CACurrentMediaTime()-start)*1000;
                total+=samples[i];
                if(samples[i]>1000./60) over++;
            }
        }
        if(PyRun_SimpleString("assert not benchmark.app.practice.job")!=0) exit(1);
        PyObject *app=PyObject_GetAttrString(player,"app");
        PyObject *page=PyObject_GetAttrString(app,"page");
        if(PyUnicode_CompareWithASCIIString(page,phase.expectedPage)!=0) {
            fprintf(stderr,"Unexpected study page during %s\n",phase.label);
            exit(1);
        }
        Py_DECREF(page);
        Py_DECREF(app);
        qsort(samples,phase.frames,sizeof(double),compare);
        printf("%4dx%-4d %-12s %3d  %6.2f %6.2f %6.2f %3d\n",width,height,phase.label,
            phase.frames,total/phase.frames,samples[(int)ceil(phase.frames*.95)-1],
            samples[phase.frames-1],over);
        free(samples);
    }
    if(PyRun_SimpleString("assert benchmark.app.writing")!=0) exit(1);
    CGContextRelease(ctx);
}

int main(int argc,const char **argv) {
    @autoreleasepool {
        if(argc!=2) return 1;
        setPalette();
        if(!startPlayer([NSString stringWithUTF8String:argv[1]])) return 1;
        if(PyRun_SimpleString("import nightshift,frq,random;random.seed(523)\n"
            "nightshift.save=frq.save=lambda *args:None\n"
            "def reject_grade(*args): raise AssertionError('No network grading in benchmark')\n"
            "frq.Grader=reject_grade")!=0) return 1;
        printf("2x bitmap   phase          n    mean    p95    max over 16.67 ms\n");
        const int sizes[][2]={{1132,768},{1492,968},{812,488},{412,288}};
        for(size_t i=0;i<sizeof(sizes)/sizeof(sizes[0]);i++) {
            @autoreleasepool {
                if(i) player=PyObject_CallMethod(PyImport_AddModule("mac_pixel"),"Player",NULL);
                if(!player) { PyErr_Print(); return 1; }
                if(PyObject_SetAttrString(PyImport_AddModule("__main__"),"benchmark",player)<0)
                    return 1;
                measure(sizes[i][0],sizes[i][1]);
                stopPlayer();
            }
        }
        return 0;
    }
}
