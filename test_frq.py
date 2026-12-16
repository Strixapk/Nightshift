"""Terminal FRQ tests use a simulated grader and private practice progress."""
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch
import time

from frq import Editor, visual_rows
from grader import GradingError, failure, validate
from nightshift import App
from quiz import FRQS, import_deck, parse, read_deck

SAMPLE = """Title: Arithmetic
FRQ: Multiply 6 × 7.
Part: Explain the answer.
Point: Gives 42.
Point: Explains using a valid method.
"""
REPORT = dict(points=[dict(point=1, earned=True, reason='Gave 42.',fix=''),
                      dict(point=2, earned=False, reason='No method.',fix='Show 35 + 7 = 42.')],
              revised='6 × 7 = 5 × 7 + 7 = 42.')


def screen(app,size=(80,24),tick=0):
    return '\n'.join(''.join(c[0] for c in row) for row in app.draw(*size,tick).lines)


class WrittenTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name)
        for key,value in [('frq.PROGRESS',path/'progress.json'),('frq.Grader',None)]:
            p = patch(key,value) if value else patch(key)
            obj = p.start()
            self.addCleanup(p.stop)
            if not value:
                self.grader=obj
        self.app=App()
        self.app.practice.open(parse(SAMPLE))
        self.app.handle('enter')

    def test_import(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)/'New quiz.txt'
            p.write_text(SAMPLE+'\nFRQ: Question 2\nPoint: Check this.\n')
            new,d = import_deck(str(p),Path(folder)/'frqs')
            self.assertTrue(d.written)
            self.assertEqual(read_deck(new)[0].questions[1].rubric,['Check this.'])
        for bad in ('Title: No\nFRQ: Missing rubric',SAMPLE+'Q: mixed',SAMPLE+'A: No'):
            with self.assertRaises(ValueError):
                parse(bad)
        for name,n in [('01-government.txt',4),('02-calculus.txt',5)]:
            d,_=read_deck(FRQS/name)
            self.assertTrue(d.written)
            self.assertEqual(len(d.questions),n)

    def test_edit_and_resume(self):
        for k in ['Q','u','i','z','enter','π','left','X','esc']:
            self.app.handle(k)
        app=App()
        app.practice.open(parse(SAMPLE))
        app.handle('enter')
        self.assertEqual(app.practice.editor.text,'Quiz\nXπ')
        self.assertFalse(self.grader.called)
        editor=Editor('abc def ghi\n\nπ文')
        editor.columns=5
        self.assertEqual([r[1] for r in visual_rows(editor.text,5)],['abc ','def ','ghi','','π文'])
        editor.key('up')
        editor.key('up')
        self.assertEqual(editor.cursor,11)
        editor.key('down')
        editor.key('down')
        self.assertEqual(editor.cursor,len(editor.text))

    def test_submit_and_grade(self):
        app=self.app
        app.handle('submit')
        self.assertFalse(self.grader.called)
        for k in '42':
            app.handle(k)
        app.handle('submit')
        self.grader.assert_called_once_with('Multiply 6 × 7.\nExplain the answer.', ['Gives 42.','Explains using a valid method.'],'42')
        job=self.grader.return_value
        job.started=time.monotonic()
        job.poll.side_effect=[None,REPORT]
        self.assertFalse(app.practice.poll())
        self.assertIn('Grading your response',screen(app))
        self.assertNotEqual(screen(app,tick=1),screen(app,tick=5))
        self.assertTrue(app.practice.poll())
        self.assertIn('1 / 2',screen(app))
        self.assertIn('Show 35 + 7',screen(app))
        for size in [(40,14),(80,24),(120,36)]:
            self.assertIn('PRACTICE SCORE',screen(app,size))
        app.handle('r')
        self.assertEqual(app.practice.editor.text,'42')
        app.handle('!')
        app.handle('previous')
        self.assertIn('SUGGESTED REVISION',screen(app))
        app.handle('r')
        app.handle('esc')
        restored=App()
        restored.practice.open(parse(SAMPLE))
        restored.handle('enter')
        self.assertEqual(restored.practice.editor.text,'42!')
        restored.handle('previous')
        self.assertIn('1 / 2',screen(restored))

    def test_retry_and_cancel(self):
        app=self.app
        app.handle('A')
        app.handle('submit')
        self.grader.return_value.poll.side_effect=GradingError(failure('usage_limit_reached'))
        app.practice.poll()
        self.assertIn('limit reached',screen(app))
        app.handle('enter')
        app.handle('esc')
        self.grader.return_value.cancel.assert_called_once()
        self.assertTrue(app.writing)
        self.assertEqual(app.practice.editor.text,'A')

    def test_bad_scores(self):
        self.assertEqual(validate(REPORT,2),REPORT)
        for point in [dict(point=1),dict(earned='yes'),dict(fix='')]:
            bad=REPORT['points'][1].copy()
            bad.update(point)
            with self.assertRaises(GradingError):
                validate(dict(points=[REPORT['points'][0],bad],revised='answer'),2)
        with self.assertRaises(GradingError):
            validate(REPORT,3)
