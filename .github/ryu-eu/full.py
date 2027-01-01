"""Generate and roundtrip test-key AVB images. No access to devices."""
import copy, hashlib, json, shutil, subprocess, tempfile, zipfile
from pathlib import Path
import stage as st
from stage import avbtool
import lp
assert __debug__
sha=lp.filehash
src={p.stem:p for p in Path('input').glob('*.img')}
kit=Path('kit')
profile=json.loads((kit/'profile.json').read_text())
hashes={n:sha(p) for n,p in src.items()}
assert all(hashes[n]==h for n,h in profile['original_sha256'].items())
meta=['vbmeta_system','vbmeta']
info={n:st.avb_info(src[n]) for n in meta}
assert st.only_hash(info['vbmeta'][1],'vbmeta_system').public_key==info['vbmeta_system'][2]
for n in meta:
    assert st.signed_metadata(src[n],info[n][0])=='SHA256_RSA2048'
orig=info['vbmeta'][1]+info['vbmeta_system'][1]
fixed=['system','product','system_ext','mi_ext','odm']
work=Path('work')
work.mkdir()
for n in fixed:
    p=work/(n+'.img')
    d=st.only_hash(orig,n)
    size=src[n].stat().st_size
    assert size==lp.meta(lp.SOURCE)[0][n][1] and d.hash_algorithm=='sha256'
    tree=avbtool.calc_hash_level_offsets(size,4096,32)[1]
    limit=((size+tree+2*lp.ALIGN-1)//lp.ALIGN)*lp.ALIGN
    shutil.copyfile(src[n],p)
    st.avb('add_hashtree_footer','--image',p,'--partition_name',n,'--partition_size',limit,
           '--hash_algorithm',d.hash_algorithm,'--salt',d.salt.hex(),'--do_not_generate_fec')
    with p.open('rb') as f: assert st.digest(f,size).hex()==hashes[n]
    assert p.stat().st_size==limit
    print('preserved EROFS',n,size,limit)

def sign(n,folder,keys,replacements):
        hdr,old,_=info[n]
        algorithm='SHA256_RSA2048'
        ephemeral=keys[n]
        flags=0
        descriptors=[]
        for d in copy.deepcopy(old):
            name=getattr(d,'partition_name',None)
            if name in ['recovery','vbmeta_system']:
                d.public_key=st.avb_info(folder/(name+'.img'))[2]
                assert d.public_key and d.rollback_index_location=={'recovery':1,'vbmeta_system':2}[name]
            descriptors.append(replacements.get(name,d))
        blob = avbtool.Avb()._generate_vbmeta_blob(
            algorithm_name=algorithm, key_path=str(ephemeral), public_key_metadata_path=None,
            descriptors=descriptors, chain_partitions=None, rollback_index=hdr.rollback_index,
            flags=flags, rollback_index_location=hdr.rollback_index_location, props=None,
            props_from_file=None, kernel_cmdlines=None, setup_rootfs_from_kernel=None,
            ht_desc_to_setup=None, include_descriptors_from_image=None, signing_helper=None,
            signing_helper_with_files=None, release_string=hdr.release_string,
            append_to_release_string=None, required_libavb_version_minor=hdr.required_libavb_version_minor,
        )

        path=folder/(n+'.img')
        assert len(blob)<=131072
        path.write_bytes(blob.ljust(131072,b'\0'))
        h,_,key=st.avb_info(path)
        assert st.signed_metadata(path,h)==algorithm and key==avbtool.RSAPublicKey(str(ephemeral)).encode()
        assert (h.rollback_index,h.rollback_index_location)==(hdr.rollback_index,hdr.rollback_index_location)
        print(n,h.rollback_index,hashlib.sha256(key).hexdigest())

def build(v,keys):
    folder=work/v
    folder.mkdir()
    out=Path('out')/v
    out.mkdir(parents=True)
    for n in fixed: (folder/(n+'.img')).hardlink_to(work/(n+'.img'))
    for n in ['boot','dtbo','vendor_boot']: shutil.copyfile(kit/v/(n+'.img'),folder/(n+'.img'))
    assert st.boot_parts((folder/'boot.img').read_bytes())[1]==(kit/v/'Image').read_bytes()
    for n in ['vendor','vendor_dlkm']:
        p=folder/(n+'.img')
        subprocess.run(['xdelta3','-d','-B','536870912','-s',src[n],kit/v/(p.name+'.delta'),p],check=True)
        assert sha(p)==profile['variants'][v][n]['padded_sha256']
    with zipfile.ZipFile('base.zip') as archive:
        suffix='-nova' if v=='nova' else ''
        b,f=[archive.read('recovery/'+x+suffix) for x in ['skyward-v4','skyward-avb-footer']]
        assert [hashlib.sha256(x).hexdigest() for x in (b,f)]==json.loads(archive.read('profile.json'))['recovery82'][v]
        assert len(f)==64 and len(b)+64<=100663296
        recovery=folder/'recovery.img'
        recovery.write_bytes(b.ljust(100663296-64,b'\0')+f)
        h=st.avb_info(recovery)[0]
        assert h.rollback_index>=1 and h.algorithm_type and not h.flags
        print(st.avb('info_image','--image',recovery))
        print(st.avb('verify_image','--image',recovery))
    replacements={}
    for n in lp.NAMES+['boot','vendor_boot','dtbo']:
        path=folder/(n+'.img')
        d=st.only_hash(st.avb_info(path)[1],n)
        assert type(d)==type(st.only_hash(orig,n)) and d.flags==0 and d.hash_algorithm=='sha256'
        if n in lp.NAMES:
            assert d.tree_size and d.tree_offset+d.tree_size<=path.stat().st_size
        replacements[n]=d
    for n in meta: sign(n,folder,keys,replacements)
    args=['verify_image','--image',folder/'vbmeta.img','--follow_chain_partitions']
    for i,n in enumerate(['recovery','vbmeta_system','vbmeta']):
        pub=out/(n+'.avbpubkey')
        pub.write_bytes(st.avb_info(folder/(n+'.img'))[2])
        if i<2:args+=['--expected_chain_partition',f'{n}:{i+1}:{pub}']
    print(st.avb(*args))
    layout=lp.pack(folder,out/'super.img',work)
    for n in meta+['recovery','boot','dtbo','vendor_boot']:
        shutil.copyfile(folder/(n+'.img'),out/(n+'.img'))
    report=dict(device='marble',variant=v,source=profile['source'],inputs=hashes,layout=layout,
        verification='offline test keys only',hardware_tested=False,logical_sha256={n:sha(folder/(n+'.img')) for n in lp.NAMES})
    (out/'checks.json').write_text(json.dumps(report,indent=2))
    shutil.copyfile('.github/ryu-eu/TEST.md',out/'TEST.md')
    (out/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in sorted(out.iterdir())))
    subprocess.run(['sha256sum','-c','SHA256SUMS'],cwd=out,check=True)
with tempfile.TemporaryDirectory() as tmp:
    keys={n:Path(tmp)/(n+'.pem') for n in meta}
    for path in keys.values():subprocess.run(['openssl','genrsa','-out',path,'2048'],check=True)
    for v in ['nova','rootless']:build(v,keys)
