"""Repack only recovery in the pinned Marble 83 release. Run with Python 3.12."""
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
 print('Recovery 83 OTA4 repacked, 172 signed module entries verified, AVB verified',len(raw),sha(full))
 return b,f

path=Path('base.zip')
assert sha(path.read_bytes())=='5273c181433bf5e7c7a5d735f75206ea6b8916807ab8c48d7d3229ad7c2a4500'
full=Path('skyward-v0.6.1-marble.img').read_bytes()
assert sha(full)=='64200f5c29ff40f356306001be9cdb7fb1e173751dd18eed4336f9441c09b0f3'
decode_test('AMD-OTA4',packed(full),ramdisk(full))
sample=os.urandom(8<<20)
decode_test('legacy-boundary',run('lz4','-l','-1','-c',data=sample),sample)
with tempfile.TemporaryDirectory() as d, zipfile.ZipFile(path) as z:
 tmp=Path(d)
 (tmp/'avbtool.py').write_bytes(z.read('stage/avbtool.py'))
 cfg=json.loads(z.read('profile.json'))
 assert 'config["recovery82"][variant]' in z.read('stage/stage.py').decode()
 edits={}
 for v,suffix in [('rootless',''),('nova','-nova')]:
  before=z.read(member+suffix)
  decode_test('previous-'+v,packed(before),ramdisk(before))
  b,f=build(full,tmp,modules(z,v),v)
  edits[member+suffix]=b
  edits[footer+suffix]=f
  cfg['recovery82'][v]=[sha(b),sha(f)]
 cfg.update(recovery_payload_sha256=sha(edits[member]),recovery_footer_sha256=sha(edits[footer]))
 edits['profile.json']=(json.dumps(cfg,sort_keys=True,indent=2)+'\n').encode()
 assert set(edits)<=set(z.namelist()) and len(z.namelist())==len(set(z.namelist()))
 with zipfile.ZipFile(sys.argv[1],'w') as dst:
  for item in z.infolist():
   name=item.filename
   dst.writestr(copy.copy(item),edits[name] if name in edits else z.read(item))
 with zipfile.ZipFile(sys.argv[1]) as dst:
  assert z.namelist()==dst.namelist()
  for name in z.namelist():
   assert dst.read(name)==(edits[name] if name in edits else z.read(name)),name
  check(dst,tmp)

  def without_recovery(archive):
   profile=json.loads(archive.read('profile.json'))
   for k in ('recovery82','recovery_payload_sha256','recovery_footer_sha256'):
    del profile[k]
   return profile
  assert without_recovery(z)==without_recovery(dst)
  stage=z.read('stage/stage.py').decode()
  assert 'retaining the installed vendor_boot DTB' in stage
  print('Identical 83 boot payloads, DT policy and installer confirmed')
  with zipfile.ZipFile('failed84.zip') as old:
   assert sha(Path('failed84.zip').read_bytes())=='bcf17ab51aead868781f674d922d3b0ca02c801c08ccba659cacc5a59dbf107b'
   for name in ['kernels/nova','hardware/marble.dtbo','payload/nova/components.zip']:
    print(name,'83',sha(dst.read(name)),'84',sha(old.read(name)))
   for arc in (z,old):
    print([l.strip() for l in arc.read('stage/stage.py').decode().splitlines() if 'input_dtb' in l or 'vendor_boot DTB' in l or 'paired EvoX' in l])
   def program(arc):
    raw=ramdisk(arc.read(member+'-nova'))
    prog,=[raw[a:b] for n,p,a,b,e in records(raw) if n=='system/bin/recovery']
    return sha(prog)
   assert program(dst)==program(old)!=program(z)
  img=complete(dst.read(member+'-nova'),dst.read(footer+'-nova'))
  assert ramdisk(img)==ramdisk(dst.read(member+'-nova'))
  (tmp/'recovery.img').write_bytes(img)
  run(sys.executable,tmp/'avbtool.py','verify_image','--image',tmp/'recovery.img')
  Path('Skyward-OTA4-Marble-83-Nova.img').write_bytes(img)
