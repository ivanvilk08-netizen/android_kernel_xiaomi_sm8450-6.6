"""Exercise the same avbtool and hash descriptors bundled in Recovery."""
from pathlib import Path
import tempfile,sys,subprocess,hashlib
sys.path.insert(0,str(Path(sys.argv[1]).resolve()/'stage'))
import stage as st
with tempfile.TemporaryDirectory() as d:
    p=Path(d)
    f=p/'mi_ext.img'
    f.write_bytes(b'a'*65536)
    descriptor=st.fixed107(f,'mi_ext',65536)
    key=p/'test.pem'
    subprocess.run(['openssl','genpkey','-algorithm','RSA','-pkeyopt','rsa_keygen_bits:2048','-out',key],capture_output=True,check=True)
    public=st.avbtool.RSAPublicKey(str(key)).encode()
    chain=st.avbtool.AvbChainPartitionDescriptor()
    chain.partition_name='recovery'
    chain.public_key=public
    chain.rollback_index_location=1
    pub=p/'pub'
    pub.write_bytes(public)
    blob=st.avbtool.Avb()._generate_vbmeta_blob(
        algorithm_name='SHA256_RSA2048',key_path=str(key),public_key_metadata_path=None,
        descriptors=[descriptor,chain],chain_partitions=None,rollback_index=12,flags=1,
        rollback_index_location=0,props=None,props_from_file=None,kernel_cmdlines=None,
        setup_rootfs_from_kernel=None,ht_desc_to_setup=None,include_descriptors_from_image=None,signing_helper=None,
        signing_helper_with_files=None,release_string='avbtool 1.3.0',append_to_release_string=None,
        required_libavb_version_minor=0)
    root=p/'vbmeta.img'
    root.write_bytes(blob.ljust(131072,b'\0'))
    header,_,k=st.avb_info(root)
    assert header.flags==1 and header.rollback_index==12 and k==public
    args=('verify_image','--image',root,'--expected_chain_partition',f'recovery:1:{pub}')
    v=st.avb(*args)
    assert 'mi_ext:' in v and 'recovery:' in v,v
    f.write_bytes(b'b'*65536)
    try: st.avb(*args)
    except subprocess.CalledProcessError: pass
    else: raise AssertionError('Changed partition accepted')
    for n in st.LAYOUT107:
        try: st.exact107({},dict(st.LAYOUT107,**{n:0}))
        except ValueError: pass
        else: raise AssertionError(n)
    print('107: flag 1, chain, fixed digest, corruption rejection and layout guards verified')
