from pathlib import Path
import zipfile
assert __debug__
code=Path('../scripts/code83.py').read_text().split("\nfor v in ('rootless','nova'):")[0]
exec(compile(code,'code83.py','exec'))
prev='previous.zip'
new='Marble111-6.6.167-Finale.zip'
wanted={'sched_walt','governor_msm_adreno_tz','msm_video','ufs_qcom','zram'}
with zipfile.ZipFile(prev) as a, zipfile.ZipFile(new) as b:
    for path in ['hardware/marble.dtbo','profiles/hypert-os406-marble/dtb','profiles/os2-215-marble/dtb','vendor-rules.json']:
        assert a.read(path)==b.read(path),path
    for v in ('rootless','nova'):
        assert a.read('kernels/'+v)!=b.read('kernels/'+v)
        left,right=extract(prev,v),extract(new,v)
        assert left.keys()==right.keys()
        changed={k for k in left if left[k]!=right[k]}
        print(v,'executable module changes vs 110.1',sorted(changed),flush=True)
        assert changed==wanted,changed^wanted
