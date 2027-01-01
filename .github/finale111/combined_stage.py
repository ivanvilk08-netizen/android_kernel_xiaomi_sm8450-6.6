"""Stage all changed partitions in regular files before Recovery writes anything."""

import argparse
from contextlib import contextmanager, nullcontext
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib

import avbtool
import compat
import module_deps
from image_layout import align, boot_parts, pad, vendor_parts
import recipes
import standby
import vendor_ext106 as ext106

PARTS = ("vendor_dlkm", "vendor", "dtbo", "vendor_boot", "boot", "recovery", "vbmeta")
OVERWRITE_PARTS = ("vendor_dlkm", "dtbo", "vendor_boot", "boot", "recovery", "vbmeta")
FIXED = ("vbmeta_system", "system", "system_ext", "product", "odm", "mi_ext")
PROFILE_INPUTS = ("dtbo", "boot", "vendor_boot", "vbmeta", "vbmeta_system", "vendor_dlkm", "vendor")
PADDED_OTA_INPUTS = {"dtbo", "vbmeta", "vbmeta_system"}

def avb(*args):
    return subprocess.check_output(
        [os.environ.get("MARBLE_PYTHON", sys.executable), "-B", Path(avbtool.__file__),
         *map(str, args)], text=True,
    )

def digest(stream, size):
    hashed = hashlib.sha256()
    while size:
        block = stream.read(min(size, 1024 * 1024))
        if not block:
            raise ValueError("Partition ended before the declared AVB image size")
        hashed.update(block)
        size -= len(block)
    return hashed.digest()

def avb_info(path):
    reader = avbtool.ImageHandler(str(path), read_only=True)
    try:
        footer, header, desc, _ = avbtool.Avb()._parse_image(reader)
        offset = footer.vbmeta_offset if footer else 0
        reader.seek(offset + header.SIZE + header.authentication_data_block_size + header.public_key_offset)
        return header, desc, reader.read(header.public_key_size)
    finally:
        reader._image.close()

def signed_metadata(path, header):
    size = header.SIZE + header.authentication_data_block_size + header.auxiliary_data_block_size
    if not header.algorithm_type or size > 4 << 20 or header.flags:
        raise ValueError(f"AVB 0x0: unsupported signed metadata in {path}")
    with path.open("rb") as f:
        data = f.read(size)
    if len(data) != size or not avbtool.verify_vbmeta_signature(header, data):
        raise ValueError(f"AVB 0x0: invalid signature in {path}")
    return avbtool.lookup_algorithm_by_type(header.algorithm_type)[0]


def only_hash(descriptors, name):
    item, = [d for d in descriptors if getattr(d, "partition_name", None) == name]
    return item

def guard_old_image(path, descriptor):
    with path.open("rb") as stream:
        check = hashlib.new(descriptor.hash_algorithm)
        check.update(descriptor.salt)
        remaining = descriptor.image_size
        for block in iter(lambda: stream.read(min(remaining, 1024 * 1024)) if remaining else b"", b""):
            check.update(block)
            remaining -= len(block)
    if remaining or check.digest() != descriptor.digest:
        raise ValueError(f"Original {descriptor.partition_name} does not match installed vbmeta")

def kernel_name(kernel):
    if kernel[:2] == b"\x1f\x8b":
        kernel = zlib.decompress(kernel, 31)
    if kernel[56:60] != b"ARM\x64":
        raise ValueError("Unexpected ARM64 kernel format")
    match = re.search(rb"Linux version ([456]\.[0-9]+\.[0-9]+[^ \x00]*) \(", kernel)
    if not match:
        raise ValueError("Cannot determine the installed kernel build")
    return match.group(1).decode("ascii")

def patch_boot(path, kernel, *, overwrite=False):
    with path.open("rb") as stream:
        header = bytearray(stream.read(4096))
        if header[:8] != b"ANDROID!" or struct.unpack_from("<I", header, 40)[0] != 4:
            raise ValueError("Installed boot must use Android boot header v4")
        old_size, ram_size = struct.unpack_from("<2I", header, 8)
        if not (0 < old_size <= 96 * 1024**2 and 0 < ram_size <= 32 * 1024**2):
            raise ValueError("Unexpected boot component lengths")
        if struct.unpack_from("<I", header, 20)[0] != 1584:
            raise ValueError("Unexpected boot header size")
        if not overwrite:
            installed = kernel_name(stream.read(old_size))
            if not installed.startswith("5.10."):
                raise ValueError(f"Installed boot kernel {installed} is outside the 5.10 profile")
        stream.seek(4096 + align(old_size))
        ramdisk = stream.read(ram_size)
        if len(ramdisk) != ram_size:
            raise ValueError("Truncated boot ramdisk")
    struct.pack_into("<I", header, 8, len(kernel))
    struct.pack_into("<I", header, 1580, 0)
    output = bytes(header) + pad(kernel) + pad(ramdisk)
    _, check_kernel, check_ramdisk = boot_parts(output)
    assert check_kernel == kernel and check_ramdisk == ramdisk
    return output

def readonly_loop(image):
    return _loop(image)

@contextmanager
def _loop(image, *, copy_id=None):
    """Use the loop nodes supplied by Linux or Android without adding aliases."""
    from errno import EBUSY, ENODEV, ENOENT
    from fcntl import ioctl
    from stat import S_ISBLK

    # Linux UAPI: struct loop_config with an autoclearing loop_info64.
    configure = 0x4C0A
    uapi = struct.Struct("=II5Q4I64s64s32s10Q")
    flags = (1 | 4) if copy_id is None else 4
    checked = set()
    writable = copy_id is not None
    mode = os.O_RDWR if writable else os.O_RDONLY
    with os.fdopen(os.open(image, mode | os.O_NOFOLLOW), "r+b" if writable else "rb") as backing:
        if writable:
            from stat import S_ISREG
            info = os.fstat(backing.fileno())
            if not S_ISREG(info.st_mode) or info.st_nlink != 1 or (info.st_dev, info.st_ino) != copy_id:
                raise ValueError("Invalid private vendor copy")
        settings = uapi.pack(backing.fileno(), 0, *([0] * 8), flags,
                             b"", b"", b"", *([0] * 10))
        for directory in (Path("/dev/block"), Path("/dev")):
            for path in directory.glob("loop[0-9]*"):
                if not path.name[4:].isdigit():
                    continue
                try:
                    status = path.stat()
                except FileNotFoundError:
                    continue
                if not S_ISBLK(status.st_mode) or os.major(status.st_rdev) != 7 or status.st_rdev in checked:
                    continue
                checked.add(status.st_rdev)
                try:
                    loop_fd = os.open(path, mode | os.O_CLOEXEC)
                except FileNotFoundError:
                    continue
                try:
                    try:
                        ioctl(loop_fd, configure, settings)
                    except OSError as error:
                        if error.errno in (EBUSY, ENODEV, ENOENT):
                            continue
                        raise
                    print(f"Staging {image.name} on {path} (private write={writable})", flush=True)
                    yield path
                    return
                finally:
                    os.close(loop_fd)
    raise RuntimeError("No available loop device under /dev/block or /dev")


@contextmanager
def mounted(path, work):
    if path.is_block_device():
        source = nullcontext(path)
    elif path.is_file():
        source = readonly_loop(path)
    else:
        raise ValueError(f"Cannot mount {path}")
    with tempfile.TemporaryDirectory(dir=work, prefix="mount-") as folder, source as device:
        fs, _ = ext106.geometry(path)
        opts = "ro,nosuid,nodev,noexec" + (",noload" if fs == "ext4" else "")
        subprocess.run(["mount", "-t", fs, "-o", opts, device, folder], check=True)
        try:
            yield Path(folder)
        finally:
            subprocess.run(["umount", folder], check=True)


def copy_member(archive, name, destination):
    with archive.open(name) as source, destination.open("wb") as target:
        shutil.copyfileobj(source, target, 1024 * 1024)


class StoredMember(io.RawIOBase):
    """A bounded read-only view into a ZIP_STORED member."""

    def __init__(self, archive, name):
        info = archive.getinfo(name)
        if (info.compress_type != zipfile.ZIP_STORED or info.flag_bits & 1
                or info.file_size != info.compress_size):
            raise ValueError(f"{name} must be stored uncompressed")
        self.fd = archive.fp.fileno()
        header = os.pread(self.fd, 30, info.header_offset)
        if len(header) != 30 or header[:4] != b"PK\x03\x04":
            raise ValueError(f"Invalid ZIP member: {name}")
        filename_size, extra_size = struct.unpack_from("<HH", header, 26)
        self.start = info.header_offset + 30 + filename_size + extra_size
        self.size = info.file_size
        self.position = 0
        if (os.pread(self.fd, filename_size, info.header_offset + 30) != name.encode()
                or self.start + self.size > archive.start_dir):
            raise ValueError(f"Invalid ZIP member range: {name}")

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=os.SEEK_SET):
        position = {os.SEEK_SET: 0, os.SEEK_CUR: self.position, os.SEEK_END: self.size}[whence] + offset
        if position < 0:
            raise OSError("Negative seek into stored ZIP member")
        self.position = position
        return position

    def readinto(self, buffer):
        length = min(len(buffer), self.size - self.position)
        if length <= 0:
            return 0
        data = os.pread(self.fd, length, self.start + self.position)
        buffer[:len(data)] = data
        self.position += len(data)
        return len(data)


def staged_identity(path):
    with path.open("rb") as f:
        return path.stat().st_size, hashlib.file_digest(f, "sha256").digest()


def check_signed_prefix(path, identity, capacity):
    length, expected = identity
    if not 0 < length < capacity or path.stat().st_size != capacity:
        raise ValueError(f"Invalid final geometry for {path.name}")
    with path.open("rb") as f:
        if digest(f, length) != expected:
            raise ValueError(f"Payload changed during finalization of {path.name}")


def sign_image(path, partition, descriptor, limit, *, use_hash_footer=False):
    args = ("--image", path, "--partition_size", limit, "--partition_name", partition,
            "--hash_algorithm", descriptor.hash_algorithm, "--salt", descriptor.salt.hex())
    if partition in ("vendor", "vendor_dlkm") and not use_hash_footer:
        if descriptor.data_block_size != 4096 or descriptor.hash_block_size != 4096:
            raise ValueError(f"Unexpected {partition} verity block size")
        avb("add_hashtree_footer", "--do_not_generate_fec", *args)
    else:
        avb("add_hash_footer", *args)
    assert path.stat().st_size == limit
    return only_hash(avb_info(path)[1], partition)

def detect(source, limits):
    with source["boot"].open("rb") as f:
        header = f.read(4096)
        if header[:8] != b"ANDROID!" or struct.unpack_from("<I", header, 40)[0] != 4:
            raise ValueError("Expected boot v4")
        length = struct.unpack_from("<I", header, 8)[0]
        if not 0 < length <= min(96 << 20, limits["boot"] - 4096):
            raise ValueError("Invalid kernel length")
        version = kernel_name(f.read(length))
    if not version.startswith(("5.10.", "6.6.")):
        raise ValueError("Only Marble 5.10 or 6.6 is supported")
    upgrade = version.startswith("6.6.")
    flags = avb_info(source["vbmeta"])[0].flags
    print(f"Marble 111: kernel={version} vbmeta flags={flags:#x}", file=sys.stderr, flush=True)
    if flags not in (0,1,2,3):
        raise ValueError(f'Unsupported AVB flags {flags:#x}')
    if not 0 < limits["vendor_boot"] <= 256 << 20:
        raise ValueError("Unsupported vendor_boot size")
    with source["vendor_boot"].open("rb") as f:
        dtb = vendor_parts(marble_vendor_read(f, limits["vendor_boot"]))[2]
    compat.dtbo_fingerprint(source["dtbo"])  # validate ranges and FDT, no digest allowlist
    with source["dtbo"].open("rb") as f:
        _, total, _, _, count, _, page, _ = struct.unpack(">8I", f.read(32))
        if total > limits["dtbo"]:
            raise ValueError("DTBO overflow")
        f.seek(0)
        table = f.read(total)
    if b"36_02_0a" not in table or b"36_0d_0b" not in table:
        raise ValueError("Unsupported panel table")
    pos = trees = 0
    while pos < len(dtb) and any(dtb[pos:]):
        pos += compat.fdt_size(dtb[pos:])
        trees += 1
        if trees > 128:
            raise ValueError("Too many device trees")
    if not 1 <= trees <= 128:
        raise ValueError("Invalid Marble vendor_boot DTB tree count")
    if page not in (512, 1024, 2048, 4096, 8192, 16384, 32768, 65536):
        raise ValueError("Unsupported DTBO page size")
    if count == 1 and trees == 1 and page in (2048, 4096):
        prefix = "profiles/" + ("hypert-os406-marble" if page == 2048 else "os2-215-marble") + "/"
    else:
        # Use the shared Marble overlay.
        prefix = ""
    return upgrade, prefix, hashlib.sha256(dtb).hexdigest()



def validate_profile_source(source, archive, prefix, input_dtb):
    """Accept only the exact stock profile input or this package's migrated state."""
    if not prefix:
        return ""
    profile = json.loads(archive.read(prefix + "profile.json"))
    target_dtbo = marble_table(archive, prefix)
    target_dtb = archive.read(prefix + "dtb")
    target_dtbo_hash = hashlib.sha256(target_dtbo).hexdigest()
    target_dtb_hash = hashlib.sha256(target_dtb).hexdigest()
    if target_dtbo_hash != profile["trees"]["dtbo"]:
        raise ValueError("Selected profile DTBO digest is invalid")
    if target_dtb_hash != profile["trees"]["dtb"]:
        raise ValueError("Selected profile DTB digest is invalid")

    with source["dtbo"].open("rb") as stream:
        header = stream.read(32)
        if len(header) != 32:
            raise ValueError("Installed DTBO header is truncated")
        total = struct.unpack_from(">I", header, 4)[0]
        if not 0 < total <= 32 * 1024**2:
            raise ValueError("Installed DTBO table length is invalid")
        stream.seek(0)
        table = stream.read(total)
    if len(table) != total:
        raise ValueError("Installed DTBO table is truncated")

    source_dtbo = profile["dtbo_source"]
    accepted_dtbo = {
        (source_dtbo["bytes"], source_dtbo["sha256"]),
        (len(target_dtbo), target_dtbo_hash),
        (259315, profile["marble100_dtbo"]),
        (259279, profile["marble91_dtbo"]),
        (259243, profile["marble90_dtbo"]),
        (259207, profile["marble88_dtbo"]),
        (259177, profile["marble72_dtbo"]),
        (259177, profile["marble78_dtbo"]),
    }
    actual_dtbo = (len(table), hashlib.sha256(table).hexdigest())
    if actual_dtbo not in accepted_dtbo:
        # Fall back to generic mode for non-matching ROMs.
        return ""

    accepted_vendor_boot_dtbs = {
        profile["vendor_boot_dtb_sha256"],
        target_dtb_hash,
    }
    if input_dtb not in accepted_vendor_boot_dtbs:
        return ""
    return prefix

def avb_verification_disabled(flags):
    """AVB flag 0x2 disables verification and descriptor processing."""
    return flags in (0x2, 0x3)  # Reject unknown bits as well as hashtree-only 0x1.


def marble_vendor_layout(image):
    if len(image) < 4096 or image[:8] != b"VNDRBOOT":
        raise ValueError("Invalid vendor_boot magic or short page")
    version, page = struct.unpack_from("<II", image, 8)
    size, dt_size = struct.unpack_from("<II", image, 2096)
    table, count, width, config = struct.unpack_from("<4I", image, 2112)
    ram = struct.unpack_from("<I", image, 24)[0]
    if (version, page, size) != (4, 4096, 2128) or (table,count,width) != (108,1,108):
        raise ValueError("Unsupported vendor_boot layout, expected one standard v4 fragment")
    if not ram or not dt_size:
        raise ValueError("Empty vendor_boot ramdisk or DTB")
    table_at = page + align(ram) + align(dt_size)
    end = table_at + align(table) + align(config)
    if end > len(image):
        raise ValueError("Truncated vendor_boot section")
    if struct.unpack_from("<II",image,table_at) != (ram,0):
        raise ValueError("Invalid vendor_boot fragment size or offset")
    if image[page:page+4] != bytes.fromhex("02214c18"):
        raise ValueError("Unsupported vendor_boot compression")
    return end


def marble_vendor_read(stream, limit):
    # Keep the original parser authoritative. Skip partition padding for
    # standard v4 images only. Other layouts still go to vendor_parts.
    if not 0 < limit <= (256 << 20):
        raise ValueError("Invalid vendor_boot span")
    header = stream.read(min(limit, 2128))
    if len(header) != min(limit, 2128):
        raise ValueError("Short vendor_boot header")
    extent = limit
    if len(header) == 2128 and header[:8] == b"VNDRBOOT":
        version, page = struct.unpack_from("<II", header, 8)
        hsize, dt_size = struct.unpack_from("<II", header, 2096)
        if version == 4 and page == 4096 and hsize == 2128:
            ram = struct.unpack_from("<I", header, 24)[0]
            table, entries, width, config = struct.unpack_from("<4I", header, 2112)
            if entries and (width < 108 or entries * width > table):
                raise ValueError("Truncated vendor_boot fragment table")
            extent = sum((x + page - 1) // page * page for x in
                         (hsize, ram, dt_size, table, config))
            if extent > limit:
                raise ValueError("vendor_boot sections exceed partition")
    stream.seek(0)
    image = stream.read(extent)
    if len(image) != extent:
        raise ValueError("Incomplete vendor_boot sections")
    marble_vendor_layout(image)
    return image


def marble_vendor_verify(before, after, expected, limit):
    if not after or len(after) > limit:
        raise ValueError("Rebuilt vendor_boot does not fit")
    marble_vendor_layout(before)
    if marble_vendor_layout(after) != len(after):
        raise ValueError("Unexpected vendor_boot trailer")
    old_header, _, _, old_table, old_config = vendor_parts(before)
    header, ram, dtb, table, config = vendor_parts(after)
    if old_header[:24]+old_header[28:2100]+old_header[2104:] != header[:24]+header[28:2100]+header[2104:]:
        raise ValueError("vendor_boot header metadata changed")
    if table[4:] != old_table[4:]:
        raise ValueError("vendor_boot fragment identity or board ID changed")
    if not ram or not dtb or (expected is not None and dtb != expected):
        raise ValueError("Rebuilt vendor_boot ramdisk or DTB mismatch")
    if old_config != config:
        raise ValueError("Rebuilt vendor_boot changed bootconfig")
    return after


def select_vendor_dtb(archive, prefix, overwrite, payload, input_dtb):
    if prefix:
        return archive.read(prefix + "dtb")
    if not overwrite:
        # Keep the release's 6.6 recipe DTB on migrations from 5.10.
        print("Generic 5.10 migration: using the packaged 6.6 vendor_boot DTB.", flush=True)
        return None
    dtb = vendor_parts(payload)[2]
    if not dtb or hashlib.sha256(dtb).hexdigest() != input_dtb:
        raise ValueError("Installed vendor_boot DTB changed after detection")
    if input_dtb == "b0330ad224a29a4beacf3ab7dce92660b9743e4e46df014c3cd2f7b7dd299d9a":
        tree = archive.read("profiles/hypert-os406-marble/dtb")
        if hashlib.sha256(tree).hexdigest() != "90fad5e078c446fdba66e399465bc1eea9a11caef715c1e1c409403da7f1ebc7":
            raise ValueError("Unexpected Marble 83 DTB")
        print("Marble 111: replacing known EvoX DTB with verified Marble 83 DTB", flush=True)
        return tree
    print("Generic 6.6 update: retaining the installed vendor_boot DTB.", flush=True)
    return dtb


def marble_table(archive, prefix):
    raw = archive.read("hardware/marble.dtbo")
    if len(raw) != 259315 or struct.unpack_from(">8I", raw) != (0xd7b7ab1e, len(raw), 32, 32, 1, 32, 2048, 0):
        raise ValueError("Invalid Marble single-entry DTBO")
    if hashlib.sha256(raw).hexdigest() != "6209014a53b734effd27d6704257cba40e338ef958a54d217ea5c34c04fef8bd":
        raise ValueError("Wrong Marble DTBO")
    if prefix == "profiles/os2-215-marble/":
        return raw[:24] + struct.pack(">I", 4096) + raw[28:]
    if prefix not in ("", "profiles/hypert-os406-marble/"):
        raise ValueError("Unknown Marble device profile")
    return raw


def prepare_dtbo_payload(source, archive, prefix, config, profile, old_desc, hdr, limits, output):
    # A non-profiled port can also have a 4 KiB DT table. Preserve
    # its table geometry without switching vendor_boot DTB profiles.
    table_profile = prefix
    if not prefix:
        with source["dtbo"].open("rb") as installed:
            header = installed.read(32)
        if len(header) != 32 or struct.unpack_from(">I", header)[0] != 0xd7b7ab1e:
            raise ValueError("Invalid installed DTBO header")
        if struct.unpack_from(">I", header, 24)[0] == 4096:
            table_profile = "profiles/os2-215-marble/"
    table = marble_table(archive, table_profile)
    if len(table) >= limits["dtbo"]:
        raise ValueError("DTBO does not fit the installed partition")
    expected = profile["trees"]["dtbo"] if prefix else config["dtbo_files"]["hardware/marble.dtbo"]
    if not prefix and table_profile:
        expected = json.loads(archive.read(table_profile+"profile.json"))["trees"]["dtbo"]
    if hashlib.sha256(table).hexdigest() != expected:
        raise ValueError("DTBO profile mismatch")
    output.write_bytes(table)
    if output.read_bytes() != table or compat.dtbo_fingerprint(output) != config["marble_dtbo"]["fingerprint"]:
        raise ValueError("Marble DTBO readback failed")
    print("Marble 111: one verified GT9916S overlay for both Xiaomi panels", flush=True)


"""107 signed migration and verified update."""
PIN107 = {
    'vbmeta':(131072,'4436f22d10ea62e9d9a5256747b20fb57cca2e4076582eb4f6188f9207c67842'),
    'vbmeta_system':(131072,'19257a52de8eafe1af783e2ca9e3a98e1a643533e567521bb5721939f9d0dcd5'),
    'vendor_boot':(100663296,'96c64b6dad88ad9b2dd13c9efcf712b2262ba756730927671fcbd569d6713fec'),
    'boot':(201326592,'bffc260dd73513cb9f102a10b959ab2fec5aec678c6377338a68d074d85a1297'),
    'dtbo':(25165824,'e3ce16720e58988d77ce3809b134f0055bf0d3d4a546fb25dd0e3f20db74f7ed'),
}
LAYOUT107 = dict(vendor=2681311232,vendor_dlkm=34054144,product=3983822848,
                 mi_ext=2441216,system=1208778752,system_ext=1706627072,odm=27471872)

def exact107(source, limits):
    for name,size in LAYOUT107.items():
        if limits[name]!=size:
            raise ValueError(f'111: different partition layout: {name}')
    for name,(size,expected) in PIN107.items():
        with source[name].open('rb') as stream:
            if limits[name]!=size or digest(stream,size).hex()!=expected:
                raise ValueError(f'111: different original image: {name}')
    return True

def fixed107(path,name,size):
    # Hash the complete unchanged logical partition. Never append a footer to it.
    d=avbtool.AvbHashDescriptor()
    d.partition_name=name
    d.image_size=size
    d.hash_algorithm='sha256'
    d.salt=os.urandom(32)
    d.flags=0
    h=hashlib.sha256(d.salt)
    with path.open('rb') as f:
        left=size
        while left:
            buf=f.read(min(left,1048576))
            if not buf:
                raise ValueError('Short read: '+name)
            left-=len(buf)
            h.update(buf)
    d.digest=h.digest()
    guard_old_image(path,d)
    return d


def known108(image,config):
    previous = {
        'aae794ba2281e18f83dd6594972569f2d2a5d887c476a3b7496a1dfd172fd52b',
        '9d7310edcb036a69e54473368f1337029c7aa0c96b43cd522b23c8b22d3e2e88',
        'ba4eb4f15d5a7420dbf0db7daac1402aac67a367fa6a6297b181966889e9973b',
        '6cabe59c355f2f64146622191921e81199840be22466b605cf500413ddea8a10',
    }
    current = {config['run50836339879'][k]['image'] for k in ('nova','rootless')}
    return image in previous | current

def verified_update107(source,limits,config,header,descriptors):
    """Recognize the signed 107–111 output, never a generic flags=1 ROM."""
    for name,size in {**LAYOUT107,**{n:x[0] for n,x in PIN107.items()}}.items():
        if limits[name]!=size:
            raise ValueError(f'111 update: different layout for {name}')
    with source['vbmeta_system'].open('rb') as f:
        if digest(f,limits['vbmeta_system']).hex()!=PIN107['vbmeta_system'][1]:
            raise ValueError('111 update: unknown system chain')
    with source['vbmeta'].open('rb') as f:
        blob=f.read(limits['vbmeta'])
    if (header.flags!=1 or header.algorithm_type!=1 or len(blob)!=limits['vbmeta']
            or not avbtool.verify_vbmeta_signature(header,blob)):
        raise ValueError('111 update: invalid existing root signature')
    with source['boot'].open('rb') as f:
        head=f.read(4096)
        n=struct.unpack_from('<I',head,8)[0]
        if head[:8]!=b'ANDROID!' or not 0<n<=96<<20:
            raise ValueError('111 update: boot header')
        image=digest(f,n).hex()
    if not known108(image,config):
        raise ValueError('111 update: not a recognized Marble 107–111 kernel')
    with source['vendor_boot'].open('rb') as f:
        head,_,_,_,bc=vendor_parts(marble_vendor_read(f,limits['vendor_boot']))
    if (hashlib.sha256(head[28:2076]).hexdigest()!='fcba0f8737a53cc48c602c2ca4f4adf0c8b1f5e8f75181738b1d2b1235d8e69b'
            or hashlib.sha256(bc).hexdigest()!='fbab70e49b81a2c679a7802d8e27712323ed79a2a7116bab037cf29b5198cba6'):
        raise ValueError('111 update: unknown vendor boot configuration')
    for name in ('boot','dtbo','vendor_boot','mi_ext','odm','vendor'):
        desc=only_hash(descriptors,name)
        if (not isinstance(desc,avbtool.AvbHashDescriptor) or desc.hash_algorithm!='sha256'
                or not 0<desc.image_size<=limits[name]):
            raise ValueError('111 update: unexpected descriptor for '+name)
        if name in ('mi_ext','odm') and desc.image_size!=limits[name]:
            raise ValueError('111 update: incomplete fixed image hash')
        guard_old_image(source[name],desc)
    recovery=only_hash(descriptors,'recovery')
    if not isinstance(recovery,avbtool.AvbChainPartitionDescriptor) or avb_info(source['recovery'])[2]!=recovery.public_key:
        raise ValueError('111 update: installed recovery key differs')
    return True

def signed107(source,limits,config,header,descriptors,overwrite):
    if header.flags!=1:
        return False
    if config.get("replace_module_sets") is not True:
        raise ValueError('Missing signed migration support')
    if overwrite:
        return verified_update107(source,limits,config,header,descriptors)
    return exact107(source,limits)


def check_installed_rom(source, limits, config, profile=None, *, overwrite=False):
    """Report independent incompatibilities before building any target image."""
    errors = []
    hdr, old_desc, _ = avb_info(source["vbmeta"])
    system_hdr, system_desc, system_key = avb_info(source["vbmeta_system"])
    already_disabled = config.get("preserve_disabled_avb") is True and avb_verification_disabled(hdr.flags)
    replace_module_sets = config.get("replace_module_sets") is True
    print(f"Marble 111: vbmeta={hdr.flags:#x}, vbmeta_system={system_hdr.flags:#x}",
          file=sys.stderr, flush=True)
    migration = signed107(source,limits,config,hdr,old_desc,overwrite)
    if migration:
        print("111: signed update" if overwrite else "111: signed migration",file=sys.stderr)
    if hdr.flags == 0:
        signed_metadata(source["vbmeta"], hdr)
        signed_metadata(source["vbmeta_system"], system_hdr)
        names = [d.partition_name for d in (*old_desc, *system_desc)
                 if isinstance(d, (avbtool.AvbHashDescriptor, avbtool.AvbHashtreeDescriptor))]
        if sorted(names) != sorted((*FIXED[1:], *PARTS[:5])):
            errors.append(f"AVB 0x0: unexpected partition descriptors {names}")
        if any(isinstance(d, avbtool.AvbChainPartitionDescriptor) for d in system_desc):
            errors.append("AVB 0x0: unexpected nested system chain")
    elif replace_module_sets and not already_disabled and not migration:
        errors.append(f"AVB flags={hdr.flags:#x}: no supported signed vendor migration. "
                      "This installer requires existing vbmeta flags 0x2 or 0x3. "
                      "0x1 disables hashtrees only. No partitions changed. No backup created.")
    profiled_disabled = profile is not None and profile.get("source_kind", "avb-disabled-raw") == "avb-disabled-raw"
    if profile is not None and not replace_module_sets:
        required_flags = 3 if profiled_disabled else 0
        if (hdr.flags, system_hdr.flags) != (required_flags, required_flags):
            errors.append("Installed AVB flags do not match the selected ROM profile")
    for name, header in (("vbmeta", hdr), ("vbmeta_system", system_hdr)):
        if header.flags not in ((1,) if migration and name=="vbmeta" else ((0, 2, 3) if already_disabled else (0,))) or header.public_key_metadata_size:
            errors.append(f"{name}: unsupported AVB flags={header.flags:#x}, "
                          f"public key metadata={header.public_key_metadata_size} bytes")
    chains = [d for d in old_desc if isinstance(d, avbtool.AvbChainPartitionDescriptor)]
    chain = {d.partition_name: d for d in chains}
    if len(chains) != 2 or set(chain) != {"recovery", "vbmeta_system"}:
        errors.append("Installed AVB chain does not match supported partition layout")
    else:
        if chain["recovery"].rollback_index_location != 1 or chain["vbmeta_system"].rollback_index_location != 2:
            errors.append("Unexpected rollback index locations")
        if system_key != chain["vbmeta_system"].public_key:
            errors.append("Installed system verification key differs from installed vbmeta")

    for name in ("vendor", "vendor_dlkm"):
        matches = [d for d in old_desc if getattr(d, "partition_name", None) == name]
        types = (avbtool.AvbHashtreeDescriptor, avbtool.AvbHashDescriptor) if name == "vendor" else (avbtool.AvbHashtreeDescriptor,)
        if len(matches) != 1 or not isinstance(matches[0], types):
            errors.append(f"{name}: missing, duplicate or unsupported AVB descriptor")
        elif name == "vendor_dlkm" and (matches[0].data_block_size, matches[0].hash_block_size) != (4096, 4096):
            errors.append(f"{name}: expected 4096-byte AVB data and hash blocks")
    for name in ("boot", "dtbo", "vendor_boot"):
        descriptors = [d for d in old_desc if getattr(d, "partition_name", None) == name]
        if len(descriptors) != 1 or not isinstance(descriptors[0], avbtool.AvbHashDescriptor):
            errors.append(f"{name}: expected exactly one AVB hash descriptor")
            continue
        if replace_module_sets and not already_disabled and not migration and name == "vendor_boot":
            try:
                guard_old_image(source[name], descriptors[0])
            except ValueError as error:
                errors.append(str(error))
        if not profiled_disabled and not replace_module_sets:
            try:
                guard_old_image(source[name], descriptors[0])
            except ValueError as error:
                errors.append(str(error))

    if profile is None and not overwrite and not config.get("adaptive_source_trees"):
        with source["dtbo"].open("rb") as old:
            try:
                if digest(old, config["dtbo_base_size"]).hex() != config["dtbo_base_sha256"]:
                    errors.append("Installed DTBO layout does not match a supported Marble profile")
            except ValueError as error:
                errors.append(f"dtbo: {error}")

    for descriptor in (*old_desc, *system_desc):
        if not isinstance(descriptor, avbtool.AvbHashtreeDescriptor):
            continue
        name = descriptor.partition_name
        if migration or already_disabled or name not in FIXED or name == "vbmeta_system":
            continue
        extent = max(descriptor.image_size, descriptor.tree_offset + descriptor.tree_size,
                     descriptor.fec_offset + descriptor.fec_size if descriptor.fec_size else 0)
        capacity = limits[name]
        if source[name].is_file():
            # The offline fixture can supply Android sparse files.
            reader = avbtool.ImageHandler(str(source[name]), read_only=True)
            try:
                capacity = reader.image_size
            finally:
                reader._image.close()
        if extent > capacity:
            errors.append(f"{name}: AVB descriptor needs {extent} bytes, partition provides {capacity}")
    try:
        fs = ext106.preflight(source, limits)
        print(f"Marble 111: vendor={fs}, vendor_dlkm=erofs", file=sys.stderr, flush=True)
    except (ValueError, OSError) as exc:
        errors.append(f"Vendor preflight: {exc}")
    if errors:
        raise ValueError("Installed ROM is incompatible:\n  " + "\n  ".join(errors))
    return hdr, old_desc, chain


# Edges are checked against ELF DT_NEEDED for both variants in release CI.
VENDOR_EDGES = {
    "bin/hw/vendor.xiaomi.hw.touchfeature@1.0-service": ("libmarble_touch_compat.so",),
    "lib64/libsdmcore.so": ("libmb_blfix.so",),
    "lib64/hw/vendor.qti.hardware.qteeconnector@1.0-impl.so": ("libmink_marble_66.so",),
    "lib64/vendor.qti.hardware.dsp-V1-ndk.so": ("android.hardware.common-V2-ndk.so",),
    **{"lib64/lib"+name+"rpc.so": ("vendor.qti.hardware.dsp-V1-ndk.so", "libmrpc_heap.so")
       for name in ("adsp", "cdsp", "sdsp")},
}


def repair_vendor(base, package, manifest):
    """Restore missing dependencies only for exact packaged consumers."""
    actions = {}
    checked = set()
    def installed(rel):
        path = base / rel
        if not os.path.lexists(path):
            return None
        if path.is_symlink() or path.resolve() != path or not path.is_file():
            return "foreign"
        return recipes.file_hash(path)

    def visit(rel):
        if rel in checked:
            return
        checked.add(rel)
        for name in VENDOR_EDGES.get(rel, ()):
            dep = "lib64/" + name
            action = manifest[dep]
            data = recipes.payload(package, action)
            expected = action["created_metadata"]["sha256"]
            if action["old"] is not None or recipes.digest(data) != expected:
                raise ValueError("Invalid library binding: " + dep)
            state = installed(dep)
            if state is None:
                parent = base / "lib64"
                if not parent.is_dir() or parent.resolve() != parent:
                    raise ValueError("Missing or redirected vendor/lib64")
                actions[dep] = action
            elif state != expected:
                print("Marble 111: preserving ROM-specific vendor/" + dep, flush=True)
                continue
            visit(dep)

    for rel in VENDOR_EDGES:
        if installed(rel) == recipes.digest(recipes.payload(package, manifest[rel])):
            visit(rel)
    print("Marble 111: missing vendor dependencies:", sorted(actions), flush=True)
    return actions


def install_mode(overwrite, source, work):
    if not overwrite:
        return "full"
    # Validate that installed vendor is mountable before selecting the donor path.
    with mounted(source["vendor"], work):
        pass
    return "overwrite-vendor"


def fixed_capacity(part,limit,desc,strict=False):
    tree = part=="vendor_dlkm" or (strict and isinstance(desc,avbtool.AvbHashtreeDescriptor))
    command = "add_hashtree_footer" if tree else "add_hash_footer"
    extra = ["--do_not_generate_fec"] if tree else []
    return int(avb(command, "--calc_max_image_size", *extra, "--partition_size",limit,
                   "--partition_name",part,"--hash_algorithm",desc.hash_algorithm))


def require_fit(part,raw,limit,capacity):
    if not (0 < raw <= capacity <= limit) or limit%4096:
        raise ValueError(f"{part}: image={raw} capacity={capacity} partition={limit}. Resize disabled.")
    print(f"Marble 111: {part} image={raw} capacity={capacity} fixed={limit}",flush=True)


def stage(archive, config, spec, output, private, variant, hardware_root=Path("/proc/device-tree"), *, expected_mode=None):
    source = {name: Path(entry["path"]).resolve(strict=True) for name, entry in spec.items()}
    limits = {name: entry["size"] for name, entry in spec.items()}
    overwrite, prefix, input_dtb = detect(source, limits)
    prefix = validate_profile_source(source, archive, prefix, input_dtb)
    mode = install_mode(overwrite, source, private)
    if expected_mode is not None and mode != expected_mode:
        raise ValueError("Installed partition mode changed after preflight")
    profile = json.loads(archive.read(prefix + "profile.json")) if prefix else None
    with source["vbmeta"].open("rb") as installed:
        initial_vbmeta = digest(installed, limits["vbmeta"])
    hdr, old_desc, chain = check_installed_rom(source, limits, config, profile, overwrite=bool(overwrite))
    replace_module_sets = config.get("replace_module_sets") is True
    migration = hdr.flags==1
    metadata = json.loads(archive.read(f"payload/{variant}/module-layout.json")) if replace_module_sets else {}

    for name in FIXED:
        (output / f"{name}.img").symlink_to(source[name])

    def target(name):
        return output / f"{name}.img"

    kernel = archive.read(f"kernels/{variant}")
    binding = config["run50836339879"][variant]
    if kernel_name(kernel) != "6.6.167-4k-marble-r1" or hashlib.sha256(kernel).hexdigest() != binding["image"]:
        raise ValueError("Selected kernel digest or release mismatch")
    for filename, key in (("components.zip", "components"), ("module-layout.json", "layout")):
        with archive.open(f"payload/{variant}/{filename}") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != binding[key]:
                raise ValueError(f"{variant} component binding mismatch: {filename}")
    with source["boot"].open("rb") as installed:
        header = installed.read(4096)
        length = struct.unpack_from("<I", header, 8)[0]
        if not 0 < length <= min(96 << 20, limits["boot"] - 4096):
            raise ValueError("Invalid installed kernel length")
        current_hash = digest(installed, length).hex()
    known_builds = {
        "aae794ba2281e18f83dd6594972569f2d2a5d887c476a3b7496a1dfd172fd52b": "108–110.1 Nova",
        "9d7310edcb036a69e54473368f1337029c7aa0c96b43cd522b23c8b22d3e2e88": "108–110.1 Rootless",
        "ba4eb4f15d5a7420dbf0db7daac1402aac67a367fa6a6297b181966889e9973b": "107 Nova",
        "6cabe59c355f2f64146622191921e81199840be22466b605cf500413ddea8a10": "107 Rootless",
    }
    for label in ("nova", "rootless"):
        known_builds[config["run50836339879"][label]["image"]] = "111 " + label
    print("Marble:", known_builds.get(current_hash, current_hash[:12]), "-> 111", variant, flush=True)
    print("Marble 111:", variant, "kernel SHA-256", binding["image"], flush=True)
    if current_hash == binding["image"]:
        print("Ядро уже совпадает / Same kernel as installed. Checking drivers and vendor.", flush=True)
    else:
        print("Замена ядра / Replacing kernel", current_hash, flush=True)
    target("boot").write_bytes(patch_boot(source["boot"], kernel, overwrite=bool(overwrite)))
    prepare_dtbo_payload(source, archive, prefix, config, profile, old_desc, hdr,
                         limits, target("dtbo"))
    if variant not in ("nova","rootless"):
        raise ValueError("Invalid Skyward kernel selection")
    recovery_suffix82 = "-nova" if variant == "nova" else ""
    recovery_path82 = "recovery/skyward-v4" + recovery_suffix82
    recovery_footer = archive.read("recovery/skyward-avb-footer" + recovery_suffix82)
    expected_img, expected_footer = config["recovery82"][variant]
    if len(recovery_footer) != 64 or hashlib.sha256(recovery_footer).hexdigest() != expected_footer:
        raise ValueError("Skyward Recovery AVB footer digest mismatch")
    if archive.getinfo(recovery_path82).file_size + 64 > limits["recovery"]:
        raise ValueError("Skyward payload overlaps the recovery footer")
    copy_member(archive, recovery_path82, target("recovery"))
    if hashlib.sha256(target("recovery").read_bytes()).hexdigest() != expected_img:
        raise ValueError("Skyward Recovery payload digest mismatch")
    print("Skyward modules verified for " + variant, flush=True)
    with target("recovery").open("r+b") as recovery:
        recovery.seek(limits["recovery"] - 64)
        recovery.write(recovery_footer)
    if target("recovery").stat().st_size != limits["recovery"]:
        raise ValueError("Skyward Recovery partition length mismatch")
    recovery_header, _, recovery_key = avb_info(target("recovery"))
    if recovery_header.flags or recovery_header.rollback_index < 1:
        raise ValueError("Unexpected Skyward recovery verification metadata")
    chain["recovery"].public_key = recovery_key

    with io.BufferedReader(StoredMember(archive, f"payload/{variant}/components.zip")) as member, zipfile.ZipFile(member) as components:
        recipe = json.loads(components.read("recipe.json"))
        rules = json.loads(archive.read("vendor-rules.json"))
        if not replace_module_sets or recipe["format"] != 1:
            raise ValueError("Expected complete 6.6.167 module inventory")
        if recipe["vendor_boot"]["dtb"] != "dtb/" + binding["dtb"]:
            raise ValueError("Selected DTB mismatch")
        paired_modules(components, recipe, metadata)
        recipe["vendor_boot"]["dtb_sha256"] = input_dtb
        components = module_deps.resolve_components(components, recipe, metadata, None, recipes.payload)
        if profile and hashlib.sha256(archive.read(prefix + "dtb")).hexdigest() != profile["trees"]["dtb"]:
            raise ValueError("Corrupt target DTB")
        if not overwrite or mode == "overwrite-vendor":
            with mounted(source["vendor"], output) as base:
                local = standby.updates(base)
                actions = {}
                if not overwrite:
                    actions, updates = compat.vendor_updates(base, recipe["filesystem"]["vendor"], rules)
                    local.update(updates)
                else:
                    actions = repair_vendor(base, components, recipe["filesystem"]["vendor"])
                if ext106.geometry(source["vendor"])[0] == "ext4":
                    capacity = fixed_capacity("vendor", limits["vendor"], only_hash(old_desc, "vendor"), hdr.flags == 0)
                    ext106.stage_copy(source["vendor"], base, target("vendor"), capacity,
                                      components, actions, local, _loop, mounted, private)
                else:
                    recipes.fs_stage(components, base, actions, output, "mkfs.erofs", "vendor",
                                 target("vendor"), local_updates=local)
        if mode in ("overwrite-vendor", "full"):
            if not (hdr.flags == 0 or migration or avb_verification_disabled(hdr.flags)) or not replace_module_sets:
                raise ValueError("Unsupported vendor module replacement mode")
            vendor_raw = target("vendor").stat().st_size
            vendor_original = limits["vendor"]
            vendor_descriptor = only_hash(old_desc, "vendor")
            require_fit("vendor",vendor_raw,vendor_original,
                        fixed_capacity("vendor",vendor_original,vendor_descriptor,hdr.flags == 0))
        dlkm = target("vendor_dlkm")
        limit = limits["vendor_dlkm"]
        if not 0 < limit <= config["dlkm_max"] or limit%4096:
            raise ValueError("Invalid vendor_dlkm geometry")
        cap = fixed_capacity("vendor_dlkm",limit,only_hash(old_desc,"vendor_dlkm"))
        with mounted(source["vendor_dlkm"], output) as base:
            # Keep classic LZ4 on roomy ports. Try compact formats only if needed.
            codecs = (["lz4hc,level=12"] if cap >= 32000000 else []) + ["deflate,level=9","lzma,level=6"]
            for codec in codecs:
                print("Marble 111: vendor_dlkm",codec,"capacity",cap,flush=True)
                recipes.fs_stage(components,base,recipe["filesystem"]["vendor_dlkm"],output,
                                 "mkfs.erofs","vendor_dlkm",dlkm,
                                 module_metadata=metadata["vendor_dlkm"],codec75=codec)
                raw = dlkm.stat().st_size
                if raw <= cap:
                    print("vendor_dlkm:", codec, "free after reserving AVB:", cap - raw, "bytes", flush=True)
                    break
                dlkm.unlink()
            require_fit("vendor_dlkm",raw,limit,cap)
        with source["vendor_boot"].open("rb") as in_boot:
            size = limits["vendor_boot"] if profile or replace_module_sets else only_hash(old_desc, "vendor_boot").image_size
            payload = marble_vendor_read(in_boot, size)
        target_dtb = select_vendor_dtb(archive, prefix, overwrite, payload, input_dtb)
        target("vendor_boot").write_bytes(marble_vendor_verify(payload, recipes.boot_stage(components, payload, recipe["vendor_boot"],
                                                            target_dtb=target_dtb,
                                                            module_metadata=metadata.get("vendor_boot")), target_dtb, limits["vendor_boot"]))
        del payload

    planned = OVERWRITE_PARTS if mode == "overwrite" else PARTS
    image_parts = tuple(name for name in planned if name not in ("recovery", "vbmeta"))
    identities = {name: staged_identity(target(name)) for name in ("boot", "vendor_boot", "dtbo")}
    changed = {name: sign_image(target(name), name, only_hash(old_desc, name), limits[name],
                                use_hash_footer=(replace_module_sets or profile is not None) and
                                                name == "vendor" and (hdr.flags != 0 or isinstance(only_hash(old_desc,name),avbtool.AvbHashDescriptor)))
               for name in image_parts}
    for name, identity in identities.items():
        check_signed_prefix(target(name), identity, limits[name])
    print("Marble 111: boot, vendor_boot and DTBO payloads verified after signing", flush=True)
    # vendor_boot is not a filesystem. Check the exact padded image on a read-only loop.
    with readonly_loop(target("vendor_boot")) as loop, loop.open("rb") as raw, target("vendor_boot").open("rb") as image:
        if digest(raw, limits["vendor_boot"]) != digest(image, limits["vendor_boot"]):
            raise ValueError("vendor_boot loop digest mismatch")
    # A ROM installed with verification disabled can have system-only
    # modifications that no longer match its fixed-partition descriptors.
    # This branch retains the installed disabled state and verifies only
    # the images we rebuild and the Recovery that we install.
    already_disabled = config.get("preserve_disabled_avb") is True and avb_verification_disabled(hdr.flags)
    if migration:
        if set(changed)!={"boot","dtbo","vendor","vendor_dlkm","vendor_boot"}:
            raise ValueError("Incomplete migration")
        refreshed=dict(changed)
        for part in ("mi_ext","odm"):
            refreshed[part]=fixed107(source[part],part,limits[part])
        descriptors=[refreshed.get(getattr(d,"partition_name",None),d) for d in old_desc]
        verified_chains=chain
        verified_fixed=("mi_ext","odm")
    elif already_disabled:
        descriptors = [*changed.values(), chain["recovery"]]
        verified_chains = {"recovery": chain["recovery"]}
        verified_fixed = ()
        print("Installed AVB is disabled; checking the rebuilt partitions and Recovery.", flush=True)
    else:
        descriptors = [changed.get(getattr(d, "partition_name", None), d) for d in old_desc]
        verified_chains = chain
        verified_fixed = FIXED
    # This setting affects the bootloader. avbtool still verifies every
    # packaged image and both subordinate chains before the write list exists.
    flags = hdr.flags
    print("Checking rebuilt AVB chain", flush=True)
    algorithm = avbtool.lookup_algorithm_by_type(hdr.algorithm_type)[0] if flags == 0 else "SHA256_RSA2048"
    bits = algorithm.split("_RSA")[1]
    ephemeral = private / "avb-signing.pem"
    try:
        process = subprocess.run(["openssl", "genpkey", "-algorithm", "RSA",
                                  "-pkeyopt", f"rsa_keygen_bits:{bits}", "-out", ephemeral],
                                 capture_output=True, text=True)
        if process.returncode:
            raise RuntimeError("Cannot generate temporary AVB key")
        blob = avbtool.Avb()._generate_vbmeta_blob(
            algorithm_name=algorithm, key_path=str(ephemeral), public_key_metadata_path=None,
            descriptors=descriptors, chain_partitions=None, rollback_index=hdr.rollback_index,
            flags=flags, rollback_index_location=hdr.rollback_index_location, props=None,
            props_from_file=None, kernel_cmdlines=None, setup_rootfs_from_kernel=None,
            ht_desc_to_setup=None, include_descriptors_from_image=None, signing_helper=None,
            signing_helper_with_files=None, release_string=hdr.release_string,
            append_to_release_string=None, required_libavb_version_minor=hdr.required_libavb_version_minor,
        )
        assert len(blob) <= limits["vbmeta"]
        target("vbmeta").write_bytes(blob.ljust(limits["vbmeta"], b"\0"))
        # avbtool applies --key to every chained image. Check the local
        # root key separately and pin the two subordinate keys by descriptor.
        expected_root_key = avbtool.RSAPublicKey(str(ephemeral)).encode()
        signed_header, _, signed_key = avb_info(target("vbmeta"))
        if signed_key != expected_root_key or signed_header.flags != flags:
            raise ValueError("Rebuilt vbmeta key or flags differ from the package policy")
        chain_args = []
        for name, descriptor in sorted(verified_chains.items()):
            key_file = private / f"expected-{name}.avbpubkey"
            key_file.write_bytes(descriptor.public_key)
            chain_args.extend(("--expected_chain_partition",
                               f"{name}:{descriptor.rollback_index_location}:{key_file}"))
        # Flag 1 keeps the ROM's existing hashtrees disabled. Its subordinate
        # vbmeta_system is pinned byte-for-byte, including the verified signing
        # key. Its stale product tree cannot be validated against this port.
        if migration:
            with source["vbmeta"].open("rb") as installed:
                if digest(installed,limits["vbmeta"]) != initial_vbmeta:
                    raise ValueError('Signed root changed while staging')
            signed107(source,limits,config,hdr,avb_info(source["vbmeta"])[1],overwrite)
            avb("verify_image","--image",target("recovery"))
        verification = avb("verify_image", *([] if migration else ["--follow_chain_partitions"]), "--image",
                           target("vbmeta"), *chain_args)
    finally:
        ephemeral.unlink(missing_ok=True)
    for name in (*changed, *verified_fixed, "recovery"):
        assert f"{name}:" in verification, name
    if flags == 0:
        print("111: AVB 0x0 verified with new root. Bootloader acceptance untested.")
    if migration:
        print("111: signed candidate verified. System metadata pinned, product tree NOT verified. Bootloader acceptance untested.")
    (private / "avb-results").write_text(verification)
    if already_disabled:
        # The temporary root above verifies the generated images in isolation.
        # Retain the installed bootloader input, including its key and chains.
        size = limits["vbmeta"]
        with source["vbmeta"].open("rb") as installed:
            original = installed.read(size)
        if len(original) != size:
            raise ValueError("Could not read the complete installed vbmeta partition")
        original_flags = struct.unpack_from(">I", original, 120)[0] if original[:4] == b"AVB0" else -1
        if (original_flags != hdr.flags or not avb_verification_disabled(original_flags)
                or hashlib.sha256(original).digest() != initial_vbmeta):
            raise ValueError("Installed vbmeta changed while building the candidate")
        target("vbmeta").write_bytes(original.ljust(size, b"\0"))
        (private / "preserve-vbmeta").touch(exist_ok=False)
        print("Verified rebuilt images with a separate signing root; keeping installed vbmeta.", flush=True)
    with (private / "targets").open("w") as out:
        for name in planned:
            with target(name).open("rb") as stream:
                out.write(f"{name} {limits[name]} {hashlib.file_digest(stream, 'sha256').hexdigest()}\n")

def release_inputs(archive):
    pinned = {
        "profile.json": "__PROFILE111__",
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
                raise ValueError("Marble 111 input mismatch: " + path)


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
    print("Marble 111: 86 early drivers paired with 441 vendor modules", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("variant", choices=("rootless", "nova", "inspect"))
    parser.add_argument("map", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("private", type=Path)
    parser.add_argument("--hardware-root", type=Path, default=Path("/proc/device-tree"),
                        help="device-tree property directory (can be a fixture during offline testing)")
    parser.add_argument("--inspect", action="store_true")
    parser.add_argument("--expect", choices=("full", "overwrite", "overwrite-vendor"))
    args = parser.parse_args()
    if args.variant == "inspect" and not args.inspect:
        parser.error("inspection cannot stage images")
    spec = {}
    for row in args.map.read_text().splitlines():
        name, raw_size, path = row.split(" ", 2)
        assert name not in spec
        spec[name] = {"size": int(raw_size), "path": path}
    assert set(spec) == set(PARTS + FIXED)
    recipes.mounted = mounted
    with zipfile.ZipFile(args.archive) as archive:
        release_inputs(archive)
        config = json.loads(archive.read("profile.json"))
        if args.inspect:
            source = {name: Path(entry["path"]).resolve(strict=True) for name, entry in spec.items()}
            limits = {name: entry["size"] for name, entry in spec.items()}
            result, prefix, input_dtb = detect(source, limits)
            prefix = validate_profile_source(source, archive, prefix, input_dtb)
            profile = json.loads(archive.read(prefix + "profile.json")) if prefix else None
            check_installed_rom(source, limits, config, profile, overwrite=bool(result))
            print(install_mode(result, source, args.private))
        else:
            stage(archive, config, spec, args.output, args.private, args.variant, args.hardware_root,
                  expected_mode=args.expect)

if __name__ == "__main__":
    try:
        main()
    except ValueError as error:
        sys.exit(f"Marble 111: {error}")

