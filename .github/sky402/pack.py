from pathlib import Path
assert __debug__
exec(Path('.github/scripts/recovery167.py').read_text().split('path=Path(sys.argv[1])')[0])
def encode(data):
    packed=bytearray(b'\x02\x21\x4c\x18')
    for i in range(0,len(data),4<<20):
        block=run("lz4","-l","-9","-c",data=data[i:i+(4<<20)])
        assert block[:4]==packed[:4] and int.from_bytes(block[4:8],"little")==len(block)-8<8<<20
        packed.extend(block[4:])
    assert unpack(packed)==data
    return packed

def contents(r):
    rows=list(records(r))
    hashed={name:(r[p+14:p+54],sha(r[a:b])) for name,p,a,b,i in rows}
    assert len(hashed)==len(rows)
    return hashed

def replace(r,binary):
    (p,a,b,i),=[(p,a,b,i) for name,p,a,b,i in records(r) if name=='system/bin/recovery']
    assert r[a:a+4]==binary[:4]==b'\x7fELF' and binary[18:20]==b'\xb7\x00' and b'M402:' in binary
    head=r[:p+54]+f'{len(binary):08x}'.encode()+r[p+62:a]
    new=head+binary+bytes(-len(binary)%4)+r[i:]
    new+=bytes(-len(new)%512)
    before,after=contents(r),contents(new)
    assert before.keys()==after.keys()
    assert [n for n in before if before[n]!=after[n]]==['system/bin/recovery']
    assert after['system/bin/recovery'][1]==sha(binary)
    return new

with tempfile.TemporaryDirectory() as d, zipfile.ZipFile('base.zip') as z:
    tmp=Path(d)
    tool=tmp/'avbtool.py'
    tool.write_bytes(z.read('stage/avbtool.py'))
    avb=[sys.executable,tool]
    binary=Path('recovery').read_bytes()
    key=tmp/'test.pem'
    run('openssl','genrsa','-out',key,'2048')
    for variant,suffix in [('Rootless',''),('Nova','-nova')]:
        full=complete(z.read(member+suffix),z.read(footer+suffix))
        original=tmp/'recovery.img'
        original.write_bytes(full)
        run(*avb,'verify_image','--image',original)
        before=ramdisk(full)
        new=replace(before,binary)
        packed=encode(new)
        raw=bytearray(full[:4096])
        struct.pack_into('<I',raw,12,len(packed))
        raw.extend(packed)
        raw.extend(bytes(-len(raw)%4096))
        assert len(raw)<size-65536
        original.write_bytes(raw)
        run(*avb,'add_hash_footer','--image',original,'--partition_name','recovery','--partition_size',str(size),'--algorithm','SHA256_RSA2048','--hash_algorithm','sha256','--rollback_index','1','--key',key)
        run(*avb,'verify_image','--image',original,'--key',key)
        image=original.read_bytes()
        assert len(image)==size and ramdisk(image)==new and image[:len(raw)]==raw
        print(variant,sha(image),len(image),'unchanged modules',sum(n.endswith('.ko') for n in contents(new)))
        Path('out',f'Skyward-402-Marble111-{variant}-RO.img').write_bytes(image)
    key.unlink()
