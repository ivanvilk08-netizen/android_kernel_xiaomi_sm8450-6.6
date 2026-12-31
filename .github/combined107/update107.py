def verified_update107(source,limits,config,header,descriptors):
    """Recognize the signed 107 output, never a generic flags=1 ROM."""
    for name,size in {**LAYOUT107,**{n:x[0] for n,x in PIN107.items()}}.items():
        if limits[name]!=size:
            raise ValueError(f'107 update: different layout for {name}')
    with source['vbmeta_system'].open('rb') as f:
        if digest(f,limits['vbmeta_system']).hex()!=PIN107['vbmeta_system'][1]:
            raise ValueError('107 update: unknown system chain')
    with source['vbmeta'].open('rb') as f:
        blob=f.read(limits['vbmeta'])
    if (header.flags!=1 or header.algorithm_type!=1 or len(blob)!=limits['vbmeta']
            or not avbtool.verify_vbmeta_signature(header,blob)):
        raise ValueError('107 update: invalid existing root signature')
    with source['boot'].open('rb') as f:
        head=f.read(4096)
        n=struct.unpack_from('<I',head,8)[0]
        if head[:8]!=b'ANDROID!' or not 0<n<=96<<20:
            raise ValueError('107 update: boot header')
        image=digest(f,n).hex()
    if image not in {config['run50836339879'][k]['image'] for k in ('nova','rootless')}:
        raise ValueError('107 update: not a known 107 kernel')
    with source['vendor_boot'].open('rb') as f:
        head,_,_,_,bc=vendor_parts(marble_vendor_read(f,limits['vendor_boot']))
    if (hashlib.sha256(head[28:2076]).hexdigest()!='fcba0f8737a53cc48c602c2ca4f4adf0c8b1f5e8f75181738b1d2b1235d8e69b'
            or hashlib.sha256(bc).hexdigest()!='fbab70e49b81a2c679a7802d8e27712323ed79a2a7116bab037cf29b5198cba6'):
        raise ValueError('107 update: unknown vendor boot configuration')
    for name in ('boot','dtbo','vendor_boot','mi_ext','odm','vendor'):
        desc=only_hash(descriptors,name)
        if (not isinstance(desc,avbtool.AvbHashDescriptor) or desc.hash_algorithm!='sha256'
                or not 0<desc.image_size<=limits[name]):
            raise ValueError('107 update: unexpected descriptor for '+name)
        if name in ('mi_ext','odm') and desc.image_size!=limits[name]:
            raise ValueError('107 update: incomplete fixed image hash')
        guard_old_image(source[name],desc)
    recovery=only_hash(descriptors,'recovery')
    if not isinstance(recovery,avbtool.AvbChainPartitionDescriptor) or avb_info(source['recovery'])[2]!=recovery.public_key:
        raise ValueError('107 update: installed recovery key differs')
    return True

def signed107(source,limits,config,header,descriptors,overwrite):
    if header.flags!=1:
        return False
    if config.get("replace_module_sets") is not True:
        raise ValueError('Missing signed migration support')
    if overwrite:
        return verified_update107(source,limits,config,header,descriptors)
    return exact107(source,limits)

