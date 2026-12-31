"""Install the vendor staging extension into an unpacked Marble 106 stage."""
import hashlib
from pathlib import Path
import shutil
import sys

folder=Path(sys.argv[1])
path=folder/'stage.py'
if hashlib.sha256(path.read_bytes()).hexdigest()!='f300a84012deeb90b1e548d365d9028da1dd9b9b90aa3633d9f6c2e5d50baeca':
    raise ValueError('Expected original Marble 106 stage.py')
s=path.read_text()
def change(before,after):
    global s
    if s.count(before)!=1:
        raise ValueError(before)
    s=s.replace(before,after)

change('import standby','import standby\nimport vendor_ext106 as ext106')
change('@contextmanager\ndef readonly_loop(image):','''def readonly_loop(image):
    return _loop(image)

@contextmanager
def _loop(image, *, copy_id=None):''')
change('a read-only, autoclearing','an autoclearing')
change('flags = 1 | 4','flags = (1 | 4) if copy_id is None else 4')
change('with image.open("rb") as backing:', '''writable = copy_id is not None
    mode = os.O_RDWR if writable else os.O_RDONLY
    with os.fdopen(os.open(image, mode | os.O_NOFOLLOW), "r+b" if writable else "rb") as backing:
        if writable:
            from stat import S_ISREG
            info = os.fstat(backing.fileno())
            if not S_ISREG(info.st_mode) or info.st_nlink != 1 or (info.st_dev, info.st_ino) != copy_id:
                raise ValueError("Invalid private vendor copy")''')
change('os.open(path, os.O_RDONLY | os.O_CLOEXEC)','os.open(path, mode | os.O_CLOEXEC)')
change('Checking rebuilt {image.name} on read-only {path}','Staging {image.name} on {path} (private write={writable})')
change('        subprocess.run(["mount", "-t", "erofs", "-o", "ro,nosuid,nodev,noexec", device, folder], check=True)','''        fs, _ = ext106.geometry(path)
        opts = "ro,nosuid,nodev,noexec" + (",noload" if fs == "ext4" else "")
        subprocess.run(["mount", "-t", fs, "-o", opts, device, folder], check=True)''')
change('    if errors:\n        raise ValueError("Installed ROM is incompatible:', '''    try:
        fs = ext106.preflight(source, limits)
        print(f"Marble 106: vendor={fs}, vendor_dlkm=erofs", file=sys.stderr, flush=True)
    except (ValueError, OSError) as exc:
        errors.append(f"Vendor preflight: {exc}")
    if errors:
        raise ValueError("Installed ROM is incompatible:''')
a=s.index('                recipes.fs_stage(components, base, actions,')
b=s.index('\n        if mode in',a)
change(s[a:b],'''                if ext106.geometry(source["vendor"])[0] == "ext4":
                    capacity = fixed_capacity("vendor", limits["vendor"], only_hash(old_desc, "vendor"))
                    ext106.stage_copy(source["vendor"], base, target("vendor"), capacity,
                                      components, actions, local, _loop, mounted, private)
                else:
    '''+s[a:b])
s=s.replace('EROFS={raw}', 'image={raw}')
compile(s,str(path),'exec')
shutil.copyfile(Path(__file__).with_name('vendor_ext106.py'),folder/'vendor_ext106.py')
path.write_text(s)
