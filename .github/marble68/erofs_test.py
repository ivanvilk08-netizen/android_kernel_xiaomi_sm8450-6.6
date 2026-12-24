"""Build and read back a module-only fixture using the actual installer mkfs."""
import hashlib
import io
import json
import stat
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

sys.path.insert(0,str(Path("trial/stage").resolve()))
import stage
import recipes

def fixture(archive, variant):
    print("Creating module-only EROFS for",variant,flush=True)
    layout=json.loads(archive.read(f"payload/{variant}/module-layout.json"))["vendor_dlkm"]
    image=Path(variant+".img").resolve()
    with zipfile.ZipFile(io.BytesIO(archive.read(f"payload/{variant}/components.zip"))) as parts:
        actions=json.loads(parts.read("recipe.json"))["filesystem"]["vendor_dlkm"]
        with recipes.erofs_tar(str(Path("mkfs.sh").resolve()),"vendor_dlkm",image) as bundle:
            for name in (".","lib","lib/modules"):
                item=tarfile.TarInfo(name)
                item.type=tarfile.DIRTYPE
                item.mode=0o755
                item.mtime=1230768000
                bundle.addfile(item)
            for name,record in sorted(layout.items()):
                data=recipes.payload(parts,actions[name])
                if hashlib.sha256(data).hexdigest()!=record["sha256"]:
                    raise ValueError(name)
                item=tarfile.TarInfo(name)
                item.size=len(data)
                item.mode=stat.S_IMODE(record["mode"])
                item.uid,item.gid=record["uid"],record["gid"]
                item.mtime=record["mtime_ns"]//10**9
                for x,value in record["xattrs"].items():
                    item.pax_headers["SCHILY.xattr."+x]=bytes.fromhex(value).rstrip(b"\0").decode()
                bundle.addfile(item,io.BytesIO(data))
    size=image.stat().st_size
    print(variant,"EROFS bytes (module-only fixture)",size,flush=True)
    for old in (29564928,34070528):
        cap=old
        while size>int(stage.avb("add_hashtree_footer","--calc_max_image_size","--do_not_generate_fec",
                                 "--partition_size",cap,"--partition_name","vendor_dlkm","--hash_algorithm","sha256")):
            cap=((max(size,cap+1)+1048575)//1048576)*1048576
            if cap>512<<20:
                raise ValueError("Exceeded installer capacity")
        print(variant,"current",old,"required",cap,"extra",cap-old,flush=True)
    mount=Path("mounted")
    mount.mkdir(exist_ok=True)
    subprocess.run(["sudo","mount","-t","erofs","-o","loop,ro,nosuid,nodev,noexec",image,mount],check=True)
    try:
        actual={p.relative_to(mount).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                for p in mount.rglob("*") if p.is_file()}
        assert actual=={n:r["sha256"] for n,r in layout.items()}
        print(variant,"mounted and verified",len(actual),"files")
    finally:
        subprocess.run(["sudo","umount",mount],check=True)

with zipfile.ZipFile("build68.zip") as archive:
    for variant in ("rootless","nova"):
        fixture(archive,variant)
