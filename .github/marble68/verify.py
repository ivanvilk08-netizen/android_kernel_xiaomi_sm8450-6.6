import os, sys, zipfile, io, json, hashlib, struct, subprocess, csv, tempfile
from pathlib import Path
sys.path.insert(0, str(Path('trial/stage').resolve()))
import stage as st, recipes as rp, image_layout as im, module_deps as md, compat

def sha(data):
    return hashlib.sha256(data).hexdigest()

def fail(fn):
    try:
        fn()
    except (ValueError, AssertionError):
        return
    raise AssertionError('Expected rejection')

def stamp(buf, offset, *vals):
    struct.pack_into('<' + 'I' * len(vals), buf, offset, *vals)

def vendor(dtb):
    h = bytearray(4096)
    h[:8] = b'VNDRBOOT'
    data = im.make_cpio({'init': ([1, 33261, 0, 0, 1, 0, 0, 0, 0, 0, 0, 5, 0], b'test init')})
    ram = subprocess.check_output(['lz4', '-l', '-9', '-c'], input=data)
    bc = b'androidboot.test=1\n'
    stamp(h, 8, 4, 4096)
    stamp(h, 24, len(ram))
    stamp(h, 2096, 2128, len(dtb))
    stamp(h, 2112, 108, 1, 108, len(bc))
    table = bytearray(108)
    stamp(table, 0, len(ram))
    return bytes(h) + im.pad(ram) + im.pad(dtb) + im.pad(bytes(table)) + im.pad(bc)

def boot(k):
    h = bytearray(4096)
    h[:8] = b'ANDROID!'
    ram = b'ramdisk preserved'
    stamp(h, 8, len(k), len(ram))
    stamp(h, 20, 1584)
    stamp(h, 40, 4)
    return bytes(h) + im.pad(k) + im.pad(ram)
with zipfile.ZipFile('build68.zip') as z, tempfile.TemporaryDirectory() as d:
    d = Path(d)
    cfg = json.loads(z.read('profile.json'))
    assert cfg['developer_actions_run'] == 51582236980 and cfg['replace_module_sets'] and cfg['preserve_disabled_avb']
    assert sha(z.read('recovery/skyward-v4')) == cfg['recovery_payload_sha256']
    assert sha(z.read('recovery/skyward-avb-footer')) == cfg['recovery_footer_sha256']
    h, _, _ = st.avb_info(Path('recovery.img'))
    assert h.flags == 0 and h.rollback_index >= 1
    assert [st.avb_verification_disabled(i) for i in range(4)] == [False, False, True, True]
    for path, digest in cfg['dtbo_files'].items():
        assert sha(z.read(path)) == digest
    prefix = 'profiles/hypert-os406-marble/'
    dtb = z.read(prefix + 'dtb')
    other = z.read('hardware/dtbo')
    source = {'dtbo': d / 'dtbo', 'vendor_boot': d / 'vendor_boot', 'boot': d / 'boot'}
    source['dtbo'].write_bytes(z.read('hardware/universal-ports-dtbo'))
    assert compat.dtbo_fingerprint(source['dtbo']) == cfg['universal_dtbo']['fingerprint']
    for pref in ('', prefix, 'profiles/os2-215-marble/'):
        profile = json.loads(z.read(pref + 'profile.json')) if pref else None
        st.prepare_dtbo_payload(source, z, pref, cfg, profile, None, None, {'dtbo': 24 << 20}, d / 'staged')
        assert (d / 'staged').read_bytes() == z.read(pref + 'dtbo' if pref else 'hardware/universal-ports-dtbo')
        if pref:
            assert st.validate_profile_source({'dtbo': d / 'staged'}, z, pref, sha(dtb)) == pref
            assert not st.validate_profile_source({'dtbo': d / 'staged'}, z, pref, '0' * 64)
    fail(lambda: st.prepare_dtbo_payload(source, z, '', cfg, None, None, None, {'dtbo': 4096}, d / 'small'))
    print('DTBO profiles, fallback, undersized partition rejection OK')
    for v, b in cfg['run50836339879'].items():
        ad = Path(v) / 'marble/artifacts'
        k = z.read('kernels/' + v)
        assert k == (ad / 'Image').read_bytes() and sha(k) == b['image']
        assert sha((ad / 'certs/signing_key.x509').read_bytes()) == b['cert']
        assert st.kernel_name(k) == '6.6.165-4k-marble-r1'
        source['boot'].write_bytes(boot(Path('srczip/kernels', v).read_bytes()))
        patched = st.patch_boot(source['boot'], k, overwrite=True)
        assert len(patched) < 192 << 20 and im.boot_parts(patched)[1:] == (k, b'ramdisk preserved')
        assert sha(z.read(f'payload/{v}/module-layout.json')) == b['layout']
        layout = json.loads(z.read(f'payload/{v}/module-layout.json'))
        p = f'payload/{v}/components.zip'
        assert sha(z.read(p)) == b['components']
        signed = {row['name']: row['sha256'] for row in csv.DictReader(open(ad / 'verified-modules.tsv'), delimiter='\t')}
        with io.BufferedReader(st.StoredMember(z, p)) as member, zipfile.ZipFile(member) as a:
            assert not a.testzip() and len(set(a.namelist())) == len(a.namelist())
            rec = json.loads(a.read('recipe.json'))
            assert rec['vendor_boot']['dtb'] == 'dtb/' + b['dtb']
            generic = rp.payload(a, {'payload': rec['vendor_boot']['dtb']})
            assert generic != dtb
            view = md.resolve_components(a, rec, layout, None, rp.payload)
            for label, actions, total in [('vendor_boot', rec['vendor_boot']['paths'], 86), ('vendor_dlkm', rec['filesystem']['vendor_dlkm'], 441)]:
                assert set(layout[label]) == set(actions)
                mods = {}
                for path, action in actions.items():
                    data = rp.payload(view, action)
                    meta = layout[label][path]
                    assert len(data) == meta[6] if label == 'vendor_boot' else sha(data) == meta['sha256'], path
                    if path.endswith('.ko'):
                        assert sha(data) == signed[Path(path).name]
                        name, hard, aliases, soft = md.module_info(data)
                        mods[name] = hard
                assert len(mods) == total and all((set(edges) <= mods.keys() for edges in mods.values()))
                print(v, label, total, 'module hashes and dependencies verified')
            for pref, upgrade, orig, want in [(prefix, True, generic, dtb), ('', True, dtb, dtb), ('', False, dtb, generic)]:
                payload = vendor(orig)
                tgt = st.select_vendor_dtb(z, pref, upgrade, payload, sha(orig))
                rec['vendor_boot']['dtb_sha256'] = sha(orig)
                rebuilt = rp.boot_stage(view, payload, rec['vendor_boot'], target_dtb=tgt, module_metadata=layout['vendor_boot'])
                _, ram, actual, _, bc = im.vendor_parts(rebuilt)
                assert len(rebuilt) < 96 << 20 and actual == want and (bc == b'androidboot.test=1\n')
                entries = im.parse_cpio(im.raw_cpio(ram))
                assert entries['init'][1] == b'test init'
                assert sum((p.endswith('.ko') for p in entries)) == 86
                assert all((sha(body) == signed[Path(p).name] for p, (_, body) in entries.items() if p.endswith('.ko')))
                print(v, 'vendor_boot sample', len(rebuilt), sha(actual)[:12])
            fail(lambda: st.select_vendor_dtb(z, '', True, payload, '0' * 64))
print('PASS')
