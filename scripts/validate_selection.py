
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "source"
CONFIG = ROOT / "config"

with open(SOURCE / "languages.json", encoding="utf-8") as f:
    phrases = json.load(f)

with open(CONFIG / "language-selection.json", encoding="utf-8") as f:
    selection = json.load(f)

phrase_by_id = {item["id"]: item for item in phrases}

with open(SOURCE / "languages.geojson", encoding="utf-8") as f:
    geojson = json.load(f)

geo_codes = {
    feature.get("properties", {}).get("cldf:languageReference")
    for feature in geojson["features"]
}

errors = []

for language in selection["languages"]:
    language_id = language["id"]
    code = language["glottocode"]

    phrase = phrase_by_id.get(language_id)

    if phrase is None:
        errors.append(f"Missing phrase ID: {language_id}")
        continue

    if phrase["lang"] != language["name"]:
        errors.append(f"Name mismatch: {language['name']}")

    if code not in geo_codes:
        errors.append(f"Missing geographic feature: {code}")

print("Selected languages:", len(selection["languages"]))
print("Unique language IDs:", len({
    item["id"] for item in selection["languages"]
}))
print("Unique Glottocodes:", len({
    item["glottocode"] for item in selection["languages"]
}))

if errors:
    print("\nVALIDATION FAILED")
    for error in errors:
        print("-", error)
else:
    print("\nVALIDATION PASSED")
