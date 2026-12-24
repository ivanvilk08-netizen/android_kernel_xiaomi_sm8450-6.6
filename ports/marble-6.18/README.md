# Marble 6.18 port track

Target: POCO F5 / Redmi Note 12 Turbo, codename \`marble\`, SM7475/Ukee, ARM64 4K pages.

## Strategy

AMD178B Marble 6.18.39 is the base. The working 6.6.165 tree is a reference and donor for fixes, not a source tree to copy wholesale. Every candidate fix is classified before adaptation:

1. Keep as-is only when source/API is identical (rare).
2. Rebase semantically when the 6.18 implementation moved or changed interfaces.
3. Do not port when AMD 6.18 already contains the fix or has a newer implementation.
4. Reject if it changes ABI, boot flow, memory layout, or device behavior without evidence.

The first CI job builds AMD's published Rootless Diag V3.25 baseline and its external-module batches. It is intentionally not a flashable ZIP and does not claim Android boot support.

## 6.6 fixes to audit against 6.18

| 6.6 commit | Area | 6.18 treatment |
|---|---|---|
| \`8c6a5d1e9a\`, \`468ba01a23\` | DWC3 MSM role/stop sequencing | Compare against AMD V3.20–V3.25 DWC3/FunctionFS fixes first; never overlay blindly. |
| \`824beb1c94\`, \`5ea7de92a2\` | QTI charger sysfs safety and blank-state initialization | Rebase only if the corresponding 6.18 QTI charger code exists and lifetime/locking match. |
| \`fb8a17c3a8\` | Xiaomi thermal sysfs format and cleanup | Check 6.18 thermal-core API and sysfs ownership; preserve error paths. |
| \`577b7a57f2\` | FPC1540 notifier retry and BLANK_LP | Compare notifier registration/lifetime and panel event model. |
| \`71b551b691\`, \`82b5320001\` | Goodix TEE open/unlock and panel notifier | Rebase against AMD's 6.18 Goodix/QTS port; do not copy 6.6 notifier internals. |
| \`73531b171e\` | Input fingerprint panel notifier release | Audit teardown ordering and notifier unregister synchronization. |
| \`764dd96c54\` | WALT input boost cpufreq reference leak/error unlock | Preserve ACK scheduler; re-evaluate cpufreq APIs and error unwinding in 6.18. |
| \`225ffe72c6\` | KernelSU-Next v3.4.2 | Not SukiSU-Nova; do not import as Nova integration. |

## Nova integration gate

The AMD 6.6 build lock identifies SukiSU-Nova \`builtin-new\` revision
\`5a3ec4145059ed2c4f22c70a16a28a616e104c33\`, SUSFS 6.6 patch and KernelPatch 0.14.0.
Those 6.6 SUSFS hunks are not assumed compatible with ACK 6.18. Nova must be rebased to 6.18 with:
- Kconfig/Kbuild integration and required hooks verified against the pinned Nova revision;
- evaluate the experimental 6.12-to-6.18 SUSFS port published by WildKernels; rebase its 6.18 API, mount-ID and page-compat fixes against this exact ACK tree, then adapt Nova's KSU-side hooks. It is not a ready-made Nova patch;
- KPM built and applied only after the unpatched Image is validated;
- post-olddefconfig assertions and symbol checks;
- separate rootless and Nova artifacts, never mixing their modules/configs.

## Release gate

No flashable installer until Image + DTB/DTBO + every external module share one build identity; Module.symvers/CRC and dependency closure pass; firmware and load order are audited; Recovery uses only matching 6.18 modules; boot/Recovery rollback is preserved; package checks codename, slot, partition sizes and AVB state. USB OTG is not accepted on Kconfig presence alone: host enumeration, mass storage, gadget EP0, FunctionFS and stable ADB/MTP must be tested separately.

## Applied 6.6 safety carry-over

`apply_6_6_safety.py` rebases the reviewed `824beb1c94` QTI charger input fixes onto the AMD 6.18 patch result. The AMD 6.18 power patch had reverted three defensive paths in `qti_battery_charger_xiaomi.c`: wireless debug payload bounds, digest input length/zero-count handling, and VDM string parsing. The script uses exact anchors and fails closed on source drift. It does not change charger policy, MI_WIRELESS configuration, or the initial display blank state.

The CI audit separately checks the AMD source for the 6.6 USB role/VBUS and UFS fixes. Those are verified in place rather than duplicated.

CI host regression also installs the ARM64 cross libc development headers; the test suite runs both native and statically linked AArch64 controller checks before any kernel build.

## Applied 6.6 UFS carry-over

`apply_6_6_ufs_fixes.py` validates the Marble/Cape `disable-cgc` DT property, the DDR interconnect average-bandwidth vote, and the UFS CGC mask policy against the prepared ACK 6.18 source. It only changes a path when the reviewed old form is present; already-correct 6.18 code is left intact. The 6.6 `vdd_hba` notifier guard is explicitly not copied because this ACK 6.18 UFS implementation has no matching notifier callback.


## Pinned SukiSU-Nova build lane

The separate Nova lane vendors the official SukiSU-Nova kernel subtree at
`4d2be92086794b33afad813e7e032dab99a97623` (v3.0.0 line) into the disposable
ACK 6.18 tree. It wires Kconfig and Makefile once, enables built-in KSU/KPM,
and pins the kernel-side version string to the checked-out Git revision rather
than querying a moving release API during compilation.

The 6.6 carry-over stage also repairs the Goodix TEE `gf_open()` error-unwind
lock leak and restores FPC1540 panel-notifier lifecycle handling: per-device
retry state, OF-node release, unregister-on-disable, and synchronous workqueue
cancellation before removal. These are source-level safeguards; the sensor
stack still requires real-device validation.

The Nova workflow also builds the pinned KernelPatch 0.14.0 image payload
(commit `1c5b608916357ac86a94cc736e235db1fac4a29d`), applies it only after
the unpatched 6.18 Image and DTB/DTBO have passed their build checks, then
re-inspects the patched Image and records before/after SHA-256 values. This
is a build-time KPM integration check, not proof of a successful device boot.

This does **not** yet apply the independent 6.18 SUSFS backport. The SUSFS
extension sources shipped by Nova are not proof that the underlying ACK hooks
and mount-ID semantics have been patched. SUSFS remains disabled until its
kernel patchset is rebased and audited separately.

The Nova workflow is a compile/diagnostic lane only. It must pass the same
source restore, USB host regression, 6.6 carry-over, Image/DTB/DTBO and
external-module build gates. Its artifact is not flashable and is not mixed
with Rootless outputs. Recovery, module signing, package/partition checks and
real-device boot, charging, radio, camera and OTG tests remain mandatory.


The 6.6 build lock also references the older `builtin-new` Nova revision
`5a3ec4145059ed2c4f22c70a16a28a616e104c33`. This 6.18 lane deliberately pins
the current official `main` source instead (`4d2be920...`); it does not reuse
the 6.6 Kbuild, SUSFS patch or module artifacts. The exact commit and version
are recorded in the generated build manifest.


The pinned SukiSU source is the current `main` snapshot at commit
`4d2be92086794b33afad813e7e032dab99a97623`, on the v3.0.0 version line. It
is not the v3.0.0 release tag object itself. This distinction is kept in the
generated source manifest so the build remains reproducible.
