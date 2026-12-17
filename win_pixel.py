"""Windows view over the same study, motion and grading state as macOS."""
import ctypes as ct
from hashlib import sha256
from pathlib import Path
import re
import tempfile
from urllib.request import urlopen
import struct
import time
from mac_pixel import Player

KEYS = {27:'esc',33:'pgup',34:'pgdn',35:'end',36:'home',37:'left',38:'up',
        39:'right',40:'down',46:'delete',112:'help',116:'replay'}
MARK = struct.Struct('=dddiii4x')


def draw(lib, player, size, now, reduced):
    width,height=size
    cols,rows=max(1,width//9),max(1,height//18)
    _,commands,scene,*extra=player.frame(cols,rows,now,reduced)[0]
    fields=(ct.c_double*20)(*(float(v) if isinstance(v,(float,int)) else 0 for v in scene),
                             extra[0] if extra else 0)
    data=scene[12]
    marks=b''.join(MARK.pack(x,y,alpha,ord(ch[0]) if ch else 32,fg,bg)
                   for x,y,ch,fg,bg,alpha,*_ in commands)
    lights=b''.join(struct.pack('=5d',*light) for light in scene[7])
    if not lib.ns_draw(fields,data,len(data),marks,len(commands),lights,len(scene[7]),cols,rows):
        raise OSError('Could not allocate the Nightshift window')


def run(path, smoke=False):
    lib=ct.CDLL(str(path))
    lib.ns_draw.argtypes=[ct.POINTER(ct.c_double),ct.c_char_p,ct.c_size_t,ct.c_char_p,
                          ct.c_int,ct.c_char_p,ct.c_int,ct.c_int,ct.c_int]
    lib.ns_paste.argtypes=[ct.c_wchar_p,ct.c_int]
    if not lib.ns_open(int(smoke)):
        lib.ns_close()
        raise OSError('Window creation failed')
    p=Player()
    args=(ct.c_int*2)()
    animation=ct.c_int(1)
    ct.windll.user32.SystemParametersInfoW(0x1042,0,ct.byref(animation),0)
    reduced=not animation.value
    size=(0,0)
    try:
        while True:
            kind=lib.ns_event(args)
            now=time.perf_counter()
            if kind<0:
                return
            if kind==4:
                time.sleep(.08)
                continue
            if not kind:
                size=tuple(args)
                if min(size)<1:
                    time.sleep(.03)
                    continue
                if smoke:
                    for t,key in [(0,None),(3.1,None),(3.2,'f'),(3.7,None),
                                  (4,'right'),(5,None),(5.1,'f'),(5.6,None),(6,'g')]:
                        if key:
                            p.input('key',key,False,t)
                        draw(lib,p,size,t,False)
                    if p.app.practice.mode!='account':
                        raise RuntimeError('Pixel grader setup failed')
                    return
                draw(lib,p,size,now,reduced)
                time.sleep(max(0,(.06 if reduced else 1/60)-(time.perf_counter()-now)))
                continue
            code,repeat=args
            if kind==3:
                x=(code-size[0]%9*.5)/9
                y=(repeat-size[1]%18*.5)/18
                for i,(a,b,w,h,*_) in enumerate(p.targets):
                    if a<=x<a+w and b<=y<b+h:
                        if not p.click(i,now):
                            return
                        break
                continue
            if kind==2 and code==22:
                clipboard=ct.create_unicode_buffer(65536)
                if lib.ns_paste(clipboard,len(clipboard)):
                    p.input('paste',clipboard.value,False,now)
                continue
            key=KEYS.get(code) if kind==1 else chr(code)
            if key=='replay':
                if not repeat:
                    p.replay(now)
            elif key and not p.input('key',key,bool(repeat),now):
                return
    finally:
        p.close()
        lib.ns_close()

def renderer_path(app, cache):
    """Load only the native build identified by the signed app package."""
    version,digest=(app/'renderer.txt').read_text(encoding='ascii').split()
    if not re.fullmatch('[1-9][0-9]{0,15}',version) or not re.fullmatch('[0-9a-f]{64}',digest):
        raise ValueError('Invalid renderer manifest')
    target=app.parent/'nightshift.dll'
    if target.is_file() and sha256(target.read_bytes()).hexdigest()==digest:
        return target
    cached=cache/(digest+'.dll')
    limit=2048*1024
    data=b''
    if cached.is_file() and cached.stat().st_size<=limit:
        data=cached.read_bytes()
    if sha256(data).hexdigest()!=digest:
        url=f'https://github.com/Strixapk/Nightshift/releases/download/v{version}/Nightshift-renderer.dll'
        with urlopen(url,timeout=5) as response:
            if not response.geturl().startswith('https://'):
                raise ValueError('Insecure renderer redirect')
            data=response.read(limit+1)
        if len(data)>limit or sha256(data).hexdigest()!=digest:
            raise ValueError('Renderer verification failed')
        try:
            cache.mkdir(exist_ok=True,parents=True)
            with tempfile.NamedTemporaryFile(dir=cache,delete=False) as tmp:
                tmp.write(data)
            Path(tmp.name).replace(cached)
        except OSError:
            pass
    # Use a private session copy, never load executable code from the cache.
    session=app/'nightshift.dll'
    with session.open('xb') as f:
        f.write(data)
    return session


def launch():
    from quiz import ROOT
    path=renderer_path(Path(__file__).resolve().parent, ROOT/'renderers')
    run(path)
