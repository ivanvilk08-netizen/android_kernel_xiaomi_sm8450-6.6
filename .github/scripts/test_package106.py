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
    with zipfile.ZipFile('base105.zip') as previous_zip:
        for member in ('hardware/marble.dtbo', prefix+'dtb', 'profiles/os2-215-marble/dtb'):
            assert previous_zip.read(member)==z.read(member),member
    from hardware100 import audit
    from recovery102 import validate_usb
    validate_usb(merge(tree, z.read('hardware/marble.dtbo')[64:], 2))
    audit(merge(tree, z.read('hardware/marble.dtbo')[64:], 2))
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
        script = Path(__file__).with_name('code83.py').read_text()
        exec(script[:script.index("\nfor v in ('rootless','nova'):")])
        for v in ['nova','rootless']:
            before, after = extract('base92.zip',v), extract('base105.zip',v)
            candidate=extract(sys.argv[1],v)
            assert candidate.keys()==after.keys()
            diff=sorted(k for k in after if after[k]!=candidate[k])
            print(v,'changes since 105',diff,flush=True)
            if v=='nova': nova_diff=diff
            else: assert diff==nova_diff
            # 6.6.167 resets conntrack on all three MACsec receive paths.
            import os
            workflow=os.getenv('GITHUB_WORKFLOW_REF','').split('@')[0].split('/')[-1]
            expected_diff=['macsec']
            if workflow in ('marble108-build.yml','marble108-package.yml'):
                expected_diff=['governor_msm_adreno_tz','macsec','sched_walt']
            if workflow in ('marble111-package.yml','marble112-package.yml','marble113-package.yml'):
                expected_diff=['governor_msm_adreno_tz','macsec','msm_video','sched_walt','ufs_qcom','zram']
            assert diff==expected_diff,diff
            older = extract('base88.zip',v)
            assert older.keys()==after.keys()
            print(v,'changes since 88',sorted(k for k in older if older[k]!=after[k]))
            assert before.keys()==after.keys()
            delta = sorted(k for k in before if before[k]!=after[k])
            print(v,'executable-section changes from 92:',delta)
            # sky106 checks the new Goodix log marker and the recovery copy.
            # The 92 -> 100 marker changes rodata, not executable sections.
            assert before['goodix_ts'] == after['goodix_ts']
            assert older['goodix_ts'] != after['goodix_ts']
            expected = {'lpass_cdc_va_macro_dlkm', 'msm_drm', 'qca_cld3_qca6490',
                        'qcom_scm', 'msm_kgsl', 'sched_walt', 'msm_video'}
            config = Path('../marble68',v,'marble/artifacts/.config').read_text().splitlines()
            for symbol,name in [('SCSI_UFS_QCOM','ufs_qcom'),
                                ('DEVFREQ_GOV_QCOM_ADRENO_TZ','governor_msm_adreno_tz'),
                                ('ZRAM','zram')]:
                if 'CONFIG_'+symbol+'=m' in config and (symbol!='ZRAM' or 'CONFIG_ZRAM_MULTI_COMP=y' in config):
                    expected.add(name)
            previous=extract('base100.zip',v)
            assert previous.keys()==after.keys()
            updates={k for k in previous if previous[k]!=after[k]}
            print(v,'changes since 100',sorted(updates))
            extra={'msm_kgsl','ufs_qcom','sched_walt','governor_msm_adreno_tz','zram','msm_video'}
            base101=extract('base101.zip',v)
            assert base101.keys()==after.keys()
            actual={k for k in after if after[k]!=base101[k]}
            print(v,'changes since 101',sorted(actual))
            assert actual==extra, actual^extra
            baseline=extract('base104.zip',v)
            assert baseline.keys()==after.keys()
            changed={k for k in after if after[k]!=baseline[k]}
            print(v,'changes since 104', sorted(changed))
            assert changed=={'sched_walt','msm_kgsl','ufs_qcom','msm_video','zram'},changed
            if 'CONFIG_TYPEC_UCSI=m' in config:
                extra.add('typec_ucsi')
                expected.add('typec_ucsi')
            assert updates==extra,updates
            assert set(delta) == expected, (v, set(delta) ^ expected)
            if v=='nova': nova_delta=delta
            else: assert delta==nova_delta
        import json
        meta=json.loads(z.read('profile.json'))
        assert meta['stable_delta']=='6.6.167'
        assert meta['amd_source_revision']=='264c5ec491f56d0fea94a37e86b21b9ed78c453a'
        assert len(z.namelist())==len(set(z.namelist()))
        with zipfile.ZipFile('base100.zip') as base:
            assert z.read('hardware/marble.dtbo')!=base.read('hardware/marble.dtbo')
            for member in (prefix+'dtb','profiles/os2-215-marble/dtb'):
                assert z.read(member)==base.read(member),member
            for v in ('nova','rootless'):
                assert z.read('kernels/'+v)!=base.read('kernels/'+v)
        assert 'Выберите кнопками громкости' in z.read('install.sh').decode()
        assert meta['module_source_revision']=='65014260f19ab34922f2a3a2069a90fc0191bf95'
        assert meta['kernel_source_revision']=='828187e31c110a2b29df6927cf7e07aaaf287242'
        assert meta['marble90_module_backports']==["859dd89fd624626cfb1cc0e619d164560679e23c","f9a1bf6bbb7042b72db3253d8385f072e8657dc5","1da40ff18729a04f81fa497cd724896b1ff91ce9","fc19471aaffe6ae952336f4d2b53e5171ca7e8d0","23b85c726213345a8bf80744c17829a820c30ce1","cc3dc95e608ae776583f47df64a59e77dcf910d6","9d935b5174e2c1926098e9b652ab44160b9eba4f","0e2bc0c41071a8ccc2efdc5de7568069903a8620"]
        with zipfile.ZipFile('base91.zip') as prior:
            assert z.read('hardware/marble.dtbo')!=prior.read('hardware/marble.dtbo')
            for n in (prefix+'dtb',):
                assert z.read(n)==prior.read(n),n
        assert meta['bt_hal_backport'].endswith('@6d7431efb8a676710e42f44f5c23652be9308abc')
    print('106 generic preservation, R2 migration, stale DTB rejection and driver checks passed')
