"""Run on disposable fixtures only. No handset partitions or dumps."""
from pathlib import Path
import tempfile, sys, os, struct, subprocess, io, zipfile
sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
import stage as st
import vendor_ext106 as ext
import recipes

def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError('unsafe input accepted')

def run(*args):
    subprocess.run(args,check=True)

def edit(base, work, image=None, reserve=0):
    records=recipes.inventory(base)
    meta=dict(records['old'],sha256=recipes.digest(b'new'))
    name='files/'+meta['sha256']
    actions={'old':dict(old=records['old']['sha256'],payload=name),
             'added':dict(old=None,payload=name,created_metadata=meta)}
    local={'rule':b'updated'}
    with zipfile.ZipFile(io.BytesIO(),'w') as package:
        package.writestr(name,b'new')
        if image is None:
            expected=ext.apply_files(package,base,actions,local,records)
            assert recipes.inventory(base)==expected
            for key in ('../escape','/absolute','./file'):
                reject(lambda:ext.apply_files(package,base,{key:{}},{},records))
            return
        output=work/'vendor.out'
        def trial(cap):
            ext.stage_copy(image,base,output,cap,package,actions,local,st._loop,st.mounted,work)
        reject(lambda:trial(image.stat().st_size-1))
        assert not output.exists()
        trial(image.stat().st_size-reserve)

with tempfile.TemporaryDirectory() as tmp:
    work=Path(tmp).resolve()
    script=(Path(st.__file__).resolve().parent.parent/'install.sh').read_text()
    assert script.index('--inspect') < script.index('Select kernel') < script.index('--expect')
    blocked=subprocess.run([sys.executable,st.__file__,'unused','inspect','unused','unused','unused'],capture_output=True)
    assert blocked.returncode==2 and b'inspection cannot stage images' in blocked.stderr
    from types import SimpleNamespace
    import hashlib
    probe=work/'fixture'
    probe.write_bytes(b'original')
    assert script.index('--expect') < script.index('\n    save_backup\n') < script.index('started=yes') < script.index('dd if="$storage_stage/')
    assert 'mode=restore' in script and 'snapshot_idle || fail "OTA snapshot changed before write"' in script
    assert script.index('snapshot_idle || fail "OTA snapshot changed before write"') < script.index('started=yes')
    descriptor=SimpleNamespace(partition_name='vendor_boot',image_size=8,hash_algorithm='sha256',
                               salt=b'fixture',digest=hashlib.sha256(b'fixtureoriginal').digest())
    st.guard_old_image(probe,descriptor)
    probe.write_bytes(b'modified')
    reject(lambda:st.guard_old_image(probe,descriptor))
    probe.write_bytes(b'short')
    reject(lambda:st.guard_old_image(probe,descriptor))
    src=work/'src'
    src.mkdir()
    for name in ['old','rule','keep']:
        (src/name).write_bytes(b'old')
    os.setxattr(src/'old','user.test',b'label')
    image=work/'vendor.img'
    dlkm=work/'dlkm.img'
    sb=bytearray(1024)
    for off,val in [(4,8192),(24,2),(96,0xc0),(224,8)]:
        struct.pack_into('<I',sb,off,val)
    sb[56:60]=bytes.fromhex('53ef0100')
    image.write_bytes(bytes(1024)+sb)
    assert ext.geometry(image)==('ext4',33554432)
    reject(lambda:st._loop(image,copy_id=(0,0)).__enter__())
    for off,val in [(96,0xc4),(228,1),(232,4),(100,0x4000),(100,0x1000),(58,2),(56,0)]:
        bad=bytearray(sb)
        struct.pack_into('<I',bad,off,val)
        image.write_bytes(bytes(1024)+bad)
        reject(lambda:ext.geometry(image))
    image.unlink()
    if '--local' in sys.argv:
        edit(src,work)
        print('Local checks passed')
        sys.exit()
    with image.open('xb') as f:
        f.truncate(64<<20)
    run('mkfs.ext4','-q','-F','-b','4096','-d',src,image)
    run('mkfs.erofs',dlkm,src)
    assert ext.preflight(dict(vendor=image,vendor_dlkm=dlkm),dict(vendor=64<<20))=='ext4'
    with st.mounted(dlkm,work) as base:
        assert (base/'keep').read_bytes()==b'old'
    before=recipes.file_hash(image)
    with st.mounted(image,work) as base:
        assert os.statvfs(base).f_flag & os.ST_RDONLY
        edit(base,work,image)
    assert recipes.file_hash(image)==before
    output=work/'vendor.out'
    run('e2fsck','-fn',output)
    with st.mounted(output,work) as base:
        assert [(base/x).read_bytes() for x in ('old','added','rule','keep')]==[b'new',b'new',b'updated',b'old']
        assert os.getxattr(base/'added','user.test')==b'label'
    print('EXT4 private copy, metadata, EROFS and source integrity passed')

    # Full-span EXT4, 4 KiB blocks, no journal, ordinary synthetic files.
    output.unlink()
    image.unlink()
    partition=654617*4096
    with image.open('xb') as f:
        f.truncate(partition)
    run('mkfs.ext4','-q','-F','-b','4096','-O','none,extent,filetype,sparse_super,large_file,huge_file,uninit_bg,dir_nlink,extra_isize','-d',src,image)
    desc=SimpleNamespace(hash_algorithm='sha256',salt=bytes(32))
    cap=st.fixed_capacity('vendor',partition,desc)
    assert partition-cap==69632
    before=recipes.file_hash(image)
    with st.mounted(image,work) as base:
        edit(base,work,image,partition-cap)
    assert recipes.file_hash(image)==before
    assert ext.geometry(output)==('ext4',cap)
    reject(lambda:ext.reserve_footer(output,image.stat(),cap-69632))
    run('e2fsck','-fn',output)
    final=st.sign_image(output,'vendor',desc,partition,use_hash_footer=True)
    assert final.image_size==cap and output.stat().st_size==partition
    st.guard_old_image(output,final)
    with st.mounted(output,work) as base:
        assert (base/'added').read_bytes()==b'new' and (base/'keep').read_bytes()==b'old'
    print('Full-span vendor: original unchanged, EXT4 readback and footer verified',cap,partition)

