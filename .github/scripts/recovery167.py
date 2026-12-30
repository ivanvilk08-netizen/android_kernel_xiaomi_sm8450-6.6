"""Match signed Skyward and Fastboot modules to each selected kernel."""
import re, copy, hashlib, io, json, os, struct, subprocess, sys, tempfile, tomllib, zipfile, zlib
from pathlib import Path
size=100663296
member='recovery/skyward-v4'
footer='recovery/skyward-avb-footer'
original='726f0cbf6c30bf144968c5fc0ff4a9c54c9085b6597e99cda23af165a12f5ad5'
sha=lambda b:hashlib.sha256(b).hexdigest()
def run(*a,data=None):
 return subprocess.run(a,input=data,stdout=subprocess.PIPE,check=True).stdout
def unpack(x):
 assert x[:4]==b'\x02\x21\x4c\x18'
 return run('lz4','-dc',data=x)
def locate(r):
 i=0;found=[]
 while i<len(r):
  assert r[i:i+6]==b'070701'
  h=[int(r[i+j:i+j+8],16) for j in range(6,110,8)]
  n=r[i+110:i+109+h[11]].decode()
  i=(i+110+h[11]+3)&~3
  if n=='skyward/device.toml':found.append((i,i+h[6]))
  i=(i+h[6]+3)&~3
  if n=='TRAILER!!!':break
 assert n=='TRAILER!!!' and not any(r[i:])
 (start,end),=found
 return start,end
def verify_order(t):
 m=tomllib.loads(t.decode())['modules']
 assert m['kernel_series']=='6.6'
 order=m['load']
 for seq in [('msm_gpi','i2c-msm-geni','repeater','repeater-i2c-eusb2','phy-msm-snps-eusb2','dwc3-msm','ucsi_qti_glink','fsa4480-i2c'),('qti_pmic_glink','ucsi_qti_glink'),('msm_gpi','spi-msm-geni')]:
  indices=[order.index(n) for n in seq]
  assert indices==sorted(indices)
def update(t):
 lines=t.decode().splitlines(keepends=True)
 def move(key,before):
  line,=[v for v in lines if v.strip()=='"'+key+'",']
  lines.remove(line)
  idx,=[i for i,v in enumerate(lines) if v.strip()=='"'+before+'",']
  lines.insert(idx,line)
 move('msm_gpi','i2c-msm-geni')
 move('ucsi_qti_glink','panel_event_notifier')
 move('fsa4480-i2c','panel_event_notifier')
 out=''.join(lines).encode()
 assert len(t)==len(out) and t!=out
 a,b=[tomllib.loads(x.decode()) for x in (t,out)]
 for x in (a,b):x['modules']['load'].sort()
 assert a==b
 verify_order(out)
 return out
def ramdisk(b):
 assert b[:8]==b'ANDROID!' and struct.unpack_from('<I',b,40)[0]==4
 assert struct.unpack_from('<I',b,1580)[0]==0
 k,n=struct.unpack_from('<II',b,8)
 assert k==0 and 4096+n<len(b)
 return unpack(b[4096:4096+n])
def complete(b,f):
 assert len(b)+64<size and len(f)==64 and f[:4]==b'AVBf'
 return b.ljust(size-64,b'\0')+f
release='6.6.167-4k-marble-r1'
dirs={'lib/skyward-fastboot/modules/':76,'lib/modules/6.6/':96}
def records(r):
 i=0
 while i<len(r):
  p=i
  assert r[i:i+6]==b'070701'
  h=[int(r[i+j:i+j+8],16) for j in range(6,110,8)]
  name=r[i+110:i+109+h[11]].decode()
  start=(i+110+h[11]+3)&~3
  end=start+h[6]
  i=(end+3)&~3
  yield name,p,start,end,i
  if name=='TRAILER!!!':break
 assert name=='TRAILER!!!' and not any(r[i:])
def ident(b):
 m=re.search(rb'\x00name=([a-zA-Z0-9_]+)\x00',b)
 assert m,b[:8]
 return m[1].decode()
def modules(z,v,release=release):
 out={}
 with zipfile.ZipFile(io.BytesIO(z.read('payload/'+v+'/components.zip'))) as c:
  for n in c.namelist():
   if not n.startswith('files/'):continue
   x=c.read(n)
   if not x.startswith(b'\x7fELF') or b'vermagic=' not in x:continue
   assert b'vermagic='+release.encode()+b' ' in x and x.endswith(b'~Module signature appended~\n')
   k=ident(x)
   assert out.setdefault(k,x)==x
 return out
def refresh(r,mods,verify):
 changes={}
 extras={}
 ino=max(int(r[p+6:p+14],16) for n,p,a,b,e in records(r))+1
 for d,count in dirs.items():
  group={n[len(d):]:r[a:b] for n,p,a,b,e in records(r) if n.startswith(d)}
  names={ident(x):name for name,x in group.items() if name.endswith('.ko')}
  assert len(names)==sum(n.endswith('.ko') for n in group)
  assert len(names)>=count if verify else len(names)==count
  order=[l.split(':')[0] for l in group['modules.dep'].decode().splitlines()]
  assert set(order)==set(names.values())
  direct={}
  for k in (pending:=list(names)):
   x=mods[k]
   needed=re.search(rb'\x00depends=([^\x00]*)\x00',x)
   assert needed,k
   direct[k]=[v for v in needed[1].decode().replace('-','_').split(',') if v]
   for req in direct[k]:
    if req not in names:
     assert not verify and req in mods and req+'.ko' not in group,(d,k,req)
     names[req]=req+'.ko'
     pending.append(req)
     order.append(names[req])
     extras[d+names[req]]=d+order[0]
     print('Include prerequisite',d,k,req)
   if verify: assert group[names[k]]==x,(d,k)
   changes[d+names[k]]=x
  def deps(k,chain=()):
   assert k not in chain,chain
   seen=[]
   for child in direct[k]:
    for v in [child]+deps(child,chain+(k,)):
     if v in seen:seen.remove(v)
     seen.append(v)
   return seen
  byname={v:k for k,v in names.items()}
  dep=''.join(n+': '+' '.join(names[i] for i in deps(byname[n]))+'\n' for n in order).encode()
  if verify:assert dep==group['modules.dep']
  changes[d+'modules.dep']=dep
 if verify:return
 out=bytearray()
 for n,p,a,b,e in records(r):
  for extra,template in extras.items():
   if n!=template:continue
   x=changes.pop(extra)
   name=extra.encode()+b'\0'
   out.extend(b'070701'+('%08x'%ino).encode()+r[p+14:p+54]+('%08x'%len(x)).encode()+r[p+62:p+94]+('%08x'%len(name)).encode()+b'00000000'+name)
   ino+=1
   out.extend(b'\0'*(-len(out)%4))
   out.extend(x)
   out.extend(b'\0'*(-len(x)%4))
  if n in changes:
   x=changes.pop(n)
   out.extend(r[p:p+54]+('%08x'%len(x)).encode()+r[p+62:a])
   out.extend(x)
   out.extend(b'\0'*(-len(x)%4))
  else:out.extend(r[p:e])
 assert not changes
 return bytes(out)
def sign(b,f,tmp,mods):
 assert sha(b)==original and sha(f)=='0173aadedb6073e1ecd4aa2a115b48b5c312799293c81360f95977bb762ade3d'
 image=tmp/'recovery.img'
 avb=[sys.executable,tmp/'avbtool.py']
 image.write_bytes(complete(b,f))
 run(*avb,'verify_image','--image',image)
 r=ramdisk(b)
 a,e=locate(r)
 new=refresh(r[:a]+update(r[a:e])+r[e:],mods,False)
 refresh(new,mods,True)
 packed=run('lz4','-l','-9','-c',data=new)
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
 print('Recovery 82 repacked, 172 signed module entries verified, AVB verified',len(raw),sha(full))
 return b,f
def check(z,tmp):
 cfg=json.loads(z.read('profile.json'))
 for v in ('rootless','nova'):
  suffix='' if v=='rootless' else '-nova'
  x,y=z.read(member+suffix),z.read(footer+suffix)
  assert [sha(x),sha(y)]==cfg['recovery82'][v]
  r=ramdisk(x);a,e=locate(r);verify_order(r[a:e])
  refresh(r,modules(z,v),True)
  image=tmp/'recovery.img';image.write_bytes(complete(x,y))
  run(sys.executable,tmp/'avbtool.py','verify_image','--image',image)
  print('Verified recovery for',v,sha(image.read_bytes()))
 b=z.read(member);f=z.read(footer)
 assert sha(b)==cfg['recovery_payload_sha256']!=original
 assert sha(f)==cfg['recovery_footer_sha256']
 r=ramdisk(b);a,e=locate(r);verify_order(r[a:e])
 image=tmp/'recovery.img';image.write_bytes(complete(b,f))
 run(sys.executable,tmp/'avbtool.py','verify_image','--image',image)
 for variant in ['nova','rootless']:
  k=z.read('kernels/'+variant)
  if k.startswith(b'\x1f\x8b'):k=zlib.decompress(k,31)
  elif k[:4] in (b'\x02\x21\x4c\x18',b'\x04\x22\x4d\x18'):k=run('lz4','-dc',data=k)
  assert k[56:60]==b'ARM\x64',k[:8]
  conf=zlib.decompress(k[k.index(b'IKCFG_ST')+8:],31).decode().splitlines()
  for opt in ['USB_STORAGE','USB_UAS','USB_XHCI_PLATFORM','USB_DWC3_DUAL_ROLE','TYPEC_UCSI','USB_ROLE_SWITCH','VFAT_FS','EXFAT_FS','BLK_DEV_SD','NLS_UTF8']:
   assert 'CONFIG_'+opt+'=y' in conf,opt
  with zipfile.ZipFile(io.BytesIO(z.read('payload/'+variant+'/components.zip'))) as c:
   recipe=c.read('recipe.json').decode()
   for n in ['dwc3-msm','ucsi_qti_glink','fsa4480-i2c','phy-msm-snps-eusb2','repeater-i2c-eusb2']:
    assert 'lib/modules/'+n+'.ko' in recipe,n
 print('Skyward USB order, kernel storage and filesystem support, both module sets, AVB and footer verified')
path=Path(sys.argv[1])
with tempfile.TemporaryDirectory() as d:
 tmp=Path(d)
 with zipfile.ZipFile(path) as z:
  (tmp/'avbtool.py').write_bytes(z.read('stage/avbtool.py'))
  if sys.argv[2]=='build':
   b,f=sign(z.read(member),z.read(footer),tmp,modules(z,'rootless'))
   bn,fn=sign(z.read(member),z.read(footer),tmp,modules(z,'nova'))
   cfg=json.loads(z.read('profile.json'))
   cfg.update(recovery_payload_sha256=sha(b),recovery_footer_sha256=sha(f))
   cfg['recovery82']={'rootless':[sha(b),sha(f)],'nova':[sha(bn),sha(fn)]}
   stage=z.read('stage/stage.py').decode()
   a=stage.index('    recovery_member = archive.read("recovery/skyward-v4")')
   e=stage.index('    with target("recovery").open("r+b")',a)
   stage=stage[:a]+'''    if variant not in ("nova","rootless"):
        raise ValueError("Invalid Skyward kernel selection")
    recovery_suffix82 = "-nova" if variant == "nova" else ""
    recovery_path82 = "recovery/skyward-v4" + recovery_suffix82
    recovery_footer = archive.read("recovery/skyward-avb-footer" + recovery_suffix82)
    expected_img, expected_footer = config["recovery82"][variant]
    if len(recovery_footer) != 64 or hashlib.sha256(recovery_footer).hexdigest() != expected_footer:
        raise ValueError("Skyward Recovery AVB footer digest mismatch")
    copy_member(archive, recovery_path82, target("recovery"))
    if hashlib.sha256(target("recovery").read_bytes()).hexdigest() != expected_img:
        raise ValueError("Skyward Recovery payload digest mismatch")
    print("Skyward modules verified for " + variant, flush=True)
'''+stage[e:]
   compile(stage,'stage.py','exec')
   edits={'stage/stage.py':stage.encode(),member:b,footer:f,'profile.json':(json.dumps(cfg,sort_keys=True,indent=2)+'\n').encode()}
   assert len(set(z.namelist()))==len(z.namelist())
   with zipfile.ZipFile(path.with_suffix('.sky'),'w') as dst:
    for item in z.infolist():
     name=item.filename
     dst.writestr(copy.copy(item),edits[name] if name in edits else z.read(item))
    dst.writestr(member+'-nova',bn)
    dst.writestr(footer+'-nova',fn)
   with zipfile.ZipFile(path.with_suffix('.sky')) as dst:
    check(dst,tmp)
    assert z.namelist()+[member+'-nova',footer+'-nova']==dst.namelist()
    for name in z.namelist():
     if name not in edits:assert dst.read(name)==z.read(name)
  else:check(z,tmp)
 if sys.argv[2]=='build':os.replace(path.with_suffix('.sky'),path)

