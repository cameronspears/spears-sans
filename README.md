<p align="center">
  <a href="https://cameronspears.github.io/spears-sans/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/specimen-dark.png" />
      <source media="(prefers-color-scheme: light)" srcset="./assets/specimen-light.png" />
      <img alt="Spears Sans in four weights with similar letters and digits, italic prices, and an all-caps headline in Spears Display" src="./assets/specimen-light.png" />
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

Spears Sans is a screen typeface for prices, order IDs, and small text. Spears Display is its all-caps companion for headlines.

- **Spears Sans** combines [Geist Sans](https://vercel.com/font) with select characters from [Atkinson Hyperlegible Next](https://www.brailleinstitute.org/freefont). Compare `Il1` and `O0`. The capital `I` has bars, the lowercase `l` has a curved tail, and the `1` has a foot. The zero is narrower than the `O`.
- **Spears Display** shows `Café` as `CAFÉ` and `Straße` as `STRASSE`. The font draws capitals without changing the text you type.

Sans comes in Regular, Medium, SemiBold, and Bold, each with an italic. The two variable fonts cover weights 400 to 700. Turn on tabular numbers to give every digit the same width within a weight and style.

## What's new in Spears Display 1.100

We redrew 16 capitals. Look for the straight leg on `R`, the level ends of `E`, and the round `O` in [the demo](https://cameronspears.github.io/spears-sans/#display-heading). We also evened out the gap above 26 accented letters, including `É`, `Î`, and `Ñ`. The family name and filenames stayed the same.

## How to get started

Try the [demo](https://cameronspears.github.io/spears-sans/), then choose desktop or web fonts.

### Desktop (macOS, Windows, and Linux)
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
Import [`css/spears-sans.css`](css/spears-sans.css) (and [`css/spears-display.css`](css/spears-display.css) for hero headlines) and set:

```css
h1 {
  font-family: 'Spears Display', 'Spears Sans', sans-serif;
  line-height: 0.96;
  letter-spacing: -0.015em;
}

body {
  font-family: 'Spears Sans', system-ui, -apple-system, sans-serif;
}

/* Aligned numbers for dashboards and price tables */
.price {
  font-variant-numeric: tabular-nums;
}
```

---

## Spacing checks

Compared with [build aa67eec](https://github.com/cameronspears/spears-sans/commit/aa67eec), overlaps fell from 3,443 to 0 at normal spacing and from 5,310 to 0 at tight spacing. [See the letters and prices before and after](assets/spacing-proof.png).

The [audit](scripts/audit.py) checks the nine fixed desktop styles. It pairs each letter and digit with every other one and with itself. The set includes A–Z, a–z, 0–9, and the letters from `À` through `ÿ`. For Display it uses capitals and digits only.

| Font | Pairs checked | Normal spacing | Tight spacing | Letter spacing for tight test |
| --- | ---: | ---: | ---: | ---: |
| Spears Sans, 4 weights in upright and italic | 123,008 | 0 overlaps | 0 overlaps | `-0.04em` |
| Spears Display | 4,356 | 0 overlaps | 0 overlaps | `-0.015em` |

[HarfBuzz](https://harfbuzz.github.io/) positions each pair. The audit approximates each curve with 12 straight segments and checks whether the outlines touch or cross. We haven't tested reading speed or accuracy with readers.

## Technical details

### How Spears Sans matches the source fonts

Measuring both source fonts at weight `400` shows why a plain merge looks wrong:

| Property | Geist Sans (400) | Atkinson Next (400) | Spears Sans (400) |
| --- | --- | --- | --- |
| Cap height | `710u` | `668u` *(6.3% shorter)* | **`710u`** *(exact match)* |
| Vertical stem (`H`) | `86.0u` | `99.9u` scaled *(16% heavier)* | **`86.0u`** *(Atkinson solved at `wght=338.4`, 0.0% error)* |
| Tabular numerals (`tnum`) | `600u` | `648u` | **`600u`** *(swapped digits centered to the unit)* |
| Outer corner radius | `0u` (sharp) | `0u` (sharp) | **`20.6u`** *(0.24× stem thickness)* |

Every weight is solved on its own, so Regular, Medium, SemiBold, and Bold stay consistent from `12px` captions to `72px` headlines.

### Weights and file sizes

Sizes are approximate. Regular and SemiBold together take 34.3 KiB on the web. Spears Display takes 22.2 KiB on the web and 43.2 KiB on desktop.

| Weight | Style | Geist Stem | Solved Atkinson `wght` (per letter) | Outer Corner Radius | Tabular Digit Width | Web (`.woff2`) | Desktop (`.ttf`) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `400` | Regular | `86.0u` | `338–399` | `20.6u` | `600u` | `16.7 KiB` | `46.2 KiB` |
| `500` | Medium | `108.0u` | `436–497` | `25.9u` | `612u` | `17.6 KiB` | `46.7 KiB` |
| `600` | SemiBold | `130.0u` | `540–638` | `31.2u` | `624u` | `17.6 KiB` | `46.8 KiB` |
| `700` | Bold | `152.0u` | `660–756` | `36.5u` | `636u` | `18.0 KiB` | `46.8 KiB` |
| `400–700` | **Variable (`SpearsSans[wght]`)** | `86–152u` | continuous | `20.6–36.5u` | `600–636u` | **`49.2 KiB`** | **`118.4 KiB`** |
| `400–700` | **Variable Italic (`SpearsSans-Italic[wght]`)** | `86–152u` | continuous | `20.6–36.5u` | `600–636u` | **`55.0 KiB`** | **`126.6 KiB`** |

The four static italics range from 18.4 to 19.8 KiB each on the web.

### Character changes

| Character(s) | What changed | Why |
| --- | --- | --- |
| `I`, `l`, `1` | Serifed `I`, curved-tail `l`, flagged & footed `1` | Gives each character a distinct shape |
| `0` vs `O` | Clean narrow oval `0` (0.86× width of round `O`) | Instant separation without slash clutter |
| `6`, `9` | Open counters and angled tails | Readable at a glance in dense price tables |
| `Q`, `J` | Sweeping `Q` tail, top-barred `J` | Distinguishes them from `O`, `I`, or `l` |
| `q` | Subtle angled foot | Breaks mirror symmetry with `p`, `b`, and `d` |
| `0`–`9` | Equal widths with `tnum` on | Keeps prices aligned in upright and italic text |
| `i`, `j`, `.`, `,`, `:`, `!`, `?` | Circular dots + smooth G1 Bézier outer corners | Softens cold Swiss geometry without losing crispness |
| `12:30`, `400-700`, `(100%)` | Case-sensitive punctuation (`case`) + automatic `calt` | Automatically lifts `:`, `-`, `–`, `—`, and brackets to cap center next to digits & uppercase |
| `⌘`, `⇧`, `⌥`, `⌃`, `⏎`, `⌫`, `✓`, `✕` | Weight-matched native UI & macOS keycap symbols | Zero system-font fallback in command palettes and status pills |
| `Italic` (400–700) | Built on Geist's drawn italic, with Atkinson Italic look-alikes | Real italics, not a slanted upright |

### Rebuild and verify

The build scripts for [Sans](scripts/build.py) and [Display](scripts/build_display.py) download missing source fonts into `sources/`. Run these commands from the project folder.

```bash
python3 -m pip install fonttools brotli shapely
python3 scripts/build.py
python3 scripts/build_display.py
python3 scripts/audit.py
```

The audit checks all 22 desktop and web files. To repeat the [spacing checks](#spacing-checks) on the fixed desktop styles, install HarfBuzz with its `hb-shape` command and run `python3 scripts/audit.py --spacing`.

### Check copies in other projects

Run `python3 scripts/audit.py --copies copies.csv` before a release. The audit uses
[GitHub CLI](https://cli.github.com/) to compare the files on each project’s default branch
with the fonts in this checkout. It reports missing or changed copies and leaves every project untouched.

Keep your inventory outside the repository. Replace these example paths with your own.
For fonts embedded in CSS, count the WOFF2 entries from 1.

```csv
repository,location,matching_source
owner/project,public/SpearsSans.woff2,fonts/web/SpearsSans[wght].woff2
owner/project,theme.css @font-face 1,fonts/web/SpearsSans-Regular.woff2
```

---

## License

Spears Sans is open source under the **SIL Open Font License, Version 1.1** ([`OFL.txt`](OFL.txt)). You can use it, change it, and ship it in personal or commercial work.

It's built on three open-source typefaces, which use the same license:
- **[Geist and Geist Italic](https://vercel.com/font)** - Copyright 2023 Vercel Inc. and 2024 The Geist Project Authors (SIL OFL 1.1)
- **[Atkinson Hyperlegible Next](https://www.brailleinstitute.org/freefont)** - Copyright 2024 Braille Institute of America, Inc. (SIL OFL 1.1)
- **[Bowlby One](https://fonts.google.com/specimen/Bowlby+One)** - Copyright 2011 Vernon Adams (SIL OFL 1.1, base for Spears Display)
