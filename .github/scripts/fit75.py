"""Fixed-size installer. Transform reviewed 68r2 sources before rebuilding launcher."""
from pathlib import Path
import base64,sys,zlib

def once(s,old,new):
    if s.count(old)!=1: raise ValueError(old)
    return s.replace(old,new)

guard='''check_fixed_sizes() {
    for name in vendor vendor_dlkm; do
        current=$(size "$(device "$name")") || fail "Cannot measure $name"
        expected=$(awk -v p="$name" '$1==p{print $2;n++} END{exit n!=1}' "$WORK/targets") ||
            fail "Missing or duplicate target for $name"
        test "$current" = "$expected" && test "$current" -gt 0 ||
            fail "$name$slot size changed. No resize allowed."
        if test "$mode" = install; then
            test "$(stat -c %s "$storage_stage/$name.img")" = "$current" ||
                fail "Staged $name length mismatch"
        fi
        ui "$name$slot: $current bytes, fixed size"
    done
}
'''
def shell(s):
    s=s[:s.index('show_space() {')]+guard+s[s.index('save_backup() {'):]
    a=s.index('want=$(awk ')
    b=s.index('if test "$mode" = install; then',a)
    s=s[:a]+s[b:]
    a=s.index('if test "$mode" = install; then\n    resize_vendor')
    b=s.index('while read -r part bytes sha;',a)
    s=s[:a]+'check_fixed_sizes\n'+s[b:]
    assert 'lp resize' not in s
    return s

def stage(s):
    a=s.index('def minimum_hash_partition_size(')
    b=s.index('def stage(',a)
    s=s[:a]+'''def fixed_capacity(part,limit,desc):
    command = "add_hashtree_footer" if part=="vendor_dlkm" else "add_hash_footer"
    extra = ["--do_not_generate_fec"] if part=="vendor_dlkm" else []
    return int(avb(command, "--calc_max_image_size", *extra, "--partition_size",limit,
                   "--partition_name",part,"--hash_algorithm",desc.hash_algorithm))


def require_fit(part,raw,limit,capacity):
    if not (0 < raw <= capacity <= limit) or limit%4096:
        raise ValueError(f"{part}: EROFS={raw} capacity={capacity} partition={limit}. Resize disabled.")
    print(f"Marble 75: {part} EROFS={raw} capacity={capacity} fixed={limit}",flush=True)


'''+s[b:]
    a=s.index('        with mounted(source["vendor_dlkm"]')
    b=s.index('        with source["vendor_boot"]',a)
    s=s[:a]+'''            require_fit("vendor",vendor_raw,vendor_original,
                        fixed_capacity("vendor",vendor_original,vendor_descriptor))
        dlkm = target("vendor_dlkm")
        limit = limits["vendor_dlkm"]
        if not 0 < limit <= config["dlkm_max"] or limit%4096:
            raise ValueError("Invalid vendor_dlkm geometry")
        cap = fixed_capacity("vendor_dlkm",limit,only_hash(old_desc,"vendor_dlkm"))
        with mounted(source["vendor_dlkm"], output) as base:
            # Keep classic LZ4 on roomy ports. Try compact formats only if needed.
            codecs = (["lz4hc,level=12"] if cap >= 32000000 else []) + ["deflate,level=9","lzma,level=6"]
            for codec in codecs:
                print("Marble 75: vendor_dlkm",codec,"capacity",cap,flush=True)
                recipes.fs_stage(components,base,recipe["filesystem"]["vendor_dlkm"],output,
                                 "mkfs.erofs","vendor_dlkm",dlkm,
                                 module_metadata=metadata["vendor_dlkm"],codec75=codec)
                raw = dlkm.stat().st_size
                if raw <= cap: break
                dlkm.unlink()
            require_fit("vendor_dlkm",raw,limit,cap)
'''+s[b:]
    a=s.index('\n    dlkm = target("vendor_dlkm")')
    b=s.index('\n    planned =',a)
    return s[:a]+s[b:]

def recipes(s):
    s=once(s,'def erofs_tar(mkfs, partition, output):','def erofs_tar(mkfs, partition, output, codec75="lz4hc,level=12"):')
    s=once(s,'"--tar=f", "-zlz4hc,level=12"','"--tar=f", "-z"+codec75')
    s=once(s,'             local_updates=None):','             local_updates=None, codec75="lz4hc,level=12"):')
    s=once(s,'with erofs_tar(mkfs, partition, output) as bundle:', 'with erofs_tar(mkfs, partition, output, codec75) as bundle:')
    a=s.index('    with mounted(output, work) as verified:',s.index('def fs_stage('))
    b=s.index('        mismatch_count = 0',a)
    c=s.index('    return {"entries_verified"',b)
    import textwrap
    s=s[:a]+'''    if partition=="vendor_dlkm" and not codec75.startswith("lz4"):
        actual = offline_inventory75(output)
    else:
        with mounted(output,work) as verified:
            actual = inventory(verified)
'''+textwrap.indent(textwrap.dedent(s[b:c]),'    ')+s[c:]
    data=base64.b64encode(zlib.compress(Path("read75").read_bytes(),9))
    return s+'\nREADER75='+repr(data)+'\n'+Path('../scripts/inventory75.py').read_text()

if __name__=='__main__':
    phase=sys.argv[1]
    if phase=='launcher':
        p=Path('rebuild.py')
        key="    Path('install-r1.sh').write_text(script)"
        p.write_text(once(p.read_text(),key,"    from fit75 import shell\n    script=shell(script)\n"+key))
    elif phase=='stage':
        p=Path('os3.py')
        key='    for name, text in changes.items():'
        p.write_text(once(p.read_text(),key,"    import fit75\n    changes[name]=fit75.stage(changes[name])\n    changes['stage/recipes.py']=fit75.recipes(changes['stage/recipes.py'])\n"+key))
    elif phase=='tests':
        p=Path('test_os3.py')
        s=p.read_text()
        a=s.index('    assert st.vendor_donor_size(')
        b=s.index('    print("Preflight flags',a)
        s=s[:a]+"""    def verify_fixed(limit):
        st.require_fit("vendor",4*MiB,limit,st.fixed_capacity("vendor",limit,desc[3]))
    verify_fixed(4*MiB+131072)
    reject(lambda:verify_fixed(4*MiB+4096),"Resize disabled")
"""+s[b:]
        s=once(s,'32088064 if partition','26562560 if partition')
        s=once(s,'stat().st_size==7*MiB','stat().st_size==10*MiB')
        p.write_text(once(s,'stat().st_size==31*MiB','stat().st_size==29564928'))
