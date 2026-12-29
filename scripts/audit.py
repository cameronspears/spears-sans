#!/usr/bin/env python3
"""Check Spears Sans and Display. Use --spacing for shaped pairs and --render for a proof."""

from __future__ import annotations

import base64
import csv
import json
import os
import re
import string
import subprocess
import sys
import tempfile
import unicodedata
from itertools import product
from pathlib import Path

from fontTools.ttLib import TTFont

if __package__:
    from . import build
else:
    import build

ROOT = Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "fonts" / "desktop"
WEB = ROOT / "fonts" / "web"

EXPECTED_STATIC = [
    ("SpearsSans-Regular", 400, False),
    ("SpearsSans-Medium", 500, False),
    ("SpearsSansHeading-Medium", 500, False),
    ("SpearsSans-SemiBold", 600, False),
    ("SpearsSans-Bold", 700, False),
    ("SpearsSans-Italic", 400, True),
    ("SpearsSans-MediumItalic", 500, True),
    ("SpearsSans-SemiBoldItalic", 600, True),
    ("SpearsSans-BoldItalic", 700, True),
]
EXPECTED_VF = [
    ("SpearsSans[wght]", False),
    ("SpearsSans-Italic[wght]", True),
]
REQUIRED_SYMBOLS = {
    "✓": 0x2713,
    "✕": 0x2715,
    "⌘": 0x2318,
    "⇧": 0x21E7,
    "⌥": 0x2325,
    "⌃": 0x2303,
    "⏎": 0x23CE,
    "⌫": 0x232B,
}
REQUIRED_GSUB = {"tnum", "pnum", "case", "calt", "rclt"}


def check_metrics(f: TTFont, path: Path) -> list[str]:
    errors = []
    cmap, glyf, metrics = f.getBestCmap(), f["glyf"], f["hmtx"]
    for ch in "ÌÍÎÏ":
        if ord(ch) not in cmap or metrics[cmap[ord(ch)]][0] != metrics[cmap[ord("I")]][0]:
            errors.append(f"{path.name}: {ch} and I need the same width")
    stale = [n for n in f.getGlyphOrder() if glyf[n].numberOfContours and metrics[n][1] != glyf[n].xMin]
    if stale:
        errors.append(f"{path.name}: stale left bearings on {len(stale)} glyphs ({stale[:4]})")
    if "GPOS" not in f or not any(r.FeatureTag == "kern" for r in f["GPOS"].table.FeatureList.FeatureRecord):
        errors.append(f"{path.name}: missing kerning")
    return errors


def check_heading(heading: TTFont, path: Path) -> list[str]:
    """Prevent a regular Medium copy or a name clash from hiding the optical size."""
    errors = []
    names = heading["name"]
    if names.getDebugName(16) != "Spears Sans Heading" or names.getDebugName(6) != path.stem:
        errors.append(f"{path.name}: heading and text styles need distinct installation names")
    source = path.with_name("SpearsSans-Medium" + path.suffix)
    if not source.exists():
        return errors + [f"Missing reference: {source}"]
    text = TTFont(source)
    for face, ratio in ((text, 0.24), (heading, 0.06)):
        h = face["glyf"]["H"]
        # First point on the baseline after the outside curve of the left stem.
        radius = min(x for (x, y), flag in zip(h.coordinates, h.flags) if y == h.yMin and flag & 1) - h.xMin
        if abs(radius - build.measure_H_stem(face, 150) * ratio) > 1:
            errors.append(f"{path.name}: expected a {ratio:.0%} corner on the Medium H")
    cmap = heading.getBestCmap()
    if text.getBestCmap() != cmap or any(text["hmtx"][n][0] != heading["hmtx"][n][0] for n in cmap.values()):
        errors.append(f"{path.name}: heading letters must keep the text character set and widths")
    if len({tuple(heading["glyf"][cmap[ord(c)]].coordinates) for c in "Il1" if ord(c) in cmap}) != 3:
        errors.append(f"{path.name}: I, l and 1 must have distinct outlines")
    return errors


def check_font(path: Path, expected_weight: int, italic: bool, is_vf: bool = False) -> list[str]:
    errs: list[str] = []
    if not path.exists():
        return [f"Missing file: {path}"]
    f = TTFont(path)
    cmap = f.getBestCmap()
    errs.extend(check_metrics(f, path))
    if path.stem == "SpearsSansHeading-Medium":
        errs.extend(check_heading(f, path))
    figures = build.substitutions(f, "tnum")
    cells = [figures.get(cmap.get(ord(ch))) for ch in string.digits]
    if None in cells or len(set(cells)) != 10 or len({f["hmtx"][name][0] for name in cells}) != 1:
        errs.append(f"{path.name}: tabular figures need ten digits of equal width")

    # 1. OpenType features (and verify FeatureList is sorted alphabetically for HarfBuzz binary search!)
    gsub_feats = set()
    if "GSUB" in f and f["GSUB"].table.FeatureList:
        tags = [r.FeatureTag for r in f["GSUB"].table.FeatureList.FeatureRecord]
        if tags != sorted(tags):
            errs.append(f"{path.name}: GSUB FeatureList is NOT sorted alphabetically ({tags})")
        gsub_feats = set(tags)
    missing_feats = REQUIRED_GSUB - gsub_feats
    if missing_feats:
        errs.append(f"{path.name}: missing GSUB features {sorted(missing_feats)}")

    # 2. UI & macOS symbols
    missing_syms = [k for k, cp in REQUIRED_SYMBOLS.items() if cp not in cmap]
    if missing_syms:
        errs.append(f"{path.name}: missing symbols {missing_syms}")

    # 3. Italic / weight metadata
    if italic and f["post"].italicAngle >= 0:
        errs.append(f"{path.name}: italicAngle should be negative (got {f['post'].italicAngle})")
    if not italic and f["post"].italicAngle != 0:
        errs.append(f"{path.name}: upright italicAngle should be 0 (got {f['post'].italicAngle})")
    if not is_vf and f["OS/2"].usWeightClass != expected_weight:
        errs.append(f"{path.name}: usWeightClass={f['OS/2'].usWeightClass}, expected {expected_weight}")

    # 4. Variable font fvar axis
    if is_vf:
        if "fvar" not in f:
            errs.append(f"{path.name}: missing fvar table")
        else:
            axes = {a.axisTag: (a.minValue, a.defaultValue, a.maxValue) for a in f["fvar"].axes}
            if axes.get("wght") != (400.0, 400.0, 700.0):
                errs.append(f"{path.name}: unexpected wght axis {axes.get('wght')}")
            for axis in f["fvar"].axes:
                if not f["name"].getDebugName(axis.axisNameID):
                    errs.append(f"{path.name}: missing name for {axis.axisTag}")

    # 5. Optical overshoot alignment (0u error on upright Regular/Bold/VF)
    if not italic:
        glyf = f["glyf"]
        def ybounds(ch: str) -> tuple[int, int]:
            g = glyf[cmap[ord(ch)]]
            g.recalcBounds(glyf)
            return g.yMin, g.yMax
        o_min, o_max = ybounds("O")
        _, h_max = ybounds("H")
        _, p_max = ybounds("p")
        for ch, exp_min, exp_max in [
            ("I", 0, h_max),
            ("J", o_min, h_max),
            ("Q", None, o_max),
            ("q", None, p_max),
            ("1", 0, h_max),
            ("6", o_min, o_max),
            ("9", 0, o_max),
        ]:
            ymin, ymax = ybounds(ch)
            if exp_min is not None and abs(ymin - exp_min) > 1:
                errs.append(f"{path.name}: '{ch}' yMin={ymin} != {exp_min}")
            if exp_max is not None and abs(ymax - exp_max) > 1:
                errs.append(f"{path.name}: '{ch}' yMax={ymax} != {exp_max}")

    # 6. Strict Foundry QA: colon.case in case+calt, math operator optical center, smart quotes, yen sidebearings.
    cap_mid = (f["OS/2"].sCapHeight or 710) * 0.5
    glyf = f["glyf"]
    hmtx = f["hmtx"]
    if "GSUB" in f and f["GSUB"].table.FeatureList:
        case_map = build.substitutions(f, "case")
        colon_gn = cmap.get(ord(":"))
        if colon_gn not in case_map:
            errs.append(f"{path.name}: colon missing from GSUB `case` lookup (12:30 will sit too low)")
        else:
            cg = glyf[case_map[colon_gn]]
            cg.recalcBounds(glyf)
            cmid = (cg.yMin + cg.yMax) * 0.5
            if abs(cmid - (cap_mid - 5.0)) > 10.0:
                errs.append(f"{path.name}: colon.case mid={cmid:.1f}u (expected ~{cap_mid - 5.0:.0f}u)")

    for ch in ("+", "\u2212", "=", "\u00D7"):
        if ord(ch) in cmap:
            g = glyf[cmap[ord(ch)]]
            g.recalcBounds(glyf)
            omid = (g.yMin + g.yMax) * 0.5
            if abs(omid - (cap_mid - 10.0)) > 12.0:
                errs.append(f"{path.name}: operator {ch!r} mid={omid:.1f}u (expected ~{cap_mid - 10.0:.0f}u)")

    for o_ch, c_ch in [("\u2018", "\u2019"), ("\u201C", "\u201D")]:
        if ord(o_ch) in cmap and ord(c_ch) in cmap:
            go, gc = glyf[cmap[ord(o_ch)]], glyf[cmap[ord(c_ch)]]
            go.recalcBounds(glyf); gc.recalcBounds(glyf)
            if abs(go.yMax - gc.yMax) > 4:
                errs.append(f"{path.name}: smart quotes {o_ch}/{c_ch} top mismatch ({go.yMax} vs {gc.yMax})")

    if ord("\u00A5") in cmap:
        yen_gn = cmap[ord("\u00A5")]
        _, yen_lsb = hmtx[yen_gn]
        if yen_lsb < 20:
            errs.append(f"{path.name}: yen LSB={yen_lsb}u (too tight, expected >= 20u)")

    return errs


def check_display_font(path: Path) -> list[str]:
    """Check all-caps input, kerning, the oval zero, and punctuation in both formats."""
    errs: list[str] = []
    if not path.exists():
        return [f"Missing display file: {path}"]
    f = TTFont(path)
    cmap = f.getBestCmap()
    glyf = f["glyf"]
    hmtx = f["hmtx"]
    os2 = f["OS/2"]
    errs.extend(check_metrics(f, path))
    for ch in string.ascii_lowercase + "àáâãäåæçèéêëìíîïðñòóôõöøùúûüýþÿ":
        if ord(ch) not in cmap or cmap[ord(ch)] != cmap.get(ord(ch.upper())):
            errs.append(f"{path.name}: {ch} should display as {ch.upper()}")
    # Standalone accents used to keep the old letter shape and sit at different heights.
    for ch in "ÀÁÂÃÄÅÈÉÊËÌÍÎÏÑÒÓÔÕÖÙÚÛÜÝŸ":
        base = unicodedata.normalize("NFD", ch)[0]
        if ord(ch) not in cmap or ord(base) not in cmap:
            errs.append(f"{path.name}: missing {ch} or {base}")
            continue
        letter = glyf[cmap[ord(base)]]
        points, ends, flags = glyf[cmap[ord(ch)]].getCoordinates(glyf)
        n = len(letter.coordinates)
        if (points[:n] != list(letter.coordinates) or flags[:n] != letter.flags
                or ends[:letter.numberOfContours] != letter.endPtsOfContours):
            errs.append(f"{path.name}: {ch} must use the same outline as {base}")
        if len(points) <= n or min(y for x, y in points[n:]) - letter.yMax != 176:
            errs.append(f"{path.name}: expected a 176-unit gap above {base} in {ch}")
    sharp_s = cmap.get(ord("ß"))
    if not sharp_s or [c.glyphName for c in getattr(glyf[sharp_s], "components", [])] != [cmap[ord("S")]] * 2:
        errs.append(f"{path.name}: ß should display as SS")
    if build.substitutions(f, "ccmp").get(sharp_s) != [cmap[ord("S")]] * 2:
        errs.append(f"{path.name}: ß must shape as two S glyphs")

    if os2.version < 4:
        errs.append(f"{path.name}: OS/2 version={os2.version} (expected >= 4 for USE_TYPO_METRICS)")
    if not (os2.fsSelection & 0x80):
        errs.append(f"{path.name}: USE_TYPO_METRICS bit not set in OS/2.fsSelection")

    max_y = max((getattr(glyf[gn], "yMax", 0) for gn in f.getGlyphOrder() if glyf[gn].numberOfContours != 0), default=0)
    min_y = min((getattr(glyf[gn], "yMin", 0) for gn in f.getGlyphOrder() if glyf[gn].numberOfContours != 0), default=0)
    if os2.usWinAscent < max_y:
        errs.append(f"{path.name}: usWinAscent={os2.usWinAscent} < max glyph yMax={max_y} (clipping risk)")
    if os2.usWinDescent < -min_y:
        errs.append(f"{path.name}: usWinDescent={os2.usWinDescent} < -min glyph yMin={-min_y} (clipping risk)")

    # Clean narrow oval 0 check (2 contours: outer + counter, narrower than O, no slash)
    if ord("0") not in cmap or glyf[cmap[ord("0")]].numberOfContours != 2:
        errs.append(f"{path.name}: '0' should be a clean 2-contour oval (no slash)")
    elif ord("O") in cmap:
        g0, gO = glyf[cmap[ord("0")]], glyf[cmap[ord("O")]]
        g0.recalcBounds(glyf); gO.recalcBounds(glyf)
        if (g0.xMax - g0.xMin) >= (gO.xMax - gO.xMin) * 0.95:
            errs.append(f"{path.name}: '0' should be narrower than 'O' for clear shape contrast")

    # Harmonized `1` RSB check (Bowlby One baseline was 448u)
    if ord("1") in cmap:
        g1 = glyf[cmap[ord("1")]]
        g1.recalcBounds(glyf)
        adv1, _ = hmtx[cmap[ord("1")]]
        rsb1 = adv1 - g1.xMax
        if rsb1 > 120:
            errs.append(f"{path.name}: '1' RSB={rsb1}u (too loose, expected <= 120u)")

    # Centered punctuation check (:, -, –, —, (, ), [, ])
    for ch in (":", "-", "\u2013", "\u2014", "(", ")", "[", "]"):
        if ord(ch) not in cmap:
            errs.append(f"{path.name}: missing {ch!r}")
            continue
        g = glyf[cmap[ord(ch)]]
        g.recalcBounds(glyf)
        cy = (g.yMin + g.yMax) * 0.5
        if abs(cy - 735.0) > 25.0:
            errs.append(f"{path.name}: {ch!r} vertical center={cy:.1f}u (expected ~735u)")

    # Count effective pairs, including groups and their exceptions.
    if "GPOS" in f and f["GPOS"].table.LookupList:
        indices = {i for r in f["GPOS"].table.FeatureList.FeatureRecord if r.FeatureTag == "kern"
                   for i in r.Feature.LookupListIndex}
        kerns = build._source_kerns(f, indices)
        if len(kerns) < 2000:
            errs.append(f"{path.name}: only {len(kerns)} effective kerning pairs")
        for ch in "ÀÁÂÃÄÅ":
            if kerns.get((cmap[ord(ch)], cmap[ord("V")])) != kerns.get((cmap[ord("A")], cmap[ord("V")])):
                errs.append(f"{path.name}: {ch}V spacing differs from AV")

    # Punctuation & accented coverage
    for ch in "“”‘’…€£¥™©®ÉÑÜ":
        if ord(ch) not in cmap or glyf[cmap[ord(ch)]].numberOfContours == 0:
            errs.append(f"{path.name}: missing or empty glyph {ch!r}")

    # Zero self-intersecting / bowtie contours across all glyphs
    try:
        from shapely.geometry import Polygon
        bad_rings = []
        for gn in f.getGlyphOrder():
            g = glyf[gn]
            if g.numberOfContours <= 0 or g.isComposite():
                continue
            coords, ends, _ = g.getCoordinates(glyf)
            pts = list(coords)
            s = 0
            for ci, e in enumerate(ends):
                ring = pts[s : e + 1]
                if len(ring) >= 3 and not Polygon(ring).is_valid:
                    bad_rings.append(f"{gn}[{ci}]")
                s = e + 1
        if bad_rings:
            errs.append(f"{path.name}: {len(bad_rings)} self-intersecting contours ({', '.join(bad_rings[:6])})")
    except ImportError:
        pass

    return errs


def check_spacing(path: Path, display: bool) -> list[str]:
    """Shape every letter/digit pair with HarfBuzz and intersect the resulting outlines."""
    from shapely.affinity import translate
    from shapely.geometry import MultiLineString

    font = TTFont(path)
    glyf = font["glyf"]
    letters = string.ascii_letters + "".join(chr(cp) for cp in range(192, 256) if chr(cp).isalpha())
    if display:
        letters = "".join(ch for ch in letters if ch.isupper())
    pairs = ["".join(pair) for pair in product(letters + string.digits, repeat=2)]
    lines = subprocess.check_output(
        ["hb-shape", str(path), "--no-glyph-names", "--output-format=json"],
        input="\n".join(pairs) + "\n", text=True,
    ).splitlines()
    if len(lines) != len(pairs):
        return [f"{path.name}: HarfBuzz returned {len(lines)} of {len(pairs)} pairs"]

    outlines = {}
    cmap = font.getBestCmap()
    for ch in letters + string.digits:
        name = cmap[ord(ch)]
        glyph = glyf[name]
        coords, ends, flags = glyph.getCoordinates(glyf)
        contours = []
        start = 0
        for end in ends:
            points = build._contour_polyline(coords[start:end + 1], flags[start:end + 1], steps=12)
            contours.append(points + [points[0]])
            start = end + 1
        dx = font["hmtx"][name][1] - glyph.xMin
        outline = translate(MultiLineString(contours), dx)
        outlines[font.getGlyphID(name)] = outline, outline.bounds

    errors = []
    collisions = {0: [], -0.015 if display else -0.04: []}
    for text, line in zip(pairs, lines):
        shaped = json.loads(line)
        if len(shaped) == 1 and shaped[0]["g"]:  # A ligature has no inter-letter gap.
            continue
        if len(shaped) != 2 or any(p["g"] not in outlines for p in shaped):
            errors.append(f"{path.name}: unexpected glyphs for {text}")
            continue
        a, b = shaped
        left, lb = outlines[a["g"]]
        right, rb = outlines[b["g"]]
        for tracking, hits in collisions.items():
            dx = a["ax"] + b["dx"] - a["dx"] + tracking * font["head"].unitsPerEm
            if lb[2] >= dx + rb[0] and left.intersects(translate(right, dx, b["dy"] - a["dy"])):
                hits.append(text)
    for tracking, hits in collisions.items():
        result = f"{path.name} at {tracking}em: {len(hits)} overlaps in {len(pairs)} pairs"
        print(result)
        if hits:
            errors.append(f"{result} ({', '.join(hits[:8])})")
    return errors


def render_proof(out_path: Path) -> None:
    chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    if not os.path.exists(chrome):
        print("Skipping visual render: Google Chrome not found")
        return
    html = f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><style>
  @font-face {{ font-family: 'SpearsVF'; src: url('file://{WEB}/SpearsSans[wght].woff2') format('woff2'); font-weight: 400 700; font-style: normal; }}
  @font-face {{ font-family: 'SpearsVF'; src: url('file://{WEB}/SpearsSans-Italic[wght].woff2') format('woff2'); font-weight: 400 700; font-style: italic; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ width: 1280px; background: #fff; color: #111; font-family: 'SpearsVF', sans-serif; padding: 36px 44px; -webkit-font-smoothing: antialiased; }}
  h2 {{ font-size: 11px; letter-spacing: 0.1em; text-transform: uppercase; color: #64748b; margin: 22px 0 8px; border-bottom: 1px solid #e2e8f0; padding-bottom: 4px; }}
  h2:first-child {{ margin-top: 0; }}
  .row {{ font-size: 32px; line-height: 1.38; font-variant-numeric: tabular-nums; }}
  .calt {{ font-feature-settings: "calt" 1; }}
  .case {{ font-feature-settings: "case" 1; }}
  .italic {{ font-style: italic; }}
  .vf-strip {{ display: flex; justify-content: space-between; font-size: 26px; }}
  .sym {{ font-size: 30px; letter-spacing: 0.08em; }}
</style></head><body>
  <h2>1. Variable Weight Axis (400 &rarr; 700 continuous, incl. 450 dark-mode optical weight)</h2>
  <div class="vf-strip">
    <span style="font-weight:400">400 Regular</span>
    <span style="font-weight:450">450 Dark-UI</span>
    <span style="font-weight:500">500 Medium</span>
    <span style="font-weight:550">550 Demi</span>
    <span style="font-weight:600">600 SemiBold</span>
    <span style="font-weight:700">700 Bold</span>
  </div>
  <h2>2. True Italics (Atkinson Italic Look-Alikes + -12&deg; Swiss Slant)</h2>
  <div class="row italic" style="font-weight:400">Regular Italic &mdash; Il1 O0 69 QJ g s a c e &middot; Quick Liquid $1,069.00</div>
  <div class="row italic" style="font-weight:700">Bold Italic &mdash; Il1 O0 69 QJ g s a c e &middot; Quick Liquid $1,069.00</div>
  <h2>3. Automatic calt &amp; case-sensitive punctuation (12:30, 400-700, ALL-CAPS)</h2>
  <div class="row calt" style="font-weight:600">12:30 PM &nbsp;&middot;&nbsp; 400-700 &nbsp;&middot;&nbsp; HEADROOM - LIVE &nbsp;&middot;&nbsp; <span class="case">(100%) [2026-2027]</span></div>
  <h2>4. Native UI &amp; macOS Keycap Symbols (weight-matched 400 &amp; 700)</h2>
  <div class="row sym" style="font-weight:400">&#x2318;K &nbsp; &#x21E7;&#x2318;P &nbsp; &#x2325;&#x2318;I &nbsp; &#x2303;C &nbsp; &#x23CE; &nbsp; &#x232B; &nbsp; &#x2713; Saved &nbsp; &#x2715; Close</div>
  <div class="row sym" style="font-weight:700">&#x2318;K &nbsp; &#x21E7;&#x2318;P &nbsp; &#x2325;&#x2318;I &nbsp; &#x2303;C &nbsp; &#x23CE; &nbsp; &#x232B; &nbsp; &#x2713; Saved &nbsp; &#x2715; Close</div>
  <h2>5. Optical Kerning &amp; Curves Regression Check</h2>
  <div class="row" style="font-weight:400">HIOH HJH HQH TI VI TJ FJ VJ WJ YJ Q) Q, qp ql $1,069.00</div>
  <div class="row" style="font-weight:700">HIOH HJH HQH TI VI TJ FJ VJ WJ YJ Q) Q, qp ql $1,069.00</div>
</body></html>"""
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as tf:
        tf.write(html)
        html_path = tf.name
    try:
        subprocess.run(
            [
                chrome,
                "--headless=new",
                "--disable-gpu",
                "--window-size=1280,740",
                "--force-device-scale-factor=2",
                "--hide-scrollbars",
                f"--screenshot={out_path}",
                f"file://{html_path}",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        print(f"Rendered visual proof -> {out_path}")
    finally:
        os.unlink(html_path)


def check_copies(inventory: Path) -> list[str]:
    """Check each project's default branch without downloading the project."""
    projects: dict[str, dict[str, str]] = {}
    with inventory.open(encoding="utf-8-sig", newline="") as file:
        for line, row in enumerate(csv.DictReader(file), 2):
            repo, location, source = (row.get(key) for key in ("repository", "location", "matching_source"))
            if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo or "") or not location or not source:
                return [f"Invalid copy on line {line}. Use owner/project, location, and matching_source."]
            if not re.fullmatch(r"fonts/(web|desktop)/[\w.\[\]-]+\.(ttf|woff2)", source):
                return [f"Expected a source font on line {line}."]
            copies = projects.setdefault(repo, {})
            if location in copies:
                return [f"Duplicate location on line {line}."]
            copies[location] = source
    if not projects:
        return ["The inventory contains no copies."]

    def api(repo: str, resource: str):
        return json.loads(subprocess.check_output(["gh", "api", f"repos/{repo}/git/{resource}"]))

    errors = []
    for repo, copies in projects.items():
        tree = api(repo, "trees/HEAD?recursive=1")
        if tree["truncated"]:
            errors.append(f"{repo} returned an incomplete file list.")
            continue
        blobs = {item["path"]: item["sha"] for item in tree["tree"] if item["type"] == "blob"}
        embedded = {}
        for location, source in copies.items():
            path, marker, index = location.rpartition(" @font-face ")
            label = f"{repo} {location}"
            digest = blobs.get(path if marker else location)
            if not digest or not (ROOT / source).is_file():
                errors.append(f"{label} or {source} is missing.")
                continue
            if marker:
                if digest not in embedded:
                    css = base64.b64decode(api(repo, f"blobs/{digest}")["content"])
                    embedded[digest] = re.findall(rb"data:font/woff2;base64,([\w+/=]+)", css)
                faces = embedded[digest]
                if not index.isdecimal() or not 1 <= int(index) <= len(faces):
                    errors.append(f"{label} is missing.")
                    continue
                matches = base64.b64decode(faces[int(index) - 1], validate=True) == (ROOT / source).read_bytes()
            else:
                matches = digest == subprocess.check_output(
                    ["git", "hash-object", "--no-filters", str(ROOT / source)], text=True
                ).strip()
            if not matches:
                errors.append(f"{label} differs from {source}.")
    print(f"Checked {sum(map(len, projects.values()))} copies across {len(projects)} projects.")
    return errors


def check_adaptive(path: Path) -> list[str]:
    """Emphasis must survive the web conversion without moving text or changing zero widths."""
    from fontTools.varLib.instancer import instantiateVariableFont

    errors = check_font(path, 400, False)
    if errors:
        return errors
    face = TTFont(path)
    axes = {a.axisTag: (a.minValue, a.defaultValue, a.maxValue) for a in face["fvar"].axes}
    expected = {"GRAD": (0, 0, 22)}
    if path.stem == "SpearsSans-Adaptive":
        expected.update(wght=(390, 400, 700), opsz=(12, 16, 72))
    if axes != expected:
        return [f"{path.name}: unexpected adaptive axes {axes}"]
    if any(ord(c) not in face.getBestCmap() for c in "ŁódźŒœ₹"):
        errors.append(f"{path.name}: missing letters or currency sign")
    plain = face.getBestCmap()[48]
    alternates = build.substitutions(face, "zero")
    for g in (plain, build.substitutions(face, "tnum")[plain]):
        alt = alternates.get(g)
        if not alt or g == alt or face["hmtx"][alt][0] != face["hmtx"][g][0]:
            errors.append(f"{path.name}: slashed zero missing or changes width")
    base = {key: data[1] for key, data in axes.items()}
    light = instantiateVariableFont(face, base)
    dark = instantiateVariableFont(face, {**base, "GRAD": 22})
    if any(light["hmtx"][g][0] != dark["hmtx"][g][0] for g in face.getGlyphOrder()):
        errors.append(f"{path.name}: grade moved a glyph")
    if build.measure_H_stem(light, 150) >= build.measure_H_stem(dark, 150):
        errors.append(f"{path.name}: grade has no visible effect at 400")
    return errors


def main() -> None:
    all_errs: list[str] = []
    for stem, weight, italic in EXPECTED_STATIC:
        all_errs.extend(check_font(DESKTOP / f"{stem}.ttf", weight, italic, is_vf=False))
        all_errs.extend(check_font(WEB / f"{stem}.woff2", weight, italic, is_vf=False))
    for stem, italic in EXPECTED_VF:
        all_errs.extend(check_font(DESKTOP / f"{stem}.ttf", 400, italic, is_vf=True))
        all_errs.extend(check_font(WEB / f"{stem}.woff2", 400, italic, is_vf=True))

    adaptive = [DESKTOP / "SpearsSans-Adaptive.ttf", WEB / "SpearsSans-Adaptive.woff2",
                WEB / "SpearsSans-Text.woff2"]
    for path in adaptive:
        all_errs.extend(check_adaptive(path))
    if (ROOT / "docs/fonts" / adaptive[1].name).read_bytes() != adaptive[1].read_bytes():
        all_errs.append("Update the adaptive font in the specimen.")
    all_errs.extend(check_display_font(DESKTOP / "SpearsDisplay-Regular.ttf"))
    all_errs.extend(check_display_font(WEB / "SpearsDisplay-Regular.woff2"))

    if "--copies" in sys.argv:
        args = sys.argv[sys.argv.index("--copies") + 1:]
        if not args:
            sys.exit("Pass a CSV file after --copies.")
        try:
            all_errs.extend(check_copies(Path(args[0])))
        except (OSError, ValueError, subprocess.CalledProcessError, csv.Error) as error:
            sys.exit(f"Couldn't check the font copies. {error}")

    if "--spacing" in sys.argv:
        for stem, _, _ in EXPECTED_STATIC:
            all_errs.extend(check_spacing(DESKTOP / f"{stem}.ttf", display=False))
        all_errs.extend(check_spacing(DESKTOP / "SpearsDisplay-Regular.ttf", display=True))

    if "--render" in sys.argv:
        idx = sys.argv.index("--render")
        out = Path(sys.argv[idx + 1]) if idx + 1 < len(sys.argv) and not sys.argv[idx + 1].startswith("-") else ROOT / "assets" / "audit-proof.png"
        render_proof(out)

    if all_errs:
        print(f"AUDIT FAILED ({len(all_errs)} issues):")
        for e in all_errs:
            print("  -", e)
        sys.exit(1)
    total = len(EXPECTED_STATIC) * 2 + len(EXPECTED_VF) * 2 + 2 + len(adaptive)
    print(f"AUDIT PASSED: {total} font files verified (0 errors).")


if __name__ == "__main__":
    main()
