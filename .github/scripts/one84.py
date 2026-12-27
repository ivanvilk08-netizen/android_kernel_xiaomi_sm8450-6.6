"""One Edge FDT for both Xiaomi panels. Preserve profile-specific table page sizes."""
from pathlib import Path
from tree84 import sha,check,props,num,merge
import zipfile,io,json,struct,copy,os,sys
member='hardware/marble.dtbo'
legacy='hardware/universal-ports-dtbo'
prefixes=('profiles/hypert-os406-marble/', 'profiles/os2-215-marble/')
drop={'hardware/dtbo','hardware/HyperT.img',*(p+'dtbo' for p in prefixes)}
def once(s,a,b):
 if s.count(a)!=1:raise RuntimeError('Missing source anchor '+a)
 return s.replace(a,b)
def table(blob,page):
 assert page in (2048,4096)
 return blob[:24]+struct.pack('>I',page)+blob[28:]
runtime='''def marble_table(archive, prefix):
    raw = archive.read("hardware/marble.dtbo")
    if len(raw) != @SIZE@ or struct.unpack_from(">8I", raw) != (0xd7b7ab1e, len(raw), 32, 32, 1, 32, 2048, 0):
        raise ValueError("Invalid Marble single-entry DTBO")
    if hashlib.sha256(raw).hexdigest() != "@DIGEST@":
        raise ValueError("Wrong Marble DTBO")
    if prefix == "profiles/os2-215-marble/":
        return raw[:24] + struct.pack(">I", 4096) + raw[28:]
    if prefix not in ("", "profiles/hypert-os406-marble/"):
        raise ValueError("Unknown Marble device profile")
    return raw


def prepare_dtbo_payload(source, archive, prefix, config, profile, old_desc, hdr, limits, output):
    table = marble_table(archive, prefix)
    if len(table) >= limits["dtbo"]:
        raise ValueError("DTBO does not fit the installed partition")
    expected = profile["trees"]["dtbo"] if prefix else config["dtbo_files"]["hardware/marble.dtbo"]
    if hashlib.sha256(table).hexdigest() != expected:
        raise ValueError("DTBO profile mismatch")
    output.write_bytes(table)
    if output.read_bytes() != table or compat.dtbo_fingerprint(output) != config["marble_dtbo"]["fingerprint"]:
        raise ValueError("Marble DTBO readback failed")
    print("Marble 74: one verified GT9916S overlay for both Xiaomi panels", flush=True)


'''
def compact(path):
 tmp=path.with_suffix('.single')
 with zipfile.ZipFile(path) as z:
  config=json.loads(z.read('profile.json'))
  raw=z.read(legacy)
  assert config['goodix_irq_variant']=='Edge'
  assert config['dtbo_files'][legacy]==sha(raw)
  assert set(config['dtbo_files'])==drop|{legacy}
  for pref,page in zip(prefixes,(2048,4096)):
   assert table(raw,page)==z.read(pref+'dtbo')
   assert json.loads(z.read(pref+'profile.json'))['trees']['dtbo']==sha(table(raw,page))
  config['dtbo_files']={member:sha(raw)}
  config['marble_dtbo']=config.pop('universal_dtbo')
  config['marble_dtbo']['source_release']='Marble 84 EvoX HyperOS 4'
  s=z.read('stage/stage.py').decode()
  start=s.index('def prepare_dtbo_payload(')
  end=s.index('def check_installed_rom(',start)
  s=s[:start]+runtime.replace('@DIGEST@',sha(raw)).replace('@SIZE@',str(len(raw)))+s[end:]
  s=once(s,'target_dtbo = archive.read(prefix + "dtbo")','target_dtbo = marble_table(archive, prefix)')
  s=s.replace('Unknown ports use the universal overlay.', 'Use the shared Marble overlay.')
  compile(s,'stage.py','exec')
  changes={'stage/stage.py':s.encode(),'profile.json':(json.dumps(config,sort_keys=True,indent=2)+'\n').encode()}
  with zipfile.ZipFile(tmp,'w',allowZip64=True) as out:
   for item in z.infolist():
    n=item.filename
    if n in drop:continue
    info=copy.copy(item)
    if n==legacy:info.filename=member
    out.writestr(info,changes[n] if n in changes else z.read(item),compress_type=item.compress_type,compresslevel=6)
  with zipfile.ZipFile(tmp) as out:
   assert not out.testzip()
   assert len(out.namelist())==len(set(out.namelist()))==len(z.namelist())-len(drop)
   for n in z.namelist():
    if n not in drop:assert out.read(member if n==legacy else n)==(changes[n] if n in changes else z.read(n))
 os.replace(tmp,path)
def verify(path):
 with zipfile.ZipFile(path) as z:
  cfg=json.loads(z.read('profile.json'))
  assert not (set(z.namelist()) & (drop|{legacy}))
  assert [n for n in z.namelist() if n.lower().endswith('dtbo')]==[member]
  raw=z.read(member)
  assert cfg['dtbo_files']=={member:sha(raw)}
  assert cfg['marble_dtbo']['payload_sha256']==sha(raw)
  assert num(raw[:32])==(0xd7b7ab1e,len(raw),32,32,1,32,2048,0)
  assert num(raw[32:64])==(len(raw)-64,64,0,0,0,0,0,0)
  f=raw[64:];check(f,2)
  assert num(props(f)['']['qcom,msm-id'][1])==(591,65536)
  for pref,page in zip(prefixes,(2048,4096)):
   assert json.loads(z.read(pref+'profile.json'))['trees']['dtbo']==sha(table(raw,page))
   merge(z.read(pref+'dtb'),f,2)
  for variant in ('rootless','nova'):
   with zipfile.ZipFile(io.BytesIO(z.read('payload/'+variant+'/components.zip'))) as c:
    merge(c.read(json.loads(c.read('recipe.json'))['vendor_boot']['dtb']),f,2)
  print('Single DTBO confirmed',member,len(raw),sha(raw))
def tests():
 p=Path('verify.py')
 s=p.read_text()
 s=once(s,"    other = z.read('hardware/dtbo')","    assert not {'hardware/dtbo','hardware/HyperT.img'}.intersection(z.namelist())")
 s=s.replace(legacy,member).replace("cfg['universal_dtbo']","cfg['marble_dtbo']")
 s=once(s,"z.read(pref + 'dtbo' if pref else 'hardware/marble.dtbo')","st.marble_table(z,pref)")
 s=once(s,'        if pref:\n            assert st.validate_profile_source','''        assert (d / 'staged').read_bytes()[64:]==z.read('hardware/marble.dtbo')[64:]
        if pref:
            expected=4096 if 'os2-215' in pref else 2048
            assert struct.unpack_from(">I",(d/'staged').read_bytes(),24)[0]==expected
            assert st.validate_profile_source''')
 p.write_text(s)
if __name__=='__main__':
 path=Path(sys.argv[1])
 if sys.argv[2]=='compact':compact(path)
 if sys.argv[2]=='tests':tests()
 verify(path)
