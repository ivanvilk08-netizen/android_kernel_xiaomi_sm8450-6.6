"""Stage OTA4 and the audited Marble 83 DT overlay in the new kernel package. Run with Python 3.12."""
from pathlib import Path
assert __debug__
exec(Path(__file__).with_name('recovery167.py').read_text().split('path=Path(sys.argv[1])')[0])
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
from recovery102 import arrange, check as check_usb
def build(full,tmp,mods,v):
 b=full
 image=tmp/'recovery.img'
 avb=[sys.executable,tmp/'avbtool.py']
 image.write_bytes(full)
 run(*avb,'verify_image','--image',image)
 r=ramdisk(b)
 a,e=locate(r)
 new=refresh(r[:a]+arrange(update(r[a:e]))+r[e:],mods,False)
 refresh(new,mods,True)
 a,e=locate(new)
 check_usb(new[a:e])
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
 print('Recovery 106 OTA4 repacked, 172 signed module entries verified, AVB verified',len(raw),sha(full))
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
 # Keep 83's generic update policy except when an earlier EvoX
 # installer has already written its known DTB into vendor_boot.
 with zipfile.ZipFile('base83.zip') as ref:
  for key in ['hardware/marble.dtbo','profiles/hypert-os406-marble/dtb','profiles/os2-215-marble/dtb']:
   assert z.read(key)==ref.read(key),key
 stage=z.read('stage/stage.py').decode()
 anchor='    print("Generic 6.6 update: retaining the installed vendor_boot DTB.", flush=True)'
 assert stage.count(anchor)==1
 stage=stage.replace(anchor,'''    if input_dtb == "b0330ad224a29a4beacf3ab7dce92660b9743e4e46df014c3cd2f7b7dd299d9a":
        tree = archive.read("profiles/hypert-os406-marble/dtb")
        if hashlib.sha256(tree).hexdigest() != "90fad5e078c446fdba66e399465bc1eea9a11caef715c1e1c409403da7f1ebc7":
            raise ValueError("Unexpected Marble 83 DTB")
        print("Marble 106: replacing known EvoX DTB with verified Marble 83 DTB", flush=True)
        return tree
'''+anchor)
 stage=stage.replace('Marble 83:', 'Marble 106:')
 import dt92
 stage=dt92.install(z,cfg,edits,stage)
 import vendor92
 stage=vendor92.install(stage)
 import dt101, vendor101
 stage=dt101.install(cfg,edits,stage)
 stage=vendor101.install(stage)
 edits['stage/recipes.py']=vendor101.preserve(z.read('stage/recipes.py').decode()).encode()
 compile(edits['stage/recipes.py'],'recipes.py','exec')
 cfg["marble106"]={"stable_commit":"dc1e444b4f6a788a92def580e7e41aa4046745a7","previous_zip":"dfec9fd5ec363dbf836cfc086e83ca01baa520530c59c5dc661602722fdab240","upstream_review":[l.split()[1] for l in Path(__file__).with_name("base102.patch").read_text().splitlines() if l.startswith("From ")]}
 cfg['genesis101']={'base_patches': [line.split()[1] for line in Path(__file__).with_name('base101.patch').read_text().splitlines() if line.startswith('From ')],
                    'previous_zip':'b47841071a03043ef83271401ae1d8e999d2468ba0d025ee9fed179541316c11',
                    'vendor_boot':'v4 single fragment, preserve board ID and bootconfig'}
 compile(stage,'stage.py','exec')
 edits['stage/stage.py']=stage.encode()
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
    assert {"CONFIG_"+k+"=y" for k in ("USB_ROLE_SWITCH","USB_DWC3_DUAL_ROLE","USB_XHCI_PLATFORM","USB_HID","HID_GENERIC","USB_STORAGE")} <= config
    _,previous=kernel(ref,v)
    assert config==previous,sorted(config^previous)[:30]
    for path in ['/init','/system/bin/init','/system/bin/vold','/system/bin/servicemanager','/system/bin/surfaceflinger','/system/bin/bootanimation','/system/bin/app_process64']:
     assert ('marble106: exec '+path+'\n').encode() in image,path
    assert {'CONFIG_PSTORE=y','CONFIG_PSTORE_RAM=y','CONFIG_PSTORE_CONSOLE=y'}<=config
    current=modules(dst,v)
    baseline=modules(ref,v,'6.6.166-4k-marble-r1')
    assert len(current)==441 and current.keys()==baseline.keys()
    assert b'mi,doze-coalesce-capped' in current['msm_drm']
    assert b'mi,doze-cache-backlight' in current['msm_drm']
    assert b'marble106: Goodix stage2 ready' in current['goodix_ts']
    assert bytes.fromhex('860123723c98bfafe5bcdf8546507c73b078c118') not in current['goodix_ts']
    for prop in (b'mi,doze-dbv-cache',b'mi,panel-on-dimming-delay',b'mi,doze-cmd-fps'):
     assert prop in current['msm_drm'] and prop in baseline['msm_drm']
    r=ramdisk(dst.read(member+suffix))
    a,b=locate(r)
    check_usb(r[a:b])
    copies=[r[i:j] for n,p,i,j,e in records(r) if n.endswith('/goodix_ts.ko') and n.startswith('lib/modules/6.6/')]
    assert copies==[current['goodix_ts']]
    print(v,'Marble 82 enabled configuration, driver inventory, display properties, early boot markers and updated Goodix verified')


