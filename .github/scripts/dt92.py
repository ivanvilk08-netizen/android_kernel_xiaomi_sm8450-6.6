"""Coalesce repeated clipped AOD requests only on the native Marble panel."""
import dt89, dt91
import ast, hashlib, json, struct, sys, tempfile, zipfile
from pathlib import Path
import one79 as one
from tree79 import num, props, sha, panel79, check
KEY='mi,doze-cache-backlight'
BASE='b8ceab94bb46163f56698ebda999ab6ada7948c09411e3f1fa1a1171621bd08c'

def edit(f,undo=False):
    t=props(f)
    node=t[panel79]
    assert node[dt89.KEY][1]==node[dt91.KEY][1]==b''
    assert num(node['mi,doze-cmd-fps'][1])==(30,) and node['mi,doze-dbv-cache'][1]==b''
    assert [k for k,v in t.items() if KEY in v]==([panel79] if undo else [])
    h=list(struct.unpack_from('>10I',f))
    assert h[2]+h[9]<=h[3]
    end=h[3]+h[8]
    label=KEY.encode()+b'\0'
    offset=node[KEY if undo else 'mi,doze-cmd-fps'][0]-12
    assert h[2]<=offset<h[2]+h[9]
    if undo:
        assert f[end-len(label):end]==label
        assert f[offset:offset+12]==struct.pack('>III',3,0,h[8]-len(label))
        out=f[:offset]+f[offset+12:end-len(label)]+f[end:]
    else:
        out=f[:offset]+struct.pack('>III',3,0,h[8])+f[offset:end]+label+f[end:]
    sign=-1 if undo else 1
    h[1]=len(out)
    h[3]+=12*sign
    h[8]+=len(label)*sign
    h[9]+=12*sign
    return struct.pack('>10I',*h)+out[40:]

def upgrade(raw):
    assert sha(raw)==BASE
    f=edit(raw[64:])
    assert edit(f,True)==raw[64:]
    check(f,2)
    header=bytearray(raw[:64])
    struct.pack_into('>I',header,4,len(f)+64)
    struct.pack_into('>I',header,32,len(f))
    return bytes(header)+f

def install(z,cfg,edits,stage):
    stage=dt91.install(z,cfg,edits,stage)
    raw=edits[one.member]
    new=upgrade(raw)
    edits[one.member]=new
    cfg['dtbo_files']={one.member:sha(new)}
    cfg['marble_dtbo'].update(payload_sha256=sha(new),
        fingerprint=sha(new[40:64]+hashlib.sha256(new[64:]).digest()),
        source_release='Marble 92 capped AOD backlight cache')
    for prefix,page in zip(one.prefixes,(2048,4096)):
        name=prefix+'profile.json'
        profile=json.loads(edits[name])
        prev=profile['trees']['dtbo']
        assert prev==sha(one.table(raw,page))
        profile['marble91_dtbo']=prev
        profile['trees']['dtbo']=sha(one.table(new,page))
        edits[name]=(json.dumps(profile,sort_keys=True,indent=2)+'\n').encode()
    stage=one.once(stage,'len(raw) != '+str(len(raw)),'len(raw) != '+str(len(new)))
    stage=one.once(stage,BASE,sha(new))
    anchor='        (len(target_dtbo), target_dtbo_hash),'
    return one.once(stage,anchor,anchor+'\n        ('+str(len(raw))+', profile["marble91_dtbo"]),')

def verify(path):
    one.verify(path)
    with zipfile.ZipFile(path) as z, zipfile.ZipFile('base88.zip') as ref, tempfile.TemporaryDirectory() as tmp:
        raw=ref.read(one.member)
        new=z.read(one.member)
        with zipfile.ZipFile('base90.zip') as previous, zipfile.ZipFile('base89.zip') as earlier:
            mid=previous.read(one.member)
            assert mid==earlier.read(one.member)==dt89.upgrade(raw)
            with zipfile.ZipFile('base91.zip') as prior:
                last=prior.read(one.member)
            assert dt91.upgrade(mid)==last
            assert upgrade(last)==new
            assert edit(new[64:],True)==last[64:]
            assert sha(new)!=BASE
        assert [p for p in z.namelist() if z.open(p).read(4)==bytes.fromhex('d7b7ab1e')]==[one.member]
        body=ast.parse(z.read('stage/stage.py'))
        body.body=[n for n in body.body if isinstance(n,ast.FunctionDef) and n.name in ('validate_profile_source','marble_table')]
        ns=dict(hashlib=hashlib,json=json,struct=struct)
        exec(compile(body,'stage.py','exec'),ns)
        f=Path(tmp)/'dtbo'
        for prefix,page in zip(one.prefixes,(2048,4096)):
            dtb=ref.read(prefix+'dtb')
            assert z.read(prefix+'dtb')==dtb
            for data in (raw,mid,last,new):
                table=one.table(data,page)
                f.write_bytes(table)
                assert ns['validate_profile_source']({'dtbo':f},z,prefix,sha(dtb))==prefix
                f.write_bytes(table[:-1]+bytes([table[-1]^1]))
                assert ns['validate_profile_source']({'dtbo':f},z,prefix,sha(dtb))==''
        print('Verified 88/89/90/91 upgrades, 92 reinstall, 2K/4K tamper rejection and reversible single-panel DTBO',sha(new))

if __name__=='__main__':
    verify(sys.argv[1])
