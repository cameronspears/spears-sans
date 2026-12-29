"""Build the adaptive upright and the smaller web font for tables."""
from copy import deepcopy

from fontTools.designspaceLib import AxisDescriptor, DesignSpaceDocument, SourceDescriptor
from fontTools.otlLib.builder import buildLookup, buildSingleSubstSubtable, buildStatTable
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables as ot
from fontTools.varLib import build as varlib_build
from fontTools.varLib.instancer import instantiateVariableFont

import build

WEIGHTS = {390: "Portfolio", 400: "Regular", 500: "Medium", 600: "SemiBold", 700: "Bold"}


def add_zero(font, source):
    """Attach Geist's diagonal to the rounded proportional and tabular zeros."""
    glyf, metrics = font["glyf"], font["hmtx"]
    plain = font.getBestCmap()[ord("0")]
    fixed = build.substitutions(font, "tnum")[plain]
    alternate = source["glyf"]["zero.ss09"]
    if alternate.endPtsOfContours[0] != 3:
        raise ValueError("Review the new Geist diagonal before building.")
    mapping = {plain: "zero.code", fixed: "zero.fixedcode"}
    order = list(font.getGlyphOrder())
    width = glyf[plain].xMax - glyf[plain].xMin
    for original, name in mapping.items():
        g = deepcopy(glyf[original])
        scale = (g.xMax - g.xMin) / width
        for x, y in alternate.coordinates[:4]:
            g.coordinates.append((round((x - glyf[plain].xMin) * scale + g.xMin), round(y)))
        g.endPtsOfContours.append(len(g.coordinates) - 1)
        g.flags.extend([1] * 4)
        g.flags[0] |= 0x40  # OVERLAP_SIMPLE
        g.numberOfContours += 1
        glyf[name] = g
        metrics[name] = metrics[original]
    font.setGlyphOrder(order + list(mapping.values()))

    # Run after tnum so enabling both features preserves the tabular advance.
    table = font["GSUB"].table
    lookup = table.LookupList
    feature = ot.FeatureRecord()
    feature.FeatureTag = "zero"
    feature.Feature = ot.Feature()
    feature.Feature.FeatureParams = None
    feature.Feature.LookupListIndex = [len(lookup.Lookup)]
    feature.Feature.LookupCount = 1
    lookup.Lookup.append(buildLookup([buildSingleSubstSubtable(mapping)]))
    lookup.LookupCount = len(lookup.Lookup)
    idx = len(table.FeatureList.FeatureRecord)
    table.FeatureList.FeatureRecord.append(feature)
    table.FeatureList.FeatureCount = idx + 1
    for script in table.ScriptList.ScriptRecord:
        for lang in [script.Script.DefaultLangSys] + [r.LangSys for r in script.Script.LangSysRecord]:
            if lang:
                lang.FeatureIndex.append(idx)
                lang.FeatureCount = len(lang.FeatureIndex)


def position(ink, normal, space):
    """Center each heavier outline in its original cell, preserving pair spacing."""
    font = deepcopy(ink)
    glyf = font["glyf"]
    metrics = font["hmtx"]
    widths = {g: w + 2 * space if w else 0 for g, (w, _) in normal["hmtx"].metrics.items()}
    # Keep the small-size spacing around the rupee. Its top bar can touch the dots on ï.
    widths[normal.getBestCmap()[ord('₹')]] += 2 * (12 - space)
    shifts = {name: round((w - metrics[name][0]) / 2) for name, w in widths.items()}
    for name, dx in shifts.items():
        shape = glyf[name]
        if shape.isComposite():
            for part in shape.components:
                # A component's own outline has already moved with its base.
                part.x += dx - round(part.getComponentInfo()[1][0] * shifts[part.glyphName])
        elif shape.numberOfContours and dx:
            shape.coordinates.translate((dx, 0))
    for name, width in widths.items():
        shape = glyf[name]
        shape.recalcBounds(glyf)
        metrics[name] = (width, shape.xMin if shape.numberOfContours else 0)
    font["GPOS"] = deepcopy(normal["GPOS"])
    return font


def masters():
    geist, _, atkinson, _ = build.ensure_sources()
    geist, atkinson = TTFont(geist), TTFont(atkinson)
    outlines = {}
    mask = None
    for weight in (400, 390, 500, 600, 700):
        source = instantiateVariableFont(geist, {"wght": weight})
        for large in (False, True):
            if weight == 390 and large:
                outlines[weight, True] = outlines[weight, False]
                continue
            font, topology = build.build_weight(geist, atkinson, weight, WEIGHTS[weight],
                                                corner_mask=mask, heading=large, adaptive=True)
            if mask is None:
                mask = topology
            add_zero(font, source)
            outlines[weight, large] = font
        print("Built", WEIGHTS[weight], flush=True)
    return outlines


def make_font():
    doc = DesignSpaceDocument()
    for tag, name, low, default, high in (
        ("wght", "Weight", 390, 400, 700),
        ("opsz", "Optical size", 12, 16, 72),
        ("GRAD", "Grade", 0, 0, 22),
    ):
        doc.addAxis(AxisDescriptor(tag=tag, name=name, minimum=low, default=default, maximum=high))
    shapes = masters()
    for weight, style in WEIGHTS.items():
        for size in (16, 12, 72):
            large = size == 72
            space = 12 if size == 12 else (-7 if large and weight != 390 else 0)
            normal = shapes[weight, large]
            for grade in (0, 22):
                # At Bold the two grade endpoints coincide. No synthetic emboldening.
                ink = min(700, max(500, weight + 100)) if grade else weight
                source = SourceDescriptor(name=f"{weight}-{size}-{grade}", familyName="Spears Sans",
                                          styleName=style, location={"Weight": weight,
                                                                    "Optical size": size, "Grade": grade})
                source.font = position(shapes[ink, large], normal, space)
                doc.addSource(source)
    font, _, _ = varlib_build(doc, exclude=["MVAR"])
    build.set_font_names(font, "Regular", 400, variable=True, family="Spears Sans Adaptive")
    buildStatTable(font, [
        dict(tag="wght", name="Weight", values=[dict(value=w, name=n, flags=2 if w == 400 else 0)
                                                 for w, n in WEIGHTS.items()]),
        dict(tag="opsz", name="Optical size", values=[dict(value=12, name="Small"),
             dict(value=16, name="Text", flags=2), dict(value=72, name="Headline")]),
        dict(tag="GRAD", name="Grade", values=[dict(value=0, name="Normal", flags=2),
             dict(value=22, name="Emphasis")]),
    ])
    return font


def save(font, name, desktop):
    stem = "SpearsSans-" + name
    for key, value in {1: "Spears Sans " + name, 3: "2.000;SPRS;" + stem,
                       4: "Spears Sans " + name, 6: stem, 16: "Spears Sans " + name}.items():
        font["name"].setName(value, key, 3, 1, 0x409)
    # Use the source date for identical outputs across rebuilds.
    font.recalcTimestamp = False
    font["head"].modified = font["head"].created
    if desktop:
        font.save(build.DESKTOP_DIR / (stem + ".ttf"))
    web = build.WEB_DIR / (stem + ".woff2")
    font.flavor = "woff2"
    font.save(web)
    if desktop:
        (build.DOCS_FONTS_DIR / web.name).write_bytes(web.read_bytes())
    print(web.name, web.stat().st_size, "bytes")


if __name__ == "__main__":
    full = make_font()
    text = instantiateVariableFont(full, {"wght": 400, "opsz": 16})
    save(full, "Adaptive", True)
    save(text, "Text", False)
