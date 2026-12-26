"""Find a font that covers each of the 249 phrases.

Fonts come from the system (fc-list when available, otherwise the usual font folders) or from
--fonts-dir. This is for the preview and for the font audit; the final web build will ship
subset Noto fonts instead.
"""
import os, platform, subprocess, unicodedata
from pathlib import Path
from fontTools.ttLib import TTFont

SKIP = ("emoji", "symbol", "math", "dingbat", "mono", "code", "icon", "wingding", "webdings", "last resort")
# earlier = preferred when several fonts cover a phrase
PREFER = ("noto sans", "noto naskh", "noto serif", "nirmala", "segoe ui", "arial unicode", "droid sans",
          "dejavu sans", "freesans", "gentium", "lohit", "tahoma", "arial", "free")


def _dirs():
    s = platform.system()
    if s == "Windows":
        return [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"]
    if s == "Darwin":
        return [Path("/System/Library/Fonts"), Path("/Library/Fonts"), Path.home() / "Library/Fonts"]
    return [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), Path.home() / ".fonts",
            Path.home() / ".local/share/fonts"]


def list_fonts(fonts_dir=None):
    """[(file, family, style, index)]"""
    out = []
    if fonts_dir is None:
        try:
            txt = subprocess.run(["fc-list", "--format", "%{file}|%{family[0]}|%{style[0]}|%{index}\n"],
                                 capture_output=True, text=True, check=True).stdout
            for line in txt.splitlines():
                p = line.split("|")
                if len(p) == 4 and p[0]:
                    out.append((p[0], p[1], p[2], int(p[3] or 0)))
            if out:
                return out
        except (OSError, subprocess.CalledProcessError):
            pass
    roots = [Path(fonts_dir)] if fonts_dir else _dirs()
    for r in roots:
        if r.exists():
            for f in r.rglob("*"):
                if f.suffix.lower() in (".ttf", ".otf"):
                    out.append((str(f), f.stem, "Regular", 0))
    return out


def needed_codepoints(text):
    return {ord(c) for c in text if not c.isspace() and unicodedata.category(c)[0] != "C"}


def is_rtl(text):
    r = sum(unicodedata.bidirectional(c) in ("R", "AL") for c in text)
    l = sum(unicodedata.bidirectional(c) == "L" for c in text)
    return r > l


def _score(fam, style, cmap_size):
    f, s = fam.lower(), style.lower()
    if any(k in f for k in SKIP):
        return None
    pri = next((i for i, k in enumerate(PREFER) if f.startswith(k)), len(PREFER))
    weight_pen = 0 if ("regular" in s or "book" in s or s == "roman" or s == "normal") else 1
    style_pen = 1 if any(k in s for k in ("italic", "oblique", "bold", "black", "light", "thin", "condensed", "narrow")) else 0
    serif_pen = 1 if "serif" in f and "sans" not in f else 0
    return (style_pen, weight_pen, pri, serif_pen, cmap_size)


def _has_cjk(cps):
    return any(0x2E80 <= c <= 0x9FFF or 0xAC00 <= c <= 0xD7AF or 0xF900 <= c <= 0xFAFF or 0x3040 <= c <= 0x30FF
               for c in cps)


def _cjk_variant(lang):
    l = lang.lower()
    if "traditional" in l:
        return "tc"
    if "japan" in l:
        return "jp"
    if "korea" in l:
        return "kr"
    return "sc"


def choose_fonts(phrases, fonts_dir=None):
    """phrases: {id: {'lang','text'}} -> ({id: (file, index, family)}, [ids with no covering font])"""
    cmaps = {}
    for file, fam, style, idx in list_fonts(fonts_dir):
        try:
            cm = set(TTFont(file, lazy=True, fontNumber=idx).getBestCmap().keys())
        except Exception:
            continue
        sc = _score(fam, style, len(cm))
        if sc is not None:
            cmaps[(file, idx, fam)] = (cm, sc)
    chosen, missing = {}, []
    for pid, p in phrases.items():
        need = needed_codepoints(p["text"])
        cjk = _has_cjk(need)
        want = _cjk_variant(p["lang"]) if cjk else None
        cands = []
        for k, (cm, sc) in cmaps.items():
            if not need <= cm:
                continue
            is_cjk_font = "cjk" in k[2].lower()
            if is_cjk_font != cjk:
                continue  # CJK fonts only for CJK phrases, and nothing else for them
            if cjk and want and not k[2].lower().endswith(want):
                sc = (1,) + sc  # prefer the matching regional variant
            elif cjk:
                sc = (0,) + sc
            cands.append((sc, k))
        if not cands and cjk:  # fall back to any CJK-capable font
            cands = [(sc, k) for k, (cm, sc) in cmaps.items() if need <= cm]
        if not cands:
            missing.append(pid)
            continue
        chosen[pid] = min(cands)[1]
    return chosen, missing



def fonts_from_manifest(phrases):
    """Use the subset Noto fonts written by build_fonts.py: {id: (file, 0, family)} or None if not built."""
    from common import OUTPUT, load_json
    mf = OUTPUT / "fonts" / "manifest.json"
    if not mf.exists():
        return None
    m = load_json(mf)
    chosen = {}
    for lid in phrases:
        info = m["languages"].get(str(lid))
        if not info:
            continue
        for ext in (".ttf", ".otf"):
            f = OUTPUT / "fonts" / "subset" / f"{info['family']}{ext}"
            if f.exists():
                chosen[lid] = (str(f), 0, info["family"])
                break
    return chosen