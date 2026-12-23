#!/usr/bin/env python3
"""Package verified AMD Image/modules with guarded Marble ROM-port support."""
import argparse, collections, csv, gzip, hashlib, io, json, re, shutil, subprocess, tarfile, tempfile, zipfile
from pathlib import Path, PurePosixPath
from patch_marble_port_support import patch_stage, test_stage

BASE_SHA = '7e71445a0d782a479ce65478a342cd55a1c49c7c0e287ee5cbc85aa6cb281bbe'
KREL = '6.6.165-4k-marble-r1'
AMD_COMMIT = '6f8cff6878d021a70ec225a44e0b7a9099f859c5'
MODULE_REV = '0866e1a75f33a426beab5a0c1a22ffdc227166ae'
BASELINE = {
 'install.sh':'4c767d0cc62cb0496e761e77e4e11a4c38e37cb39ac34c7e6a750cacda23ca7a',
 'META-INF/com/google/android/update-binary':'973a562556e91b9c07b055c2c2ad365ed1bcd6af899dd9fbb17767541e424cdb',
 'META-INF/com/google/android/updater-script':'aadb4a21a91cf06e84560ceb7ee115f76f412747cb0bbb418e5cab51c6956aa6',
 'LICENSE.AnyKernel3':'df6f65da47d459fdf2a2ef0eadb34f37d838befc91352b64a84f35507bea95cd',
 'tools/zipstore':'a9873ec0e1e648f1e7102ed4dd0d8b4a0dda8c4b17297fde793ef660e72992d2',
 'tools/lptools':'28f288a0312fecbab4422d3d425d9c973591f92400036a19d9536f7f22299d67',
 'tools/marble-tool':'1c9e39aec94e1de645882df309d2c7af14f7c3b83b6469d69ec1a663f1a3ee15',
 'tools/busybox':'c2f279d1d5640a0f327890d41cad594c0f059f3fed3f96dd72fdcc4f5e18ec02',
 'stage/recipes.py':'569727734da4a6d05b7e91e0d477de9a8c64ad696533887caa9c8677dfb8e7a9',
 'stage/image_layout.py':'4564803ce464e6b29a81c1c52f76cb56c34031092000c5133c882545be14775c',
 'stage/avbtool.py':'1183d0d19467b24b064e59191e3040260ede45f2bacaa8aa44f47be460909bb5',
 'stage/standby.py':'1e3d71b7367ee6223f205bfa314a721b4093c19d418b8a70f090bf4d24e862e0',
 'stage/compat.py':'d11b9b2d3c5808799cc52a23ab2b98497cf6fab8e6c4145169efe718844785a6',
 'stage/module_deps.py':'66ecfa99df118379636689704c04dd9d7b12e43b96b939cd61af5c2c2ecbbf96',
 'recovery/skyward-v4':'726f0cbf6c30bf144968c5fc0ff4a9c54c9085b6597e99cda23af165a12f5ad5',
 'recovery/skyward-avb-footer':'0173aadedb6073e1ecd4aa2a115b48b5c312799293c81360f95977bb762ade3d',
}

def sha(b): return hashlib.sha256(b).hexdigest()
def blobkey(b): return 'files/'+sha(b)
def read_payload(z, a):
 b=z.read(a['payload']); k=a['payload']
 if k.startswith('files/') and sha(b)!=k.split('/',1)[1]: raise ValueError('bad payload '+k)
 return b

def kernel_release(image):
 if image[:2]==b'\x1f\x8b': image=gzip.decompress(image)
 if image[56:60]!=b'ARM\x64': raise ValueError('not arm64 Image')
 m=re.search(rb'Linux version ([456]\.\d+\.\d+[^ \x00]*) \(',image)
 if not m: raise ValueError('Image release not found')
 return m.group(1).decode()

def artifact(path, variant):
 sums=path/'SHA256SUMS'
 subprocess.run(['sha256sum','--check',str(sums)],cwd=path,check=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 req=['Image','dtbo.img','early.tar.zst','modules.tar.zst','.config','Module.symvers','certs/signing_key.x509','verified-modules.tsv']
 for n in req:
  if not (path/n).is_file(): raise ValueError(f'{variant}: missing {n}')
 image=(path/'Image').read_bytes(); cfg=(path/'.config').read_text().splitlines()
 if kernel_release(image)!=KREL: raise ValueError(f'{variant}: wrong kernel release')
 for x in ['CONFIG_LTO_CLANG_THIN=y','CONFIG_MI_DCVS_ARBI=y','CONFIG_SCHED_WALT=m','CONFIG_LRU_GEN=y','CONFIG_LRU_GEN_ENABLED=y','CONFIG_ZRAM_WRITEBACK=y','CONFIG_ZRAM_MULTI_COMP=y','CONFIG_MARBLE_MILLET=y','# CONFIG_MI_WIRELESS is not set']:
  if x not in cfg: raise ValueError(f'{variant}: config missing {x}')
 if variant=='nova':
  for x in ['CONFIG_KSU=y','CONFIG_KPM=y','CONFIG_KSU_SUSFS=y','CONFIG_KSU_SUSFS_INLINE_HOOK=y','CONFIG_KSU_MANUAL_HOOK=y']:
   if x not in cfg: raise ValueError('Nova missing '+x)
 elif '# CONFIG_KSU is not set' not in cfg: raise ValueError('Rootless unexpectedly has KSU')
 with (path/'verified-modules.tsv').open() as f: rows=list(csv.DictReader(f,delimiter='\t'))
 if len(rows)!=441 or any(r['CMS']!='verified' or r['vermagic']!=KREL+' SMP preempt mod_unload modversions aarch64' for r in rows):
  raise ValueError(f'{variant}: signed module manifest invalid')
 return {'image':image,'dtbo':(path/'dtbo.img').read_bytes(),'cert':(path/'certs/signing_key.x509').read_bytes(),'early':path/'early.tar.zst','mods':path/'modules.tar.zst'}

def modules_from_tar(path, moddep):
 raw=subprocess.check_output(['zstd','-dc',str(path)])
 out={}
 with tarfile.open(fileobj=io.BytesIO(raw),mode='r:') as t:
  for m in t.getmembers():
   if not m.isfile() or not m.name.endswith('.ko'): continue
   b=t.extractfile(m).read(); name,hard,aliases,soft=moddep.module_info(b)
   if name in out: raise ValueError('duplicate module '+name)
   out[name]={'blob':b,'hard':hard,'aliases':aliases,'soft':soft}
 return out

def expected(actions): return {PurePosixPath(p).name[:-3].replace('-','_') for p in actions if p.endswith('.ko')}
def add_payload(payloads,b): k=blobkey(b); payloads[k]=b; return k

def alias_data(mods):
 lines=sorted({f'alias {a} {n}' for n,v in mods.items() for a in v['aliases']})
 return ('# Aliases extracted from modules themselves.\n'+'\n'.join(lines)+'\n').encode()
def softdep_data(mods):
 lines=sorted({f'softdep {n} {s}' for n,v in mods.items() for s in v['soft']})
 return ('# Soft dependencies extracted from modules themselves.\n'+'\n'.join(lines)+'\n').encode()

def collect_payloads(obj,out):
 if isinstance(obj,dict):
  if isinstance(obj.get('payload'),str): out.add(obj['payload'])
  for v in obj.values(): collect_payloads(v,out)
 elif isinstance(obj,list):
  for v in obj: collect_payloads(v,out)

def crc_map(mods):
 out={}
 with tempfile.TemporaryDirectory(prefix='marble-crc-') as td:
  for name,info in mods.items():
   path=Path(td)/(name+'.ko'); path.write_bytes(info['blob'])
   rows=subprocess.check_output(['modprobe','--dump-modversions',str(path)],text=True,stderr=subprocess.DEVNULL)
   for row in rows.splitlines():
    crc,sym=row.split(None,1)
    if sym in out and out[sym]!=crc: raise ValueError('conflicting imported CRC for '+sym)
    out[sym]=crc
 return out

def integrate(source,variant,art,moddep):
 cpath=f'payload/{variant}/components.zip'; lpath=f'payload/{variant}/module-layout.json'
 with zipfile.ZipFile(io.BytesIO(source.read(cpath))) as old:
  recipe=json.loads(old.read('recipe.json')); layout=json.loads(source.read(lpath))
  boot=recipe['vendor_boot']['paths']; dlkm=recipe['filesystem']['vendor_dlkm']
  if sum(p.endswith('.ko') for p in boot)!=86 or sum(p.endswith('.ko') for p in dlkm)!=441: raise ValueError('unexpected source module counts')
  early=modules_from_tar(art['early'],moddep); later=modules_from_tar(art['mods'],moddep)
  if set(early)!=expected(boot): raise ValueError(f'{variant}: early module set mismatch')
  if set(later)!=expected(dlkm): raise ValueError(f'{variant}: vendor_dlkm module set mismatch')
  for n in set(early)&set(later):
   if early[n]['blob']!=later[n]['blob']: raise ValueError(f'{variant}: duplicate partition copy differs: {n}')
  payloads={}
  for p,a in boot.items():
   if p.endswith('.ko'):
    b=early[PurePosixPath(p).name[:-3].replace('-','_')]['blob']; a['payload']=add_payload(payloads,b); layout['vendor_boot'][p][6]=len(b)
  for p,a in dlkm.items():
   if p.endswith('.ko'):
    b=later[PurePosixPath(p).name[:-3].replace('-','_')]['blob']; a['payload']=add_payload(payloads,b); layout['vendor_dlkm'][p]['sha256']=sha(b)
  for actions,mods,label in [(boot,early,'vendor_boot'),(dlkm,later,'vendor_dlkm')]:
   for file,data in [('modules.alias',alias_data(mods)),('modules.softdep',softdep_data(mods))]:
    p='lib/modules/'+file
    if p not in actions: raise ValueError(f'{label}: {file} missing')
    actions[p]['payload']=add_payload(payloads,data)
   lp='lib/modules/modules.load'
   if lp not in actions: raise ValueError(f'{label}: modules.load missing')
   load=read_payload(old,actions[lp]).decode().splitlines()
   names=[x.strip().replace('-','_') for x in load if x.strip()]
   if len(names)!=len(set(names)) or set(names)-set(mods): raise ValueError(f'{label}: modules.load unresolved')
  tmp=io.BytesIO()
  with zipfile.ZipFile(tmp,'w',allowZip64=True) as out:
   for i in old.infolist():
    if i.filename=='recipe.json' or (i.filename.startswith('files/') and i.filename in payloads): continue
    out.writestr(i,old.read(i),compress_type=i.compress_type,compresslevel=1)
   for k,b in sorted(payloads.items()): out.writestr(k,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=1)
   out.writestr('recipe.json',json.dumps(recipe,sort_keys=True,indent=2)+'\n',compress_type=zipfile.ZIP_DEFLATED,compresslevel=1)
  tmp.seek(0)
  with zipfile.ZipFile(tmp) as comp:
   before={p for p in boot if p.endswith('.ko')}
   view=moddep.resolve_components(comp,recipe,layout,None,read_payload)
   after={p for p in boot if p.endswith('.ko')}
   if before!=after or len(after)!=86: raise ValueError('dependency resolver would change the 86-module early set')
   for p,a in dlkm.items():
    if 'payload' in a and p in layout['vendor_dlkm']: layout['vendor_dlkm'][p]['sha256']=sha(view.read(a['payload']))
   for p,a in boot.items():
    if 'payload' in a and p in layout['vendor_boot']: layout['vendor_boot'][p][6]=len(view.read(a['payload']))
   refs=set(); collect_payloads(recipe,refs); refs.add(recipe['vendor_boot']['dtb'])
   final=io.BytesIO()
   with zipfile.ZipFile(final,'w',allowZip64=True) as out:
    for i in comp.infolist():
     if i.filename=='recipe.json' or i.filename.startswith('files/') or i.filename.startswith('dtb/'): continue
     out.writestr(i,comp.read(i),compress_type=i.compress_type,compresslevel=1)
    for k in sorted(refs):
     b=view.read(k)
     if k.startswith('files/') and sha(b)!=k.split('/',1)[1]: raise ValueError('payload hash mismatch '+k)
     out.writestr(k,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=1)
    out.writestr('recipe.json',json.dumps(recipe,sort_keys=True,indent=2)+'\n',compress_type=zipfile.ZIP_DEFLATED,compresslevel=1)
  return art['image'],final.getvalue(),json.dumps(layout,sort_keys=True,separators=(',',':')).encode(),set(later),{n:(v['hard'],v['soft']) for n,v in later.items()},crc_map(later)

def main():
 p=argparse.ArgumentParser(); p.add_argument('--source',type=Path,required=True); p.add_argument('--nova',type=Path,required=True); p.add_argument('--rootless',type=Path,required=True); p.add_argument('--run-id',required=True); p.add_argument('--overlay-commit',required=True); p.add_argument('--output',type=Path,required=True); a=p.parse_args()
 srcbytes=a.source.read_bytes()
 if sha(srcbytes)!=BASE_SHA: raise SystemExit('Skyward source ZIP SHA mismatch')
 nova=artifact(a.nova,'nova'); root=artifact(a.rootless,'rootless')
 if sha(nova['dtbo'])!=sha(root['dtbo']): raise SystemExit('Nova/Rootless DTBO differ')
 with zipfile.ZipFile(io.BytesIO(srcbytes)) as source:
  if source.testzip(): raise SystemExit('Source ZIP corrupt')
  stage_bytes=patch_stage(source.read('stage/stage.py')); test_stage(stage_bytes)
  names=[i.filename for i in source.infolist()]
  if len(names)!=len(set(names)) or any(n.startswith('/') or '..' in PurePosixPath(n).parts for n in names): raise SystemExit('Unsafe or duplicate ZIP paths')
  for n,h in BASELINE.items():
   if sha(source.read(n))!=h: raise SystemExit('Installer/Recovery baseline changed: '+n)
  if sha(source.read('hardware/HyperT.img'))!=sha(nova['dtbo']): raise SystemExit('New DTBO differs from existing HyperT profile')
  with tempfile.TemporaryDirectory() as td:
   stage=Path(td)/'stage'; stage.mkdir(); (stage/'module_deps.py').write_bytes(source.read('stage/module_deps.py'))
   import sys; sys.path.insert(0,str(stage)); import module_deps
   results={}
   for name,art in [('nova',nova),('rootless',root)]: results[name]=integrate(source,name,art,module_deps)
   if results['nova'][3]!=results['rootless'][3] or results['nova'][4]!=results['rootless'][4]: raise SystemExit('Nova/Rootless module or dependency sets differ')
   if results['nova'][5]!=results['rootless'][5]: raise SystemExit('Nova/Rootless imported CRC maps differ')
   profile=json.loads(source.read('profile.json')); profile['developer_actions_run']=int(a.run_id); profile['developer_commit']=AMD_COMMIT; profile['patch_overlay_commit']=a.overlay_commit; profile['module_source_revision']=MODULE_REV; profile['release_revision']='6.6.165-r3-marble-port'
   bind=profile['run50836339879']
   for name,art in [('nova',nova),('rootless',root)]:
    image,comp,layout,_,_,_=results[name]; bind[name]={'cert':sha(art['cert']),'components':sha(comp),'dtb':bind[name]['dtb'],'image':sha(image),'layout':sha(layout)}
   repl={'kernels/nova':results['nova'][0],'kernels/rootless':results['rootless'][0],'payload/nova/components.zip':results['nova'][1],'payload/rootless/components.zip':results['rootless'][1],'payload/nova/module-layout.json':results['nova'][2],'payload/rootless/module-layout.json':results['rootless'][2],'profile.json':(json.dumps(profile,sort_keys=True,indent=2)+'\n').encode(),'stage/stage.py':stage_bytes}
   a.output.parent.mkdir(parents=True,exist_ok=True)
   with tempfile.TemporaryDirectory() as td2:
    rootdir=Path(td2)
    for n,b in repl.items():
     f=rootdir/n; f.parent.mkdir(parents=True,exist_ok=True); f.write_bytes(b)
    shutil.copyfile(a.source,a.output)
    subprocess.run(['zip','-q','-u','-X',str(a.output),'kernels/nova','kernels/rootless'],cwd=rootdir,check=True)
    subprocess.run(['zip','-q','-u','-X','-0',str(a.output),'payload/nova/components.zip','payload/rootless/components.zip'],cwd=rootdir,check=True)
    subprocess.run(['zip','-q','-u','-X',str(a.output),'payload/nova/module-layout.json','payload/rootless/module-layout.json','profile.json'],cwd=rootdir,check=True)
    subprocess.run(['zip','-q','-u','-X',str(a.output),'stage/stage.py'],cwd=rootdir,check=True)
    subprocess.run(['zip','-T',str(a.output)],check=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 with zipfile.ZipFile(a.output) as final, zipfile.ZipFile(a.source) as original:
  fn=[i.filename for i in final.infolist()]
  if len(fn)!=len(set(fn)): raise SystemExit('Final ZIP has duplicate paths')
  changed=[i.filename for i in original.infolist() if (lambda j:i.CRC!=j.CRC or i.file_size!=j.file_size)(final.getinfo(i.filename))]
  allowed={'kernels/nova','kernels/rootless','payload/nova/components.zip','payload/rootless/components.zip','payload/nova/module-layout.json','payload/rootless/module-layout.json','profile.json','stage/stage.py'}
  required={'profile.json','payload/nova/components.zip','payload/rootless/components.zip','payload/nova/module-layout.json','payload/rootless/module-layout.json','stage/stage.py'}
  if not set(changed)<=allowed or not required<=set(changed): raise SystemExit('Unexpected package changes: '+str(changed))
  for n,h in BASELINE.items():
   if sha(final.read(n))!=h: raise SystemExit('Installer/Recovery regression: '+n)
  if final.read('stage/stage.py') != stage_bytes: raise SystemExit('Generic Marble-port stage payload mismatch')
  test_stage(final.read('stage/stage.py'))
  prof=json.loads(final.read('profile.json')); bind=prof['run50836339879']
  for v in ('nova','rootless'):
   if sha(final.read(f'kernels/{v}'))!=bind[v]['image'] or sha(final.read(f'payload/{v}/components.zip'))!=bind[v]['components'] or sha(final.read(f'payload/{v}/module-layout.json'))!=bind[v]['layout']: raise SystemExit(v+' profile binding mismatch')
 print('FINAL_ZIP_OK'); print('Changed:',', '.join(sorted(changed))); print('SHA256:',sha(a.output.read_bytes())); print('Size:',a.output.stat().st_size); print('Both variants have identical module/dependency/CRC sets; AMD KMI/signature checks passed before packaging.'); print('install.sh, Recovery, and known profile payloads remain unchanged; guarded generic Marble-port staging is enabled.')
if __name__=='__main__': main()
