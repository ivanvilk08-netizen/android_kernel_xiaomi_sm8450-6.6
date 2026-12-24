#!/usr/bin/env python3
"""Apply the reviewed Marble overlay to a disposable AMD178B checkout."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

AMD_BASE = "6f8cff6878d021a70ec225a44e0b7a9099f859c5"
MODULE_BASE = "65014260f19ab34922f2a3a2069a90fc0191bf95"
MODULE_HEAD = "0866e1a75f33a426beab5a0c1a22ffdc227166ae"
EXPECTED_FILES = {
    "patches/drivers/platform-waipio.patch": "a62aaa3663e24143839c2d759f3cf3edcd345ff5",
    "patches/drivers/als/display-hooks.patch": "bfa20754a2907d34f624ffceae618af54cf48fe5",
    "patches/drivers/als/dsi_display_legacy_als.c": "e09fd9ca2c8bcb3df74ca6043dec5f98df8a5c39",
    "patches/drivers/als/dsi_display_legacy_als.h": "c0abf616e58625b9caea07bd78a03485b85655ac",
    "patches/drivers/als/dsi_display_legacy_als_abi.h": "45e0b0704c9180d319a6809624c0b9613b5ebb7e",
}
INSERT = r'''
# Marble full-fix overlay: platform/ALS hooks are deliberately applied only
# after the pinned upstream and ThinLTO source checks have passed.
git -C src apply --check "$repo/patches/kernel/ufs-resume-rollback.patch"
git -C src apply "$repo/patches/kernel/ufs-resume-rollback.patch"
git -C src apply --check "$repo/patches/kernel/ice-resume-clock-cleanup.patch"
git -C src apply "$repo/patches/kernel/ice-resume-clock-cleanup.patch"
git -C modules apply --check "$repo/patches/drivers/platform-waipio.patch"
git -C modules apply "$repo/patches/drivers/platform-waipio.patch"
git -C modules apply --directory=qcom/opensource/display-drivers --check "$repo/patches/drivers/als/display-hooks.patch"
git -C modules apply --directory=qcom/opensource/display-drivers "$repo/patches/drivers/als/display-hooks.patch"
install -m 0644 "$repo/patches/drivers/als/dsi_display_legacy_als.c" modules/qcom/opensource/display-drivers/msm/dsi/dsi_display_legacy_als.c
install -m 0644 "$repo/patches/drivers/als/dsi_display_legacy_als.h" modules/qcom/opensource/display-drivers/msm/dsi/dsi_display_legacy_als.h
install -m 0644 "$repo/patches/drivers/als/dsi_display_legacy_als_abi.h" modules/qcom/opensource/display-drivers/msm/dsi/dsi_display_legacy_als_abi.h
grep -q 'MARBLE_LEGACY_ALS' modules/qcom/opensource/display-drivers/msm/Kbuild
grep -q 'dsi_display_legacy_als.o' modules/qcom/opensource/display-drivers/msm/Kbuild
grep -q 'dsi_legacy_als_notify(display, state, value)' modules/qcom/opensource/display-drivers/msm/dsi/dsi_display_mi.c
grep -q 'ifneq ($(CONFIG_ARCH_WAIPIO), y)' modules/qcom/opensource/synx-kernel-v1/msm/Kbuild
grep -q 'cdsp-loader.o' modules/qcom/opensource/dsp-kernel/Kbuild
grep -q 'CONFIG_TOUCHSCREEN_GOODIX_BRL=y' modules/qcom/opensource/touch-drivers/config/gki_waipiotouch.conf
grep -q 'CONFIG_QTS_ENABLE=y' modules/qcom/opensource/touch-drivers/config/gki_waipiotouch.conf
git -C modules diff --check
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
    source["revision"] = MODULE_HEAD
    lock_path.write_text(json.dumps(lock, indent=2) + "\n")
    script_path = root / "ci/marble-sources.sh"
    script = script_path.read_text()
    old_root = "repo=$GITHUB_WORKSPACE"
    new_root = 'repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)'
    if script.count(old_root) != 1:
        raise SystemExit("marble-sources.sh repository-root anchor changed")
    script = script.replace(old_root, new_root, 1)
    anchor = 'sha256sum --quiet -c "$repo/config/thinlto-sources.sha256"\n'
    if script.count(anchor) != 1:
        raise SystemExit("ThinLTO checksum insertion point changed")
    script = script.replace(anchor, anchor + INSERT, 1)
    history_anchor = 'git -C modules apply --3way "$repo/patches/thinlto/drivers.patch"\n'
    history_step = (
        'git -C modules fetch --unshallow --no-tags "$(lock vendor_modules url)" '
        '"refs/heads/$(lock vendor_modules branch)"\n'
        'git -C modules cat-file -e "' + MODULE_BASE + '^{commit}"\n'
        'git -C modules merge-base --is-ancestor "' + MODULE_BASE + '" HEAD\n'
    )
    if script.count(history_anchor) != 1:
        raise SystemExit("ThinLTO three-way apply insertion point changed")
    script = script.replace(history_anchor, history_step + history_anchor, 1)
    checksum_anchor = 'sha256sum --quiet -c "$repo/config/thinlto-sources.sha256"\n'
    checksum_dump = (
        'sha256sum $(awk \'{print $2}\' "$repo/config/thinlto-sources.sha256") '
        '> "$RUNNER_TEMP/thinlto-sources.actual.sha256"\n'
    )
    if script.count(checksum_anchor) != 1:
        raise SystemExit("ThinLTO checksum verification anchor changed")
    script = script.replace(checksum_anchor, checksum_dump + checksum_anchor, 1)
    old_apply = 'git -C modules apply "$repo/patches/thinlto/drivers.patch"'
    new_apply = 'git -C modules apply --3way "$repo/patches/thinlto/drivers.patch"'
    if script.count(old_apply) != 1:
        raise SystemExit("ThinLTO drivers patch apply command changed")
    script = script.replace(old_apply, new_apply, 1)
    script_path.write_text(script)
    subprocess.run(["bash", "-n", str(script_path)], check=True)
    print("AMD base verified:", AMD_BASE)
    print("Kernel source remains pinned:", lock["sources"]["kernel"]["revision"])
    print("External modules advanced on seventeen:", MODULE_HEAD)
    print("Applied overlay: platform-waipio + legacy ALS/light_events")
    print("Synx Waipio guard is supplied by platform-waipio.patch (no duplicate hunk).")

if __name__ == "__main__":
    main()
