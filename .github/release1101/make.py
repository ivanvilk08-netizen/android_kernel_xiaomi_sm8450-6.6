import zipfile,hashlib,copy,subprocess,json,io
from pathlib import Path
from guards import paired_modules,release_inputs
def sha(data):return hashlib.sha256(data).hexdigest()
def replace(data,old,new):
    if data.count(old)!=1: raise ValueError(old)
    return data.replace(old,new)
def build(src,out):
    with zipfile.ZipFile(src) as z:
        release_inputs(z)
        for v in ('nova','rootless'):
            with zipfile.ZipFile(io.BytesIO(z.read(f'payload/{v}/components.zip'))) as c:
                paired_modules(c,json.loads(c.read('recipe.json')),json.loads(z.read(f'payload/{v}/module-layout.json')))
        old=z.read('stage/stage.py')
        s=replace(old,b'def main():',Path('guards.py').read_bytes().split(b'\n',1)[1]+b'def main():')
        s=replace(s,b'        config = json.loads(archive.read("profile.json"))',b'        release_inputs(archive)\n        config = json.loads(archive.read("profile.json"))')
        start=s.index(b'        for label, count in (("vendor_boot", 86)')
        end=s.index(b'        recipe["vendor_boot"]["dtb_sha256"]',start)
        s=s[:start]+b'        paired_modules(components, recipe, metadata)\n'+s[end:]
        compile(s,'stage.py','exec')
        sh=z.read('install.sh')
        new=replace(sh,sha(old).encode(),sha(s).encode()).replace(b'Marble 110 ',b'Marble 110.1 ')
        new=replace(new,b'    ui "Verified restore ZIP: $saved"',b'''    ui "Verified restore ZIP: $saved"
    backup_sum=$(sum "$saved") || fail "Cannot checksum backup"
    ui "Restore SHA-256: $backup_sum"''')
        new=replace(new,b'snapshot_idle || fail "OTA snapshot state changed"',b'''if test "$mode" = install; then
    test -f "$saved" && test ! -L "$saved" && test "$(sum "$saved")" = "$backup_sum" ||
        fail "Restore ZIP changed after confirmation"
fi
snapshot_idle || fail "OTA snapshot state changed"''')
        subprocess.run(['sh','-n'],input=new,check=True)
        stub='META-INF/com/google/android/update-binary'
        launcher=replace(z.read(stub),sha(sh).encode()+b'  install.sh',sha(new).encode()+b'  install.sh')
        changes={stub:launcher,'stage/stage.py':s,'install.sh':new}
        with zipfile.ZipFile(out,'w') as w:
            for item in z.infolist():
                name=item.filename
                w.writestr(copy.copy(item),changes[name] if name in changes else z.read(name))
            audit=zipfile.ZipInfo('notices/Marble-110.1.md',(2027,1,1,0,0,0))
            w.writestr(audit,Path('MARBLE110.1.md').read_bytes())
        with zipfile.ZipFile(out) as w:
            for n in z.namelist():
                if w.read(n)!=(changes[n] if n in changes else z.read(n)):raise ValueError(n)
if __name__=='__main__':
    source=Path('Marble110-6.6.167-Combined.zip')
    if sha(source.read_bytes())!='954708cfcaef7860180744e58b0273372265b1352618fc07c622532581b7073d':
        raise ValueError('Marble 110 source digest')
    build(source,'Marble110.1-6.6.167-Combined.zip')
