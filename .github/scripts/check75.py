import subprocess,tempfile,zipfile,sys,zlib
from pathlib import Path
with zipfile.ZipFile(sys.argv[1]) as z:
    sh=z.read("install.sh").decode()
    s=z.read("stage/stage.py").decode()
    assert "lp resize" not in sh and "resize_vendor" not in sh and "resize_dlkm" not in sh
    assert "vendor_donor_size" not in s and 'limits["vendor_dlkm"] =' not in s
    if len(sys.argv)==2:
        for v in ("nova","rootless"):
            b=z.read("kernels/"+v)
            cfg=zlib.decompress(b[b.index(b"IKCFG_ST\x1f\x8b")+8:],31).decode().splitlines()
            for codec in ("DEFLATE","LZMA"):
                assert "CONFIG_EROFS_FS_ZIP_"+codec+"=y" in cfg
exec(s[s.index("def require_fit"):s.index("def stage(")])
for name,limit in (("vendor",1602580480),("vendor_dlkm",29564928),("vendor_dlkm",34070528)):
    cap=limit-409600
    require_fit(name,cap,limit,cap)
    for n in (0,cap+1,limit):
        try:require_fit(name,n,limit,cap)
        except ValueError:pass
        else:raise AssertionError(n)
with tempfile.TemporaryDirectory() as d:
    p=Path(d)
    code='''set -eu
WORK=$PWD
storage_stage=$PWD
size(){ stat -c %s "$1"; }
device(){ echo "$1.img"; }
ui(){ echo "$*"; }
fail(){ echo "$*" >&2; exit 1; }
'''+sh[sh.index('check_fixed_sizes()'):sh.index('save_backup()')]+'\ncheck_fixed_sizes\n'
    for slot in ('_a','_b'):
        for mode in ('install','restore'):
            for n in (29564928,34070528):
                for v,m in ((1602580480,n),(1599434752,n),(1602580480,n+4096)):
                    (p/'targets').write_text(f'vendor 1602580480 HASH\nvendor_dlkm {n} HASH\n')
                    for name,length in (('vendor',v),('vendor_dlkm',m)):
                        with (p/(name+'.img')).open('wb') as f:f.truncate(length)
                    r=subprocess.run(['sh','-c',f'slot={slot}\nmode={mode}\n'+code],cwd=d,capture_output=True)
                    assert (r.returncode==0)==(v==1602580480 and m==n),r
print("Fixed sizes, overflow rejection, both slots, restore and install passed")
