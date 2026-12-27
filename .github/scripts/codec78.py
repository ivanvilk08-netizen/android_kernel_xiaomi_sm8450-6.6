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
            # Exercise the actual AVB tree against both historical geometries.
            import shutil
            desc=stage.avbtool.AvbHashtreeDescriptor()
            desc.partition_name='vendor_dlkm'
            desc.hash_algorithm='sha256'
            desc.salt=bytes(32)
            desc.data_block_size=desc.hash_block_size=4096
            src=Path(v+'.img')
            for n in (29564928,34070528):
                cap=stage.fixed_capacity('vendor_dlkm',n,desc)
                stage.require_fit('vendor_dlkm',src.stat().st_size,n,cap)
                dst=Path('vendor_dlkm.img')
                shutil.copyfile(src,dst)
                result=stage.sign_image(dst,'vendor_dlkm',desc,n)
                assert result.image_size==src.stat().st_size and dst.stat().st_size==n
                stage.avb('verify_image','--image',dst)
                assert recipes.offline_inventory75(dst)==recipes.offline_inventory75(src)
                print('Real AVB EROFS',v,codec,'raw',src.stat().st_size,'partition',n,'available after AVB reserve',cap-src.stat().st_size)
                dst.unlink()
        path=Path('nova.img')
        with path.open('r+b') as out:out.truncate(8192)
        try: recipes.offline_inventory75(path)
        except ValueError: pass
        else:raise ValueError("Truncated image accepted")
