#!/usr/bin/env python3
"""Generate the Asad application icons (rounded teal tile with an A mark)."""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SIZES = [22, 24, 32, 48, 64, 128, 256]
BASE = 1024


def lerp(a, b, t):
    return int(round(a + (b - a) * t))


def render(size):
    # Work large, then downsample for smooth edges.
    img = Image.new("RGBA", (BASE, BASE), (0, 0, 0, 0))
    # Gradient tile with rounded corners.
    grad = Image.new("RGBA", (BASE, BASE), (0, 0, 0, 0))
    px = grad.load()
    top = (117, 230, 165)
    bottom = (51, 184, 189)
    for y in range(BASE):
        t = y / (BASE - 1)
        color = (lerp(top[0], bottom[0], t), lerp(top[1], bottom[1], t), lerp(top[2], bottom[2], t), 255)
        for x in range(BASE):
            px[x, y] = color
    mask = Image.new("L", (BASE, BASE), 0)
    draw_mask = ImageDraw.Draw(mask)
    draw_mask.rounded_rectangle((0, 0, BASE - 1, BASE - 1), radius=int(BASE * 0.26), fill=255)
    img.paste(grad, (0, 0), mask)
    draw = ImageDraw.Draw(img)
    ink = (11, 27, 38, 255)
    # Stylised A mark for Asad, drawn as strokes with rounded ends.
    w = int(BASE * 0.105)
    r = w // 2
    strokes = [
        [(0.275, 0.73), (0.50, 0.285), (0.725, 0.73)],
        [(0.385, 0.585), (0.615, 0.585)],
    ]
    for stroke in strokes:
        pts = [(int(x * BASE), int(y * BASE)) for x, y in stroke]
        draw.line(pts, fill=ink, width=w, joint="curve")
        for x, y in pts:
            draw.ellipse((x - r, y - r, x + r, y + r), fill=ink)
    # Small dot as in the in-app logo.
    cx, cy, rr = int(0.80 * BASE), int(0.21 * BASE), int(0.062 * BASE)
    draw.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=(245, 250, 252, 255))
    return img.resize((size, size), Image.LANCZOS)


def main():
    for size in SIZES:
        folder = ROOT / "assets" / "icons" / "hicolor" / f"{size}x{size}" / "apps"
        folder.mkdir(parents=True, exist_ok=True)
        icon = render(size)
        icon.save(folder / "asad.png")
        if size == 256:
            icon.save(folder / "asad.png")
    # A generic scalable-friendly fallback copy at assets/asad.png
    render(128).save(ROOT / "assets" / "asad.png")
    print("icons written")


if __name__ == "__main__":
    main()
