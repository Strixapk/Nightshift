"""Entry point packaged only in the Windows consumer executable."""
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import runpy
import sys
import tempfile
import threading
from urllib.request import urlopen
from zipfile import ZipFile

MAX_BYTES = 8 * 1024 * 1024
SIG_BYTES = 384


def unpack(data, modulus):
    """Check RFC 8017 RSASSA-PKCS1-v1_5 (RSA-3072, SHA-256) before reading ZIP data."""
    if not SIG_BYTES < len(data) <= MAX_BYTES or modulus.bit_length() != 3072:
        raise ValueError('Invalid package length or key')
    signature = int.from_bytes(data[:SIG_BYTES], 'big')
    payload = data[SIG_BYTES:]
    # Exact DER DigestInfo, including SHA-256 algorithm identifier and NULL parameters.
    digest = bytes.fromhex('3031300d060960864801650304020105000420') + sha256(payload).digest()
    expected = b'\x00\x01' + b'\xff' * (SIG_BYTES - 3 - len(digest)) + b'\x00' + digest
    if signature >= modulus or pow(signature, 65537, modulus).to_bytes(SIG_BYTES, 'big') != expected:
        raise ValueError('Invalid Nightshift signature')
    with ZipFile(BytesIO(payload)) as package:
        files = {}
        for info in package.infolist():
            name = info.filename
            if not re.fullmatch(r'(?:[a-z_0-9]+\.py|(?:quizzes/|frqs/)?[a-zA-Z0-9 _-]+\.txt)', name):
                raise ValueError('Unexpected update path')
            if name in files or info.file_size > MAX_BYTES:
                raise ValueError('Unexpected update entry')
            files[name] = package.read(info)
            if name.endswith('.py'):
                compile(files[name], name, 'exec')
        if 'nightshift.py' not in files:
            raise ValueError('Incomplete update')
        return int(files.pop('version.txt')), files


def fetch(url, limit):
    with urlopen(url, timeout=2) as response:
        data = response.read(limit + 1)
        if len(data) > limit or not response.geturl().startswith('https://'):
            raise ValueError('Unexpected download')
        return data


def select_app(config, cache, bundled):
    key = int(config['key'], 16)
    if not key:
        return bundled  # Local test builds never read or replace a release cache.
    version = config['version']
    files = None
    try:
        with cache.open('rb') as f:
            cached, content = unpack(f.read(MAX_BYTES+1), key)
        if cached > version:
            version, files = cached, content
    except Exception:
        pass  # Missing or damaged cache. The built-in app is always available.
    result = []

    def check():
        try:
            repo = config['repo']
            latest = json.loads(fetch(f'https://api.github.com/repos/{repo}/releases/latest', 256000))
            tag = latest['tag_name']
            if not re.fullmatch('v[0-9]{1,16}', tag) or int(tag[1:]) <= version:
                return
            data = fetch(f'https://github.com/{repo}/releases/download/{tag}/Nightshift.update', MAX_BYTES)
            number, content = unpack(data, key)
            if number == int(tag[1:]):
                result.append((data, content))
        except Exception:
            pass  # A network problem or invalid update must never block studying.

    if key and config["repo"]:
        worker = threading.Thread(target=check, daemon=True)
        worker.start()
        worker.join(3)
    if result:
        data, files = result[0]
        try:
            with tempfile.NamedTemporaryFile(dir=cache.parent, delete=False) as f:
                f.write(data)
            Path(f.name).replace(cache)
        except OSError:
            pass
    if files:
        # Unpack only verified bytes inside this session's private temp directory.
        stage = bundled.parent/'latest'
        try:
            stage.mkdir()
            for name, content in files.items():
                path = stage/name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            return stage
        except OSError:
            pass
    return bundled


def main():
    base = Path(__file__).resolve().parent
    root = Path(os.environ['LOCALAPPDATA'])/'Nightshift'
    root.mkdir(parents=True, exist_ok=True)
    config = json.loads((base/'consumer.json').read_text(encoding='utf8'))
    if os.environ.get('NIGHTSHIFT_SMOKE_TEST') == '1':
        # Exercise the shipped interpreter and TUI without a console or online grade.
        sys.path.insert(0, str(base/'app'))
        import nightshift, win_console, win_grader
        app = nightshift.App()
        app.draw(100, 32)
        app.handle('tab')
        app.draw(100, 32)
        app.handle('g')
        app.draw(80, 24)
        if app.practice.mode != 'account':
            raise RuntimeError('Could not open grader setup')
        app.handle('esc')
        if app.page != 'home':
            raise RuntimeError('Could not return to the library')
        import win_pixel
        win_pixel.run(base/'nightshift.dll',smoke=True)
        (root/'smoke-ok.txt').write_text(str(config['version']))
        return
    app = select_app(config, root/'Nightshift.update', base/'app')
    os.chdir(app)
    sys.path.insert(0, str(app))
    runpy.run_path(str(app/'nightshift.py'), run_name='__main__')


if __name__ == '__main__':
    main()
