#!/bin/bash
set -euo pipefail
src=$(realpath "$1")
sudo apt-get update -qq
sudo apt-get install -y libtool autoconf automake liblz4-dev liblzma-dev zlib1g-dev
git init -q erofs75
cd erofs75
git fetch -q --depth=1 https://github.com/erofs/erofs-utils.git b4b93c26c7e8e771af93627f02791818e7c78f6c
git checkout -q --detach FETCH_HEAD
./autogen.sh
./configure --disable-shared --enable-static --disable-fuse --without-uuid --without-selinux --without-libdeflate --without-libzstd --without-xxhash --with-zlib > configure.log
make -j3 -C lib
gcc -O2 -Wall -static -s -Iinclude -I. -DHAVE_CONFIG_H "$src" lib/.libs/liberofs.a -lz -llz4 -llzma -lm -pthread -o ../read75
cd ..
file read75
