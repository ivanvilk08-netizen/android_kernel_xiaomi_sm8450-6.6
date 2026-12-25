"""Adapt the verified 68r2 build for HyperOS 3 ports with a full super."""
from pathlib import Path
import hashlib, os, shutil, subprocess, zipfile

src = Path("Marble68r2.zip")
dst = Path("Marble68-OS3-3xx-test.zip")
assert hashlib.file_digest(src.open("rb"), "sha256").hexdigest() == "7b43394f56115a06b4871b46bf1debcccb1b07f6eb658dda5dd901be62d4b8d7"
shutil.copyfile(src, dst)

def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Unexpected source: " + old)
    return text.replace(old, new)

with zipfile.ZipFile(src) as z:
    changes = {}
    name = "stage/recipes.py"
    recipes = z.read(name).decode()
    changes[name] = replace(recipes, 'if partition == "vendor_dlkm":\n        # Match',
                            'if partition in ("vendor", "vendor_dlkm"):\n        # Match')
    name = "stage/stage.py"
    stage = z.read(name).decode()
    anchor = '        limits["vendor"] = vendor_target'
    changes[name] = replace(stage, anchor, '''        available = vendor_original - vendor_target
        if dlkm_growth > available:
            print(f"OS3: vendor can release {available} bytes; super must supply "
                  f"{dlkm_growth - available} additional bytes", flush=True)
        else:
            print(f"OS3: vendor covers DLKM growth of {dlkm_growth} bytes", flush=True)
''' + anchor)
    for name, text in changes.items():
        compile(text, name, "exec")
        p = Path(name)
        p.write_text(text)
        p.chmod(z.getinfo(name).external_attr >> 16 & 0o777)
        os.utime(p, (1798113600,)*2)
    subprocess.run(["zip","-q","-X","-0",dst,*changes],env=dict(os.environ,TZ="UTC"),check=True)
    with zipfile.ZipFile(dst) as new:
        assert z.namelist() == new.namelist() and new.testzip() is None
        assert new.getinfo("META-INF/com/google/android/update-binary").header_offset == 0
        for n in z.namelist():
            assert new.read(n) == (changes[n].encode() if n in changes else z.read(n)), n
            if n in changes:
                new.extract(n,"trial")
print(dst, hashlib.file_digest(dst.open("rb"),"sha256").hexdigest())
# Run the existing tests against the candidate and add 5.10 migration cases.
test = Path("test.py").read_text().replace(src.name,dst.name)
test = replace(test, '    for flags,variant in [(2,"nova"),(3,"rootless")]:\n        out=d/variant',
    '''    for version,flags,variant in [(b"6.6.165",2,"nova"),(b"6.6.165",3,"rootless"),
                                  (b"5.10.269",2,"nova"),(b"5.10.269",2,"rootless")]:
        kernel(version)
        mode = "full" if version.startswith(b"5.") else "overwrite-vendor"
        out=d/(version.decode()+variant)''')
test = replace(test, '        inspect("overwrite-vendor")\n        st.stage(z,cfg,spec,out,out,variant,expected_mode="overwrite-vendor")',
                     '        inspect(mode)\n        st.stage(z,cfg,spec,out,out,variant,expected_mode=mode)')
# Supply representative policy inputs to the real vendor rule merger.
test = replace(test, "    st.recipes.fs_stage=fs_fixture", r"""    st.recipes.fs_stage=fs_fixture
    import compat
    real_updates=compat.vendor_updates
    def policy_fixture(base,actions,rules):
        assert rules
        for path, additions in rules.items():
            dest=base/path
            dest.parent.mkdir(parents=True,exist_ok=True)
            data=["# synthetic vendor policy"]
            if path.endswith("vendor_file_contexts"):
                for i,line in enumerate(additions):
                    data.append("/vendor/bin/example%d "%i + line.split()[-1])
            dest.write_text("\n".join(data)+"\n")
        result,updates=real_updates(base,actions,rules)
        assert updates
        for path,blob in updates.items():
            assert blob.startswith(b"# synthetic vendor policy")
            assert compat.merge_rules(blob,rules[path],path)==blob
        print("Verified synthetic vendor rule merge",sorted(updates))
        return result,updates
    compat.vendor_updates=policy_fixture""")
Path("test_os3.py").write_text(test)
# Compare both vendor profiles on the same real module bytes and verify readback.
fixture = Path("../marble68/erofs_test.py").read_text()
fixture = replace(fixture, '"vendor_dlkm",image) as bundle:', '"vendor",image) as bundle:')
fixture = replace(fixture, '    for variant in ("rootless","nova"):\n        fixture(archive,variant)',
    '''    current = recipes.erofs_tar
    import old_recipes as baseline
    for profile in (baseline.erofs_tar, current):
        recipes.erofs_tar = profile
        fixture(archive,"rootless")
        Path("rootless.img").rename(profile.__module__+".img")
    old, new = (Path(f.__module__+".img").stat().st_size for f in (baseline.erofs_tar,current))
    print("vendor profile comparison on identical module fixture", old, new, "saved", old-new)
    assert new <= old''')
Path("vendor_test.py").write_text(fixture)
Path("old_recipes.py").write_text(recipes)
