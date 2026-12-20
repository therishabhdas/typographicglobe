"""Step 3: coverage report for output/land-labels.png.

Checks
  - land (Natural Earth 10m) pixels with no language, and labelled pixels outside land
  - which of the 249 languages appear on the globe, which are absent by design, and which
    are present but smaller than one text cell
  - how much the regional overrides changed the country defaults

Writes output/coverage-report.json and prints a summary. Exit code 1 if land is left unlabelled
beyond --tolerance pixels.
"""
import argparse
import numpy as np
from PIL import Image
from collections import Counter
from common import OUTPUT, load_json, save_json, load_phrases
from build_labels import land_layer, country_layer, load_region_spec

Image.MAX_IMAGE_PIXELS = None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tolerance", type=int, default=500, help="allowed unlabelled land pixels")
    a = ap.parse_args()

    meta = load_json(OUTPUT / "land-labels.meta.json")
    W, H = meta["width"], meta["height"]
    labels = np.array(Image.open(OUTPUT / "land-labels.png"))
    assert labels.shape == (H, W)
    phrases = load_phrases()
    resolved = load_json(OUTPUT / "country-language-resolved.json")

    land = land_layer(W, H)
    lab = labels > 0
    unlabelled = int((land & ~lab).sum())
    outside = int((lab & ~land).sum())

    counts = Counter(labels[lab].tolist())
    present = sorted(counts)
    absent = [i for i in phrases if i not in counts]
    unplaced = load_region_spec(phrases)["unplaced"]
    absent_unexpected = [i for i in absent if i not in unplaced]
    deg2_per_px = (360.0 / W) * (180.0 / H)
    # a text cell is about 0.35 deg, so under ~0.1 deg2 may not catch a glyph
    tiny_px = int(0.1 / deg2_per_px)
    tiny = [i for i in present if counts[i] < tiny_px]

    country_langs = set(resolved.values())
    default_missing = sorted(phrases[i]["lang"] for i in country_langs if i not in counts)

    base = country_layer(resolved, W, H)
    changed = int(((base > 0) & (labels > 0) & (labels != base)).sum())
    base_px = int((base > 0).sum())

    smallest = sorted(((counts[i], phrases[i]["lang"], i) for i in present))[:12]
    biggest = sorted(((counts[i], phrases[i]["lang"], i) for i in present), reverse=True)[:8]

    rep = {
        "size": [W, H],
        "land_pixels": int(land.sum()),
        "land_unlabelled_pixels": unlabelled,
        "labelled_outside_land_pixels": outside,
        "languages_present": len(present),
        "languages_absent_from_globe": len(absent),
        "absent_by_design": sorted(phrases[i]["lang"] for i in absent if i in unplaced),
        "absent_unexpectedly": sorted(phrases[i]["lang"] for i in absent_unexpected),
        "present_but_under_one_text_cell": sorted(phrases[i]["lang"] for i in tiny),
        "country_default_languages_missing": default_missing,
        "pixels_changed_by_regions": changed,
        "pct_land_changed_by_regions": round(100 * changed / max(base_px, 1), 2),
        "smallest_present": [{"lang": n, "id": i, "pixels": c, "approx_deg2": round(c * deg2_per_px, 3)} for c, n, i in smallest],
        "biggest": [{"lang": n, "id": i, "pixels": c} for c, n, i in biggest],
        "pixel_counts": {str(i): counts[i] for i in present},
    }
    save_json(OUTPUT / "coverage-report.json", rep, indent=1)

    print(f"resolution {W}x{H}  ({360/W:.3f} deg/px)")
    print(f"land px {rep['land_pixels']:,}   unlabelled land {unlabelled:,}   labelled outside land {outside:,}")
    print(f"languages on globe: {len(present)} of {len(phrases)}   absent: {len(absent)} "
          f"({len(absent) - len(absent_unexpected)} by design, {len(absent_unexpected)} unexpected)")
    if absent_unexpected:
        print("  unexpectedly absent:", sorted(phrases[i]["lang"] for i in absent_unexpected))
    print(f"  under one text cell (~{tiny_px} px): {len(tiny)} ->", sorted(phrases[i]["lang"] for i in tiny))
    print(f"regional overrides changed {changed:,} px = {rep['pct_land_changed_by_regions']}% of land")
    print("smallest present:", [(n, c) for c, n, _ in smallest[:8]])
    if default_missing:
        print("WARNING country defaults with 0 px:", default_missing)
    raise SystemExit(1 if unlabelled > a.tolerance else 0)


if __name__ == "__main__":
    main()