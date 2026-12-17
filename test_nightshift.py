"""Run with /usr/bin/python3 -B -m unittest from this directory."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import nightshift
from quiz import LETTERS, ROOT, Round, import_deck, parse, read_deck


SAMPLE = """Title: Sample
Q: Test?
A: One
B: Two
Answer: A
Why: Explanation."""


class QuizTests(TestCase):
    @patch('nightshift.save')
    @patch('nightshift.load',return_value={})
    def test_home_animation(self, _load, _save):
        app = nightshift.App()
        for size in [(40,14), (80,24), (120,36)]:
            start = app.draw(*size,0)
            later = app.draw(*size,11)
            library = next(i for i,row in enumerate(start.lines)
                           if 'QUIZ LIBRARY' in ''.join(cell[0] for cell in row))
            self.assertNotEqual(start.lines[:library],later.lines[:library])
            self.assertEqual(start.lines[start.focus][1:-1],later.lines[start.focus][1:-1])
            app.handle(' ')
            frozen = app.draw(*size,12)
            self.assertEqual(app.draw(*size,45).render(frozen),'')
            app.handle(' ')
            self.assertNotEqual(app.draw(*size,46).lines[:library],frozen.lines[:library])
        app.deck = parse(SAMPLE)
        app.begin(Round.start(app.deck))
        app.handle(' ')
        self.assertEqual(app.round.flags,[0])
        self.assertNotEqual(app.draw(80,24,0).lines,app.draw(80,24,50).lines)

    def test_format(self):
        self.assertEqual(parse('\ufeff'+SAMPLE.replace('\n','\r\n')).questions[0].answer, 0)
        for bad in ['D: Four', 'A: Second A', 'Answer: B', 'Why: Another reason']:
            with self.assertRaises(ValueError):
                parse(SAMPLE+'\n'+bad)
        for bad in ['Answer: Z','Answer: A or B','', 'Bad line']:
            with self.assertRaises(ValueError):
                parse(SAMPLE.replace('Answer: A',bad))

    def test_import(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'Quiz One.txt'
            library = Path(folder)/'quizzes'
            path.write_text(SAMPLE)
            escaped = str(path).replace(' ', '\\ ')
            existing, _ = import_deck(escaped,library)
            self.assertEqual(existing,import_deck(str(path),library)[0])
            path.write_text(SAMPLE.replace('Sample','Revised'))
            revised, _ = import_deck(escaped,library)
            self.assertNotEqual(existing,revised)
            self.assertEqual(existing.read_text(),SAMPLE)

    def test_miss_flag_and_resume(self):
        deck = parse(SAMPLE + ('\nQ:'+SAMPLE.split('Q:')[1])*2)
        r = Round.start(deck)
        r.choose(1)
        r.choose(0)
        self.assertEqual(r.picks,[1])
        r = Round.restore(deck,vars(r))
        self.assertTrue(r.feedback)
        r.feedback = False
        r.flag()
        r.choose(0)
        r.feedback = False
        r.choose(0)
        r.feedback = False
        self.assertTrue(r.finished)
        self.assertEqual(r.review(deck).order,[0,1])
        self.assertEqual(sorted(Round.start(deck,True).order),[0,1,2])

    @patch('nightshift.save')
    @patch('nightshift.load',return_value={})
    def test_full_rounds(self, _load, _save):
        app = nightshift.App()
        for name,key in [('01-government','CADBACBDABCD'),('02-calculus','CABDBDBACDACDBACBDCA')]:
            deck, _ = read_deck(ROOT/'quizzes'/(name+'.txt'))
            app.deck = deck
            app.begin(Round.start(deck))
            for answer in key:
                self.assertEqual(LETTERS[deck.questions[app.round.current].answer],answer)
                for size in [(40,14),(80,24),(122,40)]:
                    app.draw(*size)
                app.handle(answer.lower())
                for size in [(40,14),(80,24),(122,40)]:
                    frame = app.draw(*size)
                    self.assertIn('Correct!',frame.render())
                app.handle('enter')
            self.assertEqual(app.page,'done')
            self.assertEqual(sum(app.round.results(deck)),len(key))
