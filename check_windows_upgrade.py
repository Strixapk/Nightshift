"""Run v2's updater against the exact signed release assets before publishing."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from unittest.mock import patch


def check():
    repo = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        previous = root/'v2.py'
        previous.write_bytes(subprocess.check_output(
            ['git','show','ac85f4fa70090531ef84a207c26f5379c7846aad:win_launch.py'],cwd=repo))
        legacy = runpy.run_path(str(previous))
        package = (repo/'Nightshift.update').read_bytes()
        renderer = (repo/'Nightshift-renderer.dll').read_bytes()
        config = dict(key=(repo/'release.pub').read_text().strip(),version=2,repo='Strixapk/Nightshift')
        version, files = legacy['unpack'](package,int(config['key'],16))
        assert version > 2
        assert files.pop('renderer.txt').decode().split() == [str(version),hashlib.sha256(renderer).hexdigest()]
        assert all((repo/name).read_bytes()==data for name,data in files.items())
        cache = root/'Nightshift.update'
        def fetch(url,limit):
            if url.endswith('releases/latest'):
                return json.dumps({'tag_name':f'v{version}'}).encode()
            assert url.endswith(f'/v{version}/Nightshift.update') and len(package)<=limit
            return package
        with patch.dict(legacy['select_app'].__globals__,fetch=fetch):
            first=legacy['select_app'](config,cache,root/'app')
        assert first==root/'latest' and cache.read_bytes()==package
        offline=root/'offline'
        offline.mkdir()
        with patch.dict(legacy['select_app'].__globals__,fetch=lambda *_: b''):
            assert legacy['select_app'](config,cache,offline/'app')==offline/'latest'
        env=dict(os.environ,LOCALAPPDATA=str(root/'data'))
        subprocess.run([sys.executable,'-B','-I','-c',"""
import os,sys,runpy
from pathlib import Path
from unittest.mock import patch
app=Path(sys.argv[1])
sys.path.insert(0,str(app))
import win_pixel
blob=Path(sys.argv[2]).read_bytes()
with patch('win_pixel.urlopen') as get:
    response=get.return_value.__enter__.return_value
    response.read.return_value=blob
    response.geturl.return_value='https://github.com/Strixapk/Nightshift'
    if os.name=='nt':
        native=win_pixel.run
        with patch('win_pixel.run',side_effect=lambda path: native(path,smoke=True)) as window:
            try:
                runpy.run_path(str(app/'nightshift.py'),run_name='__main__')
            except SystemExit as result:
                assert result.code==0
            window.assert_called_once()
    else:
        assert win_pixel.renderer_path(app,Path('cache')).read_bytes()==blob
    get.assert_called_once()
""",str(first),str(repo/'Nightshift-renderer.dll')],env=env,cwd=root,timeout=40,check=True)
        print(f'v2 accepted v{version}, verified the renderer and reopened the cached update.')


if __name__=='__main__':
    check()
