def offline_inventory75(image):
    import base64, hashlib, os, stat, subprocess, tempfile, zlib
    from pathlib import Path
    def take(n):
        if not 0 <= n <= (128<<20):
            raise ValueError("Invalid EROFS field size")
        data = stream.read(n)
        if len(data) != n:
            raise ValueError("Truncated EROFS inventory")
        return data
    result = {}
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as tmp:
        exe = Path(tmp)/"read75"
        exe.write_bytes(zlib.decompress(base64.b64decode(READER75)))
        exe.chmod(0o700)
        with subprocess.Popen([exe,image],stdout=subprocess.PIPE) as process:
            stream = process.stdout
            for line in iter(stream.readline,b''):
                plen,mode,uid,gid,nlink,mtime,ns,size = map(int,line.split())
                name = os.fsdecode(take(plen))
                if name in result:
                    raise ValueError("Duplicate EROFS path")
                attrs = {}
                while True:
                    k,v = map(int,stream.readline().split())
                    if not k and not v: break
                    key = os.fsdecode(take(k))
                    if key in attrs:
                        raise ValueError("Duplicate EROFS xattr")
                    attrs[key] = take(v).hex()
                item = dict(mode=mode,uid=uid,gid=gid,nlink=nlink,rdev=0,
                            mtime_ns=mtime*10**9+ns,xattrs=attrs)
                if stat.S_ISREG(mode):
                    item["sha256"] = hashlib.sha256(take(size)).hexdigest()
                elif stat.S_ISLNK(mode):
                    item["link"] = os.fsdecode(take(size))
                elif not stat.S_ISDIR(mode) or size:
                    raise ValueError("Unsupported DLKM inode")
                result[name] = item
            if process.wait() or "." not in result:
                raise ValueError("Failed to read rebuilt compressed DLKM")
    print("Marble 75: userspace EROFS readback",len(result),"paths",flush=True)
    return result
