"""Exercise the actual installer selector without opening any device."""
import ast, hashlib, sys, zipfile
from tree79 import merge

def vendor_parts(data):
    return None, None, data

with zipfile.ZipFile(sys.argv[1]) as z:
    body = ast.parse(z.read('stage/stage.py'))
    body.body = [f for f in body.body if isinstance(f, ast.FunctionDef) and f.name == 'select_vendor_dtb']
    exec(compile(body, 'stage.py', 'exec'))
    prefix = 'profiles/hypert-os406-marble/'
    tree = z.read(prefix + 'dtb')
    assert tree == z.read('profiles/os2-215-marble/dtb')
    merge(tree, z.read('hardware/marble.dtbo')[64:], 2)
    assert select_vendor_dtb(z, prefix, True, b'', '') == tree
    other = b'generic-existing-tree'
    digest = hashlib.sha256(other).hexdigest()
    assert select_vendor_dtb(z, '', True, other, digest) == other
    try:
        select_vendor_dtb(z, '', True, other + b'!', digest)
    except ValueError:
        pass
    else:
        raise AssertionError('Changed vendor_boot accepted')
    with zipfile.ZipFile('base86.zip') as old:
        evo = old.read(prefix + 'dtb')
        assert evo != tree
        assert select_vendor_dtb(z, '', True, evo, hashlib.sha256(evo).hexdigest()) == tree
        # Reuse the audited executable-section parser, excluding its CLI.
        from pathlib import Path
        script = Path(__file__).with_name('code84.py').read_text()
        exec(script[:script.index("\nfor v in ('rootless','nova'):")])
        for v in ['nova','rootless']:
            before, after = extract('base86.zip',v), extract(sys.argv[1],v)
            assert before.keys()==after.keys()
            delta = sorted(k for k in before if before[k]!=after[k])
            print(v,'executable-section changes from 86:',delta)
            assert {'sched_walt','msm_drm'} <= set(delta)
    print('87 generic preservation, R2 migration, stale DTB rejection and WALT and display driver changes passed')
