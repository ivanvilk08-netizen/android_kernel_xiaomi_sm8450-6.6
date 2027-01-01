# Marble 111.1 · ProjectRYU EU261230 · engineering build
POCO F5 / Redmi Note 12 Turbo (marble), OS3.0.5.0.VMRCNXM Xiaomi.EU.

Только для проверки сборки на компьютере. Архив не предназначен для установки. Не прошивайте отдельные образы. Исходные дескрипторы AVB расходятся с vendor_boot и размерами логических разделов. Требуется согласованная сборка прошивки и корректная подпись до испытания на телефоне. Recovery и vbmeta в комплект не входят.

Offline development kit only. Do not flash. Each folder contains one Marble 111 Linux 6.6.167 Image, boot and vendor_boot rebuilt from RYUOS with its own ramdisks, Marble DTBO and binary deltas against the matching logical vendor and vendor_dlkm images. There is no bootloader-trusted signature for the set. The hashes and trees are for offline verification. Do not combine variants. No boot, hardware or power tests have been performed.

Verify SHA256SUMS in the extracted directory. The profile lists the source hashes for raw, unsparsed partitions. The deltas use xdelta3 with a 512 MiB window. To reproduce a partition for offline inspection only, run from one variant directory with the matching raw input image in a separate folder.

    xdelta3 -d -B 536870912 -s ../input/vendor.img vendor.img.delta vendor.check.img
    xdelta3 -d -B 536870912 -s ../input/vendor_dlkm.img vendor_dlkm.img.delta vendor_dlkm.check.img

Compare reconstructed SHA-256 values with padded_sha256 in profile.json.
Kernel sources, build workflows and integration code are in ivanvilk08-netizen/android_kernel_xiaomi_sm8450-6.6 at work/marble1111-ryu-eu. Marble 111 build b3e9d23ca463b0400ab8c66103eff285d4506463.
