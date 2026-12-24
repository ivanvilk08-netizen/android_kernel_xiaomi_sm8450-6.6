# 6.6 universal installer → Marble 6.18 port audit

Status: source archive retrieved and inspected; **no 6.18 installer is flashable or complete yet**.

## Exact source artifact

- Release: `marble-6.6.165-universal-ports-skyward-r5.4.5.3-kernel-deferred-unmap`
- Asset: `Marble-6.6.165-Marble-Universal-Ports-Skyward.zip`
- Release asset size: 243,940,229 bytes
- SHA-256: `3ef47d3270cd1545799ebf16fb2590fd43f704c5da9cc616276418a250cf8f8c`
- Retrieved through the temporary GitHub Actions workflow `.github/workflows/fetch-6-6-installer-source.yml`, run `51535156663`.
- The Actions job verified the release SHA-256 and ran `unzip -t` before uploading the artifact. The downloaded nested release ZIP was independently hashed again and matched.

## Source layout inspected

The release ZIP contains the real installer and staging implementation:

- `install.sh`
- `META-INF/com/google/android/update-binary` and `updater-script`
- `stage/stage.py`, `recipes.py`, `image_layout.py`, `avbtool.py`
- `stage/module_deps.py`, `compat.py`, `standby.py`
- `profile.json`, `vendor-rules.json`
- `payload/rootless/{components.zip,module-layout.json}`
- `payload/nova/{components.zip,module-layout.json}`
- `kernels/{rootless,nova}`
- `hardware/universal-ports-dtbo`, ROM-specific DTB/DTBO profiles
- portable AArch64 Python 3.14, EROFS, LZ4, OpenSSL runtime
- bundled Skyward recovery payload and AVB footer

Static checks on the extracted source passed: `python3 -m py_compile stage/*.py` and `bash -n install.sh`. These are syntax checks only, not a recovery execution test.

## Reusable safety mechanisms

The following logic is worth preserving, subject to a fresh 6.18 audit and tests:

1. Current-slot-only targeting and strict `marble|marblein` device check.
2. Fail-closed unlocked-bootloader checks using recovery properties and bootconfig.
3. Logical-partition mapping checks, LP metadata validation, idle OTA snapshot checks, and refusal to resize mounted/in-use partitions.
4. Non-forced device-mapper deferred removal, with mount/holder/process-FD diagnostics.
5. Full partition backup before any resize/write; backup ZIP entries are SHA-256 checked after writing and before publication.
6. All target images are staged as regular files and verified before the first partition write.
7. AVB descriptors/chains are parsed and verified before creating the write list.
8. Per-partition size checks, write, sync, and full SHA-256 readback.
9. Explicit confirmation and fail-closed behavior on ambiguous layout, missing tools, or changed source state.
10. Rollback of partition growth/shrink is attempted and verified; otherwise the restore ZIP is retained and Recovery is required.

## 6.6-only assumptions that must not be copied

The source is not a generic 6.18 installer. The following are hard-coded or bound to 6.6 release payloads:

- `stage.py` recognizes only installed 5.10/6.6 kernels and its boot-v4 path has a 5.10-only non-overwrite guard.
- It accepts only the exact target kernel release `6.6.165-4k-marble-r1` and verifies the embedded 6.6 Image digest.
- It binds Rootless/Nova component archives and module-layout files to release-specific digests.
- It asserts exactly 86 vendor_boot modules and 441 vendor_dlkm modules.
- It expects a 6.6.165 recipe and 6.6-specific vendor rules.
- It installs the bundled Skyward v4 Recovery and checks that Recovery's payload/footer match the 6.6 release manifest.
- `profile.json` contains 6.6 build/release IDs, module source revision, 6.6 image/DTB/layout digests, and DTBO profiles for specific ROM builds.
- The package's vendor-space reclamation policy is explicitly tied to its AVB-disabled full module-replacement path.
- The install UI and confirmation text identify a 6.6.165 kernel and Skyward 0.6.1 Recovery.

None of the embedded 6.6 Image, module archives, DTB/DTBO profiles, Recovery image, AVB footer, or module counts may be reused as 6.18 payloads.

## Required 6.18 adaptation

1. Define a new immutable package manifest from one successful 6.18.39 CI build. It must bind the exact Image, kernel release, build config, DTB, DTBO, module archive, module layout, Module.symvers, source commits, and Nova/KPM metadata.
2. Generate Rootless and Nova payloads separately. Each module must come from the corresponding same-build output and pass vermagic, CRC/Module.symvers, dependency, signature (where required), and manifest checks.
3. Derive vendor_boot and vendor_dlkm inventories from the pinned AMD 6.18 manifests and actual compiled outputs; do not reuse the 6.6 counts.
4. Rework `stage.py` to validate the 6.18 manifest instead of the 6.6 release binding. Keep the ELF-derived module dependency closure and full staged-image/AVB verification.
5. Do not install the 6.6 Skyward Recovery. For the first 6.18 package, preserve the currently installed Recovery partition unless a Recovery built and validated against the exact 6.18 stack is available. The restore archive may still back up the original Recovery.
6. Re-evaluate the vendor filesystem recipe against the exact ROM's vendor contents and the 6.18 module manifests. Do not shrink vendor or grow vendor_dlkm until LP free space, AVB capacity, backup/rollback, and exact target partition sizes are proven.
7. Do not package the current `diag-v3.25` DTBO as a production DTBO solely because it compiled. It must be reviewed against the intended ROM/board overlays and its matching DTB.
8. Test the portable runtime, EROFS mounting, loop-device support, AVB parsing, lptools, zipstore, volume-key UI, backup, rollback, and write/readback paths in the intended Recovery before any device flash.

## Initial 6.18 write policy

The installer must compute its write list from the verified manifest and detected source layout. It must not blindly inherit the 6.6 fixed list. At minimum, the 6.18 package must preserve existing Recovery and all unrelated partitions. Only boot, vendor_boot, vendor_dlkm, DTBO, vbmeta, and (if proven necessary) vendor may be candidates for replacement. Any partition not explicitly staged, validated, backed up, and included in the signed/hash-verified target manifest is never written.

## Current blocker

The Rootless and Nova 6.18 CI runs are still compiling external driver batches. Their diagnostic artifacts are not available yet. The installer cannot be finalized until those exact outputs and module inventories pass the build/audit gates.
