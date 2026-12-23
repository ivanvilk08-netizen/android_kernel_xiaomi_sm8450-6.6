#!/usr/bin/env python3
"""Guard known marble 6.6 fixes while preparing the AMD 6.18.39 source.

This is deliberately a verifier, not a blind cherry-pick script: the pinned
AMD donor already contains these fixes. Re-applying them would duplicate or
conflict with the 6.18 port's own adaptations.
"""
from pathlib import Path
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else "common")

def section(path: str, start: str, end: str) -> str:
    text = (root / path).read_text()
    a = text.find(start)
    if a < 0:
        raise SystemExit(f"FAIL: {path}: missing function marker {start!r}")
    b = text.find(end, a + len(start))
    if b < 0:
        raise SystemExit(f"FAIL: {path}: missing end marker {end!r}")
    return text[a:b]

checks = []

def require(label: str, path: str, needle: str, *, start: str | None = None,
            end: str | None = None, before: str | None = None) -> None:
    data = section(path, start, end) if start and end else (root / path).read_text()
    pos = data.find(needle)
    if pos < 0:
        raise SystemExit(f"FAIL: {label}: {path} lacks {needle!r}")
    if before and data.find(before) < pos:
        raise SystemExit(f"FAIL: {label}: {needle!r} must precede {before!r}")
    checks.append(label)

usb = "drivers/usb/dwc3/dwc3-msm-core.c"
ufs = "drivers/ufs/host/ufs-qcom.c"

require(
    "USB peripheral stop deasserts forced VBUS",
    usb,
    "dwc3_override_vbus_status(mdwc, false);",
    start="static int dwc3_otg_start_peripheral",
    end="static ",
    before="mdwc->in_device_mode = false;",
)
require(
    "USB shutdown disconnects gadget before role NONE",
    usb,
    "usb_gadget_disconnect(dwc->gadget);",
    start="static void dwc3_msm_shutdown",
    end="static ",
    before="dwc3_msm_set_role(mdwc, USB_ROLE_NONE);",
)
require(
    "UFS DDR ICC vote uses average bandwidth",
    ufs,
    "icc_set_bw(host->icc_ddr, mem_bw, 0);",
    start="static int ufs_qcom_icc_set_bw",
    end="static ",
)
require(
    "UFS CGC policy honours disable-cgc",
    ufs,
    'of_property_read_bool(np, "disable-cgc")',
    start="static int ufs_qcom_enable_hw_clk_gating",
    end="static ",
)
require(
    "UFS vdd_hba notifier is guarded for optional regulator",
    ufs,
    "if (hba->vreg_info.vdd_hba) {",
    start="static int ufs_qcom_init",
    end="static ",
)


require(
    "USB optional wake IRQ does not emit false probe errors",
    usb,
    "platform_get_irq_byname_optional(pdev,",
    start="static int dwc3_msm_register_interrupts",
    end="static ",
)
require(
    "USB VBUS regulator propagates probe defer",
    usb,
    "return -EPROBE_DEFER;",
    start="static int vbus_regulator_get",
    end="static int dwc3_msm_probe",
)
require(
    "USB UVC composition detection is present",
    "drivers/usb/dwc3/dwc3-msm-ops.c",
    "is_uvc_function_active",
)
require(
    "eUSB2 repeater rejects unmatched OF nodes",
    "drivers/usb/repeater/repeater-i2c-eusb2.c",
    "if (!match)",
    start="static int eusb2_repeater_i2c_probe",
    end="static ",
)
require(
    "eUSB2 auto-resume capability is respected",
    "drivers/usb/phy/phy-msm-snps-eusb2.c",
    "!(phy->ur->flags & UR_AUTO_RESUME_SUPPORTED)",
    start="static int msm_eusb2_phy_set_suspend",
    end="static ",
)
require(
    "UFS PHY clock-parent failures are logged",
    "drivers/phy/qualcomm/phy-qcom-ufs.c",
    "fail rx_sym0_mux_clk",
    start="void ufs_qcom_phy_set_src_clk_h8_enter",
    end="void ufs_qcom_phy_set_src_clk_h8_exit",
)

print(f"PASS: {len(checks)}/{len(checks)} known 6.6 carry-over checks")
for item in checks:
    print(f"  PASS {item}")
