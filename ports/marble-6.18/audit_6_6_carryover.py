#!/usr/bin/env python3
"""Verify selected Marble 6.6 fixes after their 6.18-specific adaptations.

USB fixes already exist in the pinned donor. UFS DDR/CGC are adapted by
apply_6_6_ufs_fixes.py. This script checks the prepared tree, not patch intent.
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
    start="static void ufs_qcom_enable_hw_clk_gating",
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
    "Goodix TEE releases device_list_lock on the shared error path",
    "drivers/input/fingerprint/goodix_tee/gf_spi.c",
    "open_error1:\n\tmutex_unlock(&device_list_lock);\n\treturn err;",
    start="static int gf_open(",
    end="#ifdef GF_FASYNC",
)
gf_open = section(
    "drivers/input/fingerprint/goodix_tee/gf_spi.c",
    "static int gf_open(",
    "#ifdef GF_FASYNC",
)
if "\\t\\t\\tmutex_unlock(&device_list_lock);" in gf_open:
    raise SystemExit("FAIL: Goodix TEE still unlocks individual branches before shared unwind")

require(
    "FPC notifier worker is gated by prepared state and cookie validity",
    "drivers/input/fingerprint/fpc_1540/fpc1020_tee.c",
    "if (!fpc1020->prepared || !IS_ERR_OR_NULL(cookie))",
    start="static void fpc_register_panel_notifier_work(",
    end="\n///////////////////////",
)
require(
    "FPC notifier worker releases its device-tree node",
    "drivers/input/fingerprint/fpc_1540/fpc1020_tee.c",
    "of_node_put(node);",
    start="static void fpc_register_panel_notifier_work(",
    end="\n///////////////////////",
)
require(
    "FPC disable path cancels work and unregisters the panel notifier before IRQ teardown",
    "drivers/input/fingerprint/fpc_1540/fpc1020_tee.c",
    "panel_event_notifier_unregister(cookie);",
    start="static int device_prepare(",
    end="static void fpc_screen_state_for_fingerprint_callback",
    before="rc = irq_setup(fpc1020, false);",
)
require(
    "FPC remove cancels delayed work before destroying its queue",
    "drivers/input/fingerprint/fpc_1540/fpc1020_tee.c",
    "cancel_delayed_work_sync(&fpc1020->screen_state_dw);",
    start="static void fpc1020_remove(",
    end="static const struct of_device_id fpc1020_of_match",
    before="destroy_workqueue(fpc1020->screen_state_wq);",
)
require(
    "Thermal sysfs show uses fixed-format output",
    "drivers/thermal/mi_thermal_interface.c",
    'return sysfs_emit(buf, "%s", boost_buf);',
)
require(
    "Thermal USB supply reference is released",
    "drivers/thermal/mi_thermal_interface.c",
    "power_supply_put(usb_psy);",
)
require(
    "Thermal USB notifier is unregistered on exit",
    "drivers/thermal/mi_thermal_interface.c",
    "power_supply_unreg_notifier(&usb_state.psy_nb);",
)
require(
    "Thermal panel lookup releases its OF node",
    "drivers/thermal/mi_thermal_interface.c",
    "of_node_put(node);",
)
qti = "drivers/power/supply/qti_battery_charger_xiaomi.c"
require("QTI wireless debug input is bounded", qti, "min(count, sizeof(req_msg.data) - 1)")
require("QTI digest store rejects zero-length input", qti, "if (!count)\n\t\treturn -EINVAL;", start="static ssize_t verify_digest_store(", end="static ssize_t ")
require("QTI VDM command parse is bounded", qti, 'sscanf(buf, "%d,%63s"')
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
print("  N/A UFS vdd_hba notifier: not present in ACK 6.18 generic driver")
