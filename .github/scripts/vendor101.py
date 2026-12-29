"""Preserve original v4 metadata explicitly, including Android port bootconfig."""
from one79 import once

runtime = '''def marble_vendor_layout(image):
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


'''
def install(stage):
    stage=once(stage,'def marble_vendor_read(',runtime+'def marble_vendor_read(')
    stage=once(stage,'    return image\n\n\ndef marble_vendor_verify',
        '    marble_vendor_layout(image)\n    return image\n\n\ndef marble_vendor_verify')
    stage=once(stage,'''    old_config = vendor_parts(before)[4]
    _, ram, dtb, _, config = vendor_parts(after)''','''    marble_vendor_layout(before)
    if marble_vendor_layout(after) != len(after):
        raise ValueError("Unexpected vendor_boot trailer")
    old_header, _, _, old_table, old_config = vendor_parts(before)
    header, ram, dtb, table, config = vendor_parts(after)
    if old_header[:24]+old_header[28:2100]+old_header[2104:] != header[:24]+header[28:2100]+header[2104:]:
        raise ValueError("vendor_boot header metadata changed")
    if table[4:] != old_table[4:]:
        raise ValueError("vendor_boot fragment identity or board ID changed")''')
    return stage

def preserve(recipe):
    return once(recipe,'    bootconfig = quiet_vendor_bootconfig(bootconfig)',
                '    # Preserve the installed bootconfig byte for byte, including vendor diagnostics.')
