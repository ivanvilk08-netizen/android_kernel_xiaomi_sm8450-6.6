"""Only read existing extents. Write AVB tails to private scratch files."""
import os,struct,contextlib
from pathlib import Path
import avbtool
import extent as e

@contextlib.contextmanager
def source_loop(backing,name):
    from errno import EBUSY, ENODEV, ENOENT
    from fcntl import ioctl
    from stat import S_ISBLK
    assert name in e.vendors and not backing.writable()
    offset,size=e.old[name]
    configure=0x4C0A
    checked=set()
    # Linux loop_config. LO_FLAGS_READ_ONLY | LO_FLAGS_AUTOCLEAR.
    settings=struct.pack("=II5Q4I64s64s32s10Q",backing.fileno(),0,
                         0,0,0,offset,size,0,0,0,5,b'',b'',b'',*([0]*10))
    for directory in (Path("/dev/block"), Path("/dev")):
        for path in directory.glob("loop[0-9]*"):
            if not path.name[4:].isdigit():
                continue
            try:
                status = path.stat()
            except FileNotFoundError:
                continue
            if not S_ISBLK(status.st_mode) or os.major(status.st_rdev) != 7 or status.st_rdev in checked:
                continue
            checked.add(status.st_rdev)
            try:
                loop_fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
            except FileNotFoundError:
                continue
            try:
                try:
                    ioctl(loop_fd, configure, settings)
                except OSError as error:
                    if error.errno in (EBUSY, ENODEV, ENOENT):
                        continue
                    raise
                if os.lseek(loop_fd,0,os.SEEK_END)!=size:
                    raise ValueError('Loop capacity mismatch')
                yield path
                return
            finally:
                os.close(loop_fd)

    raise RuntimeError('No read-only loop device available')

class Tail:
    block_size=4096
    is_sparse=False
    def __init__(self,src,offset,size,limit,out):
        assert not src.writable() and size%4096==0 and 0<size<limit
        self.src,self.offset,self.prefix,self.limit,self.out=src,offset,size,limit,out
        self.image_size=size
        self.pos=0
        self.buf=b''
        self.start=-1
    def seek(self,pos):
        assert 0<=pos<=self.prefix
        self.pos=pos
    def read(self,n):
        assert 0<=n<=self.prefix-self.pos
        if self.pos<self.start or self.pos+n>self.start+len(self.buf):
            self.start=self.pos
            length=min(max(n,1<<20),self.prefix-self.pos)
            self.buf=os.pread(self.src.fileno(),length,self.offset+self.pos)
            if len(self.buf)!=length:raise EOFError('Short extent read')
        i=self.pos-self.start
        self.pos+=n
        return self.buf[i:i+n]
    def append_raw(self,b):
        assert self.image_size+len(b)<=self.limit
        self.out.seek(self.image_size-self.prefix)
        if self.out.write(b)!=len(b):raise IOError('Short tail write')
        self.image_size+=len(b)
    def truncate(self,size):
        assert self.prefix<=size<=self.limit
        self.out.truncate(size-self.prefix)
        self.image_size=size
    def append_dont_care(self,n):
        assert n>=0
        self.truncate(self.image_size+n)

def tree(src,part,path,limit,d):
    assert part not in e.vendors and d.partition_name==part
    with path.open('xb') as out:
        view=Tail(src,*e.old[part],limit,out)
        original=avbtool.ImageHandler
        def handler(filename):
            assert Path(filename)==path
            return view
        try:
            avbtool.ImageHandler=handler
            avbtool.AvbTool().run(['avbtool','add_hashtree_footer','--image',str(path),
                '--partition_name',part,'--partition_size',str(limit),
                '--hash_algorithm',d.hash_algorithm,'--salt',d.salt.hex(),'--do_not_generate_fec'])
        finally:
            avbtool.ImageHandler=original
        assert view.image_size==limit
