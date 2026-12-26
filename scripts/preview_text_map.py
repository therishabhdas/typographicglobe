"""Step 4: flat 2D preview of the text map (the ASCII-art look, before any 3D).

Reads output/land-labels.png and draws, for every row of the map, each run of same-language land
as that language's "I love you" phrase repeated, using the language's own font and writing direction.

Why it is built this way (the globe reuses the same logic):
  - rows have constant angular height, so text is the same size everywhere on the sphere
  - a row at latitude L is stretched horizontally by 1/cos(L), so after wrapping onto the sphere the
    glyphs are not squeezed towards the poles
  - text is laid out per run and clipped at the run edge, so shaping (Arabic joins, Indic clusters, Thai)
    is done by the font engine and the coastline appears only through where text starts and stops
  - oceans are never drawn

Outputs (output/preview/)
  text-map.png         full-resolution render, light text on dark
  text-map-small.png   downscaled overview
Optional: --crop W S E N (degrees) also writes text-crop.png at full resolution, for inspecting a region.
"""
import argparse, math, time
import numpy as np
from PIL import Image, ImageDraw, ImageFont, features
from common import OUTPUT, load_phrases
from fonts import choose_fonts, fonts_from_manifest, is_rtl

Image.MAX_IMAGE_PIXELS = None


def row_labels(labels, y0, y1):
    """One language id per column for the row band: land if at least half the band is land."""
    band = labels[y0:y1]
    mid = band[(y1 - y0) // 2]
    land = (band > 0).sum(0) >= max(1, (y1 - y0) // 2)
    return np.where(land, np.where(mid > 0, mid, band.max(0)), 0)


def render(labels, phrases, font_choice, row_px, glyph_ratio=0.9):
    H, W = labels.shape
    raqm = features.check("raqm")
    if not raqm:
        print("WARNING: Pillow has no Raqm text shaping here. Arabic, Hebrew, Indic and Thai text will be "
              "drawn unshaped (wrong). Use a Pillow build with libraqm (Linux/macOS wheels, or WSL on Windows).")
    engine = ImageFont.Layout.RAQM if raqm else ImageFont.Layout.BASIC
    fs = max(4, int(row_px * glyph_ratio))
    fonts, rtl, units = {}, {}, {}
    for lid, p in phrases.items():
        if lid not in font_choice:
            continue
        file, idx, _ = font_choice[lid]
        f = ImageFont.truetype(file, fs, index=idx, layout_engine=engine)
        fonts[lid] = f
        rtl[lid] = is_rtl(p["text"])
        units[lid] = p["text"] + "   "
    out = np.zeros((H, W), dtype=np.uint8)
    skipped = set()
    for k in range(H // row_px):
        y0, y1 = k * row_px, (k + 1) * row_px
        lat = 90.0 - (y0 + row_px / 2) / H * 180.0
        c = max(math.cos(math.radians(lat)), 0.08)
        lab = row_labels(labels, y0, y1)
        cuts = np.flatnonzero(np.diff(lab)) + 1
        starts, ends = np.r_[0, cuts], np.r_[cuts, W]
        for x0, x1 in zip(starts, ends):
            lid = int(lab[x0])
            if lid == 0 or x1 - x0 < 3:
                continue
            if lid not in fonts:
                skipped.add(lid)
                continue
            f, unit = fonts[lid], units[lid]
            strip_w = int(math.ceil((x1 - x0) * c)) + 1
            unit_w = max(1.0, f.getlength(unit, direction=("rtl" if rtl[lid] else "ltr")) if raqm else f.getlength(unit))
            text = unit * (int(strip_w / unit_w) + 3)
            phase = (k * 37 + int(x0) * 13) % int(unit_w)  # break up vertical alignment between rows
            img = Image.new("L", (strip_w, row_px), 0)
            d = ImageDraw.Draw(img)
            if rtl[lid]:
                d.text((strip_w + phase, row_px / 2), text, font=f, fill=255, anchor="rm",
                       **({"direction": "rtl"} if raqm else {}))
            else:
                d.text((-phase, row_px / 2), text, font=f, fill=255, anchor="lm")
            if strip_w != x1 - x0:
                img = img.resize((int(x1 - x0), row_px), Image.BILINEAR)
            out[y0:y1, x0:x1] = np.maximum(out[y0:y1, x0:x1], np.array(img))
    return out, skipped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--row-px", type=int, default=12, help="row height in texture pixels (text size)")
    ap.add_argument("--gamma", type=float, default=0.65,
                    help="below 1 brightens thin strokes (anti-aliased edges); 1 = unchanged")
    ap.add_argument("--fonts", choices=["auto", "noto", "system"], default="auto",
                    help="noto = subset Noto fonts from build_fonts.py; system = whatever is installed; "
                         "auto = noto if built, else system")
    ap.add_argument("--fonts-dir", default=None, help="folder of .ttf/.otf files for --fonts system")
    ap.add_argument("--crop", type=float, nargs=4, metavar=("W", "S", "E", "N"))
    a = ap.parse_args()

    labels = np.array(Image.open(OUTPUT / "land-labels.png"))
    H, W = labels.shape
    phrases = load_phrases()
    choice = fonts_from_manifest(phrases) if a.fonts in ("auto", "noto") else None
    if choice is None:
        if a.fonts == "noto":
            raise SystemExit("run build_fonts.py first")
        print("using system fonts")
        choice, missing = choose_fonts(phrases, a.fonts_dir)
    else:
        print("using subset Noto fonts")
        missing = [i for i in phrases if i not in choice]
    if missing:
        print("no font covers:", sorted(phrases[i]["lang"] for i in missing))

    t = time.time()
    alpha, skipped = render(labels, phrases, choice, a.row_px)
    print(f"rendered {W}x{H} in {time.time() - t:.0f}s, {len(skipped)} languages skipped (no font)")

    lut = (255.0 * (np.arange(256) / 255.0) ** a.gamma).astype(np.uint8)
    bg = Image.new("RGB", (W, H), (8, 10, 16))
    full = Image.composite(Image.new("RGB", (W, H), (255, 255, 255)), bg, Image.fromarray(lut[alpha]))
    (OUTPUT / "preview").mkdir(parents=True, exist_ok=True)
    full.save(OUTPUT / "preview" / "text-map.png")
    full.resize((2048, 1024), Image.LANCZOS).save(OUTPUT / "preview" / "text-map-small.png")
    if a.crop:
        w, s, e, n = a.crop
        box = (int((w + 180) / 360 * W), int((90 - n) / 180 * H), int((e + 180) / 360 * W), int((90 - s) / 180 * H))
        full.crop(box).save(OUTPUT / "preview" / "text-crop.png")
        print("crop", box)


if __name__ == "__main__":
    main()