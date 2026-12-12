"""Generate the checked-in pin catalog from the launcher's actual installed-file contract."""
import argparse,json,re
from pathlib import Path
def catalog(project,provision):
    text=(project/'src/Harbor.Core/VodkaRuntimeManager.cs').read_text(encoding='utf-8-sig')
    rows={}
    for part in text.split('            Id: "')[1:]:
        id=part.split('"',1)[0]
        block=part.split(']),',1)[0].split('])\n',1)[0]
        def field(k):
            match=re.search(r'(?m)^\s*'+k+r': (null|"([^"]*)"),',block)
            return match.group(2) if match else None
        files=[{'path':a,'upstreamPath':b,'sha256':c.lower()} for a,b,c in re.findall(r'new\("([^"]+)",\s*"([^"]+)",\s*"([a-fA-F0-9]{64})"\)',block)]
        if not files: raise ValueError(id+' has no pinned files')
        rows[id]={'title':field('Title'),'targetFolder':field('Folder'),'archiveUrl':field('ArchiveUrl'),'archiveSha256':(field('ArchiveSha256') or '').lower() or None,
                  'rawBaseUrl':field('RawBaseUrl'),'distribution':'mirror' if id in ('fsr','sdl') else 'publisher','members':files}
    prov=json.loads(provision.read_bytes())
    source=prov['sources'][0]
    rows['xemfg']={'title':'XeMFG '+prov['xeMfgVersion']+' / OptiScaler '+prov['optiScalerVersion'],'targetFolder':'','archiveUrl':source['url'],
                   'archiveSha256':source['sha256'],'length':source['length'],'distribution':'publisher',
                   'members':[{'path':v['destination'],'upstreamPath':v['member'],'sha256':v['sha256'],'length':v['length']} for v in source['files']+prov['xemfgFiles']]}
    if set(rows)!={'agility','sdl','dlss','dlss-rr','dlss-int8','fsr','xess','streamline','mfg','xemfg'}:raise ValueError('Unexpected component ID set')
    return {'schema':1,'runners':{'vodka':prov['vodkaVersion'],'larp':prov['larpVersion']},'packages':rows}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('project',type=Path);p.add_argument('provision',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args();a.out.write_text(json.dumps(catalog(a.project,a.provision),indent=2)+'\n',encoding='utf-8')
