"""Normalize superseded BCL entries while preserving the complete effective DT."""
import hashlib, json, struct, zipfile, ast, tempfile, sys
from pathlib import Path
import one79 as one
import dt89
from tree79 import num,props,sha,merge,check

BASE='1698df0891a88a5196140b12fef18e9e7d9a046055d57bc631e922a52efa8f8d'
def normalize(raw):
    assert sha(raw)==BASE
    result=bytearray(raw)
    nodes=props(raw[64:])
    fixed=(0xffffffff,4,0xffffffff)
    for name,chip in [('vbat','b'),('vph','c')]:
        for idx,bounds in [(15,(7,0xffffffff)),(28,(9,9)),(43,(4,0xffffffff))]:
            key=f'/fragment@{idx}/__overlay__/pm8350{chip}-bcl-lvl2/cooling-maps/{name}_gpu2'
            off,data=nodes[key]['cooling-device']
            assert num(data)==(0xffffffff,*bounds)
            assert (key+':cooling-device:0').encode() in nodes['/__fixups__']['msm_gpu'][1].split(b'\0')
            struct.pack_into('>III',result,64+off,*fixed)
    check(bytes(result[64:]),2)
    assert len(result)==len(raw) and sum(x!=y for x,y in zip(result,raw))==12
    return bytes(result)

def install(cfg,edits,stage):
    raw=edits[one.member]
    new=normalize(raw)
    edits[one.member]=new
    cfg['dtbo_files']={one.member:sha(new)}
    cfg['marble_dtbo'].update(payload_sha256=sha(new),
        fingerprint=sha(new[40:64]+hashlib.sha256(new[64:]).digest()),
        source_release='Marble 101 consolidated BCL, unchanged effective limits')
    for prefix,page in zip(one.prefixes,(2048,4096)):
        name=prefix+'profile.json'
        profile=json.loads(edits[name])
        prev=profile['trees']['dtbo']
        assert prev==sha(one.table(raw,page))
        profile['marble100_dtbo']=prev
        profile['trees']['dtbo']=sha(one.table(new,page))
        edits[name]=(json.dumps(profile,sort_keys=True,indent=2)+'\n').encode()
    stage=one.once(stage,BASE,sha(new))
    anchor='        (len(target_dtbo), target_dtbo_hash),'
    return one.once(stage,anchor,anchor+'\n        ('+str(len(raw))+', profile["marble100_dtbo"]),')

def compare(base,old,new):
    assert normalize(old)==new
    assert merge(base,old[64:],2)==merge(base,new[64:],2)
    dt89.check_merged(base,new[64:])
    print('All merged nodes, offsets and properties unchanged',sha(new))

def verify(path):
    one.verify(path)
    with zipfile.ZipFile(path) as z, zipfile.ZipFile('base100.zip') as ref, tempfile.TemporaryDirectory() as tmp:
        raw=ref.read(one.member)
        new=z.read(one.member)
        body=ast.parse(z.read('stage/stage.py'))
        body.body=[n for n in body.body if isinstance(n,ast.FunctionDef) and n.name in ('validate_profile_source','marble_table')]
        ns=dict(hashlib=hashlib,json=json,struct=struct)
        exec(compile(body,'stage.py','exec'),ns)
        f=Path(tmp)/'dtbo'
        for prefix,page in zip(one.prefixes,(2048,4096)):
            dtb=ref.read(prefix+'dtb')
            assert z.read(prefix+'dtb')==dtb
            compare(dtb,raw,new)
            for version in (88,89,90,91,92,100,101):
                with zipfile.ZipFile(path if version==101 else f'base{version}.zip') as src:
                    table=one.table(src.read(one.member),page)
                f.write_bytes(table)
                assert ns['validate_profile_source']({'dtbo':f},z,prefix,sha(dtb))==prefix
                f.write_bytes(table[:-1]+bytes([table[-1]^1]))
                assert ns['validate_profile_source']({'dtbo':f},z,prefix,sha(dtb))==''
        print('DTBO 88-92,100,101 migration, reinstall and tamper tests passed')

if __name__=='__main__':
    verify(sys.argv[1])
