"""Build a portable single-skill source ZIP from an explicit allowlist; never publish."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile

ROOT=Path(__file__).resolve().parents[1]
FILES=('SKILL.md','project.json','README.md','AGENTS.md','CLAUDE.md','UNIVERSAL_ZIP_CREATION_PROMPT.md','LICENSE','NOTICE.md','.env.example','.gitignore')
DIRECTORIES=('agents','assets','engine','tools','scripts','docs','tests','.github')
EXCLUDE_DIRS={'node_modules','__pycache__','.git','.agents','.claude','cache','output','productions','production-zips','handoff','dist'}
EXCLUDE_FILES={'.DS_Store','install-check.json'}


def source_files(root):
    root=Path(root).resolve();result=[]
    for name in FILES:
        path=root/name
        if not path.is_file() or path.is_symlink():raise ValueError('Missing/unsafe required source: '+name)
        result.append(path)
    for name in DIRECTORIES:
        folder=root/name
        if not folder.is_dir() or folder.is_symlink():continue
        todo=[folder]
        while todo:
            current=todo.pop()
            for path in current.iterdir():
                if path.is_symlink():continue
                if path.is_dir():
                    if path.name not in EXCLUDE_DIRS:todo.append(path)
                elif path.is_file() and path.name not in EXCLUDE_FILES and path.suffix not in ('.pyc','.key'):
                    if path.name=='.env' or path.name.startswith('.env.'):raise ValueError('Private environment file in source tree')
                    result.append(path)
    if sum(p.name=='SKILL.md' for p in result)!=1:raise ValueError('Release must contain exactly one project SKILL.md')
    return sorted(result,key=lambda p:str(p.relative_to(root)))


def private_values(root):
    env=Path(root)/'.env'
    if not env.is_file():return []
    values=[]
    for line in env.read_text().splitlines():
        if '=' not in line:continue
        key,value=line.split('=',1);value=value.strip().strip('"\'')
        if any(k in key.upper() for k in ('API_KEY','TOKEN','SECRET','FINGERPRINT')) and len(value)>=16:values.append(value.encode())
    return values


def build(root,out):
    root=Path(root).resolve();out=Path(out).resolve();files=source_files(root);secrets=private_values(root)
    payloads={str(path.relative_to(root)):path.read_bytes() for path in files}
    for name,data in payloads.items():
        if any(secret in data for secret in secrets):raise ValueError('Private value found in release source: '+name)
        if re.search(rb'AIza[0-9A-Za-z_-]{30,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',data):raise ValueError('Potential credential in release source: '+name)
    manifest={'format':'inknarrative-director-skill/1','entrypoint':'SKILL.md','files':{name:{'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)} for name,data in payloads.items()},'excluded':'private state, credentials, caches, historical episodes, generated handoffs/releases, node_modules, upstream skill symlinks'}
    out.parent.mkdir(parents=True,exist_ok=True)
    partial=out.with_suffix(out.suffix+'.part')
    with zipfile.ZipFile(partial,'w',zipfile.ZIP_DEFLATED) as archive:
        for name,data in payloads.items():
            info=zipfile.ZipInfo('inknarrative-director/'+name,date_time=(2026,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16
            archive.writestr(info,data)
        archive.writestr('inknarrative-director/RELEASE.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    with zipfile.ZipFile(partial) as archive:
        if archive.testzip():raise ValueError('Release ZIP integrity failed')
    partial.replace(out);digest=hashlib.sha256(out.read_bytes()).hexdigest()
    out.with_suffix(out.suffix+'.sha256').write_text(digest+'  '+out.name+'\n')
    return {'status':'PASS','archive':str(out),'sha256':digest,'bytes':out.stat().st_size,'files':len(payloads),'skill_entrypoints':1}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,default=ROOT/'dist/inknarrative-director.zip');args=parser.parse_args()
    print(json.dumps(build(ROOT,args.out),indent=2))


if __name__=='__main__':main()
