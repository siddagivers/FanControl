"""Generate the application icon (fan motif) as PNGs for the .deb package.

Usage: python3 make_icon.py <output-dir>   # writes 48/128/256 px variants

SPDX-License-Identifier: GPL-3.0-or-later
"""

import math
import os
import sys

from PIL import Image, ImageDraw

BG = (22, 29, 45, 255)        # panel
BG2 = (28, 36, 56, 255)       # panel2
ACCENT = (79, 195, 247, 255)  # accent blue
HUB = (231, 237, 247, 255)    # light


def draw_fan(size):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size / 256.0

    # rounded background
    d.rounded_rectangle([4 * s, 4 * s, size - 4 * s, size - 4 * s],
                        radius=48 * s, fill=BG)
    d.rounded_rectangle([4 * s, 4 * s, size - 4 * s, size - 4 * s],
                        radius=48 * s, outline=ACCENT, width=max(1, int(3 * s)))

    cx = cy = size / 2
    R = 88 * s   # blade reach
    r_hub = 20 * s

    # three fan blades
    for k in range(3):
        base = math.radians(120 * k - 90)
        p0 = (cx + math.cos(base) * r_hub, cy + math.sin(base) * r_hub)
        # blade as a curved wedge: two arcs
        pts = []
        steps = 24
        for i in range(steps + 1):
            a = base + (math.pi / 3.2) * (i / steps)
            rad = r_hub + (R - r_hub) * math.sin(math.pi * (i / steps)) ** 0.7
            pts.append((cx + math.cos(a) * rad, cy + math.sin(a) * rad))
        for i in range(steps + 1):
            a = base + (math.pi / 3.2) * (1 - i / steps)
            rad = r_hub + 6 * s
            pts.append((cx + math.cos(a) * rad, cy + math.sin(a) * rad))
        d.polygon(pts, fill=ACCENT)

    # hub
    d.ellipse([cx - r_hub, cy - r_hub, cx + r_hub, cy + r_hub], fill=BG2,
              outline=HUB, width=max(1, int(4 * s)))
    d.ellipse([cx - 6 * s, cy - 6 * s, cx + 6 * s, cy + 6 * s], fill=HUB)
    return img


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    for size in (48, 128, 256):
        img = draw_fan(size)
        sub = os.path.join(out, f"{size}x{size}", "apps")
        os.makedirs(sub, exist_ok=True)
        img.save(os.path.join(sub, "corsair-fan-control.png"))
        print("wrote", os.path.join(sub, "corsair-fan-control.png"))


if __name__ == "__main__":
    main()
