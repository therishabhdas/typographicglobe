"""Step 6a: per-row language runs for the web globe.

The globe page draws its text texture in the browser. Instead of shipping and decoding the 8192x4096
label PNG there, this script cuts the label map into rows (same logic as preview_text_map.py) and
stores, for each row, the horizontal runs of same-language land:  [x0, x1, languageId, x0, x1, ...]

Output: output/globe/runs.json   {"w": 8192, "rows": 341, "runs": [[...], ...]}
x values are in label-map pixels (0..w), row k covers latitude band k of `rows` equal bands.
"""
import argparse
import numpy as np
from PIL import Image
from common import OUTPUT, save_json
from preview_text_map import row_labels

Image.MAX_IMAGE_PIXELS = None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--row-px", type=int, default=12, help="row height in label-map pixels (matches the preview)")
    ap.add_argument("--min-width", type=int, default=3)
    a = ap.parse_args()

    labels = np.array(Image.open(OUTPUT / "land-labels.png"))
    H, W = labels.shape
    rows = H // a.row_px
    out, n = [], 0
    for k in range(rows):
        lab = row_labels(labels, k * a.row_px, (k + 1) * a.row_px)
        cuts = np.flatnonzero(np.diff(lab)) + 1
        starts, ends = np.r_[0, cuts], np.r_[cuts, W]
        flat = []
        for x0, x1 in zip(starts, ends):
            lid = int(lab[x0])
            if lid and x1 - x0 >= a.min_width:
                flat += [int(x0), int(x1), lid]
        out.append(flat)
        n += len(flat) // 3
    (OUTPUT / "globe").mkdir(parents=True, exist_ok=True)
    save_json(OUTPUT / "globe" / "runs.json", {"w": W, "rows": rows, "runs": out}, separators=(",", ":"))
    size = (OUTPUT / "globe" / "runs.json").stat().st_size
    print(f"{rows} rows, {n} runs, {size / 1024:.0f} KB")


if __name__ == "__main__":
    main()