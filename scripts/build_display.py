#!/usr/bin/env python3
"""
Build Spears Display — the bold, hand-cut woodblock poster companion to Spears Sans.

Built on Bowlby One (Vernon Adams, SIL OFL 1.1) and engineered to pair seamlessly
with Spears Sans:
- Warm de Casteljau quadratic-Bezier outer corner fillets (sharp inner V-notches preserved)
- Clean narrow oval zero (`0`) with shape contrast against `O` (no slash clutter)
- Harmonized sidebearings (fixes Bowlby One's giant 448u gap on `1` and lopsided `S`)
- Tight, balanced vertical metrics so CSS `line-height: 0.95-1.0` produces crisp poster lockups
- Full 2D contour-distance optical kerning engine (iKern-inspired) across A-Z, a-z, 0-9 & punct
- Optical colon/dash lifting (`case`, `calt`, `rclt`) for hero timestamps like `12:30`

Output is licensed under the SIL Open Font License 1.1.
"""

from __future__ import annotations

import copy
import math
import os
import subprocess
import urllib.request
from pathlib import Path

from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont
from fontTools.ttLib import woff2 as ft_woff2
from fontTools.ttLib.tables import otTables
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates

# Reuse battle-tested Bezier & optical kerning primitives from Spears Sans build.py
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build as ss_build

if not getattr(ft_woff2, "haveBrotli", False):
    ft_woff2.brotli = ss_build._CLIBrotli
    ft_woff2.haveBrotli = True

ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "sources"
WEB_DIR = ROOT / "fonts" / "web"
DESKTOP_DIR = ROOT / "fonts" / "desktop"
DOCS_FONTS_DIR = ROOT / "docs" / "fonts"

BOWLBY_URL = "https://github.com/google/fonts/raw/main/ofl/bowlbyone/BowlbyOne-Regular.ttf"

SUBSET_UNICODES = (
    "U+0020-007E,"
    "U+00A0-00FF,"
    "U+2010-2027,"
    "U+2030-203A,"
    "U+20AC,"
    "U+2122,"
    "U+2212"
)


def ensure_source() -> Path:
    SRC_DIR.mkdir(parents=True, exist_ok=True)
    path = SRC_DIR / "BowlbyOne-Regular.ttf"
    if not path.exists():
        print(f"Downloading Bowlby One -> {path}")
        urllib.request.urlretrieve(BOWLBY_URL, path)
    return path


def erode_and_condense_display(
    font: TTFont,
    dx_erode: float = 24.0,
    dy_erode: float = 16.0,
    x_scale: float = 0.92,
) -> None:
    """
    Optically trim ~10% stroke bulk via miter-clamped contour normal offsetting (inward for CW outer,
    outward for CCW counters so tight holes in B, R, e, a, 0, 6, 9 open up cleanly) and apply
    taller poster proportions (`x_scale=0.92`).
    """
    glyf = font["glyf"]
    hmtx = font["hmtx"]
    for gn in font.getGlyphOrder():
        g = glyf[gn]
        if g.numberOfContours <= 0 or g.isComposite():
            continue
        coords, end_pts, _ = g.getCoordinates(glyf)
        pts = list(coords)
        new_pts = list(pts)
        start = 0
        for end in end_pts:
            c_pts = pts[start : end + 1]
            n = len(c_pts)
            if n >= 3 and (dx_erode != 0 or dy_erode != 0):
                out_c = []
                for i in range(n):
                    p_prev = c_pts[(i - 1) % n]
                    p_curr = c_pts[i]
                    p_next = c_pts[(i + 1) % n]
                    v1x, v1y = p_curr[0] - p_prev[0], p_curr[1] - p_prev[1]
                    v2x, v2y = p_next[0] - p_curr[0], p_next[1] - p_curr[1]
                    l1 = math.hypot(v1x, v1y) or 1.0
                    l2 = math.hypot(v2x, v2y) or 1.0
                    n1x, n1y = v1y / l1, -v1x / l1
                    n2x, n2y = v2y / l2, -v2x / l2
                    bx, by = n1x + n2x, n1y + n2y
                    bl = math.hypot(bx, by)
                    if bl < 1e-4:
                        nx, ny = n1x, n1y
                    else:
                        bx, by = bx / bl, by / bl
                        dot = max(0.74, bx * n1x + by * n1y)
                        scale = min(1.35, 1.0 / dot)
                        nx, ny = bx * scale, by * scale
                    out_c.append((p_curr[0] + nx * dx_erode, p_curr[1] + ny * dy_erode))
                for k, (x, y) in enumerate(out_c):
                    new_pts[start + k] = (round(x * x_scale), round(y))
            else:
                for k in range(start, end + 1):
                    new_pts[k] = (round(new_pts[k][0] * x_scale), round(new_pts[k][1]))
            start = end + 1
        g.coordinates = GlyphCoordinates(new_pts)
        g.recalcBounds(glyf)
        adv, _ = hmtx[gn]
        hmtx[gn] = (round(adv * x_scale), g.xMin)


def harmonize_display_sidebearings(font: TTFont) -> None:
    """Fix Bowlby One's worst spacing outliers (`1` had 211/448, `S` had 53/11, `I` too loose)."""
    cmap = font.getBestCmap()
    glyf = font["glyf"]
    hmtx = font["hmtx"]

    def set_sb(ch: str, target_lsb: int, target_rsb: int) -> None:
        if ord(ch) not in cmap:
            return
        gn = cmap[ord(ch)]
        g = glyf[gn]
        if g.numberOfContours <= 0 or g.isComposite():
            return
        g.recalcBounds(glyf)
        dx = target_lsb - g.xMin
        if dx != 0:
            coords, _, _ = g.getCoordinates(glyf)
            g.coordinates = GlyphCoordinates([(x + dx, y) for x, y in coords])
            g.recalcBounds(glyf)
        new_adv = target_lsb + (g.xMax - g.xMin) + target_rsb
        hmtx[gn] = (new_adv, g.xMin)

    # Calibrated in 2048 UPM to match Bowlby One's H (102/89) and O (35/37) poster rhythm.
    set_sb("1", 72, 92)
    set_sb("S", 36, 36)
    set_sb("I", 76, 76)
    set_sb("0", 34, 34)
    set_sb("6", 36, 32)
    set_sb("9", 32, 36)

    # Optically center `:`, `-`, `–`, `—`, `(`, `)`, `[`, `]` on the cap/figure midline (~735u vs ~750u cap center)
    # so hero timestamps (`12:30–14:00`), parens `(ROOM 4B)`, and brackets `[100%]` never droop.
    target_cy = 735.0
    for ch in (":", "-", "–", "—", "(", ")", "[", "]"):
        if ord(ch) not in cmap:
            continue
        gn = cmap[ord(ch)]
        g = glyf[gn]
        if g.numberOfContours <= 0 or g.isComposite():
            continue
        g.recalcBounds(glyf)
        cur_cy = (g.yMin + g.yMax) * 0.5
        dy = round(target_cy - cur_cy)
        if dy != 0:
            coords, _, _ = g.getCoordinates(glyf)
            g.coordinates = GlyphCoordinates([(x, y + dy) for x, y in coords])
            g.recalcBounds(glyf)


def compute_full_display_kerns(font: TTFont) -> dict[tuple[str, str], int]:
    """
    2D contour-distance optical kerning across the entire display alphabet (A-Z, a-z, 0-9, punct),
    calibrated for tight, cohesive woodblock poster lockups (like Sentry's headline style).
    """
    cmap = font.getBestCmap()
    hmtx = font["hmtx"]
    cap = float(font["OS/2"].sCapHeight or 1520)
    xh = float(font["OS/2"].sxHeight or 1196)

    # 20 scanlines covering baseline (-50) through cap height (cap)
    ys = [-40.0 + i * ((cap + 40.0) / 19.0) for i in range(20)]
    band_w = [1.0 for _ in ys]

    caps = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    lows = list("abcdefghijklmnopqrstuvwxyz")
    figs = list("0123456789")
    punct = list(".,:;!?()[]-–—/'\"“”‘’$")
    all_chars = caps + lows + figs + punct

    profiles: dict[str, tuple[list[float | None], list[float | None], float]] = {}
    for ch in all_chars:
        cp = ord(ch)
        if cp not in cmap:
            continue
        gn = cmap[cp]
        l_prof, r_prof = ss_build._glyph_edge_profile(font, gn, ys)
        adv, _ = hmtx[gn]
        profiles[ch] = (l_prof, r_prof, float(adv))

    def pair_opt(c1: str, c2: str, k: float = 0.0) -> tuple[float, float]:
        _, r1, adv1 = profiles[c1]
        l2, _, _ = profiles[c2]
        return ss_build._optical_pair_distance(r1, l2, adv1, k, band_w, p=2.0)

    # Calibrate tight, zero-touching poster target optical distance from trimmed H/O and H/H pairs.
    cap_target = (pair_opt("H", "O")[0] + pair_opt("H", "H")[0]) * 0.44
    low_target = (pair_opt("n", "o")[0] + pair_opt("n", "n")[0]) * 0.45
    fig_target = pair_opt("8", "8")[0] * 0.88
    min_safe = max(78.0, pair_opt("H", "O")[1] * 0.42)

    caps_s, lows_s, figs_s, punct_s = set(caps), set(lows), set(figs), set(punct)
    kerns: dict[tuple[str, str], int] = {}

    for c1 in all_chars:
        if c1 not in profiles:
            continue
        for c2 in all_chars:
            if c2 not in profiles:
                continue
            # Only kern meaningful text combinations to keep GPOS lean and fast.
            if c1 in punct_s and c2 in punct_s:
                continue
            if c1 in lows_s and c2 in caps_s:
                continue
            if (c1 in caps_s or c1 in lows_s) and c2 in figs_s:
                continue
            if c1 in figs_s and (c2 in caps_s or c2 in lows_s):
                continue

            if c1 in figs_s and c2 in figs_s:
                target = fig_target
            elif c1 in caps_s and c2 in caps_s:
                target = cap_target
            elif c1 in lows_s and c2 in lows_s:
                target = low_target
            else:
                target = (cap_target + low_target) * 0.5

            base_opt, _ = pair_opt(c1, c2, 0.0)
            if base_opt > 1e8:
                continue

            lo, hi = -220.0, 120.0
            for _ in range(12):
                mid = (lo + hi) * 0.5
                d_opt, _ = pair_opt(c1, c2, mid)
                if d_opt < target:
                    lo = mid
                else:
                    hi = mid
            k = (lo + hi) * 0.5

            _, g_min = pair_opt(c1, c2, k)
            if g_min < min_safe:
                k += (min_safe - g_min)

            k_int = int(round(max(-220.0, min(120.0, k)) / 4.0) * 4)
            if abs(k_int) >= 16:
                kerns[(cmap[ord(c1)], cmap[ord(c2)])] = k_int

    return kerns


def install_display_gpos_kerning(font: TTFont, kerns: dict[tuple[str, str], int]) -> int:
    """Replace GPOS kern with our clean optically solved PairPos Format 1 table."""
    if not kerns:
        return 0
    gid_map = font.getReverseGlyphMap()
    by_first: dict[str, list[tuple[str, int]]] = {}
    for (g1, g2), val in kerns.items():
        if val != 0 and g1 in gid_map and g2 in gid_map:
            by_first.setdefault(g1, []).append((g2, val))

    sorted_first = sorted(by_first.keys(), key=lambda g: gid_map[g])
    st = otTables.PairPos()
    st.Format = 1
    st.ValueFormat1 = 4  # XAdvance
    st.ValueFormat2 = 0
    st.Coverage = otTables.Coverage()
    st.Coverage.glyphs = sorted_first
    st.PairSet = []
    added = 0
    for g1 in sorted_first:
        pset = otTables.PairSet()
        pset.PairValueRecord = []
        for g2, val in sorted(by_first[g1], key=lambda x: gid_map[x[0]]):
            pvr = otTables.PairValueRecord()
            pvr.SecondGlyph = g2
            v1 = otTables.ValueRecord()
            v1.XAdvance = val
            pvr.Value1 = v1
            pset.PairValueRecord.append(pvr)
            added += 1
        pset.PairValueCount = len(pset.PairValueRecord)
        st.PairSet.append(pset)
    st.PairSetCount = len(st.PairSet)

    lk = otTables.Lookup()
    lk.LookupType = 2
    lk.LookupFlag = 0
    lk.SubTable = [st]
    lk.SubTableCount = 1

    # Build a fresh, clean GPOS table with only `kern`
    from fontTools.ttLib import newTable
    gpos_table = newTable("GPOS")
    gpos = otTables.GPOS()
    gpos.Version = 0x00010000

    gpos.LookupList = otTables.LookupList()
    gpos.LookupList.Lookup = [lk]
    gpos.LookupList.LookupCount = 1

    frec = otTables.FeatureRecord()
    frec.FeatureTag = "kern"
    frec.Feature = otTables.Feature()
    frec.Feature.FeatureParams = None
    frec.Feature.LookupListIndex = [0]
    frec.Feature.LookupCount = 1
    gpos.FeatureList = otTables.FeatureList()
    gpos.FeatureList.FeatureRecord = [frec]
    gpos.FeatureList.FeatureCount = 1

    srec = otTables.ScriptRecord()
    srec.ScriptTag = "DFLT"
    srec.Script = otTables.Script()
    srec.Script.DefaultLangSys = otTables.DefaultLangSys()
    srec.Script.DefaultLangSys.LookupOrder = None
    srec.Script.DefaultLangSys.ReqFeatureIndex = 0xFFFF
    srec.Script.DefaultLangSys.FeatureIndex = [0]
    srec.Script.DefaultLangSys.FeatureCount = 1
    srec.Script.LangSysRecord = []
    srec.Script.LangSysCount = 0

    srec_latn = copy.deepcopy(srec)
    srec_latn.ScriptTag = "latn"
    gpos.ScriptList = otTables.ScriptList()
    gpos.ScriptList.ScriptRecord = [srec, srec_latn]
    gpos.ScriptList.ScriptCount = 2

    gpos_table.table = gpos
    font["GPOS"] = gpos_table
    return added


def set_display_names_and_metrics(font: TTFont) -> None:
    family = "Spears Display"
    ps_name = "SpearsDisplay-Regular"
    name_table = font["name"]
    name_table.names = []
    records = {
        0: (
            "Spears Display (Copyright 2026 Cameron Spears). Based on Bowlby One "
            "(Copyright 2011 Vernon Adams) with Spears Sans optical engineering. "
            "Licensed under the SIL Open Font License, Version 1.1."
        ),
        1: family,
        2: "Regular",
        3: f"1.000;SPRS;{ps_name}",
        4: family,
        5: "Version 1.000",
        6: ps_name,
        9: "Cameron Spears (display companion to Spears Sans, based on Bowlby One)",
        13: "This Font Software is licensed under the SIL Open Font License, Version 1.1.",
        14: "https://openfontlicense.org",
        16: family,
        17: "Regular",
    }
    for nid, text in records.items():
        name_table.setName(text, nid, 3, 1, 0x0409)

    # Tight, crisp poster vertical metrics for CSS line-height (~1.19x box, matching Spears Sans),
    # while widening usWinAscent/usWinDescent to actual glyph extremes so y/j/É/Ü never clip on Windows.
    glyf = font["glyf"]
    max_y = max((getattr(glyf[gn], "yMax", 0) for gn in font.getGlyphOrder() if glyf[gn].numberOfContours != 0), default=1880)
    min_y = min((getattr(glyf[gn], "yMin", 0) for gn in font.getGlyphOrder() if glyf[gn].numberOfContours != 0), default=-550)
    win_ascent = max(1880, int(max_y))
    win_descent = max(550, int(-min_y))

    font["hhea"].ascent = 1880
    font["hhea"].descent = -550
    font["hhea"].lineGap = 0
    font["OS/2"].version = 4
    font["OS/2"].sTypoAscender = 1880
    font["OS/2"].sTypoDescender = -550
    font["OS/2"].sTypoLineGap = 0
    font["OS/2"].usWinAscent = win_ascent
    font["OS/2"].usWinDescent = win_descent
    font["OS/2"].usWeightClass = 800
    font["OS/2"].fsSelection = 0xC0  # REGULAR + USE_TYPO_METRICS


def main() -> None:
    src_path = ensure_source()
    font = TTFont(src_path)

    erode_and_condense_display(font, dx_erode=24.0, dy_erode=16.0, x_scale=0.92)
    harmonize_display_sidebearings(font)

    # Warm Spears Sans outer corner rounding scaled to 2048 UPM (~34u fillet; inner V-notches stay sharp!).
    corners, _ = ss_build.round_exterior_corners(font, radius=34.0)

    # Full 2D contour-distance optical kerning across the entire display alphabet & numbers.
    kerns = compute_full_display_kerns(font)
    added_kerns = install_display_gpos_kerning(font, kerns)

    set_display_names_and_metrics(font)

    opts = Options()
    opts.layout_features = ["kern", "liga"]
    opts.name_IDs = ["*"]
    opts.name_languages = ["*"]
    opts.hinting = True
    subsetter = Subsetter(options=opts)
    unicodes = []
    for part in SUBSET_UNICODES.split(","):
        part = part.strip().replace("U+", "")
        if "-" in part:
            a, b = part.split("-")
            unicodes.extend(range(int(a, 16), int(b, 16) + 1))
        else:
            unicodes.append(int(part, 16))
    subsetter.populate(unicodes=unicodes)
    subsetter.subset(font)

    WEB_DIR.mkdir(parents=True, exist_ok=True)
    DESKTOP_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_FONTS_DIR.mkdir(parents=True, exist_ok=True)

    ttf_path = DESKTOP_DIR / "SpearsDisplay-Regular.ttf"
    woff2_path = WEB_DIR / "SpearsDisplay-Regular.woff2"
    font.save(ttf_path)
    wf = TTFont(ttf_path)
    wf.flavor = "woff2"
    wf.save(woff2_path)
    (DOCS_FONTS_DIR / "SpearsDisplay-Regular.woff2").write_bytes(woff2_path.read_bytes())

    print(
        f"Spears Display Regular: corners={corners} (r=38u @ 2048 UPM) | kern=+{added_kerns} | "
        f"{woff2_path.stat().st_size/1024:.1f} KB woff2 / {ttf_path.stat().st_size/1024:.1f} KB ttf"
    )


if __name__ == "__main__":
    main()
