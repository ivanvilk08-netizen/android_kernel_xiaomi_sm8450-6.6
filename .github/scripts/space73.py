"""Marble 73 installer space planner. Applied before signing and launcher checksums."""
from pathlib import Path
import sys

def once(s,old,new):
    if s.count(old)!=1: raise ValueError(f'Unexpected source: {old[:80]}')
    return s.replace(old,new)

# lptools reports a preferred group, not a byte budget valid for both slots.
# Keep the raw report in the private work directory and recheck before mutation.
snapshot=r'''capture_space() {
    lp free >"$1" 2>&1 || return 1
    test -s "$1" || return 1
    while IFS= read -r line; do ui "super: $line"; done <"$1"
}
check_resize_plan() {
    before_vendor=$(size "$(device vendor)") || fail "Cannot read vendor size"
    before_dlkm=$(size "$(device vendor_dlkm)") || fail "Cannot read driver size"
    test "$before_vendor" = "$want_vendor" && test "$before_dlkm" = "$want" && return 0
    test "$(blockdev --getro "$physical/super")" = 0 && test -w "$physical/super" ||
        fail "Recovery cannot write super metadata. No resize attempted."
    if test "$mode" = install; then
        capture_space "$WORK/lp-now" || fail "Cannot recheck super metadata"
        staged_lp=$(sum "$WORK/lp-space") && live_lp=$(sum "$WORK/lp-now") &&
            test "$staged_lp" = "$live_lp" ||
            fail "Super allocation changed after staging. Restart the installer."
        test "$(awk '$1=="vendor"{print $2}' "$WORK/partitions")" = "$before_vendor" &&
            test "$(awk '$1=="vendor_dlkm"{print $2}' "$WORK/partitions")" = "$before_dlkm" ||
            fail "Partition sizes changed after staging"
    fi
    return 0
}
'''
def shell(s):
    s=once(s,'show_space() {',snapshot+'show_space() {')
    pre='    if ! marble-python "$WORK/stage/stage.py"'
    s=once(s,pre,'''    capture_space "$WORK/lp-space" || fail "Cannot capture LP space for staging"
    printf '%s %s\\n' "$slot" "$super_size" >"$WORK/lp-device" || fail "Cannot save LP geometry"
'''+pre)
    anchor='if test "$mode" = install; then\n    resize_vendor'
    s=once(s,anchor,'check_resize_plan\n'+anchor)
    s=once(s,'        fail "Cannot unmap vendor_dlkm"', '''        if test "$mode" = install && test -n "$vendor_original_size"; then
            undo_vendor_shrink || fail "Cannot undo vendor shrink. Use the verified Restore ZIP."
            started=no
        fi
        fail "Cannot unmap vendor_dlkm"''')
    s=once(s,'        if undo_vendor_shrink; then','''        if test -z "$vendor_original_size" && test -n "$want_vendor"; then
            vendor_original_size=$(awk '$1=="vendor"{print $2}' "$WORK/restore.txt")
            vendor_pre_hash=$(awk '$1=="vendor"{print $4}' "$WORK/restore.txt")
        fi
        if undo_vendor_shrink; then''')
    return s

helpers=r'''def active_lp_free(private):
    slot, size = (private / "lp-device").read_text().split()
    if slot not in ("_a", "_b") or not size.isdecimal() or not (8 << 30) <= int(size) <= (16 << 30):
        raise ValueError("Invalid LP device or slot")
    report = (private / "lp-space").read_text()
    groups = re.findall(r"(?m)^[ \t]*Best group seems to be[ :\t]+(\S+)[ \t]*$", report)
    values = re.findall(r"(?m)^[ \t]*Free space:[ \t]*([0-9]+)(?:[ \t]+bytes)?[ \t]*$", report)
    if len(values) != 1 or len(groups) != 1 or report.count("Free space:") != 1:
        raise ValueError("Ambiguous LP free space; refusing to resize")
    free = int(values[0])
    if groups[0] != "qti_dynamic_partitions" + slot or free > int(size):
        raise ValueError("LP group does not match the active slot or capacity")
    return free


def vendor_plan(private, raw, original, growth, desc):
    free = active_lp_free(private) if growth > 0 else 0
    deficit = max(0, growth - free)
    target = vendor_donor_size(raw, original, deficit, desc)
    reclaimed = original - target
    if reclaimed < 0 or reclaimed + free < growth:
        raise ValueError("Insufficient active-group space and AVB-safe vendor slack")
    print(f"Marble 73: DLKM growth={growth} free={free} deficit={deficit} vendor reclaim={reclaimed}", flush=True)
    return target


'''
def stage(s):
    s=once(s,'def vendor_donor_size(',helpers+'def vendor_donor_size(')
    a=s.index('        vendor_target = vendor_donor_size(')
    b=s.index('        limits["vendor"] = vendor_target',a)
    s=s[:a]+'''        vendor_target = vendor_plan(private, vendor_raw, vendor_original, dlkm_growth, vendor_descriptor)
'''+s[b:]
    anchor='    if mode in ("overwrite-vendor", "full"):\n        dlkm_growth ='
    s=once(s,anchor,'''    if mode == "overwrite" and limits["vendor_dlkm"] > original_dlkm_limit:
        if active_lp_free(private) < limits["vendor_dlkm"] - original_dlkm_limit:
            raise ValueError("Insufficient active-group space for an in-place driver update")
'''+anchor)
    return s

def tests(s):
    anchor='        st.stage(z,cfg,spec,out,out,variant,expected_mode=mode)'
    s=once(s,anchor,'''        (out/"lp-device").write_text("_a 9663676416")
        free=2151968768 if variant=="nova" else 0
        (out/"lp-space").write_text(f"Best group seems to be qti_dynamic_partitions_a\\nFree space: {free}\\n")
'''+anchor)
    return once(s,'stat().st_size==7*MiB','stat().st_size==(10 if free else 7)*MiB')

if __name__=='__main__':
    phase=sys.argv[1]
    if phase=='launcher':
        p=Path('rebuild.py')
        key="    Path('install-r1.sh').write_text(script)"
        p.write_text(once(p.read_text(),key,"    from space73 import shell\n    script=shell(script)\n"+key))
    elif phase=='stage':
        p=Path('os3.py')
        key='    for name, text in changes.items():'
        p.write_text(once(p.read_text(),key,"    import space73\n    changes[name]=space73.stage(changes[name])\n"+key))
    elif phase=='tests':
        p=Path('test_os3.py');p.write_text(tests(p.read_text()))
