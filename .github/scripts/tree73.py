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
def convert(data,edge):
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
 lookup={num(n['phandle'][1])[0]:n for n in t.values() if 'phandle' in n}
 assert v['status'][1] in (b'ok\0',b'okay\0')
 assert num(v['interrupt-parent'][1])[0]==num(v['goodix,irq-gpio'][1])[0]
 for prop in ['avdd-supply','iovdd-supply','interrupt-parent','pinctrl-0','pinctrl-1']:
  assert all(k in lookup for k in num(v[prop][1]))
 panels=[lookup[k]['qcom,mdss-dsi-panel-name'][1] for k in num(v['panel'][1])]
 assert all(any(name.startswith(b'xiaomi 36 '+id+b' ') for name in panels) for id in (b'02 0a',b'0d 0b'))
 print('Verified SM7475 merged DT',sha(selected),irq,panels)
def encode(o):return (json.dumps(o,sort_keys=True,indent=2)+'\n').encode()
def run(path,mode):
 edge=mode=='Edge'
 assert mode in ('Edge','Legacy')
 changes={}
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
    prof['marble72_dtbo']=sha(raw)
    changes[pref+'profile.json']=encode(prof)
    bases=[z.read(pref+'dtb')]
   else:
    entry=config['universal_dtbo']
    entry.update(payload_sha256=sha(new),fingerprint=sha(new[40:64]+hashlib.sha256(new[64:]).digest()))
    bases=[]
    for variant in ('rootless','nova'):
     with zipfile.ZipFile(io.BytesIO(z.read('payload/'+variant+'/components.zip'))) as c:
      bases.append(c.read(json.loads(c.read('recipe.json'))['vendor_boot']['dtb']))
   for base in bases:merge(base,new[64:],2 if edge else 8)
  config['goodix_irq_variant']=mode
  changes['profile.json']=encode(config)
  stage=z.read('stage/stage.py').decode()
  anchor='        (len(target_dtbo), target_dtbo_hash),'
  assert stage.count(anchor)==1
  stage=stage.replace(anchor,anchor+'\n        (len(target_dtbo), profile["marble72_dtbo"]),')
  stage=stage.replace('using embedded known-good universal DTBO.',f'using Marble 73 {mode} DTBO.').replace('published known-good','validated')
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
