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
ui "Marble 111  /  FINALE / Установка или откат / Install or restore"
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
# Diagnostics use lptools' group-labelled output, not the first group's
# available space as an estimate for both slots.
check_fixed_sizes() {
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
save_backup() {
    printf 'MARBLE-DYNAMIC-RESTORE-1 %s %s\n' "$serial" "$slot" >"$WORK/restore.txt"
    stem="$storage/MarbleKernelBackups/Marble-restore-$(date +%Y%m%d-%H%M%S)-${WORK##*/}"
    test ! -e "$stem.partial" && test ! -e "$stem.zip" || fail "Backup destination already exists"
    pending="$stem.partial"
    for file in "$bootstub" "$scriptstub" LICENSE.AnyKernel3; do
        unzip -p "$ZIPFILE" "$file" >"$WORK/${file##*/}" || fail "Cannot stage $file for backup"
    done
    set -- "$WORK/update-binary" "$bootstub" "$WORK/updater-script" "$scriptstub" \
        "$WORK/LICENSE.AnyKernel3" LICENSE.AnyKernel3 "$WORK/install.sh" install.sh \
        "$WORK/marble-tool" tools/marble-tool "$WORK/lptools" tools/lptools \
        "$WORK/zipstore" tools/zipstore "$WORK/busybox" tools/busybox
    for name in $parts; do
        image=$(device "$name")
        oldsize=$(size "$image") || fail "Cannot measure backup $name"
        newsize=$(awk -v p="$name" '$1 == p { print $2 }' "$WORK/targets")
        newsize=${newsize:-$oldsize}
        oldhash=$(sum "$image") || fail "Cannot read backup $name"
        printf '%s %s %s %s\n' "$name" "$oldsize" "$newsize" "$oldhash" >>"$WORK/restore.txt"
        set -- "$@" "$image" "images/$name.img"
    done
    set -- "$@" "$WORK/restore.txt" restore.txt "$WORK/targets" transition107.txt
    ui "Creating a recovery ZIP from the original partitions..."
    "$WORK/zipstore" "$pending" "$@" || fail "Cannot create restore ZIP"
    while test "$#" -gt 0; do
        case "$2" in
            images/*)
                part=${2#images/}; part=${part%.img}
                expected=$(awk -v p="$part" '$1 == p { print $4 }' "$WORK/restore.txt");;
            *) expected=$(sum "$1") || fail "Backup source unavailable: $2";;
        esac
        test -n "$expected" && test "$(zipsum "$pending" "$2")" = "$expected" || fail "Backup readback failed: $2"
        shift 2
    done
    # Keep the temporary archive private until all entries have been verified.
    # Android's shared-storage service must be able to read the published ZIP.
    chmod 0644 "$pending" && mv "$pending" "$stem.zip" && sync || fail "Cannot publish the checked restore ZIP"
    pending=
    saved="$stem.zip"
    ui "Verified restore ZIP: $saved"
    backup_sum=$(sum "$saved") || fail "Cannot checksum backup"
    ui "Restore SHA-256: $backup_sum"
    ui "Скопируйте ZIP, оставьте оригинал на месте / Copy the ZIP, keep the original here"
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
signed_header_required=no
original_vb=96c64b6dad88ad9b2dd13c9efcf712b2262ba756730927671fcbd569d6713fec
restore107=no
if unzip -p "$ZIPFILE" restore.txt >"$WORK/restore.txt" 2>/dev/null && test -s "$WORK/restore.txt"; then
    restore107=yes
    unzip -p "$ZIPFILE" transition107.txt >"$WORK/transition107.txt" || fail "Missing transition record"
    saved_vb=$(awk '$1=="vendor_boot" {print $4;n++} END{exit n!=1}' "$WORK/restore.txt") || fail "Invalid backup record"
    new_vb=$(awk '$1=="vendor_boot" {print $3;n++} END{exit n!=1}' "$WORK/transition107.txt") || fail "Invalid transition record"
fi
vendor_digest=$(sum "$physical/vendor_boot$slot") || fail "Cannot read vendor_boot"
if test "$restore107" = yes; then
    test "$vendor_digest" = "$saved_vb" || test "$vendor_digest" = "$new_vb" || fail "Unknown restore vendor_boot"
fi
# Recovery can export a synthetic locked/green pair. Require both bootloader
# fields, the matching slot, no flash lock and no conflicting cmdline values.
if test "$vbmeta_state:$prop_verified" = "locked:green" &&
   test "$kernel_state:$kernel_verified" = "unlocked:orange"; then
    boot_slot=$(boot_field androidboot.slot_suffix) || fail "Invalid bootconfig slot"
    test "$boot_slot" = "$slot" || fail "Bootconfig slot mismatch"
    case "$kernel_flash" in ''|0) ;; *) fail "Kernel flash lock signal";; esac
    # This vendor_boot v4 header includes these exact two static options at
    # offset 28. Its embedded bootconfig contains neither state field.
    # Repacked signed images retain the command line. Require the exact field and signed profile.
    if test "$vendor_digest" != "$original_vb"; then
        static_header=$(dd if="$physical/vendor_boot$slot" bs=1 skip=28 count=2048 2>/dev/null | sha256sum) || fail "Cannot verify vendor header"
        test "${static_header%% *}" = fcba0f8737a53cc48c602c2ca4f4adf0c8b1f5e8f75181738b1d2b1235d8e69b || fail "Conflicting lock signals on unknown header"
        # Only the signed update path may use this exception for installation.
        signed_header_required=yes
    fi
    static_pair=no
    if grep -Eq '(^|[[:space:]])androidboot\.(verifiedbootstate=green|vbmeta\.device_state=locked)([[:space:]]|$)' /proc/cmdline; then
        static_pair=yes
    fi
    awk -v slot="$slot" -v fixed="$static_pair" '{
        for (i=1;i<=NF;i++) {
            k=$i; sub(/=.*/, "", k)
            if (k !~ /^androidboot\.(flash\.locked|vbmeta\.device_state|verifiedbootstate|slot_suffix)$/) continue
            if (++seen[k]>1) exit 1
            if (fixed=="yes" && $i=="androidboot.verifiedbootstate=green") {green++; continue}
            if (fixed=="yes" && $i=="androidboot.vbmeta.device_state=locked") {locked++; continue}
            if ($i!="androidboot.flash.locked=0" &&
                $i!="androidboot.vbmeta.device_state=unlocked" &&
                $i!="androidboot.verifiedbootstate=orange" &&
                $i!=("androidboot.slot_suffix=" slot)) exit 1
        }
    } END { if (fixed=="yes" && (green!=1 || locked!=1)) exit 1 }' /proc/cmdline || fail "Conflicting or unreadable kernel command line"
    ui "Recovery reports locked/green. Kernel bootconfig reports unlocked/orange on $slot."
else
# An explicit lock, unexpected value, or contradiction takes precedence over any positive signal.
case "$flash_locked" in ''|0) ;; *) fail "Unlocked bootloader required: flash lock signal";; esac
case "$vbmeta_state" in ''|unlocked) ;; *) fail "Unlocked bootloader required: vbmeta lock signal";; esac
case "$kernel_flash" in ''|0) ;; *) fail "Unlocked bootloader required: kernel flash lock signal";; esac
case "$kernel_state" in ''|unlocked) ;; *) fail "Unlocked bootloader required: kernel vbmeta lock signal";; esac
case "$prop_verified:$kernel_verified" in
    :|orange:|:orange|orange:orange) ;;
    *) fail "Unlocked bootloader required: conflicting verified boot state";;
esac
case "$flash_locked:$vbmeta_state" in
    0:|0:unlocked|:unlocked) ;;
    :)
        test "$kernel_state:$kernel_verified" = unlocked:orange || fail "Unlocked bootloader required: no kernel orange state"
        ui "Bootloader unlock confirmed from kernel bootconfig (Recovery properties absent)."
        ;;
esac
fi
serial=$(getprop ro.boot.serialno)
case "$serial" in ''|*[!A-Za-z0-9_-]*) fail "Cannot confirm the device serial";; esac
ui "Checking super and dynamic partitions"
super_size=$(size "$physical/super") || fail "Cannot inspect physical super"
case "$super_size" in ''|0|*[!0-9]*) fail "Invalid physical super size";; esac
# Accept variable Marble super capacities, but validate LP metadata and
# retain the independent per-partition size, mapping, resize and readback guards.
test "$super_size" -ge 8589934592 && test "$super_size" -le 17179869184 ||
    fail "Unsupported Marble super capacity"
lp free >/dev/null || fail "Cannot read dynamic partition metadata (lptools)"
metadata=$(readlink -f "$physical/metadata") || fail "Cannot locate metadata"
ui "Проверка метаданных и OTA / Checking metadata and OTA snapshots / 检查元数据及 OTA 快照"
metadata_path && snapshot_idle || fail "Cannot verify idle OTA snapshots"
ui "Checking partition mappings and active mounts"
for name in $parts; do map "$name" || fail "Cannot locate $name$slot"; done
for name in $parts; do
    if in_use "$(device "$name")"; then fail "Unmount $name$slot in Recovery first"; fi
done
ui "Target: current Marble slot $slot"

if test "$restore107" = yes; then
    mode=restore
    IFS= read -r owner <"$WORK/restore.txt"
    test "$owner" = "MARBLE-DYNAMIC-RESTORE-1 $serial $slot" || fail "Backup belongs to another device or slot"
    test "$(wc -l <"$WORK/restore.txt")" -eq 8 || fail "Wrong number of restore entries"
    for name in $parts; do
        recorded=$(awk -v p="$name" '$1 == p { print; n++ } END { exit n != 1 }' "$WORK/restore.txt") || fail "Missing restore descriptor: $name"
        read -r pname oldsize newsize oldhash extra <<EOF
$recorded
EOF
        test "$pname" = "$name" && test -z "$extra" || fail "Bad restore descriptor: $name"
        case "$oldsize:$newsize" in *[!0-9:]*) fail "Invalid restore sizes: $name";; esac
        test "${#oldhash}" = 64 || fail "Invalid restore digest: $name"
        case "$oldhash" in *[!0-9a-f]*) fail "Invalid restore digest: $name";; esac
        current=$(size "$(device "$name")") || fail "Cannot measure restore target: $name"
        case "$name:$current" in "$name:$oldsize"|"vendor:$newsize"|"vendor_dlkm:$newsize") ;; *) fail "Restore size mismatch: $name";; esac
        test "$(zipsum "$ZIPFILE" "images/$name.img")" = "$oldhash" || fail "Corrupt restore entry: $name"
        printf '%s %s %s\n' "$name" "$oldsize" "$oldhash" >>"$WORK/targets"
    done
    option=$(choose "Восстановить 7 разделов? / 恢复 $slot 槽的七个分区？ / Restore seven original partitions on $slot?" \
        "恢复已校验备份 / Restore verified backup" "取消恢复 / Cancel restore") ||
        fail "恢复选择超时或无法读取按键 / Restore choice timed out or input unavailable"
    test "$option" = up || fail "已取消恢复 / Restore cancelled"
else
    mode=install
    route107() {
        case "$1" in
          00000000)
            test "${signed_header_required:-no}" = no || return 1
            test "${boot_slot:-}:$kernel_state:$kernel_verified" = "$slot:unlocked:orange" || return 1
            case "${vbmeta_state:-}:${prop_verified:-}" in :|unlocked:|:orange|unlocked:orange) ;; *) return 1;; esac
            route=verified ;;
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
    if test "$route" = verified; then
        ui "111: AVB 0x0 / Проверка системных разделов / Verify system and sign with a new key"
    elif test "$route" = signed; then
        ui "111: подпись vbmeta с флагом 0x1 / New signing key / 重新签名"
    else
        ui "111: сохраняем vbmeta $slot / Keep original vbmeta / 保留原验证配置"
    fi
    for name in $parts $fixed; do
        map "$name" || fail "Cannot map required partition $name$slot"
        path=$(device "$name")
        bytes=$(size "$path") || fail "Cannot measure $name$slot"
        printf '%s %s %s\n' "$name" "$bytes" "$path" >>"$WORK/partitions"
    done

    ui "Loading portable tools and checking the installed ROM..."
    # The bundled AArch64 runtime expands to about 160 MiB. Recovery /tmp is
    # commonly a small tmpfs, so extract the executable runtime onto userdata.
    runtime_parent=/data/local/tmp
    mkdir -p "$runtime_parent" || fail "Cannot prepare executable runtime storage"
    test -d "$runtime_parent" && test -w "$runtime_parent" ||
        fail "Executable runtime storage is unavailable: $runtime_parent"
    runtime_free_kib=$(df -Pk "$runtime_parent" 2>/dev/null | awk 'END {print $4}')
    case "$runtime_free_kib" in ''|*[!0-9]*) fail "Cannot measure free space for patch runtime";; esac
    test "$runtime_free_kib" -ge 262144 ||
        fail "At least 256 MiB free is required in /data/local/tmp for patch runtime"
    runtime_stage=$(mktemp -d "$runtime_parent/marble-runtime.XXXXXX") ||
        fail "Cannot create patch runtime directory on userdata"
    if ! unzip -q "$ZIPFILE" 'runtime/*' -d "$runtime_stage" >"$WORK/runtime-unzip.log" 2>&1; then
        while IFS= read -r line; do ui "$line"; done <"$WORK/runtime-unzip.log"
        fail "Cannot extract portable runtime to userdata"
    fi
    if ! unzip -q "$ZIPFILE" 'stage/*' -d "$WORK" >"$WORK/stage-unzip.log" 2>&1; then
        while IFS= read -r line; do ui "$line"; done <"$WORK/stage-unzip.log"
        fail "Cannot extract staging scripts"
    fi
    test "$(sum "$WORK/stage/avbtool.py")" = "1183d0d19467b24b064e59191e3040260ede45f2bacaa8aa44f47be460909bb5" || fail "Damaged installer: stage/avbtool.py"
    test "$(sum "$WORK/stage/compat.py")" = "d11b9b2d3c5808799cc52a23ab2b98497cf6fab8e6c4145169efe718844785a6" || fail "Damaged installer: stage/compat.py"
    test "$(sum "$WORK/stage/image_layout.py")" = "4564803ce464e6b29a81c1c52f76cb56c34031092000c5133c882545be14775c" || fail "Damaged installer: stage/image_layout.py"
    test "$(sum "$WORK/stage/module_deps.py")" = "66ecfa99df118379636689704c04dd9d7b12e43b96b939cd61af5c2c2ecbbf96" || fail "Damaged installer: stage/module_deps.py"
    test "$(sum "$WORK/stage/recipes.py")" = "55c827fdaa6a7d9611f810ac472d5df50600d23b3cf1bce6a3ae1678ba0bd05f" || fail "Damaged installer: stage/recipes.py"
    test "$(sum "$WORK/stage/stage.py")" = "__STAGE111__" || fail "Damaged installer: stage/stage.py"
    test "$(sum "$WORK/stage/standby.py")" = "1e3d71b7367ee6223f205bfa314a721b4093c19d418b8a70f090bf4d24e862e0" || fail "Damaged installer: stage/standby.py"
    test "$(sum "$WORK/stage/vendor_ext106.py")" = "21341ff661bb9c562d5b927a9b43daee8770d8fbb587f5880edeaa93798c4fa8" || fail "Damaged installer: stage/vendor_ext106.py"
    if ! unzip -q "$ZIPFILE" 'notices/*' -d "$WORK" >"$WORK/notices-unzip.log" 2>&1; then
        while IFS= read -r line; do ui "$line"; done <"$WORK/notices-unzip.log"
        fail "Cannot extract notices"
    fi
    test -s "$runtime_stage/runtime/bin/marble-python" ||
        fail "Portable Python runtime is missing after extraction"
    test -s "$runtime_stage/runtime/bin/mkfs.erofs" ||
        fail "EROFS runtime is missing after extraction"
    test -s "$runtime_stage/runtime/lib/ld-linux-aarch64.so.1" ||
        fail "Portable runtime loader is missing after extraction"
    ln -s "$runtime_stage/runtime" "$WORK/runtime" ||
        fail "Cannot link portable runtime into installer workspace"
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
    if ! staged_mode=$(marble-python "$WORK/stage/stage.py" "$ZIPFILE" inspect "$WORK/partitions" "$WORK" "$WORK" --inspect 2>"$WORK/inspect-error"); then
        while IFS= read -r line; do ui "$line"; done <"$WORK/inspect-error"
        fail "Cannot identify a supported installation path"
    fi
    case "$staged_mode" in
        full|overwrite-vendor) ;;
        *) fail "Unexpected installer inspection result";;
    esac
    ui "Выберите кнопками громкости / Select Rootless or Nova with volume keys / 音量键选择"
    option=$(choose "Выбор ядра / 选择 6.6.167 内核 / Select kernel" \
        "无 Root 版 / Rootless" "内置 KernelSU / Nova") ||
        fail "内核选择超时或无法读取按键 / Kernel choice timed out or input unavailable"
    case "$option" in
        up) variant=rootless; variant_label="无 Root 版 Rootless";;
        down) variant=nova; variant_label="Nova KernelSU";;
        *) fail "已取消安装 / Installation cancelled";;
    esac
    ui "已选择 / Selected: $variant_label"
    ui "GPU 上报 / GPU reporting: Adreno730v3 (SM7475)"
    option=$(choose "Создать ZIP отката? / 生成一键恢复 ZIP？ / Create a one-click restore ZIP?" \
        "备份并继续 / Back up and continue" "取消安装 / Cancel installation") ||
        fail "备份选择超时或无法读取按键 / Backup choice timed out or input unavailable"
    test "$option" = up || fail "未备份，取消安装 / Backup required, installation cancelled"
    case "$staged_mode" in
        overwrite|overwrite-vendor)
            dtbo_bytes=$(size "$(device dtbo)") || fail "Cannot measure DTBO for staging"
            required=$((1835008 + (dtbo_bytes + 1023) / 1024))
            staged_parts="vendor_dlkm dtbo vendor_boot boot recovery vbmeta"
            if test "$staged_mode" = overwrite-vendor; then
                vendor_bytes=$(size "$(device vendor)") || fail "Cannot measure vendor for the UFS update"
                required=$((required + (vendor_bytes + 1023) / 1024))
                staged_parts="vendor_dlkm vendor dtbo vendor_boot boot recovery vbmeta"
                ui "现场修补 UFS 待机配置 / Checking UFS standby and missing vendor libraries"
            fi
            ui "检测到已迁移的 6.6 槽位 / Detected a migrated 6.6 slot"
            ui "更新内核、全套模块与 DTBO / Kernel, modules and DTBO"
            ;;
        full)
            vendor_bytes=$(size "$(device vendor)") || fail "Cannot measure vendor for staging"
            required=$((1572864 + (vendor_bytes + 1023) / 1024))
            staged_parts="$parts"
            ;;
        *) fail "Unknown verified installation mode";;
    esac
    shared="$(readlink -f "$storage")"
    rw_data=no
    if test "$shared" = "$storage" && test -d "$storage" && test -w "$storage" &&
        awk '$5 == "/data" && $6 ~ /^rw([,]|$)/ { yes = 1 } END { exit !yes }' "$mountinfo"; then
        rw_data=yes
    fi
    test "$rw_data" = yes || fail "请先解密并以读写方式挂载 /data / Unlock and mount internal storage read/write"
    writable=$storage
    {
        backup_dir="$storage/MarbleKernelBackups"
        # Android's shared-storage service needs to traverse directories
        # created by Recovery, including ones left by older installers.
        test ! -L "$backup_dir" && (umask 077; mkdir -p "$backup_dir") &&
            chmod 0755 "$backup_dir" || fail "Cannot prepare shared backup directory"
        for name in $parts; do
            bytes=$(size "$(device "$name")") || fail "Cannot measure $name"
            required=$((required + (bytes + 1023) / 1024))
        done
    }
    free_storage=$(df -Pk "$writable" | awk 'END { print $4 }')
    test "${free_storage:-0}" -ge "$required" || fail "Need $required KiB of staging/backup space"
    storage_stage=$(mktemp -d "$writable/.marble-stage.XXXXXX") || fail "Cannot create image staging directory"
    if ! marble-python "$WORK/stage/stage.py" "$ZIPFILE" "$variant" "$WORK/partitions" "$storage_stage" "$WORK" --expect "$staged_mode" 2>&1 |
        while IFS= read -r line; do ui "$line"; done
    then
        fail "Staging or AVB verification failed for the current ROM"
    fi
    test "$(awk '{print $1}' "$WORK/targets" | tr '\n' ' ')" = "$staged_parts " ||
        fail "Unexpected verified partition plan"
    test "$(sum "$(device vbmeta)")" = "$source_root" || fail "AVB changed during staging"
    case "$route" in
        signed|verified)
            test ! -e "$WORK/preserve-vbmeta" || fail "Expected freshly signed migration"
            confirm107="Прошить 111 с новым ключом AVB?" ;;
        preserve)
            test -f "$WORK/preserve-vbmeta" && test "$(sum "$storage_stage/vbmeta.img")" = "$source_root" ||
                fail "Original vbmeta is not preserved"
            confirm107="Прошить 111 с сохранением vbmeta?" ;;
        *) fail "Invalid route";;
    esac
    ui "Marble 111 | $variant_label | $slot | AVB $route | $staged_mode"
    save_backup
    ui "Сохрани резервный ZIP вне телефона. Вниз — выход без прошивки."
    ui "Copy backup off device. Volume Down exits without writing."
    test "$route" != verified || ui "Новый ключ AVB может помешать загрузке / New AVB key may prevent boot"
    test "$route" != signed || ui "A new AVB root may prevent boot. Existing product tree is unverified."
    option=$(choose "$confirm107 / 确认刷入 $slot 槽的 $variant_label、驱动、DTBO 及 Skyward 0.6.1 AMD178B？ / Flash the verified kernel, drivers, DTBO and Skyward 0.6.1 AMD178B on $slot?" \
        "确认刷入 / Flash verified images" "取消刷入 / Cancel installation") ||
        fail "刷入选择超时或无法读取按键 / Flash choice timed out or input unavailable"
    case "$option" in
      up) ;;
      down) ui "Backup only. No partition images written."; exit 0;;
      *) fail "Invalid flash choice";;
    esac
fi

if test "$mode" = install; then
    test -f "$saved" && test ! -L "$saved" && test "$(sum "$saved")" = "$backup_sum" ||
        fail "Restore ZIP changed after confirmation"
fi
written_count=0
kept_count=0
written_bytes=0
snapshot_idle || fail "OTA snapshot state changed"
preserved_vbmeta=
if test "$mode" = restore; then
    old_root=$(awk '$1=="vbmeta" {print $3;n++} END{exit n!=1}' "$WORK/targets") || fail "No original vbmeta"
    new_root=$(awk '$1=="vbmeta" {print $3;n++} END{exit n!=1}' "$WORK/transition107.txt") || fail "No installed vbmeta"
    if test "$old_root" = "$new_root" && test "$(sum "$(device vbmeta)")" = "$old_root"; then
        preserved_vbmeta=$old_root
    fi
fi
if test "$mode" = install && test -f "$WORK/preserve-vbmeta"; then
    preserved_vbmeta=$(awk '$1 == "vbmeta" { print $3; n++ } END { exit n != 1 }' "$WORK/targets") ||
        fail "Missing unique vbmeta descriptor"
    test "${#preserved_vbmeta}" = 64 && test "$(sum "$(device vbmeta)")" = "$preserved_vbmeta" ||
        fail "Existing vbmeta changed after staging"
fi
for name in $parts; do
    if in_use "$(device "$name")"; then fail "$name$slot is in use before write"; fi
done
if test "$mode" = install; then
    while read -r checkpart checkbytes checksha; do
        test "$(sum "$storage_stage/$checkpart.img")" = "$checksha" || fail "Staged image changed: $checkpart"
    done <"$WORK/targets"
fi
check_fixed_sizes
test "$(awk '{print $1}' "$WORK/targets" | tr '\n' ' ')" = "$parts " || fail "Unexpected destination order"
seen_nodes=" "
while read -r part bytes sha; do
    output=$(device "$part")
    if logical "$part" && test "$(blockdev --getro "$output")" != 0; then
        lp unmap "$part$slot" >&2 && map "$part" || fail "Cannot remap $part"
    fi
    test "$(size "$output")" = "$bytes" || fail "Wrong size: $part"
    if test "$part" != vbmeta || test -z "$preserved_vbmeta"; then
        test "$(blockdev --getro "$output")" = 0 || fail "Read-only: $part"
    fi
    node=$(readlink -f "$output") || fail "Missing $part"
    case "$seen_nodes" in *" $node "*) fail "Duplicate destination $part";; esac
    seen_nodes="$seen_nodes$node "
    printf '%s\n' "$node" >"$WORK/checked-$part" || fail "Cannot record target: $part"
    if in_use "$output"; then fail "Busy destination: $part"; fi
    if test "$mode" = install; then
        before=$(awk -v p="$part" '$1==p{print $4;n++} END{exit n!=1}' "$WORK/restore.txt") || fail "Missing backup hash"
        test "$(sum "$output")" = "$before" || fail "Partition changed after backup: $part"
        test -f "$storage_stage/$part.img" && test ! -L "$storage_stage/$part.img" &&
            test "$(stat -c %s "$storage_stage/$part.img")" = "$bytes" || fail "Invalid staged image $part"
    fi
done <"$WORK/targets"
check_target110() {
    test "$(readlink -f "$output")" = "$(cat "$WORK/checked-$part")" || fail "Mapping changed: $part"
    test "$(size "$output")" = "$bytes" || fail "Size changed: $part"
    if in_use "$output"; then fail "Device now busy: $part"; fi
    if test "$part" != vbmeta || test -z "$preserved_vbmeta"; then
        test "$(blockdev --getro "$output")" = 0 || fail "Read-only destination $part"
    fi
}
snapshot_idle || fail "OTA snapshot changed before write"
current_slot=$(getprop ro.boot.slot_suffix)
case "$(getprop ro.boot.slot)" in
    a) fallback_slot=_a ;;
    b) fallback_slot=_b ;;
    *) fallback_slot= ;;
esac
test "${current_slot:-$fallback_slot}" = "$slot" || fail "Current slot changed"
test -z "$fallback_slot" || test "$fallback_slot" = "$slot" || fail "Conflicting slot properties"
while read -r part bytes sha; do
    output=$(device "$part")
    check_target110
done <"$WORK/targets"
while read -r part bytes sha; do
    output=$(device "$part")
    test "$(size "$output")" = "$bytes" || fail "Wrong target size for $part"
    if test "$part" = vbmeta && test -n "$preserved_vbmeta"; then
        test "$(sum "$output")" = "$preserved_vbmeta" || fail "Existing vbmeta changed during installation"
        kept_count=$((kept_count + 1))
        ui "Leaving verified vbmeta unchanged: $part$slot"
        continue
    fi
    check_target110
    case "$part" in
        boot|dtbo|vendor_boot|recovery|vendor|vendor_dlkm)
            actual=$(sum "$output") || fail "Cannot read $part"
            if test "$actual" = "$sha"; then
                kept_count=$((kept_count + 1))
                ui "Already matches SHA-256, keeping $part$slot"
                continue
            fi
            if test "$mode" = install; then
                before=$(awk -v p="$part" '$1==p{print $4;n++} END{exit n!=1}' "$WORK/restore.txt") || fail "Backup digest missing"
                test "$actual" = "$before" || fail "Source changed: $part"
            fi ;;
    esac
    if test "$mode" = install; then
        test "$(sum "$storage_stage/$part.img")" = "$sha" || fail "Staged bytes changed: $part"
    fi
    check_target110
    ui "Writing and verifying $part$slot..."
    started=yes
    if test "$mode" = install; then
        dd if="$storage_stage/$part.img" of="$output" bs=1048576 >&2 || fail "Write failed: $part"
    else
        unzip -p "$ZIPFILE" "images/$part.img" | dd of="$output" bs=1048576 >&2 || fail "Restore failed: $part"
    fi
    sync && test "$(sum "$output")" = "$sha" || fail "Readback mismatch: $part"
    written_count=$((written_count + 1))
    written_bytes=$((written_bytes + bytes))
done <"$WORK/targets"
ui "Marble 111 | $slot | written: $written_count ($((written_bytes / 1048576)) MiB) | unchanged: $kept_count"
ui "Complete. All written partitions passed readback. Slot unchanged."
exit 0


