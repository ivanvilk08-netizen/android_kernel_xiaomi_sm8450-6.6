"""Marble 111.1 RYUOS Xiaomi.EU 261230 integration. Offline. No devices or installer."""
import tempfile,os,sys,hashlib,struct,io,json,zipfile,shutil,subprocess
from pathlib import Path
import stage as st
from stage import recipes as r
assert __debug__
src={p.stem:p.resolve() for p in Path("input").glob("*.img")}
limits={n:p.stat().st_size for n,p in src.items()}
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
original={n:sha(p) for n,p in src.items()}
assert original['vendor_boot']=='0ca0050eb28a3c92d74cd0741f69695867a5364ad7f848c529ae0c048e5ae71b'
assert original['boot']=='e4df49671a7195b7b2bf1c0a0aaa712625eb385f46d92991ca0fccb1c197d515'
assert original['vbmeta']=='524966c3a357eadcf15411d79c2c9469d86098e071c5c81d2e0767cddc865edd'
assert original['vbmeta_system']=='19257a52de8eafe1af783e2ca9e3a98e1a643533e567521bb5721939f9d0dcd5'
assert original['vendor']=='a1d40025c142d4c218a4238f9438ac70153f15d8d7bd7016f8fc9cd4b7d78311'
assert original['vendor_dlkm']=='815b1c42120732726f18998a45b4c3af53edc0aea11815904854af1a4554b4d6'
assert original['dtbo']=='9c769d8ad57df5590a0fe682fed42b3a641d5f8f4eb764e637f3fa1be800e5ee'
assert limits['vendor']==1585061888 and limits['vendor_dlkm']==28925952
assert all(p.is_file() and not p.is_symlink() for p in src.values())
assert st.ext106.preflight(src,limits)=='erofs'
upgrade,prefix,dtb_hash=st.detect(src,limits)
assert not upgrade
hdr,desc,_=st.avb_info(src['vbmeta'])
sys_hdr,sys_desc,sys_key=st.avb_info(src['vbmeta_system'])
for n,h in [('vbmeta',hdr),('vbmeta_system',sys_hdr)]:st.signed_metadata(src[n],h)
assert st.only_hash(desc,'vbmeta_system').public_key==sys_key
layout={'mi_ext':12288,'odm':23592960,'product':3207745536,'system':721334272,'system_ext':752197632,'vendor':limits['vendor'],'vendor_dlkm':limits['vendor_dlkm']}
gaps={}
for d in desc+sys_desc:
    if isinstance(d,st.avbtool.AvbHashtreeDescriptor):
        extent=max(d.tree_offset+d.tree_size,d.fec_offset+d.fec_size,d.image_size)
        gaps[d.partition_name]=extent-layout[d.partition_name]
assert len(gaps)==7 and min(gaps.values())>0
requirements={}
for n in ('system','product','system_ext','mi_ext','odm'):
    assert layout[n]==limits[n]
    with src[n].open('rb') as f:
        f.seek(1024)
        sb=f.read(128)
    assert sb[:4]==bytes.fromhex('e2e1f5e0')
    actual=struct.unpack_from('<I',sb,36)[0]<<sb[12]
    assert actual==layout[n]
    cap=actual
    while cap-st.avbtool.calc_hash_level_offsets(cap,4096,32)[1]-69632<actual:
        cap+=4096
    requirements[n]={'erofs':actual,'minimum_with_sha256_tree_no_fec':cap}
    print('AVB geometry',n,requirements[n])
for n in ('boot','dtbo','vendor_boot'):
    try: st.guard_old_image(src[n],st.only_hash(desc,n))
    except ValueError:
        if n!='vendor_boot':raise
        print("Source vendor_boot mismatch confirmed; no flashable output allowed.")
with src['vendor_boot'].open('rb') as f:vendor_raw=st.marble_vendor_read(f,limits['vendor_boot'])
work=Path('work').resolve();work.mkdir(exist_ok=True)
dist=Path('dist');dist.mkdir(exist_ok=True)
report={'device':'marble','source':'RYUOS_MARBLE_OS3.0.5.0.VMRCNXM_EU261230','kernel_base':'Marble 111','installable':False,'original_sha256':original,'avb_shortfall':gaps,'variants':{}}
with zipfile.ZipFile('base.zip') as archive:
    st.release_inputs(archive)
    cfg=json.loads(archive.read("profile.json"))
    prefix=st.validate_profile_source(src,archive,prefix,dtb_hash)
    profile=json.loads(archive.read(prefix+'profile.json')) if prefix else None
    for v in ['nova','rootless']:
        variant=dist/v;variant.mkdir(exist_ok=True)
        binding=cfg["run50836339879"][v]
        kernel=archive.read("kernels/"+v)
        assert hashlib.sha256(kernel).hexdigest()==binding['image']
        assert st.kernel_name(kernel)=='6.6.167-4k-marble-r1'
        print(v,"kernel",binding["image"])
        (variant/'boot.img').write_bytes(st.patch_boot(src['boot'],kernel))
        st.prepare_dtbo_payload(src,archive,prefix,cfg,profile,desc,hdr,limits,variant/'dtbo.img')
        meta=json.loads(archive.read(f'payload/{v}/module-layout.json'))
        with zipfile.ZipFile(io.BytesIO(archive.read(f'payload/{v}/components.zip'))) as c:
            rec=json.loads(c.read("recipe.json"))
            st.paired_modules(c,rec,meta)
            rec['vendor_boot']['dtb_sha256']=dtb_hash
            pack=st.module_deps.resolve_components(c,rec,meta,None,r.payload)
            dtb=st.select_vendor_dtb(archive,prefix,False,vendor_raw,dtb_hash)
            rebuilt=r.boot_stage(pack,vendor_raw,rec['vendor_boot'],target_dtb=dtb,module_metadata=meta['vendor_boot'])
            (variant/'vendor_boot.img').write_bytes(st.marble_vendor_verify(vendor_raw,rebuilt,dtb,limits['vendor_boot']))
            print(v,'boot and vendor_boot validated',flush=True)
            data={}
            for part in ('vendor_dlkm','vendor'):
                target=variant/(part+'.img')
                d=st.only_hash(desc,part)
                cap=st.fixed_capacity(part,limits[part],d,True)
                with r.mounted(src[part],work) as base:
                    actions=rec['filesystem'][part]
                    if part=='vendor':
                        local=st.standby.updates(base)
                        actions,changes=st.compat.vendor_updates(base,actions,json.loads(archive.read('vendor-rules.json')))
                        local.update(changes)
                        opts=dict(local_updates=local)
                        codecs=['lz4hc,level=12']
                    else:
                        opts=dict(module_metadata=meta[part])
                        codecs=['deflate,level=9','lzma,level=6']
                    for codec in codecs:
                        target.unlink(missing_ok=True)
                        result=r.fs_stage(pack,base,actions,work,str(Path('mkfs.sh').resolve()),part,target,codec75=codec,**opts)
                        print(v,part,codec,cap,result,flush=True)
                        if target.stat().st_size<=cap:break
                    data[part]=dict(codec=codec,capacity=cap,**result)
                    st.require_fit(part,target.stat().st_size,limits[part],cap)
            for part in ['boot','vendor_boot','dtbo','vendor_dlkm','vendor']:
                file=variant/(part+'.img')
                st.sign_image(file,part,st.only_hash(desc,part),limits[part])
                st.avb('verify_image','--image',file)
                print(v,part,'standalone descriptor and payload OK',sha(file),flush=True)
            assert st.boot_parts((variant/'boot.img').read_bytes())[1]==kernel
            report['variants'][v]=data
            data['kernel_sha256']=binding['image']
            data['vendor_dlkm']['padded_sha256']=sha(variant/'vendor_dlkm.img')
            data['vendor']['padded_sha256']=sha(variant/'vendor.img')
            with r.mounted(src['vendor'],work) as before, r.mounted(variant/'vendor.img',work) as after:
                with zipfile.ZipFile(variant/'vendor.changes.zip','w',compression=zipfile.ZIP_DEFLATED) as out:
                    changes=r.fs_recipe(out,'vendor',before,after)
                    out.writestr('changes.json',json.dumps(changes,sort_keys=True))
                print('vendor changes',len(changes))
                with zipfile.ZipFile(variant/'vendor.changes.zip') as inp:
                    expected=r.inventory(after)
                    with tempfile.TemporaryDirectory(dir=work) as d:
                        check=Path(d)/'vendor.img'
                        r.fs_stage(inp,before,json.loads(inp.read('changes.json')),work,str(Path('mkfs.sh').resolve()),'vendor',check)
                        with r.mounted(check,work) as rebuilt:
                            got=r.inventory(rebuilt)
                            assert expected.keys()==got.keys()
                            assert not any(r.filesystem_differences(expected[n],got[n]) for n in got)
                            print('Verified compact vendor reconstruction',len(got))
            (variant/'vendor.img').unlink()
            print(v,'validated',flush=True)
assert {n:sha(p) for n,p in src.items()}==original
report['system_geometry']=requirements
for file in ['recipes.py','image_layout.py','avbtool.py']:
    shutil.copy('stage/'+file,dist)
rp=dist/'recipes.py'
rp.write_text(''.join(l for l in rp.read_text().splitlines(True) if not l.startswith('sys.path.insert(')))
shutil.copy('.github/ryu-eu/vendor_rebuild.py',dist)
(dist/'profile.json').write_text(json.dumps(report,indent=2))
shutil.copy('.github/ryu-eu/README.md',dist)
(dist/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.relative_to(dist)}\n' for p in sorted(dist.rglob('*')) if p.is_file()))
