"""Build the README header and the catalog favicon from the Nano Banana drafts in this folder.

  docs/branding/light-cad-hero.jpg     README banner, 1600 px, 2.8:1: name, tagline and drawing
  docs/branding/light-cad-social.png   GitHub social preview, 1280x640, same content at 2:1
  docs/branding/light-cad-icon.png     the lamp icon, 1024 px
  web/favicon.png                      128 px, cropped tight on the lamp
  docs/branding/light-cad.ico          same crop, 16-256 px, for the desktop shortcut

The drafts are "no text" art: hero-draft.jpg has the drawing on the right and empty blueprint grid
on the left, icon-draft.jpg is the lamp on slate. Text is composed here, never generated.

Usage (from the repo root): .venv/Scripts/python.exe docs/branding/hero-wip/build_branding.py
Fonts: Inter and JetBrains Mono (OFL, licences next to them in fonts/).
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
BRANDING = HERE.parent
ROOT = BRANDING.parents[1]
INTER = HERE / "fonts/inter-latin-wght-normal.woff2"
MONO = HERE / "fonts/jetbrains-mono-latin-wght-normal.woff2"

# web/styles.css (dark theme)
INK, MUTED, ACCENT = "#e6e9ed", "#98a1ab", "#4f8bff"
NAME = "Light CAD"
TAGLINE = "Parts designed as code, finished when measured."
TAGS = ["python", "build123d", "3d print"]
SS = 4  # supersampling for the dots


def bright_bbox(im, threshold=90):
    a = np.asarray(im.convert("L")) > threshold
    ys, xs = np.where(a.any(1))[0], np.where(a.any(0))[0]
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


def font(path, size, weight):
    f = ImageFont.truetype(str(path), size)
    f.set_variation_by_axes([weight])
    return f


def cover(src, size, margin_r):
    """Scale the draft to cover the canvas, drawing pinned to the right, centred vertically."""
    W, H = size
    x0, y0, x1, y1 = bright_bbox(src)
    s = max(W / src.width, H / src.height)
    scaled = src.resize((round(src.width * s), round(src.height * s)), Image.LANCZOS)
    ox = min(0, max(W - scaled.width, round(W - margin_r - x1 * s)))
    oy = round(H / 2 - (y0 + y1) / 2 * s)
    oy = min(0, max(H - scaled.height, oy))
    if (y1 - y0) * s > H:
        raise SystemExit(f"drawing taller than the {W}x{H} canvas")
    canvas = Image.new("RGB", size)
    canvas.paste(scaled, (ox, oy))
    return canvas, round(ox + x0 * s)


def fit(text, size, weight, max_w):
    while size > 10:
        f = font(INTER, size, weight)
        if f.getlength(text) <= max_w:
            return f
        size -= 2
    return font(INTER, size, weight)


def compose(src, size, out, margin_r, left, name_px):
    W, H = size
    canvas, draw_left = cover(src, size, margin_r)
    max_w = draw_left - left - round(0.04 * W)
    f_name = fit(NAME, name_px, 700, max_w)
    n = f_name.size
    f_tag = font(INTER, round(n * 0.26), 400)
    # too wide for one line: break after the comma rather than shrink it
    tagline = TAGLINE if f_tag.getlength(TAGLINE) <= max_w else TAGLINE.replace(", ", ",\n", 1)
    f_mono = font(MONO, round(n * 0.19), 400)

    d = ImageDraw.Draw(canvas)
    nb = d.textbbox((0, 0), NAME, font=f_name)
    tb = d.multiline_textbbox((0, 0), tagline, font=f_tag, spacing=round(f_tag.size * 0.35))
    mb = d.textbbox((0, 0), "python", font=f_mono)
    gap1, gap2 = round(n * 0.28), round(n * 0.4)
    block = (nb[3] - nb[1]) + gap1 + (tb[3] - tb[1]) + gap2 + (mb[3] - mb[1])
    y = (H - block) // 2

    d.text((left - nb[0], y - nb[1]), NAME, font=f_name, fill=INK)
    y += nb[3] - nb[1] + gap1
    d.multiline_text(
        (left - tb[0], y - tb[1]),
        tagline,
        font=f_tag,
        fill=MUTED,
        spacing=round(f_tag.size * 0.35),
    )
    y += tb[3] - tb[1] + gap2

    # the stack, in mono, each tag after a small blue dot
    r = f_mono.size * 0.22
    cy = y + (mb[3] - mb[1]) / 2
    x = left
    dots = Image.new("L", (W * SS, H * SS), 0)
    dd = ImageDraw.Draw(dots)
    for tag in TAGS:
        dd.ellipse((x * SS, (cy - r) * SS, (x + 2 * r) * SS, (cy + r) * SS), fill=255)
        x += 2 * r + f_mono.size * 0.5
        d.text((x - mb[0], y - mb[1]), tag, font=f_mono, fill=MUTED)
        x += d.textlength(tag, font=f_mono) + f_mono.size * 1.3
    canvas.paste(Image.new("RGB", (W, H), ACCENT), (0, 0), dots.resize((W, H), Image.LANCZOS))

    if out.suffix == ".jpg":
        canvas.save(out, quality=90, optimize=True, progressive=True)
    else:
        canvas.save(out, optimize=True)
    print(out.relative_to(ROOT), canvas.size)


def favicon(icon, out, ico, px=128):
    """Square crop around the lamp and its dimension line, with a small margin; also the .ico."""
    x0, y0, x1, y1 = bright_bbox(icon, 120)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    half = max(x1 - x0, y1 - y0) / 2 * 1.08
    box = tuple(round(v) for v in (cx - half, cy - half, cx + half, cy + half))
    tight = icon.crop(box)
    tight.resize((px, px), Image.LANCZOS).save(out, optimize=True)
    print(out.relative_to(ROOT), (px, px))
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    tight.resize((256, 256), Image.LANCZOS).save(ico, sizes=sizes)
    print(ico.relative_to(ROOT), "16-256")


def main():
    hero = Image.open(HERE / "hero-draft.jpg").convert("RGB")
    compose(
        hero,
        (1600, round(1600 / 2.8)),
        BRANDING / "light-cad-hero.jpg",
        margin_r=40,
        left=100,
        name_px=120,
    )
    compose(hero, (1280, 640), BRANDING / "light-cad-social.png", margin_r=48, left=72, name_px=112)
    icon = Image.open(HERE / "icon-draft.jpg").convert("RGB")
    icon.resize((1024, 1024), Image.LANCZOS).save(BRANDING / "light-cad-icon.png", optimize=True)
    favicon(icon, ROOT / "web/favicon.png", BRANDING / "light-cad.ico")


if __name__ == "__main__":
    main()
