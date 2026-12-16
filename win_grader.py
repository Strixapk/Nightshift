"""Install the pinned Windows Codex package on demand, then authenticate and grade."""
from base64 import b64encode
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import threading
import time
from urllib.request import urlopen

from grader import Grader, GradingError
from quiz import ROOT

VERSION = '0.178.0'
URL = f'https://registry.npmjs.org/@openai/codex/-/codex-{VERSION}-win32-x64.tgz'
SIZE = 169649929
DIGEST = '/U9I4O4fMDw6NHxvFhgtWnE0LVnQHIOz/dE8ktVFCH/K6dE/3AeDTa2/02KJ9/Itle7zxIyTjYepypJJmLnzAg=='
PREFIX = 'package/vendor/x86_64-pc-windows-msvc/'
CHUNK = 1024 * 1024


def install(tools, stop, status):
    folder = tools / ('codex-' + VERSION)
    binary = folder / 'bin' / 'codex.exe'
    if binary.is_file():
        return binary
    tools.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=tools) as scratch:
        archive = Path(scratch) / 'package.tgz'
        stage = Path(scratch) / 'install'
        digest = hashlib.sha512()
        with urlopen(URL, timeout=25) as src, archive.open('wb') as out:
            while not stop.is_set():
                chunk = src.read(CHUNK)
                if not chunk:
                    break
                out.write(chunk)
                digest.update(chunk)
                if out.tell() > SIZE:
                    break
                status(f'Downloading Codex · {out.tell()*100//SIZE}%')
        if stop.is_set():
            return
        if archive.stat().st_size != SIZE or b64encode(digest.digest()).decode() != DIGEST:
            raise GradingError('Codex download failed verification. Check your connection and retry.')
        status('Installing verified Codex')
        with tarfile.open(archive, 'r|gz') as package:
            for member in package:
                if not member.isfile() or not member.name.startswith(PREFIX):
                    continue
                parts = member.name[len(PREFIX):].split('/')
                if any(p in ('', '.', '..') or ':' in p or chr(92) in p for p in parts):
                    raise GradingError('Invalid Codex package path.')
                dest = stage.joinpath(*parts)
                dest.parent.mkdir(parents=True, exist_ok=True)
                with package.extractfile(member) as src, dest.open('xb') as out:
                    while not stop.is_set():
                        chunk = src.read(CHUNK)
                        if not chunk:
                            break
                        out.write(chunk)
                    if stop.is_set():
                        return
        if not (stage/'bin'/'codex.exe').is_file():
            raise GradingError('Missing Codex executable.')
        try:
            stage.rename(folder)
        except OSError:
            if not binary.is_file():
                raise
    return binary


BINARY = Path('tools') / ('codex-' + VERSION) / 'bin' / 'codex.exe'
DEVICE_URL = 'https://auth.openai.com/codex/device'


def environment():
    home = ROOT/'codex-home'
    home.mkdir(exist_ok=True)
    env = dict(os.environ, CODEX_HOME=str(home))
    for key in ('CODEX_API_KEY','OPENAI_API_KEY','OPENAI_BASE_URL','CODEX_HOME_OVERRIDE',
                'CODEX_ACCESS_TOKEN','OPENAI_ACCESS_TOKEN'):
        env.pop(key, None)
    return env


def grade(*args):
    return Grader(*args, binary=str(ROOT/BINARY), env=environment())


def device_code(line):
    # Never forward arbitrary CLI output, terminal escapes or login URLs to the TUI.
    clean = re.sub(r'\x1b\[[0-9;]*m', '', line).strip()
    return clean if re.fullmatch(r'[A-Z0-9]{4,6}-[A-Z0-9]{4,6}', clean) else ''


class AccountJob:
    """Nonblocking setup only. Neither drafts nor grading requests enter this class."""
    def __init__(self, action):
        self.action = action
        self.stop = threading.Event()
        self.error = self.process = self.worker = None
        self.code = ''
        self.status = 'Preparing your grader'
        self.verifying = False
        if action == 'install':
            self.worker = threading.Thread(target=self.prepare, daemon=True)
            self.worker.start()
        else:
            self.start(action)

    def prepare(self):
        try:
            install(ROOT/'tools', self.stop, lambda s: setattr(self, 'status', s))
        except GradingError as exc:
            self.error = exc
        except Exception:
            self.error = GradingError('Check your internet connection and allow 700 MB of free space. Then retry setup.')

    def start(self, action):
        self.action = action
        args, limit = {
            'check': (['login', 'status'], 15),
            'browser': (['login'], 300),
            'device': (['login','--device-auth'], 900),
            'logout': (['logout'], 20),
        }[action]
        self.deadline = time.monotonic() + limit
        output = subprocess.PIPE if action in ('check','device') else subprocess.DEVNULL
        self.process = subprocess.Popen([str(ROOT/BINARY), *args], env=environment(), cwd=ROOT,
                                        stdin=subprocess.DEVNULL, stdout=output,
                                        stderr=subprocess.STDOUT, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if action == 'device':
            self.reader = threading.Thread(target=self.read_code, args=(self.process.stdout,), daemon=True)
            self.reader.start()

    def read_code(self, stream):
        with stream:
            for line in stream:
                code = device_code(line.decode('utf8', 'replace'))
                if code and not self.stop.is_set():
                    self.code = code

    def poll(self):
        if self.stop.is_set():
            return
        if self.worker:
            if self.worker.is_alive():
                return
            if self.error:
                raise self.error
            self.worker = None
            self.start('browser')
            return
        status = self.process.poll()
        if status is None:
            if time.monotonic() > self.deadline:
                self.cancel()
                raise GradingError('The connection timed out. Check your internet and try again.')
            return
        if self.action == 'check':
            with self.process.stdout as stream:
                output = stream.read(4096).lower()
            return 'connected' if not status and b'using chatgpt' in output else 'intro'
        if self.action == 'logout':
            if status:
                raise GradingError('Could not sign out. Close other Nightshift windows and retry.')
            return 'signed_out'
        if status:
            if self.action == 'device':
                raise GradingError('Device codes may be disabled for your account. Try browser sign-in instead.')
            raise GradingError('Sign-in did not finish. Try again or use a device code.')
        self.code = ''
        self.start('check')
        self.verifying = True

    def cancel(self):
        self.stop.set()
        if self.process:
            if self.process.poll() is None:
                self.process.kill()
                self.process.wait()
            if self.process.stdout and self.action != 'device':
                self.process.stdout.close()
        self.code = ''
