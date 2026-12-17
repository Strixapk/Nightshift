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

    def test_local_build_skips_updates_and_cache(self):
        with patch('win_launch.fetch') as fetch:
            cache = Mock()
            bundled = self.root/'app'
            self.assertIs(win_launch.select_app(dict(key='0',repo='',version=1),cache,bundled),bundled)
            fetch.assert_not_called()
            cache.open.assert_not_called()

    def test_console_does_not_resize_window(self):
        kernel = Mock()
        with patch.dict(sys.modules,msvcrt=Mock(get_osfhandle=lambda fd: 1)), \
                patch('ctypes.WinDLL',create=True,return_value=kernel), \
                patch('ctypes.windll',create=True) as dll, \
                patch('win_console.sys.stdout', Mock(fileno=lambda:1)):
            restore = win_console.start()
            restore()
            kernel.GetConsoleWindow.assert_not_called()
            dll.user32.ShowWindow.assert_not_called()
            self.assertEqual(kernel.SetConsoleMode.call_count,2)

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

    def test_device_code_filters_cli_output(self):
        self.assertEqual(win_grader.device_code('  \033[1mAB3D-5FG8\033[0m\n'),'AB3D-5FG8')
        self.assertFalse(win_grader.device_code('https://example.com/?code=AB3D-5FG8'))
        self.assertFalse(win_grader.device_code('untrusted text'))

    def test_install_cancel_never_launches_or_grades(self):
        with patch.object(win_grader,'ROOT',self.root), patch('win_grader.install'), \
                patch('win_grader.subprocess.Popen') as spawn:
            job = win_grader.AccountJob('install')
            job.cancel()
            job.worker.join()
            job.poll()
            spawn.assert_not_called()


class AccountTests(unittest.TestCase):
    def setUp(self):
        from nightshift import App
        from test_frq import screen
        import win_account
        self.screen = screen
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.binary = self.root/win_grader.BINARY
        def mock(name, *args):
            p = patch(name,*args)
            self.addCleanup(p.stop)
            return p.start()
        for path in ('win_account.ROOT','win_grader.ROOT'):
            mock(path,self.root)
        mock('frq.PROGRESS',self.root/'draft.json')
        mock('nightshift.WINDOWS',True)
        mock('frq.WINDOWS',True)
        self.grade = mock('frq.Grader')
        self.spawn = mock('win_grader.subprocess.Popen')
        self.app = App()
        self.app.handle('tab')
        self.p = self.app.practice

    def installed(self):
        self.binary.parent.mkdir(parents=True,exist_ok=True)
        self.binary.touch()

    def process(self, status, output=b''):
        proc = Mock(stdout=BytesIO(output))
        proc.poll.return_value = status
        return proc

    def signed_in(self):
        return self.process(0,b'Logged in using ChatGPT\n')

    def draft(self):
        from quiz import parse
        from test_frq import SAMPLE
        self.p.open(parse(SAMPLE))
        self.app.handle('enter')
        for k in '42':
            self.app.handle(k)
        self.app.handle('submit')

    def test_library_and_offline_cancel(self):
        self.assertIn('Grader', self.screen(self.app))
        self.app.handle('g')
        for size in [(40,14),(80,24),(130,42)]:
            view = self.screen(self.app,size)
            self.assertIn('Connect ChatGPT',view)
            self.assertIn('170 MB',view)
            self.assertIn('Set up',view)
        self.app.handle('esc')
        self.assertEqual(self.app.page,'home')
        self.assertTrue(self.app.written)
        self.spawn.assert_not_called()
        self.grade.assert_not_called()

    def test_setup_from_draft_requires_explicit_grade(self):
        self.draft()
        self.assertEqual(self.p.account.state,'intro')
        self.assertTrue((self.root/'draft.json').exists())
        self.spawn.side_effect=[self.process(0), self.signed_in()]
        with patch('win_grader.install',side_effect=lambda *args:self.installed()):
            self.app.handle('enter')
            self.p.job.worker.join()
            self.p.poll()
            self.assertIn('Finish in your browser',self.screen(self.app))
            self.assertEqual(self.spawn.call_args[0][0], [str(self.binary),'login'])
            self.p.poll()
            self.p.poll()
        self.assertIn('ChatGPT connected',self.screen(self.app))
        self.grade.assert_not_called()
        self.app.handle('submit')
        self.assertEqual(self.grade.call_args[0][-1],'42')
        self.assertEqual(self.p.mode,'wait')

    def test_existing_session_submits_once(self):
        self.installed()
        self.spawn.return_value=self.signed_in()
        with patch.dict(win_grader.os.environ, OPENAI_API_KEY='test'):
            self.draft()
            self.assertNotIn('OPENAI_API_KEY', self.spawn.call_args[1]['env'])
        self.p.poll()
        self.app.handle('submit')
        self.assertEqual(self.grade.call_count,1)

    def test_cancel_device_login_preserves_draft(self):
        self.installed()
        browser = self.process(None)
        device = self.process(None,b'  ABCD-1234\n')
        self.spawn.side_effect=[self.process(1),browser,device]
        self.draft()
        self.p.poll()
        self.app.handle('enter')
        self.app.handle('d')
        browser.kill.assert_called_once()
        self.p.job.reader.join()
        self.assertIn('ABCD-1234',self.screen(self.app,(40,14)))
        self.app.handle('esc')
        device.kill.assert_called_once()
        self.assertEqual(self.p.mode,'write')
        self.assertEqual(self.p.editor.text,'42')
        self.grade.assert_not_called()

    def test_logout_requires_confirmation(self):
        self.installed()
        self.spawn.side_effect=[self.signed_in(),self.process(0)]
        self.app.handle('g')
        self.p.poll()
        self.app.handle('s')
        self.app.handle('esc')
        self.assertEqual(self.spawn.call_count,1)
        self.app.handle('s')
        self.app.handle('y')
        self.p.poll()
        self.assertIn('Signed out',self.screen(self.app))
        self.assertEqual(self.spawn.call_args[0][0], [str(self.binary),'logout'])
        self.grade.assert_not_called()

    def test_timeout_and_retry(self):
        self.installed()
        self.spawn.side_effect=[self.process(None),self.process(None)]
        self.app.handle('g')
        self.p.job.deadline=0
        self.p.poll()
        self.assertIn('timed out',self.screen(self.app))
        self.app.handle('enter')
        self.assertIn('Finish in your browser',self.screen(self.app))
        self.app.handle('esc')
        self.assertEqual(self.app.page,'home')


class RendererTests(unittest.TestCase):
    def test_renderer_pin_offline_reuse_and_tampering(self):
        import win_pixel
        from hashlib import sha256
        with tempfile.TemporaryDirectory() as scratch, patch('win_pixel.urlopen') as get:
            root=Path(scratch)
            payload=b'fixture'
            digest=sha256(payload).hexdigest()
            cache=root/'cache'
            def session(i):
                folder=root/str(i)
                folder.mkdir()
                (folder/'renderer.txt').write_text('3 '+digest)
                return folder
            response=get.return_value.__enter__.return_value
            response.geturl.return_value='https://github.com/Strixapk/Nightshift'
            response.read.return_value=payload
            self.assertEqual(win_pixel.renderer_path(session(1),cache).read_bytes(),payload)
            self.assertEqual(win_pixel.renderer_path(session(2),cache).read_bytes(),payload)
            get.assert_called_once()
            (cache/(digest+'.dll')).write_bytes(b'corrupt')
            response.read.return_value=b'bad download'
            folder=session(3)
            with self.assertRaises(ValueError):
                win_pixel.renderer_path(folder,cache)
            self.assertFalse((folder/'nightshift.dll').exists())
