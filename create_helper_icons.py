"""Create deterministic, opaque PNG app icons using the PNG specification."""
from pathlib import Path
import struct
import zlib

GLYPHS = {
    'T': ('11111', '00100', '00100', '00100', '00100', '00100', '00100'),
    'C': ('01111', '10000', '10000', '10000', '10000', '10000', '01111'),
    'S': ('01111', '10000', '10000', '01110', '00001', '00001', '11110'),
}


def chunk(kind, data):
    return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))


def make_icons(initials, directory):
    variants = [('Icon60x60@2x.png', 120), ('Icon60x60@3x.png', 180),
                ('Icon76x76@2x.png', 152), ('Icon83.5x83.5@2x.png', 167)]
    for name, size in variants:
        pixels = bytearray(bytes((31, 81, 166)) * size * size)
        scale = max(1, size // 17)
        left, bottom = (size - 11 * scale) // 2, (size - 7 * scale) // 2
        for index, letter in enumerate(initials):
            for gy, row in enumerate(GLYPHS[letter]):
                for gx, bit in enumerate(row):
                    if bit != '1':
                        continue
                    for dy in range(scale):
                        for dx in range(scale):
                            x = left + (index * 6 + gx) * scale + dx
                            y = bottom + gy * scale + dy
                            at = 3 * (y * size + x)
                            pixels[at:at + 3] = b'\xff\xff\xff'
        rows = b''.join(b'\0' + pixels[y * size * 3:(y + 1) * size * 3] for y in range(size))
        png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 2, 0, 0, 0))
               + chunk(b'IDAT', zlib.compress(rows, 9)) + chunk(b'IEND', b''))
        Path(directory, name).write_bytes(png)
