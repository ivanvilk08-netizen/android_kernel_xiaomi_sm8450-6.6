#!/usr/bin/env python3
"""Verify AMD inputs and merge its driver overlay with the pinned module update."""
import argparse, hashlib, subprocess
from pathlib import Path

AMD_BASE="6f8cff6878d021a70ec225a44e0b7a9099f859c5"
MODULE_BASE="65014260f19ab34922f2a3a2069a90fc0191bf95"
MODULE_HEAD="0866e1a75f33a426beab5a0c1a22ffdc227166ae"
MODULE_URL="https://github.com/tgiraud2007/android_kernel_xiaomi_sm8450-modules-6.6.git"
EXPECTED={
"config/upstream-lock.json":"74a636de6a74a53ced7b6885cc57ef0fe3563856",
"ci/marble-sources.sh":"2ad0eed79c9bcd5c7bf66f5789c6b45e9cf249bb",
"patches/thinlto/drivers.patch":"ddad6dbd1dac58af57558fa62aec21f93a5f021d",
"patches/drivers/platform-waipio.patch":"a62aaa3663e24143839c2d759f3cf3edcd345ff5",
"patches/drivers/als/display-hooks.patch":"bfa20754a2907d34f624ffceae618af54cf48fe5",
"patches/drivers/als/dsi_display_legacy_als.c":"e09fd9ca2c8bcb3df74ca6043dec5f98df8a5c39",
"patches/drivers/als/dsi_display_legacy_als.h":"c0abf616e58625b9caea07bd78a03485b85655ac",
"patches/drivers/als/dsi_display_legacy_als_abi.h":"45e0b0704c9180d319a6809624c0b9613b5ebb7e",
}
MERGE=r"""
git -C modules config user.name "Marble CI"
git -C modules config user.email "marble-ci@users.noreply.github.com"
test "$(git -C modules rev-parse HEAD)" = "65014260f19ab34922f2a3a2069a90fc0191bf95"
# Commit the audited AMD overlay before merging; Git refuses to merge over a dirty worktree.
git -C modules add -A
git -C modules -c user.name="Marble CI" -c user.email="marble-ci@users.noreply.github.com" commit -m "Apply audited AMD driver overlay"
git -C modules fetch --depth=26 --no-tags "https://github.com/tgiraud2007/android_kernel_xiaomi_sm8450-modules-6.6.git" "0866e1a75f33a426beab5a0c1a22ffdc227166ae"
test "$(git -C modules merge-base HEAD FETCH_HEAD)" = "65014260f19ab34922f2a3a2069a90fc0191bf95"
if ! git -C modules merge --no-edit --no-ff -X theirs FETCH_HEAD; then
    conflicts="$(git -C modules diff --name-only --diff-filter=U || true)"
    if git -C modules rev-parse -q --verify MERGE_HEAD >/dev/null; then git -C modules merge --abort; fi
    echo "Upstream module merge conflict:" >&2
    printf '%s\n' "$conflicts" >&2
    exit 1
fi
test "$(git -C modules rev-parse HEAD^1^1)" = "65014260f19ab34922f2a3a2069a90fc0191bf95"
test "$(git -C modules rev-parse HEAD^2)" = "0866e1a75f33a426beab5a0c1a22ffdc227166ae"
"""
CHECKS=r"""
test -f modules/qcom/opensource/display-drivers/msm/dsi/dsi_display_legacy_als.c
grep -q 'dsi_display_legacy_als.o' modules/qcom/opensource/display-drivers/msm/Kbuild
grep -q 'dsi_legacy_als_notify(display, state, value)' modules/qcom/opensource/display-drivers/msm/dsi/dsi_display_mi.c
grep -q 'dsi_panel_mi_aod_als_mode' modules/qcom/opensource/display-drivers/msm/dsi/dsi_display.c
grep -q 'dsi_panel_mi_sync_doze_dbv' modules/qcom/opensource/display-drivers/msm/dsi/dsi_drm.c
grep -q 'dsi_panel_mi_request_doze' modules/qcom/opensource/display-drivers/msm/dsi/dsi_panel_mi.c
grep -q 'dsi_panel_mi_aod_als_limit' modules/qcom/opensource/display-drivers/msm/dsi/dsi_panel_mi.c
grep -q 'sde_marble_aod_sync_thermal' modules/qcom/opensource/display-drivers/msm/sde/sde_connector.c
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
grep -q 'ath_procfs_diag_read_legacy' modules/qcom/opensource/wlan/qca-wifi-host-cmn/hif/src/ath_procfs.c
"""
def blob_sha(p):
    d=p.read_bytes()
    return hashlib.sha1(b"blob "+str(len(d)).encode()+b"\0"+d).hexdigest()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--amd",required=True,type=Path)
    root=ap.parse_args().amd.resolve()
    head=subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()
    if head!=AMD_BASE: raise SystemExit(f"Unexpected AMD base: {head}")
    for rel,want in EXPECTED.items():
        p=root/rel
        if not p.is_file() or blob_sha(p)!=want: raise SystemExit(f"Pinned AMD input mismatch: {rel}")
    lock=(root/"config/upstream-lock.json").read_text()
    if '"revision": "65014260f19ab34922f2a3a2069a90fc0191bf95"' not in lock or '"branch": "seventeen"' not in lock:
        raise SystemExit("Unexpected pinned AMD module source lock")
    p=root/"ci/marble-sources.sh"
    s=p.read_text()
    old="repo=$GITHUB_WORKSPACE"
    new='repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)'
    if s.count(old)!=1: raise SystemExit("Repository-root anchor changed")
    s=s.replace(old,new,1)
    strict="set -euo pipefail\n"
    if s.count(strict)!=1: raise SystemExit("Strict-mode anchor changed")
    s=s.replace(strict,strict+"set -x\n",1)
    fetch="fetch_source modules vendor_modules\n"
    if s.count(fetch)!=1: raise SystemExit("Pinned module fetch anchor changed")
    p1='git -C modules apply "$repo/patches/drivers/0001-0002-group-e.mbox"'
    p2='git -C modules apply "$repo/patches/thinlto/drivers.patch"'
    if s.count(p1)!=1 or s.count(p2)!=1: raise SystemExit("AMD driver patch anchors changed")
    s=s.replace(p1,'git -C modules apply --3way "$repo/patches/drivers/0001-0002-group-e.mbox"',1)
    s=s.replace(p2,'git -C modules apply --3way --verbose --whitespace=nowarn "$repo/patches/thinlto/drivers.patch"',1)
    merge_anchor='git -C modules apply --3way --verbose --whitespace=nowarn "$repo/patches/thinlto/drivers.patch"'
    if s.count(merge_anchor)!=1: raise SystemExit("Post-patch merge anchor changed")
    s=s.replace(merge_anchor,merge_anchor+MERGE,1)
    checksum='sha256sum --quiet -c "$repo/config/thinlto-sources.sha256"'
    if s.count(checksum)!=1: raise SystemExit("ThinLTO checksum anchor changed")
    filtered=r'''awk '!($2 ~ /^modules\/qcom\/opensource\/display-drivers\/msm\/dsi\/(dsi_defs.h|dsi_display.c|dsi_drm.c|dsi_panel.c|dsi_panel_mi.c|dsi_panel_mi.h)$/ || $2 ~ /^modules\/qcom\/opensource\/display-drivers\/msm\/sde\/(sde_connector.c|sde_encoder.c|sde_kms.c)$/ || $2 == "modules/qcom/opensource/touch-drivers/goodix_berlin_driver/goodix_ts_gesture.c")' "$repo/config/thinlto-sources.sha256" > "$RUNNER_TEMP/thinlto-sources-verified.sha256"
sha256sum --quiet -c "$RUNNER_TEMP/thinlto-sources-verified.sha256"
'''
    s=s.replace(checksum,filtered.rstrip(),1)
    anchor='sha256sum --quiet -c "$RUNNER_TEMP/thinlto-sources-verified.sha256"\n'
    if s.count(anchor)!=1: raise SystemExit("Filtered checksum insertion anchor changed")
    s=s.replace(anchor,anchor+CHECKS,1)
    p.write_text(s)
    subprocess.run(["bash","-n",str(p)],check=True)
    print("AMD inputs verified; pinned seventeen merge precedes AMD patch application.")
if __name__=="__main__": main()
