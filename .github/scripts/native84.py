"""Use only the original SM7475 Marble entry, authenticated during both kernel builds."""
import sys,struct,zipfile,json,hashlib
from pathlib import Path
import tree84 as tree
import one84 as one

matrix='534314b025c7c039e57fc90307218a09e53a32d36bbcb47f964f6c06c8cdfca8'
entry='e185d7365c71d08026e579b236400188f071328c4fca735c0e77383bb63d7be8'
def select(data):
 assert tree.sha(data)==matrix
 magic,size,header,stride,count,start,page,version=tree.num(data[:32])
 assert magic==0xd7b7ab1e and count==9 and stride>=32 and start+count*stride<=size<=len(data)
 found=[]
 for i in range(count):
  n,pos=struct.unpack_from('>2I',data,start+i*stride)
  assert start+count*stride<=pos and pos+n<=size
  f=data[pos:pos+n]
  root=tree.props(f)['']
  if all(tree.num(root[k][1])==v for k,v in [('qcom,msm-id',(591,65536)),('xiaomi,miboard-id',(15,0)),('qcom,board-id',(65544,0))]):
   found.append(f)
 overlay,=found
 assert tree.sha(overlay)==entry
 tree.check(overlay,8)
 return overlay

def make(overlay,page):
 assert page in (2048,4096)
 n=len(overlay)
 return struct.pack('>16I',0xd7b7ab1e,64+n,32,32,1,32,page,0,n,64,0,0,0,0,0,0)+overlay

def build(path):
 with zipfile.ZipFile(path) as z:
  native=select(z.read('hardware/HyperT.img'))
 old=tree.convert
 def convert(raw,edge):
  page=tree.word(raw,24)
  original=make(native,page)
  assert original==raw
  return old(original,edge)
 tree.convert=convert
 tree.run(path,'Edge')
 one.runtime=one.once(one.runtime,'    table = marble_table(archive, prefix)','''    # A non-profiled port can also have a 4 KiB DT table. Preserve
    # its table geometry without switching vendor_boot DTB profiles.
    table_profile = prefix
    if not prefix:
        with source["dtbo"].open("rb") as installed:
            header = installed.read(32)
        if len(header) != 32 or struct.unpack_from(">I", header)[0] != 0xd7b7ab1e:
            raise ValueError("Invalid installed DTBO header")
        if struct.unpack_from(">I", header, 24)[0] == 4096:
            table_profile = "profiles/os2-215-marble/"
    table = marble_table(archive, table_profile)''')
 one.runtime=one.once(one.runtime,'    if hashlib.sha256(table).hexdigest() != expected:', '''    if not prefix and table_profile:
        expected = json.loads(archive.read(table_profile+"profile.json"))["trees"]["dtbo"]
    if hashlib.sha256(table).hexdigest() != expected:''')
 one.runtime=one.runtime.replace('Marble 74:', 'Marble 84:')
 one.compact(path)
 one.tests()
 v=Path("verify.py")
 key="    fail(lambda: st.prepare_dtbo_payload("
 v.write_text(one.once(v.read_text(),key,'''    for page in (4096,2048):
        raw=z.read("hardware/marble.dtbo")
        wanted=raw[:24]+struct.pack(">I",page)+raw[28:]
        source["dtbo"].write_bytes(wanted)
        st.prepare_dtbo_payload(source,z,"",cfg,None,None,None,{"dtbo":24<<20},d/"unprofiled")
        assert (d/"unprofiled").read_bytes()==wanted
    print("Generic Marble 2048/4096 DT table tests passed")
'''+key))

def verify(path):
 one.verify(path)
 with zipfile.ZipFile(path) as z:
  f=z.read(one.member)[64:]
  f=tree.edit79(f,True)
  offset=tree.check(f,2)['interrupts'][0]+4
  original=f[:offset]+struct.pack('>I',8)+f[offset+4:]
  assert tree.sha(original)==tree.overlay_hash
  assert tree.sha(z.read(one.member))=='c5df532f03f7bb88815404ff63f1c9c4b1a2d79711b0a36211ceb0383fa16136'
  for n in z.namelist():
   with z.open(n) as stream:
    if stream.read(4)==b'\xd7\xb7\xab\x1e':
     assert n==one.member,n
  print("Marble 15/0, SM7475: EvoX overlay, IRQ trigger corrected and native AOD cache enabled",tree.sha(f))
if __name__=='__main__':
 path=Path(sys.argv[1])
 if sys.argv[2]=='build':build(path)
 verify(path)
