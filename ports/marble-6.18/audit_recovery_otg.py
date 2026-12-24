#!/usr/bin/env python3
"""Source-level audit of Marble Recovery USB OTG and gadget wiring."""
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
config = (root / "workspace/diag-v3.25.config").read_text().splitlines()
patch = (root / "yarp/patches/marble.patch").read_text()

required_config = (
    "CONFIG_USB_OTG=y",
    "CONFIG_USB_XHCI_HCD=y",
    "CONFIG_USB_STORAGE=y",
    "CONFIG_SCSI=y",
    "CONFIG_BLK_DEV_SD=y",
    "CONFIG_HID=y",
    "CONFIG_HID_GENERIC=y",
    "CONFIG_USB_HID=y",
    "CONFIG_INPUT_EVDEV=y",
    "CONFIG_USB_DWC3=y",
    "CONFIG_USB_DWC3_MSM=m",
    "CONFIG_USB_DWC3_DUAL_ROLE=y",
    "CONFIG_USB_XHCI_PLATFORM=y",
    "CONFIG_USB_CONFIGFS_F_FS=y",
    "CONFIG_USB_ROLE_SWITCH=y",
    "CONFIG_TYPEC_UCSI=y",
    "CONFIG_UCSI_QTI_GLINK=m",
    "CONFIG_USB_F_FS=y",
    "CONFIG_USB_CONFIGFS=y",
)
for option in required_config:
    if option not in config:
        raise SystemExit(f"FAIL: recovery OTG config missing {option}")

def added_file(path: str) -> list[str]:
    marker = f"diff --git a/{path} b/{path}"
    start = patch.find(marker)
    if start < 0:
        raise SystemExit(f"FAIL: YARP patch missing {path}")
    end = patch.find("\ndiff --git ", start + len(marker))
    block = patch[start:] if end < 0 else patch[start:end]
    return [line[1:] for line in block.splitlines()
            if line.startswith("+") and not line.startswith("+++")]

modules = added_file("recovery/root/vendor/lib/modules/modules.load.recovery")
if len(modules) != 154 or len(set(modules)) != 154:
    raise SystemExit(f"FAIL: expected 154 unique recovery modules, got {len(modules)}")
for name in ("ucsi_qti_glink.ko", "repeater-i2c-eusb2.ko",
             "phy-msm-snps-eusb2.ko", "dwc3-msm.ko"):
    if name not in modules:
        raise SystemExit(f"FAIL: recovery module list missing {name}")
if not (modules.index("ucsi_qti_glink.ko") < modules.index("repeater-i2c-eusb2.ko")
        < modules.index("phy-msm-snps-eusb2.ko") < modules.index("dwc3-msm.ko")):
    raise SystemExit("FAIL: UCSI/repeater/PHY/DWC3 recovery load order is invalid")

usb_rc = "\n".join(added_file("recovery/root/init.recovery.usb.rc"))
for needle in ("mount functionfs adb ", "mount functionfs mtp ",
               "mount functionfs fastboot ", "start marble-usb-bind",
               "property:sys.marble.modules.ready=1"):
    if needle not in usb_rc:
        raise SystemExit(f"FAIL: recovery USB init missing {needle}")
if "write /sys/bus/platform/devices/" in usb_rc:
    raise SystemExit("FAIL: recovery must not override UCSI-owned Type-C role")

bind = "\n".join(added_file("recovery/root/system/bin/marble-usb-bind.sh"))
for needle in ('/sys/class/udc/$udc', 'functions/ffs.$fn/ready',
               'printf \'%s\\n\' "$udc" > "$g/UDC"'):
    if needle not in bind:
        raise SystemExit(f"FAIL: guarded FunctionFS bind missing {needle}")

early = "\n".join(added_file("recovery/root/init.recovery.marble.rc"))
loader = "\n".join(added_file("recovery/root/system/bin/beforemodules.sh"))
if "setprop sys.marble.modules.ready 0" not in early:
    raise SystemExit("FAIL: recovery module gate is not initialized closed")
if "setprop sys.marble.modules.ready 1" not in loader or 'modprobe -d "$dir"' not in loader:
    raise SystemExit("FAIL: recovery module gate does not open after module load")

print("PASS: OTG host storage + XHCI + SCSI are enabled in the 6.18 config")
print("PASS: recovery loads UCSI, eUSB2 repeater/PHY and DWC3 in order")
print("PASS: recovery ADB/MTP/Fastboot gadget binding waits for FunctionFS readiness")
print("PASS: recovery module gate is fail-closed")
print("NOTE: source audit only; real USB host/gadget hardware validation remains required")
