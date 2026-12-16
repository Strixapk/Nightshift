"""Ask only the terminal hosting this session to enter full screen."""
import os
import subprocess
import sys


# Terminal.app supports zoom, but may ignore xterm's full-screen request.
# Use native full screen only with existing access and a matching window.
# Never toggle a global shortcut, even if the user changes focus on launch.
_NATIVE = """
ObjC.import('AppKit')
ObjC.import('ApplicationServices')
function attribute(element, name) {
    const value = Ref()
    if ($.AXUIElementCopyAttributeValue(element, $(name), value) !== 0)
        throw Error('No matching terminal')
    return value[0]
}
function run(argv) {
    if (!$.AXIsProcessTrusted()) return
    const app = $.NSWorkspace.sharedWorkspace.frontmostApplication
    if (ObjC.unwrap(app.bundleIdentifier) !== 'com.apple.Terminal') return
    const terminal = $.AXUIElementCreateApplication(app.processIdentifier)
    const win = attribute(terminal, 'AXFocusedWindow')
    if (ObjC.unwrap(attribute(win, 'AXTitle')).indexOf(argv[0]) < 0) return
    if ($.AXUIElementSetAttributeValue(win, $('AXFullScreen'), $.kCFBooleanTrue) === 0)
        return 'full'
}
"""


def request():
    env = os.environ
    if env.get('NIGHTSHIFT_WINDOWED')=='1' or any(env.get(k) for k in
            ('SSH_TTY','SSH_CONNECTION','TMUX','STY')):
        return
    if sys.platform=='darwin' and env.get('TERM_PROGRAM')=='Apple_Terminal':
        tag = f'Nightshift-{os.getpid()}'
        sys.stdout.write(f'\033[22;0t\033]0;{tag}\007')
        sys.stdout.flush()
        try:
            result = subprocess.run(['/usr/bin/osascript','-l','JavaScript','-e',_NATIVE,tag],
                                    stdin=subprocess.DEVNULL,capture_output=True,timeout=1)
            if result.stdout.strip()==b'full':
                return
        except (OSError,subprocess.TimeoutExpired):
            pass
        finally:
            sys.stdout.write('\033[23;0t')
    # Positive requests, not toggles. Unsupported controls are ignored.
    sys.stdout.write('\033[9;1t\033[10;1t')
