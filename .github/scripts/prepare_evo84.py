"""Bind the 68-series installer checks to a specific, verified CI run."""
import hashlib, json, os, sys
from pathlib import Path

def edit(path, old, new):
    p=Path(path)
    text=p.read_text()
    if text.count(old)!=1:
        raise ValueError(f"{path}: expected exactly one {old!r}")
    p.write_text(text.replace(old,new))

def digest(path):
    with open(path,"rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

if sys.argv[1]=="inputs":
    edit("pack.py","KREL = '6.6.165-4k-marble-r1'","KREL = '6.6.166-4k-marble-r1'")
    edit("pack.py","6.6.165-r5.4.5.3-marble-build68","6.6.166-r5.4.5.3-marble-build68")
    edit("pack.py","    compile(text, 'stage.py', 'exec')", """    assert text.count('6.6.165') == 2
    text = text.replace('6.6.165','6.6.166')
    compile(text, 'stage.py', 'exec')""")
    edit("verify.py","6.6.165-4k-marble-r1","6.6.166-4k-marble-r1")
    edit("pack.py","65014260f19ab34922f2a3a2069a90fc0191bf95","6d7431efb8a676710e42f44f5c23652be9308abc")
    hashes=json.loads(Path("digests.json").read_text())
    for name,old in [("rootless","5e4e460b59073cb29f37d394a8194b4defbae65e5b2a9379cf49a8357efbf622"),
                     ("nova","e86bfeac6916f19d7be4f741e30c110c3359e39968955b80ed603b8620467d31")]:
        assert hashes[name]==digest(name+".zip")
        edit("inputs.py",old,hashes[name])
    # Exact audit of both variants against the previous 3427 imports and
    # the single added ZRAM stack BIO cleanup, including CRC and export class.
    edit("inputs.py","assert len(row['used']) == 3427", """used = dict(row['used'])
    assert len(used)==3432 and sha(json.dumps(used,sort_keys=True).encode())=='89525e94c30f743769efe4efcfd78f25a589441cc8e134f19ecf2c2bfa699a85'
    for name in ('__rt_mutex_init','rt_mutex_lock','rt_mutex_unlock','rt_mutex_trylock'):
        assert used.pop(name)[1]=='EXPORT_SYMBOL_GPL'
    for line in Path('../scripts/evo84.tsv').read_text().splitlines():
        name,before,after=line.split()
        assert used[name][0]==after
        used[name]=[before,*used[name][1:]]
    # bio_uninit was added after the original 3427-entry reference.
    # Reconstruct the verified Marble 83 JSON in memory only.
    assert used['bio_uninit']==['0xb3ef8ac1','EXPORT_SYMBOL']
    used['bio_uninit']=['0x33d28d73','EXPORT_SYMBOL']
    assert len(used) == 3428 and sha(json.dumps(used,sort_keys=True).encode()) == '73c02086b382397ffdf0671e8e211edab8a4f989d122d59ed2284b0dc1c47dcb'
    print('Marble 84 ZRAM cleanup import',used.pop('bio_uninit'))
    # Reconstruct the prior release contract as a second check.
    for line in Path('../scripts/kmi166.tsv').read_text().splitlines():
        name,before,after,*kind=line.split()
        assert used[name]==[after,*kind]
        used[name]=[before,*kind]
    assert sha(json.dumps(used,sort_keys=True).encode()) == 'e18b8d9e29a57f561aef1ddce0d5f11d38af1668d59cb614c703d0d558098d04'
    assert len(used) == 3427""")
    edit("verify.py","51582236980",os.environ["BUILD_ID"])
    if os.environ["BUILD_ID"]!="51582236980":
        edit("pack.py","profile['module_source_revision'] = MODULE_REV",
             """profile['module_source_revision'] = MODULE_REV
            profile['wlan_overlay_revision'] = '264c5ec491f56d0fea94a37e86b21b9ed78c453a'
            profile['kernel_source_revision'] = '964348b15c07c1619c63179d498f146d6d443429'
            profile['thermal_dts_revision'] = 'df72d9ecda1764dfdacd84ef5049da31447ef248'
            profile['hyperos_bridge'] = 'marble83-display-goodix'
            profile['driver_family'] = 'Evolution X 6.6 HyperOS 4 Marble'
            profile['wma_source_revision'] = 'df092649826393f34e593295791805498079217e'""")
        edit("pack.py","marble-build68","marble-build84")
elif sys.argv[1]=="launcher":
    edit("updater.c","6.6.165","6.6.166")
    edit("rebuild.py","    Path('install-r1.sh').write_text(script)", """    assert script.count('6.6.165') == 1
    script=script.replace('6.6.165','6.6.166 EvoX / HyperOS 4')
    Path('install-r1.sh').write_text(script)""")
    edit("rebuild.py","5f910677eaa206029c92b749f0d60b6af30e0be32c874a7205b392c9aaa05647",digest("input.zip"))
    edit("rebuild.py","Marble 68r1:","Marble 84:")
    edit("updater.c","68r1 - starting","84 - starting")
    edit("updater.c","Marble68-","Marble84-")
    edit("updater.c","Marble 68r1 installer","Marble 84 installer")
    edit("smoke.py","68r1 - starting","84 - starting")
elif sys.argv[1]=="stage":
    edit("build.py","50ddb5a453ee69666dd35a6fee06d325b0745f85078fb0ddbedab2562948cf2c",digest("Marble68r1.zip"))
    p=Path("stage.patch")
    p.write_text(p.read_text().replace("Marble 68r2:", "Marble 84:"))
elif sys.argv[1]=="vendor":
    edit("os3.py","7b43394f56115a06b4871b46bf1debcccb1b07f6eb658dda5dd901be62d4b8d7",digest("Marble68r2.zip"))
    edit("os3.py","OS3: vendor can","Marble 84: vendor can")
    edit("os3.py","OS3: vendor covers","Marble 84: vendor covers")
else:
    raise SystemExit("Unknown phase")
