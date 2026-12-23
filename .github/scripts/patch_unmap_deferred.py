#!/usr/bin/env python3
"""Apply the r5.4.5.2 recovery-safe deferred device-mapper unmap patch."""
import pathlib
import re
import sys

path = pathlib.Path(sys.argv[1])
source = path.read_text(encoding="utf-8")
pattern = re.compile(
    r'report_mapping_state\(\) \{.*?\n\}\nunmap_partition_safely\(\) \{.*?\n\}\nvendor_original_size=',
    re.S,
)
replacement = r'''report_mapping_state() {
    name=$1
    dev=$(device "$name")
    resolved=$(readlink -f "$dev" 2>/dev/null) || {
        ui "Mapping diagnostic: cannot resolve $dev"
        return 0
    }
    sys="/sys/class/block/${resolved##*/}"
    devno=$(cat "$sys/dev" 2>/dev/null)
    ui "Mapping diagnostic: $name$slot path=$resolved dev=$devno"
    found_mount=no
    if test -n "$devno" && test -r "$mountinfo"; then
        while IFS= read -r line; do
            ui "Mount using $name: $line"
            found_mount=yes
        done <<EOF_MOUNTS
$(awk -v key="$devno" '$3 == key {print}' "$mountinfo")
EOF_MOUNTS
    fi
    test "$found_mount" = yes || ui "Mapping diagnostic: no matching mountpoint in mountinfo"
    found_holder=no
    for held in "$sys"/holders/*; do
        test -e "$held" || continue
        holder=${held##*/}
        holder_name=$(cat "/sys/class/block/$holder/dm/name" 2>/dev/null)
        ui "Active holder: ${holder_name:-$holder}"
        found_holder=yes
    done
    test "$found_holder" = yes || ui "Mapping diagnostic: no sysfs holders"
    found_fd=no
    for proc in /proc/[0-9]*; do
        test -d "$proc/fd" || continue
        for fdpath in "$proc"/fd/*; do
            fdtarget=$(readlink -f "$fdpath" 2>/dev/null) || continue
            if test "$fdtarget" = "$resolved"; then
                pid=${proc##*/}
                comm=$(cat "$proc/comm" 2>/dev/null)
                ui "Open block-device FD: pid=$pid process=${comm:-unknown} fd=${fdpath##*/} target=$fdtarget"
                found_fd=yes
            fi
        done
    done
    test "$found_fd" = yes || ui "Mapping diagnostic: no process FD resolves to $resolved"
    if command -v dmsetup >/dev/null 2>&1; then
        dmsetup info -c --noheadings -o name,open "$resolved" 2>&1 |
            while IFS= read -r line; do ui "dmsetup: $line"; done
    else
        ui "Mapping diagnostic: dmsetup is unavailable in this Recovery"
    fi
}
try_deferred_unmap() {
    name=$1
    dev=$(device "$name")
    resolved=$(readlink -f "$dev" 2>/dev/null) || return 1
    sys="/sys/class/block/${resolved##*/}"
    dm_name=$(cat "$sys/dm/name" 2>/dev/null)
    test -n "$dm_name" || {
        ui "Deferred unmap unavailable: cannot read device-mapper name"
        return 1
    }
    ui "Trying non-forced deferred removal for $dm_name (mapping remains until all users close it)"
    if command -v dmsetup >/dev/null 2>&1; then
        if ! dmsetup remove --deferred "$dm_name" >"$WORK/$name-deferred-unmap.log" 2>&1; then
            while IFS= read -r line; do ui "dmsetup deferred: $line"; done <"$WORK/$name-deferred-unmap.log"
            return 1
        fi
    else
        # Recovery builds often omit dmsetup. Use the kernel device-mapper
        # ioctl directly; DM_DEFERRED_REMOVE is explicitly non-forcing.
        cat >"$WORK/dm-deferred-remove.py" <<'PY_DM_REMOVE'
import fcntl, os, struct, sys
name = sys.argv[1].encode("ascii")
if not name or len(name) >= 128:
    raise SystemExit("invalid device-mapper name")
fd = os.open("/dev/device-mapper", os.O_RDWR | getattr(os, "O_CLOEXEC", 0))
buf = bytearray(312)
struct.pack_into("<IIIIIIiIIIQ", buf, 0,
                 4, 0, 0, 312, 0, 0, 0, 0x20000, 0, 0, 0)
buf[48:48 + len(name)] = name
fcntl.ioctl(fd, 0xC138FD04, buf, True)  # DM_DEV_REMOVE | DM_DEFERRED_REMOVE
os.close(fd)
print("Kernel accepted DM_DEFERRED_REMOVE for", name.decode("ascii"))
PY_DM_REMOVE
        if ! "$WORK/runtime/bin/marble-python" "$WORK/dm-deferred-remove.py" "$dm_name" >"$WORK/$name-deferred-unmap.log" 2>&1; then
            while IFS= read -r line; do ui "kernel deferred: $line"; done <"$WORK/$name-deferred-unmap.log"
            return 1
        fi
        while IFS= read -r line; do ui "kernel deferred: $line"; done <"$WORK/$name-deferred-unmap.log"
    fi
    wait=1
    while test "$wait" -le 10; do
        if ! test -e "$sys"; then
            ui "Deferred unmap completed safely for $name$slot"
            return 0
        fi
        sleep 1
        wait=$((wait + 1))
    done
    ui "Deferred unmap is still waiting for active references; refusing to resize"
    report_mapping_state "$name"
    return 1
}
unmap_partition_safely() {
    name=$1
    dev=$(device "$name")
    if in_use "$dev"; then
        ui "Refusing to unmap active logical partition: $name$slot"
        report_mapping_state "$name"
        return 1
    fi
    sync
    attempt=1
    while test "$attempt" -le 3; do
        log="$WORK/$name-unmap-$attempt.log"
        if lp unmap "$name$slot" >"$log" 2>&1; then
            return 0
        fi
        while IFS= read -r line; do ui "lptools unmap: $line"; done <"$log"
        if test "$attempt" -lt 3; then
            sleep 1
            if in_use "$dev"; then
                ui "Logical partition became busy during unmap retry: $name$slot"
                report_mapping_state "$name"
                return 1
            fi
        fi
        attempt=$((attempt + 1))
    done
    if try_deferred_unmap "$name"; then
        return 0
    fi
    report_mapping_state "$name"
    return 1
}
vendor_original_size='''
source, count = pattern.subn(lambda _: replacement, source, count=1)
if count != 1:
    raise SystemExit(f"Expected one safe-unmap helper block, found {count}")
required = (
    "try_deferred_unmap()",
    'dmsetup remove --deferred "$dm_name"',
    "Open block-device FD:",
    "no matching mountpoint in mountinfo",
    "no sysfs holders",
    "no process FD resolves",
    "Deferred unmap is still waiting for active references",
    "0x20000",
)
if any(token not in source for token in required):
    raise SystemExit("Deferred-unmap patch failed its static assertions")
path.write_text(source, encoding="utf-8")
print("r5.4.5.2 deferred-unmap patch applied and statically verified")
