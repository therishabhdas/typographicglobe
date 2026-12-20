"""Step 2: build the language label map.

Layers, bottom to top:
  1. country default language (output/country-language-resolved.json)
  2. regional overrides from source/languages.geojson, only for the languages that
     have a glottocode match in output/language-audit.csv (i.e. one of the 249),
     smaller areas drawn on top of bigger ones, clipped to land
Small gaps between countries are filled from the nearest country, but only on land
(source/ne_10m_land.geojson) and only within --max-fill pixels.

Outputs
  output/land-labels.png          uint8 equirectangular, 0 = ocean, 1..249 = language id
  output/land-labels.meta.json    size, id range, parameters
  output/preview/labels-preview.png   coloured preview
"""
import argparse, csv, colorsys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from common import (SOURCE, OUTPUT, DEFAULT_WIDTH, load_json, save_json, load_phrases,
                    polygons_of, ring_area_deg2, draw_parts)

Image.MAX_IMAGE_PIXELS = None


def rasterize(parts, width, height):
    img = Image.new("L", (width, height), 0)
    draw_parts(ImageDraw.Draw(img), parts, width, height)
    return np.array(img, dtype=np.uint8)


def country_layer(resolved, width, height):
    feats = load_json(SOURCE / "countries.geojson")["features"]
    parts = []
    for f in feats:
        lid = resolved[f["properties"]["ADM0_A3"]]
        for ext, holes in polygons_of(f["geometry"]):
            parts.append((ring_area_deg2(ext), lid, ext, holes))
    parts.sort(key=lambda p: -p[0])  # big first, enclaves drawn later stay visible
    return rasterize([(v, e, h) for _, v, e, h in parts], width, height)


def protect_layer(width, height, max_area):
    """Mask of small countries/territories whose own language must not be overridden."""
    feats = load_json(SOURCE / "countries.geojson")["features"]
    parts = []
    for f in feats:
        polys = list(polygons_of(f["geometry"]))
        total = sum(ring_area_deg2(e) for e, _ in polys)
        if total < max_area:
            parts += [(1, e, h) for e, h in polys]
    return rasterize(parts, width, height) > 0


def land_layer(width, height):
    feats = load_json(SOURCE / "ne_10m_land.geojson")["features"]
    parts = []
    for f in feats:
        for ext, holes in polygons_of(f["geometry"]):
            parts.append((ring_area_deg2(ext), 1, ext, holes))
    parts.sort(key=lambda p: -p[0])
    return rasterize([(v, e, h) for _, v, e, h in parts], width, height) > 0


def region_layer(width, height, min_area):
    with open(OUTPUT / "language-audit.csv", encoding="utf-8-sig") as f:
        match = {r["glottocode"]: int(r["id"]) for r in csv.DictReader(f)
                 if r["status"] == "MATCH_WITH_GEOGRAPHY"}
    feats = load_json(SOURCE / "languages.geojson")["features"]
    parts, dropped = [], {}
    for f in feats:
        lid = match.get(f["properties"].get("cldf:languageReference"))
        if lid is None:
            continue  # not one of the 249 -> falls back to the country language
        for ext, holes in polygons_of(f["geometry"]):
            a = ring_area_deg2(ext)
            if a < min_area:
                dropped[lid] = dropped.get(lid, 0) + 1
                continue
            parts.append((a, lid, ext, holes))
    parts.sort(key=lambda p: -p[0])  # smaller areas end up on top
    return rasterize([(v, e, h) for _, v, e, h in parts], width, height), len(parts), dropped


def preview(labels, path, scale=2):
    rng = np.random.RandomState(7)
    palette = np.zeros((256, 3), dtype=np.uint8)
    for i in range(1, 256):
        r, g, b = colorsys.hsv_to_rgb(rng.rand(), 0.55 + 0.4 * rng.rand(), 0.55 + 0.4 * rng.rand())
        palette[i] = (int(r * 255), int(g * 255), int(b * 255))
    small = labels[::scale, ::scale]
    Image.fromarray(palette[small]).save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--width", type=int, default=DEFAULT_WIDTH)
    ap.add_argument("--min-region-area", type=float, default=0.1,
                    help="drop regional polygons smaller than this (deg2); about one text cell")
    ap.add_argument("--max-fill", type=int, default=8, help="max px distance for gap filling")
    ap.add_argument("--protect-area", type=float, default=1.5,
                    help="countries smaller than this (deg2) keep their own language")
    ap.add_argument("--no-regions", action="store_true")
    a = ap.parse_args()
    W, H = a.width, a.width // 2

    phrases = load_phrases()
    assert max(phrases) <= 255, "ids must fit in uint8"
    resolved = load_json(OUTPUT / "country-language-resolved.json")

    print("countries...")
    base = country_layer(resolved, W, H)
    print("land mask...")
    land = land_layer(W, H)

    # fill gaps: land pixels with no country, near a labelled pixel
    missing = land & (base == 0)
    dist, (iy, ix) = ndimage.distance_transform_edt(base == 0, return_indices=True)
    fill = missing & (dist <= a.max_fill)
    base_filled = base.copy()
    base_filled[fill] = base[iy[fill], ix[fill]]
    del dist, iy, ix
    print(f"gap pixels filled: {int(fill.sum())}   land left unlabelled: {int((missing & ~fill).sum())}")

    final = base_filled
    n_regions = 0
    dropped = {}
    if not a.no_regions:
        print("regions...")
        reg, n_regions, dropped = region_layer(W, H, a.min_region_area)
        m = (reg > 0) & (base_filled > 0) & ~protect_layer(W, H, a.protect_area)
        changed = m & (reg != base_filled)
        print(f"region parts drawn: {n_regions}   pixels changed by regions: {int(changed.sum())}")
        final = np.where(m, reg, base_filled).astype(np.uint8)

    (OUTPUT / "preview").mkdir(parents=True, exist_ok=True)
    Image.fromarray(final, mode="L").save(OUTPUT / "land-labels.png", optimize=True)
    preview(final, OUTPUT / "preview" / "labels-preview.png", scale=max(1, W // 2048))
    save_json(OUTPUT / "land-labels.meta.json", {
        "width": W, "height": H, "projection": "equirectangular, lon -180..180 left to right, lat 90..-90 top to bottom",
        "values": "0 = ocean; 1..249 = id from source/languages.json",
        "min_region_area_deg2": a.min_region_area, "protect_area_deg2": a.protect_area, "max_fill_px": a.max_fill,
        "region_parts": n_regions, "regions_dropped_small": {str(k): v for k, v in dropped.items()},
    }, indent=2)
    print("wrote output/land-labels.png", (OUTPUT / "land-labels.png").stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()