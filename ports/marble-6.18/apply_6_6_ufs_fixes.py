#!/usr/bin/env python3
"""Adapt the reviewed Marble 6.6 UFS bandwidth/CGC fixes to ACK 6.18.

The 6.18 generic Qualcomm UFS driver has no vdd_hba notifier callback, so the
6.6 null-notifier guard is intentionally not transplanted. This script ports
only the two matching hardware paths and verifies the matching DT property.
"""
from pathlib import Path
import sys

def once(src: str, old: str, new: str, label: str) -> str:
    n = src.count(old)
    if n != 1:
        raise SystemExit(f"{label}: expected exactly one anchor, found {n}")
    return src.replace(old, new, 1)

def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: apply_6_6_ufs_fixes.py <prepared-common> <prepared-devicetrees>")
    common = Path(sys.argv[1]).resolve()
    dt = Path(sys.argv[2]).resolve()
    source = common / "drivers/ufs/host/ufs-qcom.c"
    header = common / "drivers/ufs/host/ufs-qcom.h"
    cape = dt / "qcom/cape.dtsi"

    for path in (source, header, cape):
        if not path.is_file():
            raise SystemExit(f"required UFS input missing: {path}")

    dts = cape.read_text()
    if "disable-cgc;" not in dts:
        raise SystemExit("Marble/Cape UFS DT lacks disable-cgc; refusing to alter CGC policy")

    src = source.read_text()
    hdr = header.read_text()

    old_bw = "icc_set_bw(host->icc_ddr, 0, mem_bw)"
    new_bw = "icc_set_bw(host->icc_ddr, mem_bw, 0)"
    if old_bw in src:
        src = once(src, old_bw, new_bw, "UFS DDR ICC average vote")
    elif new_bw not in src:
        raise SystemExit("UFS DDR ICC source drifted: neither reviewed old nor fixed call found")

    if "PA_VS_CLK_CFG_REG_MASK1" not in hdr:
        hdr = once(
            hdr,
            "#define PA_VS_CLK_CFG_REG_MASK GENMASK(8, 0)",
            "#define PA_VS_CLK_CFG_REG_MASK GENMASK(8, 0)\n#define PA_VS_CLK_CFG_REG_MASK1 0xFF",
            "UFS CGC mask definition",
        )
    elif "#define PA_VS_CLK_CFG_REG_MASK1 0xFF" not in hdr:
        raise SystemExit("UFS CGC mask exists with an unexpected definition")

    start = src.find("static void ufs_qcom_enable_hw_clk_gating(struct ufs_hba *hba)")
    end = src.find("static int ufs_qcom_hce_enable_notify", start + 1)
    if start < 0 or end < 0:
        raise SystemExit("UFS CGC function boundary changed; refusing a blind edit")
    fn = src[start:end]
    if 'of_property_read_bool(np, "disable-cgc")' not in fn:
        fn = once(
            fn,
            "{\n\tint err;",
            "{\n\tstruct device_node *np = hba->dev->of_node;\n\tint err;",
            "UFS CGC device-tree node",
        )
        fn = once(
            fn,
            "err = ufshcd_dme_rmw(hba, PA_VS_CLK_CFG_REG_MASK,\n"
            "\t\t\t     PA_VS_CLK_CFG_REG_MASK, PA_VS_CLK_CFG_REG);",
            "if (of_property_read_bool(np, \"disable-cgc\")) {\n"
            "\t\terr = ufshcd_dme_rmw(hba, PA_VS_CLK_CFG_REG_MASK,\n"
            "\t\t\t\tPA_VS_CLK_CFG_REG_MASK1, PA_VS_CLK_CFG_REG);\n"
            "\t} else {\n"
            "\t\terr = ufshcd_dme_rmw(hba, PA_VS_CLK_CFG_REG_MASK,\n"
            "\t\t\t\tPA_VS_CLK_CFG_REG_MASK, PA_VS_CLK_CFG_REG);\n"
            "\t}",
            "UFS target-specific CGC policy",
        )
        src = src[:start] + fn + src[end:]

    if old_bw in src or 'of_property_read_bool(np, "disable-cgc")' not in src:
        raise SystemExit("UFS 6.6 carry-over verification failed after edit")

    source.write_text(src)
    header.write_text(hdr)
    print("PASS UFS 6.6 carry-over adapted to ACK 6.18:")
    print("- DDR ICC vote now uses average bandwidth")
    print("- disable-cgc DT property suppresses the CGC bit for Marble/Cape")
    print("- vdd_hba notifier guard: not applicable (no such notifier in ACK 6.18 driver)")

if __name__ == "__main__":
    main()
