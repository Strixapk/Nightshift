"""Terminal-only free response library, editor and rubric feedback."""
from bisect import bisect_right
import time
import os

from grader import Grader, GradingError, validate
from quiz import ROOT, clean, load, save
from space import TEAL, ICE, signal
from screen import BG, PANEL, WHITE, MUTED, LILAC, MINT, PEACH, PINK, BLUE, cells, fit, width, wrap

WINDOWS = os.name=='nt'
if WINDOWS:
    from win_grader import grade as Grader

PROGRESS = ROOT / '.frq-progress.json'


def visual_rows(text, columns):
    """Split editable text at word boundaries without losing character offsets."""
    start = 0
    for line in text.split('\n'):
        pos = 0
        while pos < len(line):
            n, used = pos, 0
            while n < len(line) and used+cells(line[n]) <= columns:
                used += cells(line[n])
                n += 1
            if n < len(line):
                gap = line.rfind(' ', pos, n)
                if gap > pos:
                    n = gap+1
            yield start+pos, line[pos:n]
            pos = n
        if not line:
            yield start, ''
        start += len(line)+1


class Editor:
    def __init__(self, text=''):
        self.text = text
        self.cursor = len(text)
        self.offset = 0
        self.columns = 72
        self._layout_key = None
        self.preferred = None

    def layout(self):
        # Sky-only frames can reuse the wrapped draft, including long essays.
        key = self.text,self.columns
        if self._layout_key != key:
            self._rows = list(visual_rows(*key))
            self._starts = [p for p,_ in self._rows]
            self._layout_key = key
        line = bisect_right(self._starts,self.cursor)-1
        return self._rows,line,width(self.text[self._starts[line]:self.cursor])

    def replace(self, start, end, value):
        self.text = self.text[:start]+value+self.text[end:]
        self.cursor = start+len(value)
        self.preferred = None

    def key(self, k):
        i = self.cursor
        if k in ('up','down'):
            rows,y,x = self.layout()
            if self.preferred is None:
                self.preferred = x
            target = y + (1 if k=='down' else -1)
            if 0 <= target < len(rows):
                start, line = rows[target]
                used = 0
                self.cursor = start
                for c in line:
                    used += cells(c)
                    if used > self.preferred:
                        break
                    self.cursor += 1
                if target+1 < len(rows):
                    self.cursor = min(self.cursor,rows[target+1][0]-1)
            return
        self.preferred = None
        if k=='left':
            self.cursor = max(0,i-1)
        elif k=='right':
            self.cursor = min(len(self.text),i+1)
        elif k=='home':
            self.cursor = self.text.rfind('\n',0,i)+1
        elif k=='end':
            self.cursor = (self.text+'\n').index('\n',i)
        elif k=='clear':
            self.replace(self.text.rfind('\n',0,i)+1,i,'')
        elif k=='backspace':
            self.replace(max(0,i-1),i,'')
        elif k=='delete':
            self.replace(i,i+1,'')
        elif k=='enter':
            self.replace(i,i,'\n')
        elif len(k)==1 and k.isprintable():
            self.replace(i,i,k)


def score(report):
    return sum(p['earned'] for p in report['points'])


class Practice:
    def __init__(self, app):
        self.app = app
        self.data = load(PROGRESS)
        self.mode = 'list'
        self.job = self.account = None
        self.dirty_at = None
        self.notice = ''
        self.error = ''
        self.index = 0

    def status(self, deck):
        records = self.data.get(deck.key, {})
        if not isinstance(records,dict):
            return 'NEW', BLUE
        graded = sum(bool(isinstance(r,dict) and r.get('grade')) for r in records.values())
        if graded:
            return f'{graded}/{len(deck.questions)} GRADED', MINT
        if any(isinstance(r,dict) and r.get('draft') for r in records.values()):
            return 'DRAFT', PEACH
        return 'NEW', BLUE

    def open(self, deck):
        self.deck = deck
        self.records = self.data.get(deck.key)
        if not isinstance(self.records,dict):
            self.records = self.data[deck.key] = {}
        for i,q in enumerate(deck.questions):
            entry = self.records.get(str(i))
            if not isinstance(entry,dict) or not isinstance(entry.get('draft'),str):
                self.records[str(i)] = {'draft':''}
            elif entry.get('grade'):
                try:
                    entry['grade'] = validate(entry['grade'],len(q.rubric))
                    if not isinstance(entry.get('submitted'),str):
                        entry.pop('grade')
                except GradingError:
                    entry.pop('grade')
        self.index = 0
        self.app.page = 'frq'
        self.switch('list')

    def switch(self, mode):
        self.mode = mode
        self.app.scroll = self.app.limit = 0
        self.notice = ''

    def select(self):
        self.entry = self.records[str(self.index)]
        self.q = self.deck.questions[self.index]
        self.editor = Editor(self.entry['draft'])
        graded = self.entry.get('grade') and self.entry['draft']==self.entry.get('submitted')
        self.switch('report' if graded else 'write')

    def changed(self):
        self.entry['draft'] = self.editor.text
        self.dirty_at = time.monotonic()+.45
        self.notice = ''

    def flush(self):
        if self.dirty_at is None:
            return
        self.dirty_at = None
        try:
            save(self.data,PROGRESS)
            self.app.warning = ''
        except OSError:
            self.app.warning = 'Could not save FRQs. Changes are in memory only.'

    def submit(self):
        if not self.editor.text.strip():
            self.notice = 'Write an answer before submitting.'
            return
        self.flush()
        if WINDOWS:
            self.connect('write',submit=True)
        else:
            self.send()

    def connect(self, origin, submit=False):
        from win_account import Account
        self.account = Account(self,origin,submit)

    def send(self):
        try:
            self.job = Grader(self.q.prompt,self.q.rubric,self.editor.text)
            self.switch('wait')
        except (GradingError,OSError) as e:
            self.failed(e)

    def failed(self, error):
        self.error = str(error) if isinstance(error,GradingError) else 'Could not run Codex. Check the installation and try again.'
        if WINDOWS and ('login' in self.error or 'sign-in' in self.error):
            self.error = 'Press G to check your account. Sign out with S, then reconnect and retry.'
        self.job = None
        self.switch('failed')

    def poll(self):
        if self.dirty_at is not None and time.monotonic()>=self.dirty_at:
            self.flush()
            return True
        if self.job is None:
            return False
        if self.account:
            return self.account.poll()
        try:
            report = self.job.poll()
        except (GradingError,OSError) as e:
            self.failed(e)
            return True
        if report is None:
            return False
        self.job = None
        self.entry.update(submitted=self.editor.text,grade=report)
        self.dirty_at = 0
        self.flush()
        self.switch('report')
        return True

    def stop(self):
        if self.job is not None:
            self.job.cancel()
            self.job = None
        self.flush()

    def handle(self,k):
        if self.account:
            self.account.handle(k)
        elif WINDOWS and k=='g' and self.mode in ('list','failed'):
            self.connect('write' if self.mode=='failed' else 'list')
        elif self.mode=='list':
            if k in ('up','down','k','j'):
                self.index = (self.index + (-1 if k in ('up','k') else 1))%len(self.deck.questions)
            elif k=='enter':
                self.select()
            elif k in ('esc','q'):
                self.app.page='home'
                self.app.reload()
        elif self.mode=='write':
            if k=='esc':
                self.flush()
                self.switch('list')
            elif k=='submit':
                self.submit()
            elif k=='tab':
                self.switch('prompt')
            elif k=='previous' and self.entry.get('grade'):
                self.switch('report')
            else:
                self.editor.key(k)
                if self.editor.text!=self.entry['draft']:
                    self.changed()
        elif self.mode=='wait':
            if k=='esc':
                self.stop()
                self.switch('write')
                self.notice = 'Canceled. Your draft is still here.'
        elif self.mode=='failed':
            if k=='enter':
                self.submit()
            elif k=='esc':
                self.switch('write')
        elif k in ('up','down','pgup','pgdn','j','k'):
            self.app.scroll += {'up':-1,'down':1,'pgup':-6,'pgdn':6,'j':1,'k':-1}[k]
        elif self.mode=='prompt':
            if k in ('tab','esc','enter'):
                self.switch('write')
        elif self.mode=='report':
            if k=='r':
                self.switch('write')
            elif k=='esc':
                self.switch('list')
            elif k=='enter':
                if self.index+1<len(self.deck.questions):
                    self.index+=1
                    self.select()
                else:
                    self.switch('list')

    def draw(self,s,tick):
        a = self.app
        w,x = a.w,a.x
        if self.account:
            self.account.draw(s,tick)
            return
        if self.mode=='list':
            top = a.header(s,self.deck.title,'FREE RESPONSE   /   Choose a question')
            end = s.hints([('↑↓','Pick'),('Enter','Open'),('Esc','Library')])
            height = max(1,(end-top-1)//2)
            panels = []
            first = max(0,min(self.index-height//2,len(self.deck.questions)-height))
            for j,q in enumerate(self.deck.questions[first:first+height]):
                i = first+j
                entry = self.records[str(i)]
                grade = entry.get('grade')
                label,color = f'{len(q.rubric)} pts',MUTED
                if grade:
                    label,color = f'{score(grade)}/{len(q.rubric)}', MINT
                if entry.get('draft','')!=entry.get('submitted',''):
                    label,color = 'DRAFT',PEACH
                active = self.index==i
                bg = TEAL if active else PANEL
                y = top+1+j*2
                panels.append((y,1,ICE if active else None))
                if active:
                    s.focus = y
                s.put(x,y,' '*w,WHITE,bg)
                s.put(x,y,(' ▸ ' if active else '   ')+f'{i+1:02} ',LILAC,bg)
                s.put(x+6,y,fit(q.text,w-9-width(label)),WHITE,bg)
                s.put(x+w-width(label)-1,y,label,color,bg)
            s.outline(x,w,panels)
            hint = ('G · ChatGPT account    Ctrl+G · Grade' if WINDOWS
                    else 'Ctrl+G submits your response to Codex for grading.')
            s.center(end,fit(hint,w),MUTED)
            return
        if self.mode=='wait':
            center = s.h//2-3
            signal(s,center,tick)
            y = center+min(6,center-1)+2
            s.center(y,'Grading your response',WHITE)
            s.center(y+2,f'Codex  ·  {int(time.monotonic()-self.job.started)}s',MUTED)
            s.hints([('Esc','Cancel & edit')])
            return
        if self.mode=='failed':
            y = a.header(s,'Grading unavailable','Your answer is still here.',color=PEACH)
            for i,t in enumerate(wrap(self.error,w-2)):
                s.put(x+1,y+1+i,t,PINK)
            s.hints([('Enter','Retry')] + ([('G','Account')] if WINDOWS else []) + [('Esc','Edit answer')])
            return
        n = len(self.q.rubric)
        label = f'FRQ {self.index+1}/{len(self.deck.questions)}  ·  {n} point'+('s' if n!=1 else '')
        if self.mode=='report':
            report = self.entry['grade']
            earned = score(report)
            top = a.header(s,self.deck.title, f'PRACTICE SCORE   {earned} / {n}   ·   {earned/n:.0%}',
                           MINT if earned==n else PEACH)
            end = s.hints([('R','Revise'),('Enter','Next' if self.index+1<len(self.deck.questions) else 'List'),('Esc','List')])
            lines=[]
            def add(text,color,offset=1):
                for para in text.split('\n'):
                    lines.extend([[(offset,t,color,BG)] for t in wrap(clean(para),w-offset-1)])
            for p,criterion in zip(report['points'],self.q.rubric):
                sym,ink = ('✓',MINT) if p['earned'] else ('×',PINK)
                add(f"{sym} {p['point']}. {criterion}",ink)
                add(p['reason'],189,3)
                if p['fix']:
                    add('Fix › '+p['fix'],PEACH,3)
                lines.append([])
            add('SUGGESTED REVISION',LILAC)
            add(report['revised'],WHITE)
            lines.append([])
            add('YOUR SUBMISSION',LILAC)
            add(self.entry['submitted'],189)
            lines.append([])
            add('QUESTION',LILAC)
            add(self.q.prompt,189)
            a.body(s,top,end,lines)
            return
        top = a.header(s,self.deck.title,label)
        question = [t for p in self.q.prompt.split('\n') for t in wrap(p,w-2)]
        if self.mode=='prompt':
            end = s.hints([('Tab','Back to writing')])
            a.body(s,top,end,[[(1,t,WHITE,BG)] for t in question])
            return
        keys = [('Ctrl+G','Submit'),('Tab','Prompt'),('Esc','Save & exit')]
        if self.entry.get('grade'):
            keys.insert(2,('Ctrl+R','Score'))
        end = s.hints(keys)
        space = max(1,(end-top)//2)
        for j,t in enumerate(question[:space]):
            if j==space-1 and len(question)>space:
                t = '… Tab for full question'
            s.put(x+1,top+j,t,WHITE)
        top += min(space,len(question))
        ed = self.editor
        ed.columns = w-4
        rows,current,cursor = ed.layout()
        status = f'{len(ed.text.split())} words'
        s.editor_line = top
        height = end-top-2
        s.outline(x,w,[(top+1,height,ICE)])
        s.put(x+1,top,' YOUR ANSWER ',ICE)
        s.put(x+w-width(status)-2,top,' '+status+' ',MUTED)
        top+=1
        ed.offset = max(0,min(current,max(current-height+1, min(ed.offset,len(rows)-height))))
        for j in range(height):
            s.put(x,top+j,' '*w,WHITE,PANEL)
            if ed.offset+j<len(rows):
                s.put(x+1,top+j,rows[ed.offset+j][1],WHITE,PANEL)
        if not ed.text:
            s.put(x+2,top,'Type or paste your answer…',MUTED,PANEL)
        start,line = rows[current]
        c = line[ed.cursor-start:ed.cursor-start+1] or ' '
        s.put(x+1+cursor,top+current-ed.offset,c,BG,MINT)
        hint = 'Submit sends this question, rubric and answer to Codex.' if w>=56 else 'Submit sends to Codex online.'
        s.center(end,fit(self.notice or hint,w),PEACH if self.notice else MUTED)
