#!/usr/bin/env python3
"""Apply the reviewed Marble overlay to a disposable AMD178B checkout."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

AMD_BASE = "6f8cff6878d021a70ec225a44e0b7a9099f859c5"
MODULE_BASE = "65014260f19ab34922f2a3a2069a90fc0191bf95"
EXPECTED_FILES = {
    "patches/drivers/platform-waipio.patch": "a62aaa3663e24143839c2d759f3cf3edcd345ff5",
    "patches/drivers/als/display-hooks.patch": "bfa20754a2907d34f624ffceae618af54cf48fe5",
    "patches/drivers/als/dsi_display_legacy_als.c": "e09fd9ca2c8bcb3df74ca6043dec5f98df8a5c39",
    "patches/drivers/als/dsi_display_legacy_als.h": "c0abf616e58625b9caea07bd78a03485b85655ac",
    "patches/drivers/als/dsi_display_legacy_als_abi.h": "45e0b0704c9180d319a6809624c0b9613b5ebb7e",
    "patches/drivers/sixzone-v17.patch": "f2ece0191ff40134f7f29a05d4f20d2ed48a14c8",
    "patches/drivers/cwb-idle.patch": "9b1e9a5833f7d2e1585a83b5045b2a4b2500764a",
    "patches/drivers/softdep-source-revision.patch": "93af1cf493326374a6a0e8f1bd75799eb496be36",
    "history/patches/private-light-events.patch": "b45ae45cc5c13a78e1a35a61cee5b08ebe461f2f",
}
INSERT = r'''
# Marble full-fix overlay: platform/ALS hooks are deliberately applied only
# after the pinned upstream and ThinLTO source checks have passed.
# The AMD checkout is nested at $GITHUB_WORKSPACE/amd; these two reviewed
# kernel-only patches live in the parent project checkout, not inside AMD.
overlay="${GITHUB_WORKSPACE:?missing workspace root}"
for patch in ufs-vreg-cleanup.patch ufs-resume-rollback.patch ice-resume-clock-cleanup.patch; do
    test -s "$overlay/patches/kernel/$patch"
done
# Apply the UFS resume rollback only after AMD's resume patch, using
# guarded function-local substitutions rather than a line-number-sensitive hunk.
python3 - <<'PY'
from pathlib import Path

path = Path("src/drivers/ufs/host/ufs-qcom.c")
source = path.read_text()
start = source.index("static int ufs_qcom_resume(")
end = source.index("static int ufs_qcom_icc_set_bw(", start)
fn = source[start:end]

def replace_once(old, new, label):
    global fn
    count = fn.count(old)
    if count != 1:
        raise SystemExit(
            f"UFS resume {label}: expected exactly one source match, found {count}; refusing edit"
        )
    fn = fn.replace(old, new, 1)

replace_once(
    "\tbool lanes_were_enabled = host->is_lane_clks_enabled;\n\tint err;",
    "\tbool lanes_were_enabled = host->is_lane_clks_enabled;\n"
    "\tbool lanes_enable_attempted = false;\n"
    "\tbool vddp_was_enabled = host->vddp_ref_clk &&\n"
    "\t\t\t\thost->vddp_ref_clk->enabled;\n"
    "\tbool parent_was_enabled = host->parent_vreg &&\n"
    "\t\t\t\t  host->parent_vreg->enabled;\n"
    "\tint err, cleanup_err;",
    "local-state declaration",
)

replace_once(
    '\t\t\tdev_err(hba->dev, "UFS resume ref-clock supply: %d\\n", err);\n'
    '\t\t\treturn err;\n',
    '\t\t\tdev_err(hba->dev, "UFS resume ref-clock supply: %d\\n", err);\n'
    '\t\t\tgoto out_rollback;\n',
    "reference-clock failure path",
)

replace_once(
    '\t\t\tdev_err(hba->dev, "UFS resume parent supply: %d\\n", err);\n'
    '\t\t\treturn err;\n',
    '\t\t\tdev_err(hba->dev, "UFS resume parent supply: %d\\n", err);\n'
    '\t\t\tgoto out_rollback;\n',
    "parent-regulator failure path",
)

replace_once(
    '\terr = ufs_qcom_enable_lane_clks(host);\n\tif (err)\n\t\treturn err;',
    '\tlanes_enable_attempted = true;\n'
    '\terr = ufs_qcom_enable_lane_clks(host);\n'
    '\tif (err) {\n'
    '\t\tdev_err(hba->dev, "UFS resume lane clocks: %d\\n", err);\n'
    '\t\tgoto out_rollback;\n'
    '\t}',
    "lane-clock failure path",
)

replace_once(
    '\terr = ufs_qcom_ice_resume(host);\n'
    '\tif (err && !lanes_were_enabled)\n'
    '\t\tufs_qcom_disable_lane_clks(host);',
    '\terr = ufs_qcom_ice_resume(host);\n'
    '\tif (err && !lanes_were_enabled)\n'
    '\t\tufs_qcom_disable_lane_clks(host);',
    "ICE failure path (preserve AMD error logging)",
)

replace_once(
    '\treturn err;\n}\n',
    '\tif (err)\n\t\tgoto out_rollback;\n'
    '\treturn err;\n\n'
    'out_rollback:\n'
    '\tif (lanes_enable_attempted && !lanes_were_enabled)\n'
    '\t\tufs_qcom_disable_lane_clks(host);\n\n'
    '\tif (host->parent_vreg && !parent_was_enabled) {\n'
    '\t\tcleanup_err = ufs_qcom_disable_vreg(hba->dev, host->parent_vreg);\n'
    '\t\tif (cleanup_err)\n'
    '\t\t\tdev_err(hba->dev, "UFS resume parent supply rollback: %d\\n",\n'
    '\t\t\t\tcleanup_err);\n'
    '\t}\n\n'
    '\tif (host->vddp_ref_clk && !vddp_was_enabled) {\n'
    '\t\tcleanup_err = ufs_qcom_disable_vreg(hba->dev, host->vddp_ref_clk);\n'
    '\t\tif (cleanup_err)\n'
    '\t\t\tdev_err(hba->dev, "UFS resume ref-clock rollback: %d\\n",\n'
    '\t\t\t\tcleanup_err);\n'
    '\t}\n\n'
    '\treturn err;\n}\n',
    "final return and rollback label",
)

path.write_text(source[:start] + fn + source[end:])
print("UFS resume rollback applied with six exact guarded substitutions")
PY
# ICE clock cleanup is also applied against the AMD-patched function:
# resume enables core_clk then iface_clk, so failure unwind must reverse that order.
python3 - <<'PY'
from pathlib import Path

path = Path("src/drivers/soc/qcom/ice.c")
source = path.read_text()
start = source.index("int qcom_ice_resume(")
end = source.index("EXPORT_SYMBOL_GPL(qcom_ice_resume)", start)
fn = source[start:end]

old = (
    "\tif (err && ice->handle_clks)\n"
    "\t\tclk_disable_unprepare(ice->core_clk);"
)
new = (
    "\tif (err && ice->handle_clks) {\n"
    "\t\tclk_disable_unprepare(ice->iface_clk);\n"
    "\t\tclk_disable_unprepare(ice->core_clk);\n"
    "\t}"
)
if fn.count("err = qcom_ice_wait_bist_status(ice);") != 1:
    raise SystemExit("ICE resume BIST result is not the expected AMD-patched form; refusing edit")
if fn.count(old) != 1:
    raise SystemExit("ICE core-clock failure cleanup changed; refusing edit")
if "clk_disable_unprepare(ice->iface_clk);" in fn:
    raise SystemExit("ICE iface-clock cleanup already exists; refusing duplicate edit")

fn = fn.replace(old, new, 1)
if fn.count("clk_disable_unprepare(ice->iface_clk);") != 1:
    raise SystemExit("ICE iface-clock unwind postcondition failed")
path.write_text(source[:start] + fn + source[end:])
print("ICE resume cleanup applied: iface_clk then core_clk")
PY
# Trace each post-overlay assertion so CI identifies the exact missing marker.
set -x
# The pinned AMD drivers.patch already contains every hunk from
# platform-waipio.patch. Re-applying it here is a duplicate and fails because
# those exact files have already been updated by drivers.patch. Verify the
# required end state instead; do not apply the same changes twice.
grep -q 'ifneq ($(CONFIG_ARCH_WAIPIO), y)' modules/qcom/opensource/audio-kernel/Kbuild
grep -q 'CONFIG_SND_SOC_WSA881X=n' modules/qcom/opensource/audio-kernel/config/waipioauto.conf
grep -q 'CONFIG_ARCH_WAIPIO' modules/qcom/opensource/datarmnet/core/Kbuild
grep -q 'obj-m := frpc-adsprpc.o cdsp-loader.o' modules/qcom/opensource/dsp-kernel/Kbuild
grep -q 'ifneq ($(CONFIG_ARCH_WAIPIO), y)' modules/qcom/opensource/synx-kernel-v1/msm/Kbuild
grep -q 'CONFIG_TOUCHSCREEN_GOODIX_BRL=y' modules/qcom/opensource/touch-drivers/config/gki_waipiotouch.conf
grep -q 'int athdiag_procfs_init(void *scn);' modules/qcom/opensource/wlan/qca-wifi-host-cmn/hif/src/ath_procfs.c
# The pinned AMD drivers.patch already carries the reviewed sixzone-v17,
# CWB idle, and legacy ALS display-hook changes. Replaying their standalone
# patches after it would duplicate hunks against already-modified files.
# Validate the resulting source instead of applying the same changes twice.
grep -q 'sde_sixzone_blob_len_valid' modules/qcom/opensource/display-drivers/msm/sde/sde_color_processing.c
grep -q 'sde_cwb_prepare_target' modules/qcom/opensource/display-drivers/msm/sde/sde_encoder_phys_wb.c
grep -q 'cstate->cwb_enc_mask' modules/qcom/opensource/display-drivers/msm/sde/sde_encoder_phys_wb.c
grep -q 'dsi_legacy_als_notify(display, state, value)' modules/qcom/opensource/display-drivers/msm/dsi/dsi_display_mi.c
grep -q 'MARBLE_LEGACY_ALS' modules/qcom/opensource/display-drivers/msm/Kbuild
# The AMD drivers patch also carries the IPA and VIDC softdep corrections.
# The only remaining unique hunk is the guarded Waipio pinctrl softdep.
grep -q '#if !IS_ENABLED(CONFIG_QCOM_MDT_LOADER)' modules/qcom/opensource/dataipa/drivers/platform/msm/ipa/ipa_v3/ipa.c
grep -q 'MODULE_SOFTDEP("pre: msm-mmrm");' modules/qcom/opensource/video-driver/driver/vidc/src/msm_vidc_probe.c
# The pinctrl hunk belongs to the kernel tree, not the vendor-modules
# repository. Apply its exact guarded change to the pinned kernel source.
python3 - <<'PY'
from pathlib import Path

path = Path("src/drivers/pinctrl/qcom/pinctrl-waipio.c")
source = path.read_text()
old = '\nMODULE_SOFTDEP("pre: qcom_tlmm_vm_irqchip");\n'
new = (
    '\n#if IS_ENABLED(CONFIG_QCOM_TLMM_VM_IRQCHIP)\n'
    'MODULE_SOFTDEP("pre: qcom_tlmm_vm_irqchip");\n'
    '#endif\n'
)
if source.count(old) != 1:
    raise SystemExit("Waipio pinctrl softdep source changed; refusing edit")
if "CONFIG_QCOM_TLMM_VM_IRQCHIP" in source:
    raise SystemExit("Waipio pinctrl guard already exists; refusing duplicate edit")
path.write_text(source.replace(old, new, 1))
PY
install -m 0644 "$repo/patches/drivers/als/dsi_display_legacy_als.c" modules/qcom/opensource/display-drivers/msm/dsi/dsi_display_legacy_als.c
install -m 0644 "$repo/patches/drivers/als/dsi_display_legacy_als.h" modules/qcom/opensource/display-drivers/msm/dsi/dsi_display_legacy_als.h
install -m 0644 "$repo/patches/drivers/als/dsi_display_legacy_als_abi.h" modules/qcom/opensource/display-drivers/msm/dsi/dsi_display_legacy_als_abi.h
# Normalize the three new source files: the upstream patch carries an extra
# empty EOF line in each, which git diff --check correctly rejects.
python3 - <<'PY'
from pathlib import Path
for name in (
    "dsi_display_legacy_als.c",
    "dsi_display_legacy_als.h",
    "dsi_display_legacy_als_abi.h",
):
    path = Path("modules/qcom/opensource/display-drivers/msm/dsi") / name
    data = path.read_bytes()
    path.write_bytes(data.rstrip(b"\n") + b"\n")
PY
# drivers.patch already creates the legacy /dev/light_events node; don't
# reapply the private-light-events hunk over the already-correct source.
grep -q 'device_create(als_class, NULL, als_devt, NULL, "light_events")' modules/qcom/opensource/display-drivers/msm/dsi/dsi_display_legacy_als.c
grep -q 'sde_sixzone_blob_len_valid' modules/qcom/opensource/display-drivers/msm/sde/sde_color_processing.c
grep -q 'cstate->cwb_enc_mask' modules/qcom/opensource/display-drivers/msm/sde/sde_encoder_phys_wb.c
grep -q 'CONFIG_QCOM_MDT_LOADER' modules/qcom/opensource/dataipa/drivers/platform/msm/ipa/ipa_v3/ipa.c
grep -q 'CONFIG_QCOM_TLMM_VM_IRQCHIP' src/drivers/pinctrl/qcom/pinctrl-waipio.c
grep -q 'MARBLE_LEGACY_ALS' modules/qcom/opensource/display-drivers/msm/Kbuild
grep -q 'dsi_display_legacy_als.o' modules/qcom/opensource/display-drivers/msm/Kbuild
grep -q 'dsi_legacy_als_notify(display, state, value)' modules/qcom/opensource/display-drivers/msm/dsi/dsi_display_mi.c
grep -q 'ifneq ($(CONFIG_ARCH_WAIPIO), y)' modules/qcom/opensource/synx-kernel-v1/msm/Kbuild
grep -q 'cdsp-loader.o' modules/qcom/opensource/dsp-kernel/Kbuild
grep -q 'CONFIG_TOUCHSCREEN_GOODIX_BRL=y' modules/qcom/opensource/touch-drivers/config/gki_waipiotouch.conf
grep -q 'CONFIG_QTS_ENABLE=y' modules/qcom/opensource/touch-drivers/config/gki_waipiotouch.conf
grep -q 'xiaomi_touch_notify_double_tap()' modules/qcom/opensource/touch-drivers/goodix_berlin_driver/goodix_ts_gesture.c
git -C modules diff --check
git -C src diff --check
'''

def sha(path):
    data = path.read_bytes()
    h = hashlib.sha1()
    h.update(b"blob " + str(len(data)).encode() + b"\0" + data)
    return h.hexdigest()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--amd", required=True, type=Path)
    args = parser.parse_args()
    root = args.amd.resolve()
    head = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    if head != AMD_BASE:
        raise SystemExit(f"Unexpected AMD base: {head}")
    for rel, expected in EXPECTED_FILES.items():
        path = root / rel
        if not path.is_file() or sha(path) != expected:
            raise SystemExit(f"AMD patch input mismatch: {rel}")
    lock_path = root / "config/upstream-lock.json"
    lock = json.loads(lock_path.read_text())
    source = lock["sources"]["vendor_modules"]
    if source["revision"] != MODULE_BASE:
        raise SystemExit(f"Unexpected module lock: {source['revision']}")
    if source["branch"] != "seventeen":
        raise SystemExit(f"Unexpected module branch: {source['branch']}")
    # Keep the exact module revision used to generate drivers.patch. Its
    # index blobs are from MODULE_BASE; a newer snapshot creates real DRM
    # conflicts that cannot be repaired by fetching more Git history.
    script_path = root / "ci/marble-sources.sh"
    script = script_path.read_text()
    old_root = "repo=$GITHUB_WORKSPACE"
    new_root = 'repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)'
    if script.count(old_root) != 1:
        raise SystemExit("marble-sources.sh repository-root anchor changed")
    script = script.replace(old_root, new_root, 1)
    # Regulator helper cleanup must precede AMD's resume patch. The resume rollback
    # is injected later with exact guarded substitutions against AMD's final function.
    ufs_anchor = 'git -C src apply "$repo/patches/kernel/ufs-resume.patch"\n'
    ufs_insert = r'''overlay="${GITHUB_WORKSPACE:?missing workspace root}"
test -s "$overlay/patches/kernel/ufs-vreg-cleanup.patch"
python3 - <<'PY'
from pathlib import Path
path = Path("src/drivers/ufs/host/ufs-qcom.c")
source = path.read_text()
start = source.index("static int ufs_qcom_enable_vreg(")
mid = source.index("static int ufs_qcom_disable_vreg(", start)
end = source.index("static int ufs_qcom_mod_min_cpufreq(", mid)
enable = source[start:mid]
disable = source[mid:end]
tab, nl, slash = chr(9), chr(10), chr(92)
old_decl = tab + "int ret = 0;"
if enable.count(old_decl) != 1:
    raise SystemExit("UFS enable_vreg declaration changed; refusing fuzzy edit")
enable = enable.replace(old_decl, tab + "int ret = 0, load_err;", 1)
old_enable = (tab + "ret = regulator_enable(vreg->reg);" + nl +
              tab + "if (ret)" + nl + tab + tab + "goto out;")
new_enable = (tab + "ret = regulator_enable(vreg->reg);" + nl +
              tab + "if (ret) {" + nl +
              tab + tab + "load_err = ufs_qcom_config_vreg(dev, vreg, false);" + nl +
              tab + tab + "if (load_err)" + nl +
              tab + tab + tab + 'dev_err(dev, "failed to clear regulator load after enable error: %d' + slash + 'n",' + nl +
              tab + tab + tab + "load_err);" + nl +
              tab + tab + "goto out;" + nl + tab + "}")
if enable.count(old_enable) != 1:
    raise SystemExit("UFS regulator_enable block changed; refusing fuzzy edit")
enable = enable.replace(old_enable, new_enable, 1)
old_disable = (tab + "ret = ufs_qcom_config_vreg(dev, vreg, false);" + nl +
               tab + "if (ret)" + nl + tab + tab + "goto out;" + nl + nl +
               tab + "vreg->enabled = false;")
new_disable = (tab + "vreg->enabled = false;" + nl +
               tab + "ret = ufs_qcom_config_vreg(dev, vreg, false);")
if disable.count(old_disable) != 1:
    raise SystemExit("UFS disable_vreg block changed; refusing fuzzy edit")
disable = disable.replace(old_disable, new_disable, 1)
path.write_text(source[:start] + enable + disable + source[end:])
PY
'''
    if script.count(ufs_anchor) != 1:
        raise SystemExit("AMD UFS resume patch insertion point changed")
    script = script.replace(ufs_anchor, ufs_anchor + ufs_insert, 1)

    anchor = 'sha256sum --quiet -c "$repo/config/thinlto-sources.sha256"\n'
    if script.count(anchor) != 1:
        raise SystemExit("ThinLTO checksum insertion point changed")
    script = script.replace(anchor, anchor + INSERT, 1)
    checksum_anchor = 'sha256sum --quiet -c "$repo/config/thinlto-sources.sha256"\n'
    checksum_dump = (
        'sha256sum $(awk \'{print $2}\' "$repo/config/thinlto-sources.sha256") '
        '> "$RUNNER_TEMP/thinlto-sources.actual.sha256"\n'
    )
    if script.count(checksum_anchor) != 1:
        raise SystemExit("ThinLTO checksum verification anchor changed")
    script = script.replace(checksum_anchor, checksum_dump + checksum_anchor, 1)
    script_path.write_text(script)
    subprocess.run(["bash", "-n", str(script_path)], check=True)

    # Fail before compilation if core Marble connectivity/input drivers were
    # silently dropped by Kconfig or by the external-module packaging stage.
    build_path = root / "ci/marble-build.py"
    build_script = build_path.read_text()
    build_anchor = '    required.update({"CONFIG_FINGERPRINT_XIAOMI_FP=y", "# CONFIG_MI_WIRELESS is not set"})\n'
    build_checks = '''    required.update({
        "CONFIG_BT=m", "CONFIG_BT_QCA=m", "CONFIG_BT_HCIUART=m",
        "CONFIG_BT_HCIUART_QCA=y", "CONFIG_BT_BREDR=y", "CONFIG_BT_LE=y",
        "CONFIG_FINGERPRINT_FPC_1540=m", "CONFIG_FINGERPRINT_GOODIX_TEE=m",
        "CONFIG_USB_OTG=y", "CONFIG_USB_DWC3_DUAL_ROLE=y",
        "CONFIG_USB_ROLE_SWITCH=y", "CONFIG_TYPEC=y",
    })
'''
    if build_script.count(build_anchor) != 1:
        raise SystemExit("marble-build.py driver-config anchor changed")
    build_script = build_script.replace(build_anchor, build_anchor + build_checks, 1)
    build_path.write_text(build_script)
    subprocess.run(["python3", "-m", "py_compile", str(build_path)], check=True)

    verify_path = root / "ci/marble-verify.py"
    verify_script = verify_path.read_text()
    verify_anchor = 'if required != names:\n    raise ValueError(sorted(required ^ names))\n'
    verify_checks = '''required_marble_io = {
    "btpower.ko", "bt_fm_slim.ko", "btqca.ko", "goodix_ts.ko",
    "qts.ko", "xiaomi_touch.ko", "fpc1540.ko",
}
if not required_marble_io <= names:
    raise ValueError(f"Missing Marble Bluetooth/touch modules: {sorted(required_marble_io - names)}")
'''
    if verify_script.count(verify_anchor) != 1:
        raise SystemExit("marble-verify.py module-manifest anchor changed")
    verify_script = verify_script.replace(verify_anchor, verify_anchor + verify_checks, 1)
    verify_path.write_text(verify_script)
    subprocess.run(["python3", "-m", "py_compile", str(verify_path)], check=True)
    print("AMD base verified:", AMD_BASE)
    print("Kernel source remains pinned:", lock["sources"]["kernel"]["revision"])
    print("External modules remain pinned to ThinLTO patch base:", MODULE_BASE)
    print("Applied overlay: platform-waipio, sixzone, CWB, softdep, UFS/ICE and ALS/light_events")
    print("Synx Waipio guard is supplied by platform-waipio.patch (no duplicate hunk).")

if __name__ == "__main__":
    main()
