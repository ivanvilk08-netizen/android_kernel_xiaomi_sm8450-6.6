#!/usr/bin/env python3
"""Port reviewed 6.6 fingerprint lifecycle fixes onto the pinned 6.18 donor code."""
from pathlib import Path
import sys

def once(src: str, old: str, new: str, label: str) -> str:
    count = src.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one exact anchor, found {count}")
    return src.replace(old, new, 1)

def patch_goodix(path: Path) -> None:
    src = path.read_text()
    start = src.find("static int gf_open(struct inode *inode, struct file *filp)")
    end = src.find("\n#ifdef GF_FASYNC", start)
    if start < 0 or end < 0:
        raise SystemExit("Goodix gf_open function boundaries changed")
    fn = src[start:end]
    branch_unlock = "\t\t\tmutex_unlock(&device_list_lock);\n"
    common_bad = "open_error1:\n\treturn err;"
    common_good = "open_error1:\n\tmutex_unlock(&device_list_lock);\n\treturn err;"
    branch_count = fn.count(branch_unlock)
    if branch_count == 3 and fn.count(common_bad) == 1:
        fn = fn.replace(branch_unlock, "")
        fn = once(fn, common_bad, common_good, "Goodix shared error unwind")
        src = src[:start] + fn + src[end:]
        path.write_text(src)
        print("PASS Goodix TEE: all gf_open error paths now unlock at shared unwind")
    elif branch_count == 0 and fn.count(common_good) == 1:
        print("PASS Goodix TEE: shared gf_open error unlock already present")
    else:
        raise SystemExit(
            "Goodix gf_open has an unreviewed lock state "
            f"(branch unlocks={branch_count}, common fixed={fn.count(common_good)})"
        )

def patch_fpc(path: Path) -> None:
    src = path.read_text()

    src = once(
        src,
        "\tstruct workqueue_struct *screen_state_wq;\n"
        "\tstruct delayed_work screen_state_dw;\n"
        "\tbool fb_black;",
        "\tstruct workqueue_struct *screen_state_wq;\n"
        "\tstruct delayed_work screen_state_dw;\n"
        "\tint panel_retry_count;\n"
        "\tbool fb_black;",
        "FPC per-device panel retry counter",
    )

    src = once(
        src,
        "\t\tif (fpc1020->screen_state_wq) {\n"
        "\t\t\tqueue_delayed_work(fpc1020->screen_state_wq,\n"
        "\t\t\t\t\t   &fpc1020->screen_state_dw, 5 * HZ);",
        "\t\tif (fpc1020->screen_state_wq) {\n"
        "\t\t\tfpc1020->panel_retry_count = 0;\n"
        "\t\t\tqueue_delayed_work(fpc1020->screen_state_wq,\n"
        "\t\t\t\t\t   &fpc1020->screen_state_dw, 0);",
        "FPC immediate notifier registration on prepare",
    )

    disable_old = "} else if (!enable && fpc1020->prepared) {\n\t\trc = irq_setup(fpc1020, false);"
    disable_new = (
        "} else if (!enable && fpc1020->prepared) {\n"
        "\t\tfpc1020->prepared = false;\n"
        "#ifndef FPC_DRM_INTERFACE_WA\n"
        "\t\tif (fpc1020->screen_state_wq) {\n"
        "\t\t\tcancel_delayed_work_sync(&fpc1020->screen_state_dw);\n"
        "\t\t\tpr_info(\"%s:cancel_delayed_work_sync\\n\", __func__);\n"
        "\t\t}\n"
        "\t\tif (!IS_ERR_OR_NULL(cookie)) {\n"
        "\t\t\tpanel_event_notifier_unregister(cookie);\n"
        "\t\t\tcookie = NULL;\n"
        "\t\t\tactive_panel = NULL;\n"
        "\t\t\tpr_info(\"%s:panel_event_notifier_unregister\\n\", __func__);\n"
        "\t\t}\n"
        "#endif\n"
        "\t\trc = irq_setup(fpc1020, false);"
    )
    src = once(src, disable_old, disable_new, "FPC disable notifier teardown")

    late_cancel = (
        "#ifndef FPC_DRM_INTERFACE_WA\n"
        "\t\tif (fpc1020->screen_state_wq) {\n"
        "\t\t\tcancel_delayed_work_sync(&fpc1020->screen_state_dw);\n"
        "\t\t\tpr_info(\"%s:cancel_delayed_work_sync\\n\", __func__);\n"
        "\t\t}\n"
        "#endif\n"
    )
    src = once(src, late_cancel, "", "FPC late cancellation removal")

    worker_start = "static void fpc_register_panel_notifier_work(struct work_struct *work)\n{"
    worker_end = "\n///////////////////////"
    start = src.find(worker_start)
    end = src.find(worker_end, start)
    if start < 0 or end < 0:
        raise SystemExit("FPC panel notifier worker boundaries changed")
    worker = """static void fpc_register_panel_notifier_work(struct work_struct *work)
{
\tstruct fpc1020_data *fpc1020 =
\t\tcontainer_of(work, struct fpc1020_data, screen_state_dw.work);
\tstruct device_node *node;

\tif (!fpc1020->prepared || !IS_ERR_OR_NULL(cookie))
\t\treturn;

\tnode = of_find_node_by_name(NULL, "fingerprint-screen");
\tif (!node) {
\t\tpr_err("%s ERROR: Cannot find node with panel!\\n", __func__);
\t\treturn;
\t}

\tfpc_check_panel(node);
\tof_node_put(node);
\tif (active_panel) {
\t\tpr_info("success to get active panel, retry times = %d",
\t\t\tfpc1020->panel_retry_count);
\t\tcookie = panel_event_notifier_register(
\t\t\tPANEL_EVENT_NOTIFICATION_PRIMARY,
\t\t\tPANEL_EVENT_NOTIFIER_CLIENT_FINGERPRINT,
\t\t\tactive_panel,
\t\t\tfpc_screen_state_for_fingerprint_callback,
\t\t\t(void *)fpc1020);
\t\tif (IS_ERR(cookie)) {
\t\t\tpr_err("%s:Failed to register for active_panel events: %ld\\n",
\t\t\t       __func__, PTR_ERR(cookie));
\t\t\tcookie = NULL;
\t\t} else {
\t\t\tpr_info("%s:active_panel_event_notifier_register register succeed\\n",
\t\t\t\t__func__);
\t\t\treturn;
\t\t}
\t}

\tif (fpc1020->panel_retry_count++ < 15) {
\t\tpr_info("Failed to register panel notifier, retrying (%d/15)\\n",
\t\t\tfpc1020->panel_retry_count);
\t\tqueue_delayed_work(fpc1020->screen_state_wq,
\t\t\t\t   &fpc1020->screen_state_dw, 1 * HZ);
\t} else {
\t\tpr_err("Failed to register panel notifier, not try\\n");
\t}
}
"""
    src = src[:start] + worker + src[end:]

    src = once(
        src,
        "\tif (of_property_read_bool(dev->of_node, \"fpc,enable-on-boot\")) {\n"
        "\t\tdev_info(dev, \"Enabling hardware\\n\");\n"
        "\t\t(void)device_prepare(fpc1020, true);\n"
        "\t}\n"
        "\tfpc1020->fb_black = false;\n"
        "\tfpc1020->wait_finger_down = false;\n",
        "\tif (of_property_read_bool(dev->of_node, \"fpc,enable-on-boot\")) {\n"
        "\t\tdev_info(dev, \"Enabling hardware\\n\");\n"
        "\t\t(void)device_prepare(fpc1020, true);\n"
        "\t}\n"
        "\tfpc1020->fb_black = false;\n"
        "\tfpc1020->wait_finger_down = false;\n"
        "\tfpc1020->panel_retry_count = 0;\n",
        "FPC probe retry counter initialization",
    )

    remove_start = src.find("static void fpc1020_remove(struct platform_device *pdev)")
    remove_end = src.find("\nstatic const struct of_device_id fpc1020_of_match[]", remove_start)
    if remove_start < 0 or remove_end < 0:
        raise SystemExit("FPC remove function boundaries changed")
    remove_fn = src[remove_start:remove_end]
    old_block = (
        "#ifndef FPC_DRM_INTERFACE_WA\n"
        "\tif (fpc1020->screen_state_wq) {\n"
        "\t\tdestroy_workqueue(fpc1020->screen_state_wq);\n"
        "\t}\n"
        "\n"
        "\tif (active_panel && !IS_ERR(cookie)) {\n"
        "\t\tpanel_event_notifier_unregister(cookie);\n"
        "\t\tpr_info(\"%s:panel_event_notifier_unregister\\n\", __func__);\n"
        "\t} else {\n"
        "\t\tpr_err(\"%s:active_panel_event_notifier_unregister falt\\n\",\n"
        "\t\t       __func__);\n"
        "\t}\n"
        "#endif"
    )
    new_block = (
        "#ifndef FPC_DRM_INTERFACE_WA\n"
        "\tif (fpc1020->screen_state_wq) {\n"
        "\t\tcancel_delayed_work_sync(&fpc1020->screen_state_dw);\n"
        "\t\tdestroy_workqueue(fpc1020->screen_state_wq);\n"
        "\t\tfpc1020->screen_state_wq = NULL;\n"
        "\t}\n"
        "\tif (!IS_ERR_OR_NULL(cookie)) {\n"
        "\t\tpanel_event_notifier_unregister(cookie);\n"
        "\t\tcookie = NULL;\n"
        "\t\tactive_panel = NULL;\n"
        "\t\tpr_info(\"%s:panel_event_notifier_unregister\\n\", __func__);\n"
        "\t}\n"
        "#endif"
    )
    remove_fn = once(remove_fn, old_block, new_block, "FPC remove workqueue/notifier teardown")
    src = src[:remove_start] + remove_fn + src[remove_end:]
    path.write_text(src)
    print("PASS FPC1540: per-device retry, node release, disable/remove teardown restored")

def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: apply_6_6_fingerprint_fixes.py <prepared-common-tree>")
    root = Path(sys.argv[1]).resolve()
    patch_goodix(root / "drivers/input/fingerprint/goodix_tee/gf_spi.c")
    patch_fpc(root / "drivers/input/fingerprint/fpc_1540/fpc1020_tee.c")

if __name__ == "__main__":
    main()
