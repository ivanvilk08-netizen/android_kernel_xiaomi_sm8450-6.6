#!/usr/bin/env python3
"""Verify the pinned AMD tree and merge the reviewed seventeen module fixes."""
import argparse
import hashlib
from pathlib import Path
import subprocess

AMD_BASE = "6f8cff6878d021a70ec225a44e0b7a9099f859c5"
MODULE_BASE = "65014260f19ab34922f2a3a2069a90fc0191bf95"
MODULE_HEAD = "0866e1a75f33a426beab5a0c1a22ffdc227166ae"
MODULE_URL = "https://github.com/tgiraud2007/android_kernel_xiaomi_sm8450-modules-6.6.git"
EXPECTED_BLOBS = {
    "config/upstream-lock.json": "74a636de6a74a53ced7b6885cc57ef0fe3563856",
    "ci/marble-sources.sh": "2ad0eed79c9bcd5c7bf66f5789c6b45e9cf249bb",
    "patches/thinlto/drivers.patch": "ddad6dbd1dac58af57558fa62aec21f93a5f021d",
    "patches/drivers/platform-waipio.patch": "a62aaa3663e24143839c2d759f3cf3edcd345ff5",
    "patches/drivers/als/display-hooks.patch": "bfa20754a2907d34f624ffceae618af54cf48fe5",
    "patches/drivers/als/dsi_display_legacy_als.c": "e09fd9ca2c8bcb3df74ca6043dec5f98df8a5c39",
    "patches/drivers/als/dsi_display_legacy_als.h": "c0abf616e58625b9caea07bd78a03485b85655ac",
    "patches/drivers/als/dsi_display_legacy_als_abi.h": "45e0b0704c9180d319a6809624c0b9613b5ebb7e",
}
INSERT = r'''
# Validate the complete AMD patch stack after it has been applied.
test -f modules/qcom/opensource/display-drivers/msm/dsi/dsi_display_legacy_als.c
grep -q 'dsi_display_legacy_als.o' modules/qcom/opensource/display-drivers/msm/Kbuild
grep -q 'dsi_legacy_als_notify(display, state, value)' modules/qcom/opensource/display-drivers/msm/dsi/dsi_display_mi.c
grep -q 'sde_sixzone_blob_len_valid' modules/qcom/opensource/display-drivers/msm/sde/sde_color_processing.c
grep -q 'sde_cwb_engine_init' modules/qcom/opensource/display-drivers/msm/sde/sde_encoder_phys_wb.c
grep -q 'ifneq ($(CONFIG_ARCH_WAIPIO), y)' modules/qcom/opensource/synx-kernel-v1/msm/Kbuild
grep -q 'cdsp-loader.o' modules/qcom/opensource/dsp-kernel/Kbuild
grep -q 'CONFIG_TOUCHSCREEN_GOODIX_BRL=y' modules/qcom/opensource/touch-drivers/config/gki_waipiotouch.conf
grep -q 'CONFIG_QTS_ENABLE=y' modules/qcom/opensource/touch-drivers/config/gki_waipiotouch.conf
grep -q 'xiaomi_touch_notify_double_tap' modules/qcom/opensource/touch-drivers/goodix_berlin_driver/goodix_ts_gesture.c
grep -q 'export CONFIG_SND_SOC_WSA881X=n' modules/qcom/opensource/audio-kernel/config/waipioauto.conf
grep -q 'export CONFIG_SND_SOC_WCD937X=n' modules/qcom/opensource/audio-kernel/config/waipioauto.conf
grep -q 'export CONFIG_SND_SOC_CS35L43=n' modules/qcom/opensource/audio-kernel/config/waipioauto.conf
grep -q 'athdiag_procfs_init(void *scn);' modules/qcom/opensource/wlan/qca-wifi-host-cmn/hif/src/ath_procfs.c

# The 25-commit seventeen update is merged on top of AMD's reviewed patchset.
# A real three-way merge is required: never overwrite the AMD fixes with a raw copy.
git -C modules config user.name "Marble CI"
git -C modules config user.email "marble-ci@users.noreply.github.com"
test "$(git -C modules rev-parse HEAD)" = "65014260f19ab34922f2a3a2069a90fc0191bf95"
git -C modules add -A
git -C modules commit -m "AMD Marble 6.6.165 patchset"
git -C modules fetch --depth=26 --no-tags "$repo_modules_url" "$repo_modules_rev"
test "$(git -C modules merge-base HEAD FETCH_HEAD)" = "65014260f19ab34922f2a3a2069a90fc0191bf95"
if ! git -C modules merge --no-commit --no-ff FETCH_HEAD; then
    conflicts="$(git -C modules diff --name-only --diff-filter=U || true)"
    git -C modules merge --abort || true
    echo "Conflict merging seventeen fixes on AMD patchset:" >&2
    printf '%s\n' "$conflicts" >&2
    exit 1
fi
git -C modules commit -m "Merge reviewed seventeen module fixes"
test "$(git -C modules rev-parse HEAD^2)" = "0866e1a75f33a426beab5a0c1a22ffdc227166ae"
git -C modules diff --stat HEAD^1 HEAD
'''

def git_blob_sha(path: Path) -> str:
    data = path.read_bytes()
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--amd", required=True, type=Path)
    args = parser.parse_args()
    root = args.amd.resolve()
    head = subprocess.check_output(
        ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
    ).strip()
    if head != AMD_BASE:
        raise SystemExit(f"Unexpected AMD base: {head}")

    for rel, expected in EXPECTED_BLOBS.items():
        path = root / rel
        if not path.is_file() or git_blob_sha(path) != expected:
            raise SystemExit(f"Pinned AMD input mismatch: {rel}")

    lock_path = root / "config/upstream-lock.json"
    script_path = root / "ci/marble-sources.sh"
    script = script_path.read_text()
    old_root = "repo=$GITHUB_WORKSPACE"
    new_root = 'repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)'
    if script.count(old_root) != 1:
        raise SystemExit("marble-sources.sh repository-root anchor changed")
    script = script.replace(old_root, new_root, 1)
    trace_anchor = "set -euo pipefail\n"
    if script.count(trace_anchor) != 1:
        raise SystemExit("Source script strict-mode anchor changed")
    script = script.replace(trace_anchor, trace_anchor + "set -x\n", 1)
    trace_anchor = "set -euo pipefail\n"
    if script.count(trace_anchor) != 1:
        raise SystemExit("Source script strict-mode anchor changed")
    script = script.replace(trace_anchor, trace_anchor + "set -x\n", 1)
    checksum_line = 'sha256sum --quiet -c "$repo/config/thinlto-sources.sha256"'
    if script.count(checksum_line) != 1:
        raise SystemExit("ThinLTO source checksum command changed")
    script = script.replace(checksum_line, 'sha256sum -c "$repo/config/thinlto-sources.sha256"', 1)
    apply_line = 'git -C modules apply "$repo/patches/thinlto/drivers.patch"'
    if script.count(apply_line) != 1:
        raise SystemExit("ThinLTO driver patch application line changed")
    script = script.replace(apply_line, 'git -C modules apply --verbose --whitespace=nowarn "$repo/patches/thinlto/drivers.patch"', 1)
    anchor = 'sha256sum -c "$repo/config/thinlto-sources.sha256"\n'
    if script.count(anchor) != 1:
        raise SystemExit("ThinLTO checksum insertion point changed")

    # The patchset is already in thinlto/drivers.patch. Do not apply ALS/Waipio
    # a second time; validate it, then merge the exact 25-commit module update.
    lock_text = lock_path.read_text()
    if '"revision": "65014260f19ab34922f2a3a2069a90fc0191bf95"' not in lock_text:
        raise SystemExit("Unexpected pinned AMD module revision")
    if '"branch": "seventeen"' not in lock_text:
        raise SystemExit("Unexpected pinned AMD module branch")

    block = INSERT.replace(
        'git -C modules fetch --depth=26 --no-tags "$repo_modules_url" "$repo_modules_rev"',
        f'git -C modules fetch --depth=26 --no-tags "{MODULE_URL}" "{MODULE_HEAD}"'
    )
    script = script.replace(anchor, anchor + block, 1)
    script_path.write_text(script)
    subprocess.run(["bash", "-n", str(script_path)], check=True)

    print("AMD build base verified:", AMD_BASE)
    print("Existing AMD ALS/Waipio/Synx/CWB/Sixzone patch stack verified.")
    print("Will three-way merge all 25 reviewed seventeen commits:", MODULE_HEAD)
    print("Original upstream lock remains pinned to:", MODULE_BASE)

if __name__ == "__main__":
    main()
