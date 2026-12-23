#!/usr/bin/env python3
"""Inspect the exact Full Fix installer archive for patch-runtime extraction failures."""
import pathlib
import re
import sys
import zipfile

SOURCE = pathlib.Path(sys.argv[1])
NEEDLES = (b"cannot extract patch runtime", b"patch runtime", b"patch_runtime",
           b"runtime archive", b"extract runtime")
TEXT_SUFFIXES = (".sh", ".py", ".txt", ".json", ".prop", ".rc", ".xml")

def main():
    with zipfile.ZipFile(SOURCE) as z:
        bad = z.testzip()
        if bad:
            raise SystemExit(f"CORRUPT_SOURCE_MEMBER={bad}")
        infos = z.infolist()
        print(f"SOURCE_ZIP_OK entries={len(infos)} bytes={SOURCE.stat().st_size}")
        print("RUNTIME_RELATED_MEMBERS:")
        for i in infos:
            n = i.filename.lower()
            if any(k in n for k in ("runtime", "patch", "busybox", "zipstore", "marble-tool")):
                print(f"  {i.file_size:>10} {i.CRC:08x} {i.filename}")
        matches = 0
        for i in infos:
            if i.is_dir() or not i.filename.lower().endswith(TEXT_SUFFIXES) or i.file_size > 2_000_000:
                continue
            try:
                raw = z.read(i)
            except Exception as e:
                print(f"READ_ERROR {i.filename}: {e}")
                continue
            low = raw.lower()
            found = [n for n in NEEDLES if n in low]
            if not found:
                continue
            matches += len(found)
            lines = raw.decode("utf-8", "replace").splitlines()
            hit_lines = [n for n, line in enumerate(lines) if any(k.decode() in line.lower() for k in NEEDLES)]
            print(f"\n=== MATCH {i.filename} ({', '.join(x.decode() for x in found)}) ===")
            emitted = set()
            for h in hit_lines:
                for n in range(max(0, h-18), min(len(lines), h+19)):
                    if n not in emitted:
                        print(f"{n+1:5}: {lines[n][:500]}")
                        emitted.add(n)
        print(f"PATCH_RUNTIME_MATCHES={matches}")
        # Independently exercise safe extraction of every archive member, including
        # nested ZIP payloads. Reject absolute paths, traversal, and duplicate names.
        names = [i.filename for i in infos]
        if len(names) != len(set(names)):
            raise SystemExit("DUPLICATE_ARCHIVE_PATHS")
        for name in names:
            p = pathlib.PurePosixPath(name)
            if p.is_absolute() or ".." in p.parts:
                raise SystemExit(f"UNSAFE_ARCHIVE_PATH={name}")
        print("ARCHIVE_PATH_POLICY_OK")
        for i in infos:
            if i.filename.lower().endswith(".zip"):
                blob = z.read(i)
                import io
                with zipfile.ZipFile(io.BytesIO(blob)) as nested:
                    bad = nested.testzip()
                    if bad:
                        raise SystemExit(f"NESTED_ZIP_CORRUPT={i.filename}:{bad}")
                    print(f"NESTED_ZIP_OK {i.filename} entries={len(nested.infolist())}")
    if matches == 0:
        print("NOTE: no textual patch-runtime diagnostic string in source archive")

if __name__ == "__main__":
    main()
