#!/bin/bash
set -euo pipefail
src="$RUNNER_TEMP/marble/src"
dir="$(cd "$(dirname "$0")" && pwd)"
cd "$RUNNER_TEMP/marble"
test "$(git -C src write-tree)" = 817611fab6bd61e2e38767e95662e347322a13a8
curl -fsSL --retry 4 https://cdn.kernel.org/pub/linux/kernel/v6.x/incr/patch-6.6.165-166.xz -o p.xz
echo "41fbf228775ffe9ebf275f3e88f8d1e78fdac8c05d366a0fd25587c58ae4d1ea  p.xz" | sha256sum -c -
xz -dc p.xz >stable.patch
git -C src apply --index --exclude=drivers/gpio/gpiolib.h --exclude=drivers/pinctrl/qcom/pinctrl-spmi-gpio.c --exclude=drivers/slimbus/messaging.c --exclude=drivers/slimbus/qcom-ngd-ctrl.c --exclude=drivers/usb/dwc3/gadget.c --exclude=drivers/virtio/virtio.c --exclude=include/asm-generic/tlb.h --exclude=include/net/xfrm.h --exclude=kernel/events/core.c --exclude=kernel/fork.c --exclude=mm/huge_memory.c --exclude=mm/madvise.c --exclude=mm/memory.c --exclude=mm/migrate.c --exclude=mm/vmscan.c --exclude=net/ipv6/netfilter/nf_conntrack_reasm.c --exclude=net/netfilter/nf_conntrack_netlink.c --exclude=net/netlink/genetlink.c --exclude=net/packet/af_packet.c --exclude=security/selinux/ss/services.c "$PWD/stable.patch"
git -C src apply --index "$dir/port82.patch"
# Android's gather batches carry a delay_rmap argument, not an encoded page.
python3 - <<'PY'
from pathlib import Path
p=Path('src/mm/mmu_gather.c')
s=p.read_text()
assert s.count('if (encoded_page_flags(page))')==1 and 'bool delay_rmap' in s
p.write_text(s.replace('if (encoded_page_flags(page))','if (delay_rmap)'))
# Android does not have the upstream DWC3 error recovery worker or its lock.
d=Path('src/drivers/usb/dwc3')
for name in ['core.h','gadget.c']:
    assert all(v not in (d/name).read_text() for v in ['connect_mutex','err_recovery_work'])
p=d/'core.c'
s=p.read_text()
line='\tmutex_init(&dwc->connect_mutex);\n'
assert s.count(line)==1 and s.count('connect_mutex')==1
p.write_text(s.replace(line,''))
PY
git -C src add mm/mmu_gather.c drivers/usb/dwc3/core.c
grep -qx 'SUBLEVEL = 166' src/Makefile
git -C src diff --cached --stat HEAD | tail -1
echo "MERGED $(git -C src write-tree)"
