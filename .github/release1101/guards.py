import hashlib
def release_inputs(archive):
    pinned = {
        "profile.json": "939b36a5717b9515dec5ac7df343549a84e26d7bebd5c510c5a8bb5517222f5b",
        "vendor-rules.json": "975d6b374d91ed994f96d64f8f9873507c09342bb1454af2e45f82bf64007315",
        "hardware/marble.dtbo": "6209014a53b734effd27d6704257cba40e338ef958a54d217ea5c34c04fef8bd",
        "profiles/os2-215-marble/profile.json": "ced096f5992b237f26d7edd764aea6b8eec54f0e1f06ffe4803cfe84097c5a94",
        "profiles/hypert-os406-marble/profile.json": "a305ba0371e52129d0e9ea387546182c9201b942897e88d7b442e9bb8c623167",
    }
    if len(set(archive.namelist())) != len(archive.namelist()):
        raise ValueError("Duplicate installer member")
    for path, expected in pinned.items():
        with archive.open(path) as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError("Marble 110.1 input mismatch: " + path)


def paired_modules(package, recipe, layout):
    early = recipe["vendor_boot"]["paths"]
    late = recipe["filesystem"]["vendor_dlkm"]
    def drivers(items):
        return {p for p in items if p.endswith(".ko")}
    for name, entries, count in (("vendor_boot", early, 86), ("vendor_dlkm", late, 441)):
        if drivers(entries) != drivers(layout[name]) or len(drivers(entries)) != count:
            raise ValueError("Module inventory differs for " + name)
    for path in drivers(late):
        fingerprint = layout["vendor_dlkm"][path]["sha256"]
        if late[path]["payload"] != "files/" + fingerprint:
            raise ValueError("Module metadata mismatch: " + path)
    for path in drivers(early):
        member = early[path]["payload"]
        if path not in late or late[path]["payload"] != member:
            raise ValueError("Mixed early and late drivers: " + path)
        if package.getinfo(member).file_size != layout["vendor_boot"][path][6]:
            raise ValueError("Wrong ramdisk driver length: " + path)
    print("Marble 110.1: 86 early drivers paired with 441 vendor modules", flush=True)


