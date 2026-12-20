"""Step 3: coverage report for output/land-labels.png.

Checks
  - land (Natural Earth 10m) pixels with no language, and labelled pixels outside land
  - which of the 249 languages appear on the globe and how big they are
  - how much the regional overrides changed the country defaults

Writes output/coverage-report.json and prints a summary. Exit code 1 if land is left unlabelled
beyond --tolerance pixels.
"""
import argparse
import numpy as np
from PIL import Image
from collections import Counter
from common import OUTPUT, load_json, save_json, load_phrases
from build_labels import land_layer, country_layer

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
    deg2_per_px = (360.0 / W) * (180.0 / H)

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
        "country_default_languages_missing": default_missing,
        "pixels_changed_by_regions": changed,
        "pct_land_changed_by_regions": round(100 * changed / max(base_px, 1), 2),
        "smallest_present": [{"lang": n, "id": i, "pixels": c, "approx_deg2": round(c * deg2_per_px, 3)} for c, n, i in smallest],
        "biggest": [{"lang": n, "id": i, "pixels": c} for c, n, i in biggest],
        "absent_languages": sorted(phrases[i]["lang"] for i in absent),
        "pixel_counts": {str(i): counts[i] for i in present},
    }
    save_json(OUTPUT / "coverage-report.json", rep, indent=1)

    print(f"resolution {W}x{H}  ({360/W:.3f} deg/px)")
    print(f"land px {rep['land_pixels']:,}   unlabelled land {unlabelled:,}   labelled outside land {outside:,}")
    print(f"languages on globe: {len(present)} of {len(phrases)}   absent: {len(absent)}")
    print(f"regional overrides changed {changed:,} px = {rep['pct_land_changed_by_regions']}% of land")
    print("smallest present:", [(n, c) for c, n, _ in smallest[:8]])
    if default_missing:
        print("WARNING country defaults with 0 px:", default_missing)
    raise SystemExit(1 if unlabelled > a.tolerance else 0)


if __name__ == "__main__":
    main()