#!/usr/bin/env python3
"""
Build Spears Sans v2.0:
- 4 upright static weights (Regular 400, Medium 500, SemiBold 600, Bold 700)
- 1 upright Heading Medium (500) for large type
- 4 true italic static weights (Italic, Medium Italic, SemiBold Italic, Bold Italic)
- 2 variable fonts (SpearsSans[wght] + SpearsSans-Italic[wght], continuous 400-700)
in both WOFF2 (web) and TTF (desktop) formats.

Blends:
- Geist Sans & Italic (Vercel, SIL OFL 1.1) for clean Swiss geometry and spacing
- Atkinson Hyperlegible Next & Italic (Braille Institute, SIL OFL 1.1) for unambiguous
  look-alike characters (I, l, 1, 0, 6, 9, Q, J, q + tabular digits), optically
  stem-matched via Atkinson's continuous variable weight axis
- True de Casteljau quadratic-Bezier corner rounding (topology-locked for variable fonts)
- Optical overshoot alignment, Walter Tracy H/O sidebearings, and collision-free GPOS kerning
- Case-sensitive punctuation (`case`) + automatic contextual lifting (`calt`) for 12:30 & 400-700
- Stem-matched UI & macOS keycap symbols (check mark, multiplication X, ⌘, ⇧, ⌥, ⌃, ⏎, ⌫)

Output is licensed under the SIL Open Font License 1.1.
"""

from __future__ import annotations

import copy
import math
import os
import subprocess
import tempfile
import unicodedata
import urllib.request
from pathlib import Path

from fontTools.designspaceLib import AxisDescriptor, DesignSpaceDocument, SourceDescriptor
from fontTools.otlLib.builder import buildLookup, buildPairPosGlyphs, buildValue
from fontTools.pens.basePen import BasePen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen
from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont
from fontTools.ttLib import woff2 as ft_woff2
from fontTools.ttLib.tables import otTables
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates
from fontTools.varLib import build as varlib_build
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
DOCS_FONTS_DIR = ROOT / "docs" / "fonts"

GEIST_URL = "https://github.com/google/fonts/raw/main/ofl/geist/Geist%5Bwght%5D.ttf"
ATKINSON_URL = "https://github.com/google/fonts/raw/main/ofl/atkinsonhyperlegiblenext/AtkinsonHyperlegibleNext%5Bwght%5D.ttf"
GEIST_ITALIC_URL = "https://cdn.jsdelivr.net/npm/geist@1.9.2/dist/fonts/geist-sans/Geist-Italic%5Bwght%5D.ttf"
ATKINSON_ITALIC_URL = "https://github.com/google/fonts/raw/main/ofl/atkinsonhyperlegiblenext/AtkinsonHyperlegibleNext-Italic%5Bwght%5D.ttf"

TABULAR_DIGIT_SWAPS = {"1": "one.tf", "6": "six.tf", "9": "nine.tf"}

ITALIC_ANGLE_DEG = 12.0  # Matches Atkinson Hyperlegible Next Italic (-12.0 deg)
ITALIC_TAN = math.tan(math.radians(ITALIC_ANGLE_DEG))

# Basic Latin + Latin-1 + UI punctuation/arrows/math + macOS keycap & status symbols
SUBSET_UNICODES = (
    "U+0020-007E,"
    "U+00A0-00FF,"
    "U+2010-2027,"
    "U+2030-203A,"
    "U+20AC,"
    "U+2122,"
    "U+2190-2199,"
    "U+21E7,"
    "U+2212,"
    "U+2248,"
    "U+2260,"
    "U+2264-2265,"
    "U+2303,"
    "U+2318,"
    "U+2325,"
    "U+232B,"
    "U+23CE,"
    "U+2713,"
    "U+2715"
)


def ensure_sources() -> tuple[Path, Path, Path, Path]:
    SRC_DIR.mkdir(parents=True, exist_ok=True)
    geist_path = SRC_DIR / "Geist-VF.ttf"
    geist_it_path = SRC_DIR / "Geist-Italic-VF.ttf"
    atk_path = SRC_DIR / "AtkinsonNext-VF.ttf"
    atk_it_path = SRC_DIR / "AtkinsonNext-Italic-VF.ttf"
    for path, url, label in [
        (geist_path, GEIST_URL, "Geist Sans"),
        (geist_it_path, GEIST_ITALIC_URL, "Geist Sans Italic"),
        (atk_path, ATKINSON_URL, "Atkinson Hyperlegible Next"),
        (atk_it_path, ATKINSON_ITALIC_URL, "Atkinson Hyperlegible Next Italic"),
    ]:
        if not path.exists():
            print(f"Downloading {label} -> {path}")
            urllib.request.urlretrieve(url, path)
    return geist_path, geist_it_path, atk_path, atk_it_path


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


# Where each borrowed letter's weight is measured: a horizontal cut at this share of cap or x-height, through
# the first (0) or last (-1) stroke it crosses. Straight letters are cut through a stem, round ones through the
# side of the bowl. Each borrowed letter is then solved to the stroke of the Geist letter it replaces, at every
# weight and in both styles. (One H-based match left l, q, 1, 0, 6 and 9 5 to 14% too light.)
STROKE_PROBES: dict[str, tuple[str, float, int]] = {
    "I": ("cap", 0.5, 0), "J": ("cap", 0.6, -1), "Q": ("cap", 0.5, 0), "l": ("cap", 0.6, 0), "q": ("x", 0.5, -1),
    "1": ("cap", 0.3, 0), "6": ("cap", 0.28, 0), "9": ("cap", 0.72, -1),
}


class _SegmentPen(BasePen):
    """Flattens an outline into straight segments, for measuring strokes."""

    def __init__(self, glyph_set) -> None:
        super().__init__(glyph_set)
        self.segs: list[tuple[tuple[float, float], tuple[float, float]]] = []
        self.cur = self.start = (0.0, 0.0)

    def _moveTo(self, p) -> None:
        self.cur = self.start = p

    def _lineTo(self, p) -> None:
        self.segs.append((self.cur, p))
        self.cur = p

    def _qCurveToOne(self, c, p) -> None:
        a = self.cur
        for i in range(1, 17):
            t = i / 16
            self._lineTo(((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * c[0] + t * t * p[0], (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * c[1] + t * t * p[1]))

    def _closePath(self) -> None:
        if self.cur != self.start:
            self._lineTo(self.start)


def stroke_width(font: TTFont, ch: str, glyph_set=None) -> float:
    """Width of the probed stroke of `ch` (see STROKE_PROBES), in the font's own units."""
    ref, frac, which = STROKE_PROBES[ch]
    y = (font["OS/2"].sCapHeight if ref == "cap" else font["OS/2"].sxHeight) * frac
    glyph_set = glyph_set or font.getGlyphSet()
    pen = _SegmentPen(glyph_set)
    glyph_set[font.getBestCmap()[ord(ch)]].draw(pen)
    xs = sorted(x1 + (y - y1) / (y2 - y1) * (x2 - x1) for (x1, y1), (x2, y2) in pen.segs if (y1 <= y < y2) or (y2 <= y < y1))
    return xs[1] - xs[0] if which == 0 else xs[-1] - xs[-2]


def solve_atkinson_weight(atk_vf: TTFont, ch: str, target: float, scale: float) -> float:
    """The Atkinson weight whose `ch` stroke, scaled into Spears units, equals `target`."""
    lo, hi = 200.0, 800.0
    for _ in range(18):
        mid = (lo + hi) / 2.0
        if stroke_width(atk_vf, ch, atk_vf.getGlyphSet(location={"wght": mid})) * scale < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def _glyph_metrics(font: TTFont, ch: str) -> tuple[int, int, int, int, int]:
    """Return (lsb, rsb, adv, yMin, yMax) for a character in font."""
    gn = font.getBestCmap()[ord(ch)]
    g = font["glyf"][gn]
    g.recalcBounds(font["glyf"])
    adv, lsb = font["hmtx"][gn]
    rsb = adv - g.xMax
    return lsb, rsb, adv, g.yMin, g.yMax


def shear_glyphs(font: TTFont, tan_a: float, pivot_y: float) -> None:
    """Shear every glyph by tan_a around pivot_y. Italics are stood upright (-tan) at the start of a build and
    slanted back (+tan) at the end, so every step in between works exactly as it does for the upright font."""
    glyf = font["glyf"]
    for gname in font.getGlyphOrder():
        g = glyf[gname]
        if g.isComposite():
            for comp in g.components:
                comp.x = round(comp.x + comp.y * tan_a)
            continue
        if g.numberOfContours <= 0:
            continue
        coords, _, _ = g.getCoordinates(glyf)
        g.coordinates = GlyphCoordinates([(round(x + (y - pivot_y) * tan_a), y) for x, y in coords])
        g.recalcBounds(glyf)
        font["hmtx"][gname] = (font["hmtx"][gname][0], g.xMin)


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
    target_descender: int | None = None,
) -> None:
    src_glyph_set = src_font.getGlyphSet()
    src_adv, _ = src_font["hmtx"][src_gname]

    pen = TTGlyphPen(dst_font.getGlyphSet())
    tpen = TransformPen(pen, (scale, 0, 0, scale, 0, 0))
    src_glyph_set[src_gname].draw(tpen)
    glyph = pen.glyph()
    glyph.recalcBounds(dst_font["glyf"])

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

    if abs(scale_y - scale) > 1e-6 or abs(dy) > 0.5:
        pen_v = TTGlyphPen(dst_font.getGlyphSet())
        tpen_v = TransformPen(pen_v, (scale, 0, 0, scale_y, 0, dy))
        src_glyph_set[src_gname].draw(tpen_v)
        glyph = pen_v.glyph()
        glyph.recalcBounds(dst_font["glyf"])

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

    if target_descender is not None and glyph.numberOfContours > 0 and glyph.yMin < 0:
        # Only the part below the baseline moves, so the tail ends where the native descenders do.
        k = target_descender / glyph.yMin
        glyph.coordinates = GlyphCoordinates([(x, round(y * k) if y < 0 else y) for x, y in glyph.coordinates])
        glyph.recalcBounds(dst_font["glyf"])

    dst_font["glyf"][dst_gname] = glyph
    lsb = glyph.xMin if glyph.numberOfContours != 0 else 0
    dst_font["hmtx"][dst_gname] = (adv, lsb)


def substitutions(font: TTFont, tag: str) -> dict[str, str | list[str]]:
    """Read substitutions by feature tag, even after subsetting strips glyph names."""
    if "GSUB" not in font:
        return {}
    gsub = font["GSUB"].table
    mapping = {}
    for rec in gsub.FeatureList.FeatureRecord:
        if rec.FeatureTag == tag:
            for lidx in rec.Feature.LookupListIndex:
                for st in gsub.LookupList.Lookup[lidx].SubTable:
                    mapping.update(getattr(st, "mapping", {}))
    return mapping


def apply_geist_round_dots(font: TTFont) -> int:
    glyf, hmtx = font["glyf"], font["hmtx"]
    count = 0
    for base_name, alt_name in substitutions(font, "ss08").items():
        if base_name in glyf and alt_name in glyf:
            glyf[base_name] = copy.deepcopy(glyf[alt_name])
            hmtx[base_name] = hmtx[alt_name]
            count += 1
    return count


def align_tabular_digits(font: TTFont, width: int, italic: bool) -> None:
    """Keep every figure in the same cell. Some Geist italics have wider cells."""
    cmap, glyf, hmtx = font.getBestCmap(), font["glyf"], font["hmtx"]
    figures = substitutions(font, "tnum")
    # At 700 the upright 8 fills 596 of 636 units. Two 8s touch at -0.04em.
    # Composite scale must be identical in all the variable font's masters.
    if not italic:
        eight = glyf[figures[cmap[ord("8")]]].components[0]
        scale = 588 / 596
        eight.transform = [[scale, 0], [0, 1]]
        eight.x = round(eight.x * scale + width * (1 - scale) / 2)
    for ch in "0123456789":
        name = figures[cmap[ord(ch)]]
        advance, lsb = hmtx[name]
        if advance == width:
            continue
        dx = round((width - advance) / 2)
        glyph = glyf[name]
        if glyph.isComposite():
            for component in glyph.components:
                component.x += dx
        else:
            glyph.coordinates.translate((dx, 0))
        hmtx[name] = (width, lsb + dx)


# ---------------------------------------------------------------------------
# Stem-matched UI & macOS keycap symbols (identical point topology across weights)
# ---------------------------------------------------------------------------

def _stroke_polyline(
    pts: list[tuple[float, float]],
    half_w: float,
    closed: bool = False,
) -> list[tuple[int, int]]:
    """Build a clean clockwise polygon outlining an open or closed polyline of width 2*half_w."""
    n = len(pts)
    if closed:
        # Outer offset + inner offset returned as two contours by caller; here open only.
        raise ValueError("Use _closed_rect_ring for closed loops")
    # Compute unit normals for each segment.
    seg_n: list[tuple[float, float]] = []
    for i in range(n - 1):
        dx = pts[i + 1][0] - pts[i][0]
        dy = pts[i + 1][1] - pts[i][1]
        L = math.hypot(dx, dy)
        seg_n.append((-dy / L, dx / L))  # left normal

    left_side: list[tuple[float, float]] = []
    right_side: list[tuple[float, float]] = []
    for i in range(n):
        if i == 0:
            nx, ny = seg_n[0]
            left_side.append((pts[0][0] + nx * half_w, pts[0][1] + ny * half_w))
            right_side.append((pts[0][0] - nx * half_w, pts[0][1] - ny * half_w))
        elif i == n - 1:
            nx, ny = seg_n[-1]
            left_side.append((pts[-1][0] + nx * half_w, pts[-1][1] + ny * half_w))
            right_side.append((pts[-1][0] - nx * half_w, pts[-1][1] - ny * half_w))
        else:
            n1x, n1y = seg_n[i - 1]
            n2x, n2y = seg_n[i]
            bx, by = n1x + n2x, n1y + n2y
            bl = math.hypot(bx, by)
            if bl < 1e-4:
                mx, my = n1x * half_w, n1y * half_w
            else:
                bx, by = bx / bl, by / bl
                dot = max(0.35, bx * n1x + by * n1y)
                scale = half_w / dot
                mx, my = bx * scale, by * scale
            left_side.append((pts[i][0] + mx, pts[i][1] + my))
            right_side.append((pts[i][0] - mx, pts[i][1] - my))
    poly = left_side + list(reversed(right_side))
    # Ensure clockwise winding (negative signed area in Y-up).
    area = sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly)))
    if area > 0:
        poly.reverse()
    return [(round(x), round(y)) for x, y in poly]


def _rect_cw(x0: float, y0: float, x1: float, y1: float) -> list[tuple[int, int]]:
    return [(round(x0), round(y0)), (round(x0), round(y1)), (round(x1), round(y1)), (round(x1), round(y0))]


def _rect_ccw(x0: float, y0: float, x1: float, y1: float) -> list[tuple[int, int]]:
    return [(round(x0), round(y0)), (round(x1), round(y0)), (round(x1), round(y1)), (round(x0), round(y1))]


def _contours_to_glyph(contours: list[list[tuple[int, int]]]) -> object:
    pen = TTGlyphPen(None)
    for contour in contours:
        pen.moveTo(contour[0])
        for p in contour[1:]:
            pen.lineTo(p)
        pen.closePath()
    return pen.glyph()


def _arc_quad_segments(cx: float, cy: float, r: float, start_deg: float, sweep_deg: float, n_segs: int = 6) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Return list of (off_curve, end_on_curve) pairs approximating a circular arc of `sweep_deg`."""
    step = math.radians(sweep_deg) / n_segs
    start = math.radians(start_deg)
    ro = r / math.cos(step * 0.5)
    segs: list[tuple[tuple[float, float], tuple[float, float]]] = []
    for k in range(n_segs):
        a0 = start + k * step
        am = a0 + step * 0.5
        a1 = a0 + step
        off = (cx + ro * math.cos(am), cy + ro * math.sin(am))
        end = (cx + r * math.cos(a1), cy + r * math.sin(a1))
        segs.append((off, end))
    return segs


def _cmd_glyph_contours(cx: float, cy: float, a: float, loop_r: float, stroke: float) -> object:
    """
    Exact ISO 9995-7 / Bowen-knot Command symbol (⌘, U+2318) with ZERO overlapping contours:
    - 1 continuous CW outer silhouette tracing all four 270° corner loops and recessed sides
    - 1 CCW central square hole
    - 4 CCW 270°-arc + 90°-corner inner loop holes
    100% topology-locked across all weights for Variable Font interpolation.
    """
    pen = TTGlyphPen(None)
    hs = stroke * 0.5
    c = a + loop_r  # center offset of each corner loop: (±c, ±c)
    r_out = loop_r + hs
    r_in = max(24.0, loop_r - hs)

    def xform(pt: tuple[float, float]) -> tuple[int, int]:
        x, y = pt
        return (round(x), round(y))

    # 1. Single continuous CW outer silhouette (Y-up: CW arc has negative sweep -270°).
    # Horizontal bars are 0.88x vertical thickness to compensate for the horizontal-vertical optical illusion.
    hs_v = hs
    hs_h = hs * 0.88
    pen.moveTo(xform((cx - a + hs_v, cy + a + hs_h)))
    pen.lineTo(xform((cx + a - hs_v, cy + a + hs_h)))
    pen.lineTo(xform((cx + a - hs_v, cy + c)))
    for off, end in _arc_quad_segments(cx + c, cy + c, r_out, 180.0, -270.0, 6):
        pen.qCurveTo(xform(off), xform(end))
    pen.lineTo(xform((cx + a + hs_v, cy + a - hs_h)))
    pen.lineTo(xform((cx + a + hs_v, cy - a + hs_h)))
    pen.lineTo(xform((cx + c, cy - a + hs_h)))
    for off, end in _arc_quad_segments(cx + c, cy - c, r_out, 90.0, -270.0, 6):
        pen.qCurveTo(xform(off), xform(end))
    pen.lineTo(xform((cx + a - hs_v, cy - a - hs_h)))
    pen.lineTo(xform((cx - a + hs_v, cy - a - hs_h)))
    pen.lineTo(xform((cx - a + hs_v, cy - c)))
    for off, end in _arc_quad_segments(cx - c, cy - c, r_out, 0.0, -270.0, 6):
        pen.qCurveTo(xform(off), xform(end))
    pen.lineTo(xform((cx - a - hs_v, cy - a + hs_h)))
    pen.lineTo(xform((cx - a - hs_v, cy + a - hs_h)))
    pen.lineTo(xform((cx - c, cy + a - hs_h)))
    for off, end in _arc_quad_segments(cx - c, cy + c, r_out, -90.0, -270.0, 6):
        pen.qCurveTo(xform(off), xform(end))
    pen.closePath()

    # 2. Central square hole (CCW in Y-up)
    pen.moveTo(xform((cx - a + hs_v, cy - a + hs_h)))
    pen.lineTo(xform((cx + a - hs_v, cy - a + hs_h)))
    pen.lineTo(xform((cx + a - hs_v, cy + a - hs_h)))
    pen.lineTo(xform((cx - a + hs_v, cy + a - hs_h)))
    pen.closePath()

    # 3. Four corner-loop holes (CCW in Y-up: positive +270° sweep + inner 90° corner)
    holes = [
        (cx + c, cy + c, -90.0, (cx + a + hs_v, cy + a + hs_h)),
        (cx - c, cy + c, 0.0,   (cx - a - hs_v, cy + a + hs_h)),
        (cx - c, cy - c, 90.0,  (cx - a - hs_v, cy - a - hs_h)),
        (cx + c, cy - c, 180.0, (cx + a + hs_v, cy - a - hs_h)),
    ]
    for lcx, lcy, sdeg, corner in holes:
        srad = math.radians(sdeg)
        p0 = (lcx + r_in * math.cos(srad), lcy + r_in * math.sin(srad))
        pen.moveTo(xform(p0))
        for off, end in _arc_quad_segments(lcx, lcy, r_in, sdeg, 270.0, 6):
            pen.qCurveTo(xform(off), xform(end))
        pen.lineTo(xform(corner))
        pen.closePath()

    return pen.glyph()


def add_ui_symbols(font: TTFont, stem: float) -> int:
    """Add stem-matched UI & macOS shortcut symbols (check mark, multiplication X, ⌘, ⌥, ⌃, ⏎, ⌫) built to ISO 9995-7 geometry."""
    hw = max(25.0, min(stem * 0.42, 54.0))  # half stroke width, optically matched to cap stems
    cap = float(font["OS/2"].sCapHeight or 710)
    mid_y = cap * 0.5  # 355u

    symbols: dict[int, tuple[str, int, list[list[tuple[int, int]]]]] = {}

    # U+2713 CHECK MARK — balanced Swiss checkmark centered on cap mid
    symbols[0x2713] = (
        "uni2713",
        780,
        [_stroke_polyline([(115, 345), (305, 130), (665, 610)], hw)],
    )

    # U+2715 MULTIPLICATION X — crisp symmetrical cross centered on cap mid
    symbols[0x2715] = (
        "uni2715",
        720,
        [
            _stroke_polyline([(140, 135), (580, 575)], hw),
            _stroke_polyline([(140, 575), (580, 135)], hw),
        ],
    )

    # U+2303 UP ARROWHEAD / CONTROL (⌃) — crisp macOS Control caret, optically centered high
    symbols[0x2303] = (
        "uni2303",
        680,
        [_stroke_polyline([(125, 295), (340, 600), (555, 295)], hw)],
    )

    # U+2325 OPTION KEY (⌥) — ISO 9995-7 split-track proportions
    symbols[0x2325] = (
        "uni2325",
        860,
        [
            _stroke_polyline([(85, 580), (275, 580), (535, 130), (775, 130)], hw),
            _stroke_polyline([(490, 580), (775, 580)], hw),
        ],
    )

    # U+23CE RETURN SYMBOL (⏎) — ISO 9995-7 carriage return arrow
    symbols[0x23CE] = (
        "uni23CE",
        860,
        [
            _stroke_polyline([(715, 595), (715, 260), (175, 260)], hw),
            _stroke_polyline([(345, 430), (165, 260), (345, 90)], hw),
        ],
    )

    # U+232B ERASE TO THE LEFT / DELETE (⌫) — ISO 9995-7 keycap outline with clean centered ×
    w_del = 940
    outer_del = [(85, mid_y), (285, 605), (855, 605), (855, 105), (285, 105)]
    t_del = min(hw * 1.55, 72.0)
    inner_del = [
        (85 + t_del * 1.38, mid_y),
        (285 + t_del * 0.42, 105 + t_del),
        (855 - t_del, 105 + t_del),
        (855 - t_del, 605 - t_del),
        (285 + t_del * 0.42, 605 - t_del),
    ]
    symbols[0x232B] = (
        "uni232B",
        w_del,
        [
            [(round(x), round(y)) for x, y in outer_del],
            [(round(x), round(y)) for x, y in inner_del],
            _stroke_polyline([(440, 235), (670, 475)], min(hw * 0.78, 38.0)),
            _stroke_polyline([(440, 475), (670, 235)], min(hw * 0.78, 38.0)),
        ],
    )

    glyph_order = list(font.getGlyphOrder())
    glyf = font["glyf"]
    hmtx = font["hmtx"]
    added = 0
    for cp, (gname, adv, contours) in symbols.items():
        if gname not in glyph_order:
            glyph_order.append(gname)
        g = _contours_to_glyph(contours)
        glyf[gname] = g
        g.recalcBounds(glyf)
        hmtx[gname] = (adv, g.xMin)
        for subtable in font["cmap"].tables:
            if subtable.isUnicode():
                subtable.cmap[cp] = gname
        added += 1

    # U+2318 COMMAND (⌘) — exact non-overlapping Bowen knot, ~640u tall centered on cap mid
    cmd_name = "uni2318"
    cmd_adv = 860
    cmd_stroke = max(56.0, min(stem * 0.78, 96.0))
    if cmd_name not in glyph_order:
        glyph_order.append(cmd_name)
    cmd_g = _cmd_glyph_contours(cx=430.0, cy=mid_y, a=96.0, loop_r=96.0, stroke=cmd_stroke)
    glyf[cmd_name] = cmd_g
    cmd_g.recalcBounds(glyf)
    hmtx[cmd_name] = (cmd_adv, cmd_g.xMin)
    for subtable in font["cmap"].tables:
        if subtable.isUnicode():
            subtable.cmap[0x2318] = cmd_name
    added += 1

    font.setGlyphOrder(glyph_order)
    return added


def align_operators_and_quotes(font: TTFont) -> int:
    """
    Foundry optical alignment pass (Inter / SF Pro / Karen Cheng rules):
    1. Center math & comparison operators (+, −, =, ×, ±, ≈, ≠, <, >, ≤, ≥) on the optical
       figure axis (capHeight/2 - 10u = 345u) so `+$10,096.21`, `2×4`, and `1 + 2 = 3` align.
    2. Align closing smart quotes (’, ”) to the exact top line of opening smart quotes (‘, “).
    3. Fix `¥` negative sidebearings (-6/-6 -> +32/+32) so `¥1,000` never crowds `1`.
    """
    cmap = font.getBestCmap()
    glyf = font["glyf"]
    hmtx = font["hmtx"]
    cap = float(font["OS/2"].sCapHeight or 710)
    target_op_mid = cap * 0.5 - 10.0  # 345u: 10u optical gravity below mathematical cap center
    adjusted = 0

    def shift_glyph(gname: str, dx: int, dy: int, new_adv: int | None = None) -> None:
        g = glyf[gname]
        if g.isComposite():
            for comp in g.components:
                if hasattr(comp, "x"):
                    comp.x += dx
                if hasattr(comp, "y"):
                    comp.y += dy
        elif g.numberOfContours > 0:
            coords, _, _ = g.getCoordinates(glyf)
            g.coordinates = GlyphCoordinates([(x + dx, y + dy) for x, y in coords])
        g.recalcBounds(glyf)
        adv, lsb = hmtx[gname]
        hmtx[gname] = (new_adv if new_adv is not None else adv, lsb + dx)

    # 1. Center math & comparison operators on optical figure axis.
    for ch in ["+", "\u2212", "=", "\u00D7", "\u00B1", "\u2248", "\u2260", "<", ">", "\u2264", "\u2265"]:
        cp = ord(ch)
        if cp not in cmap:
            continue
        gn = cmap[cp]
        g = glyf[gn]
        if g.numberOfContours == 0:
            continue
        g.recalcBounds(glyf)
        cur_mid = (g.yMin + g.yMax) * 0.5
        dy = round(target_op_mid - cur_mid)
        if abs(dy) >= 4:
            shift_glyph(gn, 0, dy)
            adjusted += 1

    # 2. Match closing smart quotes (’, ”) top line to opening smart quotes (‘, “).
    for open_ch, close_ch in [("\u2018", "\u2019"), ("\u201C", "\u201D")]:
        if ord(open_ch) in cmap and ord(close_ch) in cmap:
            g_open = glyf[cmap[ord(open_ch)]]
            g_close = glyf[cmap[ord(close_ch)]]
            g_open.recalcBounds(glyf)
            g_close.recalcBounds(glyf)
            dy = g_open.yMax - g_close.yMax
            if abs(dy) >= 4:
                shift_glyph(cmap[ord(close_ch)], 0, dy)
                adjusted += 1

    # 3. Give `¥` clean positive sidebearings (matching $, €, £ rhythm).
    if ord("\u00A5") in cmap:
        gn = cmap[ord("\u00A5")]
        g = glyf[gn]
        g.recalcBounds(glyf)
        adv, lsb = hmtx[gn]
        if lsb < 24:
            target_sb = 32
            dx = target_sb - g.xMin
            new_adv = target_sb + (g.xMax - g.xMin) + target_sb
            shift_glyph(gn, dx, 0, new_adv=new_adv)
            adjusted += 1

    return adjusted


# ---------------------------------------------------------------------------
# Case-sensitive punctuation (`case`) + automatic contextual lifting (`calt`)
# ---------------------------------------------------------------------------

def add_case_and_calt(font: TTFont) -> int:
    """
    Create cap-height-centered `.case` punctuation (supporting BOTH simple & composite glyphs
    like Geist's round-dot `colon`!) and wire both `case` and automatic `calt` GSUB features:
    - 12:30, 09:45:00, HEADROOM: LIVE -> raised, tightened `colon.case`
    - 400-700, 2026–2027, HEADROOM - LIVE -> raised dashes
    - HEADROOM · SETTINGS, 400 · 86u -> raised interpunct/bullet
    - (100%), [2026–2027], (ALL CAPS) -> raised brackets & parentheses
    """
    if "GSUB" not in font:
        return 0
    cap_mid = (font["OS/2"].sCapHeight or 710) * 0.5  # 355u
    cmap = font.getBestCmap()
    glyf = font["glyf"]
    hmtx = font["hmtx"]
    glyph_order = list(font.getGlyphOrder())

    # Punctuation to lift to cap center (with slight optical gravity on colon: cap_mid - 5u = 350u).
    target_chars = [":", "-", "\u2013", "\u2014", "(", ")", "[", "]", "{", "}", "\u00B7", "\u2022"]
    case_map: dict[str, str] = {}
    for ch in target_chars:
        cp = ord(ch)
        if cp not in cmap:
            continue
        base_gn = cmap[cp]
        case_gn = f"{base_gn}.case"
        src = glyf[base_gn]
        if src.numberOfContours == 0:
            continue
        src.recalcBounds(glyf)
        cur_mid = (src.yMin + src.yMax) * 0.5
        goal_mid = (cap_mid - 5.0) if ch == ":" else cap_mid
        dy = round(goal_mid - cur_mid)
        if abs(dy) < 15:
            continue

        cloned = copy.deepcopy(src)
        adv, lsb = hmtx[base_gn]
        dx = 0
        new_adv = adv

        if ch == ":" and cloned.isComposite() and len(cloned.components) == 2:
            # Clock/UI colon (SF Pro / Inter style): bring the two dots closer around optical cap center
            # (~280u center-to-center instead of Geist's wide 372u x-height spread) and keep generous
            # symmetric sidebearings (~88u) so `12:30` and `14:00` breathe cleanly even in `tnum`.
            comps = sorted(cloned.components, key=lambda c: getattr(c, "y", 0))
            low_c, high_c = comps[0], comps[1]
            cur_span = getattr(high_c, "y", 0) - getattr(low_c, "y", 0)
            target_span = round(cur_span * 0.76)  # ~282u
            pull = round((cur_span - target_span) * 0.5)
            pad = max(0, 88 - lsb)
            dx = pad
            new_adv = adv + 2 * pad
            low_c.x = getattr(low_c, "x", 0) + dx
            high_c.x = getattr(high_c, "x", 0) + dx
            low_c.y = getattr(low_c, "y", 0) + dy + pull
            high_c.y = getattr(high_c, "y", 0) + dy - pull
        elif cloned.isComposite():
            for comp in cloned.components:
                if hasattr(comp, "x"):
                    comp.x += dx
                if hasattr(comp, "y"):
                    comp.y += dy
        else:
            coords, _, _ = cloned.getCoordinates(glyf)
            cloned.coordinates = GlyphCoordinates([(x + dx, y + dy) for x, y in coords])
        cloned.recalcBounds(glyf)
        if case_gn not in glyph_order:
            glyph_order.append(case_gn)
        glyf[case_gn] = cloned
        hmtx[case_gn] = (new_adv, lsb + dx)
        case_map[base_gn] = case_gn

    if not case_map:
        return 0

    font.setGlyphOrder(glyph_order)
    gsub = font["GSUB"].table
    gid_map = font.getReverseGlyphMap()

    def add_lookup(lk: otTables.Lookup) -> int:
        idx = len(gsub.LookupList.Lookup)
        gsub.LookupList.Lookup.append(lk)
        gsub.LookupList.LookupCount = len(gsub.LookupList.Lookup)
        return idx

    # 1. SingleSubst lookup: base punctuation -> .case punctuation
    ss = otTables.SingleSubst()
    ss.mapping = dict(case_map)
    lk_case = otTables.Lookup()
    lk_case.LookupType = 1
    lk_case.LookupFlag = 0
    lk_case.SubTable = [ss]
    lk_case.SubTableCount = 1
    case_lidx = add_lookup(lk_case)

    wired_case = False
    for rec in gsub.FeatureList.FeatureRecord:
        if rec.FeatureTag == "case":
            rec.Feature.LookupListIndex.append(case_lidx)
            rec.Feature.LookupCount = len(rec.Feature.LookupListIndex)
            wired_case = True
    if not wired_case:
        frec = otTables.FeatureRecord()
        frec.FeatureTag = "case"
        frec.Feature = otTables.Feature()
        frec.Feature.FeatureParams = None
        frec.Feature.LookupListIndex = [case_lidx]
        frec.Feature.LookupCount = 1
        fidx = len(gsub.FeatureList.FeatureRecord)
        gsub.FeatureList.FeatureRecord.append(frec)
        gsub.FeatureList.FeatureCount = len(gsub.FeatureList.FeatureRecord)
        for srec in gsub.ScriptList.ScriptRecord:
            if srec.Script.DefaultLangSys:
                srec.Script.DefaultLangSys.FeatureIndex.append(fidx)
                srec.Script.DefaultLangSys.FeatureCount = len(srec.Script.DefaultLangSys.FeatureIndex)

    # 2. Automatic `calt` (Chaining Contextual Subst Format 3) — ON BY DEFAULT in browsers & macOS!
    # Read real `tnum` target glyph names directly from GSUB so calt fires identically with tnum ON or OFF!
    digits = [cmap[ord(c)] for c in "0123456789" if ord(c) in cmap]
    digits.extend(substitutions(font, "tnum").values())
    uppers = [gn for cp, gn in cmap.items() if cp <= 255 and chr(cp).isupper()]
    space_g = [cmap[ord(" ")]] if ord(" ") in cmap else []
    close_triggers = sorted(set(digits + uppers + [cmap[ord(c)] for c in "%$€£¥" if ord(c) in cmap]), key=lambda g: gid_map[g])
    digits_and_uppers = sorted(set(digits + uppers), key=lambda g: gid_map[g])
    digits_sorted = sorted(set(digits), key=lambda g: gid_map[g])
    uppers_sorted = sorted(set(uppers), key=lambda g: gid_map[g])

    def make_cov(glyphs: list[str]) -> otTables.Coverage:
        c = otTables.Coverage()
        c.glyphs = sorted(set(glyphs), key=lambda g: gid_map[g])
        return c

    def make_chain_rule(back_list: list[list[str]], inp: list[str], look_list: list[list[str]], sub_lidx: int) -> otTables.ChainContextSubst:
        st = otTables.ChainContextSubst()
        st.Format = 3
        st.BacktrackCoverage = [make_cov(g) for g in back_list]
        st.BacktrackGlyphCount = len(back_list)
        st.InputCoverage = [make_cov(inp)]
        st.InputGlyphCount = 1
        st.LookAheadCoverage = [make_cov(g) for g in look_list]
        st.LookAheadGlyphCount = len(look_list)
        slr = otTables.SubstLookupRecord()
        slr.SequenceIndex = 0
        slr.LookupListIndex = sub_lidx
        st.SubstLookupRecord = [slr]
        st.SubstCount = 1
        return st

    calt_subtables = []
    # (a) Colon in timestamps (12:30, 09:45:00) and all-caps headers (HEADROOM: LIVE, A:B)
    if cmap.get(ord(":")) in case_map:
        col = [cmap[ord(":")]]
        calt_subtables.append(make_chain_rule([digits_sorted], col, [digits_sorted], case_lidx))
        calt_subtables.append(make_chain_rule([uppers_sorted], col, [uppers_sorted], case_lidx))
        if space_g:
            calt_subtables.append(make_chain_rule([uppers_sorted], col, [space_g, uppers_sorted], case_lidx))

    # (b) Dashes between digits/uppercase (400-700, 2026–2027, HEADROOM - LIVE)
    dash_gns = [cmap[ord(c)] for c in ("-", "\u2013", "\u2014") if ord(c) in cmap and cmap[ord(c)] in case_map]
    if dash_gns:
        calt_subtables.append(make_chain_rule([digits_and_uppers], dash_gns, [digits_and_uppers], case_lidx))
        if space_g:
            calt_subtables.append(make_chain_rule([space_g, digits_and_uppers], dash_gns, [space_g, digits_and_uppers], case_lidx))

    # (c) Interpunct & bullet between uppercase/digits (HEADROOM · SETTINGS, 400 · 86u)
    dot_gns = [cmap[ord(c)] for c in ("\u00B7", "\u2022") if ord(c) in cmap and cmap[ord(c)] in case_map]
    if dot_gns and space_g:
        calt_subtables.append(make_chain_rule([space_g, digits_and_uppers], dot_gns, [space_g, digits_and_uppers], case_lidx))

    # (d) Opening/closing parens & brackets wrapping digits or uppercase ((100%), [2026–2027], (ALL CAPS))
    open_b = [cmap[ord(c)] for c in ("(", "[", "{") if ord(c) in cmap and cmap[ord(c)] in case_map]
    close_b = [cmap[ord(c)] for c in (")", "]", "}") if ord(c) in cmap and cmap[ord(c)] in case_map]
    if open_b:
        calt_subtables.append(make_chain_rule([], open_b, [digits_and_uppers], case_lidx))
    if close_b:
        calt_subtables.append(make_chain_rule([close_triggers], close_b, [], case_lidx))

    if calt_subtables:
        lk_calt = otTables.Lookup()
        lk_calt.LookupType = 6
        lk_calt.LookupFlag = 0
        lk_calt.SubTable = calt_subtables
        lk_calt.SubTableCount = len(calt_subtables)
        calt_lidx = add_lookup(lk_calt)

        # Wire into BOTH `calt` and `rclt` (Required Contextual Alternates):
        # Chrome/Blink disables `calt` whenever CSS `letter-spacing` is non-zero (e.g. -0.02em on headings),
        # whereas `rclt` is required by OpenType and always runs regardless of letter-spacing!
        for tag in ("calt", "rclt"):
            frec = otTables.FeatureRecord()
            frec.FeatureTag = tag
            frec.Feature = otTables.Feature()
            frec.Feature.FeatureParams = None
            frec.Feature.LookupListIndex = [calt_lidx]
            frec.Feature.LookupCount = 1
            fidx = len(gsub.FeatureList.FeatureRecord)
            gsub.FeatureList.FeatureRecord.append(frec)
            gsub.FeatureList.FeatureCount = len(gsub.FeatureList.FeatureRecord)
            for srec in gsub.ScriptList.ScriptRecord:
                if srec.Script.DefaultLangSys:
                    srec.Script.DefaultLangSys.FeatureIndex.append(fidx)
                    srec.Script.DefaultLangSys.FeatureCount = len(srec.Script.DefaultLangSys.FeatureIndex)
                for lrec in srec.Script.LangSysRecord:
                    lrec.LangSys.FeatureIndex.append(fidx)
                    lrec.LangSys.FeatureCount = len(lrec.LangSys.FeatureIndex)

    # OpenType requires FeatureList.FeatureRecord to be sorted alphabetically by FeatureTag;
    # HarfBuzz/Chrome binary-search FeatureList, so an unsorted `calt` at the end is never found!
    old_recs = list(gsub.FeatureList.FeatureRecord)
    order = sorted(range(len(old_recs)), key=lambda i: old_recs[i].FeatureTag)
    old_to_new = {old_i: new_i for new_i, old_i in enumerate(order)}
    gsub.FeatureList.FeatureRecord = [old_recs[i] for i in order]
    for srec in gsub.ScriptList.ScriptRecord:
        if srec.Script.DefaultLangSys:
            srec.Script.DefaultLangSys.FeatureIndex = sorted(
                old_to_new[i] for i in srec.Script.DefaultLangSys.FeatureIndex
            )
            srec.Script.DefaultLangSys.FeatureCount = len(srec.Script.DefaultLangSys.FeatureIndex)
        for lrec in srec.Script.LangSysRecord:
            lrec.LangSys.FeatureIndex = sorted(
                old_to_new[i] for i in lrec.LangSys.FeatureIndex
            )
            lrec.LangSys.FeatureCount = len(lrec.LangSys.FeatureIndex)

    return len(case_map)


# ---------------------------------------------------------------------------
# True de Casteljau quadratic-Bezier corner rounding (topology-locked for VF)
# ---------------------------------------------------------------------------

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
                segs.append(("quad", cur, c, ordered_pts[0]))
                cur = ordered_pts[0]
                i += 1
    if cur != ordered_pts[0]:
        segs.append(("line", cur, ordered_pts[0]))
    return segs


def _seg_len(seg: tuple) -> float:
    if seg[0] == "line":
        return math.hypot(seg[2][0] - seg[1][0], seg[2][1] - seg[1][1])
    return _quad_arc_len(seg[1], seg[2], seg[3])


def _seg_end_vec(seg: tuple) -> tuple[float, float]:
    if seg[0] == "line":
        return (seg[1][0] - seg[2][0], seg[1][1] - seg[2][1])
    return (seg[2][0] - seg[3][0], seg[2][1] - seg[3][1])


def _seg_start_vec(seg: tuple) -> tuple[float, float]:
    if seg[0] == "line":
        return (seg[2][0] - seg[1][0], seg[2][1] - seg[1][1])
    return (seg[2][0] - seg[1][0], seg[2][1] - seg[1][1])


def _trim_seg(seg: tuple, d_start: float, d_end: float) -> tuple:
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


def round_exterior_corners(
    font: TTFont,
    radius: float,
    corner_mask: dict[str, list[list[bool]]] | None = None,
    *,
    glyph_names: list[str] | None = None,
) -> tuple[int, dict[str, list[list[bool]]]]:
    """
    Round convex exterior corners using true de Casteljau Bezier subdivision and G1 fillets.
    When `corner_mask` is passed, applies the exact same rounded-vertex topology as the 400 master
    so all weights share 100% identical point counts for Variable Font interpolation.
    """
    if radius <= 0:
        return 0, {}
    glyf = font["glyf"]
    rounded = 0
    recorded_mask: dict[str, list[list[bool]]] = {}
    for gname in font.getGlyphOrder() if glyph_names is None else glyph_names:
        glyph = glyf[gname]
        if glyph.numberOfContours <= 0 or glyph.isComposite():
            continue
        coords, end_pts, flags = glyph.getCoordinates(glyf)
        new_coords: list[tuple[int, int]] = []
        new_flags: list[int] = []
        new_end_pts: list[int] = []
        glyph_masks: list[list[bool]] = []
        start = 0
        for ci, end in enumerate(end_pts):
            pts = [(float(p[0]), float(p[1])) for p in coords[start : end + 1]]
            flgs = [bool(fl & 1) for fl in flags[start : end + 1]]
            segs = _contour_to_segments(pts, flgs)
            m = len(segs)
            if m < 2:
                for p, fl in zip(pts, flgs):
                    new_coords.append((round(p[0]), round(p[1])))
                    new_flags.append(1 if fl else 0)
                new_end_pts.append(len(new_coords) - 1)
                glyph_masks.append([])
                start = end + 1
                continue

            lens = [_seg_len(s) for s in segs]
            preset = None
            if corner_mask is not None and gname in corner_mask and ci < len(corner_mask[gname]):
                if len(corner_mask[gname][ci]) == m:
                    preset = corner_mask[gname][ci]

            d_at = [0.0] * m
            mask_c = [False] * m
            for i in range(m):
                l_in, l_out = lens[(i - 1) % m], lens[i]
                if preset is not None:
                    if preset[i]:
                        d_at[i] = max(1.0, min(radius, l_in * 0.42, l_out * 0.42))
                        mask_c[i] = True
                    continue
                if l_in < 8.0 or l_out < 8.0:
                    continue
                vx1, vy1 = _seg_end_vec(segs[(i - 1) % m])
                vx2, vy2 = _seg_start_vec(segs[i])
                lv1, lv2 = math.hypot(vx1, vy1), math.hypot(vx2, vy2)
                if lv1 < 1e-4 or lv2 < 1e-4:
                    continue
                cos_theta = max(-1.0, min(1.0, (vx1 * vx2 + vy1 * vy2) / (lv1 * lv2)))
                cross = vx1 * vy2 - vy1 * vx2
                if cross > 0 and cos_theta > -0.82:
                    d = min(radius, l_in * 0.42, l_out * 0.42)
                    if d >= 3.0:
                        d_at[i] = d
                        mask_c[i] = True

            glyph_masks.append(mask_c)
            trimmed = [_trim_seg(segs[i], d_at[i], d_at[(i + 1) % m]) for i in range(m)]

            out_pts: list[tuple[int, int]] = []
            out_flgs: list[int] = []
            for i in range(m):
                s_prev = trimmed[(i - 1) % m]
                s_curr = trimmed[i]
                if mask_c[i]:
                    p_in = s_prev[2] if s_prev[0] == "line" else s_prev[3]
                    p_out = s_curr[1]
                    orig_corner = segs[i][1]
                    vin = _seg_end_vec(s_prev)
                    t_in = (-vin[0], -vin[1])
                    t_out = _seg_start_vec(s_curr)
                    k = _intersect_lines(p_in, t_in, p_out, t_out)
                    if k is None or math.hypot(k[0] - orig_corner[0], k[1] - orig_corner[1]) > d_at[i] * 1.5:
                        k = orig_corner
                    out_pts.append((round(p_in[0]), round(p_in[1])))
                    out_flgs.append(1)
                    out_pts.append((round(k[0]), round(k[1])))
                    out_flgs.append(0)
                    out_pts.append((round(p_out[0]), round(p_out[1])))
                    out_flgs.append(1)
                    rounded += 1
                else:
                    out_pts.append((round(s_curr[1][0]), round(s_curr[1][1])))
                    out_flgs.append(1)

                if s_curr[0] == "quad":
                    out_pts.append((round(s_curr[2][0]), round(s_curr[2][1])))
                    out_flgs.append(0)

            new_coords.extend(out_pts)
            new_flags.extend(out_flgs)
            new_end_pts.append(len(new_coords) - 1)
            start = end + 1

        recorded_mask[gname] = glyph_masks
        glyph.coordinates = GlyphCoordinates(new_coords)
        glyph.flags = bytearray(new_flags)
        glyph.endPtsOfContours = new_end_pts
        glyph.recalcBounds(glyf)
    return rounded, recorded_mask


def _contour_polyline(coords, flags, steps: int = 6) -> list[tuple[float, float]]:
    """Expand a single TrueType contour (with quadratic Beziers) into a dense polyline."""
    pts = [(float(p[0]), float(p[1])) for p in coords]
    flgs = [bool(f & 1) for f in flags]
    n = len(pts)
    if n < 2:
        return pts
    first_on = next((i for i, f in enumerate(flgs) if f), None)
    if first_on is None:
        poly: list[tuple[float, float]] = []
        for i in range(n):
            c = pts[i]
            p0 = _lerp(pts[(i - 1) % n], c, 0.5)
            p1 = _lerp(c, pts[(i + 1) % n], 0.5)
            for k in range(steps):
                poly.append(_quad_eval(p0, c, p1, k / steps))
        return poly
    pts = pts[first_on:] + pts[:first_on]
    flgs = flgs[first_on:] + flgs[:first_on]
    poly = [pts[0]]
    cur = pts[0]
    i = 1
    while i < n:
        if flgs[i]:
            poly.append(pts[i])
            cur = pts[i]
            i += 1
        else:
            c = pts[i]
            if i + 1 < n and flgs[i + 1]:
                nxt = pts[i + 1]
                i += 2
            elif i + 1 < n:
                nxt = _lerp(c, pts[i + 1], 0.5)
                i += 1
            else:
                nxt = pts[0]
                i += 1
            for k in range(1, steps + 1):
                poly.append(_quad_eval(cur, c, nxt, k / steps))
            cur = nxt
    return poly


def _glyph_edge_profile(font: TTFont, gname: str, ys: list[float]) -> tuple[list[float | None], list[float | None]]:
    """Compute leftmost and rightmost outline x-coordinates of `gname` at each scanline y in `ys`."""
    glyf = font["glyf"]
    g = glyf[gname]
    if g.numberOfContours == 0:
        return [None] * len(ys), [None] * len(ys)
    coords, end_pts, flags = g.getCoordinates(glyf)
    polys: list[list[tuple[float, float]]] = []
    start = 0
    for end in end_pts:
        polys.append(_contour_polyline(coords[start : end + 1], flags[start : end + 1], steps=6))
        start = end + 1
    lefts: list[float | None] = []
    rights: list[float | None] = []
    for y in ys:
        xmin: float | None = None
        xmax: float | None = None
        for poly in polys:
            m = len(poly)
            for j in range(m):
                x1, y1 = poly[j]
                x2, y2 = poly[(j + 1) % m]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    t = (y - y1) / (y2 - y1)
                    x = x1 + t * (x2 - x1)
                    if xmin is None or x < xmin:
                        xmin = x
                    if xmax is None or x > xmax:
                        xmax = x
        lefts.append(xmin)
        rights.append(xmax)
    return lefts, rights


def _optical_pair_distance(
    rA: list[float | None],
    lB: list[float | None],
    advA: float,
    kern: float,
    weights: list[float],
    p: float = 2.0,
) -> tuple[float, float]:
    """iKern-inspired inverse-power weighted optical distance and raw minimum horizontal gap."""
    num = 0.0
    den = 0.0
    min_gap = 1e9
    for ra, lb, w in zip(rA, lB, weights):
        if ra is None or lb is None:
            continue
        gap = (advA + kern + lb) - ra
        if gap < min_gap:
            min_gap = gap
        eff = max(8.0, gap)
        num += w * (eff ** (-p))
        den += w
    if den <= 0.0:
        return 1e9, 1e9
    return (num / den) ** (-1.0 / p), min_gap


def compute_optical_kerns(font: TTFont, swapped_chars: list[str]) -> dict[tuple[str, str], int]:
    """
    Solve GPOS kerning for every pair touching `swapped_chars` using 2D contour negative-space
    equalization calibrated to Geist's own master pairs (HH, HO, nn, no, 88).
    """
    cmap = font.getBestCmap()
    hmtx = font["hmtx"]
    cap = float(font["OS/2"].sCapHeight or 710)
    xh = float(font["OS/2"].sxHeight or 530)

    ys = [-150.0 + i * ((cap + 150.0) / 21.0) for i in range(22)]
    band_w = [0.55 if y < 0 else (1.25 if 0 <= y <= xh else 1.0) for y in ys]

    partner_chars = list(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        "abcdefghijklmnopqrstuvwxyz"
        "0123456789"
        ".,:;!?()[]{}-/"
    )
    all_chars = sorted(set(swapped_chars + partner_chars))
    profiles: dict[str, tuple[list[float | None], list[float | None], float]] = {}
    for ch in all_chars:
        cp = ord(ch)
        if cp not in cmap:
            continue
        gn = cmap[cp]
        l_prof, r_prof = _glyph_edge_profile(font, gn, ys)
        adv, _ = hmtx[gn]
        profiles[ch] = (l_prof, r_prof, float(adv))

    def pair_opt(c1: str, c2: str, k: float = 0.0) -> tuple[float, float]:
        _, r1, adv1 = profiles[c1]
        l2, _, _ = profiles[c2]
        return _optical_pair_distance(r1, l2, adv1, k, band_w)

    cap_target = (pair_opt("H", "O")[0] + pair_opt("H", "H")[0]) * 0.5
    low_target = (pair_opt("n", "o")[0] + pair_opt("n", "n")[0]) * 0.5
    mix_target = (cap_target + low_target) * 0.5
    fig_target = pair_opt("8", "8")[0]
    min_safe = max(28.0, pair_opt("H", "O")[1] * 0.42)

    caps_set = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    lows_set = set("abcdefghijklmnopqrstuvwxyz")
    figs_set = set("0123456789")
    punct_set = set(".,:;!?()[]{}-/")
    swap_set = set(swapped_chars)

    kerns: dict[tuple[str, str], int] = {}
    for c1 in all_chars:
        if c1 not in profiles:
            continue
        for c2 in all_chars:
            if c2 not in profiles:
                continue
            if c1 not in swap_set and c2 not in swap_set:
                continue
            if c1 in punct_set and c2 in punct_set:
                continue
            if c1 in figs_set and (c2 in caps_set or c2 in lows_set):
                continue
            if (c1 in caps_set or c1 in lows_set) and c2 in figs_set:
                continue

            if c1 in figs_set and c2 in figs_set:
                target = fig_target
            elif c1 in caps_set and c2 in caps_set:
                target = cap_target
            elif c1 in lows_set and c2 in lows_set:
                target = low_target
            elif c1 in punct_set or c2 in punct_set:
                target = mix_target * 0.92
            else:
                target = mix_target

            base_opt, _ = pair_opt(c1, c2, 0.0)
            if base_opt > 1e8:
                continue

            lo, hi = -46.0, 46.0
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

            k_int = int(round(max(-46.0, min(46.0, k)) / 2.0) * 2)
            if abs(k_int) >= 6:
                kerns[(cmap[ord(c1)], cmap[ord(c2)])] = k_int

    return kerns


# ---------------------------------------------------------------------------
# GPOS Kerning cleanup & optical pair tuning
# ---------------------------------------------------------------------------

def sync_bearings(font: TTFont) -> None:
    """Match the left edge after rounding, shearing and moving components."""
    glyf, hmtx = font["glyf"], font["hmtx"]
    for name in font.getGlyphOrder():
        glyph = glyf[name]
        if glyph.numberOfContours:
            glyph.recalcBounds(glyf)
            hmtx[name] = (hmtx[name][0], glyph.xMin)


def kerning_groups(font: TTFont) -> dict[str, list[str]]:
    """Accented letters with the same width share their base letter's spacing."""
    cmap, hmtx = font.getBestCmap(), font["hmtx"]
    groups = {name: [name] for name in cmap.values()}
    for cp, name in cmap.items():
        base = cmap.get(ord(unicodedata.normalize("NFD", chr(cp))[0]))
        if base and name not in groups[base] and hmtx[base][0] == hmtx[name][0]:
            groups[base].append(name)
    return groups


def _ink_bands(font: TTFont, name: str) -> dict[int, tuple[float, float]]:
    """Bound the ink in each horizontal strip, including tips between scanlines."""
    glyf = font["glyf"]
    coords, ends, flags = glyf[name].getCoordinates(glyf)
    step = font["head"].unitsPerEm / 128
    bands = {}
    start = 0
    for end in ends:
        poly = _contour_polyline(coords[start:end + 1], flags[start:end + 1], steps=12)
        start = end + 1
        for (x, y), (u, v) in zip(poly, poly[1:] + poly[:1]):
            if y > v:
                x, y, u, v = u, v, x, y
            slope = (u - x) / (v - y) if v > y else 0
            for row in range(math.floor(y / step), math.floor(v / step) + 1):
                a = x + max(0, row * step - y) * slope
                b = u - max(0, v - (row + 1) * step) * slope
                left, right = bands.get(row, (a, b))
                bands[row] = min(left, a, b), max(right, a, b)
    return bands


def spacing_floors(font: TTFont, pairs: dict[tuple[str, str], int], gap_em: float) -> dict[tuple[str, str], int]:
    """Return only exceptions to the proposed spacing, in absolute kern units."""
    cmap, hmtx, glyf = font.getBestCmap(), font["hmtx"], font["glyf"]
    punctuation = ".,:;!?()[]{}-–—/'\"“”‘’$%&€£¥"
    names = {gn for cp, gn in cmap.items() if chr(cp).isalnum() or chr(cp) in punctuation}
    names.update(substitutions(font, "case").values())
    gap = math.ceil(gap_em * font["head"].unitsPerEm)
    bands = {n: _ink_bands(font, n) for n in sorted(names) if glyf[n].numberOfContours}
    exceptions = {}
    for left, a in bands.items():
        advance = hmtx[left][0]
        for right, b in bands.items():
            origin = advance + pairs.get((left, right), 0)
            if origin + glyf[right].xMin - glyf[left].xMax >= gap:
                continue
            required = max((a[y][1] - b[y][0] for y in a.keys() & b.keys()), default=-math.inf)
            if origin < required + gap:
                exceptions[left, right] = math.ceil(required + gap) - advance
    return exceptions


def _source_kerns(font: TTFont, indices: set[int]) -> dict[tuple[str, str], int]:
    """Resolve Geist's PairPos adjustments. The first matching subtable wins per lookup."""
    kerns = {}
    for index in indices:
        values = {}
        lookup = font["GPOS"].table.LookupList.Lookup[index]
        for st in reversed(lookup.SubTable):
            if st.Format == 1:
                for left, row in zip(st.Coverage.glyphs, st.PairSet):
                    for pair in row.PairValueRecord:
                        values[left, pair.SecondGlyph] = pair.Value1.XAdvance
            elif st.Format == 2:
                for left in st.Coverage.glyphs:
                    row = st.Class1Record[st.ClassDef1.classDefs.get(left, 0)]
                    for right in font.getGlyphOrder():
                        cell = row.Class2Record[st.ClassDef2.classDefs.get(right, 0)]
                        values[left, right] = cell.Value1.XAdvance
        for key, value in values.items():
            if value:
                kerns[key] = kerns.get(key, 0) + value
    return kerns


def pair_subtables(font: TTFont, pairs: dict[tuple[str, str], int]) -> list:
    values = {pair: (buildValue({"XAdvance": value}), None) for pair, value in pairs.items()}
    return buildPairPosGlyphs(values, font.getReverseGlyphMap())


def refine_gpos_kerning(font: TTFont, swapped_glyphs: set[str], custom_pairs: dict[tuple[str, str], int]) -> tuple[int, int]:
    """Remove stale Geist kerning pairs touching swapped glyphs and add optically calibrated PairPos Format 1 kerns."""
    if "GPOS" not in font:
        return 0, 0
    gpos = font["GPOS"].table
    removed = 0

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
                new_cov, new_psets = [], []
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

    # Our lookup runs after Geist's, so store only the difference for inherited pairs.
    source = _source_kerns(font, kern_lookup_indices)
    # Keep 0.008em of clearance at the tester's minimum spacing of -0.04em.
    exceptions = spacing_floors(font, {**source, **custom_pairs}, gap_em=0.048)
    changes = {pair: value - source.get(pair, 0)
               for pair, value in {**custom_pairs, **exceptions}.items()}
    new_lookup = buildLookup(pair_subtables(font, changes))
    new_idx = len(gpos.LookupList.Lookup)
    gpos.LookupList.Lookup.append(new_lookup)
    gpos.LookupList.LookupCount = len(gpos.LookupList.Lookup)

    if gpos.FeatureList:
        for rec in gpos.FeatureList.FeatureRecord:
            if rec.FeatureTag == "kern":
                rec.Feature.LookupListIndex.append(new_idx)
                rec.Feature.LookupCount = len(rec.Feature.LookupListIndex)

    return removed, len(changes)


# ---------------------------------------------------------------------------
# Metadata & subsetting
# ---------------------------------------------------------------------------

def set_font_names(
    font: TTFont, style_name: str, weight_value: int,
    italic: bool = False, variable: bool = False, family: str = "Spears Sans",
) -> None:
    full_name = f"{family} {style_name}" if not variable else (f"{family} Italic" if italic else family)
    ps_name = (
        ("SpearsSans-Italic" if italic else "SpearsSans-Regular")
        if variable
        else f"{family}-{style_name}".replace(" ", "")
    )
    ribbi = style_name if style_name in ("Regular", "Bold", "Italic", "Bold Italic") else ("Italic" if italic else "Regular")

    name_table = font["name"]
    # Keep referenced design-axis and style labels when replacing the family names.
    name_table.names = [record for record in name_table.names if record.nameID >= 256]
    records = {
        0: (
            "Spears Sans (Copyright 2026 Cameron Spears). Based on Geist (Copyright 2023 Vercel Inc.) and "
            "Atkinson Hyperlegible Next (Copyright 2024 Braille Institute of America, Inc.). "
            "Licensed under the SIL Open Font License, Version 1.1."
        ),
        1: family,
        2: ribbi,
        3: f"2.000;SPRS;{ps_name}",
        4: full_name,
        5: "Version 2.000",
        6: ps_name,
        9: "Cameron Spears (blending Vercel Geist & Braille Institute Atkinson Hyperlegible Next)",
        13: "This Font Software is licensed under the SIL Open Font License, Version 1.1.",
        14: "https://openfontlicense.org",
        16: family,
        17: style_name,
    }
    for nid, text in records.items():
        name_table.setName(text, nid, 3, 1, 0x0409)
    name_table.removeUnusedNames(font)

    font["OS/2"].usWeightClass = weight_value
    # fsSelection bits: 0x01 ITALIC, 0x20 BOLD, 0x40 REGULAR, 0x80 USE_TYPO_METRICS
    fs = 0x80
    mac = 0
    if italic:
        fs |= 0x01
        mac |= 0x02
    if weight_value >= 700:
        fs |= 0x20
        mac |= 0x01
    if not italic and weight_value == 400:
        fs |= 0x40
    font["OS/2"].fsSelection = fs
    font["head"].macStyle = mac

    if italic:
        font["post"].italicAngle = -ITALIC_ANGLE_DEG
        font["hhea"].caretSlopeRise = 1000
        font["hhea"].caretSlopeRun = round(1000 * ITALIC_TAN)
    else:
        font["post"].italicAngle = 0.0
        font["hhea"].caretSlopeRise = 1
        font["hhea"].caretSlopeRun = 0


def subset_font(font: TTFont, extra: str = "") -> None:
    opts = Options()
    opts.layout_features = ["kern", "tnum", "pnum", "liga", "frac", "case", "calt", "rclt", "mark", "mkmk"]
    opts.name_IDs = ["*"]
    opts.name_languages = ["*"]
    opts.hinting = True
    subsetter = Subsetter(options=opts)
    unicodes = list(map(ord, extra))
    for part in SUBSET_UNICODES.split(","):
        part = part.strip().replace("U+", "")
        if "-" in part:
            a, b = part.split("-")
            unicodes.extend(range(int(a, 16), int(b, 16) + 1))
        else:
            unicodes.append(int(part, 16))
    subsetter.populate(unicodes=unicodes)
    subsetter.subset(font)


# ---------------------------------------------------------------------------
# Weight & Variable Font builders
# ---------------------------------------------------------------------------

def build_weight(
    geist_vf: TTFont,
    atk_vf: TTFont,
    weight: int,
    style: str,
    italic: bool = False,
    corner_mask: dict[str, list[list[bool]]] | None = None,
    *, heading: bool = False, adaptive: bool = False,
) -> tuple[TTFont, dict[str, list[list[bool]]]]:
    geist = instantiateVariableFont(geist_vf, {"wght": weight}, inplace=False)
    atk_ref = instantiateVariableFont(atk_vf, {"wght": 400}, inplace=False)
    pivot = (geist["OS/2"].sxHeight or 530) * 0.5
    if italic:
        shear_glyphs(geist, -ITALIC_TAN, pivot)

    cap_scale = (geist["OS/2"].sCapHeight or 710) / (atk_ref["OS/2"].sCapHeight or 668)
    x_scale = (geist["OS/2"].sxHeight or 530) / (atk_ref["OS/2"].sxHeight or 496)

    gl = geist["glyf"][geist.getBestCmap()[ord("l")]]
    gl.recalcBounds(geist["glyf"])
    al = atk_ref["glyf"][atk_ref.getBestCmap()[ord("l")]]
    al.recalcBounds(atk_ref["glyf"])
    asc_scale = gl.yMax / al.yMax

    geist_stem = measure_H_stem(geist, 150.0)

    # Reference metrics for spacing the borrowed letters (italics are stood upright at this point).
    h_lsb, h_rsb, _, _, cap_ymax = _glyph_metrics(geist, "H")
    o_lsb, _, _, o_ymin, o_ymax = _glyph_metrics(geist, "O")
    n_lsb, _, _, _, _ = _glyph_metrics(geist, "n")
    lo_lsb, lo_rsb, _, _, _ = _glyph_metrics(geist, "o")
    _, _, _, p_ymin, p_ymax = _glyph_metrics(geist, "p")
    e8_lsb, e8_rsb, _, _, _ = _glyph_metrics(geist, "8")


    gcmap, acmap = geist.getBestCmap(), atk_ref.getBestCmap()

    # Optical sidebearing & overshoot targets per transplanted glyph (Walter Tracy H/O & n/o/8 method).
    optical_specs: dict[str, dict] = {
        "I": dict(scale=cap_scale, target_lsb=round(h_lsb * 0.65), target_rsb=round(h_rsb * 0.65), target_ymin=0, target_ymax=cap_ymax),
        "J": dict(scale=cap_scale, target_lsb=round(o_lsb * 0.90), target_rsb=round(h_rsb * 0.85), target_ymin=o_ymin, target_ymax=cap_ymax),
        "Q": dict(scale=cap_scale, target_lsb=o_lsb, target_rsb=12, target_ymax=o_ymax),
        "l": dict(scale=asc_scale, target_lsb=n_lsb, target_rsb=round(lo_rsb * 0.68), target_ymin=0, target_ymax=cap_ymax),
        "q": dict(scale=x_scale, target_lsb=lo_lsb, target_rsb=-16, target_ymax=p_ymax, target_descender=p_ymin),
        "1": dict(scale=cap_scale, target_lsb=round(e8_lsb * 0.95), target_rsb=round(h_rsb * 1.05), target_ymin=0, target_ymax=cap_ymax),
        "6": dict(scale=cap_scale, target_lsb=round(e8_lsb * 1.15), target_rsb=round(e8_rsb * 1.05), target_ymin=o_ymin, target_ymax=o_ymax),
        "9": dict(scale=cap_scale, target_lsb=round(e8_lsb * 1.05), target_rsb=round(e8_rsb * 1.15), target_ymin=0, target_ymax=o_ymax),
    }

    # Solve each borrowed letter's Atkinson weight against the Geist letter it replaces (measured before any swap).
    atk_weights = {ch: solve_atkinson_weight(atk_vf, ch, stroke_width(geist, ch), spec["scale"]) for ch, spec in optical_specs.items()}
    atk_at: dict[float, TTFont] = {}

    def atk_for(ch: str) -> TTFont:
        w = round(atk_weights[ch], 1)
        if w not in atk_at:
            atk_at[w] = instantiateVariableFont(atk_vf, {"wght": w}, inplace=False)
            if italic:
                shear_glyphs(atk_at[w], -ITALIC_TAN, pivot)
        return atk_at[w]

    old_i_width = geist["hmtx"][gcmap[ord("I")]][0]
    for ch, spec in optical_specs.items():
        transplant_glyph(atk_for(ch), acmap[ord(ch)], geist, gcmap[ord(ch)], **spec)

    # The round-dot feature replaces Ï. Move the marks after that substitution.
    dots = apply_geist_round_dots(geist)
    new_i_width = geist["hmtx"][gcmap[ord("I")]][0]
    for ch in "ÌÍÎÏ":
        name = gcmap[ord(ch)]
        for component in geist["glyf"][name].components:
            if component.glyphName != gcmap[ord("I")]:
                component.x += round((new_i_width - old_i_width) / 2)
        geist["hmtx"][name] = (new_i_width, geist["hmtx"][name][1])

    tab_adv, _ = geist["hmtx"]["zero.tf"]
    tab_specs: dict[str, dict] = {
        "1": dict(target_ymin=0, target_ymax=cap_ymax, optical_shift_x=10),
        "6": dict(target_ymin=o_ymin, target_ymax=o_ymax, optical_shift_x=0),
        "9": dict(target_ymin=0, target_ymax=o_ymax, optical_shift_x=0),
    }
    for ch, tf_gname in TABULAR_DIGIT_SWAPS.items():
        if tf_gname in geist["glyf"]:
            transplant_glyph(atk_for(ch), acmap[ord(ch)], geist, tf_gname, cap_scale, fixed_advance=tab_adv, **tab_specs[ch])
    align_tabular_digits(geist, tab_adv, italic)

    align_operators_and_quotes(geist)
    ui_syms = add_ui_symbols(geist, geist_stem)
    case_cnt = add_case_and_calt(geist)

    # Keep the same letter skeletons, dots and widths in both optical sizes.
    family = "Spears Sans Heading" if heading else "Spears Sans"
    radius = 0.17 if adaptive and weight == 390 else (0.06 if heading else 0.24)
    corner_r = round(geist_stem * radius, 1)
    corners, mask = round_exterior_corners(geist, corner_r, corner_mask=corner_mask)
    if italic:
        shear_glyphs(geist, ITALIC_TAN, pivot)

    set_font_names(geist, style, weight, italic=italic, family=family)
    subset_font(geist, "ĄĆĘŁŃŚŹŻąćęłńśźżŒœŸ₹" if adaptive else "")
    sync_bearings(geist)

    # Solve on final outlines, including every accented version of a swapped letter.
    swapped_chars = list(optical_specs.keys())
    groups = kerning_groups(geist)
    swapped_gnames = {name for c in swapped_chars for name in groups[gcmap[ord(c)]]}
    optical_kerns = {
        (left, right): value
        for (a, b), value in compute_optical_kerns(geist, swapped_chars).items()
        for left in groups[a] for right in groups[b]
    }
    removed_kerns, added_kerns = refine_gpos_kerning(geist, swapped_gnames, optical_kerns)

    if adaptive:
        # These outlines feed the variable font only. Keep the fixed cuts unchanged.
        return geist, mask

    WEB_DIR.mkdir(parents=True, exist_ok=True)
    DESKTOP_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_FONTS_DIR.mkdir(parents=True, exist_ok=True)

    stem = geist["name"].getDebugName(6)
    ttf_path = DESKTOP_DIR / f"{stem}.ttf"
    woff2_path = WEB_DIR / f"{stem}.woff2"
    geist.save(ttf_path)
    woff2_font = TTFont(ttf_path)
    woff2_font.flavor = "woff2"
    woff2_font.save(woff2_path)
    (DOCS_FONTS_DIR / f"{stem}.woff2").write_bytes(woff2_path.read_bytes())

    print(
        f"{family} {style:<15} ({weight}): stem={geist_stem:.1f}u <- Atk w={min(atk_weights.values()):.0f}-{max(atk_weights.values()):.0f} | "
        f"r={corner_r}u ({corners}c, {dots}d, {ui_syms}sym, {case_cnt}case) | kern=-{removed_kerns}/+{added_kerns} | "
        f"{woff2_path.stat().st_size/1024:.1f} KB woff2 / {ttf_path.stat().st_size/1024:.1f} KB ttf"
    )
    return TTFont(ttf_path), mask


def build_variable_font(masters: list[tuple[int, str, Path]], italic: bool = False) -> None:
    """Compile a continuous 400-700 Variable Font from the 4 topology-locked static masters."""
    doc = DesignSpaceDocument()
    axis = AxisDescriptor()
    axis.tag = "wght"
    axis.name = "Weight"
    axis.minimum = 400
    axis.default = 400
    axis.maximum = 700
    doc.addAxis(axis)

    for weight, style, path in masters:
        src = SourceDescriptor()
        src.path = str(path)
        src.location = {"Weight": weight}
        src.familyName = "Spears Sans"
        src.styleName = style
        if weight == 400:
            src.copyLib = True
            src.copyInfo = True
            src.copyFeatures = True
        doc.addSource(src)

    with tempfile.TemporaryDirectory() as tmp:
        ds_path = Path(tmp) / ("SpearsSans-Italic.designspace" if italic else "SpearsSans.designspace")
        doc.write(ds_path)
        vf, _, _ = varlib_build(ds_path)
        set_font_names(vf, "Italic" if italic else "Regular", 400, italic=italic, variable=True)
        stem = "SpearsSans-Italic[wght]" if italic else "SpearsSans[wght]"
        ttf_path = DESKTOP_DIR / f"{stem}.ttf"
        woff2_path = WEB_DIR / f"{stem}.woff2"
        vf.save(ttf_path)
        vf_w = TTFont(ttf_path)
        vf_w.flavor = "woff2"
        vf_w.save(woff2_path)
        (DOCS_FONTS_DIR / f"{stem}.woff2").write_bytes(woff2_path.read_bytes())
        print(
            f"Variable    {stem:<22} (400-700): "
            f"{woff2_path.stat().st_size/1024:.1f} KB woff2 / {ttf_path.stat().st_size/1024:.1f} KB ttf"
        )


def main() -> None:
    geist_path, geist_it_path, atk_path, atk_it_path = ensure_sources()
    geist_vf = TTFont(geist_path)
    geist_it_vf = TTFont(geist_it_path)
    atk_vf = TTFont(atk_path)
    atk_it_vf = TTFont(atk_it_path)

    # 1. Upright static weights (topology-locked to Regular 400) + Variable Font
    upright_masters: list[tuple[int, str, Path]] = []
    upright_mask = None
    for weight, style in [(400, "Regular"), (500, "Medium"), (600, "SemiBold"), (700, "Bold")]:
        _, mask = build_weight(geist_vf, atk_vf, weight, style, italic=False, corner_mask=upright_mask)
        if upright_mask is None:
            upright_mask = mask
        upright_masters.append((weight, style, DESKTOP_DIR / f"SpearsSans-{style.replace(' ', '')}.ttf"))
    build_variable_font(upright_masters, italic=False)

    # A separate optical size keeps existing text fonts and weight axes intact.
    build_weight(geist_vf, atk_vf, 500, "Medium", heading=True, corner_mask=upright_mask)

    # 2. Italic static weights (topology-locked to Italic 400) + Italic Variable Font
    italic_masters: list[tuple[int, str, Path]] = []
    italic_mask = None
    for weight, style in [(400, "Italic"), (500, "Medium Italic"), (600, "SemiBold Italic"), (700, "Bold Italic")]:
        _, mask = build_weight(geist_it_vf, atk_it_vf, weight, style, italic=True, corner_mask=italic_mask)
        if italic_mask is None:
            italic_mask = mask
        italic_masters.append((weight, style, DESKTOP_DIR / f"SpearsSans-{style.replace(' ', '')}.ttf"))
    build_variable_font(italic_masters, italic=True)


if __name__ == "__main__":
    main()
