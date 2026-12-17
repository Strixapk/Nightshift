"""Check the artwork and drive the actual input loop through a disposable PTY."""
import fcntl
from copy import copy
import os
import pty
import select
import shutil
import struct
import subprocess
import sys
import tempfile
import termios
import time
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from motion import BOOT_SECONDS, SWITCH_SECONDS, Pulse, Transition, compose
from nightshift import App
from quiz import ROOT
from screen import Screen, width


class MotionTests(TestCase):
    @patch('nightshift.save')
    @patch('nightshift.load',return_value={})
    @patch('frq.load',return_value={})
    @patch('frq.save')
    def test_actions(self,*mocks):
        app = App()
        def act(key,expected):
            action = Pulse.action(app,key)
            self.assertTrue(app.handle(key))
            pulse = Pulse.after(app,action,0)
            self.assertEqual(pulse.kind,expected)
            for dims in ((40,14),(88,30),(152,50)):
                base = app.draw(*dims)
                active = app.draw(*dims)
                pulse.draw(active,app,pulse.duration*.4)
                if dims==(88,30):
                    self.assertNotEqual(active.lines,base.lines)
                final = app.draw(*dims)
                pulse.draw(final,app,pulse.end)
                self.assertEqual(final.lines,base.lines)

        act('down','select')
        act('up','select')
        act('enter','open')
        act(' ','flag')
        for key in ('down','up','j','k'):
            before = app.choice
            action = Pulse.action(app,key)
            app.handle(key)
            self.assertNotEqual(before,app.choice)
            self.assertIsNone(Pulse.after(app,action,0))
        act('c','correct')
        act('enter','open')
        act('b','miss')
        act('esc','back')
        app.handle('f')
        act('enter','open')
        act('enter','open')
        for key in ('A','B','π'):
            act(key,'type')
        self.assertEqual(app.practice.editor.text,'ABπ')
        act('tab','open')
        act('down','scroll')
        act('esc','back')

    def test_repeat_preserves_phase(self):
        app = App()
        pulse = Pulse.after(app,'select',0,key='down')
        for now in (.05,.08,.10,.12,.13):
            before = (now-pulse.start)/pulse.duration
            end = pulse.end
            self.assertIs(Pulse.after(app,'select',now,pulse,'down'),pulse)
            self.assertAlmostEqual((now-pulse.start)/pulse.duration,before)
            self.assertLessEqual(pulse.end,end)
        self.assertEqual(pulse.speed,2.5)
        self.assertLess(pulse.end,.2)
        self.assertIsNot(Pulse.after(app,'select',.14,pulse,'up'),pulse)
        held = Pulse.after(app,'select',.22,pulse,'down')
        self.assertIsNot(held,pulse)
        self.assertEqual(held.speed,2.5)
        self.assertEqual(Pulse.after(app,'select',.65,held,'down').speed,1)
        switch = Transition(0,copy(app))
        app.handle('f')
        before = switch.draw(app,(88,30),.18,5)
        switch.accelerate(.18)
        self.assertEqual(before.lines,switch.draw(app,(88,30),.18,5).lines)
        self.assertLess(switch.end,SWITCH_SECONDS)

    @patch('nightshift.save')
    @patch('nightshift.load',return_value={})
    @patch('frq.load',return_value={})
    def test_outlines(self,*mocks):
        app = App()
        def check(dims):
            s = app.draw(*dims)
            x = app.x
            for y,row in enumerate(s.lines):
                if row[x][2] in (235,60,23,52,22):
                    self.assertEqual(row[x-1][0],'│')
                    self.assertEqual(row[x+app.w][0],'│')
            if dims[0]>40:
                self.assertIn('╭',s.render())
                self.assertIn('╯',s.render())
        for key in (None,'enter','b','esc','f','enter','enter'):
            if key:
                app.handle(key)
            for dims in ((40,14),(88,30),(154,52)):
                check(dims)

    def test_flight(self):
        app = App()
        flight = Transition(10)
        self.assertEqual(flight.end,13)
        frames = [flight.draw(app,(80,24),t,(t-10)*30) for t in (10,11,12,13)]
        self.assertIn('▶',frames[1].render())
        self.assertEqual(len(set(s.render() for s in frames)),4)
        self.assertEqual(frames[-1].lines,app.draw(80,24,90).lines)

    def test_sky_updates(self):
        app = App()
        for written in (False, True):
            if written:
                app.handle('f')
            first = app.draw(148,48,0)
            later = app.draw(148,48,8)
            _,end = first.sky
            self.assertNotEqual(first.lines[end:],later.lines[end:])
            delta = later.render(first)
            self.assertTrue(delta)
            self.assertLess(len(delta),len(later.render()))
            self.assertEqual(later.render(later),'')
            self.assertEqual(app.draw(148,48,0).lines,first.lines)

    def test_tabs(self):
        app = App()
        app.handle('down')
        choice = app.index
        saturn = app.draw(88,30)
        app.handle('tab')
        self.assertEqual(app.index,0)
        eclipse = app.draw(88,30)
        self.assertIn('FRQ LIBRARY',eclipse.render())
        self.assertNotEqual(saturn.lines[:12],eclipse.lines[:12])
        self.assertNotEqual(eclipse.lines,app.draw(88,30,38).lines)
        app.handle(' ')
        self.assertEqual(app.draw(88,30,45).lines,app.draw(88,30,66).lines)
        app.handle('down')
        app.handle('f')
        self.assertEqual(app.index,choice)
        app.handle('f')
        self.assertEqual(app.index,1)

    def test_full_screen_slide(self):
        app = App()
        home = app.draw(88,30)
        app.handle('f')
        frq = app.draw(88,30)
        for old,new,written in ((home,frq,True),(frq,home,False)):
            middle = compose(new,old,.5,written)
            left,right = (old,new) if written else (new,old)
            for y in (1,home.focus,home.h-2):
                self.assertEqual(middle.lines[y],left.lines[y][44:]+right.lines[y][:44])

    def test_frame_sizes_and_boundaries(self):
        app = App()
        for size in [(40,14),(80,24),(200,60)]:
            home = app.draw(*size)
            for source in (None,copy(app)):
                transition = Transition(0,source)
                for dims in (size,(30,9),(91,26),size):
                    view = transition.draw(app,dims,.22,6)
                    self.assertEqual(len(view.lines),dims[1])
                    self.assertTrue(all(len(row)==dims[0] for row in view.lines))
                self.assertEqual(transition.draw(app,size,transition.end,0).lines,home.lines)
        old,new = Screen(60,14),Screen(60,14)
        old.put(0,5,'星'*30)
        new.put(1,5,'月'*29)
        for i in range(101):
            for forward in (True,False):
                frame = compose(new,old,i/100,forward)
                self.assertEqual(width(''.join(c[0] for c in frame.lines[5])),60)

    def test_both_scenes_remain_live_during_slide(self):
        app = App()
        for dims in ((80,24),(133,41)):
            source = copy(app)
            slide = Transition(0,source)
            app.handle('tab')
            for tick in (0,8,13):
                result = slide.draw(app,dims,slide.duration*.5,tick)
                expected = compose(app.draw(*dims,tick),source.draw(*dims,tick),.5,app.written)
                self.assertEqual(result.lines,expected.lines)
                if tick:
                    for start,end in ((0,dims[0]//2),(dims[0]//2,dims[0])):
                        self.assertTrue(any(a[start:end]!=b[start:end]
                                            for a,b in zip(result.lines,previous.lines)))
                previous = result

    @patch('nightshift.save')
    @patch('nightshift.load',return_value={})
    @patch('frq.load',return_value={})
    @patch('frq.save')
    def test_sky_on_study_pages(self,*mocks):
        app = App()
        def check():
            for dims in ((40,14),(80,24),(137,43)):
                with patch('nightshift.stars') as sky:
                    base = app.draw(*dims,0)
                    sky.assert_called_once()
                first = app.draw(*dims,0)
                later = app.draw(*dims,60)
                self.assertNotEqual(first.lines,later.lines,(app.page, app.practice.mode,dims))
                self.assertNotEqual(first.lines,base.lines,(app.page, app.practice.mode,dims))
                for y,row in enumerate(base.lines):
                    for x,cell in enumerate(row):
                        if cell[0]!=' ' or cell[2]!=233:
                            self.assertEqual(cell,first.lines[y][x])
        for key in ('i','esc','p','esc','enter','a','esc','f','enter','enter','tab'):
            app.handle(key)
            check()
        for key in ('esc','esc','esc','f','enter'):
            app.handle(key)
        for page in ('confirm','done'):
            app.page=page
            check()

    def test_keys_during_animation(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        for module in ROOT.glob('*.py'):
            shutil.copy(module,root)
        for name in ('frqs','quizzes'):
            shutil.copytree(ROOT/name,root/name)
        for name in ('FRQ Prompt.txt','Prompt.txt'):
            shutil.copy(ROOT/name,root)
        master,slave = pty.openpty()
        self.addCleanup(os.close,slave)
        self.addCleanup(os.close,master)

        def resize(cols,rows):
            fcntl.ioctl(slave,termios.TIOCSWINSZ,struct.pack('HHHH',rows,cols,0,0))

        def read(seconds,until=None):
            out = bytearray()
            end = time.monotonic()+seconds
            while time.monotonic()<end:
                if select.select([master],[],[],.015)[0]:
                    out.extend(os.read(master,65536))
                    if until and until in out:
                        break
            if until:
                self.assertIn(until,out[-65536:])
            return out

        resize(80,24)
        command = 'import nightshift, frq; frq.Grader = None; nightshift.run(nightshift.App())'
        proc = subprocess.Popen([sys.executable,'-B','-c',command],cwd=root,
                                stdin=slave,stdout=slave,stderr=slave)
        self.addCleanup(proc.wait,2)
        self.addCleanup(proc.kill)
        opening = read(3,b'[?2004h')
        self.assertNotIn(b'[9;1t',opening)
        self.assertNotIn(b'[10;1t',opening)
        burst = b'f\r\t\x07\x1b[Aqis'
        os.write(master,burst)
        resize(100,34)
        self.assertIn(b'QUIZ LIBRARY',read(BOOT_SECONDS+.25))
        os.write(master,b'f'+burst)
        read(.08)
        resize(32,10)
        read(.08)
        resize(65,22)
        for _ in range(int((SWITCH_SECONDS+.25)/.045)):
            os.write(master,b'f\r')
            read(.045)
        read(.25)
        os.write(master,b'p')
        read(1,b'FRQ prompt')
        os.write(master,b'\x1b')
        read(1,b'FRQ LIBRARY')
        os.write(master,b'\t\x1b[200~')
        read(SWITCH_SECONDS+.2)
        os.write(master,burst+b'\x1b[201~p')
        read(1,b'Quiz prompt')
        os.write(master,b'qq')
        read(1,b'[?1049l')
        self.assertEqual(proc.wait(2),0)
        self.assertFalse(list(root.glob('.*progress.json')))
