# Typographic Globe

A 3D Earth whose land is made only of tiny repeated text ("I love you" in 249 languages); oceans stay empty.

## Phase 1: data pipeline (run from `scripts/`)

    pip install shapely numpy pillow scipy
    python fetch_land_mask.py        # Natural Earth 10m land, used for gap filling + checks
    python resolve_languages.py      # country -> language table, only the 249 phrase languages
    python build_labels.py           # output/land-labels.png (uint8, 0 = ocean, 1..249 = language id)
    python check_coverage.py         # output/coverage-report.json

Layers: country default language (`source/country-language.json` + `config/country-language-patch.json`),
then regional overrides from `source/languages.geojson` for languages that match one of the 249
(smaller areas on top, clipped to land, countries under 1.5 deg2 protected). Languages outside the 249 are
never drawn; their area keeps the country language.

`output/land-labels.png` is the only geographic file the globe needs at runtime (about 300 KB).
