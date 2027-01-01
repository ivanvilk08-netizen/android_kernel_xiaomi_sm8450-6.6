#!/bin/bash
set -euo pipefail
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends autoconf automake libtool pkg-config liblz4-dev uuid-dev
pin=d3fbccba6e409c100843563b416c47cd82c87ca0
git init -q erofs
cd erofs
git fetch -q --depth=1 https://github.com/erofs/erofs-utils.git "$pin"
git checkout -q --detach FETCH_HEAD
test "$(git rev-parse HEAD)" = "$pin"
cp ../.github/ryu-probe/direct.c lib/marble-direct.inc
sed -i '/^int tarerofs_parse_tar(/i #include "marble-direct.inc"' lib/tar.c
sed -i 's/ret = tarerofs_write_file_data(inode, tar);/ret = marble_read_data(inode, tar);/' lib/tar.c
grep -q 'ret = marble_read_data' lib/tar.c
git add lib/tar.c lib/marble-direct.inc
git -c user.email=build@localhost -c user.name=Build write-tree > ../source-tree
git archive --format=tar.gz "$(cat ../source-tree)" > ../erofs-source.tar.gz
./autogen.sh >/dev/null
./configure --disable-shared --enable-static --enable-lz4 --disable-lzma --without-zlib --without-libzstd --without-libcurl --without-openssl --without-libxml2 --without-json-c --without-libnl3 --without-xxhash >/dev/null
make -j3 >/dev/null
strip -o ../marble-erofs mkfs/mkfs.erofs
ldd ../marble-erofs
