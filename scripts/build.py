#!/usr/bin/env python3
"""
Build Spears Sans (Regular 400, Medium 500, SemiBold 600, Bold 700)
in both WOFF2 (web) and TTF (desktop) formats.

Blends:
- Geist Sans (Vercel, SIL OFL 1.1) for clean Swiss geometry and spacing
- Atkinson Hyperlegible Next (Braille Institute, SIL OFL 1.1) for unambiguous
  look-alike characters (I, l, 1, 0, 6, 9, Q, J, q + tabular digits), optically
  stem-matched via Atkinson's continuous variable weight axis
- Subtle rounded exterior corners and circular dots for warm, tactile polish

Output is licensed under the SIL Open Font License 1.1.
"""

from __future__ import annotations

import copy
import math
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen
from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont
from fontTools.ttLib import woff2 as ft_woff2
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates
from fontTools.varLib.instancer import instantiateVariableFont


class _CLIBrotli:
    MODE_FONT = 2

    @staticmethod
    def compress(data: bytes, mode: int = 2, quality: int = 11, **kwargs) -> bytes:
        brotli_bin = "/opt/homebrew/bin/brotli" if os.path.exists("/opt/homebrew/bin/brotli") else "brotli"
        return subprocess.run(
            [brotli_bin, "-q", str(quality), "-c"],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        ).stdout

    @staticmethod
    def decompress(data: bytes) -> bytes:
        brotli_bin = "/opt/homebrew/bin/brotli" if os.path.exists("/opt/homebrew/bin/brotli") else "brotli"
        return subprocess.run(
            [brotli_bin, "-d", "-c"],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        ).stdout


if not getattr(ft_woff2, "haveBrotli", False):
    ft_woff2.brotli = _CLIBrotli
    ft_woff2.haveBrotli = True


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "sources"
WEB_DIR = ROOT / "fonts" / "web"
DESKTOP_DIR = ROOT / "fonts" / "desktop"

GEIST_URL = "https://github.com/google/fonts/raw/main/ofl/geist/Geist%5Bwght%5D.ttf"
ATKINSON_URL = "https://github.com/google/fonts/raw/main/ofl/atkinsonhyperlegiblenext/AtkinsonHyperlegibleNext%5Bwght%5D.ttf"

CAP_AND_FIG_SWAPS = ["I", "J", "Q", "0", "1", "6", "9"]
ASCENDER_SWAPS = ["l"]
XHEIGHT_SWAPS = ["q"]
TABULAR_DIGIT_SWAPS = {"0": "zero.tf", "1": "one.tf", "6": "six.tf", "9": "nine.tf"}

SUBSET_UNICODES = (
    "U+0020-007E,"
    "U+00A0-00FF,"
    "U+2010-2027,"
    "U+2030-203A,"
    "U+20AC,"
    "U+2122,"
    "U+2190-2199,"
    "U+2212,"
    "U+2248,"
    "U+2260,"
    "U+2264-2265"
)


def ensure_sources() -> tuple[Path, Path]:
    SRC_DIR.mkdir(parents=True, exist_ok=True)
    geist_path = SRC_DIR / "Geist-VF.ttf"
    atk_path = SRC_DIR / "AtkinsonNext-VF.ttf"
    if not geist_path.exists():
        print(f"Downloading Geist Sans -> {geist_path}")
        urllib.request.urlretrieve(GEIST_URL, geist_path)
    if not atk_path.exists():
        print(f"Downloading Atkinson Hyperlegible Next -> {atk_path}")
        urllib.request.urlretrieve(ATKINSON_URL, atk_path)
    return geist_path, atk_path


def measure_H_stem(font: TTFont, y_probe: float) -> float:
    glyf = font["glyf"]
    g = glyf["H"]
    coords, end_pts, _ = g.getCoordinates(glyf)
    xs = []
    start = 0
    for end in end_pts:
        pts = list(coords[start : end + 1])
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= y_probe < y2) or (y2 <= y_probe < y1):
                t = (y_probe - y1) / (y2 - y1)
                xs.append(x1 + t * (x2 - x1))
        start = end + 1
    xs.sort()
    return xs[1] - xs[0]


def find_matching_atkinson_weight(atk_vf: TTFont, target_stem: float, cap_scale: float) -> tuple[float, float]:
    lo, hi = 200.0, 800.0
    for _ in range(18):
        mid = (lo + hi) / 2.0
        inst = instantiateVariableFont(atk_vf, {"wght": mid}, inplace=False)
        stem = measure_H_stem(inst, 140.0) * cap_scale
        if stem < target_stem:
            lo = mid
        else:
            hi = mid
    best_w = (lo + hi) / 2.0
    inst = instantiateVariableFont(atk_vf, {"wght": best_w}, inplace=False)
    return best_w, measure_H_stem(inst, 140.0) * cap_scale


def transplant_glyph(
    src_font: TTFont,
    src_gname: str,
    dst_font: TTFont,
    dst_gname: str,
    scale: float,
    fixed_advance: int | None = None,
    target_lsb: int | None = None,
    target_rsb: int | None = None,
    target_ymin: int | None = None,
    target_ymax: int | None = None,
    optical_shift_x: int = 0,
) -> None:
    src_glyph_set = src_font.getGlyphSet()
    src_adv, _ = src_font["hmtx"][src_gname]

    # First pass: measure raw scaled bounds.
    pen = TTGlyphPen(dst_font.getGlyphSet())
    tpen = TransformPen(pen, (scale, 0, 0, scale, 0, 0))
    src_glyph_set[src_gname].draw(tpen)
    glyph = pen.glyph()
    glyph.recalcBounds(dst_font["glyf"])

    # Compute optional vertical optical alignment (overshoot matching).
    scale_y = scale
    dy = 0.0
    if glyph.numberOfContours != 0:
        cur_h = glyph.yMax - glyph.yMin
        if target_ymin is not None and target_ymax is not None and cur_h > 0:
            scale_y = scale * ((target_ymax - target_ymin) / cur_h)
            dy = target_ymin - (glyph.yMin * (scale_y / scale))
        elif target_ymax is not None:
            dy = target_ymax - glyph.yMax
        elif target_ymin is not None:
            dy = target_ymin - glyph.yMin

    # Re-draw if vertical alignment changed.
    if abs(scale_y - scale) > 1e-6 or abs(dy) > 0.5:
        pen_v = TTGlyphPen(dst_font.getGlyphSet())
        tpen_v = TransformPen(pen_v, (scale, 0, 0, scale_y, 0, dy))
        src_glyph_set[src_gname].draw(tpen_v)
        glyph = pen_v.glyph()
        glyph.recalcBounds(dst_font["glyf"])

    # Compute horizontal placement (sidebearings or tabular centering).
    glyph_w = glyph.xMax - glyph.xMin if glyph.numberOfContours != 0 else 0
    if fixed_advance is not None:
        dx = round((fixed_advance - glyph_w) / 2.0) - glyph.xMin + optical_shift_x
        adv = fixed_advance
    elif target_lsb is not None and target_rsb is not None:
        dx = target_lsb - glyph.xMin
        adv = target_lsb + glyph_w + target_rsb
    else:
        dx = 0
        adv = round(src_adv * scale)

    if dx != 0:
        pen2 = TTGlyphPen(dst_font.getGlyphSet())
        tpen2 = TransformPen(pen2, (scale, 0, 0, scale_y, dx, dy))
        src_glyph_set[src_gname].draw(tpen2)
        glyph = pen2.glyph()
        glyph.recalcBounds(dst_font["glyf"])

    dst_font["glyf"][dst_gname] = glyph
    lsb = glyph.xMin if glyph.numberOfContours != 0 else 0
    dst_font["hmtx"][dst_gname] = (adv, lsb)


def _glyph_metrics(font: TTFont, ch: str) -> tuple[int, int, int, int, int]:
    """Return (lsb, rsb, adv, yMin, yMax) for a character in font."""
    gn = font.getBestCmap()[ord(ch)]
    g = font["glyf"][gn]
    g.recalcBounds(font["glyf"])
    adv, lsb = font["hmtx"][gn]
    rsb = adv - g.xMax
    return lsb, rsb, adv, g.yMin, g.yMax


def refine_gpos_kerning(font: TTFont, swapped_glyphs: set[str], custom_pairs: dict[tuple[str, str], int]) -> tuple[int, int]:
    """Remove stale Geist kerning pairs touching swapped glyphs and add optically calibrated PairPos Format 1 kerns."""
    if "GPOS" not in font:
        return 0, 0
    from fontTools.ttLib.tables import otTables

    gpos = font["GPOS"].table
    glyph_order = set(font.getGlyphOrder())
    removed = 0

    # 1. Strip swapped glyphs from existing kern lookups so stale Geist kerns (e.g. TJ = -120) never fire.
    kern_lookup_indices: set[int] = set()
    if gpos.FeatureList:
        for rec in gpos.FeatureList.FeatureRecord:
            if rec.FeatureTag == "kern":
                kern_lookup_indices.update(rec.Feature.LookupListIndex)

    for lidx in kern_lookup_indices:
        lk = gpos.LookupList.Lookup[lidx]
        for st in lk.SubTable:
            if st.LookupType != 2 and not hasattr(st, "Format"):
                continue
            if st.Format == 1:
                new_cov = []
                new_psets = []
                for g1, pset in zip(st.Coverage.glyphs, st.PairSet):
                    if g1 in swapped_glyphs:
                        removed += len(pset.PairValueRecord)
                        continue
                    kept = [pv for pv in pset.PairValueRecord if pv.SecondGlyph not in swapped_glyphs]
                    removed += len(pset.PairValueRecord) - len(kept)
                    if kept:
                        pset.PairValueRecord = kept
                        pset.PairValueCount = len(kept)
                        new_cov.append(g1)
                        new_psets.append(pset)
                st.Coverage.glyphs = new_cov
                st.PairSet = new_psets
                st.PairSetCount = len(new_psets)
            elif st.Format == 2:
                # Remove swapped glyphs from Coverage (first glyph) and ClassDef2 (second glyph).
                before_cov = len(st.Coverage.glyphs)
                st.Coverage.glyphs = [g for g in st.Coverage.glyphs if g not in swapped_glyphs]
                removed += before_cov - len(st.Coverage.glyphs)
                for g in list(st.ClassDef1.classDefs.keys()):
                    if g in swapped_glyphs:
                        del st.ClassDef1.classDefs[g]
                for g in list(st.ClassDef2.classDefs.keys()):
                    if g in swapped_glyphs:
                        del st.ClassDef2.classDefs[g]
                        removed += 1

    # 2. Build a clean PairPos Format 1 subtable for our optically calibrated pairs.
    by_first: dict[str, list[tuple[str, int]]] = {}
    for (g1, g2), val in custom_pairs.items():
        if val != 0 and g1 in glyph_order and g2 in glyph_order:
            by_first.setdefault(g1, []).append((g2, val))

    if not by_first:
        return removed, 0

    gid_map = font.getReverseGlyphMap()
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

    new_lookup = otTables.Lookup()
    new_lookup.LookupType = 2
    new_lookup.LookupFlag = 0
    new_lookup.SubTable = [st]
    new_lookup.SubTableCount = 1
    new_idx = len(gpos.LookupList.Lookup)
    gpos.LookupList.Lookup.append(new_lookup)
    gpos.LookupList.LookupCount = len(gpos.LookupList.Lookup)

    if gpos.FeatureList:
        for rec in gpos.FeatureList.FeatureRecord:
            if rec.FeatureTag == "kern":
                rec.Feature.LookupListIndex.append(new_idx)
                rec.Feature.LookupCount = len(rec.Feature.LookupListIndex)

    return removed, added


def apply_geist_round_dots(font: TTFont) -> int:
    if "GSUB" not in font:
        return 0
    gsub = font["GSUB"].table
    ss08_map: dict[str, str] = {}
    for rec in gsub.FeatureList.FeatureRecord:
        if rec.FeatureTag == "ss08":
            for lidx in rec.Feature.LookupListIndex:
                lk = gsub.LookupList.Lookup[lidx]
                for st in lk.SubTable:
                    if hasattr(st, "mapping"):
                        ss08_map.update(st.mapping)
    glyf, hmtx = font["glyf"], font["hmtx"]
    count = 0
    for base_name, alt_name in ss08_map.items():
        if base_name in glyf and alt_name in glyf:
            glyf[base_name] = copy.deepcopy(glyf[alt_name])
            hmtx[base_name] = hmtx[alt_name]
            count += 1
    return count


def _lerp(a: tuple[float, float], b: tuple[float, float], t: float) -> tuple[float, float]:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def _quad_eval(p0: tuple[float, float], c: tuple[float, float], p1: tuple[float, float], t: float) -> tuple[float, float]:
    u = 1.0 - t
    return (
        u * u * p0[0] + 2.0 * u * t * c[0] + t * t * p1[0],
        u * u * p0[1] + 2.0 * u * t * c[1] + t * t * p1[1],
    )


def _quad_arc_len(p0: tuple[float, float], c: tuple[float, float], p1: tuple[float, float], t0: float = 0.0, t1: float = 1.0, steps: int = 10) -> float:
    prev = _quad_eval(p0, c, p1, t0)
    total = 0.0
    for k in range(1, steps + 1):
        pt = _quad_eval(p0, c, p1, t0 + (t1 - t0) * (k / steps))
        total += math.hypot(pt[0] - prev[0], pt[1] - prev[1])
        prev = pt
    return total


def _quad_t_for_arc_from_start(p0: tuple[float, float], c: tuple[float, float], p1: tuple[float, float], target: float) -> float:
    lo, hi = 0.0, 1.0
    for _ in range(14):
        mid = (lo + hi) * 0.5
        if _quad_arc_len(p0, c, p1, 0.0, mid, 8) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) * 0.5


def _quad_t_for_arc_from_end(p0: tuple[float, float], c: tuple[float, float], p1: tuple[float, float], target: float) -> float:
    lo, hi = 0.0, 1.0
    for _ in range(14):
        mid = (lo + hi) * 0.5
        if _quad_arc_len(p0, c, p1, mid, 1.0, 8) > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) * 0.5


def _contour_to_segments(pts: list[tuple[float, float]], flgs: list[bool]) -> list[tuple]:
    """Decompose a TrueType contour into explicit ('line', p0, p1) and ('quad', p0, c, p1) segments."""
    n = len(pts)
    if n < 2:
        return []
    # Find first on-curve point (or synthesize midpoint if all points are off-curve).
    first_on = next((i for i, f in enumerate(flgs) if f), None)
    if first_on is None:
        segs = []
        for i in range(n):
            c = pts[i]
            p0 = _lerp(pts[(i - 1) % n], c, 0.5)
            p1 = _lerp(c, pts[(i + 1) % n], 0.5)
            segs.append(("quad", p0, c, p1))
        return segs

    ordered_pts = pts[first_on:] + pts[:first_on]
    ordered_flgs = flgs[first_on:] + flgs[:first_on]
    segs: list[tuple] = []
    cur = ordered_pts[0]
    i = 1
    while i < n:
        if ordered_flgs[i]:
            nxt = ordered_pts[i]
            if math.hypot(nxt[0] - cur[0], nxt[1] - cur[1]) > 1e-3:
                segs.append(("line", cur, nxt))
            cur = nxt
            i += 1
        else:
            c = ordered_pts[i]
            if i + 1 < n and ordered_flgs[i + 1]:
                nxt = ordered_pts[i + 1]
                segs.append(("quad", cur, c, nxt))
                cur = nxt
                i += 2
            elif i + 1 < n:
                mid = _lerp(c, ordered_pts[i + 1], 0.5)
                segs.append(("quad", cur, c, mid))
                cur = mid
                i += 1
            else:
                # Last point is off-curve; closes back to ordered_pts[0]
                segs.append(("quad", cur, c, ordered_pts[0]))
                cur = ordered_pts[0]
                i += 1
    if math.hypot(ordered_pts[0][0] - cur[0], ordered_pts[0][1] - cur[1]) > 1e-3:
        segs.append(("line", cur, ordered_pts[0]))
    return segs


def _seg_len(seg: tuple) -> float:
    if seg[0] == "line":
        return math.hypot(seg[2][0] - seg[1][0], seg[2][1] - seg[1][1])
    return _quad_arc_len(seg[1], seg[2], seg[3])


def _seg_end_vec(seg: tuple) -> tuple[float, float]:
    """Vector pointing backwards from the end of seg along its tangent."""
    if seg[0] == "line":
        return (seg[1][0] - seg[2][0], seg[1][1] - seg[2][1])
    return (seg[2][0] - seg[3][0], seg[2][1] - seg[3][1])


def _seg_start_vec(seg: tuple) -> tuple[float, float]:
    """Vector pointing forwards from the start of seg along its tangent."""
    if seg[0] == "line":
        return (seg[2][0] - seg[1][0], seg[2][1] - seg[1][1])
    return (seg[2][0] - seg[1][0], seg[2][1] - seg[1][1])


def _trim_seg(seg: tuple, d_start: float, d_end: float) -> tuple:
    """Trim d_start from the start and d_end from the end of a line or quad using exact de Casteljau."""
    if seg[0] == "line":
        p0, p1 = seg[1], seg[2]
        L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        if L < 1e-6:
            return seg
        t0 = d_start / L if d_start > 0 else 0.0
        t1 = 1.0 - (d_end / L) if d_end > 0 else 1.0
        return ("line", _lerp(p0, p1, t0), _lerp(p0, p1, t1))

    p0, c, p1 = seg[1], seg[2], seg[3]
    if d_start > 0:
        t = _quad_t_for_arc_from_start(p0, c, p1, d_start)
        q0 = _lerp(p0, c, t)
        q1 = _lerp(c, p1, t)
        p0 = _lerp(q0, q1, t)
        c = q1
    if d_end > 0:
        t = _quad_t_for_arc_from_end(p0, c, p1, d_end)
        q0 = _lerp(p0, c, t)
        q1 = _lerp(c, p1, t)
        p1 = _lerp(q0, q1, t)
        c = q0
    return ("quad", p0, c, p1)


def _intersect_lines(p1: tuple[float, float], v1: tuple[float, float], p2: tuple[float, float], v2: tuple[float, float]) -> tuple[float, float] | None:
    denom = v1[0] * v2[1] - v1[1] * v2[0]
    if abs(denom) < 1e-6:
        return None
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    t = (dx * v2[1] - dy * v2[0]) / denom
    return (p1[0] + t * v1[0], p1[1] + t * v1[1])


def round_exterior_corners(font: TTFont, radius: float) -> int:
    """Round convex exterior corners using true de Casteljau Bézier subdivision and G1-continuous fillets."""
    if radius <= 0:
        return 0
    glyf = font["glyf"]
    rounded = 0
    for gname in font.getGlyphOrder():
        glyph = glyf[gname]
        if glyph.numberOfContours <= 0 or glyph.isComposite():
            continue
        coords, end_pts, flags = glyph.getCoordinates(glyf)
        new_coords: list[tuple[int, int]] = []
        new_flags: list[int] = []
        new_end_pts: list[int] = []
        start = 0
        for end in end_pts:
            pts = [(float(p[0]), float(p[1])) for p in coords[start : end + 1]]
            flgs = [bool(fl & 1) for fl in flags[start : end + 1]]
            segs = _contour_to_segments(pts, flgs)
            m = len(segs)
            if m < 2:
                for p, fl in zip(pts, flgs):
                    new_coords.append((round(p[0]), round(p[1])))
                    new_flags.append(1 if fl else 0)
                new_end_pts.append(len(new_coords) - 1)
                start = end + 1
                continue

            lens = [_seg_len(s) for s in segs]
            # Decide fillet distance d at each vertex i (junction between segs[i-1] and segs[i]).
            d_at = [0.0] * m
            for i in range(m):
                s_in = segs[(i - 1) % m]
                s_out = segs[i]
                l_in, l_out = lens[(i - 1) % m], lens[i]
                if l_in < 8.0 or l_out < 8.0:
                    continue
                vx1, vy1 = _seg_end_vec(s_in)
                vx2, vy2 = _seg_start_vec(s_out)
                lv1, lv2 = math.hypot(vx1, vy1), math.hypot(vx2, vy2)
                if lv1 < 1e-4 or lv2 < 1e-4:
                    continue
                cos_theta = max(-1.0, min(1.0, (vx1 * vx2 + vy1 * vy2) / (lv1 * lv2)))
                cross = vx1 * vy2 - vy1 * vx2
                # Convex exterior corner (not already smooth/tangent-continuous).
                if cross > 0 and cos_theta > -0.82:
                    d = min(radius, l_in * 0.42, l_out * 0.42)
                    if d >= 3.0:
                        d_at[i] = d

            # Trim every segment once using the exact fillet distances at its start and end.
            trimmed = [_trim_seg(segs[i], d_at[i], d_at[(i + 1) % m]) for i in range(m)]

            # Emit trimmed segments + G1-continuous quadratic fillets at rounded corners.
            out_pts: list[tuple[int, int]] = []
            out_flgs: list[int] = []

            def emit_on(pt: tuple[float, float]) -> None:
                ip = (round(pt[0]), round(pt[1]))
                if out_pts and out_flgs[-1] == 1 and out_pts[-1] == ip:
                    return
                out_pts.append(ip)
                out_flgs.append(1)

            def emit_off(pt: tuple[float, float]) -> None:
                out_pts.append((round(pt[0]), round(pt[1])))
                out_flgs.append(0)

            for i in range(m):
                s_prev = trimmed[(i - 1) % m]
                s_curr = trimmed[i]
                if d_at[i] > 0:
                    p_in = s_prev[2] if s_prev[0] == "line" else s_prev[3]
                    p_out = s_curr[1]
                    orig_corner = segs[i][1]
                    # Tangent vectors pointing forward at p_in and backward at p_out.
                    vin = _seg_end_vec(s_prev)
                    t_in = (-vin[0], -vin[1])
                    t_out = _seg_start_vec(s_curr)
                    k = _intersect_lines(p_in, t_in, p_out, t_out)
                    if k is None or math.hypot(k[0] - orig_corner[0], k[1] - orig_corner[1]) > d_at[i] * 1.5:
                        k = orig_corner
                    emit_on(p_in)
                    emit_off(k)
                    emit_on(p_out)
                    rounded += 1
                else:
                    emit_on(s_curr[1])

                if s_curr[0] == "quad":
                    emit_off(s_curr[2])

            # Avoid duplicate closing point if last matches first on-curve point.
            if len(out_pts) > 1 and out_flgs[0] == 1 and out_flgs[-1] == 1 and out_pts[0] == out_pts[-1]:
                out_pts.pop()
                out_flgs.pop()

            new_coords.extend(out_pts)
            new_flags.extend(out_flgs)
            new_end_pts.append(len(new_coords) - 1)
            start = end + 1

        glyph.coordinates = GlyphCoordinates(new_coords)
        glyph.flags = bytearray(new_flags)
        glyph.endPtsOfContours = new_end_pts
        glyph.recalcBounds(glyf)
    return rounded


def set_font_names(font: TTFont, style_name: str, weight_value: int) -> None:
    family = "Spears Sans"
    full_name = f"{family} {style_name}"
    ps_name = f"SpearsSans-{style_name.replace(' ', '')}"
    name_table = font["name"]
    name_table.names = []
    records = {
        0: (
            "Spears Sans (Copyright 2026 Cameron Spears). Based on Geist (Copyright 2023 Vercel Inc.) and "
            "Atkinson Hyperlegible Next (Copyright 2024 Braille Institute of America, Inc.). "
            "Licensed under the SIL Open Font License, Version 1.1."
        ),
        1: family,
        2: style_name if style_name in ("Regular", "Bold", "Italic", "Bold Italic") else "Regular",
        3: f"1.000;SPRS;{ps_name}",
        4: full_name,
        5: "Version 1.000",
        6: ps_name,
        9: "Cameron Spears (blending Vercel Geist & Braille Institute Atkinson Hyperlegible Next)",
        13: "This Font Software is licensed under the SIL Open Font License, Version 1.1.",
        14: "https://openfontlicense.org",
        16: family,
        17: style_name,
    }
    for nid, text in records.items():
        name_table.setName(text, nid, 3, 1, 0x0409)
    font["OS/2"].usWeightClass = weight_value


def build_weight(geist_vf: TTFont, atk_vf: TTFont, weight: int, style: str) -> None:
    geist = instantiateVariableFont(geist_vf, {"wght": weight}, inplace=False)
    atk_ref = instantiateVariableFont(atk_vf, {"wght": 400}, inplace=False)

    cap_scale = (geist["OS/2"].sCapHeight or 710) / (atk_ref["OS/2"].sCapHeight or 668)
    x_scale = (geist["OS/2"].sxHeight or 530) / (atk_ref["OS/2"].sxHeight or 496)

    gl = geist["glyf"][geist.getBestCmap()[ord("l")]]
    gl.recalcBounds(geist["glyf"])
    al = atk_ref["glyf"][atk_ref.getBestCmap()[ord("l")]]
    al.recalcBounds(atk_ref["glyf"])
    asc_scale = gl.yMax / al.yMax

    geist_stem = measure_H_stem(geist, 150.0)
    atk_w, atk_stem = find_matching_atkinson_weight(atk_vf, geist_stem, cap_scale)
    atk = instantiateVariableFont(atk_vf, {"wght": atk_w}, inplace=False)

    # Measure Geist master reference metrics (Walter Tracy H/O & n/o/8 method) for this weight.
    h_lsb, h_rsb, _, _, cap_ymax = _glyph_metrics(geist, "H")
    o_lsb, o_rsb, _, o_ymin, o_ymax = _glyph_metrics(geist, "O")
    n_lsb, _, _, _, _ = _glyph_metrics(geist, "n")
    lo_lsb, lo_rsb, _, _, _ = _glyph_metrics(geist, "o")
    _, _, _, _, p_ymax = _glyph_metrics(geist, "p")
    e8_lsb, e8_rsb, _, _, _ = _glyph_metrics(geist, "8")

    gcmap, acmap = geist.getBestCmap(), atk.getBestCmap()

    # Optical sidebearing & overshoot targets per transplanted glyph (derived from Geist's H/O/n/o/8).
    optical_specs: dict[str, dict] = {
        "I": dict(scale=cap_scale, target_lsb=round(h_lsb * 0.65), target_rsb=round(h_rsb * 0.65), target_ymin=0, target_ymax=cap_ymax),
        "J": dict(scale=cap_scale, target_lsb=round(o_lsb * 0.90), target_rsb=round(h_rsb * 0.85), target_ymin=o_ymin, target_ymax=cap_ymax),
        "Q": dict(scale=cap_scale, target_lsb=o_lsb, target_rsb=12, target_ymax=o_ymax),
        "l": dict(scale=asc_scale, target_lsb=n_lsb, target_rsb=round(lo_rsb * 0.68), target_ymin=0, target_ymax=cap_ymax),
        "q": dict(scale=x_scale, target_lsb=lo_lsb, target_rsb=-16, target_ymax=p_ymax),
        "0": dict(scale=cap_scale, target_lsb=round(e8_lsb * 1.15), target_rsb=round(e8_rsb * 1.15), target_ymin=o_ymin, target_ymax=o_ymax),
        "1": dict(scale=cap_scale, target_lsb=round(e8_lsb * 0.95), target_rsb=round(h_rsb * 1.05), target_ymin=0, target_ymax=cap_ymax),
        "6": dict(scale=cap_scale, target_lsb=round(e8_lsb * 1.15), target_rsb=round(e8_rsb * 1.05), target_ymin=o_ymin, target_ymax=o_ymax),
        "9": dict(scale=cap_scale, target_lsb=round(e8_lsb * 1.05), target_rsb=round(e8_rsb * 1.15), target_ymin=0, target_ymax=o_ymax),
    }

    for ch, spec in optical_specs.items():
        transplant_glyph(atk, acmap[ord(ch)], geist, gcmap[ord(ch)], **spec)

    tab_adv, _ = geist["hmtx"]["zero.tf"]
    tab_specs: dict[str, dict] = {
        "0": dict(target_ymin=o_ymin, target_ymax=o_ymax, optical_shift_x=0),
        "1": dict(target_ymin=0, target_ymax=cap_ymax, optical_shift_x=10),
        "6": dict(target_ymin=o_ymin, target_ymax=o_ymax, optical_shift_x=0),
        "9": dict(target_ymin=0, target_ymax=o_ymax, optical_shift_x=0),
    }
    for ch, tf_gname in TABULAR_DIGIT_SWAPS.items():
        if tf_gname in geist["glyf"]:
            transplant_glyph(atk, acmap[ord(ch)], geist, tf_gname, cap_scale, fixed_advance=tab_adv, **tab_specs[ch])

    # Optically calibrated GPOS kerning for transplanted glyphs (replaces stale Geist kerns).
    def gn(c: str) -> str:
        return gcmap[ord(c)]

    swapped_gnames = {gn(c) for c in optical_specs}
    custom_kerns: dict[tuple[str, str], int] = {}

    def add_kern(lefts: str, rights: str, val: int) -> None:
        for lch in lefts:
            for rch in rights:
                if ord(lch) in gcmap and ord(rch) in gcmap:
                    custom_kerns[(gn(lch), gn(rch))] = val

    # J (top-barred): tuck round lowercase under open lower-left; give A slight tuck; keep T/F/V/W/Y collision-free.
    add_kern("A", "J", -18)
    add_kern("J", "oacegqd", -16)
    add_kern("J", "u", -10)
    add_kern("J", ".,", -30)
    # Q (sweeping tail): give clearance before right punctuation & descenders.
    add_kern("Q", ")]}", 24)
    add_kern("Q", ".,;:", 18)
    add_kern("Q", "j", 20)
    # q (angled foot): prevent collision with descenders & closing punctuation.
    add_kern("q", "pgqyj", 28)
    add_kern("q", "l", 16)
    add_kern("q", ")]}", 24)
    # Proportional figures: harmonize flagged 1 and round 0/6/9 with Geist numerals & punctuation.
    add_kern("1", "1", -14)
    add_kern("1", "069", -10)
    add_kern("069", "1", -8)
    add_kern("1", "7", -14)
    add_kern("7", "1", 8)
    add_kern("1", "4", -10)
    add_kern("4", "1", -8)
    add_kern("7", "06", -16)
    add_kern("7", "9", -10)
    add_kern("1", ".,", -16)
    add_kern("0", ".,", -10)
    add_kern(".,", "0", -10)
    add_kern("9", ".,", -20)

    removed_kerns, added_kerns = refine_gpos_kerning(geist, swapped_gnames, custom_kerns)

    dots = apply_geist_round_dots(geist)
    corner_r = round(geist_stem * 0.17, 1)
    corners = round_exterior_corners(geist, corner_r)
    set_font_names(geist, style, weight)

    opts = Options()
    opts.layout_features = ["kern", "tnum", "pnum", "liga", "frac", "mark", "mkmk"]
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
    subsetter.subset(geist)

    WEB_DIR.mkdir(parents=True, exist_ok=True)
    DESKTOP_DIR.mkdir(parents=True, exist_ok=True)

    stem = f"SpearsSans-{style.replace(' ', '')}"
    ttf_path = DESKTOP_DIR / f"{stem}.ttf"
    woff2_path = WEB_DIR / f"{stem}.woff2"
    geist.save(ttf_path)
    geist.flavor = "woff2"
    geist.save(woff2_path)

    print(
        f"Spears Sans {style:<8} ({weight}): stem={geist_stem:.1f}u <- Atkinson w={atk_w:.1f} ({atk_stem:.1f}u) | "
        f"corner_r={corner_r}u ({corners} corners, {dots} dots) | kern=-{removed_kerns}/+{added_kerns} | tab={tab_adv}u | "
        f"{woff2_path.stat().st_size/1024:.1f} KB woff2 / {ttf_path.stat().st_size/1024:.1f} KB ttf"
    )


def main() -> None:
    geist_path, atk_path = ensure_sources()
    geist_vf = TTFont(geist_path)
    atk_vf = TTFont(atk_path)
    for weight, style in [(400, "Regular"), (500, "Medium"), (600, "SemiBold"), (700, "Bold")]:
        build_weight(geist_vf, atk_vf, weight, style)


if __name__ == "__main__":
    main()
