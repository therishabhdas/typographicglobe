"""Step 5: Noto font manifest and subsetting.

For each of the 249 phrases:
  - find its main Unicode script
  - map the script to one Noto family (CJK: the right regional variant)
  - download that family once into source/fonts/ (cached, not committed)
  - check the font really covers every character of every phrase that uses it
  - subset each family to only the characters the phrases need, keeping all shaping features

Outputs
  output/fonts/<Family>.woff2          what the web page loads
  output/fonts/subset/<Family>.ttf|otf same subset, uncompressed, used by preview_text_map.py (not committed)
  output/fonts/manifest.json           language id -> family, direction, script; family -> file and size
"""
import argparse, collections, urllib.request, urllib.error
from fontTools import subset
from fontTools import unicodedata as fu
from fontTools.ttLib import TTFont
from common import ROOT, SOURCE, OUTPUT, load_phrases, save_json
from fonts import needed_codepoints, is_rtl

NOTO = "https://raw.githubusercontent.com/notofonts/notofonts.github.io/main/fonts/{f}/hinted/ttf/{f}-Regular.ttf"
CJK = "https://raw.githubusercontent.com/notofonts/noto-cjk/main/Sans/SubsetOTF/{r}/NotoSans{r}-Regular.otf"

SCRIPT_FAMILY = {
    "Latn": "NotoSans", "Cyrl": "NotoSans", "Grek": "NotoSans", "Arab": "NotoSansArabic",
    "Deva": "NotoSansDevanagari", "Beng": "NotoSansBengali", "Gujr": "NotoSansGujarati",
    "Guru": "NotoSansGurmukhi", "Knda": "NotoSansKannada", "Mlym": "NotoSansMalayalam",
    "Orya": "NotoSansOriya", "Sinh": "NotoSansSinhala", "Taml": "NotoSansTamil", "Telu": "NotoSansTelugu",
    "Thai": "NotoSansThai", "Laoo": "NotoSansLao", "Khmr": "NotoSansKhmer", "Mymr": "NotoSansMyanmar",
    "Tibt": "NotoSerifTibetan",  # Noto has no Sans Tibetan in the current repo
    "Ethi": "NotoSansEthiopic", "Geor": "NotoSansGeorgian", "Armn": "NotoSansArmenian",
    "Hebr": "NotoSansHebrew", "Thaa": "NotoSansThaana", "Nkoo": "NotoSansNKo", "Olck": "NotoSansOlChiki",
    "Cans": "NotoSansCanadianAboriginal", "Tfng": "NotoSansTifinagh",
}
CJK_SCRIPTS = {"Hani", "Hira", "Kana", "Hang"}
CJK_FAMILY = {"sc": "NotoSansSC", "tc": "NotoSansTC", "jp": "NotoSansJP", "kr": "NotoSansKR"}
CJK_REGION = {"NotoSansSC": "SC", "NotoSansTC": "TC", "NotoSansJP": "JP", "NotoSansKR": "KR"}


def main_script(text):
    c = collections.Counter(fu.script(ch) for ch in text if not ch.isspace())
    for k, _ in c.most_common():
        if k not in ("Zyyy", "Zinh"):
            return k
    return "Zyyy"


def cjk_family(lang):
    l = lang.lower()
    if "traditional" in l:
        return CJK_FAMILY["tc"]
    if "japan" in l:
        return CJK_FAMILY["jp"]
    if "korea" in l:
        return CJK_FAMILY["kr"]
    return CJK_FAMILY["sc"]


def family_url(fam):
    return CJK.format(r=CJK_REGION[fam]) if fam in CJK_REGION else NOTO.format(f=fam)


def download(fam, cache):
    ext = "otf" if fam in CJK_REGION else "ttf"
    path = cache / f"{fam}-Regular.{ext}"
    if path.exists() and path.stat().st_size > 1000:
        return path
    url = family_url(fam)
    print(f"  downloading {fam} ...")
    req = urllib.request.Request(url, headers={"User-Agent": "typographicglobe"})
    with urllib.request.urlopen(req, timeout=120) as r:
        path.write_bytes(r.read())
    return path


def make_subset(src, codepoints, out_raw, out_woff2):
    opts = subset.Options()
    opts.layout_features = ["*"]       # keep every shaping feature (Arabic joins, Indic conjuncts, ...)
    opts.notdef_outline = True
    opts.hinting = False
    opts.glyph_names = False
    opts.name_IDs = [1, 2]
    opts.drop_tables += ["DSIG"]
    for flavor, out in ((None, out_raw), ("woff2", out_woff2)):
        font = TTFont(src)
        sub = subset.Subsetter(opts)
        sub.populate(unicodes=sorted(codepoints))
        sub.subset(font)
        font.flavor = flavor
        font.save(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=str(SOURCE / "fonts"))
    a = ap.parse_args()
    from pathlib import Path
    cache = Path(a.cache)
    cache.mkdir(parents=True, exist_ok=True)
    out_dir = OUTPUT / "fonts"
    raw_dir = out_dir / "subset"
    raw_dir.mkdir(parents=True, exist_ok=True)

    phrases = load_phrases()
    lang_info, fam_langs = {}, collections.defaultdict(list)
    for lid, p in phrases.items():
        sc = main_script(p["text"])
        if sc in CJK_SCRIPTS:
            fam = cjk_family(p["lang"])
        elif sc in SCRIPT_FAMILY:
            fam = SCRIPT_FAMILY[sc]
        else:
            raise SystemExit(f"no Noto family mapped for script {sc} ({p['lang']})")
        lang_info[lid] = {"lang": p["lang"], "script": sc, "family": fam, "rtl": is_rtl(p["text"])}
        fam_langs[fam].append(lid)

    print(f"{len(fam_langs)} font families for {len(phrases)} languages")
    families, problems = {}, []
    for fam in sorted(fam_langs):
        try:
            src = download(fam, cache)
        except (urllib.error.URLError, OSError) as e:
            problems.append(f"{fam}: download failed ({e})")
            continue
        cmap = set(TTFont(src, lazy=True).getBestCmap())
        cps = {0x20}
        for lid in fam_langs[fam]:
            need = needed_codepoints(phrases[lid]["text"])
            gap = need - cmap
            if gap:
                problems.append(f"{phrases[lid]['lang']} [{fam}]: font lacks {''.join(chr(c) for c in sorted(gap))!r}")
            cps |= need & cmap
        ext = src.suffix
        raw = raw_dir / f"{fam}{ext}"
        woff2 = out_dir / f"{fam}.woff2"
        make_subset(src, cps, raw, woff2)
        families[fam] = {"file": f"{fam}.woff2", "bytes": woff2.stat().st_size, "codepoints": len(cps),
                         "languages": sorted(fam_langs[fam])}

    total = sum(f["bytes"] for f in families.values())
    save_json(out_dir / "manifest.json", {
        "note": "families are subset to the characters the 249 phrases use; load the woff2 files with @font-face",
        "total_bytes": total, "families": families,
        "languages": {str(k): v for k, v in lang_info.items()},
    }, indent=1)

    for fam, f in sorted(families.items(), key=lambda kv: -kv[1]["bytes"])[:6]:
        print(f"  {fam:28s} {f['bytes'] / 1024:6.1f} KB  {f['codepoints']:4d} chars  {len(f['languages'])} languages")
    print(f"total woff2: {total / 1024:.0f} KB in {len(families)} files")
    if problems:
        print("\nPROBLEMS:")
        for p in problems:
            print(" -", p)
        raise SystemExit(1)
    print("OK: every phrase is fully covered by its Noto family.")


if __name__ == "__main__":
    main()