#!/system/bin/sh
set -o pipefail
umask 077
physical=/dev/block/by-name
mapper=/dev/block/mapper
mountinfo=/proc/self/mountinfo
storage=/data/media/0
parts="vendor_dlkm vendor dtbo vendor_boot boot recovery vbmeta"
fixed="vbmeta_system system system_ext product odm mi_ext"
bootstub=META-INF/com/google/android/update-binary
scriptstub=META-INF/com/google/android/updater-script
started=no
storage_stage=
pending=
saved=
meta_mounted=no

ui() {
    printf '%s\n' "$1" >&2
    printf 'ui_print %s\nui_print\n' "$1" >&3
}
ui "Marble 111.1 RYUOS EU261230 Compact RC2 / Nova + Rootless"
fail() {
    ui "ERROR: $1"
    if test "$started" = yes; then
        ui "Stay in Recovery. Partition writes may be incomplete."
        if test -n "$saved"; then ui "Restore ZIP: $saved"; fi
    else
        ui "No partition images written. / 未写入分区镜像"
    fi
    exit 1
}
cleanup() {
    if test "$meta_mounted" = yes; then umount "$WORK/metadata" || true; fi
    if test -n "$storage_stage"; then rm -rf -- "$storage_stage"; fi
    # The 168 MiB portable runtime lives on userdata, not recovery's small /tmp tmpfs.
    if test -n "${runtime_stage:-}"; then rm -rf -- "$runtime_stage"; fi
    if test -n "$pending"; then rm -f -- "$pending"; fi
}
trap cleanup EXIT

mkdir "$WORK/bin" || fail "Cannot create tool path"
"$WORK/busybox" --install -s "$WORK/bin" || fail "Cannot set up portable utilities"
PATH="$WORK/bin:/system/bin:/sbin:/vendor/bin:/bin"
export PATH
test -x "$WORK/bin/sh" || fail "Portable shell is unavailable"
command -v getprop >/dev/null 2>&1 || fail "Recovery getprop is unavailable"
sum() {
    hash=$(sha256sum "$1") || return 1
    printf '%s\n' "${hash%% *}"
}
zipsum() {
    hash=$(unzip -p "$1" "$2" | sha256sum) || return 1
    printf '%s\n' "${hash%% *}"
}
size() { test -b "$1" && blockdev --getsize64 "$1"; }
choose() {
    "$WORK/marble-tool" volume "$OUTFD" /dev/input "$@"
}
logical() {
    case "$1" in vendor|vendor_dlkm|system|system_ext|product|odm|mi_ext) return 0;; esac
    return 1
}
device() {
    if logical "$1"; then
        printf '%s/%s%s\n' "$mapper" "$1" "$slot"
    else
        printf '%s/%s%s\n' "$physical" "$1" "$slot"
    fi
}
lp() { timeout 40 "$WORK/lptools" "$@"; }
map() {
    where=$(device "$1")
    if logical "$1"; then
        if ! test -b "$where"; then
            lp map "$1$slot" >&2 || return 1
        fi
        resolved=$(readlink -f "$where") || return 1
        test "$(cat "/sys/class/block/${resolved##*/}/dm/name" 2>/dev/null)" = "$1$slot" || return 1
    fi
    test -b "$where"
}
in_use() {
    resolved=$(readlink -f "$1") || fail "Cannot resolve $1"
    sys="/sys/class/block/${resolved##*/}"
    devno=$(cat "$sys/dev") || fail "Cannot inspect $1"
    if awk -v key="$devno" '$3 == key { found = 1 } END { exit !found }' "$mountinfo"; then
        return 0
    fi
    test -d "$sys/holders" || fail "Cannot inspect holders for $1"
    for held in "$sys"/holders/*; do test ! -e "$held" || return 0; done
    return 1
}
metadata_path() {
    meta_number=$(cat "/sys/class/block/${metadata##*/}/dev") || return 1
    if awk -v key="$meta_number" '$3 == key && $5 == "/metadata" { yes = 1 } END { exit !yes }' "$mountinfo"; then
        metaroot=/metadata
    else
        metaroot="$WORK/metadata"
        mkdir "$metaroot" || return 1
        mount -t ext4 -o ro,noload,nosuid,nodev,noexec "$metadata" "$metaroot" || return 1
        meta_mounted=yes
    fi
}
snapshot_idle() {
    if command -v bootctl >/dev/null 2>&1; then
        check=$(timeout 10 bootctl get-snapshot-merge-status 2>/dev/null)
        case "$check" in none|''|NONE) ;; *) return 1;; esac
    fi
    ls -a "$metaroot" >/dev/null 2>&1 || return 1
    if test -e "$metaroot/ota/state"; then
        state=$(od -An -tx1 "$metaroot/ota/state" | tr -d ' \n') || return 1
        case "$state" in ''|0800|6e6f6e65) ;; *) return 1;; esac
    fi
    for marker in "$metaroot"/ota/snapshot-boot "$metaroot"/ota/snapshot-boot-without-slot-switch \
                  "$metaroot"/ota/merge_state "$metaroot"/ota/snapshots/*; do
        test ! -e "$marker" || return 1
    done
    for dmname in /sys/class/block/dm-*/dm/name; do
        test -r "$dmname" || continue
        name=$(cat "$dmname") || return 1
        case "$name" in *-cow*|*-snapshot*|*-user-cow*) return 1;; esac
    done
    return 0
}
test "$(id -u)" = 0 || fail "Recovery root required"
ui "Проверка слота и устройства / Checking active slot and device / 检查设备与槽位"
slot=$(getprop ro.boot.slot_suffix)
if test -z "$slot"; then
    case "$(getprop ro.boot.slot)" in a) slot=_a;; b) slot=_b;; esac
fi
case "$slot" in _a|_b) ;; *) fail "Cannot identify current slot";; esac
sku=$(getprop ro.boot.product.hardware.sku)
if test -z "$sku"; then sku=$(getprop ro.product.device); fi
case "$sku" in marble|marblein) ;; *) fail "Unsupported device $sku";; esac
# Keep the lock guard, but do not require properties that some recoveries omit.
boot_field() {
    awk -v key="$1" '
        {
            row = $0
            sub(/^[ \t]*/, "", row)
            name = row
            sub(/[ \t=].*$/, "", name)
            if (name != key) next
            if (row !~ /^[^ \t=]+[ \t]*=/ || ++n != 1) { bad = 1; exit }
            sub(/^[^=]+=[ \t]*/, "", row)
            sub(/[ \t\r]*$/, "", row)
            if (row ~ /^"[^"]+"$/) row = substr(row, 2, length(row) - 2)
            if (row !~ /^[a-z0-9_-]+$/) { bad = 1; exit }
            value = row
        }
        END { if (bad) exit 2; if (n == 1) print value }
    ' /proc/bootconfig
}
ui "Marble $slot confirmed. Checking boot state"
flash_locked=$(getprop ro.boot.flash.locked)
vbmeta_state=$(getprop ro.boot.vbmeta.device_state)
prop_verified=$(getprop ro.boot.verifiedbootstate)
kernel_flash=
kernel_state=
kernel_verified=
if test -r /proc/bootconfig; then
    kernel_flash=$(boot_field androidboot.flash.locked) || fail "Unlocked bootloader required: invalid kernel bootconfig"
    kernel_state=$(boot_field androidboot.vbmeta.device_state) || fail "Unlocked bootloader required: invalid kernel bootconfig"
    kernel_verified=$(boot_field androidboot.verifiedbootstate) || fail "Unlocked bootloader required: invalid kernel bootconfig"
fi
if test -r /proc/bootconfig; then
    boot_slot=$(boot_field androidboot.slot_suffix) || fail "Invalid bootconfig slot"
    test -z "$boot_slot" || test "$boot_slot" = "$slot" || fail "Slot mismatch"
fi
case "$flash_locked" in 0|'') ;; *) fail "Flash lock signal";; esac
# An explicit lock, unexpected value, or contradiction takes precedence over any positive signal.
case "$flash_locked" in ''|0) ;; *) fail "Unlocked bootloader required: flash lock signal";; esac
case "$vbmeta_state" in ''|unlocked) ;; *) fail "Unlocked bootloader required: vbmeta lock signal";; esac
case "$kernel_flash" in ''|0) ;; *) fail "Unlocked bootloader required: kernel flash lock signal";; esac
case "$kernel_state" in ''|unlocked) ;; *) fail "Unlocked bootloader required: kernel vbmeta lock signal";; esac
case "$prop_verified:$kernel_verified" in
    :|orange:|:orange|orange:orange) ;;
    *) fail "Unlocked bootloader required: conflicting verified boot state";;
esac
test "$slot:$boot_slot:$kernel_state:$kernel_verified" = "_a:_a:unlocked:orange" || fail "Need unlocked marble slot A confirmed in bootconfig"
serial=$(getprop ro.boot.serialno)
case "$serial" in ''|*[!A-Za-z0-9_-]*) fail "Cannot confirm the device serial";; esac
metadata=$(readlink -f "$physical/metadata") || fail "No metadata"
metadata_path && snapshot_idle || fail "OTA state unknown"
test "$(size "$physical/super")" = 9663676416 || fail "Wrong super capacity"
test -d /data/media/0/Download && awk '$5=="/data" && $0 !~ / - tmpfs /{ok=1} END{exit !ok}' "$mountinfo" || fail "Decrypt user storage in TWRP"
mkdir -p /data/local/tmp || fail "No staging storage"
runtime_stage=$(mktemp -d /data/local/tmp/marble-eu.XXXXXX) || fail "Cannot allocate stage"
test "$(df -Pk "$runtime_stage"|awk 'END{print $4}')" -ge 6291456 || fail "Need 6 GiB free in /data"
unzip -p "$ZIPFILE" checks.sha256 >"$WORK/sums" && test "$(sum "$WORK/sums")" = "__CHECKS__" || fail "Corrupt checks"
unzip -q "$ZIPFILE" 'runtime/*' 'stage/*' -d "$runtime_stage" || fail "Cannot extract runtime"
(cd "$runtime_stage" && sha256sum -c "$WORK/sums" > /dev/null) || fail "Runtime integrity failure"
ln -s "$runtime_stage/runtime" "$WORK/runtime" || fail "Cannot link runtime"
    if test -n "${MARBLE_SHELL:-}"; then
        for entry in marble-python mkfs.erofs lz4 openssl; do
            wrapper="$WORK/runtime/bin/$entry"
            { printf '#!%s\n' "$MARBLE_SHELL"; tail -n +2 "$wrapper"; } >"$WORK/runtime-wrapper" &&
            mv "$WORK/runtime-wrapper" "$wrapper" || fail "Cannot configure shell for $entry"
        done
    fi
    chmod 700 "$WORK/runtime/bin/"* "$WORK/runtime/lib/ld-linux-aarch64.so.1" || fail "Cannot enable patch runtime"
    export MARBLE_RUNTIME="$WORK/runtime"
    PATH="$MARBLE_RUNTIME/bin:$PATH"
    export PATH
guard() {
    snapshot_idle || fail "OTA pending"
    for name in vendor vendor_dlkm system product system_ext mi_ext odm; do
        where=$(device "$name")
        if test -b "$where"; then
            in_use "$where" && fail "Unmount $name in TWRP"
            lp unmap "${name}_a" || fail "Cannot unmap $name"
        fi
    done
    for name in super boot_a dtbo_a vendor_boot_a recovery_a vbmeta_a vbmeta_system_a; do
        test -b "$physical/$name" || fail "Missing $name"
        in_use "$physical/$name" && fail "$name is in use"
    done
    return 0
}
guard
run_eu() {
    marble-python "$runtime_stage/stage/apply.py" "$ZIPFILE" "$runtime_stage" "$serial" "$1" "$2" 2>&1 | while IFS= read -r line; do ui "$line"; done
}
case "$(choose 'Marble EU261230' 'Prepare / Подготовить' 'Restore / Откат')" in
    up) mode=install;;
    down) mode=restore;;
    *) fail "Cancelled";;
esac
if test "$mode" = install; then
    case "$(choose 'Kernel 6.6.167' 'Rootless' 'Nova')" in
        up) variant=rootless;;
        down) variant=nova;;
        *) fail "Cancelled";;
    esac
    ui "Checking EU261230, preparing backup and AVB. Please wait."
    run_eu prepare "$variant" || fail "Preparation stopped"
    ui "Backup /sdcard/Download/Marble1111-EU-backup.zip"
    ui "Save backup externally. Skyward replaces TWRP. New AVB keys. Boot not tested."
    label="Install $variant + Skyward and update slot A logical partitions?"
else
    variant=restore
    run_eu check restore || fail "Restore check failed"
    label="Restore EU261230 original slot A and Recovery?"
fi
case "$(choose "$label" "Confirm / Подтвердить" "Cancel / Отмена")" in
    up) ;;
    *) fail "Cancelled";;
esac
guard
started=yes
saved=/sdcard/Download/Marble1111-EU-backup.zip
run_eu "$mode" "$variant" || fail "Check log before rebooting"
ui "Marble 111.1 $mode OK. Readback verified."
exit 0

