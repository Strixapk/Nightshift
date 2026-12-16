"""Host-independent checks of the Windows release and first-use flows."""
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from build_windows import APP, sign
from grader import GradingError
import win_console
import win_grader
import win_launch


@unittest.skipUnless(shutil.which('openssl'), 'OpenSSL is required to make test packages')
class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            key = Path(tmp)/'test.pem'
            subprocess.run(['openssl','genrsa','-out',str(key),'3072'], check=True,
                           stderr=subprocess.DEVNULL)
            public = subprocess.check_output(['openssl','rsa','-in',str(key),'-noout','-modulus'])
            cls.config = dict(key=public.decode().split('=')[1].strip(),version=1,repo='example/nightshift')
            cls.payload = sign({'nightshift.py':b'pass'},2,key)
            cls.unsafe = sign({'nightshift.py':b'pass','../bad.py':b'pass'},3,key)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cache = self.root/'Nightshift.update'
        self.built = self.root/'app'

    def launch(self):
        return win_launch.select_app(self.config, self.cache, self.built)

    def test_verified_new_version_then_offline(self):
        with patch('win_launch.fetch',side_effect=[b'{"tag_name":"v2"}',self.payload]) as get:
            path = self.launch()
            self.assertEqual((path/'nightshift.py').read_bytes(), b'pass')
            self.assertEqual(self.cache.read_bytes(),self.payload)
            self.assertIn('/releases/download/v2/',get.call_args[0][0])
        shutil.rmtree(path)
        with patch('win_launch.fetch',side_effect=TimeoutError):
            self.assertEqual(self.launch(),path)

    def test_matching_version_skips_asset(self):
        with patch('win_launch.fetch',return_value=b'{"tag_name":"v1"}') as get:
            self.assertEqual(self.launch(),self.built)
            self.assertEqual(get.call_count,1)

    def test_no_downgrade(self):
        self.cache.write_bytes(self.payload)
        with patch('win_launch.fetch',return_value=b'{"tag_name":"v1"}') as get:
            self.assertNotEqual(self.launch(),self.built)
            self.assertEqual(get.call_count,1)

    def test_reject_corruption_and_tag_mismatch(self):
        self.cache.write_bytes(b'corrupt')
        for data in (self.payload[:-1], self.payload, self.unsafe):
            with patch('win_launch.fetch',side_effect=[b'{"tag_name":"v3"}',data]):
                self.assertEqual(self.launch(),self.built)
            self.assertEqual(self.cache.read_bytes(),b'corrupt')

    def test_release_contains_only_starters(self):
        self.assertFalse(any('progress' in name or 'pem' in name for name in APP))
        self.assertEqual(sum('/' in name for name in APP),5)


class WindowsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_input(self):
        keys = list('\xe0H\xe0M\r\x07é')
        with patch.dict(sys.modules,msvcrt=Mock(kbhit=lambda:bool(keys),getwch=lambda:keys.pop(0))):
            self.assertEqual(win_console.read(),b'\x1b[A\x1b[C\r\x07\xc3\xa9')

    def test_bad_download_and_cancellation(self):
        with patch('win_grader.urlopen',side_effect=lambda *a,**k: BytesIO(b'invalid')):
            stop = threading.Event()
            with self.assertRaises(GradingError):
                win_grader.install(self.root,stop,lambda status:None)
            stop.set()
            self.assertIsNone(win_grader.install(self.root,stop,lambda status:None))
            self.assertEqual(list(self.root.iterdir()),[])

    def test_login_then_grade(self):
        status,login = Mock(),Mock()
        status.poll.return_value = 1
        login.poll.return_value = 0
        with patch.object(win_grader,'ROOT',self.root), patch('win_grader.install',return_value='codex.exe'), \
                patch('win_grader.subprocess.Popen',side_effect=[status,login]) as spawn, \
                patch('win_grader.Grader') as grader, patch.dict(win_grader.os.environ, OPENAI_API_KEY='test'):
            job = win_grader.WindowsGrader('question',['rubric'],'answer')
            job.worker.join()
            job.poll()
            job.poll()
            self.assertEqual(spawn.call_args[0][0],['codex.exe','login'])
            grader.assert_not_called()
            job.poll()
            self.assertNotIn('OPENAI_API_KEY', grader.call_args[1]['env'])
            self.assertEqual(job.poll(),grader.return_value.poll.return_value)

    def test_cancel_before_login(self):
        with patch.object(win_grader,'ROOT',self.root), patch('win_grader.install'), \
                patch('win_grader.subprocess.Popen') as spawn:
            job = win_grader.WindowsGrader('question',['rubric'],'answer')
            job.cancel()
            job.worker.join()
            job.poll()
            spawn.assert_not_called()
