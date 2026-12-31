"""107 offline migration. The Recovery rehearsal has no partition writer."""
PIN107 = {
    'vbmeta':(131072,'4436f22d10ea62e9d9a5256747b20fb57cca2e4076582eb4f6188f9207c67842'),
    'vbmeta_system':(131072,'19257a52de8eafe1af783e2ca9e3a98e1a643533e567521bb5721939f9d0dcd5'),
    'vendor_boot':(100663296,'96c64b6dad88ad9b2dd13c9efcf712b2262ba756730927671fcbd569d6713fec'),
    'boot':(201326592,'bffc260dd73513cb9f102a10b959ab2fec5aec678c6377338a68d074d85a1297'),
    'dtbo':(25165824,'e3ce16720e58988d77ce3809b134f0055bf0d3d4a546fb25dd0e3f20db74f7ed'),
}
LAYOUT107 = dict(vendor=2681311232,vendor_dlkm=34054144,product=3983822848,
                 mi_ext=2441216,system=1208778752,system_ext=1706627072,odm=27471872)

def exact107(source, limits):
    for name,size in LAYOUT107.items():
        if limits[name]!=size:
            raise ValueError(f'107: different partition layout: {name}')
    for name,(size,expected) in PIN107.items():
        with source[name].open('rb') as stream:
            if limits[name]!=size or digest(stream,size).hex()!=expected:
                raise ValueError(f'107: different original image: {name}')
    return True

def fixed107(path,name,size):
    # Hash the complete unchanged logical partition. Never append a footer to it.
    d=avbtool.AvbHashDescriptor()
    d.partition_name=name
    d.image_size=size
    d.hash_algorithm='sha256'
    d.salt=os.urandom(32)
    d.flags=0
    h=hashlib.sha256(d.salt)
    with path.open('rb') as f:
        left=size
        while left:
            buf=f.read(min(left,1048576))
            if not buf:
                raise ValueError('Short read: '+name)
            left-=len(buf)
            h.update(buf)
    d.digest=h.digest()
    guard_old_image(path,d)
    return d

