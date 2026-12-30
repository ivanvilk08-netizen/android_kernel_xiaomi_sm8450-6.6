#!/usr/bin/env python3
"""Audit Marble 6.18 module manifests, hardware coverage and built outputs."""
from __future__ import annotations
import argparse
import json
from pathlib import Path

REQUIRED = {
    "vendor_boot": {
        "phy-qcom-ufs.ko", "phy-qcom-ufs-qmp-v4-cape.ko", "ufs-qcom.ko",
    },
    "vendor_dlkm": {
        "btpower.ko", "slimbus.ko", "slim-qcom-ngd-ctrl.ko", "bt_fm_slim.ko", "btqca.ko",
        "cnss_plat_ipc_qmi_svc.ko", "cnss_prealloc.ko", "cnss_utils.ko",
        "wlan_firmware_service.ko", "cnss2.ko", "cnss_nl.ko", "qca_cld3_qca6490.ko",
        "nfc.ko", "dwc3-msm.ko", "ucsi_qti_glink.ko", "phy-msm-snps-eusb2.ko",
        "phy-msm-ssusb-qmp.ko", "repeater-i2c-eusb2.ko", "camera.ko", "msm_kgsl.ko",
        "mi_thermal_interface.ko", "xiaomi_touch.ko", "fts_touch_spi.ko",
        "q6_dlkm.ko", "audio_prm_dlkm.ko", "audio_pkt_dlkm.ko", "machine_dlkm.ko",
        "wcd938x_dlkm.ko", "wsa883x_dlkm.ko",
    },
}
ORDER = {
    "vendor_boot": [
        "phy-qcom-ufs.ko", "phy-qcom-ufs-qmp-v4-cape.ko", "ufs-qcom.ko",
    ],
    "bluetooth": [
        "btpower.ko", "slimbus.ko", "slim-qcom-ngd-ctrl.ko", "bt_fm_slim.ko", "btqca.ko",
    ],
    "wlan": [
        "cnss_plat_ipc_qmi_svc.ko", "cnss_prealloc.ko", "cnss_utils.ko",
        "wlan_firmware_service.ko", "cnss2.ko", "cnss_nl.ko", "qca_cld3_qca6490.ko",
    ],
}

# The pinned generic techpack recipe advertises these alternate hardware
# variants, but the Marble vendor_dlkm manifest does not install them.
# They must not be mistaken for missing Marble module artifacts.
OPTIONAL_VARIANT_OUTPUTS = {
    "qca_cld3.ko",
    "wcd937x_dlkm.ko",
    "wcd937x_slave_dlkm.ko",
    "wsa881x_dlkm.ko",
}
EXPECTED_EXTERNAL = {
    "btpower.ko", "bt_fm_slim.ko", "qca_cld3_qca6490.ko", "camera.ko",
    "q6_dlkm.ko", "audio_prm_dlkm.ko", "audio_pkt_dlkm.ko",
    "wcd938x_dlkm.ko", "wsa883x_dlkm.ko",
}


def fail(message: str) -> None:
    raise SystemExit("FAIL: " + message)


def read_manifest(path: Path) -> list[str]:
    if not path.is_file():
        fail(f"module manifest missing: {path}")
    result = []
    for number, raw in enumerate(path.read_text().splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if not line.startswith("lib/modules/") or not line.endswith(".ko"):
            fail(f"{path}:{number}: invalid module path {line!r}")
        result.append(Path(line).name)
    if len(result) != len(set(result)):
        fail(f"{path}: duplicate module names")
    return result


def check_order(label: str, values: list[str], sequence: list[str]) -> None:
    missing = [name for name in sequence if name not in values]
    if missing:
        fail(f"{label}: load-order entries missing: {missing}")
    positions = [values.index(name) for name in sequence]
    if positions != sorted(positions):
        fail(f"{label}: dependency order is invalid: {dict(zip(sequence, positions))}")


def validate_techpack_outputs(
    manifests: dict[str, list[str]], outputs: list[str]
) -> tuple[list[str], list[str]]:
    """Return installed external outputs and explicitly optional recipe variants."""
    if len(outputs) != len(set(outputs)):
        fail("techpack.json contains duplicate module output names")

    installed = set(manifests["vendor_boot"]) | set(manifests["vendor_dlkm"])
    missing_plan = EXPECTED_EXTERNAL - set(outputs)
    if missing_plan:
        fail(f"techpack build plan lacks expected outputs: {sorted(missing_plan)}")
    missing_manifest = EXPECTED_EXTERNAL - installed
    if missing_manifest:
        fail(f"expected external modules are absent from target manifests: {sorted(missing_manifest)}")

    not_installed = set(outputs) - installed
    unclassified = not_installed - OPTIONAL_VARIANT_OUTPUTS
    if unclassified:
        fail(
            "techpack outputs are neither installed for Marble nor classified as "
            f"optional variants: {sorted(unclassified)}"
        )

    required_outputs = sorted(set(outputs) & installed)
    optional_outputs = sorted(not_installed)
    if not EXPECTED_EXTERNAL.issubset(required_outputs):
        fail("expected external hardware modules are not all part of the installed output set")
    return required_outputs, optional_outputs


def check_built_outputs(out: Path, required_outputs: list[str]) -> None:
    missing = [name for name in required_outputs if not any(out.rglob(name))]
    if missing:
        fail(f"compiled installed-module outputs missing: {sorted(missing)}")
    print(f"PASS build output: all {len(required_outputs)} installed external modules exist")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("amd_root", type=Path)
    parser.add_argument("--out", type=Path, help="prepared kernel output containing built .ko files")
    args = parser.parse_args()
    root = args.amd_root.resolve(strict=True)
    manifests = {
        "vendor_boot": read_manifest(root / "workspace/config/vendor_boot.modules"),
        "vendor_dlkm": read_manifest(root / "workspace/config/vendor_dlkm.modules"),
    }
    for group, required in REQUIRED.items():
        missing = sorted(required - set(manifests[group]))
        if missing:
            fail(f"{group}: required Marble hardware modules absent: {missing}")
        print(f"PASS {group}: {len(manifests[group])} entries; required hardware set present")
    check_order("UFS", manifests["vendor_boot"], ORDER["vendor_boot"])
    check_order("Bluetooth", manifests["vendor_dlkm"], ORDER["bluetooth"])
    check_order("Qualcomm WLAN", manifests["vendor_dlkm"], ORDER["wlan"])

    techpack = json.loads((root / "workspace/config/techpack.json").read_text())
    outputs = [name for group in techpack for name in group.get("modules", [])]
    required_outputs, optional_outputs = validate_techpack_outputs(manifests, outputs)
    print(
        f"PASS techpack: {len(techpack)} build groups, {len(outputs)} declared outputs; "
        f"{len(required_outputs)} installed Marble outputs"
    )
    if optional_outputs:
        print(f"NOTE optional non-Marble variants excluded from output gate: {optional_outputs}")

    if args.out:
        check_built_outputs(args.out.resolve(strict=True), required_outputs)
    else:
        print("NOTE no --out supplied; compiled module files were not checked")


if __name__ == "__main__":
    main()
