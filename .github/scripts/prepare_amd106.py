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
    edit("pack.py","KREL = '6.6.165-4k-marble-r1'","KREL = '6.6.167-4k-marble-r1'")
    edit("pack.py","6.6.165-r5.4.5.3-marble-build68","6.6.167-r5.4.5.3-marble-build68")
    edit("pack.py","    compile(text, 'stage.py', 'exec')", """    assert text.count('6.6.165') == 2
    text = text.replace('6.6.165','6.6.167')
    compile(text, 'stage.py', 'exec')""")
    edit("verify.py","6.6.165-4k-marble-r1","6.6.167-4k-marble-r1")
    hashes=json.loads(Path("digests.json").read_text())
    for name,old in [("rootless","5e4e460b59073cb29f37d394a8194b4defbae65e5b2a9379cf49a8357efbf622"),
                     ("nova","e86bfeac6916f19d7be4f741e30c110c3359e39968955b80ed603b8620467d31")]:
        assert hashes[name]==digest(name+".zip")
        edit("inputs.py",old,hashes[name])
    # Exact audit of both variants against the previous 3427 imports and
    # the single added ZRAM stack BIO cleanup, including CRC and export class.
    edit("inputs.py","assert len(row['used']) == 3427", """used = dict(row['used'])
    assert len(used)==3428 and sha(json.dumps(used,sort_keys=True).encode())==Path('kmi167.sha256').read_text()
    for line in Path('kmi167.tsv').read_text().splitlines():
        if line.startswith('#'): continue
        name,before,after=line.split()
        assert used[name][0]==after and before!=after
        used[name]=[before,*used[name][1:]]
    assert len(used) == 3428 and sha(json.dumps(used,sort_keys=True).encode()) == '73c02086b382397ffdf0671e8e211edab8a4f989d122d59ed2284b0dc1c47dcb'
    print('Marble 106 ZRAM cleanup import',used.pop('bio_uninit'))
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
            profile['amd_source_revision'] = '264c5ec491f56d0fea94a37e86b21b9ed78c453a'
            profile['kernel_source_revision'] = '828187e31c110a2b29df6927cf7e07aaaf287242'
            profile['stable_delta'] = '6.6.167'
            profile['goodix_suspend_reference'] = 'Evolution-X-Devices/kernel_xiaomi_sm8450-modules@6d7431efb8a676710e42f44f5c23652be9308abc'
            profile['marble90_module_backports'] = ["859dd89fd624626cfb1cc0e619d164560679e23c","f9a1bf6bbb7042b72db3253d8385f072e8657dc5","1da40ff18729a04f81fa497cd724896b1ff91ce9","fc19471aaffe6ae952336f4d2b53e5171ca7e8d0","23b85c726213345a8bf80744c17829a820c30ce1","cc3dc95e608ae776583f47df64a59e77dcf910d6","9d935b5174e2c1926098e9b652ab44160b9eba4f","0e2bc0c41071a8ccc2efdc5de7568069903a8620"]
            profile['marble90_reo_scope'] = 'submission only'
            profile['marble91_source_references'] = ["c72ebbe810d4acf485954bddc274bd88a1bfb2ed","b89dadab7fd9c6ba14e442e7760b848ce1adce8e","048f12de7ef80b8f506a929667d9be089b27568a","f564adaa9f71700fd71935dd32435490471b9ce0","a2e821869b0469830d0056bf7a8f9ce16aa7a621"]
            profile['marble91_display_scope'] = 'ESD on successful NOLP, native capped AOD'
            profile['bt_hal_backport'] = 'Evolution-X-Devices/kernel_xiaomi_sm8450-modules@6d7431efb8a676710e42f44f5c23652be9308abc'
            profile['wlan_overlay_revision'] = '264c5ec491f56d0fea94a37e86b21b9ed78c453a'
            profile['vendor_backports'] = ["ded5c61a38f630f16567bc0965794414577c6600","c19dd6721b4411904cf3b8c49294a834a92e7498","0a445c019cb4fd589fd416be0b111cfb05063595","45bec259b2b0004f3056a8b2bc32c19d97f51e42"]
            profile['wma_source_revision'] = 'df092649826393f34e593295791805498079217e'""")
        edit("pack.py","marble-build68","marble-build106")
elif sys.argv[1]=="launcher":
    edit("rebuild.py", "Select Rootless or Nova with volume keys", "Выберите кнопками громкости / Select Rootless or Nova with volume keys / 音量键选择")
    edit("rebuild.py", "Checking active slot and device", "Проверка слота и устройства / Checking active slot and device / 检查设备与槽位")
    edit("rebuild.py", "Checking metadata and OTA snapshots", "Проверка метаданных и OTA / Checking metadata and OTA snapshots / 检查元数据及 OTA 快照")
    edit("updater.c","6.6.165","6.6.167")
    edit("rebuild.py","    Path('install-r1.sh').write_text(script)", """    assert script.count('6.6.165') == 1
    script=script.replace('6.6.165','6.6.167')
    Path('install-r1.sh').write_text(script)""")
    edit("rebuild.py","5f910677eaa206029c92b749f0d60b6af30e0be32c874a7205b392c9aaa05647",digest("input.zip"))
    edit("rebuild.py","Marble 68r1:","Marble 106:")
    edit("updater.c","68r1 - starting","106 - starting")
    edit("updater.c","Marble68-","Marble106-")
    edit("updater.c","Marble 68r1 installer","Marble 106 installer")
    edit("smoke.py","68r1 - starting","106 - starting")
elif sys.argv[1]=="stage":
    edit("build.py","50ddb5a453ee69666dd35a6fee06d325b0745f85078fb0ddbedab2562948cf2c",digest("Marble68r1.zip"))
    p=Path("stage.patch")
    p.write_text(p.read_text().replace("Marble 68r2:", "Marble 106:"))
elif sys.argv[1]=="vendor":
    edit("os3.py","7b43394f56115a06b4871b46bf1debcccb1b07f6eb658dda5dd901be62d4b8d7",digest("Marble68r2.zip"))
    edit("os3.py","OS3: vendor can","Marble 106: vendor can")
    edit("os3.py","OS3: vendor covers","Marble 106: vendor covers")
else:
    raise SystemExit("Unknown phase")


