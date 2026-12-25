"""Bind the 68-series installer checks to a specific, verified CI run."""
import hashlib, json, os, sys
from pathlib import Path

def edit(path, old, new):
    p=Path(path)
    text=p.read_text()
    if text.count(old)!=1:
        raise ValueError(f"{path}: expected exactly one {old!r}")
    p.write_text(text.replace(old,new))

def digest(path):
    with open(path,"rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

if sys.argv[1]=="inputs":
    hashes=json.loads(Path("digests.json").read_text())
    for name,old in [("rootless","5e4e460b59073cb29f37d394a8194b4defbae65e5b2a9379cf49a8357efbf622"),
                     ("nova","e86bfeac6916f19d7be4f741e30c110c3359e39968955b80ed603b8620467d31")]:
        assert hashes[name]==digest(name+".zip")
        edit("inputs.py",old,hashes[name])
    edit("verify.py","51582236980",os.environ["BUILD_ID"])
    if os.environ["BUILD_ID"]!="51582236980":
        edit("pack.py","profile['module_source_revision'] = MODULE_REV",
             """profile['module_source_revision'] = 'df092649826393f34e593295791805498079217e'
            profile['amd_driver_patch_base'] = MODULE_REV""")
        edit("pack.py","marble-build68","marble-build69")
elif sys.argv[1]=="launcher":
    edit("rebuild.py","5f910677eaa206029c92b749f0d60b6af30e0be32c874a7205b392c9aaa05647",digest("input.zip"))
    edit("rebuild.py","Marble 68r1:","Marble 69:")
    edit("updater.c","68r1 - starting","69 - starting")
    edit("updater.c","Marble68-","Marble69-")
    edit("updater.c","Marble 68r1 installer","Marble 69 installer")
    edit("smoke.py","68r1 - starting","69 - starting")
elif sys.argv[1]=="stage":
    edit("build.py","50ddb5a453ee69666dd35a6fee06d325b0745f85078fb0ddbedab2562948cf2c",digest("Marble68r1.zip"))
    p=Path("stage.patch")
    p.write_text(p.read_text().replace("Marble 68r2:", "Marble 69:"))
elif sys.argv[1]=="vendor":
    edit("os3.py","7b43394f56115a06b4871b46bf1debcccb1b07f6eb658dda5dd901be62d4b8d7",digest("Marble68r2.zip"))
    edit("os3.py","OS3: vendor can","Marble 69: vendor can")
    edit("os3.py","OS3: vendor covers","Marble 69: vendor covers")
else:
    raise SystemExit("Unknown phase")
