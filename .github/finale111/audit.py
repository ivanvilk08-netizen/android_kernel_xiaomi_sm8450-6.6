from pathlib import Path
import sys
sys.path[:0]=[str(Path('../scripts').resolve()),str(Path('trial/stage').resolve())]
import stage as st
import recovery102,hardware100,tree79
exec(Path('../scripts/recovery167.py').read_text().split('path=Path(sys.argv[1])')[0])
assert __debug__
with zipfile.ZipFile('Marble111-6.6.167-Finale.zip') as z:
    tree=z.read('profiles/hypert-os406-marble/dtb')
    assert tree==z.read('profiles/os2-215-marble/dtb')
    nodes=tree79.merge(tree,z.read('hardware/marble.dtbo')[64:],2)
    hardware100.audit(nodes)
    recovery102.validate_usb(nodes)
    check(z,Path('trial/stage'))
    for v,suffix,expected in [('nova','-nova','aae794ba2281e18f83dd6594972569f2d2a5d887c476a3b7496a1dfd172fd52b'),
                              ('rootless','','9d7310edcb036a69e54473368f1337029c7aa0c96b43cd522b23c8b22d3e2e88')]:
        kernel=z.read('kernels/'+v)
        assert sha(kernel)!=expected and st.kernel_name(kernel)=='6.6.167-4k-marble-r1'
        cfg=json.loads(z.read('profile.json'))
        assert st.known108(expected,cfg) and st.known108(sha(kernel),cfg)
        assert kernel==Path('../marble68',v,'marble/artifacts/Image').read_bytes()
        assert sha(kernel)==cfg['run50836339879'][v]['image']
        print(v,'kernel',sha(kernel))
        print(re.search(rb'Linux version [^\x00\n]+',kernel)[0][:240])
        assert not st.known108('0'*64,cfg)
        r=ramdisk(z.read(member+suffix))
        a,b=locate(r)
        recovery102.check(r[a:b])
        current=modules(z,v)
        assert len(current)==441
        copies=[r[i:j] for n,p,i,j,e in records(r) if n.endswith('/goodix_ts.ko') and n.startswith('lib/modules/6.6/')]
        assert copies==[current['goodix_ts']]
        for version in ('5.10.269','6.6.167'):
            header=bytearray(4096)
            header[:8]=b'ANDROID!'
            old=bytes(56)+b'ARM\x64Linux version '+version.encode()+b' (test)'
            ram=b'test-ramdisk'*512
            struct.pack_into('<II',header,8,len(old),len(ram))
            struct.pack_into('<I',header,20,1584)
            struct.pack_into('<I',header,40,4)
            path=Path('trial/source.img')
            path.write_bytes(header+st.pad(old)+ram)
            result=st.patch_boot(path,kernel,overwrite=version.startswith('6.6'))
            assert st.boot_parts(result)[1:]==(kernel,ram)
            path.write_bytes(path.read_bytes()[:-1])
            try:st.patch_boot(path,kernel,overwrite=version.startswith('6.6'))
            except ValueError:pass
            else:raise AssertionError('truncated ramdisk')
        print(v,'boot v4 migration and update, Goodix, USB, 441 modules OK')
