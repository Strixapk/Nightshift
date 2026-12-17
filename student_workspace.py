"""Local student planner for the Mac tester. Dates use the Mac's local clock."""
from datetime import date, datetime, timedelta
from pathlib import Path
from copy import copy
import calendar
import json
import os

from quiz import Round
from screen import WHITE, MUTED, LILAC, PEACH, MINT, PINK, fit, width

FILE = (Path(os.environ['LOCALAPPDATA'])/'Nightshift' if os.name=='nt'
        else Path.home()/'Library/Application Support/Nightshift')/'planner.json'
SECTIONS = ('Studying', 'Stats', 'Calendar', 'To-do', 'Reminders')


def study_stats(app):
    """Count only saved rounds and latest grades for available, distinct decks."""
    answered = correct = flagged = graded = earned = possible = 0
    books = copy(app)
    seen = set()
    for written in (False, True):
        books.written = written
        books.reload()
        for deck, _ in books.decks:
            if not deck or deck.key in seen:
                continue
            seen.add(deck.key)
            if written:
                records = app.practice.data.get(deck.key, {})
                if not isinstance(records, dict):
                    continue
                for i,q in enumerate(deck.questions):
                    entry = records.get(str(i))
                    grade = entry.get('grade') if isinstance(entry,dict) else None
                    points = grade.get('points') if isinstance(grade,dict) else None
                    if (isinstance(points,list) and len(points)==len(q.rubric)
                        and all(isinstance(p,dict) and type(p.get('earned')) is bool for p in points)):
                        graded += 1
                        earned += sum(p['earned'] for p in points)
                        possible += len(points)
            else:
                saved = Round.restore(deck, app.data.get(deck.key))
                if saved:
                    answered += len(saved.picks)
                    correct += sum(saved.results(deck))
                    flagged += len(saved.flags)
    return [('MCQ answers', str(answered)), ('Accuracy', f'{correct/answered:.0%}' if answered else '—'),
            ('Flagged',str(flagged)), ('FRQs graded',str(graded)),
            ('FRQ points',f'{earned} / {possible}' if possible else '—')]


class Workspace:
    def __init__(self,path=FILE):
        self.path=path
        self.section=None
        self.items=[]
        self.selected=0
        self.day=date.today()
        self.draft=None
        self.error=''
        self.readonly=False
        self.stats=[]
        try:
            data=json.loads(path.read_text(encoding='utf8'))
            if data['version']!=1 or not isinstance(data['items'],list):
                raise ValueError
            for item in data['items']:
                if not isinstance(item['title'],str) or type(item['done']) is not bool:
                    raise ValueError
                if item['due'] is not None:
                    datetime.strptime(item['due'],'%Y-%m-%d %H:%M')
            self.items=data['items']
        except FileNotFoundError:
            pass
        except (OSError,ValueError,KeyError,TypeError):
            self.error='Cannot read planner. File preserved.'
            self.readonly=True

    def save(self,items):
        if self.readonly:
            return False
        temp=self.path.with_suffix(f'.{os.getpid()}.tmp')
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            content=json.dumps(dict(version=1,items=items),ensure_ascii=False,indent=2)
            temp.write_text(content+'\n',encoding='utf8')
            temp.replace(self.path)
        except OSError:
            self.error='Save failed. Try again.'
            return False
        self.items=items
        self.error=''
        return True

    def open(self,section,app):
        self.section=section
        self.selected=0
        if not self.readonly:
            self.error=''
        if section==1:
            self.stats=study_stats(app)

    def visible(self):
        rows=list(enumerate(self.items))
        if self.section==4:
            rows=[(i,v) for i,v in rows if v['due'] and not v['done']]
        if self.section==2:
            rows=[(i,v) for i,v in rows if (v['due'] or '').startswith(self.day.isoformat())]
        return sorted(rows,key=lambda pair:(pair[1]['done'],pair[1]['due'] or 'z'))

    def add(self):
        title=self.draft.strip()
        due=None
        if title.startswith('@'):
            try:
                parts=title[1:].split(maxsplit=2)
                when=datetime.strptime(' '.join(parts[:2]),'%Y-%m-%d %H:%M')
                due=when.strftime('%Y-%m-%d %H:%M')
                title=parts[2].strip()
            except (ValueError,IndexError):
                self.error='Use @YYYY-MM-DD HH:MM and a title'
                return
        if not title or (self.section in (2,4) and not due):
            self.error='Add a date and title' if self.section in (2,4) else 'Add a title'
            return
        if self.save(self.items+[dict(title=title,due=due,done=False)]):
            self.draft=None
            if self.section==2:
                self.day=when.date()
            self.selected=next(i for i,(idx,_) in enumerate(self.visible()) if idx==len(self.items)-1)

    def handle(self,k,app):
        if self.draft is not None:
            if k=='esc':
                self.draft=None
                self.error=''
            elif k=='enter':
                self.add()
            elif k=='backspace':
                self.draft=self.draft[:-1]
            elif k=='clear':
                self.draft=''
            elif len(k)==1 and k.isprintable() and len(self.draft)<512:
                self.draft+=k
            return
        k=k.lower()
        if k in ('w','esc'):
            self.open(None,app)
        elif len(k)==1 and k in '12345':
            self.open(None if k=='1' else int(k)-1,app)
        elif k in ('left','right'):
            self.open((self.section+(1 if k=='right' else -1))%5,app)
        elif self.section==0 and k=='enter':
            self.open(None,app)
        elif self.section in (2,3,4):
            rows=self.visible()
            if k=='n' and not self.readonly:
                self.draft='' if self.section==3 else f'@{self.day if self.section==2 else date.today()} 09:00 '
            elif self.section==2 and k in ('up','down','pgup','pgdn','t'):
                if k=='t':
                    self.day=date.today()
                elif k in ('up','down'):
                    self.day+=timedelta(days=1 if k=='down' else -1)
                else:
                    first=self.day.replace(day=1)
                    self.day=(first+timedelta(days=32 if k=='pgdn' else -1)).replace(day=1)
                self.selected=0
            elif rows and k in ('up','down','j','k'):
                self.selected=(self.selected+(1 if k in ('down','j') else -1))%len(rows)
            elif rows and k==' ':
                idx,item=rows[self.selected]
                new=self.items.copy()
                new[idx]=dict(item,done=not item['done'])
                if self.save(new):
                    self.selected=min(self.selected,max(0,len(self.visible())-1))

    def draw(self,s):
        w=min(54,s.w-4)
        x=(s.w-w)//2
        top=max(1,(s.h-23)//2)
        s.title_row=top
        s.column=(x,w)
        names=SECTIONS if w>=50 else ('Study','Stats','Cal','To-do','Alerts')
        gap='   ' if w>=51 else '  '
        pos=(s.w-width(gap.join(names)))//2
        for i,name in enumerate(names):
            s.put(pos,top,name,LILAC if i==self.section else MUTED)
            if i==self.section:
                s.put(pos+(len(name)-1)//2,top+1,'·',LILAC)
            pos+=len(name)+len(gap)
        y=top+3+int(s.h>=21)
        actions=[('← →','Switch section'),('1 – 5','Jump to section'),('Esc','Back to study')]
        if self.section==0:
            s.center(y,'Enter   Open library',WHITE)
        elif self.section==1:
            for j,(name,value) in enumerate(self.stats):
                line=y+j*(2 if s.h>=20 else 1)
                s.put(x+3,line,name,189)
                s.put(x+w-width(value)-3,line,value,WHITE)
        else:
            actions.extend([('N','New item'),('Space','Toggle done')])
            if self.section==2:
                actions.extend([('↑ ↓','Change day'),('PgUp PgDn','Month'),('T','Today'),('J K','Select task')])
                s.center(y,self.day.strftime('%a  %d %b %Y'),WHITE)
                y+=1+int(s.h>=25)
                if s.h>=23:
                    marked={v['due'][:10] for v in self.items if v['due'] and not v['done']}
                    s.center(y,'Mo  Tu  We  Th  Fr  Sa  Su',MUTED)
                    for week in calendar.Calendar().monthdayscalendar(self.day.year,self.day.month):
                        y+=1
                        for j,d in enumerate(week):
                            if d:
                                due=self.day.replace(day=d).isoformat() in marked
                                s.put(s.w//2-13+j*4,y,f'{d:2}'+('·' if due else ' '),
                                      MINT if d==self.day.day else PEACH if due else MUTED,
                                      60 if d==self.day.day else 233)
                    y+=2
            else:
                actions.append(('↑ ↓','Select task'))
            if self.draft is not None:
                s.put(x,y,'@YYYY-MM-DD HH:MM  task',MUTED)
                text=self.draft
                while width(text)>w-4:
                    text=text[1:]
                s.put(x,y+2,'> '+text+'▏',WHITE)
                actions=[('Enter','Save'),('Esc','Cancel'),('Ctrl U','Clear')]
            else:
                rows=self.visible()
                limit=max(1,s.h-y-5)
                first=max(0,self.selected-limit+1)
                if not rows:
                    empty='No reminders' if self.section==4 else 'No tasks'
                    s.center(y,empty+'  ·  N to add',MUTED)
                now=datetime.now().strftime('%Y-%m-%d %H:%M')
                for j,(idx,item) in enumerate(rows[first:first+limit]):
                    active=first+j==self.selected
                    due=item['due'] or ''
                    stamp=due[11:] if self.section==2 else due
                    overdue=due and due<now and not item['done']
                    prefix=('> ' if active else '  ')+('✓ ' if item['done'] else '  ')
                    s.put(x,y+j,prefix+fit(item['title'],w-7-len(stamp)),WHITE if active else MUTED)
                    s.put(x+w-len(stamp),y+j,stamp,PINK if overdue else PEACH)
            if self.error:
                s.put(x,s.h-3,fit(self.error,w),PINK)
        s.hints(actions)
        s.badge=None
