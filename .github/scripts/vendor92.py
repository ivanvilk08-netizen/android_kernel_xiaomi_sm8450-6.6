"""Install the bounded vendor_boot probe and post-rebuild checks."""
from one79 import once

runtime = '''def marble_vendor_read(stream, limit):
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
    return image


def marble_vendor_verify(before, after, expected, limit):
    if not after or len(after) > limit:
        raise ValueError("Rebuilt vendor_boot does not fit")
    old_config = vendor_parts(before)[4]
    _, ram, dtb, _, config = vendor_parts(after)
    if not ram or not dtb or (expected is not None and dtb != expected):
        raise ValueError("Rebuilt vendor_boot ramdisk or DTB mismatch")
    if old_config != config:
        raise ValueError("Rebuilt vendor_boot changed bootconfig")
    return after


'''
def install(stage):
    anchor='def select_vendor_dtb('
    stage=once(stage,anchor,runtime+anchor)
    stage=once(stage,'dtb = vendor_parts(f.read(limits["vendor_boot"]))[2]',
               'dtb = vendor_parts(marble_vendor_read(f, limits["vendor_boot"]))[2]')
    stage=once(stage,'payload = in_boot.read(size)',
               'payload = in_boot.read(size)\n            if len(payload) != size:\n                raise ValueError("Short vendor_boot source")')
    stage=once(stage,'target("vendor_boot").write_bytes(recipes.boot_stage(',
               'target("vendor_boot").write_bytes(marble_vendor_verify(payload, recipes.boot_stage(')
    stage=once(stage,'module_metadata=metadata.get("vendor_boot")))',
               'module_metadata=metadata.get("vendor_boot")), target_dtb, limits["vendor_boot"]))\n        del payload')
    return stage
