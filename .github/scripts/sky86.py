"""Stage OTA4 and the audited EvoX R2 DT overlay in the new kernel package. Run with Python 3.12."""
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
 print('Recovery 86 OTA4 repacked, 172 signed module entries verified, AVB verified',len(raw),sha(full))
 return b,f

path=Path('base.zip')
assert sha(path.read_bytes())==sys.argv[2]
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
 with zipfile.ZipFile('r2.zip') as r2:
  assert sha(Path('r2.zip').read_bytes())=='4cb656cd9eaf704068abb01c6de71f56e269d38c622cc30c834772391c53d601'
  dt='hardware/marble.dtbo'
  edits[dt]=r2.read(dt)
  assert sha(edits[dt])=='8a6bd2e138c0dd2f5aeb41089adec7b8a9b68696e5844a3495e54e4659f85e57'
  for key in ('dtbo_files','marble_dtbo'):
   cfg[key]=json.loads(r2.read('profile.json'))[key]
  for pref in ['profiles/hypert-os406-marble/','profiles/os2-215-marble/']:
   assert z.read(pref+'dtb')==r2.read(pref+'dtb')
   name=pref+'profile.json'
   p=json.loads(z.read(name))
   prior=json.loads(r2.read(name))
   assert p['trees']['dtbo']==prior['original84_dtbo']
   for key in ('original84_dtbo','trees'): p[key]=prior[key]
   edits[name]=json.dumps(p,sort_keys=True,indent=2).encode()+b'\n'
  stage=z.read('stage/stage.py').decode()
  def region(s):return s[s.index('def marble_table('):s.index('def check_installed_rom(')]
  original=r2.read('stage/stage.py').decode()
  stage=stage.replace(region(stage),region(original))
  anchor='        (259207, profile["marble83_dtbo"]),'
  assert stage.count(anchor)==1
  stage=stage.replace(anchor,anchor+'\n        (260636, profile["original84_dtbo"]),')
  compile(stage,'stage.py','exec')
  edits['stage/stage.py']=stage.replace('Marble 84:', 'Marble 86:').encode()
  cfg['marble_dtbo']['source_release']='Marble 86 EvoX R2'
  for v in ('rootless','nova'):
   assert z.read('kernels/'+v)!=r2.read('kernels/'+v)
   assert z.read('payload/'+v+'/components.zip')!=r2.read('payload/'+v+'/components.zip')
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

  # Check the final package, including embedded IKCONFIG and both signed
  # driver groups. Reference 82 is never copied into the candidate.
  def kernel(arc,v):
   raw=arc.read('kernels/'+v)
   if raw[:2]==b'\x1f\x8b':raw=zlib.decompress(raw,31)
   elif raw[:4] in (bytes.fromhex('02214c18'),bytes.fromhex('04224d18')):
    raw=run('lz4','-dc',data=raw)
   cfg=zlib.decompress(raw[raw.index(b'IKCFG_ST')+8:],31).decode()
   return raw,{l for l in cfg.splitlines() if l.startswith('CONFIG_')}
  with zipfile.ZipFile('base82.zip') as ref:
   for v,suffix in [('nova','-nova'),('rootless','')]:
    image,config=kernel(dst,v)
    _,previous=kernel(ref,v)
    assert config==previous,sorted(config^previous)[:30]
    for path in ['/init','/system/bin/init','/system/bin/vold','/system/bin/servicemanager','/system/bin/surfaceflinger','/system/bin/bootanimation','/system/bin/app_process64']:
     assert ('marble86: exec '+path+'\n').encode() in image,path
    assert {'CONFIG_PSTORE=y','CONFIG_PSTORE_RAM=y','CONFIG_PSTORE_CONSOLE=y'}<=config
    current=modules(dst,v)
    baseline=modules(ref,v)
    assert len(current)==441 and current.keys()==baseline.keys()
    assert b'marble86: Goodix stage2 ready' in current['goodix_ts']
    assert bytes.fromhex('860123723c98bfafe5bcdf8546507c73b078c118') not in current['goodix_ts']
    for prop in (b'mi,doze-dbv-cache',b'mi,panel-on-dimming-delay',b'mi,doze-cmd-fps'):
     assert prop in current['msm_drm'] and prop in baseline['msm_drm']
    r=ramdisk(dst.read(member+suffix))
    copies=[r[i:j] for n,p,i,j,e in records(r) if n.endswith('/goodix_ts.ko') and n.startswith('lib/modules/6.6/')]
    assert copies==[current['goodix_ts']]
    print(v,'Marble 82 enabled configuration, driver inventory, display properties, early boot markers and updated Goodix verified')
