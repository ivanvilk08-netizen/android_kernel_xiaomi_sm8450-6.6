"""Native AOD flag and GPU BCL ordering. Preserve IRQ, voltages and DSI commands."""
import ast, hashlib, json, struct, sys, tempfile, zipfile
from pathlib import Path
import one79 as one
from tree79 import num, props, sha, panel79, check
KEY='mi,doze-restore-request'
BASE='5d9a37928b0e5c82824052ebdf86861be840f694380534e6274df4325352e665'

def edit(f,undo=False):
    t=props(f)
    node=t[panel79]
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

# Adapt the level-2 correction from tgiraud2007 device tree d8552c9681321f4dc45a013cc74fff7e9f9c12bd.
# Retain the stricter AMD levels 0/1 (2 and 4). Never raise a power cap.
def bcl(blob, undo=False):
    t=props(blob)
    out=bytearray(blob)
    for rail,chip in [('vbat','b'),('vph','c')]:
        path=f'/fragment@43/__overlay__/pm8350{chip}-bcl-lvl2/cooling-maps/{rail}_gpu2'
        pos,value=t[path]['cooling-device']
        old=(3,3)
        new=(4,0xffffffff)
        if undo: old,new=new,old
        assert num(value)==(0xffffffff,*old)
        struct.pack_into('>II',out,pos+4,*new)
    return bytes(out)

def check_merged(base,overlay):
    import subprocess
    parts=[]
    off=0
    while off<len(base):
        i=base.find(bytes.fromhex('d00dfeed'),off)
        if i<0:break
        size=num(base[i+4:i+8])[0]
        assert 40<=size<=len(base)-i
        off=i+size
        part=base[i:off]
        if num(props(part)['']['qcom,msm-id'][1])==(591,65536):
            parts.append(part)
    part,=parts
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)
        (p/'base').write_bytes(part)
        (p/'overlay').write_bytes(overlay)
        subprocess.run(['fdtoverlay','-i','base','-o','merged','overlay'],cwd=d,check=True)
        t=props((p/'merged').read_bytes())
    gpu='/soc/qcom,kgsl-3d0@3d00000'
    ident=num(t[gpu]['phandle'][1])[0]
    for i,mhz in enumerate([580,515,439,364,324,285,220]):
        n=t[gpu+f'/qcom,gpu-pwrlevels/qcom,gpu-pwrlevel@{i}']
        assert num(n['qcom,gpu-freq'][1])==(mhz*1000000,)
    for rail,chip in [('vbat','b'),('vph','c')]:
        for i,bounds in enumerate([(2,2),(4,4),(4,0xffffffff)]):
            path=f'/soc/thermal-zones/pm8350{chip}-bcl-lvl{i}/cooling-maps/{rail}_gpu{i}'
            assert num(t[path]['cooling-device'][1])==(ident,*bounds)
    target,=[k for k,v in t.items() if KEY in v]
    assert target.endswith('m16t_36_0d_0b_dsc_vid') and num(t[target]['mi,doze-cmd-fps'][1])==(30,)
    print('Merged BCL and native panel verified',sha(part))

def upgrade(raw):
    assert sha(raw)==BASE and len(raw)==259207
    f=bcl(edit(raw[64:]))
    assert edit(bcl(f,True),True)==raw[64:]
    check(f,2)
    header=bytearray(raw[:64])
    struct.pack_into('>I',header,4,len(f)+64)
    struct.pack_into('>I',header,32,len(f))
    return bytes(header)+f

def install(z,cfg,edits,stage):
    raw=z.read(one.member)
    new=upgrade(raw)
    edits[one.member]=new
    cfg['dtbo_files']={one.member:sha(new)}
    cfg['marble_dtbo'].update(payload_sha256=sha(new),
        fingerprint=sha(new[40:64]+hashlib.sha256(new[64:]).digest()),
        source_release='Marble 89 native AOD request recovery')
    for prefix,page in zip(one.prefixes,(2048,4096)):
        name=prefix+'profile.json'
        profile=json.loads(z.read(name))
        prev=profile['trees']['dtbo']
        assert prev==sha(one.table(raw,page))
        profile['marble88_dtbo']=prev
        profile['trees']['dtbo']=sha(one.table(new,page))
        edits[name]=(json.dumps(profile,sort_keys=True,indent=2)+'\n').encode()
    stage=one.once(stage,'len(raw) != 259207','len(raw) != '+str(len(new)))
    stage=one.once(stage,BASE,sha(new))
    anchor='        (len(target_dtbo), target_dtbo_hash),'
    return one.once(stage,anchor,anchor+'\n        (259207, profile["marble88_dtbo"]),')

def verify(path):
    one.verify(path)
    with zipfile.ZipFile(path) as z, zipfile.ZipFile('base88.zip') as ref, tempfile.TemporaryDirectory() as tmp:
        raw=ref.read(one.member)
        new=z.read(one.member)
        assert upgrade(raw)==new
        assert [p for p in z.namelist() if z.open(p).read(4)==bytes.fromhex('d7b7ab1e')]==[one.member]
        body=ast.parse(z.read('stage/stage.py'))
        body.body=[n for n in body.body if isinstance(n,ast.FunctionDef) and n.name in ('validate_profile_source','marble_table')]
        ns=dict(hashlib=hashlib,json=json,struct=struct)
        exec(compile(body,'stage.py','exec'),ns)
        f=Path(tmp)/'dtbo'
        for prefix,page in zip(one.prefixes,(2048,4096)):
            dtb=ref.read(prefix+'dtb')
            assert z.read(prefix+'dtb')==dtb
            check_merged(dtb,new[64:])
            for data in (raw,new):
                table=one.table(data,page)
                f.write_bytes(table)
                assert ns['validate_profile_source']({'dtbo':f},z,prefix,sha(dtb))==prefix
                f.write_bytes(table[:-1]+bytes([table[-1]^1]))
                assert ns['validate_profile_source']({'dtbo':f},z,prefix,sha(dtb))==''
        import io
        for variant in ('rootless','nova'):
            with zipfile.ZipFile(io.BytesIO(z.read('payload/'+variant+'/components.zip'))) as c:
                check_merged(c.read(json.loads(c.read('recipe.json'))['vendor_boot']['dtb']),new[64:])
        print('Verified 88 upgrade, 89 reinstall, 2K/4K tamper rejection and reversible single-panel DTBO',sha(new))

if __name__=='__main__':
    verify(sys.argv[1])
