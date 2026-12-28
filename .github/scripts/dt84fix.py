"""Compile Marble display compatibility DTS for the 84 kernel, verify against 83."""
from tree84 import *
import re,types
from one84 import table,member,prefixes,once
a,b=[zipfile.ZipFile(i+'.zip') for i in ('83','84')]
old,src=[z.read(member) for z in [a,b]]
assert sha(old)=='5d9a37928b0e5c82824052ebdf86861be840f694380534e6274df4325352e665'
assert sha(src)=='c5df532f03f7bb88815404ff63f1c9c4b1a2d79711b0a36211ceb0383fa16136'
base=b.read(prefixes[0]+'dtb')
assert sha(base)==base_hash
def panel(path):
 return re.search(r'/qcom,mdss_dsi_m16t_36_(02_0a|0d_0b)_dsc_vid(/|$)',path) is not None
def values(f):
 return {n:{k:v[1] for k,v in p.items()} for n,p in props(f).items()}
def compile_panel_dts():
 # Begin with the boot-tested overlay. Keep the six 84 battery cooling maps.
 # Reference cells and relocation tables must remain intact.
 raw=bytearray(old[64:])
 seen=set()
 for n,p in props(bytes(raw)).items():
  m=re.search(r'/(vbat|vph)_gpu([012])$',n)
  if not m or 'cooling-device' not in p or n.startswith('/__'):continue
  pos,v=p['cooling-device']
  idx=int(m[2])
  print('cooling',n,num(v))
  if len(v)!=12 or num(v)[1:]!=[(2,2),(4,4),(3,3)][idx]:continue
  struct.pack_into('>II',raw,pos+4,*[(1,1),(2,2),(4,0xffffffff)][idx])
  seen.add(m[0])
 print('GPU maps',seen)
 assert len(seen)==6
 # Emit byte arrays to preserve arbitrary DSI command sequences and fixup offsets.
 pos=word(raw,8)
 strings=word(raw,12)
 lines=['/dts-v1/;']
 depth=0
 while True:
  op=word(raw,pos);pos+=4
  if op==1:
   end=raw.index(0,pos)
   lines.append('  '*depth+(raw[pos:end].decode() or '/')+' {')
   depth+=1;pos=(end+4)&~3
  elif op==2:
   depth-=1;lines.append('  '*depth+'};')
  elif op==3:
   length,off=struct.unpack_from('>II',raw,pos);pos+=8
   start=strings+off
   key=raw[start:raw.index(0,start)].decode()
   data=raw[pos:pos+length]
   lines.append('  '*depth+key+(' = ['+data.hex(' ')+']' if data else '')+';')
   pos=(pos+length+3)&~3
  elif op==4:continue
  elif op==9:break
  else:raise ValueError(op)
 assert depth==0
 dts=('\n'.join(lines)+'\n').encode()
 Path('marble-84-display.dts').write_bytes(dts)
 f=subprocess.check_output(['dtc','-q','-I','dts','-O','dtb','marble-84-display.dts'])
 before,after=values(bytes(raw)),values(f)
 print('DTS roundtrip differences',[n for n in set(before)|set(after) if before.get(n)!=after.get(n)][:10])
 assert before==after
 return f
f=compile_panel_dts()
merge(base,src[64:],2)
check(f,2)
def merged(o):
 Path('base').write_bytes(base)
 Path('overlay').write_bytes(o)
 subprocess.run(['fdtoverlay','-i','base','-o','combined','overlay'],check=True)
 return values(Path('combined').read_bytes())
prior,current,result=map(merged,[old[64:],src[64:],f])
lookup={num(p['phandle'])[0]:n for n,p in result.items() if 'phandle' in p}
goodix,=[p for n,p in result.items() if n.endswith('/m16t-touch@0')]
assert goodix['status'] in (b'okay\0',b'ok\0')
for key in ['panel','avdd-supply','iovdd-supply','interrupt-parent','pinctrl-0','pinctrl-1']:
 assert all(i in lookup for i in num(goodix[key]))
for i in num(goodix['panel']):
 n=lookup[i]
 if not panel(n):continue
 k='qcom,dsi-supported-dfps-list'
 rates=num(result[n][k])
 print('Panel',n,'84',num(current[n][k]),'R1',rates)
 assert 60 in rates and 120 in rates and result[n]==prior[n]
maps=[n for n in result if re.search(r'/(vbat|vph)_gpu[012]$',n)]
assert len(maps)==6
for n in maps:
 assert result[n]['cooling-device']==current[n]['cooling-device']
 prior[n]['cooling-device']=result[n]['cooling-device']
assert prior==result
panels=[n for n in result if panel(n)]
assert len(panels)>=4 and all(result[n]==prior[n] for n in panels)
print('Verified panel nodes',len(panels),'including all command bytes. Merged tree equals 83 on Ukee except GPU cooling.')
h=bytearray(old[:64])
struct.pack_into('>I',h,4,len(f)+64)
struct.pack_into('>I',h,32,len(f))
new=bytes(h)+f
edits={member:new}
cfg=json.loads(b.read('profile.json'))
cfg['dtbo_files'][member]=sha(new)
cfg['marble_dtbo'].update(payload_bytes=len(new),payload_sha256=sha(new),fingerprint=sha(new[40:64]+hashlib.sha256(f).digest()),source_release='Marble 84 display compatibility')
edits['profile.json']=encode(cfg)
for pref,page in zip(prefixes,[2048,4096]):
 p=json.loads(b.read(pref+'profile.json'))
 assert p['trees']['dtbo']==sha(table(src,page))
 assert p['trees']['dtb']==sha(base)==sha(b.read(pref+'dtb'))
 p['original84_dtbo']=p['trees']['dtbo']
 p['trees']['dtbo']=sha(table(new,page))
 edits[pref+'profile.json']=encode(p)
s=b.read('stage/stage.py').decode()
s=once(s,'len(raw) != 260636','len(raw) != '+str(len(new)))
s=once(s,sha(src),sha(new))
anchor='        (259207, profile["marble83_dtbo"]),'
s=once(s,anchor,anchor+'\n        (260636, profile["original84_dtbo"]),')
compile(s,'stage.py','exec')
edits['stage/stage.py']=s.encode()
with zipfile.ZipFile(sys.argv[1],'w') as dst:
 for item in b.infolist():
  n=item.filename
  dst.writestr(copy.copy(item),edits[n] if n in edits else b.read(n))
with zipfile.ZipFile(sys.argv[1]) as dst:
 assert dst.namelist()==b.namelist() and set(edits)<=set(dst.namelist())
 for n in dst.namelist():
  assert dst.read(n)==(edits[n] if n in edits else b.read(n)),n
 env=dict(struct=struct,hashlib=hashlib,json=json,compat=types.SimpleNamespace(dtbo_fingerprint=lambda p:sha(p.read_bytes()[40:64]+hashlib.sha256(p.read_bytes()[64:]).digest())))
 exec(s[s.index('def marble_table('):s.index('def check_installed_rom(')],env)
 for pref,page in zip(prefixes,[2048,4096]):
  for key in (pref,''):
   for source in [old,src,new]:
    Path('installed').write_bytes(table(source,page))
    env['prepare_dtbo_payload']({'dtbo':Path('installed')},dst,key,cfg,json.loads(dst.read(pref+'profile.json')),None,None,{'dtbo':24<<20},Path('output'))
    assert Path('output').read_bytes()==table(new,page)
 print('ZIP verified: kernel, vendor boot base, modules and OTA4 unchanged. DTBO',len(new),sha(new))
