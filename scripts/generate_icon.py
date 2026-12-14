"""Generate crisp multi-resolution DailyFocus app icon (.ico and .png)."""

from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw


def generate_icons(assets_dir: Path) -> None:
    assets_dir.mkdir(parents=True, exist_ok=True)
    size = 1024
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Outer dark rounded square / circle badge
    pad = 48
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=230,
        fill=(24, 26, 32, 255),
        outline=(54, 60, 74, 255),
        width=18,
    )

    # Five harmonized Morandi arc segments around inner ring
    ring_pad = 165
    bbox = [ring_pad, ring_pad, size - ring_pad, size - ring_pad]
    arc_width = 58
    segments = [
        (-90, -18, (79, 168, 130, 255)),   # Mint (Study)
        (-10, 56, (75, 139, 190, 255)),    # Blue (Deep Work)
        (64, 128, (149, 117, 205, 255)),   # Purple (Research)
        (136, 202, (212, 165, 72, 255)),   # Amber (Personal Life)
        (210, 262, (142, 146, 155, 235)),  # Gray (Routine)
    ]
    for start_deg, end_deg, color in segments:
        draw.arc(bbox, start=start_deg, end=end_deg, fill=color, width=arc_width)

    # Crisp clock hands pointing to ~2:10 (clean focus aesthetics)
    cx, cy = size // 2, size // 2
    # Hour hand
    h_angle = math.radians(-50)
    hx = cx + int(math.cos(h_angle) * 165)
    hy = cy + int(math.sin(h_angle) * 165)
    draw.line([(cx, cy), (hx, hy)], fill=(238, 241, 246, 255), width=42, joint="curve")
    draw.ellipse([hx - 21, hy - 21, hx + 21, hy + 21], fill=(238, 241, 246, 255))

    # Minute hand
    m_angle = math.radians(-155)
    mx = cx + int(math.cos(m_angle) * 235)
    my = cy + int(math.sin(m_angle) * 235)
    draw.line([(cx, cy), (mx, my)], fill=(79, 168, 130, 255), width=32)
    draw.ellipse([mx - 16, my - 16, mx + 16, my + 16], fill=(79, 168, 130, 255))

    # Center glowing hub
    draw.ellipse([cx - 42, cy - 42, cx + 42, cy + 42], fill=(24, 26, 32, 255))
    draw.ellipse([cx - 28, cy - 28, cx + 28, cy + 28], fill=(79, 168, 130, 255))

    png_256 = img.resize((256, 256), Image.Resampling.LANCZOS)
    png_256.save(assets_dir / "app.png")

    icon_sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    img.save(assets_dir / "app.ico", format="ICO", sizes=icon_sizes)
    print(f"Generated {assets_dir / 'app.ico'} and {assets_dir / 'app.png'}")


if __name__ == "__main__":
    generate_icons(Path(__file__).resolve().parent.parent / "assets")
