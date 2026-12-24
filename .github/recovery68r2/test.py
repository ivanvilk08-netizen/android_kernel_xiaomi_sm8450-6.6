import sys,zipfile,io,json,hashlib,struct,subprocess,tempfile
from pathlib import Path
sys.path.insert(0,str(Path('trial/stage').resolve()))
import stage as st, image_layout as im
def sha(data): return hashlib.sha256(data).hexdigest()
def stamp(buf,offset,*vals):struct.pack_into('<'+'I'*len(vals),buf,offset,*vals)
def vendor(dtb):
 h=bytearray(4096);h[:8]=b'VNDRBOOT'
 data=im.make_cpio({'init':([1,0o100755,0,0,1,0,0,0,0,0,0,5,0],b'test init')})
 ram=subprocess.check_output(['lz4','-l','-9','-c'],input=data)
 bc=b'androidboot.test=1\n'
 stamp(h,8,4,4096);stamp(h,24,len(ram));stamp(h,2096,2128,len(dtb));stamp(h,2112,108,1,108,len(bc))
 table=bytearray(108);stamp(table,0,len(ram))
 return bytes(h)+im.pad(ram)+im.pad(dtb)+im.pad(bytes(table))+im.pad(bc)
def boot(k):
 h=bytearray(4096);h[:8]=b'ANDROID!'
 ram=b'ramdisk preserved'
 stamp(h,8,len(k),len(ram));stamp(h,20,1584);stamp(h,40,4)
 return bytes(h)+im.pad(k)+im.pad(ram)
from contextlib import nullcontext, redirect_stdout
from unittest.mock import patch
av = st.avbtool
MiB = 1 << 20

def sign(descriptors, flags):
    return av.Avb()._generate_vbmeta_blob(
        algorithm_name="SHA256_RSA2048", key_path=str(key), public_key_metadata_path=None,
        descriptors=descriptors, chain_partitions=None, rollback_index=1,
        flags=flags, rollback_index_location=0, props=None, props_from_file=None,
        kernel_cmdlines=None, setup_rootfs_from_kernel=None, ht_desc_to_setup=None,
        include_descriptors_from_image=None, signing_helper=None,
        signing_helper_with_files=None, release_string="marble-fixture",
        append_to_release_string=None, required_libavb_version_minor=0).ljust(65536,b'\0')

def inspect(want):
    stdout = io.StringIO()
    args = ["stage.py", str(archive), "nova", str(mapping), str(d), str(d), "--inspect"]
    with patch.object(sys, "argv", args), redirect_stdout(stdout):
        st.main()
    assert stdout.getvalue() == want + "\n", stdout.getvalue()

def reject(call, part):
    try:
        call()
    except ValueError as exc:
        assert part in str(exc), exc
        return
    raise AssertionError("Unexpected success: " + part)

def fs_fixture(package,base,recipe,work,mkfs,partition,output,**kwargs):
    # The native EROFS test runs separately. Use regular files to exercise
    # real signing, readback and size planning with a nearly full super.
    output.write_bytes(b"fixture")
    with output.open("r+b") as f:
        f.truncate(32088064 if partition=="vendor_dlkm" else 4*MiB)

archive=Path("Marble68r2.zip").resolve()
with zipfile.ZipFile(archive) as z, tempfile.TemporaryDirectory() as temp:
    d = Path(temp)
    key = d/"key.pem"
    subprocess.run(["openssl","genrsa","-out",key,"2048"], check=True)
    pub = av.RSAPublicKey(str(key)).encode()
    src = {n:d/n for n in st.PARTS + st.FIXED}
    for path in src.values():
        path.touch()
    cfg=json.loads(z.read("profile.json"))
    dtb=z.read("profiles/hypert-os406-marble/dtb")
    src["vendor_boot"].write_bytes(vendor(dtb))
    src["dtbo"].write_bytes(z.read("hardware/universal-ports-dtbo"))
    def kernel(version):
        src["boot"].write_bytes(boot(bytes(56)+b"ARM\x64 Linux version "+version+b" (test)"))
    kernel(b"6.6.165")
    limits=dict.fromkeys(src,65536)
    limits.update(boot=192*MiB,vendor_boot=96*MiB,recovery=96*MiB,dtbo=24*MiB,
                  vendor=10*MiB,vendor_dlkm=29564928)
    mapping=d/"map"
    mapping.write_text("".join(f"{n} {limits[n]} {path}\n" for n,path in src.items()))
    spec={n:{"path":str(path),"size":limits[n]} for n,path in src.items()}
    desc=[]
    for n in ("boot","dtbo","vendor_boot","vendor","vendor_dlkm"):
        obj=av.AvbHashtreeDescriptor() if n.startswith("vendor") and n!="vendor_boot" else av.AvbHashDescriptor()
        obj.partition_name=n
        obj.hash_algorithm="sha256"
        obj.salt=bytes(32)
        obj.data_block_size=obj.hash_block_size=4096
        desc.append(obj)
    for n,i in (("recovery",1),("vbmeta_system",2)):
        obj=av.AvbChainPartitionDescriptor()
        obj.partition_name=n
        obj.rollback_index_location=i
        obj.public_key=pub
        desc.append(obj)
    st.mounted=lambda image,work: nullcontext(d)
    st.readonly_loop=lambda path: nullcontext(path)
    st.recipes.fs_stage=fs_fixture
    for flags in (0,1,4,6,7,0xffffffff):
        src["vbmeta"].write_bytes(sign(desc,flags))
        reject(lambda:inspect("overwrite-vendor"),f"flags={flags:#x}")
    src["vbmeta_system"].write_bytes(sign([],2))
    for bad,reason in [(desc+[desc[-1]],"chain"),(desc+[desc[3]],"vendor:"),(desc[:4]+desc[5:],"vendor_dlkm:")]:
        src["vbmeta"].write_bytes(sign(bad,2))
        reject(lambda:inspect("overwrite-vendor"),reason)
    src["vbmeta"].write_bytes(sign(desc,2))
    kernel(b"5.10.269")
    inspect("full")
    kernel(b"6.6.165")
    src["vbmeta_system"].write_bytes(sign([],7))
    reject(lambda:inspect("overwrite-vendor"),"vbmeta_system: unsupported")
    src["vbmeta_system"].write_bytes(sign([],0))
    inspect("overwrite-vendor")
    assert st.vendor_donor_size(4*MiB,4*MiB+131072,0,desc[3]) == 4*MiB+131072
    reject(lambda:st.vendor_donor_size(4*MiB,4*MiB+4096,0,desc[3]),"footer")
    print("Preflight flags, descriptor failures, 5.10 and 6.6 modes, partial MiB passed")
    for flags,variant in [(2,"nova"),(3,"rootless")]:
        out=d/variant
        out.mkdir()
        original=sign(desc,flags)
        src["vbmeta"].write_bytes(original)
        src["vbmeta_system"].write_bytes(sign([],flags))
        inspect("overwrite-vendor")
        st.stage(z,cfg,spec,out,out,variant,expected_mode="overwrite-vendor")
        assert (out/"vbmeta.img").read_bytes()==src["vbmeta"].read_bytes()==original
        assert (out/"preserve-vbmeta").exists()
        assert not (out/"avb-signing.pem").exists()
        targets=(out/"targets").read_text().splitlines()
        assert [line.split()[0] for line in targets]==list(st.PARTS)
        for line in targets:
            name,length,h=line.split()
            image=out/(name+".img")
            assert image.stat().st_size==int(length)
            assert sha(image.read_bytes())==h
        assert (out/"vendor.img").stat().st_size==7*MiB
        assert (out/"vendor_dlkm.img").stat().st_size==31*MiB
        assert isinstance(st.only_hash(st.avb_info(out/"vendor.img")[1],"vendor"),av.AvbHashDescriptor)
        assert isinstance(st.only_hash(st.avb_info(out/"vendor_dlkm.img")[1],"vendor_dlkm"),av.AvbHashtreeDescriptor)
        print(variant,"flags",flags,"seven staged images, verified Recovery, AVB preservation passed")
