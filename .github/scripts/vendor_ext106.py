"""Marble vendor staging. Write only to an exclusive, private file copy."""
import os, stat, struct, tempfile, subprocess
from contextlib import contextmanager
from pathlib import Path
import recipes

def geometry(path):
    with path.open('rb') as f:
        f.seek(1024)
        sb=f.read(1024)
    if len(sb)!=1024:
        raise ValueError('Short vendor superblock')
    erofs=sb[:4]==bytes.fromhex('e2e1f5e0')
    ext=sb[56:58]==b'\x53\xef'
    if erofs==ext:
        raise ValueError('Ambiguous or unsupported filesystem')
    if erofs:
        return 'erofs',None
    u=lambda off: struct.unpack_from('<I',sb,off)[0]
    incompat=u(96)
    # Reject recovery-needed filesystems, external journals, bigalloc,
    # read-only and shared-block images. Never replay a source journal.
    if (u(24)!=2 or not incompat & 0x40 or incompat & 0x0c or u(100) & 0x5200
            or sb[58:60]!=b'\x01\x00' or u(228) or u(232)):
        raise ValueError('Unsupported or unclean EXT4 vendor')
    blocks=u(4)+((u(336)<<32) if incompat & 0x80 else 0)
    if blocks<16:
        raise ValueError('Invalid EXT4 block count')
    return 'ext4',blocks*4096

def preflight(source,limits):
    fs,n=geometry(source['vendor'])
    if n and n>limits['vendor']:
        raise ValueError('EXT4 vendor exceeds partition')
    if geometry(source['vendor_dlkm'])[0]!='erofs':
        raise ValueError('Expected EROFS vendor_dlkm')
    return fs

@contextmanager
def private_mount(loop,work):
    # Never recursively clean up a mount point on a failed unmount.
    root=Path(tempfile.mkdtemp(dir=work,prefix='vendor-copy-')).resolve()
    try:
        subprocess.run(['mount','-t','ext4','-o','rw,noatime,nosuid,nodev,noexec',loop,root],check=True)
        try:
            if root.stat().st_dev!=loop.stat().st_rdev:
                raise ValueError('Unexpected loop mount')
            yield root
        finally:
            subprocess.run(['umount',root],check=True)
    finally:
        root.rmdir()

def apply_files(package,root,actions,local,original):
    if actions.keys() & local.keys():
        raise ValueError('Overlapping vendor actions')
    expected=dict(original)
    for rel in sorted(actions.keys() | local.keys()):
        dest=root/rel
        if not rel or any(x in ('','.','..') for x in rel.split('/')) or dest.resolve()!=dest:
            raise ValueError('Invalid vendor path '+rel)
        old=original.get(rel)
        if old is not None and ('sha256' not in old or old['nlink']!=1):
            raise ValueError('Expected unlinked regular vendor file '+rel)
        if rel in local:
            if old is None:
                raise ValueError('Missing vendor rule '+rel)
            data=local[rel]
        else:
            action=actions[rel]
            data=recipes.payload(package,action)
            if old and old['sha256']==recipes.digest(data):
                continue
            if (old and old['sha256'])!=action['old']:
                raise ValueError('Unexpected vendor input '+rel)
        meta=old or actions[rel]['created_metadata']
        if not stat.S_ISREG(meta['mode']) or meta['nlink']!=1:
            raise ValueError('Invalid vendor metadata')
        if not old and meta['sha256']!=recipes.digest(data):
            raise ValueError('Invalid new file digest')
        fd=os.open(dest,os.O_WRONLY|os.O_NOFOLLOW|(os.O_TRUNC if old else os.O_CREAT|os.O_EXCL),0o600)
        with os.fdopen(fd,'wb') as f:
            f.write(data)
            f.flush()
            os.fchown(fd,meta['uid'],meta['gid'])
            os.fchmod(fd,stat.S_IMODE(meta['mode']))
            for name,value in meta['xattrs'].items():
                if name in os.listxattr(fd) and os.getxattr(fd,name).hex()==value:
                    continue
                os.setxattr(fd,name,bytes.fromhex(value))
            os.utime(fd,ns=(meta['mtime_ns'],)*2)
            os.fsync(fd)
        expected[rel]=dict(meta,sha256=recipes.digest(data))
        if not old:
            mtime=original[dest.parent.relative_to(root).as_posix()]['mtime_ns']
            os.utime(dest.parent,ns=(mtime,mtime))
    return expected

def reserve_footer(output, identity, capacity):
    """Shrink only the unmounted staging inode. No fallback to a block device."""
    with os.fdopen(os.open(output, os.O_RDWR | os.O_NOFOLLOW), 'r+b') as f:
        fd=f.fileno()
        info=os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or
                (info.st_dev,info.st_ino)!=(identity.st_dev,identity.st_ino) or
                info.st_size!=identity.st_size or info.st_size-capacity!=17*4096):
            raise ValueError('Refusing to resize an unexpected vendor copy')
        path=f'/proc/self/fd/{fd}'
        def invoke(*args):
            try:
                subprocess.run(args,pass_fds=(fd,),stdin=subprocess.DEVNULL,check=True)
            except (OSError,subprocess.CalledProcessError) as err:
                raise ValueError(f'Cannot reserve EXT4 footer on temporary copy: {args[0]} failed') from err
        invoke('e2fsck','-fn',path)
        # Record the successful check on the staging inode for resize2fs.
        invoke('e2fsck','-fp',path)
        invoke('resize2fs',path,str(capacity//4096))
        os.fsync(fd)
        if os.fstat(fd).st_size!=capacity or geometry(Path(path))!=('ext4',capacity):
            raise ValueError('EXT4 footer reservation failed readback')
        invoke('e2fsck','-fn',path)

def check_readback(original,expected,observed):
    # Only these newly created libraries may round-trip a single SELinux
    # context terminator. All other attributes and the full digest are exact.
    labels={b'u:object_r:vendor_file:s0',b'u:object_r:same_process_hal_file:s0'}
    equivalent=[]
    bad=[]
    for path in sorted(expected.keys()|observed.keys()):
        a,b=expected.get(path),observed.get(path)
        if a==b:
            continue
        if a is None or b is None:
            bad.append(path+(' unexpected' if a is None else ' missing'))
            continue
        diffs=[]
        for key in sorted(a.keys()|b.keys()):
            if key not in a or key not in b:
                diffs.append(key+' missing/extra')
            elif a[key]!=b[key]:
                if key!='xattrs':
                    diffs.append(key+'='+str(a[key])[:64]+'->'+str(b[key])[:64])
                    continue
                x,y=a[key],b[key]
                for attr in sorted(x.keys()|y.keys()):
                    before,after=x.get(attr),y.get(attr)
                    if before==after:
                        continue
                    if (path not in original and path.startswith('lib64/') and path.endswith('.so')
                        and attr=='security.selinux' and before in {v.hex() for v in labels}
                        and after==before+'00'):
                        equivalent.append(path)
                    else:
                        desc='xattr:'+attr
                        if attr=='security.selinux':
                            desc+='='+str(before)[:100]+'->'+str(after)[:100]
                        diffs.append(desc)
        if diffs:
            bad.append(path+' '+','.join(diffs))
    if equivalent:
        print('107 r2: matching SELinux labels with trailing NUL:',len(equivalent),flush=True)
    if bad:
        for line in bad[:12]:
            print('107 r2: '+line,flush=True)
        raise ValueError(f'EXT4 readback mismatch: {len(bad)} entries')

def stage_copy(source,base,output,capacity,package,actions,local,loop,mounted,work):
    fs,size=geometry(source)
    if fs!='ext4' or capacity<=0 or capacity%4096 or (size>capacity and size-capacity!=17*4096):
        raise ValueError(f'EXT4 vendor requires {size} bytes, capacity {capacity}. Resize disabled.')
    original=recipes.inventory(base)
    with source.open('rb') as src, output.open('xb') as dst:
        os.fchmod(dst.fileno(),0o600)
        left=size
        while left:
            buf=src.read(min(left,1<<20))
            if not buf:
                raise ValueError('Short vendor copy')
            dst.write(buf)
            left-=len(buf)
        dst.flush()
        os.fsync(dst.fileno())
        identity=os.fstat(dst.fileno())
    if not stat.S_ISREG(identity.st_mode) or identity.st_nlink!=1:
        raise ValueError('Expected regular vendor staging file')
    with loop(output,copy_id=(identity.st_dev,identity.st_ino)) as device:
        with private_mount(device,work) as root:
            if recipes.inventory(root)!=original:
                raise ValueError('Vendor copy mismatch before editing')
            expected=apply_files(package,root,actions,local,original)
    if size>capacity:
        reserve_footer(output,identity,capacity)
        size=capacity
    if geometry(output)!=(fs,size) or output.stat().st_size!=size:
        raise ValueError('EXT4 geometry changed')
    with mounted(output,work) as root:
        observed=recipes.inventory(root)
        check_readback(original,expected,observed)
    print('EXT4 vendor verified from staged copy',size,flush=True)
