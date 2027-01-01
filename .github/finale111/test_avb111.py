from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess,sys
sys.path.insert(0,str(Path("trial/stage").resolve()))
import stage as st
assert __debug__
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    def img(name): return root/(name+'.img')
    key=root/'sample.pem'
    pub=root/'sample.avbpubkey'
    subprocess.run(['openssl','genpkey','-algorithm','RSA','-pkeyopt','rsa_keygen_bits:2048','-out',key],check=True,capture_output=True)
    st.avb('extract_public_key','--key',key,'--output',pub)
    signing=['--algorithm','SHA256_RSA2048','--key',key,'--rollback_index',12]
    limit=1<<20
    for name in (*st.PARTS[:5],*st.FIXED[1:],'recovery'):
        p=img(name)
        p.write_bytes(b'R'*32768)
        if name=='recovery':
            st.avb('add_hash_footer','--image',p,'--partition_name',name,'--partition_size',limit,*signing)
            continue
        tree=name not in ['dtbo','boot','vendor_boot']
        d=st.avbtool.AvbHashtreeDescriptor() if tree else st.avbtool.AvbHashDescriptor()
        d.hash_algorithm='sha256'
        d.salt=b'x'*32
        d.data_block_size=d.hash_block_size=4096
        if name in ['vendor','vendor_dlkm']:
            assert 32768 < st.fixed_capacity(name,limit,d,True) < limit
        st.sign_image(p,name,d,limit) if name in st.PARTS else st.avb('add_hashtree_footer','--image',p,'--partition_name',name,'--partition_size',limit,'--do_not_generate_fec')
    def include(names):
        return [a for n in names for a in ['--include_descriptors_from_image',img(n)]]
    chains=[f'recovery:1:{pub}',f'vbmeta_system:2:{pub}']
    for name,names in [('vbmeta_system',st.FIXED[1:]),('vbmeta',st.PARTS[:5])]:
        args=[a for c in chains for a in ['--chain_partition',c]] if name=='vbmeta' else []
        st.avb('make_vbmeta_image','--output',img(name),*signing,*include(names),*args)
        h=st.avb_info(img(name))[0]
        assert st.signed_metadata(img(name),h)=='SHA256_RSA2048' and h.rollback_index==12
    from unittest.mock import patch
    sources={n:img(n) for n in (*st.PARTS,*st.FIXED)}
    sizes={n:p.stat().st_size for n,p in sources.items()}
    config=dict(replace_module_sets=True,adaptive_source_trees=True)
    with patch.object(st.ext106,"preflight",return_value="fixture"):
        h,desc,chains_out=st.check_installed_rom(sources,sizes,config)
        assert h.flags==0 and set(chains_out)=={"vbmeta_system","recovery"}
    def verify():
        out=st.avb('verify_image','--image',img('vbmeta'),'--follow_chain_partitions',*[a for c in chains for a in ['--expected_chain_partition',c]])
        for n in (*st.PARTS,*st.FIXED):assert n+':' in out,n
    verify()
    for name in ['vbmeta','vbmeta_system','product','vendor','vendor_dlkm','recovery']:
        p=img(name)
        saved=p.read_bytes()
        data=bytearray(saved)
        data[280 if name.startswith('vbmeta') else 12]^=1
        p.write_bytes(data)
        try:
            if name.startswith('vbmeta'):st.signed_metadata(p,st.avb_info(p)[0])
            else:verify()
        except (ValueError,subprocess.CalledProcessError):pass
        else:raise AssertionError(name)
        p.write_bytes(saved)
    verify()
    print('AVB 0x0 signed fixture, both chains, hash and tree checks, six corruptions rejected')
