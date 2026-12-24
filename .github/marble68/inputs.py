from pathlib import Path
import sys, zipfile, hashlib, subprocess, gzip, json

def sha(data):
    return hashlib.sha256(data).hexdigest()
for variant, digest in [('nova', 'e86bfeac6916f19d7be4f741e30c110c3359e39968955b80ed603b8620467d31'), ('rootless', '5e4e460b59073cb29f37d394a8194b4defbae65e5b2a9379cf49a8357efbf622')]:
    path = Path(variant + '.zip')
    if sha(path.read_bytes()) != digest:
        raise ValueError(variant + ' zip mismatch')
    with zipfile.ZipFile(path) as a:
        if len(set(a.namelist())) != len(a.namelist()) or a.testzip():
            raise ValueError('bad input archive')
        a.extractall(variant)
    root = Path(variant)
    folder = next(root.rglob('SHA256SUMS')).parent
    print(variant, folder)
    if not (folder / '.config').exists():
        data = (folder / 'Image').read_bytes()
        start = data.index(b'IKCFG_ST\x1f\x8b') + 8
        end = data.index(b'IKCFG_ED', start)
        cfg = gzip.decompress(data[start:end])
        assert [sha(cfg), '.config'] in [s.split() for s in (folder / 'SHA256SUMS').read_text().splitlines()]
        (folder / '.config').write_bytes(cfg)
        print('IKCONFIG', sha(cfg))
    subprocess.run(['sha256sum', '-c', 'SHA256SUMS'], cwd=folder, check=True)
    rep = json.loads(next(root.rglob('kmi.json')).read_text())
    row, = rep['sets']
    print(row.keys(), rep['checks'])
    assert row['image'] == sha((folder / 'Image').read_bytes()) and row['certificate'] == sha((folder / 'certs/signing_key.x509').read_bytes())
    assert len(row['used']) == 3427 and row['early'] == 86 and (row['modules'] == 441)
    assert {str(x['source']) for x in rep['checks']} == {'0', 'frozen'} and all((x['kmi'] == 'STATIC_MATCH' for x in rep['checks']))
