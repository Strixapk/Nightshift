"""Small ANSI canvas for the keyboard UI. Coordinates are terminal cells."""
import unicodedata
from functools import lru_cache

BG, PANEL, SELECT = 233, 235, 60
WHITE, MUTED, PURPLE, LILAC, BLUE = 231, 146, 141, 183, 117
MINT, PEACH, PINK, DIM = 121, 216, 211, 61
# Explicit spaces written by put() belong to the UI, even on a black background.
EMPTY = (' ', MUTED, BG)


@lru_cache(maxsize=2048)
def cells(c):
    if unicodedata.combining(c):
        return 0
    return 2 if unicodedata.east_asian_width(c) in 'WF' else 1


def width(s):
    return sum(map(cells, s))


def fit(s, limit):
    if width(s) <= limit:
        return s
    out = []
    for c in s:
        limit -= cells(c)
        if limit < 1:
            break
        out.append(c)
    return ''.join(out) + '…'


def wrap(s, limit):
    line = ''
    for word in s.split():
        if line and width(line) + width(word) + 1 > limit:
            yield line
            line = ''
        if width(word) > limit:
            for c in word:
                if width(line) + cells(c) > limit:
                    yield line
                    line = ''
                line += c
        else:
            line += (' ' if line else '') + word
    if line:
        yield line


class Screen:
    def __init__(self, cols, rows):
        self.w, self.h = cols, rows
        self.wide = set()
        self.lines = [[EMPTY] * cols for _ in range(rows)]

    def put(self, x, y, text, fg=WHITE, bg=BG):
        if not 0 <= y < self.h:
            return
        row = self.lines[y]
        for c in text:
            size = cells(c)
            if x + size > self.w:
                return
            if not size:
                if x > 0:
                    old, a, b = row[x-1]
                    row[x-1] = (old+c, a, b)
                continue
            if x >= 0:
                row[x] = (c, fg, bg)
                if size == 2:
                    self.wide.add(y)
                    row[x+1] = ('', fg, bg)
            x += size

    def center(self, y, text, fg=WHITE, bg=BG):
        self.put((self.w-width(text))//2, y, text, fg, bg)

    def outline(self,x,w,panels,clip=None):
        """Frame stacked panels with shared dividers. Each entry gives
        the first content row, height and optional highlight color."""
        start,end = clip or (0,self.h)
        for i,(y,height,accent) in enumerate(panels):
            if not height:
                continue
            ink = accent or 60
            if start<=y-1<end:
                above = panels[i-1][2] if i else None
                a,b = ('├','┤') if i else ('╭','╮')
                self.put(x-1,y-1,a+'─'*w+b,accent or above or ink)
            for row in range(max(y,start),min(y+height,end)):
                self.put(x-1,row,'│',ink)
                self.put(x+w,row,'│',ink)
            if i==len(panels)-1 and start<=y+height<end:
                self.put(x-1,y+height,'╰'+'─'*w+'╯',ink)

    def hints(self, items):
        # Wrap the keyboard guide on narrower terminals.
        rows = [[]]
        used = 0
        for key, label in items:
            n = width(key) + width(label) + 3
            if used and used + n > self.w-2:
                rows.append([])
                used = 0
            rows[-1].append((key, label))
            used += n + 2
        y = self.h - len(rows) - int(self.h >= 21)
        for i, row in enumerate(rows):
            x = (self.w+2-sum(width(k)+width(v)+5 for k,v in row))//2
            for k, v in row:
                self.put(x, y+i, ' '+k+' ', LILAC, 237)
                x += width(k)+3
                self.put(x, y+i, v, MUTED)
                x += width(v)+2
        return y-1

    def render(self, previous=None):
        out = []
        if previous is None or (self.w, self.h) != (previous.w, previous.h):
            previous = None
            out.append('\033[2J')
        last_fg = last_bg = None
        for i,row in enumerate(self.lines):
            old = previous.lines[i] if previous else None
            if row==old:
                continue
            # Stars can change on any row. Only rewrite changed runs, except
            # when double-width characters need their continuation cells repainted.
            diff = old is not None and i not in self.wide and i not in previous.wide
            cursor = None
            for x,cell in enumerate(row):
                if diff and cell==old[x]:
                    continue
                c,fg,bg = cell
                if x!=cursor:
                    out.append(f'\033[{i+1};{x+1}H')
                if bg!=last_bg:
                    out.append(f'\033[38;5;{fg};48;5;{bg}m')
                elif fg!=last_fg:
                    out.append(f'\033[38;5;{fg}m')
                last_fg,last_bg = fg,bg
                out.append(c)
                cursor = x+1
        return ''.join(out)


LOGO = [
'███╗   ██╗██╗ ██████╗ ██╗  ██╗████████╗███████╗██╗  ██╗██╗███████╗████████╗',
'████╗  ██║██║██╔════╝ ██║  ██║╚══██╔══╝██╔════╝██║  ██║██║██╔════╝╚══██╔══╝',
'██╔██╗ ██║██║██║  ███╗███████║   ██║   ███████╗███████║██║█████╗     ██║   ',
'██║╚██╗██║██║██║   ██║██╔══██║   ██║   ╚════██║██╔══██║██║██╔══╝     ██║   ',
'██║ ╚████║██║╚██████╔╝██║  ██║   ██║   ███████║██║  ██║██║██║        ██║   ',
'╚═╝  ╚═══╝╚═╝ ╚═════╝ ╚═╝  ╚═╝   ╚═╝   ╚══════╝╚═╝  ╚═╝╚═╝╚═╝        ╚═╝   ',
]
SMALL = [
'╔╗╔ ╦ ╔═╗ ╦ ╦ ╔╦╗ ╔═╗ ╦ ╦ ╦ ╔═╗ ╔╦╗',
'║║║ ║ ║ ╦ ╠═╣  ║  ╚═╗ ╠═╣ ║ ╠╣   ║ ',
'╝╚╝ ╩ ╚═╝ ╩ ╩  ╩  ╚═╝ ╩ ╩ ╩ ╚    ╩ ',
]


FPS = 30
