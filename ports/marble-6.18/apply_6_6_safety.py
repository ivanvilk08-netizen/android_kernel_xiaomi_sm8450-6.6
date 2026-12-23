#!/usr/bin/env python3
"""Rebase reviewed 6.6 QTI charger input-safety fixes onto AMD Marble 6.18.

Only changes three exact unsafe input paths in qti_battery_charger_xiaomi.c.
Fail closed if the pinned AMD 6.18 patch output has drifted.
"""
from pathlib import Path
import sys

def once(src: str, old: str, new: str, label: str) -> str:
    n = src.count(old)
    if n != 1:
        raise SystemExit(f"{label}: expected exactly one anchor, found {n}")
    return src.replace(old, new, 1)

def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: apply_6_6_safety.py <prepared-common-tree>")
    root = Path(sys.argv[1]).resolve()
    path = root / "drivers/power/supply/qti_battery_charger_xiaomi.c"
    src = path.read_text()

    safe = (
        "min(count, sizeof(req_msg.data) - 1)" in src
        and "copy_len = count;" in src
        and 'sscanf(buf, "%d,%63s"' in src
    )
    if safe:
        print("QTI charger safety fixes already present")
        return

    if ("strncpy(req_msg.data, buf, count);" not in src
            or "strncpy(kbuf_1s, buf, count - 1);" not in src
            or 'sscanf(buf, "%d,%s\\n", &cmd, buffer);' not in src):
        raise SystemExit("QTI charger source differs from the reviewed AMD 6.18 patch output")

    src = once(
        src,
        "memset(req_msg.data, '\\0', sizeof(req_msg.data));\n\tstrncpy(req_msg.data, buf, count);",
        "memset(req_msg.data, '\\0', sizeof(req_msg.data));\n\tmemcpy(req_msg.data, buf, min(count, sizeof(req_msg.data) - 1));",
        "wls_debug_store bounded copy",
    )

    start = src.index("static ssize_t verify_digest_store(")
    end = src.find("\nstatic ssize_t ", start + 1)
    if end < 0:
        raise SystemExit("verify_digest_store: next function boundary not found")
    fn = src[start:end]
    fn = once(
        fn,
        "int rc;\n\tint i;\n",
        "int rc;\n\tint i;\n\tsize_t copy_len;\n\n\tif (!count)\n\t\treturn -EINVAL;\n",
        "verify_digest_store count guard",
    )
    fn = once(
        fn,
        "strscpy(kbuf_2s, buf, 2 * BATTERY_DIGEST_LEN + 1);",
        "strscpy(kbuf_2s, buf, sizeof(kbuf_2s));",
        "verify_digest_store 2S bound",
    )
    fn = once(
        fn,
        "memset(kbuf_1s, 0, sizeof(kbuf_1s));\n\t\tstrncpy(kbuf_1s, buf, count - 1);",
        "copy_len = count;\n\t\tif (buf[copy_len - 1] == '\\n')\n\t\t\tcopy_len--;\n\t\tcopy_len = min(copy_len, sizeof(kbuf_1s) - 1);\n\t\tmemset(kbuf_1s, 0, sizeof(kbuf_1s));\n\t\tmemcpy(kbuf_1s, buf, copy_len);",
        "verify_digest_store bounded 1S copy",
    )
    src = src[:start] + fn + src[end:]

    start = src.index("static ssize_t request_vdm_cmd_store(")
    end = src.find("\nstatic ssize_t ", start + 1)
    if end < 0:
        raise SystemExit("request_vdm_cmd_store: next function boundary not found")
    fn = src[start:end]
    fn = once(
        fn,
        'unsigned char buffer[64];\n\tunsigned char data[32];\n\tint ccount;\n\n\tret = sscanf(buf, "%d,%s\\n", &cmd, buffer);\n\n\tStringToHex(buffer, data, &ccount);',
        'unsigned char buffer[64] = {0};\n\tunsigned char data[32] = {0};\n\tint ccount = 0;\n\n\tret = sscanf(buf, "%d,%63s", &cmd, buffer);\n\tif (ret < 1)\n\t\treturn -EINVAL;\n\n\tif (ret == 2)\n\t\tStringToHex(buffer, data, &ccount);',
        "request_vdm_cmd_store bounded parse",
    )
    src = src[:start] + fn + src[end:]

    if ("strncpy(req_msg.data, buf, count);" in src
            or "strncpy(kbuf_1s, buf, count - 1);" in src
            or 'sscanf(buf, "%d,%s\\n", &cmd, buffer);' in src):
        raise SystemExit("unsafe QTI charger input path remains after adaptation")

    path.write_text(src)
    print("Applied 6.6 QTI charger input-safety fixes to 6.18:")
    print("- bounded wireless debug payload copy")
    print("- zero-count and digest-buffer bounds checks")
    print("- bounded VDM parse with initialized output buffers")

if __name__ == "__main__":
    main()
