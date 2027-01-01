"""Reproduce the vendor filesystem in an offline staging directory."""
import sys,json,zipfile,tempfile,shutil,subprocess
from pathlib import Path
import recipes as r
if not __debug__ or len(sys.argv)!=4 or sys.argv[1] not in ('nova','rootless'):
    raise SystemExit('python3 vendor_rebuild.py nova|rootless input/vendor.img NEW_DIRECTORY')
here=Path(__file__).resolve().parent
profile=json.loads((here/'profile.json').read_text())
source=Path(sys.argv[2])
output=Path(sys.argv[3]).resolve()
if not source.is_file() or source.is_symlink() or r.file_hash(source)!=profile['original_sha256']['vendor']:
    raise SystemExit('Expected raw EU261230 vendor file, not a partition')
source=source.resolve()
output.mkdir(exist_ok=False)
mkfs=shutil.which('mkfs.erofs')
if not mkfs:raise SystemExit('Need mkfs.erofs supporting --tar=f')
with zipfile.ZipFile(here/sys.argv[1]/'vendor.changes.zip') as pkg, r.mounted(source,output) as base:
    target=output/'vendor.img'
    result=r.fs_stage(pkg,base,json.loads(pkg.read('changes.json')),output,mkfs,'vendor',target)
    assert result['entries_verified']==profile['variants'][sys.argv[1]]['vendor']['entries_verified']
    assert target.stat().st_size<=profile['variants'][sys.argv[1]]['vendor']['capacity']
    print(result)
    print("Offline EROFS only. No vbmeta or bootloader signing, not flashable.")
