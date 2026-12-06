#!/usr/bin/env python3
"""
Generates a 32x32 PNG tray icon for Notifi using only Python stdlib.
No Pillow or other dependencies required.

Usage:
  python apps/desktop/scripts/create-tray-icon.py
"""
import os
import struct
import zlib


def _pack_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def make_png(width: int, height: int, rgba_rows: list[list[tuple[int, int, int, int]]]) -> bytes:
    sig   = b"\x89PNG\r\n\x1a\n"
    ihdr  = _pack_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))

    raw = bytearray()
    for row in rgba_rows:
        raw.append(0)  # filter type: None
        for r, g, b, a in row:
            raw += bytes([r, g, b, a])

    idat = _pack_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    iend = _pack_chunk(b"IEND", b"")
    return sig + ihdr + idat + iend


def generate_icon(size: int = 32) -> bytes:
    """Indigo rounded-square with a white 'N' letterform."""
    cx = cy = (size - 1) / 2.0
    radius  = size / 2.0 - 2          # circle radius for the background
    corner  = size * 0.22             # rounded-rect corner radius approximation

    # Background colour (indigo-500)
    BG  = (99, 102, 241, 230)
    FG  = (255, 255, 255, 240)   # letter colour
    NIL = (0, 0, 0, 0)           # transparent

    rows: list[list[tuple[int, int, int, int]]] = []
    for y in range(size):
        row: list[tuple[int, int, int, int]] = []
        for x in range(size):
            dx, dy = abs(x - cx), abs(y - cy)
            # Rounded rectangle: inside if within the inset square,
            # or within the corner circles
            inner = size / 2.0 - 2.5
            in_rect = dx <= inner and dy <= inner
            in_corner = (
                (dx - (inner - corner)) ** 2 + (dy - (inner - corner)) ** 2
            ) <= corner ** 2
            in_bg = in_rect or (dx > inner - corner and dy > inner - corner and in_corner)

            if not in_bg:
                row.append(NIL)
                continue

            # Simple 'N' letterform via pixel drawing
            # Scale letter to ~60% of icon width, centred
            lx = (x - size * 0.22) / (size * 0.56)   # 0..1 across letter
            ly = (y - size * 0.22) / (size * 0.56)   # 0..1 down letter
            thickness = 0.18
            in_letter = False

            if 0.0 <= lx <= 1.0 and 0.0 <= ly <= 1.0:
                # Left vertical stroke
                if lx < thickness:
                    in_letter = True
                # Right vertical stroke
                elif lx > 1.0 - thickness:
                    in_letter = True
                # Diagonal from top-left to bottom-right
                # The diagonal line: ly ≈ lx  (top-left → bottom-right)
                elif abs(ly - lx) < thickness * 1.2:
                    in_letter = True

            row.append(FG if in_letter else BG)
        rows.append(row)

    return make_png(size, size, rows)


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(__file__), "..", "resources", "tray-icon.png")
    out = os.path.normpath(out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "wb") as f:
        f.write(generate_icon(32))
    print(f"Tray icon written to {out}")
