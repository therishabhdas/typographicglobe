
import json
import re
import unicodedata
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "source"
OUTPUT = ROOT / "output"

LANGUAGES_JSON = SOURCE / "languages.json"
LANGUAGES_CSV = SOURCE / "languages.csv"
LANGUAGES_GEOJSON = SOURCE / "languages.geojson"

OUTPUT.mkdir(exist_ok=True)


def normalize(value):
    value = unicodedata.normalize("NFKC", str(value))
    value = value.casefold()
    return re.sub(r"\s+", " ", value).strip()


# Load the user's language phrases.
with LANGUAGES_JSON.open("r", encoding="utf-8") as f:
    phrases = json.load(f)

# Load Glottography metadata.
languages = pd.read_csv(LANGUAGES_CSV).fillna("")
geojson = json.loads(LANGUAGES_GEOJSON.read_text(encoding="utf-8"))

# Index language metadata by normalized name.
name_index = {}

for _, row in languages.iterrows():
    name = normalize(row["Name"])
    name_index.setdefault(name, []).append(row)

# Count geographic features per Glottocode.
feature_counts = {}

for feature in geojson["features"]:
    props = feature.get("properties", {})
    code = props.get("cldf:languageReference")

    if code:
        feature_counts[code] = feature_counts.get(code, 0) + 1

results = []

for phrase in phrases:
    phrase_name = phrase["lang"]
    matches = name_index.get(normalize(phrase_name), [])

    # Prefer language-level records, then dialect records.
    matches.sort(
        key=lambda row: (
            0 if normalize(row["Glottolog_Languoid_Level"]) == "language"
            else 1
        )
    )

    match = matches[0] if matches else None

    if match is None:
        status = "NO_EXACT_MATCH"
        glottocode = ""
        matched_name = ""
        family = ""
        feature_count = 0
    else:
        glottocode = match["Glottocode"]
        matched_name = match["Name"]
        family = match["Family"]
        feature_count = feature_counts.get(glottocode, 0)

        status = (
            "MATCH_WITH_GEOGRAPHY"
            if feature_count > 0
            else "MATCH_WITHOUT_GEOGRAPHY"
        )

    results.append({
        "id": phrase["id"],
        "phrase_language": phrase_name,
        "matched_name": matched_name,
        "glottocode": glottocode,
        "family": family,
        "feature_count": feature_count,
        "status": status,
    })

audit = pd.DataFrame(results)
audit.to_csv(OUTPUT / "language-audit.csv", index=False, encoding="utf-8-sig")

print("\n========== LANGUAGE AUDIT ==========")
print(audit["status"].value_counts().to_string())
print("\nTotal phrases:", len(audit))
print("Languages with geography:", (audit["status"] == "MATCH_WITH_GEOGRAPHY").sum())
print("Audit saved to:", OUTPUT / "language-audit.csv")
