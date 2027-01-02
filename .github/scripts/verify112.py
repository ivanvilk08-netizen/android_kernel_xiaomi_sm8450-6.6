from pathlib import Path
import sys,zipfile,hashlib,json,struct
sys.path.insert(0,str(Path('trial/stage').resolve()))
import stage as st
assert __debug__
with zipfile.ZipFile('previous.zip') as before, zipfile.ZipFile('Marble112-6.6.167-Combined-RC.zip') as z:
    st.release_inputs(z)
    cfg=json.loads(z.read('profile.json'))
    for v in ['nova','rootless']:
        assert st.known108(hashlib.sha256(before.read('kernels/'+v)).hexdigest(),cfg)
        assert z.read('kernels/'+v)==Path('../marble68',v,'marble/artifacts/Image').read_bytes()
    for prefix,page in [('',2048),('profiles/os2-215-marble/',4096)]:
        raw=st.marble_table(z,prefix)
        assert raw[64:]==before.read('hardware/marble.dtbo')[64:]
        assert st.installed_page(raw[:32],len(raw))==page
        for offset,n in [(0,0),(4,len(raw)+1),(8,0),(12,0),(16,0),(20,0),(24,123)]:
            bad=bytearray(raw[:32])
            struct.pack_into('>I',bad,offset,n)
            try:st.installed_page(bad,len(raw))
            except ValueError:continue
            raise AssertionError((offset,n))
