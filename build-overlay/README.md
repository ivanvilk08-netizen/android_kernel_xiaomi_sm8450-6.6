# Marble 6.6.165 patch overlay

This overlay is applied to AMD178B/Marble-6.6-Porting at the pinned builder commit
6f8cff6878d021a70ec225a44e0b7a9099f859c5. Kernel and external-module sources remain
pinned by that builder's upstream-lock.json.

Applied on the pinned module tree:
- Legacy ALS/light_events display hook and ABI.
- CWB idle writeback route fix.
- Sixzone v1.7 ABI length compatibility.
- Waipio platform Kbuild/config corrections (including Synx ipclite guard).
- IPA/VIDC softdep corrections adapted to the actual pinned source paths.

The standalone Synx patch is retained as provenance and reverse-checked because
its hunk is already included in platform-waipio.patch. The generic pinctrl
softdep hunk is not applied: pinctrl-waipio.c does not exist in either pinned
source repository. Bluetooth and UFS/ICE patches remain applied by the AMD
source-preparation script. Eleven previously audited Marble kernel fixes are
already in the pinned kernel source.

The build must pass the unchanged 441-module inventory, signer/CMS, vermagic,
KMI/CRC, DTBO, and final package audits before a ZIP is published.
