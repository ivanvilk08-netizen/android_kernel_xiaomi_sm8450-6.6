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

if sys.argv[1]=='patch':
 for panel_id,size in [('02-0a',6),('0d-0b',2)]:
  path=Path(f'evo-dts/qcom/display/display/dsi-panel-m16t-36-{panel_id}-dsc-vid.dtsi')
  text=path.read_text()
  if panel_id=='02-0a':
   text=once(text,'qcom,dsi-supported-dfps-list = <60 120 90 30>;','qcom,dsi-supported-dfps-list = <60 120 90>;')
   text=once(text,'\tmi,dfps-hfp-fps = <30>;\n','')
  text=once(text,'\tmi,disable-dimming-bl;\n','')
  key='qcom,mdss-dsi-nolp-command = ['
  text=once(text,key,'qcom,mdss-dsi-nolp-command-update = <0x51 0 '+str(size)+'>;\n'+('\t'* (4 if size==6 else 3))+key)
  path.write_text(text)
 sys.exit(0)

assert Path('ukee.bin').read_bytes()==base
f=Path('marble-sm7475-pm8008-overlay.bin').read_bytes()
pos=check(f,8)['interrupts'][0]+4
f=edit79(f[:pos]+struct.pack('>I',2)+f[pos+4:])
check(f,2)
merge(base,src[64:],2)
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
expected=copy.deepcopy(current)
for id,size in [('02_0a',6),('0d_0b',2)]:
 n,=[lookup[i] for i in num(goodix['panel']) if lookup[i].endswith('36_'+id+'_dsc_vid')]
 assert expected[n].pop('mi,disable-dimming-bl')==b''
 if size==6:
  assert num(expected[n].pop('mi,dfps-hfp-fps'))==(30,)
  expected[n]['qcom,dsi-supported-dfps-list']=struct.pack('>3I',60,120,90)
 tm=n+'/qcom,mdss-dsi-display-timings/timing@0'
 key='qcom,mdss-dsi-nolp-command-update'
 cmd=result[tm]['qcom,mdss-dsi-nolp-command']
 assert cmd[7]==0x51 and int.from_bytes(cmd[5:7],'big')==size+1
 expected[tm][key]=struct.pack('>3I',0x51,0,size)
 assert expected[tm][key]==prior[tm][key]
 print(id,'rates',num(result[n]['qcom,dsi-supported-dfps-list']),'NOLP',num(result[tm][key]))
assert expected==result, [n for n in set(result)|set(expected) if result.get(n)!=expected.get(n)][:12]
print('EvoX merged tree verified. Only approved panel properties changed.')
h=bytearray(src[:64])
struct.pack_into('>I',h,4,len(f)+64)
struct.pack_into('>I',h,32,len(f))
new=bytes(h)+f
edits={member:new}
cfg=json.loads(b.read('profile.json'))
cfg['dtbo_files'][member]=sha(new)
cfg['marble_dtbo'].update(payload_bytes=len(new),payload_sha256=sha(new),fingerprint=sha(new[40:64]+hashlib.sha256(f).digest()),source_release='Marble 84 EvoX R2')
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
