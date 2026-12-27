"""Marble 73: bind the Goodix SPI interrupt to its request_threaded_irq mode.
Only touch single-entry Marble payloads. Leave the vendor-signed matrix alone.
"""
from pathlib import Path
import copy,hashlib,io,json,struct,subprocess,sys,tempfile,zipfile,os
def sha(x):return hashlib.sha256(x).hexdigest()
original={2048:'d75149b1177bf04ed45bf68a2e8e680335a6c2d1fd0b205cf7971cf9e34f2aa2',
          4096:'abcaa9f67618099f69f6c86f76830016c4e8ab5225c6790b9e7e2c0c9f41f471'}
def word(b,i):return struct.unpack_from('>I',b,i)[0]
def props(f):
 magic,size,i,strings,_,_,_,_,ss,st=struct.unpack_from('>10I',f)
 assert magic==0xd00dfeed and size==len(f) and strings+ss<=size
 stop=i+st
 stack=[];out={}
 while i<stop:
  op=word(f,i);i+=4
  if op==1:
   j=f.index(0,i,stop);stack.append(f[i:j].decode());i=(j+4)&~3
  elif op==2:stack.pop()
  elif op==3:
   n,pos=struct.unpack_from('>II',f,i);i+=8;pos+=strings
   assert i+n<=stop and pos<strings+ss
   key=f[pos:f.index(0,pos,strings+ss)].decode()
   path='/'.join(stack)
   assert key not in out.setdefault(path,{})
   out[path][key]=(i,f[i:i+n]);i=(i+n+3)&~3
  elif op==4:continue
  elif op==9:
   assert not stack
   return out
  else:raise ValueError(op)
 raise ValueError('missing FDT_END')
def num(v):return struct.unpack('>'+str(len(v)//4)+'I',v)
def touch(t):
 node,=[p for p,v in t.items() if p.endswith('/m16t-touch@0') and v.get('compatible',(0,b''))[1]==b'goodix,gt9916S\0']
 return t[node]
def check(f,irq):
 t=props(f);v=touch(t)
 assert num(v['interrupts'][1])==(21,irq)
 assert num(v['goodix,irq-flags'][1])==(2,)
 assert num(v['goodix,irq-gpio'][1])[1:]==(21,8)
 assert num(v['goodix,reset-gpio'][1])[1:]==(20,0)
 assert [num(v['goodix,panel-max-'+k][1])[0] for k in 'xy']==[1080,2400]
 for key,gpio,suffix in [('a',119,''),('b',117,'_Second')]:
  assert num(v['goodix,panel-id-gpio-'+key][1])[1:]==(gpio,1)
  for kind,name in [('firmware','firmware'),('config','cfg_group')]:
   assert v['goodix,'+kind+'-name'+key][1]==('goodix_'+name+'_TM'+suffix+'.bin\0').encode()
 return v
def edge78(data,edge):
 page=word(data,24)
 assert sha(data)==original[page]
 assert num(data[:32])==(0xd7b7ab1e,len(data),32,32,1,32,page,0)
 assert num(data[32:64])==(len(data)-64,64,0,0,0,0,0,0)
 f=data[64:];root=props(f)['']
 assert num(root['qcom,msm-id'][1])==(591,65536)
 assert num(root['xiaomi,miboard-id'][1])==(15,0)
 v=check(f,8)
 if not edge:return data
 off=64+v['interrupts'][0]+4
 out=data[:off]+struct.pack('>I',2)+data[off+4:]
 assert sum(a!=b for a,b in zip(data,out))==1
 check(out[64:],2)
 return out
panel79='/fragment@87/__overlay__/qcom,mdss_dsi_m16t_36_0d_0b_dsc_vid'
# Boolean opt-in for suppressing identical successful low-brightness
# writes on native 30 Hz doze. Never used to switch refresh rates.
cache79='mi,doze-dbv-cache'
def edit79(f,remove=False):
 t=props(f)
 panel=t[panel79]
 assert num(panel['mi,doze-cmd-fps'][1])==(30,)
 h=list(struct.unpack_from('>10I',f))
 assert h[2]+h[9]<=h[3]
 end=h[3]+h[8]
 key=cache79.encode()+b'\0'
 assert (cache79 in panel)==remove
 off=panel[cache79 if remove else 'mi,doze-cmd-fps'][0]-12
 assert h[2]<=off<h[2]+h[9]
 if remove:
  assert f[end-len(key):end]==key and f[off:off+12]==struct.pack('>III',3,0,h[8]-len(key))
  out=f[:off]+f[off+12:end-len(key)]+f[end:]
 else:
  assert all(cache79 not in node for node in t.values())
  out=f[:off]+struct.pack('>III',3,0,h[8])+f[off:end]+key+f[end:]
 sign=-1 if remove else 1
 h[1]=len(out);h[3]+=12*sign;h[8]+=len(key)*sign;h[9]+=12*sign
 out=struct.pack('>10I',*h)+out[40:]
 assert (cache79 in props(out)[panel79])!=remove
 return out
def prior(data,edge):
 raw=edge78(data,edge)
 assert edge and len(raw)==259177
 f=edit79(raw[64:])
 assert edit79(f,True)==raw[64:]
 header=bytearray(raw[:64])
 struct.pack_into('>I',header,4,len(f)+64)
 struct.pack_into('>I',header,32,len(f))
 return bytes(header)+f
# EvoX cnb-6.6. Source and tools pinned by the package workflow.
base_hash='ad8b89b20d84306cf24ec235962e2751fa644a5e052dd2b108d047565645b0f4'
overlay_hash='3fd5f56c8977611a6dac2d66a270423fb00660557576211c52f032b756dfe7ed'
freq=(547000,768000,1555000,1708000,2092000,2736000,3196000)
def convert(data,edge):
 assert edge and sha(data)==original[word(data,24)]
 f=Path('../../marble-sm7475-pm8008-overlay.bin').read_bytes()
 assert sha(f)==overlay_hash
 t=props(f)['']
 assert num(t['xiaomi,miboard-id'][1])==(15,0) and num(t['qcom,msm-id'][1])==(591,65536)
 assert num(t['qcom,board-id'][1])==(65544,0)
 off=check(f,8)['interrupts'][0]+4
 f=edit79(f[:off]+struct.pack('>I',2)+f[off+4:])
 check(f,2)
 h=bytearray(data[:64])
 struct.pack_into('>I',h,4,len(f)+64)
 struct.pack_into('>I',h,32,len(f))
 return bytes(h)+f
def merge(base,overlay,irq):
 off=0;matches=[]
 while off<len(base):
  i=base.find(b'\xd0\x0d\xfe\xed',off)
  if i<0:break
  size=word(base,i+4);assert size>=40 and i+size<=len(base)
  f=base[i:i+size];off=i+size
  if num(props(f)['']['qcom,msm-id'][1])==(591,65536):matches.append(f)
 selected,=matches
 with tempfile.TemporaryDirectory() as d:
  p=Path(d)
  (p/'base').write_bytes(selected);(p/'overlay').write_bytes(overlay)
  subprocess.run(['fdtoverlay','-i','base','-o','result','overlay'],cwd=d,check=True)
  result=(p/'result').read_bytes()
 v=check(result,irq);t=props(result)
 assert num(t['/soc/qcom,ddr-cdev']['qcom,freq-table'][1])==freq
 gpu='/soc/qcom,kgsl-3d0@3d00000'
 ident=num(t[gpu]['phandle'][1])[0]
 for ch,rail in [('b','vbat'),('c','vph')]:
  for i,(lo,hi) in enumerate([(1,1),(2,2),(4,0xffffffff)]):
   path=f'/soc/thermal-zones/pm8350{ch}-bcl-lvl{i}/cooling-maps/{rail}_gpu{i}'
   assert num(t[path]['cooling-device'][1])==(ident,lo,hi)
 for i,mhz in enumerate([580,515,439,364,324,285,220]):
  assert num(t[gpu+f'/qcom,gpu-pwrlevels/qcom,gpu-pwrlevel@{i}']['qcom,gpu-freq'][1])==(mhz*1000000,)
 print('Marble 84: verified both battery maps and seven DDR frequencies')
 lookup={num(n['phandle'][1])[0]:n for n in t.values() if 'phandle' in n}
 assert v['status'][1] in (b'ok\0',b'okay\0')
 assert num(v['interrupt-parent'][1])[0]==num(v['goodix,irq-gpio'][1])[0]
 for prop in ['avdd-supply','iovdd-supply','interrupt-parent','pinctrl-0','pinctrl-1']:
  assert all(k in lookup for k in num(v[prop][1]))
 panels=[lookup[k]['qcom,mdss-dsi-panel-name'][1] for k in num(v['panel'][1])]
 assert all(any(name.startswith(b'xiaomi 36 '+id+b' ') for name in panels) for id in (b'02 0a',b'0d 0b'))
 for k in num(v['panel'][1]):
  panel=lookup[k]
  native=panel['qcom,mdss-dsi-panel-name'][1].startswith(b'xiaomi 36 0d 0b ')
  assert (cache79 in panel)==native
  if panel['qcom,mdss-dsi-panel-name'][1].startswith(b'r66451 '):
   assert cache79 not in panel
   continue
  assert native or panel['qcom,mdss-dsi-panel-name'][1].startswith(b'xiaomi 36 02 0a ')
  assert num(panel['qcom,dsi-supported-dfps-list'][1])==(60,120,90,30)
  if native:assert panel[cache79][1]==b'' and num(panel['mi,doze-cmd-fps'][1])==(30,)
 print('Verified SM7475 merged DT',sha(selected),irq,panels)
def encode(o):return (json.dumps(o,sort_keys=True,indent=2)+'\n').encode()
def run(path,mode):
 edge=mode=='Edge'
 assert mode in ('Edge','Legacy')
 changes={}
 base=Path('../../ukee.bin').read_bytes()
 assert sha(base)==base_hash
 with zipfile.ZipFile(path) as z:
  config=json.loads(z.read('profile.json'))
  for pref in ['profiles/hypert-os406-marble/','profiles/os2-215-marble/','']:
   member=pref+'dtbo' if pref else 'hardware/universal-ports-dtbo'
   raw=z.read(member);new=convert(raw,edge)
   assert sha(raw)==config['dtbo_files'][member]
   changes[member]=new;config['dtbo_files'][member]=sha(new)
   if pref:
    prof=json.loads(z.read(pref+'profile.json'))
    assert sha(raw)==prof['trees']['dtbo']
    prof['trees']['dtbo']=sha(new)
    prof['marble83_dtbo']=sha(prior(raw,True))
    prof['marble72_dtbo']=sha(raw)
    prof['marble78_dtbo']=sha(edge78(raw,True))
    changes[pref+'profile.json']=encode(prof)
    assert prof['trees']['dtb']==sha(z.read(pref+'dtb'))
    prof['prior_dtb']=prof['trees']['dtb']
    prof['trees']['dtb']=base_hash
    changes[pref+'dtb']=base
    changes[pref+'profile.json']=encode(prof)
   else:
    entry=config['universal_dtbo']
    entry.update(payload_sha256=sha(new),fingerprint=sha(new[40:64]+hashlib.sha256(new[64:]).digest()))
   merge(base,new[64:],2 if edge else 8)
  config['goodix_irq_variant']=mode
  changes['profile.json']=encode(config)
  stage=z.read('stage/stage.py').decode()
  anchor='        (len(target_dtbo), target_dtbo_hash),'
  assert stage.count(anchor)==1
  stage=stage.replace(anchor,anchor+'\n        (259207, profile["marble83_dtbo"]),\n        (259177, profile["marble72_dtbo"]),\n        (259177, profile["marble78_dtbo"]),')
  stage=stage.replace('using embedded known-good universal DTBO.',f'using Marble 84 {mode} DTBO.').replace('published known-good','validated')
  anchor='        profile["vendor_boot_dtb_sha256"],'
  assert stage.count(anchor)==1
  stage=stage.replace(anchor,anchor+'\n        profile["prior_dtb"],')
  start=stage.index('def select_vendor_dtb(')
  end=stage.index('def prepare_dtbo_payload(',start)
  stage=stage[:start]+'''def select_vendor_dtb(archive, prefix, overwrite, payload, input_dtb):
    if overwrite and hashlib.sha256(vendor_parts(payload)[2]).hexdigest() != input_dtb:
        raise ValueError("Installed vendor_boot DTB changed after detection")
    tree = archive.read((prefix or "profiles/hypert-os406-marble/") + "dtb")
    if hashlib.sha256(tree).hexdigest() != "@BASE@":
        raise ValueError("Marble EvoX DTB mismatch")
    print("Marble 84: paired EvoX SM7475 DTB and DTBO", flush=True)
    return tree


'''.replace('@BASE@',base_hash)+stage[end:]
  compile(stage,'stage.py','exec')
  changes['stage/stage.py']=stage.encode()
  temp=path.with_suffix('.partial')
  with zipfile.ZipFile(temp,'w',allowZip64=True) as out:
   for item in z.infolist():
    data=changes[item.filename] if item.filename in changes else z.read(item)
    out.writestr(copy.copy(item),data,compress_type=item.compress_type,compresslevel=6)
  with zipfile.ZipFile(temp) as final:
   assert final.namelist()==z.namelist() and not final.testzip()
   for n in final.namelist():
    assert final.read(n)==(changes[n] if n in changes else z.read(n))
 os.replace(temp,path)
if __name__=='__main__':run(Path(sys.argv[1]),sys.argv[2])
