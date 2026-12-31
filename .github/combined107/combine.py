from pathlib import Path
import hashlib,zipfile,subprocess
root=Path(__file__).resolve().parent
base=Path('Marble107-6.6.167-Templar-Migration-Test.zip')
def sha(data):return hashlib.sha256(data).hexdigest()
assert __debug__ and sha(base.read_bytes())=='840b784e0dca6c76e6c90d73bafdf9051d0505067636b7b4420909fa6270024a'
with zipfile.ZipFile(base) as z:
    s=z.read('install.sh').decode()
    old=z.read('stage/stage.py')
p=old.decode()
def splice(s,a,b,r):
    assert s.count(a)==1,a
    i=s.index(a)
    return s[:i]+r+s[s.index(b,i):]
p=splice(p,'    if upgrade and not avb_verification_disabled(flags):','    if not 0 < limits["vendor_boot"]', '''    if flags not in (1,2,3):
        raise ValueError(f'Unsupported AVB flags {flags:#x}')
''')
p=p.replace('def check_installed_rom(', (root/'update107.py').read_text()+'\ndef check_installed_rom(')
a='migration = hdr.flags==1 and replace_module_sets and not overwrite and exact107(source,limits)'
assert p.count(a)==2
p=p.replace(a,'migration = signed107(source,limits,config,hdr,old_desc,overwrite)',1).replace(a,'migration = hdr.flags==1')
p=p.replace('print("107: pinned 5.10 port. Staging signed AVB with flag 1. No partition writes.",file=sys.stderr)','print("107: signed update" if overwrite else "107: signed migration",file=sys.stderr)')
p=p.replace('            exact107(source,limits)\n','''            with source["vbmeta"].open("rb") as installed:
                if digest(installed,limits["vbmeta"]) != initial_vbmeta:
                    raise ValueError('Signed root changed while staging')
            signed107(source,limits,config,hdr,avb_info(source["vbmeta"])[1],overwrite)
''')
p=p.replace('Marble 106:', 'Marble 107:').replace('107 offline migration. The Recovery rehearsal has no partition writer.','107 signed migration and verified update.')
compile(p,'stage.py','exec')
Path('combined_stage.py').write_text(p)
s=s.replace(sha(old),sha(p.encode())).replace('Marble 107 TEST','Marble 107 Combined TEST')
s=splice(s,'test "$slot" = _a ||','original_vb=', '''if test -r /proc/bootconfig; then
    boot_slot=$(boot_field androidboot.slot_suffix) || fail "Invalid bootconfig slot"
    test -z "$boot_slot" || test "$boot_slot" = "$slot" || fail "Slot mismatch"
fi
case "$flash_locked" in 0|'') ;; *) fail "Flash lock signal";; esac
''')
s=splice(s,'    test "$(awk \'$1=="vendor_boot"','    new_vb=$(awk', '''    saved_vb=$(awk '$1=="vendor_boot" {print $4;n++} END{exit n!=1}' "$WORK/restore.txt") || fail "Invalid backup record"
''')
s=splice(s,'    test "$vendor_digest" = "$new_vb"','# Recovery can', '''fi
vendor_digest=$(sum "$physical/vendor_boot$slot") || fail "Cannot read vendor_boot"
if test "$restore107" = yes; then
    test "$vendor_digest" = "$saved_vb" || test "$vendor_digest" = "$new_vb" || fail "Unknown restore vendor_boot"
fi
''')
s=s.replace('    static_pair=no','''    if test "$vendor_digest" != "$original_vb"; then
        static_header=$(dd if="$physical/vendor_boot$slot" bs=1 skip=28 count=2048 2>/dev/null | sha256sum) || fail "Cannot verify vendor header"
        test "${static_header%% *}" = fcba0f8737a53cc48c602c2ca4f4adf0c8b1f5e8f75181738b1d2b1235d8e69b || fail "Conflicting lock signals on unknown header"
        # Only the signed update path may use this exception for installation.
        signed_header_required=yes
    fi
    static_pair=no''')
s=splice(s,'    test "$(sum "$(device vbmeta)")" = 4436','    for name in $parts $fixed;', '''    route107() {
        case "$1" in
          00000001)
            test "$slot" = _a && test "$boot_slot:$kernel_state:$kernel_verified" = "$slot:unlocked:orange" || return 1
            route=signed ;;
          00000002|00000003)
            test "$signed_header_required" != yes || return 1
            route=preserve ;;
          *) return 1;;
        esac
    }
    source_root=$(sum "$(device vbmeta)") || fail "Cannot read vbmeta"
    flags=$(dd if="$(device vbmeta)" bs=1 skip=120 count=4 2>/dev/null | od -An -tx1 | tr -d '[:space:]') || fail "Cannot read AVB flags"
    route107 "$flags" || fail "Unsupported AVB or slot combination: $flags $slot"
    if test "$route" = signed; then
        ui "107: подпись vbmeta с флагом 0x1 / New signing key / 重新签名"
    else
        ui "107: сохраняем vbmeta $slot / Keep original vbmeta / 保留原验证配置"
    fi
''')
s=s.replace('        full) ;;','''        full|overwrite-vendor) ;;''')
s=splice(s,'    test ! -e "$WORK/preserve-vbmeta"','    save_backup\n','''    test "$(sum "$(device vbmeta)")" = "$source_root" || fail "AVB changed during staging"
    case "$route" in
        signed)
            test ! -e "$WORK/preserve-vbmeta" || fail "Expected freshly signed migration"
            confirm107="Прошить 107 с новым ключом AVB?" ;;
        preserve)
            test -f "$WORK/preserve-vbmeta" && test "$(sum "$storage_stage/vbmeta.img")" = "$source_root" ||
                fail "Original vbmeta is not preserved"
            confirm107="Прошить 107 с сохранением vbmeta?" ;;
        *) fail "Invalid route";;
    esac
''')
s=s.replace('    ui "A new AVB root','    test "$route" != signed || ui "A new AVB root').replace('option=$(choose "Прошить 107 с новым ключом AVB? /','option=$(choose "$confirm107 /')
s=s.replace('    if test "$mode" = install; then\n        before=', '''    if test "$mode" = install; then
        before=''')
s=s.replace('    test "$(size "$output")" = "$bytes" && test "$(blockdev --getro "$output")" = 0 || fail "Wrong size or read-only: $part"', '''    test "$(size "$output")" = "$bytes" || fail "Wrong size: $part"
    if test "$part" != vbmeta || test -z "$preserved_vbmeta"; then
        test "$(blockdev --getro "$output")" = 0 || fail "Read-only: $part"
    fi''')
s=s.replace('original_vb=96','signed_header_required=no\noriginal_vb=96')
s=s.replace('preserved_vbmeta=\nif test "$mode"',"""preserved_vbmeta=
if test "$mode" = restore; then
    old_root=$(awk '$1=="vbmeta" {print $3;n++} END{exit n!=1}' "$WORK/targets") || fail "No original vbmeta"
    new_root=$(awk '$1=="vbmeta" {print $3;n++} END{exit n!=1}' "$WORK/transition107.txt") || fail "No installed vbmeta"
    if test "$old_root" = "$new_root" && test "$(sum "$(device vbmeta)")" = "$old_root"; then
        preserved_vbmeta=$old_root
    fi
fi
if test "$mode" """.rstrip())
s=s.replace('    # Require the entire active partition to match before attributing them.', '    # Repacked signed images retain the command line. Require the exact field and signed profile.')
Path('combined.sh').write_text(s)
subprocess.run(['sh','-n'],input=s,text=True,check=True)
