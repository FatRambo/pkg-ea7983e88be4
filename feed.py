"""Build, check and fetch the independent flat dependency feed using the standard library."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import tempfile
import urllib.parse
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
INDEX = 'dependency-packages.json'
EXTRAS = {'fsr':{'ThirdPartyNotices.md':'3b69b1a1011622557a81b55a9a211dd797d01b8160924a5ec51b4c3432d33a4f'}}
def digest(p):
    with p.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()
def metadata(p):
    return {'file':p.name,'sha256':digest(p),'length':p.stat().st_size}
def verify(path,expected):
    return path.is_file() and path.stat().st_size==expected['length'] and digest(path)==expected['sha256']
def read(p):
    return json.loads(p.read_bytes())
def write_json(p,obj):
    data=(json.dumps(obj,indent=2,sort_keys=True)+'\n').encode()
    if p.is_file() and p.read_bytes()==data: return
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as tmp:
        tmp.write(data);stage=Path(tmp.name)
    stage.replace(p)
def safe(name):
    if not name or '\\' in name or ':' in name or PurePosixPath(name).is_absolute() or any(t in ('','.','..') for t in name.split('/')):
        raise ValueError('Unsafe member name: '+name)
    return name
def pin_catalog():
    return read(ROOT/'dependency-pins.json')['packages']
def members(id,spec):
    return {**{safe(x['path']):x['sha256'] for x in spec['members']},**EXTRAS.get(id,{})}
def zip_info(name):
    item=zipfile.ZipInfo(safe(name),(2026,1,1,0,0,0))
    item.compress_type=zipfile.ZIP_DEFLATED
    item.external_attr=0o644<<16
    return item
def zip_files(path,entries):
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name,file in sorted(entries.items()):
            with file.open('rb') as src,z.open(zip_info(name),'w') as dst: shutil.copyfileobj(src,dst,1024*1024)
def check_zip(path,expected):
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        if len(names)!=len(expected) or set(names)!=set(expected): raise ValueError(f'Unexpected file list in {path.name}')
        for name,sha in expected.items():
            with z.open(name) as stream:
                if hashlib.file_digest(stream,'sha256').hexdigest()!=sha: raise ValueError(f'Pinned file mismatch: {path.name}/{name}')
def build(out,windows=None,bundle=False):
    out.mkdir(parents=True,exist_ok=True)
    packages={}
    prior=read(out/INDEX)['packages'] if (out/INDEX).is_file() else {}
    for id,spec in pin_catalog().items():
        if spec['distribution']!='mirror':continue
        expected=members(id,spec)
        inputs={n:ROOT/'sources'/id/n for n in expected}
        for n,path in inputs.items():
            if not path.is_file() or digest(path)!=expected[n]: raise ValueError('Missing or changed input: '+id+'/'+n)
        previous=prior.get(id)
        if previous and Path(previous['file']).name==previous['file'] and verify(out/previous['file'],previous):
            try: check_zip(out/previous['file'],expected)
            except (ValueError,zipfile.BadZipFile): pass
            else:
                packages[id]=previous; print('reused',id); continue
        with tempfile.TemporaryDirectory(dir=out) as temp:
            archive=Path(temp)/'asset.zip'
            zip_files(archive,inputs)
            check_zip(archive,expected)
            sha=digest(archive)
            target=out/f'{id}-{sha[:16]}.zip'
            archive.replace(target)
            packages[id]=metadata(target)
            print('built',id,packages[id]['length'])
    extras={}
    if windows:
        for entry in read(ROOT/'windows-prerequisites.json')['files']:
            if entry['distribution']!='optional-mirror':continue
            source=windows/entry['file']
            if not verify(source,entry): raise ValueError('Microsoft installer does not match reviewed pin: '+entry['file'])
            dest=out/entry['file']
            if not verify(dest,entry):
                with tempfile.TemporaryDirectory(dir=out) as temp:
                    staged=Path(temp)/entry['file']; shutil.copyfile(source,staged)
                    if not verify(staged,entry):raise ValueError('Installer changed while copied')
                    staged.replace(dest)
            extras[dest.name]=dest
    write_json(out/INDEX,{'schema':1,'packages':packages})
    for name in ['dependency-pins.json','windows-prerequisites.json']:
        shutil.copyfile(ROOT/name,out/name)
    shutil.copyfile(ROOT/'MAINTAINING.md',out/'README.md')
    if bundle:
        content={e['file']:out/e['file'] for e in packages.values()}
        content.update(extras)
        for n in [INDEX,'dependency-pins.json','windows-prerequisites.json','README.md']:content[n]=out/n
        with tempfile.TemporaryDirectory(dir=out) as temp:
            archive=Path(temp)/'dependencies-offline.zip'; zip_files(archive,content)
            archive.replace(out/archive.name)
    return packages
def check(folder):
    index=read(folder/INDEX)
    if index['schema']!=1: raise ValueError('Unknown feed schema')
    catalog=pin_catalog()
    approved = {component for component, spec in catalog.items() if spec['distribution'] == 'mirror'}
    if set(index['packages']) != approved:
        raise ValueError('The feed package list does not match the approved mirror components')
    for id,data in index['packages'].items():
        if id not in catalog or catalog[id]['distribution']!='mirror':raise ValueError('Unapproved mirror component: '+id)
        name=safe(data['file'])
        if '/' in name or not verify(folder/name,data):raise ValueError('Missing or corrupted package: '+id)
        check_zip(folder/name,members(id,catalog[id]))
    for installer in read(ROOT/'windows-prerequisites.json')['files']:
        path = folder / installer['file']
        if path.exists() and not verify(path, installer):
            raise ValueError('Windows prerequisite does not match the publisher pin: '+path.name)
    print('verified',len(index['packages']),'mirrored components')
def fetch(id,base,destination,trusted):
    # Trust the index that ships with the launcher, never an unsigned replacement from the feed itself.
    index=read(trusted); spec=index['packages'].get(id)
    if not spec:raise ValueError('No mirrored artifact for '+id+'; use its pinned publisher source or local import.')
    if index['schema']!=1 or '/' in safe(spec['file']):raise ValueError('Invalid trusted feed description')
    destination.mkdir(parents=True,exist_ok=True)
    out=destination/spec['file']
    if verify(out,spec):print('cache hit',id);return out
    uri=urllib.parse.urlsplit(base)
    if uri.scheme in ('http','https'):
        if uri.scheme!='https' and uri.hostname not in ('127.0.0.1','localhost','::1'):raise ValueError('Remote downloads require HTTPS')
        source=urllib.request.urlopen(base.rstrip('/')+'/'+spec['file'],timeout=60)
    else:source=(Path(base)/spec['file']).open('rb')
    with source, tempfile.TemporaryDirectory(dir=destination) as temp:
        stage=Path(temp)/'asset'
        with stage.open('xb') as stream:
            while block:=source.read(1024*1024):
                stream.write(block)
                if stream.tell()>spec['length']: raise ValueError('Package exceeds expected size')
        if not verify(stage,spec):raise ValueError('Package failed length or SHA-256 verification')
        stage.replace(out)
    print('verified download',id);return out
def cli():
    p=argparse.ArgumentParser();subs=p.add_subparsers(dest='action',required=True)
    b=subs.add_parser('build');b.add_argument('--out',type=Path,default=ROOT/'dist');b.add_argument('--windows',type=Path);b.add_argument('--bundle',action='store_true')
    c=subs.add_parser('check');c.add_argument('folder',type=Path)
    f=subs.add_parser('fetch');f.add_argument('id');f.add_argument('feed');f.add_argument('destination',type=Path);f.add_argument('--trusted',type=Path,required=True)
    a=p.parse_args()
    if a.action=='build':build(a.out,a.windows,a.bundle)
    elif a.action=='check':check(a.folder)
    else:fetch(a.id,a.feed,a.destination,a.trusted)
if __name__=='__main__':cli()
