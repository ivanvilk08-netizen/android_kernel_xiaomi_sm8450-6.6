# Marble 111.1 · RYUOS Xiaomi.EU 261230 · RC
POCO F5 / Redmi Note 12 Turbo · OS3.0.5.0.VMRCNXM · Linux 6.6.167

Для проверки на компьютере. Архив не предназначен для установки через Recovery или Fastboot. Не записывайте образы в разделы. Подпись всей сборки и проверка загрузки на телефоне не выполнены. Подробные размеры пяти исходных системных разделов и требования AVB приведены в profile.json.

Each variant contains boot.img with the matching Marble 111 kernel and EU ramdisk, vendor_boot.img with early drivers, dtbo.img, vendor_dlkm.img and a file-level vendor changes archive. The existing OS metadata is incompatible with the new set. Image integrity checks do not imply trust by any device. This is not a flashable ZIP. No partition modification tools or signing keys included.

On a disposable Linux build host verify SHA256SUMS before use. To reconstruct the unsigned vendor filesystem from the original raw EU261230 image in an empty staging directory, use Python 3.12 with a recent mkfs.erofs supporting --tar=f and EROFS loop mount privileges.

    sha256sum -c SHA256SUMS
    sudo python3 -B vendor_rebuild.py nova /path/to/ryu/vendor.img output-nova

Choose rootless and a separate output directory for the other variant. The output is a filesystem for integration, not an AVB-signed partition. The package excludes the ROM, recovery, vbmeta, and flashing instructions. The profile hashes for padded vendor refer to the CI staging image before conversion to file-level changes. Build source is ivanvilk08-netizen/android_kernel_xiaomi_sm8450-6.6, branch work/marble1111-ryu-eu.
