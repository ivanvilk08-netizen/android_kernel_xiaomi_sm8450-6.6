#!/usr/bin/env python3
"""Embed the published known-good Marble DTBO as the generic ROM-port fallback."""
import argparse
import hashlib
import importlib.util
import io
import json
import pathlib
import struct
import tempfile
import zipfile

DTBO_SHA256 = "6415d9e433e1fee2f10941c3fbd63f89ef7fefaaf9e908003cf47ecadafe7497"
MEMBER = "hardware/universal-ports-dtbo"

OLD_STAGE_BLOCK = '''    if not prefix:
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
'''
NEW_STAGE_BLOCK = '''    if not prefix:
        # All non-profiled Marble ROM ports receive the published known-good
        # universal DTBO. Keep the port's own vendor_boot DTB unchanged.
        member = "hardware/universal-ports-dtbo"
        copy_member(archive, member, output)
        expected = config["dtbo_files"][member]
        if hashlib.sha256(output.read_bytes()).hexdigest() != expected:
            raise ValueError("Universal DTBO digest mismatch")
        if not 0 < output.stat().st_size < limits["dtbo"]:
            raise ValueError("Universal DTBO does not fit the installed DTBO partition")
        compat.dtbo_fingerprint(output)
        with output.open("rb") as stream:
            table = stream.read()
        if b"36_02_0a" not in table or b"36_0d_0b" not in table:
            raise ValueError("Universal DTBO panel table is incomplete")
        print("Generic Marble port: using embedded known-good universal DTBO; preserving vendor_boot DTB.", flush=True)
        return
'''

def sha(data):
    return hashlib.sha256(data).hexdigest()

def validate_dtbo(raw, compat_source):
    if sha(raw) != DTBO_SHA256:
        raise SystemExit(f"Published dtbo.img SHA-256 mismatch: {sha(raw)}")
    if len(raw) < 32:
        raise SystemExit("Published DTBO is truncated")
    magic, total, header_size, entry_size, count, entries_offset, page_size, version = struct.unpack_from(">8I", raw)
    if (magic, header_size, entry_size, version) != (0xD7B7AB1E, 32, 32, 0):
        raise SystemExit("Published asset is not an Android DTBO table")
    if not (0 < count <= 128 and 32 <= entries_offset and entries_offset + count * 32 <= total <= len(raw)):
        raise SystemExit("Published DTBO table boundaries are invalid")
    payload = raw[:total]
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        compat_path = root / "compat.py"
        dtbo_path = root / "dtbo.img"
        compat_path.write_bytes(compat_source)
        dtbo_path.write_bytes(payload)
        spec = importlib.util.spec_from_file_location("marble_compat", compat_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        fingerprint = module.dtbo_fingerprint(dtbo_path)
    if b"36_02_0a" not in payload or b"36_0d_0b" not in payload:
        raise SystemExit("Published DTBO lacks required Marble panel markers")
    if len(payload) >= 24 * 1024 * 1024:
        raise SystemExit("Extracted DTBO payload leaves no room for AVB footer")
    return payload, {"source_sha256": DTBO_SHA256, "payload_sha256": sha(payload),
                     "source_bytes": len(raw), "payload_bytes": len(payload),
                     "entry_count": count, "page_size": page_size,
                     "fingerprint": fingerprint}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", required=True)
    parser.add_argument("--dtbo", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    package = pathlib.Path(args.package)
    raw = pathlib.Path(args.dtbo).read_bytes()
    with zipfile.ZipFile(package) as src:
        if src.testzip() is not None:
            raise SystemExit("Input universal ZIP is corrupt")
        names = [i.filename for i in src.infolist()]
        if MEMBER in names:
            raise SystemExit("Universal DTBO member already exists; refusing ambiguous replacement")
        compat_source = src.read("stage/compat.py")
        payload, report = validate_dtbo(raw, compat_source)
        stage_source = src.read("stage/stage.py").decode("utf-8")
        if stage_source.count(OLD_STAGE_BLOCK) != 1:
            raise SystemExit("Unexpected stage.py fallback block; refusing unsafe patch")
        stage_source = stage_source.replace(OLD_STAGE_BLOCK, NEW_STAGE_BLOCK, 1)
        compile(stage_source, "stage/stage.py", "exec")
        config = json.loads(src.read("profile.json"))
        config.setdefault("dtbo_files", {})[MEMBER] = sha(payload)
        config["universal_dtbo"] = report
        profile_data = (json.dumps(config, indent=2, sort_keys=True) + "\n").encode()
        with zipfile.ZipFile(args.output, "w", allowZip64=True) as dst:
            for info in src.infolist():
                if info.filename == "stage/stage.py":
                    blob = stage_source.encode()
                elif info.filename == "profile.json":
                    blob = profile_data
                else:
                    blob = src.read(info)
                dst.writestr(info, blob, compress_type=info.compress_type, compresslevel=6)
            info = zipfile.ZipInfo(MEMBER, date_time=(2026, 12, 23, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o100644 << 16
            dst.writestr(info, payload)
    with zipfile.ZipFile(package) as before, zipfile.ZipFile(args.output) as after:
        if after.testzip() is not None:
            raise SystemExit("Patched universal ZIP failed integrity test")
        after_names = [i.filename for i in after.infolist()]
        if after_names != [*names, MEMBER]:
            raise SystemExit("Unexpected ZIP member order or additions")
        for name in names:
            if name in ("stage/stage.py", "profile.json"):
                continue
            if before.read(name) != after.read(name):
                raise SystemExit(f"Unexpected changed package file: {name}")
        final_stage = after.read("stage/stage.py").decode()
        if NEW_STAGE_BLOCK not in final_stage or OLD_STAGE_BLOCK in final_stage:
            raise SystemExit("Universal fallback patch did not persist")
        final_config = json.loads(after.read("profile.json"))
        if final_config["dtbo_files"][MEMBER] != sha(after.read(MEMBER)):
            raise SystemExit("Embedded DTBO hash does not match package manifest")
        if sha(after.read(MEMBER)) != report["payload_sha256"]:
            raise SystemExit("Embedded DTBO payload digest mismatch")
    print("UNIVERSAL_DTBO_EMBED_OK")
    print(json.dumps(report, indent=2))
    print("Only modified existing members: stage/stage.py, profile.json")
    print("Added member:", MEMBER)
    print("Final ZIP SHA-256:", sha(pathlib.Path(args.output).read_bytes()))

if __name__ == "__main__":
    main()
