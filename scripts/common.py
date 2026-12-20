"""Shared paths and helpers for the typographic globe data pipeline."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "source"
CONFIG = ROOT / "config"
OUTPUT = ROOT / "output"

# Label map resolution (equirectangular). 0 = ocean, 1..249 = language id.
DEFAULT_WIDTH = 8192


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path, data, **kw):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, **kw)


def load_phrases():
    """The 249 phrases: {id: {'id', 'lang', 'text'}}."""
    return {p["id"]: p for p in load_json(SOURCE / "languages.json")}


def polygons_of(geometry):
    """Yield (exterior_ring, [hole_rings]) for Polygon / MultiPolygon."""
    if geometry["type"] == "Polygon":
        parts = [geometry["coordinates"]]
    elif geometry["type"] == "MultiPolygon":
        parts = geometry["coordinates"]
    else:
        return
    for rings in parts:
        yield rings[0], rings[1:]


def ring_area_deg2(ring):
    """Shoelace area in square degrees, weighted by cos(mean latitude)."""
    import math
    s = 0.0
    n = len(ring)
    for i in range(n - 1):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[i + 1][0], ring[i + 1][1]
        s += x1 * y2 - x2 * y1
    mean_lat = sum(p[1] for p in ring) / max(n, 1)
    return abs(s) / 2.0 * math.cos(math.radians(mean_lat))


def draw_parts(img_draw, parts, width, height):
    """Draw [(value, exterior, holes)] in order: exterior filled with value, holes cleared to 0."""
    def px(ring):
        return [((x + 180.0) / 360.0 * width, (90.0 - y) / 180.0 * height) for x, y, *_ in ring]
    for value, ext, holes in parts:
        img_draw.polygon(px(ext), fill=value, outline=value)
        for h in holes:
            img_draw.polygon(px(h), fill=0, outline=0)