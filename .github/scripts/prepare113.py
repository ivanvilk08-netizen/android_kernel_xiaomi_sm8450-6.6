"""Adapt the 111 installer in an isolated CI checkout."""
import zipfile,hashlib
from pathlib import Path
assert __debug__
def sha(b):return hashlib.sha256(b).hexdigest()
def swap(s,a,b):
    if s.count(a)!=1: raise ValueError(a)
    return s.replace(a,b)
with zipfile.ZipFile('previous.zip') as z:
    assert sha(Path('previous.zip').read_bytes())=='99a6d3aa53bb7bd080da69c0a513db523c452a7fb45ecb14f5c701ba8e4d2f42'
    old={sha(z.read('kernels/'+v)):'111 '+v for v in ['nova','rootless']}
    assert len(old)==2
    old.update({"886dfb6e83a909975155b0c3dd5d6c77fa2a5716906fa0aa708d93580f1d5f9a":"112 nova","1eeb76f0c6276adaab6192c0cec3b350447e57d7f871393a1988815129daa737":"112 rootless"})
    assert len(old)==4
for name in ['combined.sh','combined_stage.py','package.py','libraries.py','audit.py','test_combined.py','compare.py']:
    p=Path(name)
    s=p.read_text().replace('Marble111-6.6.167-Finale.zip','Marble113-6.6.167-Combined-RC.zip')
    if name in ['combined.sh','combined_stage.py','package.py']:
        import re
        s=re.sub(r'(?<![a-f0-9])111(?![a-f0-9])','113',s)
        s=s.replace('FINALE','Combined RC').replace('Marble-111.md','Marble-113.md')
    if name=='combined_stage.py':
        s=swap(s,'    previous = {','    previous = {\n'+''.join('        '+repr(h)+',\n' for h in old))
        s=swap(s,'    known_builds = {','    known_builds = {\n'+''.join('        '+repr(h)+': '+repr(v)+',\n' for h,v in old.items()))
        s=swap(s,'        if struct.unpack_from(">I", header, 24)[0] == 4096:', '''        if installed_page(header,limits["dtbo"]) == 4096:''')
        s=swap(s,'def prepare_dtbo_payload(','''def installed_page(header, capacity):
    if len(header) != 32:
        raise ValueError("Short DTBO table")
    magic, size, hdr, entry, count, offset, page, version = struct.unpack(">8I", header)
    if (magic != 0xd7b7ab1e or not 32 <= hdr <= offset or entry < 32 or
            not count or offset + count * entry > size or size > capacity or
            page not in (2048, 4096)):
        raise ValueError("Invalid DTBO geometry")
    return page


def prepare_dtbo_payload(''')
        s=swap(s,'    for path in drivers(early):','''        with package.open(late[path]["payload"]) as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != fingerprint:
                raise ValueError("Damaged vendor driver: " + path)
    for path in drivers(early):''')
    if name=='compare.py':
        s=s.replace('vs 110.1','vs 111')
    p.write_text(s)
p=Path('inventory.py')
p.write_text(p.read_text().replace('110.1','111').replace('компиляции 108','компиляции 113').replace('сверка публикации','сверка пакета'))
Path('intro.md').write_text("""# Marble 113 Combined RC • Linux 6.6.167
Nova and Rootless. Shorter repeat boosts in balanced and gaming mode. First press unchanged.
Gaming GPU idle release after six idle intervals at 120 Hz. No automatic game detection.
Video decoder bandwidth expiry, storage QoS cleanup and early rejection of mixed ZRAM pages.
Keep the restore ZIP and a copy off the phone. Installer includes Skyward recovery.
Universal 111 panel and touch configuration retained. Updated module sets.
No on-device tests. Boot, recovery, battery and game performance remain unverified.

| # | Area | Evidence | Limits |
|---|---|---|---|
""")
