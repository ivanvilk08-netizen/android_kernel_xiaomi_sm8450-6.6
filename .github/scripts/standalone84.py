"""Repack only recovery in the pinned Marble 84 release. Run with Python 3.12."""
from pathlib import Path
assert __debug__
exec(Path(__file__).with_name('sky82.py').read_text().split('path=Path(sys.argv[1])')[0])
def decode_test(label,packed,plain,compatible=False):
 Path('packed').write_bytes(packed)
 Path('plain').write_bytes(plain)
 run('decoder/target/release/test84',label,'both' if compatible else 'new')
def encode(plain):
 # One legacy stream, independent blocks with headroom below the old reader's limit.
 step=4<<20
 magic=bytes.fromhex('02214c18')
 out=bytearray(magic)
 for i in range(0,len(plain),step):
  part=run('lz4','-l','-9','-c',data=plain[i:i+step])
  assert part[:4]==magic and struct.unpack_from('<I',part,4)[0]==len(part)-8<8<<20
  out.extend(part[4:])
 return bytes(out)
def packed(b):
 return b[4096:4096+struct.unpack_from('<I',b,12)[0]]
def build(full,tmp,mods,v):
 b=full
 image=tmp/'recovery.img'
 avb=[sys.executable,tmp/'avbtool.py']
 image.write_bytes(full)
 run(*avb,'verify_image','--image',image)
 r=ramdisk(b)
 a,e=locate(r)
 new=refresh(r[:a]+update(r[a:e])+r[e:],mods,False)
 refresh(new,mods,True)
 packed=encode(new)
 decode_test(v,packed,new,True)
 assert unpack(packed)==new
 header=bytearray(b[:4096])
 struct.pack_into('<I',header,12,len(packed))
 raw=bytes(header)+packed
 raw=raw.ljust((len(raw)+4095)&~4095,b'\0')
 assert len(raw)<size-65536
 image.write_bytes(raw)
 key=tmp/'recovery.pem'
 run('openssl','genrsa','-out',key,'2048')
 try:
  run(*avb,'add_hash_footer','--image',image,'--partition_name','recovery','--partition_size',str(size),'--algorithm','SHA256_RSA2048','--hash_algorithm','sha256','--rollback_index','1','--key',key)
  run(*avb,'verify_image','--image',image,'--key',key)
 finally:key.unlink(missing_ok=True)
 full=image.read_bytes()
 assert len(full)==size and full[:len(raw)]==raw
 start,off,n=struct.unpack_from('>QQQ',full,size-52)
 assert start==off==len(raw) and full[off:off+4]==b'AVB0'
 b,f=full[:off+n],full[-64:]
 assert complete(b,f)==full and ramdisk(b)==new
 print('Recovery 84 OTA4 repacked, 172 signed module entries verified, AVB verified',len(raw),sha(full))
 return b,f

pins={
 '82':'056e84317d3abc645b4512b70dabbc8646dd4ab4ea068f93e74089423d121e18',
 '83':'5273c181433bf5e7c7a5d735f75206ea6b8916807ab8c48d7d3229ad7c2a4500',
 '84':'1ed9e02e482c71920680e426a51f40cc4762bb5b4253c25259f14a349e95f242',
}
version=sys.argv[1]
path=Path('base.zip')
assert sha(path.read_bytes())==pins[version]
full=Path('skyward-v0.6.1-marble.img').read_bytes()
assert sha(full)=='64200f5c29ff40f356306001be9cdb7fb1e173751dd18eed4336f9441c09b0f3'
def program(raw):
 r=ramdisk(raw)
 x,=[r[a:b] for n,p,a,b,e in records(r) if n=='system/bin/recovery']
 return sha(x)
with tempfile.TemporaryDirectory() as d, zipfile.ZipFile(path) as z:
 tmp=Path(d)
 (tmp/'avbtool.py').write_bytes(z.read('stage/avbtool.py'))
 for v,suffix in [('rootless',''),('nova','-nova')]:
  before=z.read(member+suffix)
  assert program(before)=='b61cf052b8ee8134a558b1a37f112bb79a9f13d6e0d04c77ded4ae68f249cfcf'
  mods=modules(z,v)
  b,f=build(full,tmp,mods,v)
  out=Path('Skyward-OTA4-Marble-'+version+'-'+v+'.img')
  out.write_bytes(complete(b,f))
  raw=out.read_bytes()
  assert program(raw)==program(full)!=program(before)
  r=ramdisk(raw)
  a,e=locate(r)
  verify_order(r[a:e])
  refresh(r,mods,True)
  verified=tmp/'recovery.img'
  verified.write_bytes(raw)
  run(sys.executable,tmp/'avbtool.py','verify_image','--image',verified)
  print(out,sha(raw))
