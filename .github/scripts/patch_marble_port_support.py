#!/usr/bin/env python3
"""Add guarded support for unlisted POCO F5 (marble) ROM ports."""
import ast
import hashlib
import json
import pathlib
import struct
import tempfile
import zipfile

STAGE_BASELINE = "702dc60f616fea6cf250294b5ba68b630cc39e6356df71eadb7a9fbe3bdc1522"


def patch_stage(data):
    actual = hashlib.sha256(data).hexdigest()
    if actual != STAGE_BASELINE:
        raise SystemExit(f"Unexpected Skyward stage.py baseline: {actual}")
    text = data.decode("utf-8")

    old = '''    if count == 1 and trees == 1 and page in (2048, 4096):
        prefix = "profiles/" + ("hypert-os406-marble" if page == 2048 else "os2-215-marble") + "/"
    elif (count, trees) in ((44, 14), (9, 4)) and page == 4096:
        prefix = ""
    else:
        raise ValueError("Incompatible DTBO and vendor_boot layout")
'''
    new = '''    if count == 1 and trees == 1 and page in (2048, 4096):
        prefix = "profiles/" + ("hypert-os406-marble" if page == 2048 else "os2-215-marble") + "/"
    elif 0 < count <= 128 and 0 < trees <= 128 and page in (2048, 4096):
        # Unlisted Marble ports retain their own overlay table and vendor DTB.
        prefix = ""
    else:
        raise ValueError("Incompatible Marble DTBO or vendor_boot layout")
'''
    if text.count(old) != 1:
        raise SystemExit("DTBO profile detection block changed")
    text = text.replace(old, new, 1)

    old = '''    if not prefix:
        return
'''
    new = '''    if not prefix:
        return False
'''
    if text.count(old) != 1:
        raise SystemExit("Profile validation entry changed")
    text = text.replace(old, new, 1)

    old = '''    if actual_dtbo not in accepted_dtbo:
        raise ValueError("Installed DTBO does not match the selected ROM profile")

    accepted_vendor_boot_dtbs = {
        profile["vendor_boot_dtb_sha256"],
        target_dtb_hash,
    }
    if input_dtb not in accepted_vendor_boot_dtbs:
        raise ValueError("Installed vendor_boot DTB does not match the selected ROM profile")
'''
    new = '''    accepted_vendor_boot_dtbs = {
        profile["vendor_boot_dtb_sha256"],
        target_dtb_hash,
    }
    # A structurally valid but unlisted port falls back to preserving its own
    # DTBO/DTB. Corrupt package profile payloads above remain hard failures.
    return actual_dtbo in accepted_dtbo and input_dtb in accepted_vendor_boot_dtbs
'''
    if text.count(old) != 1:
        raise SystemExit("Profile validation body changed")
    text = text.replace(old, new, 1)

    old = '''    overwrite, prefix, input_dtb = detect(source, limits)
    validate_profile_source(source, archive, prefix, input_dtb)
    mode = install_mode(overwrite, source, private)
'''
    new = '''    overwrite, prefix, input_dtb = detect(source, limits)
    if prefix and not validate_profile_source(source, archive, prefix, input_dtb):
        print("Unlisted Marble ROM port: preserving its installed DTBO and vendor_boot DTB.", flush=True)
        prefix = ""
    mode = install_mode(overwrite, source, private)
'''
    if text.count(old) != 1:
        raise SystemExit("stage() profile preflight changed")
    text = text.replace(old, new, 1)

    old = '''    exact = not prefix and limits["dtbo"] == 25165824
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
    new = '''    exact = False
    if prefix:
        member = prefix + "dtbo"
        copy_member(archive, member, target("dtbo"))
        if hashlib.sha256(target("dtbo").read_bytes()).hexdigest() != config["dtbo_files"][member]:
            raise ValueError("DTBO digest mismatch")
        if hashlib.sha256(target("dtbo").read_bytes()).hexdigest() != profile["trees"]["dtbo"]:
            raise ValueError("Corrupt profile DTBO")
    else:
        # Keep the port's own DTBO bytes; only regenerate its AVB hash footer.
        dtbo_descriptor = only_hash(old_desc, "dtbo")
        guard_old_image(source["dtbo"], dtbo_descriptor)
        with source["dtbo"].open("rb") as stream:
            original_dtbo = stream.read(dtbo_descriptor.image_size)
        if len(original_dtbo) != dtbo_descriptor.image_size or len(original_dtbo) > limits["dtbo"]:
            raise ValueError("Installed port DTBO image length is invalid")
        target("dtbo").write_bytes(original_dtbo)
'''
    if text.count(old) != 1:
        raise SystemExit("DTBO staging block changed")
    text = text.replace(old, new, 1)

    old = '''                if not overwrite:
                    actions, updates = compat.vendor_updates(base, recipe["filesystem"]["vendor"], rules)
                    local.update(updates)
                recipes.fs_stage(components, base, actions, output, "mkfs.erofs", "vendor",
'''
    new = '''                if not overwrite:
                    actions, updates = compat.vendor_updates(base, recipe["filesystem"]["vendor"], rules)
                    local.update(updates)
                    inventory = recipes.inventory(base)
                    for rel, action in list(actions.items()):
                        record = inventory.get(rel)
                        current = None if record is None else record.get("sha256")
                        if current == action.get("old") and (record is None or "sha256" in record):
                            parent = str(Path(rel).parent)
                            if current is not None or parent in inventory:
                                continue
                        if current is not None and current == hashlib.sha256(components.read(action["payload"])).hexdigest():
                            continue
                        # Keep ROM-specific userspace binaries if their exact
                        # reference-ROM base is absent; never overwrite blindly.
                        del actions[rel]
                        print(f"Preserving port-specific vendor file: {rel}", flush=True)
                recipes.fs_stage(components, base, actions, output, "mkfs.erofs", "vendor",
'''
    if text.count(old) != 1:
        raise SystemExit("Vendor compatibility staging block changed")
    text = text.replace(old, new, 1)

    old = '''            result, prefix, input_dtb = detect(source, limits)
            validate_profile_source(source, archive, prefix, input_dtb)
            print(install_mode(result, source, args.private))
'''
    new = '''            result, prefix, input_dtb = detect(source, limits)
            if prefix and not validate_profile_source(source, archive, prefix, input_dtb):
                print("Unlisted Marble ROM port: preserving its installed DTBO and vendor_boot DTB.", file=sys.stderr, flush=True)
                prefix = ""
            print(install_mode(result, source, args.private))
'''
    if text.count(old) != 1:
        raise SystemExit("--inspect profile preflight changed")
    text = text.replace(old, new, 1)

    result = text.encode("utf-8")
    compile(result, "stage/stage.py", "exec")
    return result


def test_stage(data):
    tree = ast.parse(data.decode("utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                and n.name == "validate_profile_source")
    namespace = {"json": json, "hashlib": hashlib, "struct": struct}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<profile-guard>", "exec"), namespace)
    validate = namespace["validate_profile_source"]

    source_dtbo = struct.pack(">8I", 0xD7B7AB1E, 64, 32, 32, 1, 32, 4096, 0) + b"source-data".ljust(32, b"\0")
    target_dtbo = struct.pack(">8I", 0xD7B7AB1E, 64, 32, 32, 1, 32, 4096, 0) + b"target-data".ljust(32, b"\0")
    target_dtb = b"marble-profile-dtb"
    stock_dtb_hash = hashlib.sha256(b"stock-dtb").hexdigest()
    profile = {
        "dtbo_source": {"bytes": len(source_dtbo), "sha256": hashlib.sha256(source_dtbo).hexdigest()},
        "trees": {"dtbo": hashlib.sha256(target_dtbo).hexdigest(),
                  "dtb": hashlib.sha256(target_dtb).hexdigest()},
        "vendor_boot_dtb_sha256": stock_dtb_hash,
    }
    with tempfile.TemporaryDirectory() as folder:
        root = pathlib.Path(folder)
        archive_path = root / "profile.zip"
        with zipfile.ZipFile(archive_path, "w") as archive:
            archive.writestr("profiles/test/profile.json", json.dumps(profile))
            archive.writestr("profiles/test/dtbo", target_dtbo)
            archive.writestr("profiles/test/dtb", target_dtb)
        dtbo_path = root / "dtbo.img"
        with zipfile.ZipFile(archive_path) as archive:
            dtbo_path.write_bytes(source_dtbo)
            assert validate({"dtbo": dtbo_path}, archive, "profiles/test/", stock_dtb_hash)
            dtbo_path.write_bytes(target_dtbo)
            assert validate({"dtbo": dtbo_path}, archive, "profiles/test/",
                            hashlib.sha256(target_dtb).hexdigest())
            dtbo_path.write_bytes(struct.pack(">8I", 0xD7B7AB1E, 64, 32, 32, 1, 32, 4096, 0) + b"other-data".ljust(32, b"\0"))
            assert not validate({"dtbo": dtbo_path}, archive, "profiles/test/",
                                hashlib.sha256(b"another-port-dtb").hexdigest())
            assert validate({"dtbo": dtbo_path}, archive, "", "unused") is False

    # Ensure generic detection, preservation, and port-safe vendor fallback are present.
    source = data.decode("utf-8")
    for marker in ("0 < count <= 128", "preserving its installed DTBO",
                   "guard_old_image(source[\"dtbo\"]", "Preserving port-specific vendor file"):
        if marker not in source:
            raise SystemExit("Missing universal-port guard: " + marker)
    print("Marble port compatibility tests passed: known profile, migrated profile, unknown port fallback, DTBO guard.")


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    data = pathlib.Path(args.source).read_bytes()
    result = patch_stage(data)
    test_stage(result)
    pathlib.Path(args.output).write_bytes(result)
    print("Patched stage.py SHA-256:", hashlib.sha256(result).hexdigest())


if __name__ == "__main__":
    main()
