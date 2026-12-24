#!/usr/bin/env python3
"""Build the pinned KernelPatch image payload and apply it to a validated Nova Image."""
from __future__ import annotations
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

PINNED_COMMIT = "1c5b608916357ac86a94cc736e235db1fac4a29d"
KPM_VERSION = "0xe00"

def run(*args: str, env=None) -> None:
    print("+", " ".join(map(str, args)), flush=True)
    subprocess.run([str(x) for x in args], check=True, env=env)

def digest(path: Path) -> str:
    h = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def inspect(kptools: Path, image: Path) -> dict[str, str]:
    output = subprocess.check_output([str(kptools), "-l", "-i", str(image)], text=True)
    values = {}
    for line in output.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    if values.get("patched") != "true":
        raise SystemExit("KernelPatch inspection did not report patched=true:\n" + output)
    if values.get("version") != KPM_VERSION or values.get("arch") != "arm64":
        raise SystemExit("Unexpected KernelPatch image metadata:\n" + output)
    return values

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    image = args.image.resolve(strict=True)
    manifest = args.manifest.resolve()
    actual = subprocess.check_output(
        ["git", "-C", str(source), "rev-parse", "HEAD"], text=True
    ).strip()
    if actual != PINNED_COMMIT:
        raise SystemExit(f"KernelPatch source pin mismatch: {actual} != {PINNED_COMMIT}")
    kernel = source / "kernel"
    tools_source = source / "tools"
    kpimg = kernel / "kpimg"
    run("make", "-C", str(kernel), "clean", "TARGET_COMPILE=aarch64-linux-gnu-",
        env=os.environ.copy())
    build_env = os.environ.copy()
    build_env["SOURCE_DATE_EPOCH"] = build_env.get("SOURCE_DATE_EPOCH", "1798060800")
    run("make", "-C", str(kernel), "-j4", "kpimg",
        "TARGET_COMPILE=aarch64-linux-gnu-",
        "CC=aarch64-linux-gnu-gcc -fno-pic -fno-pie -fno-stack-protector",
        env=build_env)
    if not kpimg.is_file() or kpimg.stat().st_size == 0:
        raise SystemExit("KernelPatch kpimg build produced no output")

    tools_build = source.parent / "kernelpatch-tools-build"
    run("cmake", "-S", str(tools_source), "-B", str(tools_build), "-DCMAKE_BUILD_TYPE=Release")
    run("cmake", "--build", str(tools_build), "-j4")
    kptools = tools_build / "kptools"
    if not kptools.is_file() or kptools.stat().st_size == 0:
        raise SystemExit("KernelPatch kptools build produced no output")

    before = digest(image)
    patched = image.with_name(image.name + ".kpm.tmp")
    if patched.exists():
        patched.unlink()
    run(kptools, "-p", "-i", image, "-k", kpimg, "-o", patched)
    metadata = inspect(kptools, patched)
    os.replace(patched, image)
    after = digest(image)
    if before == after:
        raise SystemExit("KernelPatch reported success but Image bytes did not change")

    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps({
        "repository": "https://github.com/SukiSU-Nova/SukiSU_KernelPatch_patch",
        "commit": PINNED_COMMIT,
        "kpm_image_version": KPM_VERSION,
        "image_arch": "arm64",
        "image_sha256_before": before,
        "image_sha256_after": after,
        "inspection": metadata,
    }, indent=2) + "\n")
    print("PASS KernelPatch applied and independently inspected")
    print("Image sha256 before:", before)
    print("Image sha256 after: ", after)

if __name__ == "__main__":
    main()
