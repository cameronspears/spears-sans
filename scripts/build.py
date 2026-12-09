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
) -> None:
    src_glyph_set = src_font.getGlyphSet()
    src_adv, _ = src_font["hmtx"][src_gname]

    pen = TTGlyphPen(dst_font.getGlyphSet())
    tpen = TransformPen(pen, (scale, 0, 0, scale, 0, 0))
    src_glyph_set[src_gname].draw(tpen)
    glyph = pen.glyph()
    glyph.recalcBounds(dst_font["glyf"])

    if fixed_advance is not None:
        glyph_w = glyph.xMax - glyph.xMin
        dx = round((fixed_advance - glyph_w) / 2.0) - glyph.xMin
        adv = fixed_advance
    else:
        dx = 0
        adv = round(src_adv * scale)

    if dx != 0:
        pen2 = TTGlyphPen(dst_font.getGlyphSet())
        tpen2 = TransformPen(pen2, (scale, 0, 0, scale, dx, 0))
        src_glyph_set[src_gname].draw(tpen2)
        glyph = pen2.glyph()
        glyph.recalcBounds(dst_font["glyf"])

    dst_font["glyf"][dst_gname] = glyph
    lsb = glyph.xMin if glyph.numberOfContours != 0 else 0
    dst_font["hmtx"][dst_gname] = (adv, lsb)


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


def round_exterior_corners(font: TTFont, radius: float) -> int:
    if radius <= 0:
        return 0
    glyf = font["glyf"]
    rounded = 0
    for gname in font.getGlyphOrder():
        glyph = glyf[gname]
        if glyph.numberOfContours <= 0 or glyph.isComposite():
            continue
        coords, end_pts, flags = glyph.getCoordinates(glyf)
        new_coords, new_flags, new_end_pts = [], [], []
        start = 0
        for end in end_pts:
            pts = list(coords[start : end + 1])
            flgs = list(flags[start : end + 1])
            n = len(pts)
            if n < 3:
                for p, fl in zip(pts, flgs):
                    new_coords.append((round(p[0]), round(p[1])))
                    new_flags.append(int(fl) & 1)
                new_end_pts.append(len(new_coords) - 1)
                start = end + 1
                continue
            for i in range(n):
                curr = pts[i]
                if not bool(flgs[i] & 1):
                    new_coords.append((round(curr[0]), round(curr[1])))
                    new_flags.append(0)
                    continue
                prev_pt, next_pt = pts[(i - 1) % n], pts[(i + 1) % n]
                prev_on, next_on = bool(flgs[(i - 1) % n] & 1), bool(flgs[(i + 1) % n] & 1)
                vx1, vy1 = prev_pt[0] - curr[0], prev_pt[1] - curr[1]
                vx2, vy2 = next_pt[0] - curr[0], next_pt[1] - curr[1]
                len1, len2 = math.hypot(vx1, vy1), math.hypot(vx2, vy2)
                if len1 < 8 or len2 < 8:
                    new_coords.append((round(curr[0]), round(curr[1])))
                    new_flags.append(1)
                    continue
                cos_theta = (vx1 * vx2 + vy1 * vy2) / (len1 * len2)
                cross = vx1 * vy2 - vy1 * vx2
                if cross > 0 and cos_theta > -0.82:
                    d = min(
                        radius,
                        len1 * (0.32 if prev_on else 0.20),
                        len2 * (0.32 if next_on else 0.20),
                    )
                    if d >= 3.0:
                        new_coords.append((round(curr[0] + (vx1 / len1) * d), round(curr[1] + (vy1 / len1) * d)))
                        new_flags.append(1)
                        new_coords.append((round(curr[0]), round(curr[1])))
                        new_flags.append(0)
                        new_coords.append((round(curr[0] + (vx2 / len2) * d), round(curr[1] + (vy2 / len2) * d)))
                        new_flags.append(1)
                        rounded += 1
                        continue
                new_coords.append((round(curr[0]), round(curr[1])))
                new_flags.append(1)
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

    gcmap, acmap = geist.getBestCmap(), atk.getBestCmap()
    for ch in CAP_AND_FIG_SWAPS:
        transplant_glyph(atk, acmap[ord(ch)], geist, gcmap[ord(ch)], cap_scale)
    for ch in ASCENDER_SWAPS:
        transplant_glyph(atk, acmap[ord(ch)], geist, gcmap[ord(ch)], asc_scale)
    for ch in XHEIGHT_SWAPS:
        transplant_glyph(atk, acmap[ord(ch)], geist, gcmap[ord(ch)], x_scale)

    tab_adv, _ = geist["hmtx"]["zero.tf"]
    for ch, tf_gname in TABULAR_DIGIT_SWAPS.items():
        if tf_gname in geist["glyf"]:
            transplant_glyph(atk, acmap[ord(ch)], geist, tf_gname, cap_scale, fixed_advance=tab_adv)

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
        f"corner_r={corner_r}u ({corners} corners, {dots} dots) | tab={tab_adv}u | "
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
