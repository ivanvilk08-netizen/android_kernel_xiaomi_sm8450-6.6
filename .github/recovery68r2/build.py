"""Repack only stage.py. The release launcher, shell and all payloads stay identical."""
import hashlib, os, shutil, subprocess, zipfile
from pathlib import Path

base = Path("Marble68r1.zip")
out = Path("Marble68r2.zip")
member = "stage/stage.py"
def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()
if sha(base) != "50ddb5a453ee69666dd35a6fee06d325b0745f85078fb0ddbedab2562948cf2c":
    raise ValueError("Unexpected 68r1 input digest")
with zipfile.ZipFile(base) as src:
    src.extract(member)
    subprocess.run(["patch", "--batch", "--fuzz=0", "-p0", "-i", "stage.patch"], check=True)
    path = Path(member)
    data = path.read_bytes()
    compile(data, member, "exec")
    path.chmod(src.getinfo(member).external_attr >> 16 & 0o777)
    os.utime(path, (1798113600, 1798113600))
    shutil.copyfile(base, out)
    subprocess.run(["zip", "-q", "-X", "-0", out, member], env=dict(os.environ, TZ="UTC"), check=True)
    with zipfile.ZipFile(out) as dst:
        assert dst.namelist() == src.namelist() and dst.testzip() is None
        assert len(dst.namelist()) == len(set(dst.namelist()))
        assert dst.getinfo("META-INF/com/google/android/update-binary").header_offset == 0
        for info in src.infolist():
            name = info.filename
            assert dst.read(name) == (data if name == member else src.read(info)), name
            if name != member:
                updated = dst.getinfo(name)
                assert (info.compress_type, info.external_attr) == (updated.compress_type, updated.external_attr)
        print(len(dst.namelist())-1, "unchanged entries")
        for entry in dst.namelist():
            if entry.startswith("stage/"):
                dst.extract(entry, "trial")
print(out, out.stat().st_size, sha(out))
