"""Step 1: merge the patch for unassigned features into one country -> language table
and verify that only the 249 phrase languages are used.

Writes output/country-language-resolved.json  {ADM0_A3: languageId}
"""
from collections import Counter
from common import SOURCE, CONFIG, OUTPUT, load_json, save_json, load_phrases


def main():
    phrases = load_phrases()
    mapping = load_json(SOURCE / "country-language.json")["features"]
    patch = load_json(CONFIG / "country-language-patch.json")["features"]
    countries = load_json(SOURCE / "countries.geojson")["features"]
    geo_ids = [f["properties"]["ADM0_A3"] for f in countries]

    resolved, errors = {}, []
    for gid in geo_ids:
        entry = mapping.get(gid)
        if entry is None:
            errors.append(f"{gid}: not in country-language.json")
            continue
        lid = entry.get("languageId")
        if lid is None:
            p = patch.get(gid)
            if p is None:
                errors.append(f"{gid} ({entry['name']}): unassigned and not in patch")
                continue
            lid = p["languageId"]
        if lid not in phrases:
            errors.append(f"{gid}: languageId {lid} is not one of the 249")
            continue
        name_in_map = entry.get("language") or patch.get(gid, {}).get("language")
        if name_in_map and name_in_map != phrases[lid]["lang"]:
            errors.append(f"{gid}: name mismatch '{name_in_map}' vs '{phrases[lid]['lang']}'")
        resolved[gid] = lid

    save_json(OUTPUT / "country-language-resolved.json", resolved, indent=0, sort_keys=True)
    used = Counter(resolved.values())
    print(f"features: {len(geo_ids)}  resolved: {len(resolved)}  distinct languages used: {len(used)}")
    print("most common:", [(phrases[i]['lang'], n) for i, n in used.most_common(6)])
    if errors:
        print("\nERRORS:")
        for e in errors:
            print(" -", e)
        raise SystemExit(1)
    print("OK: every feature has a language from the 249.")


if __name__ == "__main__":
    main()