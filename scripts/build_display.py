#!/usr/bin/env python3
"""Build Spears Display, an all-caps face based on Bowlby One (Vernon Adams, SIL OFL 1.1)."""

from __future__ import annotations

import copy
import math
import string
import unicodedata
import urllib.request
from pathlib import Path

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.otlLib.builder import buildLookup, buildPairPosClassesSubtable, buildValue
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont
from fontTools.ttLib import woff2 as ft_woff2
from fontTools.ttLib.tables import otTables
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates

# Share outline and spacing calculations with Spears Sans.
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
    "U+0178,"  # Ÿ, the capital for ÿ
    "U+2010-2027,"
    "U+2030-203A,"
    "U+20AC,"
    "U+2122,"
    "U+2212"
)


# Outlines in 2048 units per em. Straight stems run from 0 to 1490.
# Each contour starts with a move. A pair draws a line and four coordinates
# draw a quadratic curve (control point, then endpoint).
CAPITAL_OUTLINES = {
    "A": [
        [(9, 0), (462, 1490), (1056, 1490), (1519, 0), (1028, 0), (961, 268), (539, 268), (474, 0)],
        [(604, 580), (890, 580), (762, 1144), (732, 1144)],
    ],
    "E": [
        [(127, 0), (127, 1490), (1147, 1490), (1147, 1149), (582, 1149), (582, 908), (1097, 908),
         (1097, 587), (582, 587), (582, 343), (1161, 343), (1161, 0)],
    ],
    "F": [
        [(130, 0), (130, 1490), (1140, 1490), (1140, 1142), (592, 1142), (592, 887), (1088, 887),
         (1088, 548), (592, 548), (592, 0)],
    ],
    "H": [
        [(123, 0), (123, 1490), (589, 1490), (589, 953), (944, 953), (944, 1490), (1410, 1490),
         (1410, 0), (944, 0), (944, 569), (589, 569), (589, 0)],
    ],
    "I": [
        [(113, 0), (113, 1490), (581, 1490), (581, 0)],
    ],
    "K": [
        [(125, 0), (125, 1490), (578, 1490), (578, 928), (951, 1490), (1469, 1490), (975, 831),
         (1513, 0), (977, 0), (666, 524), (578, 411), (578, 0)],
    ],
    "L": [
        [(130, 0), (130, 1490), (595, 1490), (595, 367), (1144, 367), (1144, 0)],
    ],
    "M": [
        [(144, 0), (144, 1490), (793, 1490), (1025, 545), (1049, 545), (1281, 1490), (1930, 1490),
         (1930, 0), (1504, 0), (1504, 916), (1256, 0), (818, 0), (570, 916), (570, 0)],
    ],
    "N": [
        [(118, 0), (118, 1490), (632, 1490), (1064, 624), (1051, 1006), (1051, 1490), (1472, 1490),
         (1472, 0), (963, 0), (526, 859), (539, 469), (539, 0)],
    ],
    "P": [
        [(126, 0), (126, 1490), (788, 1490), (1370, 1490, 1370, 981), (1370, 465, 798, 465),
         (585, 465), (585, 0)],
        [(585, 793), (751, 793), (930, 793, 930, 979), (930, 1164, 751, 1164), (585, 1164)],
    ],
    "R": [
        [(122, 0), (122, 1490), (813, 1490), (1372, 1490, 1372, 1018), (1372, 707, 1116, 590),
         (1458, 0), (943, 0), (683, 511), (582, 511), (582, 0)],
        [(582, 810), (748, 810), (929, 810, 929, 995), (929, 1174, 747, 1174), (582, 1174)],
    ],
    "T": [
        [(20, 1123), (20, 1490), (1196, 1490), (1196, 1123), (842, 1123), (842, 0), (374, 0),
         (374, 1123)],
    ],
    "V": [
        [(7, 1490), (502, 1490), (731, 405), (749, 405), (968, 1490), (1433, 1490), (1017, 0),
         (423, 0)],
    ],
    "W": [
        [(10, 1490), (472, 1490), (598, 536), (620, 536), (773, 1490), (1219, 1490), (1372, 536),
         (1394, 536), (1520, 1490), (1976, 1490), (1677, 0), (1148, 0), (996, 812), (844, 0),
         (315, 0)],
    ],
    "Y": [
        [(1, 1490), (505, 1490), (722, 857), (941, 1490), (1429, 1490), (944, 541), (944, 0),
         (481, 0), (481, 541)],
    ],
    "Z": [
        [(51, 0), (51, 339), (673, 1149), (78, 1149), (78, 1490), (1223, 1490), (1223, 1153),
         (598, 343), (1240, 343), (1240, 0)],
    ],
}


def ensure_source() -> Path:
    SRC_DIR.mkdir(parents=True, exist_ok=True)
    path = SRC_DIR / "BowlbyOne-Regular.ttf"
    if not path.exists():
        print(f"Downloading Bowlby One -> {path}")
        urllib.request.urlretrieve(BOWLBY_URL, path)
    return path


def use_capitals(font: TTFont) -> None:
    """Map both cases to the same outlines before discarding unused lowercase designs."""
    for table in font["cmap"].tables:
        if table.isUnicode():
            for cp in table.cmap:
                upper = chr(cp).upper()
                if len(upper) == 1 and ord(upper) in table.cmap:
                    table.cmap[cp] = table.cmap[ord(upper)]
    font["OS/2"].sxHeight = font["OS/2"].sCapHeight


def _sample_tt_contour(pts: list[tuple[int, int]], flags: list[int], steps: int = 10) -> list[tuple[float, float]]:
    """Flatten a TrueType quadratic Bezier contour into a dense, exact polygon."""
    n = len(pts)
    if n < 3:
        return [(float(x), float(y)) for x, y in pts]
    # Expand implied on-curve midpoints between consecutive off-curve points
    expanded: list[tuple[float, float, bool]] = []
    for i in range(n):
        x0, y0 = float(pts[i][0]), float(pts[i][1])
        on0 = bool(flags[i] & 1)
        x1, y1 = float(pts[(i + 1) % n][0]), float(pts[(i + 1) % n][1])
        on1 = bool(flags[(i + 1) % n] & 1)
        expanded.append((x0, y0, on0))
        if not on0 and not on1:
            expanded.append(((x0 + x1) * 0.5, (y0 + y1) * 0.5, True))
    # Rotate so we start on an on-curve point
    first_on = next((i for i, p in enumerate(expanded) if p[2]), -1)
    if first_on == -1:
        return [(p[0], p[1]) for p in expanded]
    expanded = expanded[first_on:] + expanded[:first_on]

    out: list[tuple[float, float]] = []
    m = len(expanded)
    i = 0
    while i < m:
        p0 = expanded[i]
        p1 = expanded[(i + 1) % m]
        if p1[2]:
            out.append((p0[0], p0[1]))
            i += 1
        else:
            p2 = expanded[(i + 2) % m]
            for s in range(steps):
                t = s / steps
                mt = 1.0 - t
                x = mt * mt * p0[0] + 2.0 * mt * t * p1[0] + t * t * p2[0]
                y = mt * mt * p0[1] + 2.0 * mt * t * p1[1] + t * t * p2[1]
                out.append((x, y))
            i += 2
    return out


def erode_and_condense_display(
    font: TTFont,
    dx_erode: float = 24.0,
    dy_erode: float = 16.0,
    x_scale: float = 0.92,
    *,
    glyph_names: list[str] | None = None,
) -> None:
    """Inset the ink in normalized coordinates, then scale the outline and advance together."""
    from shapely.affinity import scale as shp_scale
    from shapely.geometry import MultiPolygon, Polygon
    from shapely.ops import unary_union

    glyf = font["glyf"]
    hmtx = font["hmtx"]
    for gn in font.getGlyphOrder() if glyph_names is None else glyph_names:
        g = glyf[gn]
        if g.isComposite():
            # The component outlines shrink separately. Scale only their offsets and cell.
            for component in g.components:
                component.x = round(component.x * x_scale)
            adv, lsb = hmtx[gn]
            hmtx[gn] = (round(adv * x_scale), lsb)
            continue
        if not g.numberOfContours:
            continue
        coords, end_pts, flags = g.getCoordinates(glyf)
        pts = list(coords)
        fl = list(flags)
        outers: list[Polygon] = []
        holes: list[Polygon] = []
        start = 0
        for end in end_pts:
            ring = _sample_tt_contour(pts[start : end + 1], fl[start : end + 1], steps=10)
            start = end + 1
            if len(ring) < 3:
                continue
            # Signed area in Y-up: negative = CW (solid outer), positive = CCW (counter hole)
            area = sum(
                ring[i][0] * ring[(i + 1) % len(ring)][1] - ring[(i + 1) % len(ring)][0] * ring[i][1]
                for i in range(len(ring))
            )
            poly = Polygon(ring).buffer(0)
            if poly.is_empty:
                continue
            if area < 0:
                outers.append(poly)
            else:
                holes.append(poly)

        if not outers:
            continue
        geom = unary_union(outers)
        if holes:
            geom = geom.difference(unary_union(holes))

        if dx_erode > 0 and dy_erode > 0:
            norm = shp_scale(geom, xfact=1.0 / dx_erode, yfact=1.0 / dy_erode, origin=(0.0, 0.0))
            eroded = norm.buffer(-1.0, join_style=2, mitre_limit=2.0)
            if not eroded.is_empty:
                geom = shp_scale(eroded, xfact=dx_erode, yfact=dy_erode, origin=(0.0, 0.0))

        if x_scale != 1.0:
            geom = shp_scale(geom, xfact=x_scale, yfact=1.0, origin=(0.0, 0.0))

        # Simplify gently (1.8u in 2048 UPM = <0.09% of em) while preserving exact topology
        geom = geom.simplify(1.8, preserve_topology=True).buffer(0)
        polys = list(geom.geoms) if isinstance(geom, MultiPolygon) else ([geom] if isinstance(geom, Polygon) else [])

        new_coords: list[tuple[int, int]] = []
        new_flags: list[int] = []
        new_ends: list[int] = []

        def emit_ring(coords_seq, want_cw: bool) -> None:
            ring_pts = [(round(x), round(y)) for x, y in list(coords_seq)[:-1]]
            # Deduplicate consecutive identical integer points
            dedup: list[tuple[int, int]] = []
            for p in ring_pts:
                if not dedup or p != dedup[-1]:
                    dedup.append(p)
            if len(dedup) >= 2 and dedup[0] == dedup[-1]:
                dedup.pop()
            if len(dedup) < 3:
                return
            area = sum(
                dedup[i][0] * dedup[(i + 1) % len(dedup)][1] - dedup[(i + 1) % len(dedup)][0] * dedup[i][1]
                for i in range(len(dedup))
            )
            if want_cw and area > 0:
                dedup.reverse()
            elif not want_cw and area < 0:
                dedup.reverse()
            new_coords.extend(dedup)
            new_flags.extend([1] * len(dedup))
            new_ends.append(len(new_coords) - 1)

        for p in polys:
            if p.is_empty or p.area < 400.0:
                continue
            emit_ring(p.exterior.coords, want_cw=True)
            for interior in p.interiors:
                emit_ring(interior.coords, want_cw=False)

        if not new_ends:
            continue
        g.coordinates = GlyphCoordinates(new_coords)
        g.flags = bytearray(new_flags)
        g.endPtsOfContours = new_ends
        g.numberOfContours = len(new_ends)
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


def draw_capitals_and_digits(font: TTFont) -> None:
    """Keep the original advances and punctuation while redrawing the headline forms."""
    cmap, glyf = font.getBestCmap(), font["glyf"]
    chars = string.ascii_uppercase + "ÆÐÞØ" + string.digits
    retained = [cmap[ord(ch)] for ch in chars if ch not in CAPITAL_OUTLINES]
    # Trim the rounded forms and restore their height about the optical midline.
    inset_y = 14
    erode_and_condense_display(font, 19, inset_y, 1, glyph_names=retained)
    for name in retained:
        glyph = glyf[name]
        glyph.coordinates = GlyphCoordinates([
            (x, round((y - 740) * 1500 / (1500 - 2 * inset_y) + 740))
            for x, y in glyph.coordinates
        ])

    for ch, contours in CAPITAL_OUTLINES.items():
        pen = TTGlyphPen(None)
        for start, *segments in contours:
            pen.moveTo(start)
            for point in segments:
                if len(point) == 2:
                    pen.lineTo(point)
                else:
                    pen.qCurveTo(point[:2], point[2:])
            pen.closePath()
        glyf[cmap[ord(ch)]] = pen.glyph()

    ss_build.round_exterior_corners(font, radius=25, glyph_names=[cmap[ord(ch)] for ch in chars])


def align_display_accents(font: TTFont) -> None:
    """Rebuild accented capitals with their final base and a 176-unit gap above it."""
    cmap, glyf, hmtx = font.getBestCmap(), font["glyf"], font["hmtx"]
    for cp, name in cmap.items():
        ch = chr(cp)
        base = unicodedata.normalize("NFD", ch)[0]
        if not ch.isupper() or base == ch or base not in string.ascii_uppercase or ch == "Ç":
            continue
        # The source mixes composite letters with accents drawn into the base.
        coords, ends, flags = glyf[name].getCoordinates(glyf)
        marks = []
        start = 0
        for end in ends:
            points = coords[start:end + 1]
            if min(y for x, y in points) > 1550:
                marks.append((points, flags[start:end + 1]))
            start = end + 1
        if not marks:
            raise ValueError(f"Missing accent above {ch}")
        base_name = cmap[ord(base)]
        glyph = copy.deepcopy(glyf[base_name])
        glyph.recalcBounds(glyf)
        xs, ys = zip(*(point for points, _ in marks for point in points))
        offset = (glyph.xMin + glyph.xMax - min(xs) - max(xs)) / 2
        # On the narrow I, snap half units to the right to preserve its accent spacing.
        dx = math.ceil(offset) if base == "I" else round(offset)
        dy = glyph.yMax + 176 - min(ys)
        for points, mask in marks:
            glyph.coordinates.extend(GlyphCoordinates([(x + dx, y + dy) for x, y in points]))
            glyph.flags.extend(mask)
            glyph.endPtsOfContours.append(len(glyph.coordinates) - 1)
            glyph.numberOfContours += 1
        glyf[name] = glyph
        hmtx[name] = hmtx[base_name]


def compute_full_display_kerns(font: TTFont) -> dict[tuple[str, str], int]:
    """Fit capitals, figures and punctuation to the spacing of H, O and 8."""
    cmap = font.getBestCmap()
    hmtx = font["hmtx"]
    cap = float(font["OS/2"].sCapHeight or 1520)

    # 20 scanlines covering baseline (-50) through cap height (cap)
    ys = [-40.0 + i * ((cap + 40.0) / 19.0) for i in range(20)]
    band_w = [1.0 for _ in ys]

    caps = "ABCDEFGHIJKLMNOPQRSTUVWXYZÆÐØÞ"
    figs = "0123456789"
    punct = ".,:;!?()[]-–—/'\"“”‘’$%&€£¥"
    all_chars = caps + figs + punct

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
    fig_target = pair_opt("8", "8")[0] * 0.88
    min_safe = max(78.0, pair_opt("H", "O")[1] * 0.42)

    kerns: dict[tuple[str, str], int] = {}

    for c1 in all_chars:
        if c1 not in profiles:
            continue
        for c2 in all_chars:
            if c2 not in profiles:
                continue
            if c1 in punct and c2 in punct:
                continue

            target = fig_target if c1 in figs and c2 in figs else cap_target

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
    """Share spacing across accents, with exceptions for overhanging marks."""
    # Shape ß as two separate letters for identical spacing and rasterization to SS.
    # Keep a two-component fallback for software that ignores OpenType substitutions.
    cmap = font.getBestCmap()
    s, sharp_s = cmap[ord("S")], cmap[ord("ß")]
    addOpenTypeFeaturesFromString(
        font, f"languagesystem DFLT dflt; languagesystem latn dflt; "
              f"feature ccmp {{ sub {sharp_s} by {s} {s}; }} ccmp;",
        tables=["GSUB"],
    )
    width, lsb = font["hmtx"][s]
    offset = width + kerns.get((s, s), 0)
    pen = TTGlyphPen(font.getGlyphSet())
    pen.addComponent(s, (1, 0, 0, 1, 0, 0))
    pen.addComponent(s, (1, 0, 0, 1, offset, 0))
    font["glyf"][sharp_s] = pen.glyph()
    font["glyf"][sharp_s].recalcBounds(font["glyf"])
    font["hmtx"][sharp_s] = (width + offset, lsb)
    groups = ss_build.kerning_groups(font)
    groups[s].append(sharp_s)
    pairs = {(left, right): k for (a, b), k in kerns.items()
             for left in groups[a] for right in groups[b]}
    exceptions = ss_build.spacing_floors(font, pairs, gap_em=0.038)
    classes = {
        (tuple(groups[a]), tuple(groups[b])): (buildValue({"XAdvance": k}), None)
        for (a, b), k in kerns.items()
    }
    tables = ss_build.pair_subtables(font, exceptions)
    tables.append(buildPairPosClassesSubtable(classes, font.getReverseGlyphMap()))
    lk = buildLookup(tables)
    pairs.update(exceptions)
    added = sum(value != 0 for value in pairs.values())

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
    version = "1.100"
    font["head"].fontRevision = float(version)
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
        3: f"{version};SPRS;{ps_name}",
        4: family,
        5: f"Version {version}",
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
    font = TTFont(src_path, recalcTimestamp=False)
    use_capitals(font)

    opts = Options()
    opts.layout_features = []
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

    erode_and_condense_display(font, dx_erode=24.0, dy_erode=16.0, x_scale=0.92)
    harmonize_display_sidebearings(font)
    ss_build.round_exterior_corners(font, radius=34.0)
    draw_capitals_and_digits(font)
    align_display_accents(font)
    ss_build.sync_bearings(font)
    added_kerns = install_display_gpos_kerning(font, compute_full_display_kerns(font))
    set_display_names_and_metrics(font)

    WEB_DIR.mkdir(parents=True, exist_ok=True)
    DESKTOP_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_FONTS_DIR.mkdir(parents=True, exist_ok=True)

    ttf_path = DESKTOP_DIR / "SpearsDisplay-Regular.ttf"
    woff2_path = WEB_DIR / "SpearsDisplay-Regular.woff2"
    font.save(ttf_path)
    wf = TTFont(ttf_path, recalcTimestamp=False)
    wf.flavor = "woff2"
    wf.save(woff2_path)
    (DOCS_FONTS_DIR / "SpearsDisplay-Regular.woff2").write_bytes(woff2_path.read_bytes())

    print(
        f"Spears Display Regular: kern=+{added_kerns} | "
        f"{woff2_path.stat().st_size/1024:.1f} KiB woff2 / {ttf_path.stat().st_size/1024:.1f} KiB ttf"
    )


if __name__ == "__main__":
    main()
