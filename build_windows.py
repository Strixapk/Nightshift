"""Build one self-contained x64 executable plus a signed application update."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

from win_launch import unpack

HERE = Path(__file__).resolve().parent
RUNTIME_SHA256 = '3c01d7cfc666f746a6f064f60fb2156ab0ec464d3d738ab796371a46a9bb24a2'
APP = ('mac_pixel.py', 'mac_bursts.py', 'student_workspace.py', 'win_pixel.py',
       'nightshift.py', 'motion.py', 'quiz.py', 'frq.py', 'grader.py',
       'win_console.py', 'win_grader.py', 'win_account.py', 'screen.py', 'space.py',
       'Prompt.txt', 'FRQ Prompt.txt', 'quizzes/01-government.txt',
       'quizzes/02-calculus.txt', 'quizzes/03-gov-unit-5-full.txt',
       'frqs/01-government.txt', 'frqs/02-calculus.txt')


def sign(files, version, key):
    buffer = BytesIO()
    with ZipFile(buffer, 'w', ZIP_DEFLATED) as archive:
        archive.writestr('version.txt', str(version))
        for name, data in files.items():
            archive.writestr(name, data)
    payload = buffer.getvalue()
    signature = subprocess.check_output(['openssl','dgst','-sha256','-sign',str(key)], input=payload)
    return signature + payload


def build(runtime, version, repo, signing_key):
    from PIL import Image
    if sha256(runtime.read_bytes()).hexdigest() != RUNTIME_SHA256:
        raise ValueError('Expected the pinned Python 3.14.9 Windows x64 embedded runtime')
    if repo and not re.fullmatch(r'[A-Za-z0-9-]+/[A-Za-z0-9._-]+', repo):
        raise ValueError('Supply a GitHub owner/repository')
    if not 0 < version < 10**16:
        raise ValueError('Expected a positive release number')
    files = {name:(HERE/name).read_bytes() for name in APP}
    with tempfile.TemporaryDirectory() as scratch:
        stage = Path(scratch)
        embedded = stage/'runtime'
        with ZipFile(runtime) as archive:
            archive.extractall(embedded)
        # Keep the native backend with the interpreter. Signed app updates
        # stay compatible with earlier Python-only terminal launchers.
        subprocess.run(['zig','cc','-target','x86_64-windows-gnu','-std=c11',
                        '-shared','-O2','-s',str(HERE/'win_pixel.c'),'-lgdi32','-luser32',
                        '-o',str(embedded/'nightshift.dll')],cwd=stage,check=True)
        renderer = embedded/'nightshift.dll'
        digest = sha256(renderer.read_bytes()).hexdigest()
        # The v2 updater accepts signed text manifests. Pin the companion
        # asset to this exact build without changing older launchers.
        files['renderer.txt'] = f'{version} {digest}\n'.encode('ascii')
        if signing_key:
            key = (HERE/'release.pub').read_text().strip()
            update = sign(files, version, signing_key)
            if unpack(update, int(key, 16)) != (version, files):
                raise ValueError('Update package verification failed')
        elif repo:
            raise ValueError('A release requires the signing key')
        else:
            key = '0'
        for name, data in files.items():
            path = embedded/'app'/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (embedded/'consumer.json').write_text(json.dumps(dict(key=key, version=version, repo=repo)))
        shutil.copyfile(HERE/'win_launch.py', embedded/'win_launch.py')
        shutil.copyfile(HERE/'launcher.nsi', stage/'launcher.nsi')
        if os.environ.get('NSISDIR'):
            shutil.copyfile(Path(os.environ['NSISDIR'])/'COPYING', embedded/'NSIS-COPYING.txt')
        sizes = [(s,s) for s in (16,24,32,48,64,128,256)]
        Image.open(HERE/'Icon.png').save(stage/'Nightshift.ico', format='ICO', sizes=sizes)
        subprocess.run(['makensis','-V3','launcher.nsi'], cwd=stage, check=True)
        exe = stage/'Nightshift.exe'
        if exe.read_bytes()[:2] != b'MZ':
            raise ValueError('Invalid executable')
        output = HERE/('Nightshift.exe' if signing_key else 'Nightshift-Test.exe')
        shutil.copyfile(exe, output)
        if signing_key:
            (HERE/'Nightshift.update').write_bytes(update)
            shutil.copyfile(renderer,HERE/'Nightshift-renderer.dll')
        print('Windows x64', version, repo or 'offline build', sha256(exe.read_bytes()).hexdigest())


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('runtime', type=Path)
    p.add_argument('--repo', default='')
    p.add_argument('--version', type=int, default=1)
    p.add_argument('--signing-key', type=Path)
    args = p.parse_args()
    build(args.runtime, args.version, args.repo, args.signing_key)
