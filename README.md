<p align="center">
  <a href="https://cameronspears.github.io/spears-sans/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/specimen-dark.png" />
      <source media="(prefers-color-scheme: light)" srcset="./assets/specimen-light.png" />
      <img alt="Spears Sans type specimen showing Regular, Medium, SemiBold, and Bold weights, hyperlegible look-alike characters (Il1 O0 69 QJ q), circular dots, and aligned tabular numbers" src="./assets/specimen-light.png" />
    </picture>
  </a>
</p>

<p align="center">
  <strong><a href="https://cameronspears.github.io/spears-sans/">Try the live interactive demo &rarr;</a></strong>
  &nbsp;&middot;&nbsp;
  <a href="./fonts/desktop/">Download Desktop (.ttf)</a>
  &nbsp;&middot;&nbsp;
  <a href="./fonts/web/">Download Web (.woff2)</a>
</p>

# Spears Sans

**Sharp Swiss geometry. Unmistakable look-alikes. Subtle tactile warmth.**

Spears Sans is an open-source UI typeface designed for interfaces where speed, visual polish, and zero-mistake legibility all matter at once — dashboards, price tables, trading tools, and dense web apps.

It combines three ideas into one cohesive font:

1. **Geist Sans's crisp structure** — tight, modern Swiss proportions and clean rhythm across UI copy and headings.
2. **Atkinson Hyperlegible's unmistakable characters** — the classic look-alike traps (`I l 1`, `O 0`, `6 9`, `Q J`, `q`) are transplanted from Atkinson Hyperlegible Next and **mathematically stem-matched** using Atkinson's continuous variable weight axis, so they never look heavier or shorter than the letters next to them.
3. **Warm, tactile corner softness** — circular dots on `i`, `j`, and punctuation, plus true de Casteljau quadratic-Bézier subdivision and tangent-continuous (G1) corner fillets on outer corners only (keeping inner junctions sharp so small numbers never blur, and curved ends like `g`, `s`, `a`, `c`, `e`, `3`, and `5` smooth with zero kinks).

---

## Why not just mix two fonts?

Naive font merges look like a ransom note. Measuring both source fonts at weight `400` explains why:

| Property | Geist Sans (400) | Atkinson Next (400) | Spears Sans (400) |
| --- | --- | --- | --- |
| Cap height | `710u` | `668u` *(6.3% shorter)* | **`710u`** *(exact match)* |
| Vertical stem (`H`) | `86.0u` | `99.9u` scaled *(16% heavier)* | **`86.0u`** *(Atkinson solved at `wght=338.4`, 0.0% error)* |
| Look-alike clarity (`Il1 O0 69`) | Minimal | High | **High** |
| Tabular numerals (`tnum`) | `600u` | `648u` | **`600u`** *(swapped digits centered to the unit)* |
| Outer corner radius | `0u` (sharp) | `0u` (sharp) | **`20.6u`** *(0.24× stem thickness)* |

Every weight is solved independently so Regular, Medium, SemiBold, and Bold stay optically unified from `12px` captions to `72px` headlines.

---

## Weights & Optical Spec

| Weight | Style | Geist Stem | Solved Atkinson `wght` | Outer Corner Radius | Tabular Digit Width | Web (`.woff2`) | Desktop (`.ttf`) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `400` | Regular | `86.0u` | `338.4` | `20.6u` | `600u` | `14.4 KB` | `38.6 KB` |
| `500` | Medium | `108.0u` | `436.3` | `25.9u` | `612u` | `15.0 KB` | `38.7 KB` |
| `600` | SemiBold | `130.0u` | `548.7` | `31.2u` | `624u` | `15.0 KB` | `38.7 KB` |
| `700` | Bold | `152.0u` | `681.3` | `36.5u` | `636u` | `15.2 KB` | `38.6 KB` |
| `400–700` | **Variable (`SpearsSans[wght]`)** | `86–152u` | continuous | `20.6–36.5u` | `600–636u` | **`43.1 KB`** | **`103.1 KB`** |
| `400–700` | **Variable Italic (`SpearsSans-Italic[wght]`)** | `86–152u` | continuous | `20.6–36.5u` | `600–636u` | **`46.3 KB`** | **`106.4 KB`** |

A two-weight static UI setup (`400` + `600`) ships in **29.4 KB total**; the single **Variable Font** covers every weight from `400` to `700` (including intermediate optical weights like `450` for dark mode) in **43.1 KB**. True static italics (`Italic`, `Medium Italic`, `SemiBold Italic`, `Bold Italic`) are also included (`15.4–16.3 KB` each).

---

## Character Recipe

| Character(s) | What changed | Why |
| --- | --- | --- |
| `I`, `l`, `1` | Serifed `I`, curved-tail `l`, flagged & footed `1` | Eliminates the #1 sans-serif reading error |
| `0` vs `O` | Clean diagonal slash on `0`; open Geist `O` | Instant separation in IDs, codes, and prices |
| `6`, `9` | Open counters and angled tails | Readable at a glance in dense price tables |
| `Q`, `J` | Sweeping `Q` tail, top-barred `J` | Never confused with `O`, `I`, or `l` |
| `q` | Subtle angled foot | Breaks mirror symmetry with `p`, `b`, and `d` |
| `0.tf`, `1.tf`, `6.tf`, `9.tf` | Centered inside Geist's exact `tnum` width | Keeps `tabular-nums` columns aligned to the subpixel |
| `i`, `j`, `.`, `,`, `:`, `!`, `?` | Circular dots + smooth G1 Bézier outer corners | Softens cold Swiss geometry without losing crispness |
| `12:30`, `400-700`, `(100%)` | Case-sensitive punctuation (`case`) + automatic `calt` | Automatically lifts `:`, `-`, `–`, `—`, and brackets to cap center next to digits & uppercase |
| `⌘`, `⇧`, `⌥`, `⌃`, `⏎`, `⌫`, `✓`, `✕` | Weight-matched native UI & macOS keycap symbols | Zero system-font fallback in command palettes and status pills |
| `Italic` (400–700) | Atkinson Italic look-alikes + -12° Swiss slant | Real italics without synthetic browser slanting |

---

## Quick Start

### Desktop (macOS / Windows / Linux)
Download the `.ttf` files from [`fonts/desktop/`](fonts/desktop/) and install them with Font Book (macOS) or your system font manager.

### Next.js (`next/font/local`)
Copy the `.woff2` files you need from [`fonts/web/`](fonts/web/) into `app/fonts/`:

```tsx
import localFont from 'next/font/local';

const spearsSans = localFont({
  src: [
    { path: './fonts/SpearsSans-Regular.woff2', weight: '400', style: 'normal' },
    { path: './fonts/SpearsSans-SemiBold.woff2', weight: '600', style: 'normal' },
  ],
  display: 'fallback',
  variable: '--font-spears-sans',
});
```

### Plain CSS
Import [`css/spears-sans.css`](css/spears-sans.css) and set:

```css
body {
  font-family: 'Spears Sans', system-ui, -apple-system, sans-serif;
}

/* Aligned numbers for dashboards and price tables */
.price {
  font-variant-numeric: tabular-nums;
}
```

---

## Rebuilding & Customizing

Everything in this repo is generated reproducibly by [`scripts/build.py`](scripts/build.py). Want sharper corners, rounder corners, or a different set of swapped letters? Edit the constants in `scripts/build.py` and run:

```bash
pip install fonttools brotli
python3 scripts/build.py
python3 scripts/audit.py --render   # verifies all 20 font files (0u overshoot, features, symbols, VF)
```

The script automatically downloads the official open-source Geist Sans and Atkinson Hyperlegible Next variable fonts from Google Fonts, solves the optical weight match, rounds exterior corners via de Casteljau Bézier subdivision and G1 fillets, subsets to Basic Latin + Latin-1 + UI punctuation/arrows/math, and outputs both `.woff2` and `.ttf` files.

---

## License & Attribution

Spears Sans is released under the **SIL Open Font License, Version 1.1** ([`OFL.txt`](OFL.txt)). You can use, embed, modify, and redistribute it freely in personal and commercial projects.

Built with gratitude on top of two extraordinary open-source typefaces:
- **[Geist](https://vercel.com/font)** — Copyright 2023 Vercel Inc. (SIL OFL 1.1)
- **[Atkinson Hyperlegible Next](https://www.brailleinstitute.org/freefont)** — Copyright 2024 Braille Institute of America, Inc. (SIL OFL 1.1)
