# Typographic Globe

A 3D Earth whose land is made **only of tiny text**: the phrase "I love you" in 249 languages, repeated in each
language's own script, in the places where it is spoken. Oceans are completely empty. There are no outlines;
the coastlines and borders appear only through where text starts and stops, and where the script changes.

The whole globe is plain WebGL2 with no libraries. The data it needs is roughly 250 KB.

## Run it

From the repo root:

    python -m http.server 8000

Then open <http://localhost:8000/globe/>. It must be served over http; opening `index.html` directly
shows an on-screen message explaining that.

Controls: drag to rotate, scroll or pinch to zoom, `+` / `-` keys also zoom, `H` hides the hint.

URL options:

| Option                     | Effect                                                       |
| -------------------------- | ------------------------------------------------------------ |
| `?res=4096` or `?res=8192` | text texture width (default 8192 on desktop, 4096 on phones) |
| `?gamma=0.65`              | brightness curve of the text, lower is brighter              |
| `?gain=1.3`                | overall text brightness                                      |
| `?spin=0`                  | turn off the slow auto-rotation                              |

## How it works

    countries + language areas ──> label map (which language owns each land pixel)
                                        │
            Noto fonts ─── subset ──────┤
                                        ▼
         per-row runs ──> text texture drawn with Canvas 2D ──> sphere shader

1. **Label map.** `output/land-labels.png` is an 8192×4096 equirectangular image where each pixel holds a
   language id (0 is ocean, 1 to 249 is a language from `source/languages.json`).
   It is built in layers:
   1. each country's default language (`source/country-language.json`, plus `config/country-language-patch.json`
      for the few features it leaves unassigned);
   2. regional overrides from the language-area polygons, only for languages that match one of the 249
      (smaller areas on top, clipped to land, very small countries protected);
   3. explicit regions from `config/language-regions.json` for languages with no usable polygon
      (glottocode aliases, hand-placed circles, a minimum footprint so tiny languages still show a text cell);
   4. retags, such as French becoming French (Canada) inside Canada.
2. **Fonts.** Each phrase maps to one Noto family by script (30 families in total). Each family is subset to only
   the characters the phrases use, with all shaping features kept, and shipped as woff2 (about 114 KB in total).
3. **Rows.** The label map is cut into 341 rows of equal angular height and stored as per-row runs of
   same-language land (`output/globe/runs.json`, 83 KB), so the browser never has to decode the big PNG.
4. **Texture.** The browser draws each run with its phrase repeated, in the right font and writing direction, clipped
   at the run edge. A row at latitude L is stretched by 1/cos(L), so glyphs are the same size everywhere on the sphere.
   The browser's own text engine does the shaping (Arabic joins, Indic conjuncts, Thai, and so on).
5. **Sphere.** A fragment shader ray-casts the sphere and reads the mipmapped texture by longitude and latitude,
   with seam-safe texture derivatives, limb darkening and a faint glow.

## Rebuild the data

Install once:

    pip install numpy pillow scipy fonttools brotli

Run from `scripts/`, in this order:

    python fetch_land_mask.py      # Natural Earth 10m land (about 10 MB, gitignored), used to fill gaps and check coverage
    python resolve_languages.py    # country -> language table; verifies only the 249 are used
    python build_labels.py         # output/land-labels.png, land-labels.meta.json, preview/labels-preview.png
    python check_coverage.py       # output/coverage-report.json (exit code 1 if land is left unlabelled)
    python build_fonts.py          # downloads Noto fonts (about 27 MB, gitignored), writes output/fonts/
    python build_runs.py           # output/globe/runs.json

Optional 2D preview of the exact text layout (needs a Pillow build with Raqm text shaping; the Linux and macOS
wheels have it, on Windows use WSL):

    python preview_text_map.py                       # output/preview/text-map.png (gitignored) and text-map-small.png
    python preview_text_map.py --crop 60 5 100 35    # 1:1 crop of a region: W S E N in degrees
    python preview_text_map.py --row-px 8 --gamma 0.55   # denser or brighter

Useful knobs for `build_labels.py`: `--width` (default 8192), `--min-region-area` (default 0.1 deg², about one text
cell), `--protect-area` (default 1.5 deg²; countries smaller than this keep their own language), `--max-fill`.

## Repository layout

    source/      input data: countries, language areas, phrases, country -> language table
    config/      hand-edited decisions: patch for unassigned features, regions for unplaced languages
    scripts/     the pipeline (see above) plus the original audit scripts
    output/      generated data the globe uses, and reports (committed so the page works without rebuilding)
    globe/       the web page: index.html, globe.js (WebGL2), textgen.js (texture drawing)

Files the globe loads at runtime: `output/fonts/*.woff2`, `output/fonts/manifest.json`, `output/globe/runs.json`
and `source/languages.json`. Nothing else is needed.

## Configuration you may want to edit

- `config/country-language-patch.json`: languages for the 9 features that have none in the source (Antarctica,
  Bir Tawil, the Spratly Islands and similar). These are rendering placeholders, not statements about territory or
  population.
- `config/language-regions.json`: where the languages without usable polygons go.
  - `aliases`: use another glottocode's polygon for a language (name mismatches in the audit)
  - `circles`: `[longitude, latitude, radius_km]`, clipped to land; all values are rough hand placements
  - `retag`: inside a country, turn one language into another
  - `unplaced`: languages deliberately left off the globe
  - `min_footprint_km`: minimum disc for any placed language

After editing either file, rerun `build_labels.py`, `check_coverage.py` and `build_runs.py`.

## Current numbers

From `output/coverage-report.json`:

- 244 of the 249 languages appear on the globe. The other 5 are absent on purpose because they have no homeland:
  Esperanto, Latin, Sanskrit, Romani and Yiddish.
- 463 of about 11.2 million land pixels are unlabelled, and oceans are empty.
- 3 languages are smaller than one text cell (Chuukese, Maltese, Papiamento): tiny islands.
- Regional overrides change about 8.6% of land relative to plain country defaults.

## Known limits

- **Zoom.** The texture is 8192 px wide, so text is crisp up to roughly 2.5 to 3× zoom and softens beyond that
  (zoom is capped at 3.5×). Sharper close-ups would need tiled detail.
- **Hand-placed circles are round.** They can spill across borders (for example Uyghur into Kyrgyzstan). Fine for a
  typographic map, not a linguistic atlas.
- **One language per area.** Multilingual places show a single language, chosen by the layers above.
- **Mobile.** Phones get a 4096-wide texture to stay inside canvas and memory limits.
- **Browsers.** WebGL2 is required.

## Data and licences

- Country boundaries and land: Natural Earth (public domain).
- Language-area polygons and `contributions.csv`: from the atlas data referenced in `contributions.csv`
  (Asher and Moseley, _Atlas of the World's Languages_, 2007). Check the upstream licence before redistributing.
- Fonts: Noto, from the Noto Fonts project, SIL Open Font License 1.1. The shipped woff2 files are subsets.
- Glottocodes: Glottolog.

## Earlier exploration scripts

`audit_languages.py`, `inspect_sources.py` and `validate_selection.py` (these need `pandas`) were used to audit
which phrase languages have geography. The original 44-language selection in `config/language-selection.json` is
superseded: the globe uses all 249.

## Roadmap

- Tiled high-resolution detail for close zoom
- Optional per-circle country clipping to stop borders being crossed
- Host it as a static page (the page uses relative paths, so serving the repo root works as is)
