"""Nightshift plain-text quizzes and resumable rounds."""
from dataclasses import dataclass, field
from pathlib import Path
from typing import List
import hashlib
import json
import os
import random
import re
import shlex

ROOT = Path(__file__).resolve().parent
if os.name=='nt':
    # The single-file launcher unpacks a fresh read-only application copy.
    # Use per-user storage and seed only missing starter decks.
    import shutil
    source = ROOT
    ROOT = Path(os.environ['LOCALAPPDATA'])/'Nightshift'
    for folder in ('quizzes','frqs'):
        (ROOT/folder).mkdir(parents=True,exist_ok=True)
        for starter in (source/folder).glob('*.txt'):
            dest = ROOT/folder/starter.name
            if not dest.exists():
                shutil.copyfile(starter,dest)
    for prompt in ('Prompt.txt','FRQ Prompt.txt'):
        if not (ROOT/prompt).exists():
            shutil.copyfile(source/prompt,ROOT/prompt)
LIBRARY = ROOT / 'quizzes'
FRQS = ROOT / 'frqs'
SAVE = ROOT / '.progress.json'
LETTERS = 'ABCDEF'


def clean(text):
    # Quiz files, including their names, are data. Never pass their control
    # characters to the terminal.
    return ''.join(c if c.isprintable() else ' ' for c in text)


@dataclass
class Question:
    text: str
    options: List[str]
    answer: int
    why: str = ''


@dataclass
class FreeResponse:
    text: str
    parts: List[str]
    rubric: List[str]

    @property
    def prompt(self):
        return '\n'.join([self.text] + self.parts)


@dataclass
class Deck:
    title: str
    questions: List
    key: str

    @property
    def written(self):
        return isinstance(self.questions[0], FreeResponse)


def parse(text):
    text = text.lstrip('\ufeff').replace('\r\n', '\n').strip()
    title, questions, current = '', [], {}

    def finish():
        if not current:
            return
        n = len(questions) + 1
        if 'FRQ' in current:
            if not current['POINT']:
                raise ValueError(f'FRQ {n} needs at least one Point: rubric line.')
            questions.append(FreeResponse(current['FRQ'], current['PART'], current['POINT']))
            current.clear()
            return
        choices = [k for k in LETTERS if k in current]
        if len(choices) < 2 or ''.join(choices) != LETTERS[:len(choices)]:
            raise ValueError(f'Question {n} needs 2–6 consecutive choices starting at A.')
        answer = current.get('ANSWER', '').upper()
        if answer not in choices:
            raise ValueError(f'Question {n} needs an Answer from A to {choices[-1]}.')
        questions.append(Question(current['Q'], [current[c] for c in choices],
                                  choices.index(answer), current.get('WHY', '')))
        current.clear()

    for i, raw in enumerate(text.splitlines(), 1):
        if not raw.strip():
            continue
        match = re.fullmatch(r'(Title|Q|FRQ|Part|Point|Answer|Why|[A-F])\s*:\s*(.+)', clean(raw).strip(), re.I)
        if not match:
            raise ValueError(f'Line {i} needs a field name, colon and value. See Prompt.txt.')
        key, value = match[1].upper(), match[2].strip()
        if not title:
            if key != 'TITLE':
                raise ValueError('Start with Title: followed by the quiz name.')
            title = value
        elif key == 'TITLE':
            raise ValueError(f'Line {i} has another title. Use one file per quiz.')
        else:
            if key in ('Q','FRQ'):
                finish()
                if questions and isinstance(questions[0], FreeResponse) != (key=='FRQ'):
                    raise ValueError('Use separate files for FRQs and multiple choice.')
                if key=='FRQ':
                    current.update(PART=[], POINT=[])
            elif not current:
                raise ValueError(f'Line {i} needs a Q: or FRQ: before it.')
            elif key in ('PART','POINT') and 'FRQ' in current:
                current[key].append(value)
                continue
            elif 'FRQ' in current or key in ('PART','POINT'):
                raise ValueError(f'Unexpected {key} on line {i}. FRQs use Part: and Point: lines.')
            if key in current:
                raise ValueError(f'Line {i} repeats {key}. Start the next question with Q:')
            current[key] = value
    finish()
    if not questions:
        raise ValueError('Add a title and at least one question. See Prompt.txt.')
    return Deck(title, questions, hashlib.sha256(text.encode()).hexdigest())


def read_deck(path):
    if not path.is_file():
        raise ValueError('Choose a plain-text quiz file.')
    try:
        text = path.read_text(encoding='utf-8-sig')
    except UnicodeError:
        raise ValueError('Save this quiz as UTF-8 plain text.')
    return parse(text), text


def import_deck(raw, folder=None):
    # Finder can insert a shell-escaped path. Also accept raw paths with spaces.
    raw = raw.strip()
    if not raw:
        raise ValueError('Drop a quiz file here first.')
    if os.name=='nt' and len(raw)>=2 and raw[0]==raw[-1] and raw[0] in ('"',"'"):
        raw = raw[1:-1]
    path = Path(raw).expanduser()
    if os.name!='nt' and not path.is_file():
        tokens = shlex.split(raw)
        if len(tokens) != 1:
            raise ValueError('Drop one file at a time, then press Enter.')
        path = Path(tokens[0]).expanduser()
    deck, text = read_deck(path)
    if folder is None:
        folder = FRQS if deck.written else LIBRARY
    folder.mkdir(exist_ok=True)
    name = path.stem.lstrip('.') or 'quiz'
    dest = folder / (name + '.txt')
    i = 1
    while True:
        try:
            with dest.open('x', encoding='utf-8', newline='') as f:
                f.write(text)
            return dest, deck
        except FileExistsError:
            if dest.is_file() and dest.read_bytes() in (path.read_bytes(),text.encode('utf8')):
                return dest, deck
            i += 1
            dest = folder / f'{name} ({i}).txt'


@dataclass
class Round:
    order: List[int]
    picks: List[int] = field(default_factory=list)
    flags: List[int] = field(default_factory=list)
    mode: str = 'Study'
    feedback: bool = False

    @classmethod
    def start(cls, deck, shuffle=False):
        order = list(range(len(deck.questions)))
        if shuffle:
            random.shuffle(order)
        return cls(order, mode='Shuffle' if shuffle else 'Study')

    @property
    def position(self):
        return len(self.picks) - int(self.feedback)

    @property
    def finished(self):
        return self.position == len(self.order)

    @property
    def current(self):
        return self.order[self.position]

    def choose(self, index):
        if not self.feedback and not self.finished:
            self.picks.append(index)
            self.feedback = True

    def flag(self):
        if self.current in self.flags:
            self.flags.remove(self.current)
        else:
            self.flags.append(self.current)

    def results(self, deck):
        return [deck.questions[i].answer == p for i, p in zip(self.order, self.picks)]

    def review(self, deck):
        ids = [i for i, ok in zip(self.order, self.results(deck)) if not ok or i in self.flags]
        return Round(ids, mode='Review')

    @classmethod
    def restore(cls, deck, data):
        try:
            r = cls(**data)
            if (r.order and isinstance(r.order, list) and isinstance(r.flags, list)
                    and isinstance(r.picks, list) and type(r.feedback) is bool
                    and r.mode in ('Study', 'Shuffle', 'Review')
                    and all(type(i) is int and 0 <= i < len(deck.questions) for i in r.order + r.flags)
                    and 0 <= r.position and len(r.picks) <= len(r.order)
                    and all(type(p) is int and 0 <= p < len(deck.questions[i].options)
                            for i, p in zip(r.order, r.picks))):
                return r
        except (ValueError, TypeError):
            pass
        return None


def load(path=SAVE):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(data, path=SAVE):
    temp = path.with_suffix(f'.{os.getpid()}.tmp')
    with os.fdopen(os.open(temp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600),
                   'w', encoding='utf8') as f:
        json.dump(data, f)
    temp.replace(path)
