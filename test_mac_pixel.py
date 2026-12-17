from unittest import TestCase
from unittest.mock import patch
from mac_pixel import Player
from test_frq import REPORT, SAMPLE
from quiz import parse


class PixelTests(TestCase):
    def setUp(self):
        for name in ('nightshift.load','frq.load','nightshift.save','frq.save'):
            stub = patch(name,return_value={})
            stub.start()
            self.addCleanup(stub.stop)
        self.p = Player()
        self.addCleanup(self.p.close)
        self.p.frame(112,38,0)

    def key(self,key,t):
        return self.p.input('key',key,False,t)

    def test_motion(self):
        for i in range(1,181):
            frame=self.p.frame(80,24,i/60)
            if i<=9:
                self.assertFalse(frame[0][1])
                self.assertEqual(frame[0][2][17],1)
            elif i>11:
                self.assertTrue(frame[0][1])
        self.assertTrue(any(x!=round(x) for x,y,*rest in frame[0][1]))
        self.key('tab',3.1)
        first=self.p.frame(112,38,3.21)
        self.assertEqual(len(first),1)
        self.assertEqual(first[0][0],0)
        self.assertLess(first[0][2][5],1)
        self.key('enter',3.22)
        self.key('tab',3.23)
        self.p.frame(40,14,3.3)
        self.p.frame(80,24,4)
        self.assertTrue(self.p.app.written)
        self.assertEqual(self.p.app.page,'home')

    def test_inspect_and_library_controls(self):
        large=self.p.frame(112,38,3)[0]
        self.assertEqual([c for x,y,c,*_ in large[1] if c.isalpha() or c=='?'],list('?NIGHTSHIFT'))
        self.assertEqual({t[-2] for t in self.p.targets},{'help','burst'})
        self.key('enter',3.05)
        self.assertEqual(self.p.app.page,'home')
        self.key('down',3.1)
        mid=self.p.frame(112,38,3.38)[0]
        small=self.p.frame(112,38,3.8)[0]
        for field in (2,3):
            self.assertGreater(large[2][field],mid[2][field])
            self.assertGreater(mid[2][field],small[2][field])
        self.assertTrue(any(t[-2]=='deck' for t in self.p.targets))
        self.key('-',4)
        back=self.p.frame(112,38,4.7)[0]
        self.assertEqual(back[2][3],large[2][3])
        self.assertFalse(self.p.selecting)
        self.key('up',5)
        self.p.frame(112,38,5.7)
        self.key('enter',5.8)
        self.key('-',5.9)
        self.assertEqual(self.p.app.page,'quiz')
        self.assertTrue(self.p.selecting)

    @patch('mac_bursts.random.random',return_value=.2)
    def test_stale_display_timestamp_after_spam(self,roll):
        import math
        from mac_bursts import LIMIT
        self.p.frame(112,38,3)
        for i in range(LIMIT):
            self.key('f',4+i*.04)
        self.assertEqual(self.p.disaster.kind,'asteroid')
        for dt in (-.018,0,.015,.3,.75,1,1.8,2.1,2.85,3.28):
            page=self.p.frame(112,38,self.p.disaster.start+dt)[0]
            for x,y,*_ in page[1]+page[2][7]:
                self.assertTrue(math.isfinite(x) and math.isfinite(y))

    def test_quiz(self):
        self.key('enter',1)
        self.assertEqual(self.p.app.page,'home')
        self.p.frame(80,24,3)
        self.key('down',3.1)
        self.p.frame(80,24,3.8)
        for i,key in enumerate(('enter','down','a','enter','esc')):
            self.key(key,4+i)
            self.p.frame(80,24,4.1+i)
        self.assertEqual(len(self.p.app.round.picks),1)

    @patch('frq.Grader')
    def test_editor(self,grader):
        self.p.frame(80,24,3)
        self.p.app.practice.open(parse(SAMPLE))
        self.key('enter',4)
        self.p.input('paste','42\r\nπ',False,4.1)
        self.assertEqual(self.p.app.practice.editor.text,'42\nπ')
        self.key('submit',5)
        grader.return_value.started=5
        grader.return_value.poll.side_effect=[None,REPORT]
        self.p.frame(80,24,5.1)
        self.p.frame(80,24,5.2)
        self.assertEqual(self.p.app.practice.mode,'report')

    def target(self,action,item=0):
        return next(i for i,rect in enumerate(self.p.targets)
                    if rect[-2:]==(action,item))

    def test_clicks_and_keyboard_share_state(self):
        self.p.frame(112,38,3.2)
        self.key('up',3.21)
        self.p.frame(112,38,3.81)
        index=self.target('deck')
        self.p.click(index,3.82)
        self.assertEqual(self.p.app.page,'quiz')
        self.p.click(index,3.83)
        self.assertFalse(self.p.app.round.feedback)
        self.p.frame(80,24,3.84)
        self.p.click(self.target('choice',1),3.85)
        self.assertEqual(self.p.app.choice,1)
        self.assertFalse(self.p.app.round.picks)
        self.assertIsNone(self.p.pulse)
        self.key('enter',3.86)
        self.assertEqual(self.p.app.round.picks,[1])
        self.p.frame(80,24,3.9)
        self.assertNotIn('choice',[v[-2] for v in self.p.targets])

    def test_inspect_keys_and_clicks_in_both_views(self):
        self.p.frame(112,38,3)
        for key,sign,start in (('left',-1,4),('right',1,8)):
            self.key(key,start)
            self.assertEqual(self.p.transition.direction,sign)
            self.assertEqual(self.p.app.written,sign<0)
            self.p.frame(112,38,start+1)
            self.key('f',start+1.1)
            self.assertEqual(self.p.charge,1)
            self.assertEqual(self.p.arrow_taps,0)
            self.p.input('key','f',True,start+1.12)
            self.assertEqual(self.p.charge,1)
            self.p.frame(112,38,start+1.2)
            index=next(i for i,v in enumerate(self.p.targets) if v[-2]=='burst')
            self.p.click(index,start+1.25)
            self.assertEqual(self.p.charge,2)
            self.assertEqual(self.p.app.written,sign<0)
            self.assertEqual(self.p.selecting,sign>0)
            if sign<0:
                self.key('down',start+1.5)
                self.p.frame(112,38,start+2.5)

    def test_sky_swirl_tracks_the_pressed_arrow(self):
        from mac_pixel import event,Teleport
        self.p.frame(112,38,3)
        app=self.p.app
        for sign in (-1,1):
            old=app.draw(112,38,90)
            app.handle('tab')
            new=app.draw(112,38,90)
            app.handle('tab')
            cx,cy=old.orbit[:2]
            old.dust=new.dust=[(cx,cy-4,'+',189,0,.7)]
            x=event(new,.35,old,sign)[1][0][0]
            self.assertGreater(sign*(x-cx),0)
            warp=Teleport(0,7,sign)
            self.assertGreater(sign*warp.stops[1][0],0)
            x=warp.page(old,.45)[1][0][0]
            self.assertGreater(sign*(x-cx),0)
        for i in range(8):
            self.key('right' if i<7 else 'left',4+i*.06)
        self.assertEqual(self.p.teleport.direction,-1)

    def test_disaster_letters_and_recovery(self):
        from mac_bursts import Disaster,wordmark
        app=self.p.app
        for kind in ('rupture','asteroid','supernova','flare','disruption','merger'):
            if kind=='flare':
                app.handle('tab')
            shot=Disaster(0,kind)
            for seed in (31,32):
                shot.seed=seed
                def page(age):
                    return shot.page(app.draw(112,38,120+age*30),age)[1]
                title=wordmark(app.draw(112,38,120))
                self.assertTrue(all(letter in page(0) for letter in title))
                age=.77 if app.written else .35 if kind=='rupture' else .54 if kind=='asteroid' else .99
                frame=page(age)
                self.assertEqual(frame,page(age))
                letters=[c for c in frame if len(c)==8]
                self.assertTrue(letters,(kind,seed))
                self.assertTrue(all(0<=c[5]<=1 and 1<=c[7]<=3 for c in letters))
                self.assertFalse(page(1.82))
                self.assertEqual(page(3.5)[-10:],title)

    def test_fast_arrows_teleport_and_replay_once(self):
        from mac_pixel import Teleport
        self.p.frame(112,38,3)
        self.key('down',3.1)
        self.p.frame(112,38,3.7)
        for i in range(Teleport.taps):
            self.assertIsNone(self.p.teleport)
            t=4+i*.09
            self.key('right',t)
            self.p.frame(112,38,t+.01)
        warp=self.p.teleport
        self.assertIsNotNone(warp)
        app=self.p.app
        state=app.written,app.index,dict(app.picks),dict(app.data)
        worlds=[]
        for i,beat in enumerate(warp.beats[:-1]):
            now=warp.start+beat
            self.key(('f','enter','tab','down','right','?','w')[i],now)
            page=self.p.frame(40 if i%2 else 112,14 if i%2 else 38,now)[0]
            worlds.append(page[2][0])
            self.assertFalse(self.p.targets)
            self.assertFalse(page[2][11])
        self.assertTrue(all(a!=b for a,b in zip(worlds,worlds[1:])))
        blank=self.p.frame(112,38,warp.end)[0]
        self.assertFalse(blank[1])
        self.assertEqual(blank[2][17],1)
        self.assertIsNone(self.p.teleport)
        for i in range(10):
            self.key('right',warp.end+.02*i)
        self.assertTrue(self.p.frame(112,38,warp.end+.5)[0][1])
        self.p.frame(112,38,warp.end+3.01)
        self.assertIsNone(self.p.transition)
        self.assertIsNone(self.p.teleport)
        self.assertFalse(self.p.selecting)
        self.assertEqual({v[-2] for v in self.p.targets},{'burst','help'})
        self.assertEqual((app.written,app.index,app.picks,app.data),state)

    def test_teleport_guard_and_cancel(self):
        self.p.frame(112,38,3)
        for i in range(15):
            self.p.input('key','right',i!=0,4+i*.05)
            self.p.frame(112,38,4+i*.05)
        self.assertIsNone(self.p.teleport)
        for i in range(15):
            self.key('tab',6+i*.12)
            self.p.frame(112,38,6+i*.12)
        self.assertIsNone(self.p.teleport)
        for i in range(10):
            self.p.frame(112,38,9+i*.6)
            self.key('right',9+i*.6)
        self.assertIsNone(self.p.teleport)
        for start in (16,19):
            self.p.frame(112,38,start)
            for i in range(8):
                self.key('right',start+.04*i)
            self.assertIsNotNone(self.p.teleport)
            if start==16:
                self.key('esc',start+.6)
            self.p.frame(112,38,start+.7,start==19)
            self.assertIsNone(self.p.teleport)
            self.assertTrue(self.p.targets)
        for i in range(12):
            self.key('right',20+i*.08)
        self.assertIsNone(self.p.teleport)
        self.p.app.practice.open(parse(SAMPLE))
        self.key('enter',22)
        for i in range(10):
            self.key('f',23+.06*i)
        self.assertEqual(self.p.app.practice.editor.text,'f'*10)

    def test_study_pace_keeps_inspect_timing(self):
        self.p.frame(112,38,3)
        self.assertEqual(self.p.help_duration(),.56)
        self.key('right',4)
        normal=self.p.transition.duration
        self.p.frame(112,38,5)
        self.key('down',5)
        self.p.frame(112,38,5.51)
        self.assertEqual(self.p.app.reveal,1)
        self.assertAlmostEqual(self.p.help_duration(),.56*.88)
        self.key('tab',6)
        self.assertAlmostEqual(self.p.transition.duration,normal*.88)
        self.p.frame(112,38,6.5)
        self.key('down',7)
        self.assertLessEqual(self.p.pulse.duration,.10)

    def test_frozen_sky_and_replay(self):
        self.p.frame(112,38,3.2)
        self.key(' ',3.3)
        first=self.p.frame(112,38,4)
        self.assertEqual(first,self.p.frame(112,38,5))
        self.key(' ',5.1)
        self.p.frame(112,38,5.2)
        self.p.replay(5.3)
        self.key('enter',5.4)
        self.p.frame(112,38,6)
        self.assertFalse(self.p.targets)
        self.assertEqual(self.p.app.page,'home')
        self.p.frame(112,38,8.31)
        self.assertTrue(self.p.targets)

    def test_reduced_motion_and_guard(self):
        self.p.frame(80,24,.1,True)
        self.assertIsNone(self.p.transition)
        self.p.replay(.2)
        self.assertIsNone(self.p.transition)
        self.key('tab',.3)
        first=self.p.frame(80,24,.4,True)
        self.assertEqual(len(first),1)
        self.assertEqual(first,self.p.frame(80,24,1,True))
        self.assertTrue(self.p.app.written)
        self.assertIsNone(self.p.pulse)

    def test_tab_guard_and_geometry(self):
        self.p.warm(112,38)
        self.p.frame(112,38,3.1)
        self.key('down',3.11)
        self.p.frame(112,38,3.8)
        self.p.click(self.target('tab'),4.2)
        left=self.p.frame(112,38,4.3)[0]
        self.assertFalse(self.p.targets)
        self.p.click(0,4.3100000000000005)
        right=self.p.frame(112,38,4.62)[0]
        for page in (left,right):
            scene=page[2]
            self.assertEqual(len(scene),19)
            self.assertEqual(len(scene[12])%32,0)
            self.assertGreater(len(scene[12]),0)
            self.assertFalse(scene[15])
        self.assertNotEqual(left[2][12],right[2][12])
        self.assertEqual(self.p.app.page,'home')
        self.p.frame(40,14,5.0)
        self.p.click(self.target('deck'),5.1)
        self.assertEqual(self.p.app.practice.mode,'list')
        self.p.frame(112,38,5.4)
        self.p.click(self.target('question'),5.5)
        self.assertTrue(self.p.app.writing)
        self.p.frame(112,38,5.6)
        self.assertNotIn('submit',[v[-2] for v in self.p.targets])

    def test_help(self):
        self.p.frame(112,38,3)
        self.key('?',4)
        self.assertTrue(self.p.help_open)
        self.p.frame(40,14,4.1)
        self.key('esc',5)
        self.assertFalse(self.p.help_open)
        self.p.app.practice.open(parse(SAMPLE))
        self.key('enter',6)
        self.key('?',7)
        self.assertEqual(self.p.app.practice.editor.text,'?')

    def test_visible_targets_and_scroll(self):
        self.p.frame(112,38,3.2)
        a=self.p.app
        a.decks=a.decks*7
        a.index=8
        self.key('down',3.21)
        self.p.frame(40,14,3.82)
        self.p.click(self.target('deck',8),3.9)
        self.assertEqual(a.index,8)
        for size in ((40,14),(80,24),(112,38),(148,48)):
            for i in range(4):
                self.key('down',4+i)
                self.p.frame(*size,4.1+i)
                self.assertIsNone(self.p.pulse)
                for x,y,w,h,action,index in self.p.targets:
                    if action=='choice':
                        self.assertGreaterEqual(y,0)
                        self.assertLessEqual(y+h,size[1])
                        self.assertIn(index,range(4))

    def test_editor_geometry_and_typing(self):
        self.p.frame(112,38,3)
        a=self.p.app
        a.practice.open(parse(SAMPLE))
        self.key('enter',4)
        self.p.input('paste','e\u0301π 星 ⭐\n'*10,False,4.1)
        for i,(cols,rows) in enumerate(((40,14),(41,15),(60,20),(80,24),(112,38))):
            self.key('x',5+i)
            _,commands,scene=self.p.frame(cols,rows,5.1+i)[0]
            fields=[item for item in scene[6] if item[5]>0]
            self.assertEqual(len(fields),1)
            self.assertGreater(fields[0][3],0)
            self.assertTrue(any(bg==121 for _,_,_,_,bg,_ in commands))
        self.assertTrue(a.practice.editor.text.endswith('xxxxx'))

    def test_camera_margin_matches_a_larger_view_of_the_same_sky(self):
        from mac_pixel import Canvas
        def points(view,commands):
            return [(round(x-(view.w-1)/2,7),round(y-(view.h-1)/2,7),
                     ch,ink,round(alpha,7)) for x,y,ch,ink,bg,alpha in commands]
        for cols,rows in ((40,14),(113,39),(172,54)):
            small=Canvas(cols,rows)
            wide=Canvas(cols*2,rows*2)
            for seconds in (0,3.41,3.43,128.71):
                small.time=wide.time=seconds
                live=points(small,small.sky_stars())
                larger=points(wide,wide.sky_stars())
                for zoom in (1,.925,.84,.79,.72):
                    combined=live+points(small,small.sky_margin(zoom))
                    expected={p for p in larger if abs(p[0])<=cols/(2*zoom)+2
                              and abs(p[1])<=rows/(2*zoom)+1}
                    self.assertEqual(set(combined),expected)
                    self.assertEqual(len(combined),len(expected))

    def test_disaster_zoom_fills_all_four_new_edges(self):
        from mac_bursts import Disaster
        app=self.p.app
        w,h=160,60
        for kind in ('supernova','flare','disruption','merger'):
            if kind!='supernova' and not app.written:
                app.handle('tab')
            shot=Disaster(0,kind)
            shot.seed=761
            for age in (.48,.57,.64):
                view=app.draw(w,h,120+age*30)
                _,commands,scene=shot.page(view,age)
                zoom=scene[18]
                self.assertLess(zoom,1)
                # Ignore the planet, debris and UI. Count only star glyphs
                # inside the actual post-zoom viewport and outside its old crop.
                edges=set()
                for x,y,ch,ink,_,alpha,*_ in commands:
                    if ch not in '.·+' or ink not in (104,147,189) or alpha<.1:
                        continue
                    u,v=(x+.5)/w-.5,(y+.5)/h-.5
                    if max(abs(u),abs(v))*zoom>=.5:
                        continue
                    if abs(u)>.5:
                        edges.add('left' if u<0 else 'right')
                    if abs(v)>.5:
                        edges.add('top' if v<0 else 'bottom')
                self.assertEqual(edges,{'top','bottom','left','right'},(kind,age))

    def test_continuous_sky_in_both_directions(self):
        from mac_pixel import event
        from copy import copy
        self.p.frame(112,38,3)
        first=self.p.app
        second=copy(first)
        second.handle('tab')
        for cols,rows in ((40,14),(80,24),(142,48)):
            mcq=first.draw(cols,rows,150)
            frq=second.draw(cols,rows,150)
            for before,after in ((mcq,frq),(frq,mcq)):
                # Use fresh pages so the test samples the same instant.
                for step in range(34):
                    source=before.app.draw(cols,rows,150+step/2)
                    target=after.app.draw(cols,rows,150+step/2)
                    _,commands,_=event(target,step/33,source)
                    stars=[(x,y) for x,y,c,f,b,a in commands
                           if c in '.·+' and a>.08 and (x<cols*.25 or x>cols*.75)]
                    self.assertTrue(stars)
                    if step:
                        self.assertNotEqual(stars,previous)
                    previous=stars

    def test_title_types_above_empty_space_then_stays(self):
        from mac_bursts import big_bang, wordmark
        for cols,rows in ((40,14),(80,24),(142,48)):
            view=self.p.app.draw(cols,rows,90)
            title=wordmark(view)
            self.assertLess(view.title_row,view.orbit[1]-view.orbit[2]/2)
            self.assertEqual(''.join(c for x,y,c,*_ in title),'NIGHTSHIFT')
            _,typed,scene=big_bang(view,.48)
            self.assertEqual(scene[5],0)
            self.assertEqual(typed[-1][2],'_')
            self.assertEqual(typed[:-1],title[:9])
            for t in (.57,.83,1):
                self.assertEqual(big_bang(view,t)[1][-10:],title)
            self.assertEqual(big_bang(view,.17,3),big_bang(view,.17,3))
            self.assertNotEqual(big_bang(view,.17,3)[1],big_bang(view,.17,4)[1])

    def test_library_clearance_and_footer(self):
        self.p.frame(112,38,3)
        self.key('down',3.1)
        self.p.frame(112,38,3.8)
        app=self.p.app
        for written in (False,True):
            if app.written!=written:
                app.handle('tab')
            app.decks=app.decks*5
            for w,h in ((40,14),(80,24),(112,38),(142,48)):
                canvas=app.draw(w,h,120)
                _,cy,r,_=canvas.orbit
                tabs=next(t for t in canvas.targets if t[-2]=='tab')
                self.assertGreater(tabs[1],cy+r/2)
                if h>=38:
                    self.assertGreaterEqual(tabs[1]-cy-r/2,3)
                for _,y,_,_,action,_ in canvas.targets:
                    if action=='deck':
                        self.assertLess(y+.4,canvas.footer)

    def test_switch_pulls_letters_in_before_they_disappear(self):
        from mac_pixel import event
        self.p.frame(112,38,3)
        app=self.p.app
        def title(t):
            old=app.draw(112,38,90)
            app.handle('tab')
            new=app.draw(112,38,90)
            app.handle('tab')
            return [(x,y,a) for x,y,c,_,_,a in event(new,t,old)[1] if c.isalpha()]
        first=title(0)
        moving=title(.32)
        self.assertEqual(len(moving),10)
        self.assertGreater(moving[4][1],moving[0][1])
        self.assertGreater(moving[0][0],first[0][0])
        self.assertTrue(all(a==0 for x,y,a in title(.5)))
        settled=title(1)
        app.handle('tab')
        target=app.draw(112,38,90)
        self.assertEqual([(x,target.title_row,a) for x,y,a in first],settled)

    def test_frq_events_and_seeded_return(self):
        import struct
        from mac_bursts import Disaster, LIMIT
        self.p.frame(112,38,3)
        self.key('tab',4)
        self.p.frame(112,38,5)
        returns=[]
        for i,(kind,roll) in enumerate((('flare',.75),('disruption',.12),('merger',.04))):
            for j in range(LIMIT):
                t=6+i*7+j*.041
                with patch('mac_bursts.random.random',return_value=roll):
                    self.key('f',t)
            self.assertEqual(self.p.disaster.kind,kind)
            self.p.disaster.seed=10+i
            for age in (.3,.74,1.19):
                _,cmd,scene=self.p.frame(112,38,t+age)[0]
                self.assertTrue(cmd)
                self.assertEqual(struct.unpack('=8f',scene[12][-32:])[2:4],(11,i+1))
                self.assertFalse(self.p.targets)
            self.assertFalse(self.p.frame(112,38,t+1.82)[0][1])
            back=self.p.frame(112,38,t+3)[0]
            self.assertEqual(struct.unpack('=8f',back[2][12][-32:])[2],10)
            self.assertEqual(back,self.p.frame(112,38,t+3)[0])
            returns.append(back[1])
            self.p.frame(112,38,t+Disaster.duration+.02)
            self.assertTrue(self.p.app.written)
            self.assertTrue(self.p.targets)
        self.assertNotEqual(returns[0],returns[1])

    def test_summary_clearance_and_actions(self):
        from quiz import Round
        self.p.frame(112,38,3)
        app=self.p.app
        app.deck=app.decks[0][0]
        app.round=Round.start(app.deck)
        app.round.picks=[q.answer for q in app.deck.questions]
        app.page='done'
        for w,h in ((40,14),(52,18),(80,24),(142,48)):
            view=app.draw(w,h,100)
            text=[''.join(c[0] for c in row) for row in view.lines]
            self.assertTrue(any('Perfect round' in line for line in text[:view.footer]))
            self.assertNotIn(('R','Retry'),view.shortcuts)
        app.round.flags.append(0)
        self.assertIn(('R','Retry'),app.draw(112,38,100).shortcuts)

    def test_panels_fit_when_resizing(self):
        self.p.frame(142,48,3)
        self.key('w',4)
        for i in range(5):
            self.key(str(i+1),5+i)
            for w,h in ((40,14),(54,23),(142,48)):
                frame=self.p.frame(w,h,5.5+i)[0]
                self.assertTrue(any(ch=='?' for x,y,ch,*_ in frame[1]))
                self.assertTrue(any(t[-2]=='help' for t in self.p.targets))

    def test_supernova_camera_and_return(self):
        from mac_bursts import Disaster
        self.p.frame(112,38,3)
        view=self.p.app.draw(112,38,90)
        nova=Disaster(4,'supernova')
        zoom=[nova.page(view,4+t)[2][18] for t in (0,.3,.6,.8,1.82)]
        self.assertEqual(zoom[0],1)
        self.assertTrue(zoom[0]>zoom[1]>zoom[2])
        self.assertGreater(zoom[3],zoom[2])
        self.assertEqual(zoom[-1],1)
        for kind in ('asteroid','rupture'):
            self.assertEqual(Disaster(4,kind).page(view,4.6)[2][18],1)

    def test_startup_has_independent_particle_paths(self):
        from mac_bursts import debris
        first=debris(10,'bang')
        self.assertEqual(first,debris(10,'bang'))
        self.assertNotEqual(len(first),len(debris(11,'bang')))
        self.assertGreater(len({round(p[4],2) for p in first}),100)
        self.assertGreater(len({round(p[5],2) for p in first}),40)

    def test_launch_lands_on_live_sky(self):
        from mac_bursts import big_bang
        for cols,rows in ((40,14),(80,24),(142,48)):
            view=self.p.app.draw(cols,rows,90)
            _,commands,scene=big_bang(view,1)
            self.assertEqual(commands,view.commands())
            self.assertEqual(scene[5],1)

    def test_aurora_coverage_and_surface_bounds(self):
        import math, random, struct
        from mac_pixel import Ribbon, projection
        with patch('mac_pixel.random',random.Random(32)):
            poles=[Ribbon(0,1,None).pole for _ in range(200)]
        self.assertTrue(all(abs(math.hypot(*p)-1)<1e-6 and p[2]>0 for p in poles))
        self.assertEqual(len({int((math.atan2(y,x)+math.pi)*4/math.pi)
                              for x,y,z in poles if z<.5}),8)
        self.assertTrue(any(z>.95 for x,y,z in poles))
        for written in (False,True):
            cells=list(struct.iter_unpack('=8f',projection(11,written)))
            self.assertEqual(len(cells),len({(x,y) for x,y,*_ in cells}))
            # The halo comes from the original mesh. No extra lattice
            # outside it, even when several bands overlap.
            from space import _surface
            self.assertEqual({(x,y) for x,y,*_ in cells},
                             {(x*.5,y*.5) for x,y,*_ in _surface(22,written)})
            self.assertFalse(any(k in (4,5) for x,y,k,*_ in cells))

    def test_sparks_launch_along_visible_surface_normals(self):
        import math, random, struct
        from mac_pixel import Canvas, Ribbon, Ember, aurora
        from mac_bursts import Infall
        view=Canvas(112,38)
        view.shift=(.3,-.1)
        view.tilt=.05
        for written in (False,True):
            view.orbit=(56,18,16,written)
            depths=[]
            with patch('mac_pixel.random',random.Random(23)):
                bands=[Ribbon(1,(-1)**i,None,written) for i in range(32)]
            for band in bands:
                self.assertTrue(0<len(band.sources)<=64)
                for x,y,z,delay in band.sources:
                    self.assertGreaterEqual(z,0)
                    self.assertAlmostEqual(x*x+y*y+z*z,1)
                    # The fold field perturbs the small circle by at most .1295.
                    dot=sum(v*n for v,n in zip((x,y,z),band.pole))
                    self.assertLess(abs(dot-math.cos(band.radius)),.13)
                    depths.append(z)
                spark=(Infall if written else Ember)(view,band,0)
                dx=spark.x-56.3
                dy=2*(spark.y-17.9)
                self.assertAlmostEqual(dx*2*spark.vy-dy*spark.vx,0)
                self.assertGreater(dx*spark.vx+dy*2*spark.vy,0)
                self.assertAlmostEqual(math.hypot(dx,dy)/16,math.hypot(*band.sources[0][:2]))
            self.assertGreater(max(depths),.9)
            self.assertLess(min(depths),.1)
            aurora(view,bands[:3],1.3,3)
            records=list(struct.iter_unpack('=8f',view.mesh))
            self.assertEqual([int(v[3]) for v in records if v[2]==13],
                             [len(b.sources) for b in bands[:3]])
            self.assertEqual([v[2] for v in records[-4:]],[8,3,3,3])
            view.mesh=b''

    def test_help_drops_planet_glow_and_sky_mask(self):
        self.p.frame(142,48,3)
        for start in (4,8):
            if start==8:
                self.key('tab',7)
                self.p.frame(142,48,7.6)
            self.p.click(self.target('help'),start)
            _,commands,scene=self.p.frame(142,48,start+.6)[0]
            self.assertEqual((scene[3],scene[5],scene[7],scene[12]),(0,0,[],b''))
            self.assertTrue(any(53<x<89 and 16<y<32 and c in '.·+' and ink in (104,147,189)
                                for x,y,c,ink,_,_ in commands))
            self.assertNotEqual(commands,self.p.frame(142,48,start+.7)[0][1])
            self.key('esc',start+1)
            restored=self.p.frame(142,48,start+1.6)[0][2]
            self.assertGreater(restored[3],0)
            self.assertTrue(restored[12])

    def test_ember_clock_stays_with_its_aurora(self):
        import struct
        self.p.frame(112,38,3)
        self.key('f',4)
        def pole(t, index):
            mesh=self.p.frame(112,38,t)[0][2][12]
            return struct.unpack_from('=8f',mesh,-32*index)
        first=pole(4.2,1)
        self.key('f',4.25)
        older,newer=pole(4.35,2),pole(4.35,1)
        self.assertEqual(first[4],older[4])
        self.assertAlmostEqual(abs(older[5]),.35)
        self.assertAlmostEqual(abs(newer[5]),.10)

    def test_sparks_bounce_on_letters_and_fall_through_spaces(self):
        from mac_pixel import Ember, Ribbon, Canvas
        canvas=Canvas(80,24)
        canvas.orbit=(40,8,7,False)
        canvas.put(39,14,'A B')
        band=Ribbon(0,1,None)
        for col in (39,40,41):
            spark=Ember(canvas,band,0)
            spark.x,spark.y,spark.vx,spark.vy=col,12,0,8
            spark.advance(canvas,spark.start+.28)
            if col==40:
                self.assertGreater(spark.y,14)
            else:
                self.assertLess(spark.y,13.5)
                self.assertLess(spark.vy,0)
                self.assertGreater(spark.hit,spark.start)

    def test_lingering_sparks_are_bounded_and_clear(self):
        self.p.frame(112,38,3)
        for i in range(12):
            t=4+i*.05
            self.key('f',t)
            self.p.frame(112,38,t)
        self.assertEqual(len(self.p.embers),15)
        self.p.frame(112,38,6.4)
        self.assertIsNone(self.p.curtain)
        self.assertTrue(self.p.embers)
        self.p.frame(112,38,7.7)
        self.assertFalse(self.p.embers)
        self.key('f',8)
        self.p.frame(112,38,8.2)
        self.p.frame(112,38,8.3,True)
        self.assertFalse(self.p.embers)

    def test_help_reversal_uses_source_colors_and_guards_input(self):
        from mac_pixel import Canvas, rewrite
        src=Canvas(80,24)
        dst=Canvas(80,24)
        src.put(3,3,'orbit'*6,183)
        src.put(4,4,'ring'*8,215)
        dst.put(5,10,'shortcuts'*6,231)
        for t in (.21,.56):
            commands=rewrite(src,dst,False,t)[1]
            self.assertEqual({c[3] for c in commands if c[-1]>0},{183,215})
        self.p.frame(112,38,3)
        self.key('?',4)
        before=self.p.frame(112,38,4.28)[0][3]
        self.key('esc',4.28)
        self.assertAlmostEqual(self.p.frame(112,38,4.28)[0][3],before)
        self.key('enter',4.32)
        self.assertEqual(self.p.app.page,'home')
        self.assertFalse(self.p.targets)
        self.assertLess(self.p.frame(112,38,4.41)[0][3],before)
        self.assertEqual(len(self.p.frame(112,38,4.6)[0]),3)
        self.assertTrue(self.p.targets)

    def test_frq_spray_starts_clear_of_disk_and_skips_free_embers(self):
        import math
        self.p.frame(112,38,3)
        self.key('tab',4)
        self.p.frame(112,38,5)
        for i in range(20):
            t=6+i*.06
            self.key('f',t)
            self.p.frame(112,38,t+.04)
            band=self.p.curtain[-1]
            self.assertTrue(band.sources)
            for x,y,z,delay in band.sources:
                center=.072*x+.085*(1-x*x)
                self.assertGreater(abs(y-center),1.8*(.21-.042*abs(x)))
                self.assertFalse(.70<math.hypot(x,y)<.94)
            self.assertFalse(self.p.embers)

    @patch('mac_bursts.random.random',side_effect=[.01,.2,.7])
    def test_burst_charge_clicks_reset_and_disaster_cycle(self,roll):
        from mac_bursts import LIMIT, Disaster
        self.p.frame(112,38,3)
        self.p.click(self.target('burst'),4)
        self.assertEqual(self.p.charge,1)
        self.key('f',5.1)
        self.assertEqual(self.p.charge,1)
        selected=self.p.app.index
        seen=set()
        for step in range(3):
            start=7+step*6
            for i in range(LIMIT):
                now=start+i*.06
                self.key('f',now)
                self.p.frame(112,38,now+.01)
            seen.add(self.p.disaster.kind)
            self.assertFalse(self.p.targets)
            self.key('tab',now+.12)
            self.key('enter',now+.2)
            self.assertFalse(self.p.app.written)
            self.assertEqual(self.p.app.page,'home')
            self.assertEqual(self.p.app.index,selected)
            for age in (.42,.76,1.04):
                self.assertTrue(self.p.frame(112,38,now+age)[0][1])
            blank=self.p.frame(112,38,now+1.82)[0]
            self.assertFalse(blank[1])
            self.assertEqual(blank[2][5],0)
            typing=self.p.frame(112,38,now+2.19)[0]
            self.assertEqual(typing[2][5],0)
            self.assertEqual(''.join(v[2] for v in typing[1]),'NIGHTS_')
            back=self.p.frame(112,38,now+2.98)[0]
            self.assertEqual(''.join(v[2] for v in back[1][-10:]),'NIGHTSHIFT')
            self.assertTrue(0<back[2][5]<1)
            self.p.frame(112,38,now+Disaster.duration+.02)
            self.assertIsNone(self.p.disaster)
            self.assertTrue(self.p.targets)
        self.assertEqual(seen,{'rupture','asteroid','supernova'})

    def test_disaster_escape_and_reduced_motion(self):
        from mac_bursts import LIMIT
        self.p.frame(112,38,3)
        for i in range(LIMIT):
            self.key('f',4+i*.04)
        self.assertIsNotNone(self.p.disaster)
        self.key('esc',5.5)
        self.assertIsNone(self.p.disaster)
        self.p.frame(112,38,6,True)
        self.assertNotIn('burst',[v[-2] for v in self.p.targets])
        for i in range(LIMIT):
            self.key('f',7+i*.04)
        self.assertEqual(self.p.charge,0)

    def test_meteor_strikes_quickly_and_wake_persists(self):
        from mac_bursts import Disaster
        shot=Disaster(0,'asteroid')
        self.assertLess(shot.impact_time,.3)
        def page(t):
            return shot.page(self.p.app.draw(112,38,t*30),t)
        self.assertTrue(any(c[2]=='@' for c in page(.2)[1]))
        _,dust,scene=page(.29)
        self.assertFalse(any(c[2]=='@' for c in dust))
        self.assertTrue(any(c[3]==231 and c[4]>.4 for c in scene[7]))

    def test_retirement_is_continuous_and_does_not_restart(self):
        from mac_pixel import Ribbon
        for written in (False,True):
            band=Ribbon(0,1,None,written)
            before=band.strength(.25)
            band.retire(.25,0)
            self.assertEqual(before,band.strength(.25))
            end=band.end
            band.retire(.3,0)
            self.assertEqual(end,band.end)
            values=[band.strength(.25+i*.01) for i in range(101)]
            self.assertEqual(values,sorted(values,reverse=True))
            self.assertGreater(values[50],.35)
            self.assertEqual(values[-1],0)
            self.assertLess(max(a-b for a,b in zip(values,values[1:])),.02)

    def test_frq_impact_and_capture(self):
        import math, struct
        from mac_bursts import Infall
        from mac_pixel import Ember, Canvas, Ribbon, projection
        sky=Canvas(112,38)
        sky.orbit=(56,10,10,True)
        sky.put(44,18,'#'*24)
        band=Ribbon(0,1,None,True)
        band.sources=[(0,1,0,.04)]
        with patch("mac_bursts.random.uniform",side_effect=[30,.5,2]):
            spark=Infall(sky,band,0)
        def fall(t):
            return struct.unpack('=8f',spark.sample(sky,t,Ember.blocked))[5]
        self.assertEqual(fall(.10),0)
        fall(.22)
        self.assertGreater(spark.hit,0)
        self.assertGreater(spark.y,16)
        self.assertAlmostEqual(fall(spark.turn+.43),.5)
        self.assertGreater(fall(spark.turn+.8),.9)
        distance=math.hypot(spark.x-56,2*(spark.y-10))
        self.assertGreater(distance,2.5)
        self.assertLess(distance,8)
        shadow=[(x,y) for x,y,k,*_ in struct.iter_unpack('=8f',projection(11,True)) if k==7]
        self.assertTrue(any(y<0 for x,y in shadow))
        self.assertTrue(any(y>0 for x,y in shadow))

    def test_rupture_breaks_early_and_leaves_other_impacts_alone(self):
        import struct
        from mac_bursts import Disaster, fractures
        self.p.frame(112,38,3)
        view=self.p.app.draw(112,38,90)
        shot=Disaster(4,'rupture')
        shot.seed=61
        self.assertNotEqual(fractures(61),fractures(62))
        self.assertTrue(all(u*u+v*v<=1 for u,v,*_ in fractures(61)))
        self.assertEqual(shot.page(view,4.12)[2][12],view.mesh)
        _,spark,scene=shot.page(view,4.21)
        marker=struct.unpack('=8f',scene[12][-32:])
        self.assertEqual(marker[2],8)
        self.assertGreater(marker[4],0)
        self.assertEqual(marker[5],1)
        self.assertTrue(any(color==231 and alpha>.6 for x,y,r,color,alpha in scene[7]))
        self.assertGreater(len(spark),len(view.dust))
        self.assertEqual(shot.page(view,4.21)[1],spark)
        for kind in ('asteroid','supernova'):
            mesh=Disaster(4,kind).page(view,4.19 if kind=="asteroid" else 4.4)[2][12]
            marker=struct.unpack('=8f',mesh[-32:])
            self.assertLess(marker[4],0)
            self.assertEqual(marker[5],0)

    def test_selection_retargets_one_caret_and_keeps_text_still(self):
        self.p.frame(112,38,3)
        self.key('up',3.1)
        def position(now):
            _,cmd,scene=self.p.frame(112,38,now)[0]
            x=self.p.app.x
            pointers=[y for col,y,ch,*_ in cmd if col==x and ch=='>']
            self.assertEqual(len(pointers),1)
            self.assertFalse(any(x-7<col<x and ch=='*' for col,y,ch,*_ in cmd))
            return pointers[0],[(col,y,ch,ink) for col,y,ch,ink,_,_ in cmd
                                if col>=x+3 and y>=self.p.caret[1]-2 and ch.isalpha()]
        start,_=position(3.8)
        self.key('down',4)
        self.assertEqual(self.p.app.index,1)
        mid,text=position(4.025)
        self.assertTrue(start<mid<start+2)
        self.assertEqual(position(4.04)[1],text)
        reverse=position(4.045)[0]
        self.key('up',4.045)
        self.assertEqual(self.p.app.index,0)
        self.assertEqual(position(4.045)[0],reverse)
        self.assertLess(position(4.065)[0],reverse)
        self.assertEqual(position(4.12)[0],start)
        self.key('up',4.2)
        self.assertEqual(position(4.21)[0],self.p.caret[1])  # wrap
        for i in range(15):
            now=4.4+i*.034
            self.p.input('key','down',True,now)
            position(now+.013)
            self.assertLessEqual(self.p.pulse.duration,.065)
        self.assertEqual(position(now+.08)[0],self.p.caret[1])
        self.key('down',5.1)
        selected=self.p.app.decks[self.p.app.index][0]
        self.key('enter',5.11)
        self.assertIs(self.p.app.deck,selected)

    def test_frq_caret_follows_selection_and_resize(self):
        self.p.frame(112,38,3)
        self.key('down',3.1)
        self.p.frame(112,38,3.8)
        self.key('tab',4)
        self.p.frame(112,38,4.6)
        self.key('enter',5)
        self.p.frame(112,38,5.5)
        origin=self.p.caret[1]
        self.key('down',5.6)
        _,cmd,scene=self.p.frame(112,38,5.63)[0]
        y=next(y for x,y,ch,*_ in cmd if ch=='▸')
        self.assertTrue(origin<y<origin+2)
        self.assertTrue(any(light[1]==y for light in scene[7]))
        self.p.frame(80,24,5.65)
        self.assertEqual(self.p.caret[1],self.p.caret[2])
        self.p.frame(80,24,5.7,True)
        self.key('down',5.8)
        self.p.frame(80,24,5.81,True)
        self.assertEqual(self.p.caret[1],self.p.caret[2])

    def test_help_scramble_and_aurora(self):
        self.p.frame(112,38,3)
        self.key('?',4)
        early=self.p.frame(112,38,4.06)[0][1]
        late=self.p.frame(112,38,4.6)[0][1]
        self.assertNotIn('Shortcuts',''.join(v[2] for v in early))
        self.assertIn('Shortcuts',''.join(v[2] for v in late))
        self.key('esc',5)
        for key,t in [('f',6),('f',8)]:
            self.key(key,t)
            frame=self.p.frame(112,38,t+.35)[0]
            plain=self.p.app.draw(112,38,(t+.35)*30)
            self.assertNotEqual(frame[2][12],plain.mesh)
            self.assertEqual(frame[2][7],plain.lights)
            self.assertEqual(frame[1],plain.commands())
            self.assertEqual(self.p.app.page,'home')
            for i in range(10):
                self.key(key,t+.36+i*.01)
            self.assertEqual(len(self.p.curtain),11)
            self.assertTrue(frame[2][12].startswith(plain.mesh))
            self.assertLess(self.p.curtain[0].end,self.p.curtain[-1].end)
            self.p.frame(112,38,t+.9)
            self.assertGreater(len(self.p.curtain),1)
            self.assertTrue(0<self.p.curtain[0].strength(t+.9)<.9)
            self.p.frame(112,38,t+1.57)
            self.assertEqual(len(self.p.curtain),1)
            self.p.frame(112,38,t+2.15)
            self.assertIsNone(self.p.curtain)

    def test_typewriter_and_reduced_motion(self):
        frame=self.p.frame(112,38,1.3)[0][1]
        self.assertIn('_',[c for x,y,c,fg,bg,a in frame])
        self.p.frame(112,38,3,True)
        self.key('f',4)
        self.assertIsNone(self.p.curtain)
        self.key('?',5)
        commands=self.p.frame(112,38,5.01,True)[0][1]
        self.assertIn('Shortcuts',''.join(v[2] for v in commands))
