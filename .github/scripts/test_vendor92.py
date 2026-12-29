"""Run against the final installer on an unprivileged arm64 runner."""
from pathlib import Path
import hashlib,io,json,struct,subprocess,sys,zipfile
sys.path.insert(0,str(Path('trial/stage').resolve()))
import stage as st, image_layout as im, recipes as rp, module_deps as md
def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("vendor_boot corruption accepted")
def sha(s): return hashlib.sha256(s).hexdigest()
def fixture(dtb):
    h=bytearray(4096)
    h[:8]=b'VNDRBOOT'
    raw=im.make_cpio({'init':([1,33261,0,0,1,0,0,0,0,0,0,5,0],b'test init')})
    ram=subprocess.check_output(['lz4','-l','-9','-c'],input=raw)
    bc=b'androidboot.test=1\n'
    struct.pack_into('<II',h,8,4,4096)
    struct.pack_into('<I',h,24,len(ram))
    struct.pack_into('<II',h,2096,2128,len(dtb))
    struct.pack_into('<IIII',h,2112,108,1,108,len(bc))
    return bytes(h)+im.pad(ram)+im.pad(dtb)+im.pad(struct.pack('<I',len(ram))+bytes(104))+im.pad(bc)

with zipfile.ZipFile(sys.argv[1]) as z:
    prefix='profiles/hypert-os406-marble/'
    dtb=z.read(prefix+'dtb')
    data=fixture(dtb)
    size=96<<20
    # Sparse partition, with the original payload followed by unused space.
    import tempfile
    with tempfile.TemporaryFile() as f:
        f.write(data)
        f.truncate(size)
        f.seek(0)
        probe=st.marble_vendor_read(f,size)
        assert f.tell()==len(data) and probe==data
        assert im.vendor_parts(probe)[2]==dtb
        print('92 vendor_boot preflight fixture: bytes read',2128+len(probe),'partition',size)
    reject(lambda:st.marble_vendor_read(io.BytesIO(data[:-1]),size))
    reject(lambda:st.marble_vendor_read(io.BytesIO(data),len(data)-1))
    for pos in (24,2100,2116,2124):
        bad=bytearray(data)
        struct.pack_into('<I',bad,pos,0xffffffff)
        reject(lambda:st.marble_vendor_read(io.BytesIO(bad),size))
    for variant in ('rootless','nova'):
        layout=json.loads(z.read('payload/'+variant+'/module-layout.json'))
        with zipfile.ZipFile(io.BytesIO(z.read('payload/'+variant+'/components.zip'))) as a:
            rec=json.loads(a.read('recipe.json'))
            view=md.resolve_components(a,rec,layout,None,rp.payload)
            rec['vendor_boot']['dtb_sha256']=sha(dtb)
            rebuilt=rp.boot_stage(view,data,rec['vendor_boot'],target_dtb=dtb,module_metadata=layout['vendor_boot'])
            assert st.marble_vendor_verify(data,rebuilt,dtb,size)==rebuilt
            reject(lambda:st.marble_vendor_verify(data,rebuilt,b'wrong',size))
            reject(lambda:st.marble_vendor_verify(data,rebuilt,dtb,len(rebuilt)-1))
            reject(lambda:st.marble_vendor_verify(data,rebuilt.replace(b'androidboot.test=1',b'androidboot.test=0'),dtb,size))
            _,ram,actual,_,bc=im.vendor_parts(rebuilt)
            entries=im.parse_cpio(im.raw_cpio(ram))
            assert bc==b'androidboot.test=1\n' and actual==dtb and entries['init'][1]==b'test init'
            mods={p:v for p,v in rec['vendor_boot']['paths'].items() if p.endswith('.ko')}
            assert len(mods)==86
            for p,action in mods.items():
                assert entries[p][1]==rp.payload(view,action),p
            print('92 vendor_boot',variant,'86 modules, init, DTB, bootconfig and negative tests passed')
