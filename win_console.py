"""Windows 10/11 console support, including classic conhost and Windows Terminal."""
import os
import subprocess
import sys
import time

KEYS = {'H':'\x1b[A','P':'\x1b[B','K':'\x1b[D','M':'\x1b[C',
        'G':'\x1b[H','O':'\x1b[F','I':'\x1b[5~','Q':'\x1b[6~','S':'\x1b[3~'}


def start():
    import ctypes
    import msvcrt
    kernel = ctypes.WinDLL('kernel32',use_last_error=True)
    out = ctypes.c_void_p(msvcrt.get_osfhandle(sys.stdout.fileno()))
    old = ctypes.c_uint()
    if not kernel.GetConsoleMode(out,ctypes.byref(old)) or not kernel.SetConsoleMode(out,old.value|5):
        raise OSError('Run Nightshift in Windows Terminal on Windows 10 or 11.')
    kernel.SetConsoleTitleW('Nightshift')
    if not os.environ.get('WT_SESSION') and os.environ.get('NIGHTSHIFT_WINDOWED')!='1':
        kernel.GetConsoleWindow.restype = ctypes.c_void_p
        window = kernel.GetConsoleWindow()
        if window:
            ctypes.windll.user32.ShowWindow(ctypes.c_void_p(window),3)
    return lambda: kernel.SetConsoleMode(out,old.value)


def ready(delay):
    import msvcrt
    end = time.monotonic()+delay
    while not msvcrt.kbhit():
        remaining = end-time.monotonic()
        if remaining<=0:
            return False
        time.sleep(min(.006,remaining))
    return True


def read():
    import msvcrt
    chars = []
    while msvcrt.kbhit() and len(chars)<1024:
        ch = msvcrt.getwch()
        if ch in ('\0','\xe0'):
            ch = KEYS.get(msvcrt.getwch(),'')
        if ch=='\x03':
            raise KeyboardInterrupt
        if ch and 0xD800<=ord(ch[0])<=0xDBFF and msvcrt.kbhit():
            ch += msvcrt.getwch()
        chars.append(ch)
    # Merge UTF-16 surrogate pairs from the Windows console.
    return ''.join(chars).encode('utf-16-le','surrogatepass').decode('utf-16-le','replace').encode('utf8')


def copy_prompt(text):
    clip = os.path.join(os.environ['SystemRoot'],'System32','clip.exe')
    subprocess.run([clip],input=text.encode('utf-16-le'),check=True,
                   creationflags=subprocess.CREATE_NO_WINDOW)
