#!/bin/sh
set -eu
lib="$PWD/trial/runtime/lib"
exec qemu-aarch64 "$lib/ld-linux-aarch64.so.1" --library-path "$lib" "$PWD/trial/runtime/bin/mkfs.erofs.real" --workers=2 "$@"
