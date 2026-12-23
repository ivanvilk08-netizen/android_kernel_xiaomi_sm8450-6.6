#!/usr/bin/env python3
"""Build a fail-closed, adaptive Marble ROM-port ZIP from the audited Full Fix package."""
# r5.4.4: keep recovery-compatible EROFS and move the large runtime off /tmp.
import argparse
import ast
import hashlib
import io
import json
import pathlib
import struct
import tempfile
import zipfile

SOURCE_SHA256 = "bbe2d03796895841f2c9d78d073940e39c062d962c65aee2e3d89385927d2262"
STAGE_SHA256 = "702dc60f616fea6cf250294b5ba68b630cc39e6356df71eadb7a9fbe3bdc1522"
BASELINE = {
    "install.sh": "4c767d0cc62cb0496e761e77e4e11a4c38e37cb39ac34c7e6a750cacda23ca7a",
    "META-INF/com/google/android/update-binary": "973a562556e91b9c07b055c2c2ad365ed1bcd6af899dd9fbb17767541e424cdb",
    "META-INF/com/google/android/updater-script": "aadb4a21a91cf06e84560ceb7ee115f76f412747cb0bbb418e5cab51c6956aa6",
    "LICENSE.AnyKernel3": "df6f65da47d459fdf2a2ef0eadb34f37d838befc91352b64a84f35507bea95cd",
    "tools/zipstore": "a9873ec0e1e648f1e7102ed4dd0d8b4a0dda8c4b17297fde793ef660e72992d2",
    "tools/lptools": "28f288a0312fecbab4422d3d425d9c973591f92400036a19d9536f7f22299d67",
    "tools/marble-tool": "1c9e39aec94e1de645882df309d2c7af14f7c3b83b6469d69ec1a663f1a3ee15",
    "tools/busybox": "c2f279d1d5640a0f327890d41cad594c0f059f3fed3f96dd72fdcc4f5e18ec02",
    "stage/recipes.py": "569727734da4a6d05b7e91e0d477de9a8c64ad696533887caa9c8677dfb8e7a9",
    "stage/image_layout.py": "4564803ce464e6b29a81c1c52f76cb56c34031092000c5133c882545be14775c",
    "stage/avbtool.py": "1183d0d19467b24b064e59191e3040260ede45f2bacaa8aa44f47be460909bb5",
    "stage/standby.py": "1e3d71b7367ee6223f205bfa314a721b4093c19d418b8a70f090bf4d24e862e0",
    "stage/compat.py": "d11b9b2d3c5808799cc52a23ab2b98497cf6fab8e6c4145169efe718844785a6",
    "stage/module_deps.py": "66ecfa99df118379636689704c04dd9d7b12e43b96b939cd61af5c2c2ecbbf96",
    "recovery/skyward-v4": "726f0cbf6c30bf144968c5fc0ff4a9c54c9085b6597e99cda23af165a12f5ad5",
    "recovery/skyward-avb-footer": "0173aadedb6073e1ecd4aa2a115b48b5c312799293c81360f95977bb762ade3d",
}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def patch_installer(data):
    actual = sha(data)
    expected = BASELINE["install.sh"]
    if actual != expected:
        raise SystemExit(f"Unexpected install.sh baseline: {actual}")
    text = data.decode("utf-8")
    old = 'test "$(size "$physical/super")" = 9663676416 || fail "Unexpected Marble super layout"'
    new = '''super_size=$(size "$physical/super") || fail "Cannot inspect physical super"
case "$super_size" in ''|0|*[!0-9]*) fail "Invalid physical super size";; esac
# Accept variable Marble super capacities, but validate LP metadata and
# retain the independent per-partition size, mapping, resize and readback guards.
test "$super_size" -ge 8589934592 && test "$super_size" -le 17179869184 ||
    fail "Unsupported Marble super capacity"
lp free >/dev/null 2>&1 || fail "Cannot read dynamic partition metadata"'''
    if text.count(old) != 1:
        raise SystemExit("super geometry guard anchor changed")
    text = text.replace(old, new, 1)
    cleanup_old = '''    if test -n "$storage_stage"; then rm -rf -- "$storage_stage"; fi'''
    cleanup_new = '''    if test -n "$storage_stage"; then rm -rf -- "$storage_stage"; fi
    # The 168 MiB portable runtime lives on userdata, not recovery's small /tmp tmpfs.
    if test -n "${runtime_stage:-}"; then rm -rf -- "$runtime_stage"; fi'''
    if text.count(cleanup_old) != 1:
        raise SystemExit("cleanup anchor changed")
    text = text.replace(cleanup_old, cleanup_new, 1)

    old_extract = '''    unzip -q "$ZIPFILE" 'runtime/*' 'stage/*' 'notices/*' -d "$WORK" || fail "Cannot extract patch runtime"'''
    new_extract = r'''    # The bundled AArch64 runtime expands to about 160 MiB. Recovery /tmp is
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
        fail "Cannot link portable runtime into installer workspace"'''
    if text.count(old_extract) != 1:
        raise SystemExit("patch runtime extraction anchor changed")
    text = text.replace(old_extract, new_extract, 1)

    marker = "save_backup() {"
    helpers = r'''report_mapping_state() {
    name=$1
    dev=$(device "$name")
    resolved=$(readlink -f "$dev" 2>/dev/null) || {
        ui "Mapping diagnostic: cannot resolve $dev"
        return 0
    }
    sys="/sys/class/block/${resolved##*/}"
    devno=$(cat "$sys/dev" 2>/dev/null)
    ui "Mapping diagnostic: $name$slot path=$resolved dev=$devno"
    if test -n "$devno"; then
        awk -v key="$devno" '$3 == key { print "mount: " $5 " (" $0 ")" }' "$mountinfo" |
            while IFS= read -r line; do ui "$line"; done
    fi
    for held in "$sys"/holders/*; do
        test -e "$held" || continue
        holder=${held##*/}
        holder_name=$(cat "/sys/class/block/$holder/dm/name" 2>/dev/null)
        ui "Active holder: ${holder_name:-$holder}"
    done
    if command -v dmsetup >/dev/null 2>&1; then
        dmsetup info -c --noheadings -o name,open "$resolved" 2>&1 |
            while IFS= read -r line; do ui "dmsetup: $line"; done
    fi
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
    report_mapping_state "$name"
    return 1
}
vendor_original_size=
vendor_pre_hash=
undo_vendor_shrink() {
    test "$mode" = install || return 1
    test -n "$vendor_original_size" || return 0
    map vendor || return 1
    observed=$(size "$(device vendor)") || return 1
    if test "$observed" -eq "$vendor_original_size"; then
        test "$(sum "$(device vendor)")" = "$vendor_pre_hash"
        return
    fi
    test "$observed" -lt "$vendor_original_size" || return 1
    in_use "$(device vendor)" && return 1
    unmap_partition_safely vendor || return 1
    lp resize "vendor$slot" "$vendor_original_size" >&2 || { map vendor; return 1; }
    map vendor || return 1
    test "$(size "$(device vendor)")" = "$vendor_original_size" || return 1
    unzip -p "$saved" images/vendor.img | dd of="$(device vendor)" bs=1048576 >&2 || return 1
    sync && test "$(sum "$(device vendor)")" = "$vendor_pre_hash"
}
resize_vendor() {
    current=$(size "$(device vendor)") || fail "Cannot inspect current vendor size"
    case "$current" in ''|0|*[!0-9]*) fail "Invalid current vendor size";; esac
    test "$want_vendor" -gt 0 && test "$((want_vendor % 4096))" = 0 ||
        fail "Invalid target vendor size"
    if test "$mode" = install; then
        case "$staged_mode" in
            overwrite-vendor|full) ;;
            *) test "$want_vendor" = "$current" || fail "Unexpected vendor resize outside a verified donor mode"
               return 0 ;;
        esac
        actual=$(stat -c %s "$storage_stage/vendor.img") || fail "Cannot measure staged vendor"
        test "$actual" = "$want_vendor" || fail "Staged vendor length mismatch"
        if test "$want_vendor" -eq "$current"; then return 0; fi
        test "$want_vendor" -lt "$current" || fail "Vendor donor must not grow"
        test -n "$saved" || fail "Verified backup required before vendor shrink"
        vendor_pre_hash=$(awk '$1 == "vendor" {print $4}' "$WORK/restore.txt")
        test "$(printf %s "$vendor_pre_hash" | wc -c)" -eq 64 &&
            test "$(sum "$(device vendor)")" = "$vendor_pre_hash" ||
            fail "vendor changed since backup"
        vendor_original_size=$current
        ui "vendor$slot current=$current target=$want_vendor reclaim=$((current-want_vendor)) bytes"
        lp free 2>&1 | while IFS= read -r line; do ui "super: $line"; done
    elif test "$mode" = restore; then
        if test "$want_vendor" -eq "$current"; then return 0; fi
        test "$want_vendor" -gt "$current" || fail "Unexpected vendor restore size"
    else
        fail "Unexpected vendor resize mode"
    fi
    ui "Resizing vendor$slot: $current -> $want_vendor"
    if ! unmap_partition_safely vendor; then
        map vendor || fail "Cannot re-map vendor after unmap failure"
        fail "Cannot unmap vendor safely; inspect mapping diagnostics above"
    fi
    started=yes
    if lp resize "vendor$slot" "$want_vendor" >"$WORK/vendor-resize.log" 2>&1 &&
        map vendor && test "$(size "$(device vendor)")" = "$want_vendor"; then
        return 0
    fi
    while IFS= read -r line; do ui "$line"; done <"$WORK/vendor-resize.log"
    if test "$mode" = install && undo_vendor_shrink; then
        started=no
        fail "Cannot shrink vendor safely; no partition images written"
    fi
    fail "Cannot resize vendor; restore the verified backup in Recovery"
}

'''
    if text.count(marker) != 1:
        raise SystemExit("vendor resize helper insertion point changed")
    text = text.replace(marker, helpers + marker, 1)
    # Use the same checked unmap path for vendor_dlkm and vendor rollback.
    text = text.replace(
        'lp unmap "vendor_dlkm$slot" >&2 || return 1',
        'unmap_partition_safely vendor_dlkm || return 1')
    text = text.replace(
        'if ! lp unmap "vendor_dlkm$slot" >&2; then',
        'if ! unmap_partition_safely vendor_dlkm; then')
    old_restore = '''        case "$name:$current" in "$name:$oldsize"|"vendor_dlkm:$newsize") ;; *) fail "Restore size mismatch: $name";; esac'''
    new_restore = '''        case "$name:$current" in "$name:$oldsize"|"vendor:$newsize"|"vendor_dlkm:$newsize") ;; *) fail "Restore size mismatch: $name";; esac'''
    if text.count(old_restore) != 1:
        raise SystemExit("restore size validation anchor changed")
    text = text.replace(old_restore, new_restore, 1)
    old_failure = '''    if test "$mode" = install && undo_growth; then
        ui "原容量与摘要已核验 / Original vendor_dlkm size and SHA-256 verified"
        ui "Restore ZIP: $saved"
        started=no
        fail "Cannot resize vendor_dlkm; no partition images written"
    fi'''
    new_failure = '''    if test "$mode" = install && undo_growth; then
        if undo_vendor_shrink; then
            ui "Original vendor and vendor_dlkm sizes and SHA-256 values verified"
            ui "Restore ZIP: $saved"
            started=no
            fail "Cannot resize vendor_dlkm; no partition images written"
        fi
        fail "vendor_dlkm resize failed and vendor rollback was incomplete; use the verified Restore ZIP"
    fi'''
    if text.count(old_failure) != 1:
        raise SystemExit("vendor_dlkm rollback anchor changed")
    text = text.replace(old_failure, new_failure, 1)
    old_resize_call = '''want=$(awk '$1 == "vendor_dlkm" { print $2 }' "$WORK/targets")
case "$want" in ''|*[!0-9]*) fail "Invalid vendor_dlkm size";; esac'''
    new_resize_call = '''want=$(awk '$1 == "vendor_dlkm" { print $2 }' "$WORK/targets")
want_vendor=$(awk '$1 == "vendor" { print $2 }' "$WORK/targets")
case "$want" in ''|*[!0-9]*) fail "Invalid vendor_dlkm size";; esac
case "$want_vendor" in ''|*[!0-9]*) fail "Invalid vendor size";; esac'''
    if text.count(old_resize_call) != 1:
        raise SystemExit("target-size extraction anchor changed")
    text = text.replace(old_resize_call, new_resize_call, 1)
    if text.count("resize_dlkm\nwhile read -r part bytes sha; do") != 1:
        raise SystemExit("resize call-order anchor changed")
    text = text.replace("resize_dlkm\nwhile read -r part bytes sha; do",
                        '''if test "$mode" = install; then
    resize_vendor
    resize_dlkm
else
    resize_dlkm
    resize_vendor
fi
while read -r part bytes sha; do''', 1)
    return text.encode("utf-8")

def patch_recipes(data):
    actual = sha(data)
    expected = BASELINE["stage/recipes.py"]
    if actual != expected:
        raise SystemExit("Unexpected recipes.py baseline: " + actual)
    text = data.decode("utf-8")
    old = '''    args = [mkfs, "--quiet", "--tar=f", ("-zlz4hc,9" if partition == "vendor_dlkm" else "-zlz4hc,level=12"), "-T", "1230768000",
            "--mkfs-time", "--preserve-mtime", f"--mount-point=/{partition}", output, "/proc/self/fd/0"]'''
    new = '''    args = [mkfs, "--quiet", "--tar=f", "-zlz4hc,level=12"]
    if partition == "vendor_dlkm":
        # Match the previously recovery-mountable r4 EROFS profile:
        # 64 KiB physical clusters, with no optional fragments/dedupe features.
        # Keep the real-image mount and full module inventory check before
        # any partition write; mount failure remains a hard, no-write failure.
        args += ["-C65536"]
    args += ["-T", "1230768000", "--mkfs-time", "--preserve-mtime",
             f"--mount-point=/{partition}", output, "/proc/self/fd/0"]'''
    if text.count(old) != 1:
        raise SystemExit("vendor_dlkm EROFS compressor anchor changed")
    text = text.replace(old, new, 1)
    compile(text, "stage/recipes.py", "exec")
    if ('"-C65536"' not in text or '"-Efragments,dedupe"' in text
            or '"-Eall-fragments,dedupe"' in text or '"-zlz4hc,9"' in text):
        raise SystemExit("vendor_dlkm recovery-compatible compression policy regression")
    return text.encode("utf-8")

def patch_stage(data):
    actual = sha(data)
    if actual != STAGE_SHA256:
        raise SystemExit(f"Unexpected stage.py baseline: {actual}")
    text = data.decode("utf-8")

    old_detect = '''    if count == 1 and trees == 1 and page in (2048, 4096):
        prefix = "profiles/" + ("hypert-os406-marble" if page == 2048 else "os2-215-marble") + "/"
    elif (count, trees) in ((44, 14), (9, 4)) and page == 4096:
        prefix = ""
    else:
        raise ValueError("Incompatible DTBO and vendor_boot layout")
'''
    new_detect = '''    if not 1 <= trees <= 128:
        raise ValueError("Invalid Marble vendor_boot DTB tree count")
    if page not in (512, 1024, 2048, 4096, 8192, 16384, 32768, 65536):
        raise ValueError("Unsupported DTBO page size")
    if count == 1 and trees == 1 and page in (2048, 4096):
        prefix = "profiles/" + ("hypert-os406-marble" if page == 2048 else "os2-215-marble") + "/"
    else:
        # Unknown ROM ports keep their own DTBO and vendor_boot DTB.
        prefix = ""
'''
    if text.count(old_detect) != 1:
        raise SystemExit("detect() layout anchor changed")
    text = text.replace(old_detect, new_detect, 1)

    old_early = '''    if not prefix:
        return
'''
    if text.count(old_early) != 1:
        raise SystemExit("profile helper anchor changed")
    text = text.replace(old_early, '''    if not prefix:
        return ""
''', 1)

    old_match = '''    if actual_dtbo not in accepted_dtbo:
        raise ValueError("Installed DTBO does not match the selected ROM profile")

    accepted_vendor_boot_dtbs = {
        profile["vendor_boot_dtb_sha256"],
        target_dtb_hash,
    }
    if input_dtb not in accepted_vendor_boot_dtbs:
        raise ValueError("Installed vendor_boot DTB does not match the selected ROM profile")
'''
    new_match = '''    if actual_dtbo not in accepted_dtbo:
        # Never apply a different ROM's overlay. Use generic mode and retain
        # the currently installed DTBO and vendor_boot DTB.
        return ""

    accepted_vendor_boot_dtbs = {
        profile["vendor_boot_dtb_sha256"],
        target_dtb_hash,
    }
    if input_dtb not in accepted_vendor_boot_dtbs:
        return ""
    return prefix
'''
    if text.count(old_match) != 1:
        raise SystemExit("profile matching anchor changed")
    text = text.replace(old_match, new_match, 1)

    helper_anchor = '''def check_installed_rom(source, limits, config, profile=None, *, overwrite=False):
'''
    helper_code = '''def avb_verification_disabled(flags):
    """AVB flag 0x2 disables verification and descriptor processing."""
    return bool(flags & 0x2)


def prepare_dtbo_payload(source, archive, prefix, config, profile, old_desc, hdr, limits, output):
    """Use an exact ROM profile or retain the installed DTBO payload."""
    if not prefix:
        descriptor = only_hash(old_desc, "dtbo")
        if hdr.flags != 3:
            guard_old_image(source["dtbo"], descriptor)
        if not 0 < descriptor.image_size <= limits["dtbo"]:
            raise ValueError("Invalid installed DTBO AVB image size")
        with source["dtbo"].open("rb") as stream:
            payload = stream.read(descriptor.image_size)
        if len(payload) != descriptor.image_size:
            raise ValueError("Installed DTBO payload is truncated")
        output.write_bytes(payload)
        print("Generic Marble port: preserving installed DTBO and vendor_boot DTB.", flush=True)
        return

    member = prefix + "dtbo"
    copy_member(archive, member, output)
    if hashlib.sha256(output.read_bytes()).hexdigest() != config["dtbo_files"][member]:
        raise ValueError("DTBO digest mismatch")
    if hashlib.sha256(output.read_bytes()).hexdigest() != profile["trees"]["dtbo"]:
        raise ValueError("Corrupt profile DTBO")


'''
    if text.count(helper_anchor) != 1:
        raise SystemExit("stage helper insertion point changed")
    text = text.replace(helper_anchor, helper_code + helper_anchor, 1)

    old_disabled = '''    already_disabled = config.get("preserve_disabled_avb") is True and hdr.flags == 3'''
    new_disabled = '''    already_disabled = config.get("preserve_disabled_avb") is True and avb_verification_disabled(hdr.flags)'''
    if text.count(old_disabled) != 2:
        raise SystemExit("AVB disabled-state anchors changed")
    text = text.replace(old_disabled, new_disabled)

    old_flags = '''        if header.flags not in ((0, 3) if already_disabled else (0,)) or header.public_key_metadata_size:'''
    new_flags = '''        if header.flags not in ((0, 2, 3) if already_disabled else (0,)) or header.public_key_metadata_size:'''
    if text.count(old_flags) != 1:
        raise SystemExit("AVB header-flags policy anchor changed")
    text = text.replace(old_flags, new_flags, 1)

    old_preserve = '''        if original[:4] != b"AVB0" or struct.unpack_from(">I", original, 120)[0] != 3:'''
    new_preserve = '''        original_flags = struct.unpack_from(">I", original, 120)[0] if original[:4] == b"AVB0" else -1
        if original_flags != hdr.flags or not avb_verification_disabled(original_flags):'''
    if text.count(old_preserve) != 1:
        raise SystemExit("Preserved vbmeta flag check anchor changed")
    text = text.replace(old_preserve, new_preserve, 1)

    old_call = '''    overwrite, prefix, input_dtb = detect(source, limits)
    validate_profile_source(source, archive, prefix, input_dtb)
    mode = install_mode(overwrite, source, private)
'''
    new_call = '''    overwrite, prefix, input_dtb = detect(source, limits)
    prefix = validate_profile_source(source, archive, prefix, input_dtb)
    mode = install_mode(overwrite, source, private)
'''
    if text.count(old_call) != 1:
        raise SystemExit("stage() profile call anchor changed")
    text = text.replace(old_call, new_call, 1)

    old_dtbo = '''    exact = not prefix and limits["dtbo"] == 25165824
    member = prefix + "dtbo" if prefix else ("hardware/HyperT.img" if exact else "hardware/dtbo")
    copy_member(archive, member, target("dtbo"))
    if hashlib.sha256(target("dtbo").read_bytes()).hexdigest() != config["dtbo_files"][member]:
        raise ValueError("DTBO digest mismatch")
    if profile and hashlib.sha256(target("dtbo").read_bytes()).hexdigest() != profile["trees"]["dtbo"]:
        raise ValueError("Corrupt profile DTBO")
    if exact:
        with target("dtbo").open("rb") as f:
            if digest(f, limits["dtbo"]).hex() != "534314b025c7c039e57fc90307218a09e53a32d36bbcb47f964f6c06c8cdfca8":
                raise ValueError("HyperT DTBO mismatch")
        avb("verify_image", "--image", target("dtbo"))
'''
    new_dtbo = '''    prepare_dtbo_payload(source, archive, prefix, config, profile, old_desc, hdr,
                         limits, target("dtbo"))
'''
    if text.count(old_dtbo) != 1:
        raise SystemExit("DTBO staging block changed")
    text = text.replace(old_dtbo, new_dtbo, 1)

    old_changed = '''    changed = {name: only_hash(avb_info(target(name))[1], name) if name == "dtbo" and exact else sign_image(target(name), name, only_hash(old_desc, name), limits[name],
                                use_hash_footer=(replace_module_sets or profile is not None) and
                                                hdr.flags == 3 and name == "vendor")
               for name in image_parts}
'''
    new_changed = '''    changed = {name: sign_image(target(name), name, only_hash(old_desc, name), limits[name],
                                use_hash_footer=(replace_module_sets or profile is not None) and
                                                hdr.flags == 3 and name == "vendor")
               for name in image_parts}
'''
    if text.count(old_changed) != 1:
        raise SystemExit("AVB changed-image block changed")
    text = text.replace(old_changed, new_changed, 1)

    old_inspect = '''            result, prefix, input_dtb = detect(source, limits)
            validate_profile_source(source, archive, prefix, input_dtb)
            print(install_mode(result, source, args.private))
'''
    new_inspect = '''            result, prefix, input_dtb = detect(source, limits)
            prefix = validate_profile_source(source, archive, prefix, input_dtb)
            print(install_mode(result, source, args.private))
'''
    if text.count(old_inspect) != 1:
        raise SystemExit("--inspect profile call anchor changed")
    text = text.replace(old_inspect, new_inspect, 1)

    old_mode = '''def install_mode(overwrite, source, work):
    if not overwrite:
        return "full"
    with mounted(source["vendor"], work) as base:
        return "overwrite-vendor" if standby.updates(base) else "overwrite"
'''
    new_mode = '''def install_mode(overwrite, source, work):
    if not overwrite:
        return "full"
    # Validate that installed vendor is mountable before selecting the donor path.
    with mounted(source["vendor"], work):
        pass
    return "overwrite-vendor"
'''
    if text.count(old_mode) != 1:
        raise SystemExit("install_mode anchor changed")
    text = text.replace(old_mode, new_mode, 1)
    helper_anchor = '''def stage(archive, config, spec, output, private, variant, hardware_root=Path("/proc/device-tree"), *, expected_mode=None):
'''
    helper = '''def minimum_hash_partition_size(image_size, limit, descriptor):
    """Smallest 1 MiB LP extent that fits EROFS plus an AVB hash footer."""
    extent = 1 << 20
    low = ((image_size + extent - 1) // extent) * extent
    high = (limit // extent) * extent
    if low > high:
        raise ValueError("Rebuilt vendor EROFS exceeds its current partition")
    while low < high:
        middle = ((low + high) // (2 * extent)) * extent
        middle = max(low, middle)
        maximum = int(avb("add_hash_footer", "--calc_max_image_size",
                          "--partition_size", middle, "--partition_name", "vendor",
                          "--hash_algorithm", descriptor.hash_algorithm))
        if maximum >= image_size:
            high = middle
        else:
            low = middle + extent
    maximum = int(avb("add_hash_footer", "--calc_max_image_size",
                      "--partition_size", low, "--partition_name", "vendor",
                      "--hash_algorithm", descriptor.hash_algorithm))
    if maximum < image_size:
        raise ValueError("No AVB-safe vendor partition size fits the rebuilt filesystem")
    return low


def vendor_donor_size(image_size, current_limit, dlkm_growth, descriptor):
    minimum = minimum_hash_partition_size(image_size, current_limit, descriptor)
    if dlkm_growth <= 0:
        return current_limit
    extent = 1 << 20
    reclaim = ((dlkm_growth + extent - 1) // extent) * extent
    return max(minimum, current_limit - reclaim)


'''
    if text.count(helper_anchor) != 1:
        raise SystemExit("stage() helper insertion point changed")
    text = text.replace(helper_anchor, helper + helper_anchor, 1)
    vendor_anchor = '''                recipes.fs_stage(components, base, actions, output, "mkfs.erofs", "vendor",
                                 target("vendor"), local_updates=local)
        with mounted(source["vendor_dlkm"], output) as base:
'''
    vendor_new = '''                recipes.fs_stage(components, base, actions, output, "mkfs.erofs", "vendor",
                                 target("vendor"), local_updates=local)
        if mode in ("overwrite-vendor", "full"):
            if not avb_verification_disabled(hdr.flags) or not replace_module_sets:
                raise ValueError("Vendor space reclamation requires the verified AVB-disabled module-replacement path")
            vendor_raw = target("vendor").stat().st_size
            vendor_original = limits["vendor"]
            vendor_descriptor = only_hash(old_desc, "vendor")
        with mounted(source["vendor_dlkm"], output) as base:
'''
    if text.count(vendor_anchor) != 1:
        raise SystemExit("vendor filesystem staging anchor changed")
    text = text.replace(vendor_anchor, vendor_new, 1)
    old_dlkm_end = '''    if limits["vendor_dlkm"] > config["dlkm_max"]:
        raise ValueError("Rebuilt vendor_dlkm exceeds this package's verified capacity")
    print(f'vendor_dlkm EROFS={raw_length} current={original_dlkm_limit} staged={limits["vendor_dlkm"]}', flush=True)'''
    new_dlkm_end = '''    if limits["vendor_dlkm"] > config["dlkm_max"]:
        raise ValueError("Rebuilt vendor_dlkm exceeds this package's verified capacity")
    if mode in ("overwrite-vendor", "full"):
        dlkm_growth = max(0, limits["vendor_dlkm"] - original_dlkm_limit)
        vendor_target = vendor_donor_size(vendor_raw, vendor_original, dlkm_growth, vendor_descriptor)
        limits["vendor"] = vendor_target
        print(f"vendor EROFS={vendor_raw} current={vendor_original} staged={vendor_target} reclaimed={vendor_original-vendor_target} dlkm_extra={dlkm_growth}", flush=True)
    print(f'vendor_dlkm EROFS={raw_length} current={original_dlkm_limit} staged={limits["vendor_dlkm"]}', flush=True)'''
    if text.count(old_dlkm_end) != 1:
        raise SystemExit("DLKM capacity completion anchor changed")
    text = text.replace(old_dlkm_end, new_dlkm_end, 1)

    compile(text, "stage/stage.py", "exec")
    return text.encode("utf-8")

def extract_function(source, name):
    tree = ast.parse(source.decode("utf-8") if isinstance(source, bytes) else source)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise SystemExit(f"Missing function {name}")

def test_runtime_helpers(stage_bytes, source_zip):
    policy_node = extract_function(stage_bytes, "avb_verification_disabled")
    policy_ns = {}
    exec(compile(ast.Module(body=[policy_node], type_ignores=[]), "<avb-policy-test>", "exec"), policy_ns)
    policy = policy_ns["avb_verification_disabled"]
    for flags, expected in ((0, False), (1, False), (2, True), (3, True)):
        if policy(flags) is not expected:
            raise SystemExit(f"AVB verification-disabled policy failed for flags={flags:#x}")
    if "if already_disabled or name not in FIXED or name == \"vbmeta_system\":" not in stage_bytes.decode("utf-8"):
        raise SystemExit("Disabled-verification fixed-partition extent guard changed")
    # The exact two existing profiles still resolve, but a mismatched ROM
    # falls back to local DTBO/DTB preservation instead of receiving them.
    ns = {"json": json, "hashlib": hashlib, "struct": struct}
    node = extract_function(stage_bytes, "validate_profile_source")
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<profile-test>", "exec"), ns)
    validate = ns["validate_profile_source"]

    with tempfile.TemporaryDirectory() as td:
        dtbo_path = pathlib.Path(td) / "dtbo"
        prefix = "profiles/hypert-os406-marble/"
        profile = json.loads(source_zip.read(prefix + "profile.json"))
        target_dtbo = source_zip.read(prefix + "dtbo")
        target_dtb = source_zip.read(prefix + "dtb")
        class Archive:
            def read(self, name):
                return source_zip.read(name)
        dtbo_path.write_bytes(target_dtbo)
        accepted = validate({"dtbo": dtbo_path}, Archive(), prefix, sha(target_dtb))
        if accepted != prefix:
            raise SystemExit("Exact HyperT profile no longer resolves")
        dtbo_path.write_bytes(source_zip.read("hardware/dtbo"))
        fallback = validate({"dtbo": dtbo_path}, Archive(), prefix, sha(b"other-port-dtb"))
        if fallback != "":
            raise SystemExit("Mismatched port profile did not fall back to generic mode")

    # Generic mode copies only the installed DTBO's AVB payload; exact profile
    # mode continues to use the packaged, digest-pinned DTBO.
    helper_ns = {"hashlib": hashlib, "print": lambda *a, **k: None}
    class Descriptor:
        image_size = 96
    class Header:
        flags = 0
    helper_ns.update({
        "only_hash": lambda descs, name: Descriptor(),
        "guard_old_image": lambda path, descriptor: None,
        "copy_member": lambda archive, member, output: output.write_bytes(archive.read(member)),
    })
    node = extract_function(stage_bytes, "prepare_dtbo_payload")
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<dtbo-test>", "exec"), helper_ns)
    prepare = helper_ns["prepare_dtbo_payload"]
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        original = root / "installed-dtbo"
        output = root / "staged-dtbo"
        original.write_bytes(b"D" * 96 + b"old-avb-footer")
        prepare({"dtbo": original}, None, "", {}, None, [], Header(),
                {"dtbo": 4096}, output)
        if output.read_bytes() != b"D" * 96:
            raise SystemExit("Generic mode did not preserve the installed DTBO payload")
        class ProfileArchive:
            def read(self, name):
                return b"P" * 64
        packaged = b"P" * 64
        profile = {"trees": {"dtbo": sha(packaged)}}
        config = {"dtbo_files": {"profiles/test/dtbo": sha(packaged)}}
        prepare({}, ProfileArchive(), "profiles/test/", config, profile, [], Header(),
                {"dtbo": 4096}, output)
        if output.read_bytes() != packaged:
            raise SystemExit("Exact profile DTBO path changed")

    # Test AVB/LP donor-size search with deterministic metadata overhead.
    size_node = extract_function(stage_bytes, "minimum_hash_partition_size")
    class TestDescriptor:
        hash_algorithm = "sha256"
    def fake_avb(*args):
        partition_size = int(args[args.index("--partition_size") + 1])
        return str(partition_size - 8192)
    size_ns = {"avb": fake_avb}
    exec(compile(ast.Module(body=[size_node], type_ignores=[]), "<vendor-size-test>", "exec"), size_ns)
    if size_ns["minimum_hash_partition_size"](3 * (1 << 20), 16 * (1 << 20), TestDescriptor()) != 4 * (1 << 20):
        raise SystemExit("Minimum AVB-safe vendor LP extent calculation failed")
    donor_node = extract_function(stage_bytes, "vendor_donor_size")
    exec(compile(ast.Module(body=[donor_node], type_ignores=[]), "<vendor-donor-test>", "exec"), size_ns)
    if size_ns["vendor_donor_size"](3 * (1 << 20), 16 * (1 << 20), 2 * (1 << 20), TestDescriptor()) != 14 * (1 << 20):
        raise SystemExit("Vendor donor did not reclaim only the rounded DLKM shortfall")
    if size_ns["vendor_donor_size"](3 * (1 << 20), 16 * (1 << 20), 0, TestDescriptor()) != 16 * (1 << 20):
        raise SystemExit("Vendor was shrunk when DLKM already fit")
    staged_source = stage_bytes.decode("utf-8")
    if 'return "overwrite-vendor"' not in staged_source:
        raise SystemExit("Universal overwrite no longer stages vendor as an LP donor")
    if 'if mode in ("overwrite-vendor", "full"):' not in staged_source:
        raise SystemExit("Full 5.10-to-6.6 install does not stage vendor as a verified LP donor")
    # Exercise a valid multi-overlay DTBO layout that was previously rejected.
    compat_src = source_zip.read("stage/compat.py").decode("utf-8")
    ctree = ast.parse(compat_src)
    cfuncs = [n for n in ctree.body if isinstance(n, ast.FunctionDef)
              and n.name in ("fdt_size", "dtbo_fingerprint")]
    cns = {"hashlib": hashlib, "struct": struct}
    exec(compile(ast.Module(body=cfuncs, type_ignores=[]), "<compat-test>", "exec"), cns)

    def fdt_blob():
        payload = b"36_02_0a 36_0d_0b".ljust(24, b"\0")
        return struct.pack(">10I", 0xD00DFEED, 64, 40, 48, 0, 17, 16, 0, 0, 0) + payload

    blobs = [fdt_blob(), fdt_blob(), fdt_blob()]
    count, page, offset = len(blobs), 8192, 32 + 32 * len(blobs)
    total = offset + sum(map(len, blobs))
    table = bytearray(struct.pack(">8I", 0xD7B7AB1E, total, 32, 32, count, 32, page, 0))
    pos = offset
    for blob in blobs:
        table.extend(struct.pack(">8I", len(blob), pos, 0, 0, 0, 0, 0, 0))
        pos += len(blob)
    table.extend(b"".join(blobs))
    with tempfile.TemporaryDirectory() as td:
        path = pathlib.Path(td) / "dtbo.img"
        path.write_bytes(table)
        cns["dtbo_fingerprint"](path)

    detect_ns = {
        "struct": struct, "hashlib": hashlib,
        "kernel_name": lambda data: "5.10.214-marble",
        "avb_info": lambda path: (Header(), [], b""),
        "vendor_parts": lambda data: (None, None, fdt_blob() + fdt_blob()),
        "compat": type("Compat", (), {
            "dtbo_fingerprint": staticmethod(cns["dtbo_fingerprint"]),
            "fdt_size": staticmethod(cns["fdt_size"]),
        })(),
    }
    node = extract_function(stage_bytes, "detect")
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<detect-test>", "exec"), detect_ns)
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        boot = bytearray(4096 + 64)
        boot[:8] = b"ANDROID!"
        struct.pack_into("<I", boot, 8, 64)
        struct.pack_into("<I", boot, 40, 4)
        (root / "boot").write_bytes(boot)
        dtb = fdt_blob() + fdt_blob()
        (root / "vendor_boot").write_bytes(b"\0" * len(dtb))
        (root / "dtbo").write_bytes(table)
        result = detect_ns["detect"](
            {"boot": root / "boot", "vendor_boot": root / "vendor_boot", "dtbo": root / "dtbo"},
            {"boot": 8192, "vendor_boot": len(dtb), "dtbo": 4096})
        if result[1] != "":
            raise SystemExit("Valid generic multi-overlay port was not accepted")
    print("Universal port tests passed: exact profiles, profile fallback, DTBO preservation, generic multi-overlay layout.")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    source_path = pathlib.Path(args.source)
    output_path = pathlib.Path(args.output)
    raw = source_path.read_bytes()
    if sha(raw) != SOURCE_SHA256:
        raise SystemExit(f"Full Fix source ZIP digest mismatch: {sha(raw)}")

    with zipfile.ZipFile(source_path) as src:
        if src.testzip() is not None:
            raise SystemExit("Source ZIP integrity failure")
        names = [item.filename for item in src.infolist()]
        if len(names) != len(set(names)):
            raise SystemExit("Duplicate ZIP paths")
        if any(n.startswith("/") or ".." in pathlib.PurePosixPath(n).parts for n in names):
            raise SystemExit("Unsafe ZIP path")
        for name, expected in BASELINE.items():
            if sha(src.read(name)) != expected:
                raise SystemExit(f"Installer/Recovery baseline mismatch: {name}")
        profile = json.loads(src.read("profile.json"))
        for variant in ("nova", "rootless"):
            binding = profile["run50836339879"][variant]
            if sha(src.read(f"kernels/{variant}")) != binding["image"]:
                raise SystemExit(f"{variant}: Image digest does not match profile binding")
            if sha(src.read(f"payload/{variant}/components.zip")) != binding["components"]:
                raise SystemExit(f"{variant}: component digest does not match profile binding")
            if sha(src.read(f"payload/{variant}/module-layout.json")) != binding["layout"]:
                raise SystemExit(f"{variant}: module-layout digest does not match profile binding")

        stage_out = patch_stage(src.read("stage/stage.py"))
        recipes_out = patch_recipes(src.read("stage/recipes.py"))
        installer_out = patch_installer(src.read("install.sh"))
        test_runtime_helpers(stage_out, src)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output_path, "w", allowZip64=True) as dst:
            for info in src.infolist():
                if info.filename == "stage/stage.py":
                    blob = stage_out
                elif info.filename == "stage/recipes.py":
                    blob = recipes_out
                elif info.filename == "install.sh":
                    blob = installer_out
                else:
                    blob = src.read(info)
                dst.writestr(info, blob, compress_type=info.compress_type, compresslevel=6)

    with zipfile.ZipFile(source_path) as src, zipfile.ZipFile(output_path) as dst:
        if dst.testzip() is not None:
            raise SystemExit("Universal ZIP integrity failure")
        if [i.filename for i in src.infolist()] != [i.filename for i in dst.infolist()]:
            raise SystemExit("ZIP entry names/order changed")
        changed = []
        for info in src.infolist():
            before, after = src.read(info.filename), dst.read(info.filename)
            if before != after:
                if info.filename not in ("install.sh", "stage/stage.py", "stage/recipes.py"):
                    raise SystemExit(f"Unexpected changed payload: {info.filename}")
                changed.append(info.filename)
        if changed != ["install.sh", "stage/stage.py", "stage/recipes.py"]:
            raise SystemExit(f"Unexpected modified-file set: {changed}")
        for name, expected in BASELINE.items():
            if name not in ("install.sh", "stage/recipes.py") and sha(dst.read(name)) != expected:
                raise SystemExit(f"Final installer/Recovery regression: {name}")
        final_installer = dst.read("install.sh").decode("utf-8")
        if "9663676416" in final_installer or "lp free >/dev/null 2>&1" not in final_installer:
            raise SystemExit("Final installer still pins super geometry or lost LP metadata validation")
        required_runtime_guards = (
            "runtime_parent=/data/local/tmp",
            'test "$runtime_free_kib" -ge 262144',
            "runtime_stage=$(mktemp -d",
            'unzip -q "$ZIPFILE" \'runtime/*\' -d "$runtime_stage"',
            'ln -s "$runtime_stage/runtime" "$WORK/runtime"',
            'if test -n "${runtime_stage:-}"; then rm -rf -- "$runtime_stage"; fi',
        )
        if any(token not in final_installer for token in required_runtime_guards):
            raise SystemExit("Portable runtime userdata extraction/cleanup guard is incomplete")
        if 'unzip -q "$ZIPFILE" \'runtime/*\' \'stage/*\' \'notices/*\' -d "$WORK"' in final_installer:
            raise SystemExit("Portable runtime must not be extracted into recovery /tmp")
        required_unmap_guards = (
            "unmap_partition_safely()",
            "report_mapping_state()",
            'while test "$attempt" -le 3',
            'dmsetup info -c --noheadings -o name,open',
            "unmap_partition_safely vendor",
            "inspect mapping diagnostics above",
        )
        if any(token not in final_installer for token in required_unmap_guards):
            raise SystemExit("Safe logical-partition unmap retry/diagnostic guard is incomplete")
        if 'lp unmap "vendor$slot" >&2' in final_installer:
            raise SystemExit("Vendor unmap bypasses the safe diagnostic helper")
        if 'lp unmap "vendor_dlkm$slot" >&2' in final_installer:
            raise SystemExit("vendor_dlkm unmap bypasses the safe diagnostic helper")
        print("UNIVERSAL_ZIP_OK")
        print("Entries:", len(dst.infolist()), "Changed members: install.sh, stage/stage.py, stage/recipes.py")
        print("SHA-256:", sha(output_path.read_bytes()))
        print("Size:", output_path.stat().st_size)

if __name__ == "__main__":
    main()
