from pathlib import Path
source=Path("erofs_test.py").read_text().split('with zipfile.ZipFile("build68.zip")')[0]
assert source.count('"vendor_dlkm",image) as bundle:')==1
source=source.replace('"vendor_dlkm",image) as bundle:', '"vendor_dlkm",image,codec) as bundle:')
source=source.replace('        actual={p.relative_to','''        native=recipes.inventory(mount)
        offline=recipes.offline_inventory75(image)
        assert native.keys()==offline.keys()
        for key in native:
            assert native[key]==offline[key],(key,native[key],offline[key])
        actual={p.relative_to''')
source=source.replace('        print(variant,"current"', '''        assert cap==old,(codec,variant,old,cap)
        print(variant,"current"''')
exec(source)
with zipfile.ZipFile("build68.zip") as z:
    for codec in ("deflate,level=9","lzma,level=6"):
        print("Checking",codec,flush=True)
        for v in ("rootless","nova"):
            fixture(z,v)
        path=Path('nova.img')
        with path.open('r+b') as out:out.truncate(8192)
        try: recipes.offline_inventory75(path)
        except ValueError: pass
        else:raise ValueError("Truncated image accepted")
