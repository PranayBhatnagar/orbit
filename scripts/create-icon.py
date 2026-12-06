#!/usr/bin/env python3
"""
Generates the Notifi app icon at all required sizes using Pillow.

Design:
  - Background: Rounded square, indigo→violet diagonal gradient
  - Lettermark: Bold geometric "N" in white
  - Badge: Amber notification dot, top-right of the N
  - Subtle glass highlight on the upper half

Outputs: 16 24 32 48 64 96 128 256 512 px PNG files
"""
from __future__ import annotations
import os
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw
except ImportError:
    sys.exit("Pillow is required:  pip install Pillow")


def lerp(a: int, b: int, t: float) -> int:
    return int(a + t * (b - a))


def create_icon(out_size: int) -> Image.Image:
    SCALE  = 4                      # render at 4× for smooth anti-aliasing
    S      = out_size * SCALE
    pad    = max(1, int(S * 0.048))
    radius = int(S * 0.22)

    # ── Gradient background: #4338ca → #7c3aed (diagonal top-left to bottom-right)
    C1 = (67, 56, 202)              # indigo-700
    C2 = (124, 58, 237)             # violet-600

    bg = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    bg_draw = ImageDraw.Draw(bg)
    for y in range(S):
        t = y / S
        bg_draw.line(
            [(0, y), (S - 1, y)],
            fill=(lerp(C1[0], C2[0], t), lerp(C1[1], C2[1], t), lerp(C1[2], C2[2], t), 255),
        )

    # ── Rounded rectangle mask
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [pad, pad, S - pad - 1, S - pad - 1], radius=radius, fill=255
    )

    icon = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    icon.paste(bg, mask=mask)

    # ── Glass highlight: subtle white overlay on upper half
    hi = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(hi).rounded_rectangle(
        [pad, pad, S - pad - 1, S // 2 + radius // 2], radius=radius, fill=(255, 255, 255, 16)
    )
    icon = Image.alpha_composite(icon, hi)

    # ── N lettermark ──────────────────────────────────────────────────────────
    # Box occupies 54% width × 60% height, centred with a tiny upward nudge
    box_w  = int(S * 0.54)
    box_h  = int(S * 0.60)
    bx     = (S - box_w) // 2
    by     = (S - box_h) // 2 - int(S * 0.01)
    stroke = int(box_w * 0.21)

    n_layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    n_draw  = ImageDraw.Draw(n_layer)
    WHITE   = (255, 255, 255, 245)

    # Left vertical stroke
    n_draw.rectangle([bx, by, bx + stroke, by + box_h], fill=WHITE)

    # Right vertical stroke
    n_draw.rectangle([bx + box_w - stroke, by, bx + box_w, by + box_h], fill=WHITE)

    # Diagonal: parallelogram top-left → bottom-right
    # vertices: outer-TL, inner-TL, outer-BR, inner-BR
    n_draw.polygon(
        [
            (bx,              by),
            (bx + stroke,     by),
            (bx + box_w,      by + box_h),
            (bx + box_w - stroke, by + box_h),
        ],
        fill=WHITE,
    )

    icon = Image.alpha_composite(icon, n_layer)

    # ── Amber notification dot ────────────────────────────────────────────────
    dot_r  = int(S * 0.112)
    dot_cx = bx + box_w + int(S * 0.005)
    dot_cy = by              - int(S * 0.010)

    # Keep dot inside icon bounds
    dot_cx = min(dot_cx, S - pad - dot_r - 2)
    dot_cy = max(dot_cy, pad + dot_r + 2)

    dot_layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    dot_draw  = ImageDraw.Draw(dot_layer)

    border = max(2, int(S * 0.018))

    # Background ring (matches gradient edge colour)
    dot_draw.ellipse(
        [dot_cx - dot_r - border, dot_cy - dot_r - border,
         dot_cx + dot_r + border, dot_cy + dot_r + border],
        fill=(124, 58, 237, 220),
    )
    # Amber fill
    dot_draw.ellipse(
        [dot_cx - dot_r, dot_cy - dot_r, dot_cx + dot_r, dot_cy + dot_r],
        fill=(245, 158, 11, 255),
    )
    # Inner highlight
    hi_r = max(2, dot_r - int(dot_r * 0.35))
    dot_draw.ellipse(
        [dot_cx - hi_r + int(dot_r * 0.1), dot_cy - hi_r + int(dot_r * 0.1),
         dot_cx + hi_r - int(dot_r * 0.3), dot_cy + hi_r - int(dot_r * 0.3)],
        fill=(251, 191, 36, 130),
    )

    icon = Image.alpha_composite(icon, dot_layer)

    # ── Downscale with Lanczos (best quality)
    return icon.resize((out_size, out_size), Image.LANCZOS)


def install_xdg(base: Path) -> dict[int, Path]:
    """Install icons into the XDG hicolor icon theme."""
    sizes = [16, 24, 32, 48, 64, 96, 128, 256, 512]
    paths = {}
    for s in sizes:
        dest = base / f"hicolor/{s}x{s}/apps"
        dest.mkdir(parents=True, exist_ok=True)
        p = dest / "notifi.png"
        create_icon(s).save(p, "PNG")
        paths[s] = p
    return paths


def main() -> None:
    home  = Path.home()
    icons = home / ".local/share/icons"
    misc  = home / ".local/share/notifi"
    misc.mkdir(parents=True, exist_ok=True)

    print("Generating icons…")
    paths = install_xdg(icons)
    for s, p in paths.items():
        print(f"  {s:>4}px → {p}")

    # Also write a copy at 512 for electron-builder / desktop file reference
    top = Path(__file__).parent.parent / "apps/desktop/resources"
    top.mkdir(parents=True, exist_ok=True)
    for s in (32, 256, 512):
        create_icon(s).save(top / f"icon-{s}.png", "PNG")
        if s == 32:
            create_icon(32).save(top / "tray-icon.png", "PNG")

    print(f"\nIcons installed to {icons}/hicolor/")
    print(f"App resources updated at {top}/")

    # Update icon cache
    os.system("gtk-update-icon-cache -f -t ~/.local/share/icons/hicolor/ 2>/dev/null")
    os.system("update-desktop-database ~/.local/share/applications/ 2>/dev/null")
    print("Icon cache refreshed.")


if __name__ == "__main__":
    main()
