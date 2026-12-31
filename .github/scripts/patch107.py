from pathlib import Path
import subprocess

def adjust(root,shell):
    p=root/'stage/stage.py'
    s=p.read_text()
    def edit(a,b):
        nonlocal s
        assert s.count(a)==1,a
        s=s.replace(a,b)
    edit('def check_installed_rom(',Path(__file__).with_name('migration107.py').read_text()+'\ndef check_installed_rom(')
    edit('    if replace_module_sets and not already_disabled:', '''    migration = hdr.flags==1 and replace_module_sets and not overwrite and exact107(source,limits)
    if migration:
        print("107: pinned 5.10 port. Staging signed AVB with flag 1. No partition writes.",file=sys.stderr)
    if replace_module_sets and not already_disabled and not migration:''')
    edit('if header.flags not in ((0, 2, 3) if already_disabled else (0,))','if header.flags not in ((1,) if migration and name=="vbmeta" else ((0, 2, 3) if already_disabled else (0,)))')
    edit('if replace_module_sets and not already_disabled and name == "vendor_boot":','if replace_module_sets and not already_disabled and not migration and name == "vendor_boot":')
    edit('if already_disabled or name not in FIXED','if migration or already_disabled or name not in FIXED')
    edit('    metadata = json.loads(archive.read(f"payload/', '    migration = hdr.flags==1 and replace_module_sets and not overwrite and exact107(source,limits)\n    metadata = json.loads(archive.read(f"payload/')
    edit('if not avb_verification_disabled(hdr.flags) or not replace_module_sets:', 'if not (migration or avb_verification_disabled(hdr.flags)) or not replace_module_sets:')
    edit('avb_verification_disabled(hdr.flags) and name == "vendor"', '(migration or avb_verification_disabled(hdr.flags)) and name == "vendor"')
    edit('    if already_disabled:\n        descriptors =', '''    if migration:
        if set(changed)!={"boot","dtbo","vendor","vendor_dlkm","vendor_boot"}:
            raise ValueError("Incomplete migration")
        refreshed=dict(changed)
        for part in ("mi_ext","odm"):
            refreshed[part]=fixed107(source[part],part,limits[part])
        descriptors=[refreshed.get(getattr(d,"partition_name",None),d) for d in old_desc]
        verified_chains=chain
        verified_fixed=("mi_ext","odm")
    elif already_disabled:
        descriptors =''')
    edit('        verification = avb("verify_image", "--follow_chain_partitions", "--image",', '''        # Flag 1 keeps the ROM's existing hashtrees disabled. Its subordinate
        # vbmeta_system is pinned byte-for-byte, including the verified signing
        # key. Its stale product tree cannot be validated against this port.
        if migration:
            exact107(source,limits)
            avb("verify_image","--image",target("recovery"))
        verification = avb("verify_image", *([] if migration else ["--follow_chain_partitions"]), "--image",''')
    edit('    (private / "avb-results").write_text(verification)','''    if migration:
        print("107: signed candidate verified. System metadata pinned, product tree NOT verified. Bootloader acceptance untested.")
    (private / "avb-results").write_text(verification)''')
    p.write_text(s)
    # Remove both install and restore writers from the rehearsal binary.
    a=shell.index('if unzip -p "$ZIPFILE" restore.txt')
    shell=shell[:a]+shell[shell.index('    mode=install',a):]
    a=shell.index('    option=$(choose "生成')
    shell=shell[:a]+shell[shell.index('    case "$staged_mode" in',a):]
    shell=shell[:shell.index('    if test -f "$WORK/preserve-vbmeta"; then')]
    shell=shell.replace('Marble 106: preparing installer tools','107 TEST / Проверка без прошивки / No flashing / 仅检查')
    shell=shell.replace('选择 6.6.167 内核','Выбери вариант для проверки / 选择 6.6.167 内核')
    shell+='\nui "107 OK / Проверка завершена. Разделы не записаны / No images written / 未写入分区"\nexit 0\n'
    # Rehearsal has no backup writer and only needs staging space.
    a=shell.index('    {\n        backup_dir=')
    shell=shell[:a]+shell[shell.index('    free_storage=',a):]
    shell=shell.replace('staging/backup space','staging space')
    shell=shell[:shell.index('save_backup() {')]+shell[shell.index('test "$(id -u)" = 0'):]
    assert 'dd if=' not in shell and 'started=yes' not in shell and 'mode=restore' not in shell
    subprocess.run(['sh','-n'],input=shell,text=True,check=True)
    return shell
