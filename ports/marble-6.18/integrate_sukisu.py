#!/usr/bin/env python3
"""Vendor pinned SukiSU-Nova kernel sources into the disposable Marble 6.18 tree."""
from __future__ import annotations
import argparse
from pathlib import Path
import shutil
import subprocess

PINNED_COMMIT = "4d2be92086794b33afad813e7e032dab99a97623"
PINNED_VERSION_LINE = "v3.0.0"
KERNELPATCH_COMMIT = "1c5b608916357ac86a94cc736e235db1fac4a29d"

def fail(message: str) -> None:
    raise SystemExit(f"ERROR: {message}")

def run(*args: str) -> str:
    return subprocess.check_output(args, text=True).strip()

def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--common", required=True, type=Path)
    p.add_argument("--sukisu", required=True, type=Path)
    p.add_argument("--workspace", required=True, type=Path)
    a = p.parse_args()
    common, sukisu, workspace = a.common.resolve(strict=True), a.sukisu.resolve(strict=True), a.workspace.resolve(strict=True)
    source, dest = sukisu / "kernel", common / "drivers/kernelsu"
    actual = run("git", "-C", str(sukisu), "rev-parse", "HEAD")
    if actual != PINNED_COMMIT:
        fail(f"SukiSU pin mismatch: expected {PINNED_COMMIT}, got {actual}")
    if not (source / "Kconfig").is_file() or not (source / "Kbuild").is_file():
        fail("SukiSU kernel source tree is incomplete")
    if dest.exists():
        fail(f"refusing to overwrite existing {dest}")
    def ignore(_directory: str, names: list[str]) -> set[str]:
        excluded = {".git", ".github", ".vscode", ".cache", "out", "compile_commands.json"}
        return {n for n in names if n in excluded or n.endswith((".o", ".ko", ".mod", ".cmd"))}
    shutil.copytree(source, dest, ignore=ignore)

    kconfig = common / "drivers/Kconfig"
    kt = kconfig.read_text()
    if 'source "drivers/kernelsu/Kconfig"' in kt or "config KSU" in kt:
        fail("Kconfig already contains a KernelSU integration")
    if "endmenu" not in kt:
        fail("drivers/Kconfig has no endmenu")
    before, after = kt.rsplit("endmenu", 1)
    kconfig.write_text(before + 'source "drivers/kernelsu/Kconfig"\n\nendmenu' + after)

    makefile = common / "drivers/Makefile"
    mt = makefile.read_text()
    if "kernelsu/" in mt or "CONFIG_KSU" in mt:
        fail("drivers/Makefile already contains a KernelSU integration")
    makefile.write_text(mt.rstrip() + "\n\n# SukiSU-Nova, pinned for Marble 6.18\nobj-$(CONFIG_KSU) += kernelsu/\n")

    kbuild = dest / "Kbuild"
    text = kbuild.read_text()
    start_marker = "REPO_OWNER  := shirkneko"
    slash = chr(92)
    end_marker = 'ccflags-y += -DKSU_VERSION_FULL=' + slash + '"$(KSU_VERSION_FULL)' + slash + '"'
    start, end = text.find(start_marker), text.find(end_marker)
    if start < 0 or end < start:
        fail("SukiSU Kbuild version block changed; refusing unsafe rewrite")
    end = text.find("\n", end)
    if end < 0:
        end = len(text)

    # Keep upstream manager identity/signature and 6.18 compatibility probes.
    # Replace only moving release/network lookups with deterministic pinned data.
    replacement = (
        "# Hermetic Marble build: version comes from the pinned SukiSU checkout.\n"
        "REPO_OWNER  := shirkneko\n"
        "REPO_NAME   := SukiSU\n"
        "REPO_BRANCH := main\n"
        "VERSION_BASE := 30000\n"
        "VERSION_OFFSET := 996\n"
        "KSU_SOURCE_DIR ?= $(MDIR)\n"
        'KSU_SOURCE_SHA := $(shell git -C "$(KSU_SOURCE_DIR)" rev-parse --short=8 HEAD 2>/dev/null)\n'
        'KSU_SOURCE_COUNT := $(shell git -C "$(KSU_SOURCE_DIR)" rev-list --count HEAD 2>/dev/null)\n'
        "KSU_VERSION := $(if $(strip $(KSU_SOURCE_COUNT)),$(shell expr $(VERSION_BASE) + $(KSU_SOURCE_COUNT) + $(VERSION_OFFSET)),$(VERSION_BASE))\n"
        "VERSION_TAG := 3.0.0\n"
        "KSU_VERSION_FULL := v$(VERSION_TAG)-$(if $(KSU_SOURCE_SHA),$(KSU_SOURCE_SHA),unknown)@main\n"
        "$(info -- SukiSU-Nova pinned version: $(KSU_VERSION) [$(KSU_VERSION_FULL)])\n"
        "ccflags-y += -DKSU_VERSION=$(KSU_VERSION)\n"
        "ccflags-y += -DKSU_VERSION_FULL=" + slash + '"$(KSU_VERSION_FULL)' + slash + '"'
    )
    kbuild.write_text(text[:start] + replacement + text[end:])
    rewritten = kbuild.read_text()
    required_kbuild = (
        "KSU_PACKAGE_NAME ?= com.sukisu.nova",
        "KSU_EXPECTED_SIZE ?= 0x35c",
        "KSU_EXPECTED_HASH ?= 947ae944f3de4ed4c21a7e4f7953ecf351bfa2b36239da37a34111ad29993eef",
        "KSU_IS_PR_BUILD ?= 0",
        "KSU_NEW_DCACHE_FLUSH",
        "KSU_HAS_NEW_VFS_GETATTR",
        "KSU_COMPAT_HAS_PROC_OPS",
    )
    for marker in required_kbuild:
        if marker not in rewritten:
            fail(f"upstream SukiSU Kbuild metadata/compatibility probe was lost: {marker}")
    if "RELEASE_API_BASE" in rewritten or "CURL_BIN" in rewritten or "origin/main" in rewritten:
        fail("network-based SukiSU release lookup remains in hermetic Kbuild")

    # The AMD recipe is rootless-only by default. Keep the variant isolated,
    # preserve the Nova .config across module batches, and retain the rootless guard.
    build_py = workspace / "build.py"
    build_text = build_py.read_text()
    old_variant_guard = "if v != 'rootless': raise SystemExit('rootless only')"
    if build_text.count(old_variant_guard) != 1:
        fail("workspace/build.py variant guard changed")
    if "MARBLE_VARIANT=v" not in build_text or "replace('marble_rootless_defconfig','olddefconfig')" not in build_text:
        fail("workspace/build.py no longer propagates variant or preserves .config")
    build_py.write_text(build_text.replace(
        old_variant_guard,
        "if v not in ('rootless', 'nova'): raise SystemExit('rootless or nova only')",
        1,
    ))

    batch_c = workspace / "batch-c.sh"
    batch_c_text = batch_c.read_text()
    old_guard = 'if grep -q "^CONFIG_KSU=" "$o/.config"; then exit 1; fi'
    new_guard = 'if [[ "$MARBLE_VARIANT" != nova ]] && grep -q "^CONFIG_KSU=" "$o/.config"; then exit 1; fi'
    if batch_c_text.count(old_guard) != 1:
        fail("batch-c.sh KSU guard changed; refusing unsafe module build")
    batch_c.write_text(batch_c_text.replace(old_guard, new_guard, 1))

    for item in ("core/init.c", "extension/kpm/kpm.c", "extension/susfs_extension.c",
                 "include/uapi/ksu.h", "preinit/runner/runner.c"):
        if not (dest / item).is_file():
            fail(f"pinned SukiSU source missing {item}")
    (workspace / "SUKISU-NOVA-SOURCE.txt").write_text(
        f"repository=https://github.com/SukiSU-Nova/SukiSU-Nova\nrelease_line={PINNED_VERSION_LINE}\n"
        f"ref=main\ncommit={PINNED_COMMIT}\nkernel_source=kernel/\n"
        "version_scheme=30000 + git rev-list --count HEAD + 996\n"
        f"build_version_full=v3.0.0-{actual[:8]}@main\nnetwork_version_lookup=disabled\n"
        "kernelpatch_repository=https://github.com/SukiSU-Nova/SukiSU_KernelPatch_patch\n"
        f"kernelpatch_commit={KERNELPATCH_COMMIT}\nkpm_image_version=0xe00\n"
    )
    print(f"PASS: SukiSU-Nova {PINNED_VERSION_LINE} pinned at {actual}")
    print("PASS: Kconfig/Makefile wired once; network version lookup removed")
    print("PASS: separate rootless/nova output variants")

if __name__ == "__main__":
    main()
