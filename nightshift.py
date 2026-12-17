"""Nightshift • terminal quizzes and optional online FRQ grading."""
import codecs
from copy import copy
from dataclasses import asdict
import os
import subprocess
import sys
import time
if os.name=='nt':
    import win_console
else:
    import select
    import termios
    import tty

from frq import Practice, WINDOWS
from motion import Pulse, Transition
from space import ICE, TEAL, scene, stars
from quiz import (ROOT, LIBRARY, FRQS, LETTERS, Round, clean, import_deck, load,
                  read_deck, save)
from screen import (FPS, BG, PANEL, SELECT, WHITE, MUTED, PURPLE, LILAC, BLUE,
                    MINT, PEACH, PINK, Screen, fit, width, wrap)


class App:
    canvas = Screen

    def __init__(self):
        self.data = load()
        self.index = self.choice = self.scroll = self.limit = 0
        self.follow_choice = False
        self.small = False
        self.paused = False
        self.frame = 0
        self.prompt_text = None
        self.note = self.warning = self.path = ''
        self.page = 'home'
        self.written = False
        self.picks = {False: 0, True: 0}
        self.practice = Practice(self)
        self.reload()

    @property
    def prompt_file(self):
        return ROOT / ('FRQ Prompt.txt' if self.written else 'Prompt.txt')

    @property
    def writing(self):
        return self.page=='frq' and self.practice.mode=='write'

    def reload(self, selected=None):
        self.decks = []
        self.note = ''
        folder = FRQS if self.written else LIBRARY
        folder.mkdir(exist_ok=True)
        for file in sorted(folder.iterdir()):
            if file.suffix.lower() == '.txt' and not file.name.startswith('.'):
                try:
                    deck, _ = read_deck(file)
                    if deck.written!=self.written:
                        raise ValueError('Use I to import this file into the right library.')
                    self.decks.append((deck, ''))
                except (ValueError, OSError) as exc:
                    self.decks.append((None, clean(f'{file.name} • {exc}')))
                if selected == file:
                    self.index = len(self.decks)-1
        self.index = max(0, min(self.index, len(self.decks)-1))

    def checkpoint(self):
        self.data[self.deck.key] = asdict(self.round)
        try:
            save(self.data)
            self.warning = ''
        except OSError:
            self.warning = 'Cannot save to disk. Progress is in memory only.'

    def begin(self, r):
        self.round = r
        self.page = 'done' if r.finished else 'quiz'
        self.choice = self.scroll = self.limit = 0
        self.follow_choice = False
        self.focus_feedback = r.feedback
        self.checkpoint()

    def add(self, path):
        try:
            file, deck = import_deck(path)
            self.picks[self.written] = self.index
            self.written = deck.written
            self.page = 'home'
            self.reload(file)
            self.note = f'Ready • {deck.title}'
        except (ValueError, RuntimeError, OSError) as err:
            self.note = clean(str(err))

    def draw(self, cols, rows, tick=0):
        s = self.canvas(cols, rows)
        if not self.paused:
            self.frame = tick
        self.small = cols < 40 or rows < 14
        if self.small:
            s.center(rows//2, 'Resize to 40 × 14 or larger', LILAC)
            s.center(rows//2+1, 'Q  quit', MUTED)
            stars(s,self.frame)
            return s
        self.w = min(cols-4, 88)
        self.x = (cols-self.w)//2
        if self.page == 'home':
            self.home(s, tick)
        elif self.page == 'quiz':
            self.question(s)
        elif self.page == 'done':
            self.summary(s)
        elif self.page == 'frq':
            self.practice.draw(s,tick)
        else:
            self.dialog(s)
        if self.warning:
            s.center(0, fit(self.warning, cols-2), PINK)
        stars(s,self.frame)
        return s

    def home(self, s, tick):
        x, w = self.x, self.w
        actions = [('↑↓','Pick'), ('Enter','Open' if self.written else 'Study')]
        if not self.written:
            actions.append(('S','Shuffle'))
        elif WINDOWS:
            actions.append(('G','Grader'))
        actions.extend([('I','Import'), ('P','Prompt'), ('Q','Quit')])
        end = s.hints(actions)
        count = len(self.decks)
        capacity = max(1,(end-7)//2)
        shown = min(count,capacity)
        first = max(0, min(self.index - shown//2, count - shown))
        # Line up the tabs across the two scenes, even with a shorter list.
        list_height = 2*min(capacity,max(3,shown))+2
        space = end-list_height
        h = min(40,space-int(space>=14)-int(space>=15))
        top = max(0,(space-h)//2)
        scene(s, top, h, self.frame, self.written)
        y = top+h+int(space>=15)
        accent, highlight = (ICE,TEAL) if self.written else (LILAC,SELECT)
        s.put(x+1, y, 'FRQ LIBRARY' if self.written else 'QUIZ LIBRARY', accent)
        label = f'{self.index+1:02} / {count:02}' if count else 'EMPTY'
        tabs = (' MULTIPLE CHOICE ', ' FREE RESPONSE ') if w>=64 else (' MCQ ', ' FRQ ')
        pos = x+max(14,(w-sum(map(len,tabs)))//2)
        for i,name in enumerate(tabs):
            active = i==self.written
            s.put(pos,y,name,WHITE if active else MUTED,highlight if active else PANEL)
            pos += len(name)
        s.put(pos+1,y,' F ',MINT,237)
        if pos+11 <= x+w-width(label)-1:
            s.put(pos+5,y,'Switch',accent)
        s.put(x+w-width(label)-1, y, label, MUTED)
        y += 2
        panels = []
        if not count:
            s.center(y, 'Press I to add a quiz.', PEACH)
        for i in range(first, first+shown):
            deck, error = self.decks[i]
            active = i == self.index
            bg = highlight if active else PANEL
            panels.append((y,1,accent if active else None))
            s.put(x,y,' '*w,WHITE,bg)
            if active:
                s.focus = y
            s.put(x,y,' ▸ ' if active else '   ', MINT,bg)
            if deck:
                r = None if self.written else Round.restore(deck, self.data.get(deck.key))
                status, color = 'NEW', BLUE
                if r:
                    if r.finished:
                        status = f'{sum(r.results(deck))}/{len(r.order)} DONE'
                        color = MINT
                    else:
                        status = f'{r.position+1}/{len(r.order)} RESUME'
                        color = PEACH
                if self.written:
                    status,color = self.practice.status(deck)
                unit = 'FRQs' if self.written else 'Qs'
                size = f'{len(deck.questions)} {unit}' if w >= 52 else ''
                title = fit(deck.title, w - (23+width(size) if size else 7+width(status)))
                s.put(x+4,y,title,WHITE if active else 189,bg)
                s.put(x+w-17-width(size),y,size,189 if active else MUTED,bg)
                s.put(x+w-width(status)-2,y,status,color,bg)
            else:
                s.put(x+4,y,fit(error,w-6),PINK,bg)
            y += 2
        s.outline(x,w,panels)
        if self.note and y <= end:
            s.center(y,fit(self.note, w), MINT)
        elif y <= end:
            s.center(end,'Space  ·  Play sky' if self.paused else 'Space  ·  Pause sky',MUTED)

    def header(self, s, title, subtitle, color=LILAC):
        x, w = self.x, self.w
        if self.written and color==LILAC:
            color = ICE
        y = max(1, (s.h-23)//2) if s.h >= 21 and self.page == 'quiz' else int(s.h>=21)
        s.badge = (x+w-8,y) if s.h>=19 else None
        if s.badge:
            for i,row in enumerate(('  ▀▄    ','≡▐███●█▶','  ▄▀    ')):
                s.put(x+w-8,y+i,row,color)
            s.put(x+w-3,y+1,'●',BG,color)
        s.put(x,y,fit(title,w-9 if s.h>=19 else w),WHITE)
        s.put(x,y+1,fit(subtitle,w-9 if s.h >= 19 else w),color)
        return y + (3 if s.h >= 19 else 2)

    def body(self, s, top, end, lines, focus=None):
        n = end-top
        self.limit = max(0,len(lines)-n)
        self.scroll = min(self.limit,max(0,self.scroll))
        if focus is not None and self.scroll<=focus<self.scroll+n:
            s.focus = top+focus-self.scroll
        for i, parts in enumerate(lines[self.scroll:self.scroll+n]):
            for offset, text, ink, bg in parts:
                s.put(self.x+offset,top+i,text,ink,bg)
        if self.limit:
            s.put(self.x+self.w+1, top, '↑' if self.scroll else ' ', PEACH)
            s.put(self.x+self.w+1, end-1, '↓' if self.scroll < self.limit else ' ', PEACH)
            choosing = self.page=='quiz' and not self.round.feedback
            s.center(end,'PgUp / PgDn  Scroll' if choosing else '↑ ↓  Scroll', PEACH)

    def question(self, s):
        r, w, x = self.round, self.w, self.x
        q = self.deck.questions[r.current]
        answers = r.results(self.deck)
        good = sum(answers)
        n = len(r.order)
        pos = r.position + 1
        graded = r.feedback
        marked = r.current in r.flags
        ink = (MINT if answers[-1] else PINK) if graded else LILAC
        label = f'{r.mode.upper()}   {pos:02} / {n:02}    ✓ {good}   × {len(answers)-good}'
        if w<46:
            label = f'{r.mode.upper()} {pos}/{n}  ✓{good}  ×{len(answers)-good}'
        if marked:
            label += '   ★'
        y = self.header(s, self.deck.title, label, ink)
        # A compact per-question strip resolves to a progress bar for long quizzes.
        if n*2 <= w:
            for i in range(n):
                fg = (MINT if answers[i] else PINK) if i<len(answers) else (LILAC if i==r.position else 238)
                a, b = i*w//n, (i+1)*w//n
                s.put(x+a, y, '━'*(b-a-1),fg)
        else:
            filled = int(w*len(answers)/n)
            s.put(x,y,'━'*w,238)
            s.put(x,y,'━'*filled,PURPLE)
        top = y + (2 if s.h>=20 else 1)
        if graded:
            keys = [('Enter','Results' if pos == n else 'Next')]
        else:
            keys = [('A–'+LETTERS[len(q.options)-1],'Answer'),('↑↓','Pick'),('Enter','Choose')]
        keys += [('Space','Unflag' if marked else 'Flag'), ('Esc','Library')]
        end = s.hints(keys)
        stem = list(wrap(q.text,w-2))
        opts = [list(wrap(t,w-10)) for t in q.options]
        why = list(wrap(q.why,w-3)) if graded else []
        lines = [[(1,t,WHITE,BG)] for t in stem] + [[]]
        panels = []
        focus = None
        for i, option in enumerate(opts):
            active = self.choice == i and not graded
            if active or (graded and i==r.picks[-1]):
                focus = len(lines)
            right = graded and q.answer == i
            wrong = graded and r.picks[-1] == i and not right
            bg = 22 if right else 52 if wrong else SELECT if active else PANEL
            fg = MINT if right else PINK if wrong else WHITE if active else LILAC
            border = fg if right or wrong else LILAC if active else None
            panels.append((len(lines),len(option),border))
            marker = '✓' if right else '×' if wrong else '▸' if active else ' '
            for j, text in enumerate(option):
                parts = [(0,' '*w,fg,bg), (8,text,189 if graded and not (right or wrong) else WHITE,bg)]
                if j==0:
                    parts.append((1,f'{marker}  {LETTERS[i]}',fg,bg))
                lines.append(parts)
            lines.append([])
        if graded:
            message = '✓  Correct!' if answers[-1] else f'×  You chose {LETTERS[r.picks[-1]]}. Answer: {LETTERS[q.answer]}'
            # Jump to the start of the explanation even when it spans pages.
            if self.focus_feedback:
                self.focus_feedback = False
                self.scroll = len(lines)
            lines.append([(1,message,ink,BG)])
            lines += [[(1,'│',ink,BG), (3,t,189,BG)] for t in why]
        if self.follow_choice and not graded:
            start,height,_ = panels[self.choice]
            self.scroll = min(start-1,max(self.scroll,start+height+1-(end-top)))
        self.follow_choice = False
        self.body(s,top,end,lines,focus)
        s.outline(x,w,[(top+i-self.scroll,n,c) for i,n,c in panels],(top,end))

    def summary(self, s):
        r = self.round
        keys = [('R','Retry')] if r.review(self.deck).order else []
        end = s.hints(keys+[('Enter','Full quiz'),('S','Shuffle'),('Esc','Library'),('Q','Quit')])
        n = len(r.order)
        correct = sum(r.results(self.deck))
        flags = len([i for i, ok in zip(r.order,r.results(self.deck)) if ok and i in r.flags])
        h = min(16,end-7)
        top = max(0,(end-h-6)//2)
        if h>=5:
            scene(s,top,h,self.frame)
            top += h+1
        s.center(top,fit(self.deck.title,self.w),WHITE)
        s.center(top+1, f'{r.mode.upper()} COMPLETE', LILAC)
        s.center(top+3, f'{correct} / {n} correct   ·   {correct/n:.0%}',MINT)
        if r.review(self.deck).order:
            s.center(top+4, f'Retry {n-correct} missed + {flags} flagged',PEACH)
        else:
            s.center(top+4, '★   Perfect round   ★',PEACH)

    def dialog(self, s):
        w, x = self.w, self.x
        if self.page == 'prompt':
            top = self.header(s,'FRQ prompt' if self.written else 'Quiz prompt','Paste this in chat with your notes.')
            end = s.hints([('C','Copy prompt'),('Esc','Library')])
            if self.prompt_text is None:
                self.prompt_text = self.prompt_file.read_text(encoding='utf-8')
            text = self.prompt_text
            lines = [[(1,t,189,BG)] for paragraph in text.splitlines()
                     for t in (list(wrap(clean(paragraph),w-2)) or [''])]
            self.body(s,top+1,end-1,lines)
            if self.note:
                s.center(end,fit(self.note,w),MINT)
        elif self.page == 'import':
            top = self.header(s,'Import quiz','UTF-8  /  .txt')
            end = s.hints([('Enter','Import'),('Esc','Library')])
            text = 'Drop a .txt file or paste its path. FRQs go to frqs/ and MCQs to quizzes/.'
            for t in wrap(text, w):
                s.put(x,top+1,t,189)
                top += 1
            path = clean(self.path)
            while width(path)>w-5:
                path = path[1:]
            s.put(x,top+3,' '*w,WHITE,PANEL)
            s.put(x,top+3,' > '+path+'▏',LILAC,PANEL)
            s.outline(x,w,[(top+3,1,ICE if self.written else LILAC)])
            for i,t in enumerate(wrap(self.note,w)):
                if top+5+i > end:
                    break
                s.put(x,top+5+i,t,PINK)
        elif self.page == 'confirm':
            s.center(s.h//2-1,'Replace this round and shuffle?',PEACH)
            s.hints([('Enter','Shuffle'),('Esc','Cancel')])
        elif self.page == 'error':
            self.header(s,'Check the quiz file','Fix the file, then return to reload.')
            for i,t in enumerate(wrap(self.decks[self.index][1],w)):
                s.put(x,5+i,t,PINK)
            s.hints([('Esc','Library')])

    def handle(self,k):
        if self.small:
            if self.practice.job and k=='esc':
                self.practice.handle(k)
            if self.writing:
                return True
            return k != 'q'
        if self.page=='frq':
            self.practice.handle(k)
            return True
        if k == 'esc' or (k == 'q' and self.page != 'import'):
            if self.page == 'home' or k == 'q' and self.page in ('done','quiz'):
                return False
            self.page, self.scroll, self.limit = 'home', 0, 0
            self.reload()
        elif self.page == 'home':
            self.note = ''
            if k=='g' and self.written and WINDOWS:
                self.practice.connect('home')
            elif k == ' ':
                self.paused = not self.paused
            elif k in ('f','tab'):
                self.picks[self.written] = self.index
                self.written = not self.written
                self.index = self.picks[self.written]
                self.reload()
            elif k in ('up','down','j','k') and self.decks:
                self.index = (self.index+(-1 if k in ('up','k') else 1)) % len(self.decks)
            elif k in ('enter','s') and self.decks:
                self.deck, error = self.decks[self.index]
                if error:
                    self.page = 'error'
                elif self.written:
                    self.practice.open(self.deck)
                else:
                    old = Round.restore(self.deck, self.data.get(self.deck.key))
                    if k == 's' and old and not old.finished and (old.picks or old.flags):
                        self.page = 'confirm'
                    else:
                        self.begin(Round.start(self.deck, True) if k=='s' else old or Round.start(self.deck))
            elif k == 'p':
                self.prompt_text = None
                self.page, self.scroll = 'prompt', 0
            elif k == 'i':
                self.page, self.path = 'import', ''
        elif self.page == 'confirm' and k=='enter':
            self.begin(Round.start(self.deck, True))
        elif self.page == 'import':
            if k == 'enter':
                self.add(self.path)
            elif k == 'backspace':
                self.path = self.path[:-1]
            elif k == 'clear':
                self.path = ''
            elif len(k)==1 and k.isprintable():
                self.path += k
        elif self.limit and (k in ('pgup','pgdn') or
                (k in ('up','down') and (self.page=='prompt' or
                (self.page=='quiz' and self.round.feedback)))):
            self.scroll += {'up':-1,'down':1,'pgup':-6,'pgdn':6}[k]
        elif self.page == 'prompt' and k=='c':
            try:
                if os.name=='nt':
                    win_console.copy_prompt(self.prompt_file.read_text(encoding='utf8'))
                    self.note = 'Copied • paste into chat with Ctrl+V'
                else:
                    subprocess.run(['pbcopy'],input=self.prompt_file.read_bytes(),check=True)
                    self.note = 'Copied • paste into chat with ⌘V'
            except (OSError,subprocess.CalledProcessError):
                self.note = 'Copy the text from '+self.prompt_file.name
        elif self.page == 'done':
            if k in ('enter','s'):
                self.begin(Round.start(self.deck,k=='s'))
            elif k=='r' and self.round.review(self.deck).order:
                self.begin(self.round.review(self.deck))
        elif self.page == 'quiz':
            r = self.round
            if k == ' ':
                r.flag()
                self.checkpoint()
            elif r.feedback:
                if k in ('enter','right'):
                    r.feedback = False
                    self.begin(r)
            else:
                n = len(self.deck.questions[r.current].options)
                if k in ('up','down','j','k'):
                    self.choice = (self.choice + (-1 if k in ('up','k') else 1))%n
                    self.follow_choice = True
                elif k=='enter' or (len(k)==1 and (k in LETTERS[:n].lower() or k in '123456'[:n])):
                    if k!='enter':
                        self.choice = int(k)-1 if k.isdigit() else LETTERS.index(k.upper())
                    r.choose(self.choice)
                    self.focus_feedback = True
                    self.checkpoint()
        return True


KEYS = {'\r':'enter','\n':'enter','\x7f':'backspace','\b':'backspace','\x15':'clear',
        '\x07':'submit','\x12':'previous','\t':'tab','\x01':'home','\x05':'end',
        '\x1b[H':'home','\x1b[F':'end','\x1b[3~':'delete',
        '\x1b[A':'up','\x1b[B':'down','\x1b[C':'right','\x1b[D':'left',
        '\x1bOA':'up','\x1bOB':'down','\x1bOC':'right','\x1bOD':'left',
        '\x1b[5~':'pgup','\x1b[6~':'pgdn','\x1b[200~':'paste','\x1b[201~':'endpaste'}


QUIET_TIME = .15


def run(app):
    fd = sys.stdin.fileno()
    if os.name=='nt':
        ready,read = win_console.ready,win_console.read
        restore = win_console.start()
    else:
        old = termios.tcgetattr(fd)
        def ready(delay):
            return select.select([fd],[],[],delay)[0]
        def read():
            return os.read(fd,4096)
        def restore():
            termios.tcsetattr(fd,termios.TCSADRAIN,old)
        tty.setcbreak(fd)
    previous, size, tick = None, None, None
    pending, paste = '', False
    decoder = codecs.getincrementaldecoder('utf-8')('replace')
    dirty = True
    tick_time = None
    quiet_until = 0
    last_wait_key = 0
    pulse = last_pulse = None
    try:
        sys.stdout.write('\033[?1049h\033[0m\033[?25l\033[?2004h')
        sys.stdout.flush()
        transition = Transition(time.monotonic())
        while True:
            dims = os.get_terminal_size()
            grading = app.practice.job is not None
            if app.practice.poll():
                dirty = True
                if grading and app.practice.job is None:
                    effect = {'report':'score','failed':'miss'}.get(app.practice.mode,'open')
                    pulse = last_pulse = Pulse(effect,time.monotonic())
                    if ready(0) or last_wait_key+QUIET_TIME>time.monotonic():
                        quiet_until = time.monotonic()+QUIET_TIME
            # Keep one clock across pages, overlays, grading and transitions.
            animate = not app.paused or app.practice.job is not None
            clock = time.monotonic()
            now = app.frame
            if animate:
                if tick_time is None:
                    tick_time = clock - now/FPS
                now = int((clock-tick_time)*FPS)
            else:
                tick_time = None
            refresh = clock>=transition.next_frame if transition else dirty or tick!=now
            if refresh or size!=dims or (pulse and clock>=pulse.next_frame):
                frame = transition.draw(app,dims,clock,now) if transition else app.draw(*dims,now)
                if pulse:
                    if clock>=pulse.end:
                        pulse = None
                    else:
                        pulse.draw(frame,app,clock)
                sys.stdout.write(frame.render(previous))
                sys.stdout.flush()
                previous, size, tick, dirty = frame, dims, now, False
                if transition and clock>=transition.end:
                    transition = None
                    quiet_until = max(quiet_until,time.monotonic())
                    # Start the live orbit immediately, before the idle timeout.
                    continue
            # A final empty read check closes the gap between drawing the
            # last frame and unlocking. Repeats extend the lock until release.
            if quiet_until and time.monotonic()>=quiet_until and not ready(0):
                quiet_until = 0
                decoder.reset()
            delay = .18
            if transition:
                delay = max(0,transition.next_frame-time.monotonic())
            elif animate:
                delay = max(0,tick_time + (now+1)/FPS - time.monotonic())
            if pulse:
                delay = min(delay,max(0,pulse.next_frame-time.monotonic()))
            if quiet_until:
                delay = min(delay,max(0,quiet_until-time.monotonic()))
            if not ready(delay):
                continue
            data = read()
            if not data:
                if os.name=='nt':
                    continue
                break
            pending += decoder.decode(data)
            while pending:
                if pending[0]=='\x1b' and any(k.startswith(pending) and k!=pending for k in KEYS):
                    if ready(.04):
                        more = read()
                        if more:
                            pending += decoder.decode(more)
                            continue
                raw = next((k for k in KEYS if pending.startswith(k)),pending[0])
                pending = pending[len(raw):]
                k = KEYS.get(raw,'esc' if raw=='\x1b' else raw)
                if k in ('paste','endpaste'):
                    paste = k=='paste'
                    continue
                # Check every key, including the rest of the buffer that
                # started a switch. Still consume split paste delimiters.
                if transition or quiet_until:
                    pressed = time.monotonic()
                    if transition and transition.source is not None and not paste and k.lower() in ('tab','f'):
                        transition.accelerate(pressed)
                    quiet_until = pressed+QUIET_TIME
                    continue
                if paste:
                    if app.writing:
                        if k=='tab':
                            k=' '
                        if k!='enter' and len(k)!=1:
                            continue
                    elif app.page!='import' or len(k)!=1:
                        continue
                if app.page!='import' and not app.writing:
                    k = k.lower()
                # Preserve the old library's selection, but keep its sky live.
                library = copy(app) if app.page=='home' and k in ('tab','f') else None
                waiting = app.practice.job is not None
                action = Pulse.action(app,k)
                if not app.handle(k):
                    return
                if library is not None and library.written!=app.written:
                    pulse = last_pulse = None
                    transition = Transition(time.monotonic(),library)
                elif not waiting or app.practice.job is None:
                    pulse = last_pulse = Pulse.after(app,action,time.monotonic(),last_pulse,k)
                if waiting:
                    last_wait_key = time.monotonic()
                    if app.practice.job is None:
                        quiet_until = last_wait_key+QUIET_TIME
                dirty = True
    finally:
        sys.stdout.write('\033[0m\033[?2004l\033[?25h\033[?1049l')
        sys.stdout.flush()
        restore()
        app.practice.stop()


if __name__ == '__main__':
    # Existing v2 installations run this same entry point after verifying
    # the app update. Keep console mode available if the pixel view can't open.
    if WINDOWS and os.environ.get('NIGHTSHIFT_TERMINAL')!='1':
        try:
            from win_pixel import launch
            launch()
        except (ImportError,OSError,ValueError) as exc:
            print(f'Using terminal mode. {exc}',file=sys.stderr)
        else:
            sys.exit(0)
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        sys.exit('Open Nightshift.exe in Windows Terminal.' if os.name=='nt' else 'Open Nightshift.command in Terminal.')
    try:
        app = App()
        if len(sys.argv)>1:
            app.page = 'import'
            app.add(sys.argv[1])
        run(app)
    except KeyboardInterrupt:
        pass
