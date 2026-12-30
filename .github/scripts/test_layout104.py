import ast,io,struct,zipfile,sys
import vendor101
from pathlib import Path
def exercise(stage):
    ns={'u32':lambda b,o:struct.unpack_from('<I',b,o)[0],'align':lambda n:(n+4095)&~4095,'struct':struct}
    tree=ast.parse(stage)
    tree.body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('marble_vendor_read','marble_vendor_layout','marble_vendor_verify','vendor_parts','u32')]
    exec(compile(tree,'stage','exec'),ns)
    read=ns['marble_vendor_read']
    verify=ns['marble_vendor_verify']
    data=bytearray(4096*5)
    data[:8]=b'VNDRBOOT'
    for pos,val in [(8,4),(12,4096),(24,16),(2096,2128),(2100,4),(2112,108),(2116,1),(2120,108),(2124,3),(12288,16)]:
        struct.pack_into('<I',data,pos,val)
    data[4096:4100]=bytes.fromhex('02214c18')
    data[8192:8196]=b'tree'
    data[16384:16387]=b'abc'
    data=bytes(data)
    assert read(io.BytesIO(data+bytes(4096)),len(data)+4096)==data
    assert verify(data,data,b'tree',len(data))==data
    for pos in [0,8,12,24,2096,2112,2116,2120,4096,12288,12292]:
        bad=bytearray(data)
        bad[pos]^=1
        try:read(io.BytesIO(bad),len(bad))
        except ValueError:continue
        raise AssertionError(pos)
    for pos in [16,28,2090,2104,12296,12300,12332,16384]:
        bad=bytearray(data)
        bad[pos]^=1
        try:verify(data,bytes(bad),b'tree',len(data))
        except ValueError:continue
        raise AssertionError(pos)
    for offset in (24,2100,2124):
        bad=bytearray(data)
        struct.pack_into('<I',bad,offset,0xffffffff)
        try:ns['marble_vendor_layout'](bad)
        except ValueError:continue
        raise AssertionError(offset)
    for boundary in (4095,8191,12287,16383,20479):
        try:ns['marble_vendor_layout'](data[:boundary])
        except ValueError:continue
        raise AssertionError(boundary)
    print('vendor_boot 104: valid padded input and 27 negative checks passed')

if __name__=='__main__':
    with zipfile.ZipFile(sys.argv[1]) as z:
        stage=z.read('stage/stage.py').decode()
        if 'def marble_vendor_layout(' not in stage:
            assert '--reference' in sys.argv
            stage=vendor101.install(stage)
        exercise(stage+'\n'+z.read('stage/image_layout.py').decode())
