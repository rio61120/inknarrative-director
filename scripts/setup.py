"""Install pinned local dependencies or check prerequisites. No media/API calls."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def run(args,cwd=ROOT):
    subprocess.run(args,cwd=cwd,check=True)


def install_links():
    run(['npm','run','skills','--prefix',str(ROOT/'tools/rig-animation')])
    for base in [ROOT/'.agents/skills',ROOT/'.claude/skills']:
        base.mkdir(parents=True,exist_ok=True)
        sources={'inknarrative-director':ROOT}
        sources.update({p.name:p.resolve() for p in (ROOT/'.agents/skills').iterdir() if p.name.startswith('rig')})
        for name,source in sources.items():
            target=base/name
            if target.exists() or target.is_symlink():
                if target.resolve()!=source.resolve():raise ValueError('Preserve existing skill: '+str(target))
                continue
            target.symlink_to(os.path.relpath(source,base),target_is_directory=True)


def check():
    missing=[name for name in ['node','npm','ffmpeg','ffprobe'] if not shutil.which(name)]
    for file in ['engine/node_modules/gsap/package.json','engine/node_modules/hyperframes/package.json','engine/node_modules/puppeteer-core/package.json','tools/rig-animation/node_modules/@rig-c/core/package.json','tools/rig-animation/node_modules/@rig-c/play/package.json','tools/rig-animation/node_modules/.bin/bun']:
        if not (ROOT/file).exists():missing.append(file)
    chrome=os.environ.get('CHROME_PATH') or os.environ.get('HYPERFRAMES_BROWSER_PATH') or next((p for p in ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',shutil.which('google-chrome'),shutil.which('chromium'),shutil.which('chromium-browser')] if p and Path(p).is_file()),None)
    if not chrome:missing.append('Chrome/Chromium (set CHROME_PATH)')
    if missing:
        print(json.dumps({'status':'MISSING_PREREQUISITES','missing':missing},indent=2));return 1
    run(['node',str(ROOT/'tools/rig-animation/rigc.mjs'),'--version'])
    run(['python3','-B',str(ROOT/'engine/scripts/cvp.py'),'--help'])
    print(json.dumps({'status':'PASS','chrome':chrome,'tts_calls':0,'note':'The Rio rig is a draft (see docs/rigging.md); rig layers render through the layered-scene adapter.'}));return 0


def main():
    parser=argparse.ArgumentParser(description=__doc__);g=parser.add_mutually_exclusive_group(required=True);g.add_argument('--install',action='store_true');g.add_argument('--check',action='store_true');args=parser.parse_args()
    if args.install:
        if not shutil.which('npm'):parser.error('Node/npm is required; install it before local setup')
        for folder in ['engine','tools/rig-animation']:run(['npm','ci','--no-audit','--no-fund'],ROOT/folder)
        install_links()
    return check()


if __name__=='__main__':raise SystemExit(main())
