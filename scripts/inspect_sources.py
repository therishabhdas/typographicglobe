
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "source"

def load_json(filename):
    with open(SOURCE / filename, encoding="utf-8") as f:
        return json.load(f)

mapping = load_json("country-language.json")
countries = load_json("countries.geojson")
languages = load_json("languages.geojson")

print("\n========== COUNTRY-LANGUAGE MAPPING ==========")
print("Top-level type:", type(mapping).__name__)

if isinstance(mapping, dict):
    print("Number of entries:", len(mapping))
    print("First 5 entries:")
    for key, value in list(mapping.items())[:5]:
        print(repr(key), ":", repr(value))

elif isinstance(mapping, list):
    print("Number of entries:", len(mapping))
    for item in mapping[:5]:
        print(item)

print("\n========== COUNTRY GEOJSON ==========")
print("Feature count:", len(countries["features"]))

for feature in countries["features"][:3]:
    print(feature.get("properties", {}))

print("\n========== LANGUAGE GEOJSON ==========")
print("Feature count:", len(languages["features"]))

for feature in languages["features"][:2]:
    print("Geometry:", feature.get("geometry", {}).get("type"))
    print("Properties:", feature.get("properties", {}))
