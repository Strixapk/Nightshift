"""Keyboard-driven account setup for the Windows FRQ library and editor."""
from grader import GradingError
from screen import PANEL, WHITE, MUTED, MINT, PEACH, LILAC, fit, wrap
from space import ICE
from win_grader import AccountJob, ROOT, BINARY, DEVICE_URL


class Account:
    def __init__(self, practice, origin, submit=False):
        self.practice, self.origin = practice, origin
        self.submit = submit
        self.error = ''
        practice.app.page = 'frq'
        practice.switch('account')
        if (ROOT/BINARY).is_file():
            self.start('check')
        else:
            self.state = 'intro'

    def start(self, action):
        self.practice.stop()
        self.state = action
        try:
            self.practice.job = AccountJob(action)
        except OSError:
            self.fail('Could not open Codex. Check that Windows can run it and try again.')

    def fail(self, message):
        self.practice.stop()
        self.error, self.state = message, 'error'

    def poll(self):
        job = self.practice.job
        try:
            result = job.poll()
        except (OSError, GradingError) as err:
            self.fail(str(err) if isinstance(err, GradingError) else 'Could not start sign-in. Please retry.')
            return True
        if not result:
            return False
        self.practice.job = None
        self.state = result
        if result == 'connected' and self.submit and not job.verifying:
            self.back()
            self.practice.send()
        elif result == 'intro' and job.verifying:
            self.fail('Sign-in finished but could not be verified. Please reconnect.')
        self.submit = False
        return True

    def back(self):
        p = self.practice
        p.stop()
        p.account = None
        if self.origin == 'home':
            p.app.page = 'home'
            p.switch('list')
        else:
            p.switch(self.origin)

    def handle(self, k):
        state = self.state
        job = self.practice.job
        action = job.action if job else state
        if k == 'esc':
            if state == 'confirm':
                self.state = 'connected'
            else:
                self.back()
        elif action == 'browser' and k == 'd':
            self.start('device')
        elif action == 'device' and k == 'b':
            self.start('browser')
        elif job:
            return
        elif state == 'connected':
            if k == 's':
                self.state = 'confirm'
            elif k == 'enter':
                self.back()
            elif k == 'submit' and self.origin == 'write':
                self.back()
                self.practice.send()
        elif state == 'confirm':
            if k == 'y':
                self.start('logout')
        elif k == 'enter':
            self.submit = False
            self.start('browser' if (ROOT/BINARY).is_file() else 'install')
        elif k == 'd' and (ROOT/BINARY).is_file():
            self.start('device')

    def draw(self, s, tick):
        a = self.practice.app
        job = self.practice.job
        state = job.action if job else self.state
        returning = self.origin == 'write'
        installed = (ROOT/BINARY).is_file()
        accent = ICE
        keys = []
        if state in ('intro','signed_out'):
            title = 'Connect ChatGPT' if state=='intro' else 'Signed out of Nightshift'
            lines = ['Grading uses your ChatGPT account’s Codex allowance.',
                     'Use your browser to sign in. Never type a password here.',
                     'Ctrl+G sends the question, rubric and answer to Codex.']
            if not installed:
                lines[1] = 'Download Codex (170 MB) and sign in through your browser.'
            keys = [('Enter','Sign in' if installed else 'Set up')]
            if installed:
                keys.append(('D','Device code'))
        elif state == 'install':
            title = 'Setting up Codex'
            lines = [job.status, 'Keep Nightshift open. Your browser opens after setup.']
        elif state == 'browser':
            title = 'Finish in your browser'
            lines = ['Sign in to ChatGPT and approve Codex access.',
                     'Return here when done. Nightshift checks automatically.',
                     'No browser? Press D to use a code on another device.']
            keys = [('D','Device code')]
        elif state == 'device':
            title = 'Sign in with a device code'
            lines = [DEVICE_URL.removeprefix('https://'), job.code or 'Requesting a code…',
                     'Enter the code only at this address. Never share it.']
            keys = [('B','Use browser')]
        elif state == 'connected':
            title, accent = 'ChatGPT connected', MINT
            lines = ['Ready to grade using your Codex allowance.',
                     'This PC remembers you. Press S to sign out or switch accounts.']
            keys = [('Enter','Back'),('S','Sign out')]
            if returning:
                lines[0] = 'Draft ready. Ctrl+G sends the question, rubric and answer.'
                keys = [('Ctrl+G','Grade'),('Enter','Edit'),('S','Sign out')]
        elif state == 'confirm':
            title, accent = 'Sign out of Nightshift?', PEACH
            lines = ['Your drafts and saved grades stay on this PC.',
                     'To switch accounts, sign in again with the other account in your browser.']
            keys = [('Y','Sign out')]
        elif state == 'error':
            title, accent = 'Connection interrupted', PEACH
            lines = [self.error, 'No answer was sent during setup.']
            keys = [('Enter','Try again')]
            if installed:
                keys.append(('D','Device code'))
        else:
            title = 'Signing out' if state=='logout' else 'Checking your connection'
            lines = ['One moment…']
        if state!='connected':
            keys.append(('Esc','Cancel' if job or state=='confirm' else 'Back'))
        top = a.header(s,'FRQ GRADER', 'ChatGPT  /  '+('Signed in' if state=='connected' else 'Account'),accent)
        end = s.hints(keys)
        x, w = a.x, a.w
        rows = [list(wrap(line,w-4)) for line in lines]
        height = sum(map(len,rows))
        room = end-top
        gap = int(room >= height+len(lines)+3)
        y = top + max(0,(room-height-gap*(len(lines)-1)-2)//2)
        s.center(y,fit(title,w),accent)
        y += 2
        start = y
        for i,block in enumerate(rows):
            for text in block:
                if y >= end:
                    break
                color = MINT if state=='device' and i==1 else (WHITE if i==0 else MUTED)
                s.put(x,y,' '*w,WHITE,PANEL)
                s.center(y,text,color,PANEL)
                y += 1
            if gap and i+1<len(lines):
                s.put(x,y,' '*w,WHITE,PANEL)
                y += 1
        s.outline(x,w,[(start,y-start,accent)])
        if job and start-3>=top:
            s.center(start-3,('·  ·  ●  ·  ·','·  ●  ·  ●  ·','●  ·  ·  ·  ●','·  ●  ·  ●  ·')[(tick//5)%4],LILAC)
