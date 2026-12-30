"""Cross-check the two full signed driver packages against the pinned 105 contract."""
from pathlib import Path
import hashlib,json,re,zipfile

def digest(d):
    return hashlib.sha256(json.dumps(d,sort_keys=True).encode()).hexdigest()

def previous(source,delta):
    d={}
    for line in Path(source).read_text().splitlines():
        crc,name,owner,*kind=line.split()
        if owner=='vmlinux':
            assert name not in d
            d[name]=[crc,*kind]
    assert digest(d)=='e18b8d9e29a57f561aef1ddce0d5f11d38af1668d59cb614c703d0d558098d04'
    for line in Path(delta).read_text().splitlines():
        name,a,b,*kind=line.split()
        assert d[name]==[a,*kind]
        d[name]=[b,*kind]
    d['bio_uninit']=['0x33d28d73','EXPORT_SYMBOL']
    assert digest(d)=='73c02086b382397ffdf0671e8e211edab8a4f989d122d59ed2284b0dc1c47dcb'
    return d

def check(old,nova,rootless):
    assert nova==rootless and old.keys()==nova.keys()
    changes=[]
    for name in sorted(old):
        a,*kind=old[name]
        b,*other=nova[name]
        assert kind==other and re.fullmatch('0x[0-9a-f]{8}',b),name
        if a!=b: changes.append(f'{name} {a} {b}')
    return changes

def imports(v):
    with zipfile.ZipFile(v+'.zip') as z:
        path,=[n for n in z.namelist() if n.split('/')[-1]=='kmi.json']
        row,=json.loads(z.read(path))['sets']
        return row['used']

if __name__=='__main__':
    old=previous('kmi165.tsv',Path(__file__).with_name('kmi166.tsv'))
    nova=imports('nova')
    changes=check(old,nova,imports('rootless'))
    assert len(changes)==2341 and digest(nova)=="b2b13a8a81005a88190445682b5b3ff281d1ec5e1d4d0ebc8a24feb94c2cbf3f"
    print('KMI 167',digest(nova),'changed CRCs',len(changes))
    Path('kmi167.tsv').write_text(''.join(x+'\n' for x in changes))
    Path('kmi167.sha256').write_text(digest(nova))
