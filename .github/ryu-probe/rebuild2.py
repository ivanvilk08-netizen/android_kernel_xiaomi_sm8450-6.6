"""Reproduce Marble 111.1 images locally from the pinned EU261230 base."""
import contextlib,hashlib,io,json,zipfile,shutil
import stage as st
from stage import recipes as r
import os,lp,stream,extent as e
sha=lp.filehash
assert __debug__
def kernel(archive,v,src,variant,ctx):
    limits={n:p.stat().st_size for n,p in src.items()}
    limits.update({n:e.old[n][1] for n in e.vendors})
    def finish(n):
        file=variant/(n+'.img')
        st.sign_image(file,n,st.only_hash(desc,n),limits[n])
        st.avb('verify_image','--image',file)
        if n=='boot':assert st.boot_parts(file.read_bytes())[1]==kernel
        ctx.consume(n)
    work=variant
    upgrade,prefix,dtb_hash=st.detect(src,limits)
    assert not upgrade
    hdr,desc,_=st.avb_info(src['vbmeta'])
    sys_hdr,sys_desc,sys_key=st.avb_info(src['vbmeta_system'])
    for n,h in [('vbmeta',hdr),('vbmeta_system',sys_hdr)]:st.signed_metadata(src[n],h)
    assert st.only_hash(desc,'vbmeta_system').public_key==sys_key
    with src['vendor_boot'].open('rb') as f:vendor_raw=st.marble_vendor_read(f,limits['vendor_boot'])
    with contextlib.nullcontext(archive):
        st.release_inputs(archive)
        cfg=json.loads(archive.read("profile.json"))
        prefix=st.validate_profile_source(src,archive,prefix,dtb_hash)
        profile=json.loads(archive.read(prefix+'profile.json')) if prefix else None
        binding=cfg["run50836339879"][v]
        kernel=archive.read("kernels/"+v)
        assert hashlib.sha256(kernel).hexdigest()==binding['image']
        assert st.kernel_name(kernel)=='6.6.167-4k-marble-r1'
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
            for p in src.values():p.unlink()
            for n in ('boot','dtbo','vendor_boot'):finish(n)
            data={}
            for part in ('vendor_dlkm','vendor'):
                target=variant/(part+'.img')
                d=st.only_hash(desc,part)
                cap=st.fixed_capacity(part,limits[part],d,True)
                with stream.source_loop(ctx.super,part) as dev, st.mounted(dev,work) as base:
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
                        tool='mkfs.erofs'
                        if part=='vendor':
                            tool=str(__import__('pathlib').Path(os.environ['MARBLE_RUNTIME'])/'bin/marble-vendor')
                            os.environ['MARBLE_EROFS_RO']=str(base.resolve())
                        try:
                            result=r.fs_stage(pack,base,actions,work,tool,part,target,codec75=codec,**opts)
                        finally:
                            os.environ.pop('MARBLE_EROFS_RO',None)
                        print(v,part,codec,cap,result,flush=True)
                        if target.stat().st_size<=cap:break
                    data[part]=dict(codec=codec,capacity=cap,**result)
                    st.require_fit(part,target.stat().st_size,limits[part],cap)
                finish(part)
            print('Driver images checked',v)

    suffix='-nova' if v=='nova' else ''
    data,footer=[archive.read('recovery/'+name+suffix) for name in ['skyward-v4','skyward-avb-footer']]
    assert len(footer)==64 and len(data)<=100663296-64
    assert [hashlib.sha256(b).hexdigest() for b in (data,footer)]==cfg['recovery82'][v]
    (variant/'recovery.img').write_bytes(data.ljust(100663296-64,b'\0')+footer)

    ctx.consume('recovery')

def prepare(ctx,z,copy_range,img):
    from pathlib import Path
    import extent as e
    src={}
    with __import__('tempfile').TemporaryDirectory(dir=ctx.tmp) as folder:
        folder=Path(folder)
        for n in ('vbmeta','vbmeta_system','boot','dtbo','vendor_boot'):
            src[n]=img(folder,n)
            with src[n].open('xb') as w:copy_range(ctx.files[n],w,0,ctx.target[n][0])
        desc=st.avb_info(src['vbmeta'])[1]+st.avb_info(src['vbmeta_system'])[1]
        for n,(a,b) in e.old.items():
            if n in e.vendors:continue
            print('Building AVB tree',n,flush=True)
            stream.tree(ctx.super,n,img(ctx.tmp,n),ctx.target[n][0],st.only_hash(desc,n))
            ctx.consume(n)
        kernel(z,ctx.v,src,ctx.tmp,ctx)
        for n in ('vbmeta','vbmeta_system'):
            img(ctx.tmp,n).write_bytes(z.read(ctx.v+'/'+n))
            ctx.consume(n)
