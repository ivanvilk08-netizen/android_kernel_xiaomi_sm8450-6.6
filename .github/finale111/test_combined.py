from pathlib import Path
import tempfile,subprocess,hashlib,zipfile,os,sys,stat
pkg=Path('Marble111-6.6.167-Finale.zip').resolve()
native='--native' in sys.argv
def sha(data):return hashlib.sha256(data).hexdigest()
with tempfile.TemporaryDirectory() as td:
 d=Path(td)
 with zipfile.ZipFile(pkg) as z:
    s=z.read('install.sh').decode()
    for n in ('tools/zipstore','tools/busybox','tools/marble-tool','tools/lptools','install.sh'):
        dest=d/Path(n).name
        dest.write_bytes(z.read(n))
        dest.chmod(0o755)
    assert (sha(s.encode())+'  install.sh').encode() in z.read('META-INF/com/google/android/update-binary')
 if not native:
    (d/'zipstore').write_text("""#!/usr/bin/env python3
import zipfile,sys
with zipfile.ZipFile(sys.argv[1],'x') as out:
 for name,path in zip(sys.argv[2::2],sys.argv[3::2]): out.write(name,path)
""")
 else:
    subprocess.run([d/'busybox','sh','-n',d/'install.sh'],check=True)
    (d/'bin').mkdir()
    subprocess.run([d/'busybox','--install','-s',d/'bin'],check=True)
 def between(a,b):
    i=s.index(a);return s[i:s.index(b,i)]
 parts='vendor_dlkm vendor dtbo vendor_boot boot recovery vbmeta'.split()
 old={p:(p+'1').encode().ljust(4096,b'x') for p in parts}
 new={p:(p+'2').encode().ljust(4096,b'y') for p in parts}
 (d/'MarbleKernelBackups').mkdir()
 for p in parts:
    (d/(p+'_a')).write_bytes(old[p])
    (d/(p+'.img')).write_bytes(new[p])
 (d/'targets').write_text(''.join(f'{p} 4096 {sha(new[p])}\n' for p in parts))
 header="""set -o pipefail
physical=$PWD
WORK=$PWD
storage=$PWD
storage_stage=$PWD
slot=_a
serial=TEST
parts="vendor_dlkm vendor dtbo vendor_boot boot recovery vbmeta"
bootstub=META-INF/com/google/android/update-binary
scriptstub=META-INF/com/google/android/updater-script
ui(){ echo "$1"; }
fail(){ echo "FAIL $1"; exit 33; }
size(){ stat -c %s "$1"; }
device(){ echo "$PWD/$1$slot"; }
choose(){ echo "$OPT"; }
blockdev(){ if [ "$2" = "$PWD/$RO" ]; then echo 1; else echo 0; fi; }
getprop(){ case "$1" in ro.boot.slot_suffix) echo "${SLOT:-_a}";; ro.boot.slot) echo "${ALT:-a}";; esac; }
snapshot_idle(){
 calls=$((calls+1))
 if test "$calls" = 2; then
    case "$LATE" in
        mapping) echo altered > checked-recovery ;;
        ro) RO=boot_a ;;
        ota) return 1 ;;
    esac
 fi
 test "$OTA" != busy
}
logical(){ return 1; }
in_use(){ return 1; }
sync(){ :; }
"""+between('sum() {','size() {')+between('check_fixed_sizes() {','test "$(id -u)"')+between('original_vb=','# Recovery can')
 # Replace the handset hash only for the file-backed fixture.
 header=header.replace('96c64b6dad88ad9b2dd13c9efcf712b2262ba756730927671fcbd569d6713fec',sha(old['vendor_boot']))
 restore=between('ui "Target: current Marble slot $slot"\n\nif test "$restore107" = yes; then','    mode=install')
 flash=between('    save_backup\n','snapshot_idle || fail "OTA snapshot state changed"')
 tail=s[s.index('written_count=0'):]
 def run(archive,body,rc=0,**opts):
    env=dict(os.environ,ZIPFILE=str(archive),OPT='up',**{k:v for k,v in opts.items() if k!='OPT'})
    env.update(opts)
    if native:env['PATH']=str(d/'bin')+':'+env['PATH']
    r=subprocess.run([d/'busybox','sh'] if native else ['bash'],cwd=d,env=env,input=header+body,text=True,capture_output=True)
    assert r.returncode==rc,(r.stdout,r.stderr)
    return r.stdout
 def verify(expected):
    assert all((d/(p+'_a')).read_bytes()==v for p,v in expected.items())
 run(pkg,'mode=install\n'+flash+'fail unexpected-write\n',OPT='down')
 verify(old)
 guard=between('if test "$mode" = install; then\n    test -f "$saved"', 'written_count=0')
 run(pkg,'mode=install\nsaved=targets\nbackup_sum=$(sum "$saved")\n'+guard)
 run(pkg,'mode=install\nsaved=targets\nbackup_sum=bad\n'+guard,33)
 run(pkg,'mode=install\nsaved=missing.zip\n'+guard,33)
 backup=next((d/'MarbleKernelBackups').glob('*.zip'))
 with zipfile.ZipFile(backup) as z:
    assert z.testzip() is None
    for p in parts: assert z.read('images/'+p+'.img')==old[p]
    assert z.read('install.sh')==s.encode()
    (d/'original.txt').write_bytes(z.read('restore.txt'))
 body='mode=install\ncp original.txt restore.txt\n'+tail
 run(pkg,body,33,RO='vbmeta_a')
 run(pkg,body,33,OTA='busy')
 for options in [dict(SLOT='_b'),dict(ALT='b'),dict(LATE='ota'),dict(LATE='ro'),dict(LATE='mapping')]:
    run(pkg,body,33,**options)
    verify(old)
 original=(d/'targets').read_text()
 for same in ('boot','vendor','vendor_dlkm'):
    (d/(same+'.img')).write_bytes(old[same])
    (d/'targets').write_text(original.replace(sha(new[same]),sha(old[same])))
    result=run(pkg,body)
    assert f'Already matches SHA-256, keeping {same}_a' in result and f'Writing and verifying {same}_a' not in result
    verify({**new,same:old[same]})
    for p in parts:(d/(p+'_a')).write_bytes(old[p])
    (d/'targets').write_text(original)
    (d/(same+'.img')).write_bytes(new[same])
 print('Exact boot, vendor and vendor_dlkm matches skipped')
 (d/'boot.img').write_bytes(b'changed')
 run(pkg,body,33)
 (d/'boot.img').write_bytes(new['boot'])
 verify(old)
 result=run(pkg,body)
 assert 'Complete.' in result and 'written: 7' in result
 verify(new)
 rollback=restore+'    fail missing-restore\nfi\n'+tail
 (d/'targets').unlink()
 run(backup,rollback,33,OPT='down')
 verify(new)
 (d/'targets').unlink()
 run(backup,rollback.replace('mode=restore','serial=WRONG; mode=restore'),33)
 verify(new)
 assert 'Complete.' in run(backup,rollback)
 verify(old)
 # Exercise preserve path with a read-only vbmeta, then roll back.
 (d/'vbmeta.img').write_bytes(old['vbmeta'])
 (d/'preserve-vbmeta').touch()
 (d/'targets').write_text(''.join(f'{p} 4096 {sha((old if p=="vbmeta" else new)[p])}\n' for p in parts))
 result=run(pkg,body,RO='vbmeta_a')
 assert 'Leaving verified vbmeta unchanged' in result and 'Writing and verifying vbmeta' not in result
 verify(dict(new,vbmeta=old['vbmeta']))
 (d/'targets').unlink()
 assert 'Complete.' in run(backup,rollback)
 verify(old)
 route=between('    route107() {','    source_root=')
 for slot,flags,want in [('_a','01','signed'),('_a','02','preserve'),('_b','03','preserve'),('_b','01','no'),('_a','00','verified'),('_b','00','verified'),('_a','04','no')]:
    cmd=route+f'\nslot={slot}; boot_slot={slot}; kernel_state=unlocked; kernel_verified=orange; route107 000000{flags} || route=no; echo "$route"\n'
    assert run(pkg,cmd).strip()==want
 for bad in ['kernel_state=locked','kernel_verified=green','boot_slot=_b','signed_header_required=yes','vbmeta_state=locked','prop_verified=green']:
    cmd=route+f'\nslot=_a; boot_slot=_a; kernel_state=unlocked; kernel_verified=orange; {bad}; route107 00000000 || route=no; echo "$route"\n'
    assert run(pkg,cmd).strip()=='no'
 print('Preserve mode, read-only vbmeta and 13 route cases passed')
 print('111 fixture: verified 7 backup entries, cancel, busy OTA, late read-only device, tampered stage, install, wrong owner and rollback. ARM tools:',native)
