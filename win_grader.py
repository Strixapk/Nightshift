"""Install the pinned Windows Codex package on demand, then authenticate and grade."""
from base64 import b64encode
import hashlib
import os
from pathlib import Path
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


class WindowsGrader:
    def __init__(self, *args):
        self.args = args
        self.started = time.monotonic()
        self.stop = threading.Event()
        self.status = 'Preparing Codex'
        self.error = self.login = self.grader = None
        home = ROOT/'codex-home'
        home.mkdir(exist_ok=True)
        self.env = dict(os.environ, CODEX_HOME=str(home))
        for key in ('CODEX_API_KEY', 'OPENAI_API_KEY', 'OPENAI_BASE_URL', 'CODEX_HOME_OVERRIDE'):
            self.env.pop(key, None)
        self.worker = threading.Thread(target=self.prepare, daemon=True)
        self.worker.start()

    def prepare(self):
        try:
            self.binary = install(ROOT/'tools', self.stop, lambda s: setattr(self, 'status', s))
        except GradingError as exc:
            self.error = exc
        except Exception:
            self.error = GradingError('Codex setup failed. Check internet access and 700 MB free space, then retry.')

    def authenticate(self, check):
        self.check = check
        self.status = 'Checking sign-in' if check else 'Sign in to ChatGPT in your browser'
        self.deadline = time.monotonic() + (15 if check else 300)
        args = [str(self.binary), 'login'] + (['status'] if check else [])
        self.login = subprocess.Popen(args, env=self.env, cwd=ROOT, stdin=subprocess.DEVNULL,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                      creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

    def poll(self):
        if self.worker.is_alive() or self.stop.is_set():
            return
        if self.error:
            raise self.error
        if self.grader:
            return self.grader.poll()
        if not self.login:
            self.authenticate(True)
            return
        code = self.login.poll()
        if code is None:
            if time.monotonic() > self.deadline:
                self.cancel()
                raise GradingError('Sign-in timed out. Retry and finish signing in in your browser.')
        elif code and self.check:
            self.authenticate(False)
        elif code:
            raise GradingError('Could not sign in to ChatGPT. Check your browser and retry.')
        else:
            self.status = 'Grading your response'
            self.grader = Grader(*self.args, binary=str(self.binary), env=self.env)

    def cancel(self):
        self.stop.set()
        if self.login and self.login.poll() is None:
            self.login.kill()
            self.login.wait()
        if self.grader:
            self.grader.cancel()
