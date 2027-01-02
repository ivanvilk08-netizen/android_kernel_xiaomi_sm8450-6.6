from pathlib import Path
import sys,zipfile,hashlib,json,struct
sys.path.insert(0,str(Path('trial/stage').resolve()))
import stage as st
assert __debug__
with zipfile.ZipFile('previous.zip') as before, zipfile.ZipFile('Marble113-6.6.167-Combined-RC.zip') as z:
    st.release_inputs(z)
    cfg=json.loads(z.read('profile.json'))
    for old_hash in ["886dfb6e83a909975155b0c3dd5d6c77fa2a5716906fa0aa708d93580f1d5f9a","1eeb76f0c6276adaab6192c0cec3b350447e57d7f871393a1988815129daa737"]:
        assert st.known108(old_hash,cfg)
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
