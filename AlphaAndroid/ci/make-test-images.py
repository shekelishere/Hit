"""Writes test PNGs without any image library: a photo, an exact copy,
a half-size copy, and a phone-sized screenshot."""
import math
import struct
import sys
import zlib


def png(path, width, height, pixel):
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            rows.extend(pixel(x / width, y / height))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(bytes(rows), 6)))
        f.write(chunk(b"IEND", b""))


def scene(u, v):
    # A "landscape": sky, sun, hills. Same picture at any resolution.
    sky = (int(90 + 100 * v), int(150 + 80 * v), 235)
    if (u - 0.72) ** 2 + (v - 0.25) ** 2 < 0.01:
        return (255, 220, 90)
    hill = 0.62 + 0.08 * math.sin(u * 9) + 0.05 * math.cos(u * 23)
    if v > hill:
        return (40, int(120 + 60 * (1 - v)), 50)
    return sky


def screen(u, v):
    if v < 0.06:
        return (30, 30, 30)
    if 0.1 < v < 0.9 and 0.05 < u < 0.95 and int(v * 30) % 3 == 0:
        return (200, 200, 210)
    return (245, 245, 250)


out = sys.argv[1]
png(f"{out}/a.png", 800, 600, scene)
png(f"{out}/c.png", 400, 300, scene)
png(f"{out}/shot.png", 540, 1170, screen)
