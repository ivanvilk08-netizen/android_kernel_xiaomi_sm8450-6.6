"""Repackage the #68 installer without changing the boot payload or the restore format."""
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED
import hashlib, json, os, subprocess, sys
from copy import copy

def sha(data):
    return hashlib.sha256(data).hexdigest()

base=Path('input.zip')
target=Path('Marble68r1.zip')
launcher='META-INF/com/google/android/update-binary'
if hashlib.file_digest(base.open('rb'),'sha256').hexdigest()!='5f910677eaa206029c92b749f0d60b6af30e0be32c874a7205b392c9aaa05647':
    raise ValueError('Wrong #68 input')
with ZipFile(base) as src:
    original=src.read('install.sh').decode()
    script=original
    def change(old,new):
        global script
        if script.count(old)!=1:
            raise ValueError(old)
        script=script.replace(old,new,1)
    change(r"""ui() { printf 'ui_print %s\nui_print\n' "$1" >"/proc/self/fd/$OUTFD"; }""",r"""ui() {
    printf '%s\n' "$1" >&2
    printf 'ui_print %s\nui_print\n' "$1" >&3
}
ui "Marble 68r1: preparing installer tools" """.rstrip())
    change('export PATH\nsum() {','''export PATH
test -x "$WORK/bin/sh" || fail "Portable shell is unavailable"
command -v getprop >/dev/null 2>&1 || fail "Recovery getprop is unavailable"
sum() {''')
    change('slot=$(getprop ro.boot.slot_suffix)','''ui "Checking active slot and device"
slot=$(getprop ro.boot.slot_suffix)
if test -z "$slot"; then
    case "$(getprop ro.boot.slot)" in a) slot=_a;; b) slot=_b;; esac
fi''')
    change('flash_locked=$(getprop ro.boot.flash.locked)','''ui "Marble $slot confirmed. Checking boot state"
flash_locked=$(getprop ro.boot.flash.locked)''')
    change('super_size=$(size "$physical/super")','''ui "Checking super and dynamic partitions"
super_size=$(size "$physical/super")''')
    change('lp free >/dev/null 2>&1 || fail "Cannot read dynamic partition metadata"', '''lp free >/dev/null || fail "Cannot read dynamic partition metadata (lptools)"''')
    change('metadata_path && snapshot_idle || fail "Cannot verify idle OTA snapshots"', '''ui "Checking metadata and OTA snapshots"
metadata_path && snapshot_idle || fail "Cannot verify idle OTA snapshots"
ui "Checking partition mappings and active mounts"''')
    change('    option=$(choose "选择 6.6.165','    ui "Select Rootless or Nova with volume keys"\n    option=$(choose "选择 6.6.165')
    # No changes to the commands for backup, restore, stage, confirmation or writes.
    for marker in ('    option=$(choose "选择 6.6.165',):
        assert script[script.index(marker):]==original[original.index(marker):]
    Path('install-r1.sh').write_text(script)
    checks=[]
    for name in ['tools/busybox','install.sh','tools/zipstore','tools/marble-tool','tools/lptools']:
        data=script.encode() if name=='install.sh' else src.read(name)
        checks.append(sha(data)+'  '+Path(name).name+'\n')
        if name=='tools/busybox':
            Path('busybox').write_bytes(data)
    Path('checksums.h').write_text(json.dumps(''.join(checks))+'\n')
    subprocess.run(['bash','-n','install-r1.sh'],check=True)
    subprocess.run(['sh','-n','install-r1.sh'],check=True)
    if sys.argv[1:]==['--prepare']:
        sys.exit(0)
    elf=Path('updater').read_bytes()
    if elf[:6]!=b'\x7fELF\x02\x01' or elf[18:20]!=b'\xb7\x00' or src.read('tools/busybox') not in elf:
        raise ValueError('Expected native AArch64 updater with the release BusyBox')
    updates={launcher:elf,'install.sh':script.encode()}
    with ZipFile(target,'w') as dst:
        for i in src.infolist():
            info=copy(i)
            if info.filename==launcher:
                info.compress_type=ZIP_STORED
            name=i.filename
            dst.writestr(info,updates[name] if name in updates else src.read(i),compresslevel=6)
    with ZipFile(target) as dst:
        assert dst.namelist()==src.namelist() and dst.testzip() is None
        for n in dst.namelist():
            assert dst.read(n)==(updates[n] if n in updates else src.read(n)),n
        assert dst.getinfo(launcher).header_offset==0
        assert dst.getinfo(launcher).external_attr>>16==0o100755
        for v in ('rootless','nova'):
            assert dst.getinfo(f'payload/{v}/components.zip').compress_type==ZIP_STORED
        print('Unchanged payloads:',len(dst.namelist())-len(updates))
print('Final SHA256',hashlib.file_digest(target.open('rb'),'sha256').hexdigest(),target.stat().st_size)
