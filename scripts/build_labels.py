"""Step 2: build the language label map.

Layers, bottom to top:
  1. country default language (output/country-language-resolved.json)
  2. regional overrides from source/languages.geojson, only for the languages that
     have a glottocode match in output/language-audit.csv (i.e. one of the 249),
     smaller areas drawn on top of bigger ones, clipped to land
  3. explicit regions from config/language-regions.json (glottocode aliases, hand-placed
     circles, minimum footprint for tiny languages); these ignore the small-country
     protection and are drawn on top of layer 2
  4. retags (e.g. French -> French (Canada) inside Canada)
Small gaps between countries are filled from the nearest country, but only on land
(source/ne_10m_land.geojson) and only within --max-fill pixels.

Outputs
  output/land-labels.png          uint8 equirectangular, 0 = ocean, 1..249 = language id
  output/land-labels.meta.json    size, id range, parameters
  output/preview/labels-preview.png   coloured preview
"""
import argparse, csv, colorsys, math
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from common import (SOURCE, CONFIG, OUTPUT, DEFAULT_WIDTH, load_json, save_json, load_phrases,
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


def load_region_spec(phrases):
    """Read config/language-regions.json; names are resolved to ids and validated."""
    spec = load_json(CONFIG / "language-regions.json")
    n2i = {p["lang"]: i for i, p in phrases.items()}

    def lid(name):
        if name not in n2i:
            raise SystemExit(f"language-regions.json: '{name}' is not one of the 249 languages")
        return n2i[name]

    return {
        "min_footprint_km": spec.get("min_footprint_km", 35),
        "aliases": {code: lid(n) for n, codes in spec["aliases"].items() for code in codes},
        "circles": [(lid(n), c[0], c[1], c[2]) for n, cs in spec["circles"].items() for c in cs],
        "retag": [(r["country"], lid(r["from"]), lid(r["to"])) for r in spec.get("retag", [])],
        "unplaced": {lid(n) for n in spec.get("unplaced", [])},
    }


def circle_ring(lon, lat, r_km, n=72):
    """Closed ring approximating a circle of r_km, in lon/lat degrees."""
    dlat = r_km / 111.2
    dlon = r_km / (111.2 * max(math.cos(math.radians(lat)), 0.05))
    return [[lon + dlon * math.cos(2 * math.pi * i / n),
             max(-90.0, min(90.0, lat + dlat * math.sin(2 * math.pi * i / n)))] for i in range(n + 1)]


def region_layer(feats, match, width, height, min_area):
    """Automatic regions. Returns (raster, n_parts, drawn_language_ids, small_parts)."""
    parts, small, drawn = [], [], set()
    for f in feats:
        lid = match.get(f["properties"].get("cldf:languageReference"))
        if lid is None:
            continue  # not one of the 249 -> falls back to the country language
        for ext, holes in polygons_of(f["geometry"]):
            a = ring_area_deg2(ext)
            if a < min_area:
                small.append((lid, ext))
                continue
            parts.append((a, lid, ext, holes))
            drawn.add(lid)
    parts.sort(key=lambda p: -p[0])  # smaller areas end up on top
    raster = rasterize([(v, e, h) for _, v, e, h in parts], width, height)
    return raster, len(parts), drawn, small


def explicit_layer(spec, feats, drawn_auto, small_parts, width, height):
    """Aliases + circles + minimum footprints. Returns (raster, n_parts)."""
    parts = []
    fp_km = spec["min_footprint_km"]
    fp_area = ring_area_deg2(circle_ring(0, 0, fp_km))

    def add_disc(lid, ext):
        lon = sum(p[0] for p in ext) / len(ext)
        lat = sum(p[1] for p in ext) / len(ext)
        ring = circle_ring(lon, lat, fp_km)
        parts.append((ring_area_deg2(ring), lid, ring, []))

    for f in feats:  # glottocode aliases (polygons from the geography file)
        lid = spec["aliases"].get(f["properties"].get("cldf:languageReference"))
        if lid is None:
            continue
        for ext, holes in polygons_of(f["geometry"]):
            a = ring_area_deg2(ext)
            parts.append((a, lid, ext, holes))
            if a < fp_area:
                add_disc(lid, ext)

    for lid, lon, lat, r in spec["circles"]:  # hand-placed circles
        ring = circle_ring(lon, lat, max(r, fp_km))
        parts.append((ring_area_deg2(ring), lid, ring, []))

    placed = {lid for _, lid, _, _ in parts} | drawn_auto
    for lid, ext in small_parts:  # matched languages whose polygons were too small to see
        if lid not in placed:
            add_disc(lid, ext)
            placed.add(lid)

    parts.sort(key=lambda p: -p[0])
    return rasterize([(v, e, h) for _, v, e, h in parts], width, height), len(parts)


def country_mask(adm0, width, height):
    feats = load_json(SOURCE / "countries.geojson")["features"]
    parts = []
    for f in feats:
        if f["properties"]["ADM0_A3"] == adm0:
            parts += [(1, e, h) for e, h in polygons_of(f["geometry"])]
    return rasterize(parts, width, height) > 0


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
    n_regions = n_explicit = 0
    if not a.no_regions:
        print("regions...")
        with open(OUTPUT / "language-audit.csv", encoding="utf-8-sig") as fh:
            match = {r["glottocode"]: int(r["id"]) for r in csv.DictReader(fh)
                     if r["status"] == "MATCH_WITH_GEOGRAPHY"}
        feats = load_json(SOURCE / "languages.geojson")["features"]
        spec = load_region_spec(phrases)
        reg, n_regions, drawn, small = region_layer(feats, match, W, H, a.min_region_area)
        m = (reg > 0) & (base_filled > 0) & ~protect_layer(W, H, a.protect_area)
        print(f"region parts drawn: {n_regions}   pixels changed by regions: {int((m & (reg != base_filled)).sum())}")
        final = np.where(m, reg, base_filled).astype(np.uint8)

        exp, n_explicit = explicit_layer(spec, feats, drawn, small, W, H)
        e = (exp > 0) & (final > 0)
        print(f"explicit parts drawn: {n_explicit}   pixels changed by explicit regions: {int((e & (exp != final)).sum())}")
        final = np.where(e, exp, final).astype(np.uint8)

        for adm0, src, dst in spec["retag"]:
            t = country_mask(adm0, W, H) & (final == src)
            final[t] = dst
            print(f"retag {adm0}: {int(t.sum())} px  {phrases[src]['lang']} -> {phrases[dst]['lang']}")

    (OUTPUT / "preview").mkdir(parents=True, exist_ok=True)
    Image.fromarray(final, mode="L").save(OUTPUT / "land-labels.png", optimize=True)
    preview(final, OUTPUT / "preview" / "labels-preview.png", scale=max(1, W // 2048))
    save_json(OUTPUT / "land-labels.meta.json", {
        "width": W, "height": H, "projection": "equirectangular, lon -180..180 left to right, lat 90..-90 top to bottom",
        "values": "0 = ocean; 1..249 = id from source/languages.json",
        "min_region_area_deg2": a.min_region_area, "protect_area_deg2": a.protect_area, "max_fill_px": a.max_fill,
        "region_parts": n_regions, "explicit_parts": n_explicit,
    }, indent=2)
    print("wrote output/land-labels.png", (OUTPUT / "land-labels.png").stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()