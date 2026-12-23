#!/usr/bin/env python3
"""Build a fail-closed, adaptive Marble ROM-port ZIP from the audited Full Fix package."""
# r5.2: use standard EROFS fragments instead of the discouraged all-fragments mode.
import argparse
import ast
import hashlib
import io
import json
import pathlib
import struct
import tempfile
import zipfile

SOURCE_SHA256 = "bbe2d03796895841f2c9d78d073940e39c062d962c65aee2e3d89385927d2262"
STAGE_SHA256 = "702dc60f616fea6cf250294b5ba68b630cc39e6356df71eadb7a9fbe3bdc1522"
BASELINE = {
    "install.sh": "4c767d0cc62cb0496e761e77e4e11a4c38e37cb39ac34c7e6a750cacda23ca7a",
    "META-INF/com/google/android/update-binary": "973a562556e91b9c07b055c2c2ad365ed1bcd6af899dd9fbb17767541e424cdb",
    "META-INF/com/google/android/updater-script": "aadb4a21a91cf06e84560ceb7ee115f76f412747cb0bbb418e5cab51c6956aa6",
    "LICENSE.AnyKernel3": "df6f65da47d459fdf2a2ef0eadb34f37d838befc91352b64a84f35507bea95cd",
    "tools/zipstore": "a9873ec0e1e648f1e7102ed4dd0d8b4a0dda8c4b17297fde793ef660e72992d2",
    "tools/lptools": "28f288a0312fecbab4422d3d425d9c973591f92400036a19d9536f7f22299d67",
    "tools/marble-tool": "1c9e39aec94e1de645882df309d2c7af14f7c3b83b6469d69ec1a663f1a3ee15",
    "tools/busybox": "c2f279d1d5640a0f327890d41cad594c0f059f3fed3f96dd72fdcc4f5e18ec02",
    "stage/recipes.py": "569727734da4a6d05b7e91e0d477de9a8c64ad696533887caa9c8677dfb8e7a9",
    "stage/image_layout.py": "4564803ce464e6b29a81c1c52f76cb56c34031092000c5133c882545be14775c",
    "stage/avbtool.py": "1183d0d19467b24b064e59191e3040260ede45f2bacaa8aa44f47be460909bb5",
    "stage/standby.py": "1e3d71b7367ee6223f205bfa314a721b4093c19d418b8a70f090bf4d24e862e0",
    "stage/compat.py": "d11b9b2d3c5808799cc52a23ab2b98497cf6fab8e6c4145169efe718844785a6",
    "stage/module_deps.py": "66ecfa99df118379636689704c04dd9d7b12e43b96b939cd61af5c2c2ecbbf96",
    "recovery/skyward-v4": "726f0cbf6c30bf144968c5fc0ff4a9c54c9085b6597e99cda23af165a12f5ad5",
    "recovery/skyward-avb-footer": "0173aadedb6073e1ecd4aa2a115b48b5c312799293c81360f95977bb762ade3d",
}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def patch_installer(data):
    actual = sha(data)
    expected = BASELINE["install.sh"]
    if actual != expected:
        raise SystemExit(f"Unexpected install.sh baseline: {actual}")
    text = data.decode("utf-8")
    old = 'test "$(size "$physical/super")" = 9663676416 || fail "Unexpected Marble super layout"'
    new = '''super_size=$(size "$physical/super") || fail "Cannot inspect physical super"
case "$super_size" in ''|0|*[!0-9]*) fail "Invalid physical super size";; esac
# Accept variable Marble super capacities, but validate LP metadata and
# retain the independent per-partition size, mapping, resize and readback guards.
test "$super_size" -ge 8589934592 && test "$super_size" -le 17179869184 ||
    fail "Unsupported Marble super capacity"
lp free >/dev/null 2>&1 || fail "Cannot read dynamic partition metadata"'''
    if text.count(old) != 1:
        raise SystemExit("super geometry guard anchor changed")
    text = text.replace(old, new, 1)
    return text.encode("utf-8")

def patch_recipes(data):
    actual = sha(data)
    expected = BASELINE["stage/recipes.py"]
    if actual != expected:
        raise SystemExit("Unexpected recipes.py baseline: " + actual)
    text = data.decode("utf-8")
    old = '''    args = [mkfs, "--quiet", "--tar=f", ("-zlz4hc,9" if partition == "vendor_dlkm" else "-zlz4hc,level=12"), "-T", "1230768000",
            "--mkfs-time", "--preserve-mtime", f"--mount-point=/{partition}", output, "/proc/self/fd/0"]'''
    new = '''    args = [mkfs, "--quiet", "--tar=f", "-zlz4hc,level=12"]
    if partition == "vendor_dlkm":
        # Keep 64 KiB BIG_PCLUSTER. Use normal tail/small-file fragments,
        # not all-fragments (which packs every whole file and is discouraged
        # for normal runtime use). Dedupe applies to fragment data.
        # fs_stage must still mount and inventory the completed image before
        # any partition write; unsupported EROFS is a hard, no-write failure.
        args += ["-C65536", "-Efragments,dedupe"]
    args += ["-T", "1230768000", "--mkfs-time", "--preserve-mtime",
             f"--mount-point=/{partition}", output, "/proc/self/fd/0"]'''
    if text.count(old) != 1:
        raise SystemExit("vendor_dlkm EROFS compressor anchor changed")
    text = text.replace(old, new, 1)
    compile(text, "stage/recipes.py", "exec")
    if ('"-C65536"' not in text or '"-Efragments,dedupe"' not in text
            or '"-Eall-fragments,dedupe"' in text or '"-zlz4hc,9"' in text):
        raise SystemExit("vendor_dlkm compression policy regression")
    return text.encode("utf-8")

def patch_stage(data):
    actual = sha(data)
    if actual != STAGE_SHA256:
        raise SystemExit(f"Unexpected stage.py baseline: {actual}")
    text = data.decode("utf-8")

    old_detect = '''    if count == 1 and trees == 1 and page in (2048, 4096):
        prefix = "profiles/" + ("hypert-os406-marble" if page == 2048 else "os2-215-marble") + "/"
    elif (count, trees) in ((44, 14), (9, 4)) and page == 4096:
        prefix = ""
    else:
        raise ValueError("Incompatible DTBO and vendor_boot layout")
'''
    new_detect = '''    if not 1 <= trees <= 128:
        raise ValueError("Invalid Marble vendor_boot DTB tree count")
    if page not in (512, 1024, 2048, 4096, 8192, 16384, 32768, 65536):
        raise ValueError("Unsupported DTBO page size")
    if count == 1 and trees == 1 and page in (2048, 4096):
        prefix = "profiles/" + ("hypert-os406-marble" if page == 2048 else "os2-215-marble") + "/"
    else:
        # Unknown ROM ports keep their own DTBO and vendor_boot DTB.
        prefix = ""
'''
    if text.count(old_detect) != 1:
        raise SystemExit("detect() layout anchor changed")
    text = text.replace(old_detect, new_detect, 1)

    old_early = '''    if not prefix:
        return
'''
    if text.count(old_early) != 1:
        raise SystemExit("profile helper anchor changed")
    text = text.replace(old_early, '''    if not prefix:
        return ""
''', 1)

    old_match = '''    if actual_dtbo not in accepted_dtbo:
        raise ValueError("Installed DTBO does not match the selected ROM profile")

    accepted_vendor_boot_dtbs = {
        profile["vendor_boot_dtb_sha256"],
        target_dtb_hash,
    }
    if input_dtb not in accepted_vendor_boot_dtbs:
        raise ValueError("Installed vendor_boot DTB does not match the selected ROM profile")
'''
    new_match = '''    if actual_dtbo not in accepted_dtbo:
        # Never apply a different ROM's overlay. Use generic mode and retain
        # the currently installed DTBO and vendor_boot DTB.
        return ""

    accepted_vendor_boot_dtbs = {
        profile["vendor_boot_dtb_sha256"],
        target_dtb_hash,
    }
    if input_dtb not in accepted_vendor_boot_dtbs:
        return ""
    return prefix
'''
    if text.count(old_match) != 1:
        raise SystemExit("profile matching anchor changed")
    text = text.replace(old_match, new_match, 1)

    helper_anchor = '''def check_installed_rom(source, limits, config, profile=None, *, overwrite=False):
'''
    helper_code = '''def avb_verification_disabled(flags):
    """AVB flag 0x2 disables verification and descriptor processing."""
    return bool(flags & 0x2)


def prepare_dtbo_payload(source, archive, prefix, config, profile, old_desc, hdr, limits, output):
    """Use an exact ROM profile or retain the installed DTBO payload."""
    if not prefix:
        descriptor = only_hash(old_desc, "dtbo")
        if hdr.flags != 3:
            guard_old_image(source["dtbo"], descriptor)
        if not 0 < descriptor.image_size <= limits["dtbo"]:
            raise ValueError("Invalid installed DTBO AVB image size")
        with source["dtbo"].open("rb") as stream:
            payload = stream.read(descriptor.image_size)
        if len(payload) != descriptor.image_size:
            raise ValueError("Installed DTBO payload is truncated")
        output.write_bytes(payload)
        print("Generic Marble port: preserving installed DTBO and vendor_boot DTB.", flush=True)
        return

    member = prefix + "dtbo"
    copy_member(archive, member, output)
    if hashlib.sha256(output.read_bytes()).hexdigest() != config["dtbo_files"][member]:
        raise ValueError("DTBO digest mismatch")
    if hashlib.sha256(output.read_bytes()).hexdigest() != profile["trees"]["dtbo"]:
        raise ValueError("Corrupt profile DTBO")


'''
    if text.count(helper_anchor) != 1:
        raise SystemExit("stage helper insertion point changed")
    text = text.replace(helper_anchor, helper_code + helper_anchor, 1)

    old_disabled = '''    already_disabled = config.get("preserve_disabled_avb") is True and hdr.flags == 3'''
    new_disabled = '''    already_disabled = config.get("preserve_disabled_avb") is True and avb_verification_disabled(hdr.flags)'''
    if text.count(old_disabled) != 2:
        raise SystemExit("AVB disabled-state anchors changed")
    text = text.replace(old_disabled, new_disabled)

    old_flags = '''        if header.flags not in ((0, 3) if already_disabled else (0,)) or header.public_key_metadata_size:'''
    new_flags = '''        if header.flags not in ((0, 2, 3) if already_disabled else (0,)) or header.public_key_metadata_size:'''
    if text.count(old_flags) != 1:
        raise SystemExit("AVB header-flags policy anchor changed")
    text = text.replace(old_flags, new_flags, 1)

    old_preserve = '''        if original[:4] != b"AVB0" or struct.unpack_from(">I", original, 120)[0] != 3:'''
    new_preserve = '''        original_flags = struct.unpack_from(">I", original, 120)[0] if original[:4] == b"AVB0" else -1
        if original_flags != hdr.flags or not avb_verification_disabled(original_flags):'''
    if text.count(old_preserve) != 1:
        raise SystemExit("Preserved vbmeta flag check anchor changed")
    text = text.replace(old_preserve, new_preserve, 1)

    old_call = '''    overwrite, prefix, input_dtb = detect(source, limits)
    validate_profile_source(source, archive, prefix, input_dtb)
    mode = install_mode(overwrite, source, private)
'''
    new_call = '''    overwrite, prefix, input_dtb = detect(source, limits)
    prefix = validate_profile_source(source, archive, prefix, input_dtb)
    mode = install_mode(overwrite, source, private)
'''
    if text.count(old_call) != 1:
        raise SystemExit("stage() profile call anchor changed")
    text = text.replace(old_call, new_call, 1)

    old_dtbo = '''    exact = not prefix and limits["dtbo"] == 25165824
    member = prefix + "dtbo" if prefix else ("hardware/HyperT.img" if exact else "hardware/dtbo")
    copy_member(archive, member, target("dtbo"))
    if hashlib.sha256(target("dtbo").read_bytes()).hexdigest() != config["dtbo_files"][member]:
        raise ValueError("DTBO digest mismatch")
    if profile and hashlib.sha256(target("dtbo").read_bytes()).hexdigest() != profile["trees"]["dtbo"]:
        raise ValueError("Corrupt profile DTBO")
    if exact:
        with target("dtbo").open("rb") as f:
            if digest(f, limits["dtbo"]).hex() != "534314b025c7c039e57fc90307218a09e53a32d36bbcb47f964f6c06c8cdfca8":
                raise ValueError("HyperT DTBO mismatch")
        avb("verify_image", "--image", target("dtbo"))
'''
    new_dtbo = '''    prepare_dtbo_payload(source, archive, prefix, config, profile, old_desc, hdr,
                         limits, target("dtbo"))
'''
    if text.count(old_dtbo) != 1:
        raise SystemExit("DTBO staging block changed")
    text = text.replace(old_dtbo, new_dtbo, 1)

    old_changed = '''    changed = {name: only_hash(avb_info(target(name))[1], name) if name == "dtbo" and exact else sign_image(target(name), name, only_hash(old_desc, name), limits[name],
                                use_hash_footer=(replace_module_sets or profile is not None) and
                                                hdr.flags == 3 and name == "vendor")
               for name in image_parts}
'''
    new_changed = '''    changed = {name: sign_image(target(name), name, only_hash(old_desc, name), limits[name],
                                use_hash_footer=(replace_module_sets or profile is not None) and
                                                hdr.flags == 3 and name == "vendor")
               for name in image_parts}
'''
    if text.count(old_changed) != 1:
        raise SystemExit("AVB changed-image block changed")
    text = text.replace(old_changed, new_changed, 1)

    old_inspect = '''            result, prefix, input_dtb = detect(source, limits)
            validate_profile_source(source, archive, prefix, input_dtb)
            print(install_mode(result, source, args.private))
'''
    new_inspect = '''            result, prefix, input_dtb = detect(source, limits)
            prefix = validate_profile_source(source, archive, prefix, input_dtb)
            print(install_mode(result, source, args.private))
'''
    if text.count(old_inspect) != 1:
        raise SystemExit("--inspect profile call anchor changed")
    text = text.replace(old_inspect, new_inspect, 1)

    compile(text, "stage/stage.py", "exec")
    return text.encode("utf-8")

def extract_function(source, name):
    tree = ast.parse(source.decode("utf-8") if isinstance(source, bytes) else source)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise SystemExit(f"Missing function {name}")

def test_runtime_helpers(stage_bytes, source_zip):
    policy_node = extract_function(stage_bytes, "avb_verification_disabled")
    policy_ns = {}
    exec(compile(ast.Module(body=[policy_node], type_ignores=[]), "<avb-policy-test>", "exec"), policy_ns)
    policy = policy_ns["avb_verification_disabled"]
    for flags, expected in ((0, False), (1, False), (2, True), (3, True)):
        if policy(flags) is not expected:
            raise SystemExit(f"AVB verification-disabled policy failed for flags={flags:#x}")
    if "if already_disabled or name not in FIXED or name == \"vbmeta_system\":" not in stage_bytes.decode("utf-8"):
        raise SystemExit("Disabled-verification fixed-partition extent guard changed")
    # The exact two existing profiles still resolve, but a mismatched ROM
    # falls back to local DTBO/DTB preservation instead of receiving them.
    ns = {"json": json, "hashlib": hashlib, "struct": struct}
    node = extract_function(stage_bytes, "validate_profile_source")
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<profile-test>", "exec"), ns)
    validate = ns["validate_profile_source"]

    with tempfile.TemporaryDirectory() as td:
        dtbo_path = pathlib.Path(td) / "dtbo"
        prefix = "profiles/hypert-os406-marble/"
        profile = json.loads(source_zip.read(prefix + "profile.json"))
        target_dtbo = source_zip.read(prefix + "dtbo")
        target_dtb = source_zip.read(prefix + "dtb")
        class Archive:
            def read(self, name):
                return source_zip.read(name)
        dtbo_path.write_bytes(target_dtbo)
        accepted = validate({"dtbo": dtbo_path}, Archive(), prefix, sha(target_dtb))
        if accepted != prefix:
            raise SystemExit("Exact HyperT profile no longer resolves")
        dtbo_path.write_bytes(source_zip.read("hardware/dtbo"))
        fallback = validate({"dtbo": dtbo_path}, Archive(), prefix, sha(b"other-port-dtb"))
        if fallback != "":
            raise SystemExit("Mismatched port profile did not fall back to generic mode")

    # Generic mode copies only the installed DTBO's AVB payload; exact profile
    # mode continues to use the packaged, digest-pinned DTBO.
    helper_ns = {"hashlib": hashlib, "print": lambda *a, **k: None}
    class Descriptor:
        image_size = 96
    class Header:
        flags = 0
    helper_ns.update({
        "only_hash": lambda descs, name: Descriptor(),
        "guard_old_image": lambda path, descriptor: None,
        "copy_member": lambda archive, member, output: output.write_bytes(archive.read(member)),
    })
    node = extract_function(stage_bytes, "prepare_dtbo_payload")
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<dtbo-test>", "exec"), helper_ns)
    prepare = helper_ns["prepare_dtbo_payload"]
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        original = root / "installed-dtbo"
        output = root / "staged-dtbo"
        original.write_bytes(b"D" * 96 + b"old-avb-footer")
        prepare({"dtbo": original}, None, "", {}, None, [], Header(),
                {"dtbo": 4096}, output)
        if output.read_bytes() != b"D" * 96:
            raise SystemExit("Generic mode did not preserve the installed DTBO payload")
        class ProfileArchive:
            def read(self, name):
                return b"P" * 64
        packaged = b"P" * 64
        profile = {"trees": {"dtbo": sha(packaged)}}
        config = {"dtbo_files": {"profiles/test/dtbo": sha(packaged)}}
        prepare({}, ProfileArchive(), "profiles/test/", config, profile, [], Header(),
                {"dtbo": 4096}, output)
        if output.read_bytes() != packaged:
            raise SystemExit("Exact profile DTBO path changed")

    # Exercise a valid multi-overlay DTBO layout that was previously rejected.
    compat_src = source_zip.read("stage/compat.py").decode("utf-8")
    ctree = ast.parse(compat_src)
    cfuncs = [n for n in ctree.body if isinstance(n, ast.FunctionDef)
              and n.name in ("fdt_size", "dtbo_fingerprint")]
    cns = {"hashlib": hashlib, "struct": struct}
    exec(compile(ast.Module(body=cfuncs, type_ignores=[]), "<compat-test>", "exec"), cns)

    def fdt_blob():
        payload = b"36_02_0a 36_0d_0b".ljust(24, b"\0")
        return struct.pack(">10I", 0xD00DFEED, 64, 40, 48, 0, 17, 16, 0, 0, 0) + payload

    blobs = [fdt_blob(), fdt_blob(), fdt_blob()]
    count, page, offset = len(blobs), 8192, 32 + 32 * len(blobs)
    total = offset + sum(map(len, blobs))
    table = bytearray(struct.pack(">8I", 0xD7B7AB1E, total, 32, 32, count, 32, page, 0))
    pos = offset
    for blob in blobs:
        table.extend(struct.pack(">8I", len(blob), pos, 0, 0, 0, 0, 0, 0))
        pos += len(blob)
    table.extend(b"".join(blobs))
    with tempfile.TemporaryDirectory() as td:
        path = pathlib.Path(td) / "dtbo.img"
        path.write_bytes(table)
        cns["dtbo_fingerprint"](path)

    detect_ns = {
        "struct": struct, "hashlib": hashlib,
        "kernel_name": lambda data: "5.10.214-marble",
        "avb_info": lambda path: (Header(), [], b""),
        "vendor_parts": lambda data: (None, None, fdt_blob() + fdt_blob()),
        "compat": type("Compat", (), {
            "dtbo_fingerprint": staticmethod(cns["dtbo_fingerprint"]),
            "fdt_size": staticmethod(cns["fdt_size"]),
        })(),
    }
    node = extract_function(stage_bytes, "detect")
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<detect-test>", "exec"), detect_ns)
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        boot = bytearray(4096 + 64)
        boot[:8] = b"ANDROID!"
        struct.pack_into("<I", boot, 8, 64)
        struct.pack_into("<I", boot, 40, 4)
        (root / "boot").write_bytes(boot)
        dtb = fdt_blob() + fdt_blob()
        (root / "vendor_boot").write_bytes(b"\0" * len(dtb))
        (root / "dtbo").write_bytes(table)
        result = detect_ns["detect"](
            {"boot": root / "boot", "vendor_boot": root / "vendor_boot", "dtbo": root / "dtbo"},
            {"boot": 8192, "vendor_boot": len(dtb), "dtbo": 4096})
        if result[1] != "":
            raise SystemExit("Valid generic multi-overlay port was not accepted")
    print("Universal port tests passed: exact profiles, profile fallback, DTBO preservation, generic multi-overlay layout.")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    source_path = pathlib.Path(args.source)
    output_path = pathlib.Path(args.output)
    raw = source_path.read_bytes()
    if sha(raw) != SOURCE_SHA256:
        raise SystemExit(f"Full Fix source ZIP digest mismatch: {sha(raw)}")

    with zipfile.ZipFile(source_path) as src:
        if src.testzip() is not None:
            raise SystemExit("Source ZIP integrity failure")
        names = [item.filename for item in src.infolist()]
        if len(names) != len(set(names)):
            raise SystemExit("Duplicate ZIP paths")
        if any(n.startswith("/") or ".." in pathlib.PurePosixPath(n).parts for n in names):
            raise SystemExit("Unsafe ZIP path")
        for name, expected in BASELINE.items():
            if sha(src.read(name)) != expected:
                raise SystemExit(f"Installer/Recovery baseline mismatch: {name}")
        profile = json.loads(src.read("profile.json"))
        for variant in ("nova", "rootless"):
            binding = profile["run50836339879"][variant]
            if sha(src.read(f"kernels/{variant}")) != binding["image"]:
                raise SystemExit(f"{variant}: Image digest does not match profile binding")
            if sha(src.read(f"payload/{variant}/components.zip")) != binding["components"]:
                raise SystemExit(f"{variant}: component digest does not match profile binding")
            if sha(src.read(f"payload/{variant}/module-layout.json")) != binding["layout"]:
                raise SystemExit(f"{variant}: module-layout digest does not match profile binding")

        stage_out = patch_stage(src.read("stage/stage.py"))
        recipes_out = patch_recipes(src.read("stage/recipes.py"))
        installer_out = patch_installer(src.read("install.sh"))
        test_runtime_helpers(stage_out, src)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output_path, "w", allowZip64=True) as dst:
            for info in src.infolist():
                if info.filename == "stage/stage.py":
                    blob = stage_out
                elif info.filename == "stage/recipes.py":
                    blob = recipes_out
                elif info.filename == "install.sh":
                    blob = installer_out
                else:
                    blob = src.read(info)
                dst.writestr(info, blob, compress_type=info.compress_type, compresslevel=6)

    with zipfile.ZipFile(source_path) as src, zipfile.ZipFile(output_path) as dst:
        if dst.testzip() is not None:
            raise SystemExit("Universal ZIP integrity failure")
        if [i.filename for i in src.infolist()] != [i.filename for i in dst.infolist()]:
            raise SystemExit("ZIP entry names/order changed")
        changed = []
        for info in src.infolist():
            before, after = src.read(info.filename), dst.read(info.filename)
            if before != after:
                if info.filename not in ("install.sh", "stage/stage.py", "stage/recipes.py"):
                    raise SystemExit(f"Unexpected changed payload: {info.filename}")
                changed.append(info.filename)
        if changed != ["install.sh", "stage/stage.py", "stage/recipes.py"]:
            raise SystemExit(f"Unexpected modified-file set: {changed}")
        for name, expected in BASELINE.items():
            if name not in ("install.sh", "stage/recipes.py") and sha(dst.read(name)) != expected:
                raise SystemExit(f"Final installer/Recovery regression: {name}")
        final_installer = dst.read("install.sh").decode("utf-8")
        if "9663676416" in final_installer or "lp free >/dev/null 2>&1" not in final_installer:
            raise SystemExit("Final installer still pins super geometry or lost LP metadata validation")
        print("UNIVERSAL_ZIP_OK")
        print("Entries:", len(dst.infolist()), "Changed members: install.sh, stage/stage.py, stage/recipes.py")
        print("SHA-256:", sha(output_path.read_bytes()))
        print("Size:", output_path.stat().st_size)

if __name__ == "__main__":
    main()
