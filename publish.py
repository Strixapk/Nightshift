"""Build and publish an approved release commit from the Mac tester."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from build_windows import build, HERE

REPO = 'Strixapk/Nightshift'


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def run(*args):
    subprocess.run(args, check=True)


def publish(runtime, browser):
    os.chdir(HERE)
    if output('git','branch','--show-current') != 'main' or output('git','status','--porcelain'):
        raise SystemExit('Commit reviewed project changes on main before releasing.')
    origin = output('git','remote','get-url','--push','origin').removesuffix('.git')
    if origin not in (f'git@github.com:{REPO}',f'https://github.com/{REPO}'):
        raise SystemExit('Unexpected push destination')
    revision = output('git','rev-parse','HEAD')
    version = int(output('git','rev-list','--count','HEAD'))
    run(sys.executable,'-B','-m','unittest','-q')
    build(runtime,version,REPO,HERE/'release-local'/'signing.pem')
    run('git','push','-u','origin','main')
    tag = f'v{version}'
    if browser:
        run('git','push','origin',f'{revision}:refs/tags/{tag}')
        print(f'Attach Nightshift.exe, Nightshift.update and Nightshift-renderer.dll at https://github.com/{REPO}/releases/new?tag={tag}')
        return
    run('gh','release','create',tag,'Nightshift.exe','Nightshift.update','Nightshift-renderer.dll','-R',REPO,
        '--title',f'Nightshift {version}','--notes',f'Windows x64 build {version}. Download Nightshift.exe.',
        '--target',revision)
    print(output('gh','release','view',tag,'-R',REPO,'--json','url','--jq','.url'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('runtime',type=Path)
    parser.add_argument('--browser',action='store_true',help='Push a tag and finish release in GitHub UI')
    args = parser.parse_args()
    publish(args.runtime.resolve(),args.browser)
