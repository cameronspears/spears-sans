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

Spears Sans is a typeface for screens where a misread character costs you something – a wrong price, a wrong order ID, a wrong trade. It looks like a sharp, modern Swiss sans. It reads like a font built for legibility. You don't have to pick one.

## Why it exists

Most UI fonts look great until you're squinting at `Il1O0` in a support ticket at 2am. Fonts built for legibility fix that, but they can look out of place in a modern product.

Spears Sans takes the structure of Geist Sans and swaps in the look-alike letters from Atkinson Hyperlegible Next. Smashing two fonts together usually gives you a ransom note, so every borrowed letter is reweighted and resized to match the letters next to it, at every weight.

## What makes it different

- **Look-alikes you can't mix up** - `I` has serifs, `l` has a tail, `1` has a flag, and `0` is a clean narrow oval distinct from round `O`. `6`, `9`, `J`, and `q` get the same treatment.

- **No ransom-note effect** - Borrowed letters match Geist's cap height and stroke thickness exactly, so nothing looks heavier or shorter than its neighbors.

- **A little warmth** - Dots are round and outer corners are softly rounded. Inner corners stay sharp, so small numbers don't blur.

- **Numbers that line up** - Tabular figures keep price columns aligned to the pixel.

- **Punctuation that fits** - Colons, dashes, and brackets move up to sit centered next to numbers and capitals, so `12:30` looks right without any extra work.

- **Keyboard symbols built in** - `⌘ ⇧ ⌥ ⌃ ⏎ ⌫ ✓ ✕` match the font's weight, so your command palette doesn't fall back to a system font.

- **Real italics** - They're drawn, not slanted by the browser.

## What you get

- **Spears Sans:** Four weights (Regular, Medium, SemiBold, and Bold), each with a matching italic, plus variable fonts covering 400 to 700. A typical two-weight setup is 31.4 KB; the upright variable font is 45.7 KB.
- **Spears Display:** A chunky, hand-cut poster headline companion (`29.0 KB` web / `61.9 KB` desktop) built to pair above Spears Sans, with the same warm outer corners, clean narrow zero, centered punctuation, and 4,117 optical kerning pairs.

## How to get started

Try the [live demo](https://cameronspears.github.io/spears-sans/), then pick your setup below.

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

## Technical details

This part is for type nerds. Skip it if you only want to use the font.

### How the two fonts are matched

Measuring both source fonts at weight `400` shows why a plain merge looks wrong:

| Property | Geist Sans (400) | Atkinson Next (400) | Spears Sans (400) |
| --- | --- | --- | --- |
| Cap height | `710u` | `668u` *(6.3% shorter)* | **`710u`** *(exact match)* |
| Vertical stem (`H`) | `86.0u` | `99.9u` scaled *(16% heavier)* | **`86.0u`** *(Atkinson solved at `wght=338.4`, 0.0% error)* |
| Look-alike clarity (`Il1 O0 69`) | Minimal | High | **High** |
| Tabular numerals (`tnum`) | `600u` | `648u` | **`600u`** *(swapped digits centered to the unit)* |
| Outer corner radius | `0u` (sharp) | `0u` (sharp) | **`20.6u`** *(0.24× stem thickness)* |

Every weight is solved on its own, so Regular, Medium, SemiBold, and Bold stay consistent from `12px` captions to `72px` headlines.

### Weights and file sizes

| Weight | Style | Geist Stem | Solved Atkinson `wght` (per letter) | Outer Corner Radius | Tabular Digit Width | Web (`.woff2`) | Desktop (`.ttf`) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `400` | Regular | `86.0u` | `338–399` | `20.6u` | `600u` | `14.3 KB` | `38.6 KB` |
| `500` | Medium | `108.0u` | `436–497` | `25.9u` | `612u` | `15.1 KB` | `38.7 KB` |
| `600` | SemiBold | `130.0u` | `540–638` | `31.2u` | `624u` | `15.1 KB` | `38.7 KB` |
| `700` | Bold | `152.0u` | `660–756` | `36.5u` | `636u` | `15.2 KB` | `38.6 KB` |
| `400–700` | **Variable (`SpearsSans[wght]`)** | `86–152u` | continuous | `20.6–36.5u` | `600–636u` | **`43.0 KB`** | **`103.1 KB`** |
| `400–700` | **Variable Italic (`SpearsSans-Italic[wght]`)** | `86–152u` | continuous | `20.6–36.5u` | `600–636u` | **`48.5 KB`** | **`110.1 KB`** |

A two-weight static UI setup (`400` + `600`) ships in **29.4 KB total**; the single **Variable Font** covers every weight from `400` to `700` (including intermediate optical weights like `450` for dark mode) in **43.0 KB**. True static italics (`Italic`, `Medium Italic`, `SemiBold Italic`, `Bold Italic`) are also included (`16.0–17.0 KB` each).

Each borrowed letter gets its own Atkinson weight, solved so its stroke matches the Geist letter it replaces, at every weight and in both styles: every one lands within 1.7% (it was up to 14% when only `H` was matched).

### Character changes

| Character(s) | What changed | Why |
| --- | --- | --- |
| `I`, `l`, `1` | Serifed `I`, curved-tail `l`, flagged & footed `1` | Eliminates the #1 sans-serif reading error |
| `0` vs `O` | Clean narrow oval `0` (0.86× width of round `O`) | Instant separation without slash clutter |
| `6`, `9` | Open counters and angled tails | Readable at a glance in dense price tables |
| `Q`, `J` | Sweeping `Q` tail, top-barred `J` | Never confused with `O`, `I`, or `l` |
| `q` | Subtle angled foot | Breaks mirror symmetry with `p`, `b`, and `d` |
| `0.tf`, `1.tf`, `6.tf`, `9.tf` | Centered inside Geist's exact `tnum` width | Keeps `tabular-nums` columns aligned to the subpixel |
| `i`, `j`, `.`, `,`, `:`, `!`, `?` | Circular dots + smooth G1 Bézier outer corners | Softens cold Swiss geometry without losing crispness |
| `12:30`, `400-700`, `(100%)` | Case-sensitive punctuation (`case`) + automatic `calt` | Automatically lifts `:`, `-`, `–`, `—`, and brackets to cap center next to digits & uppercase |
| `⌘`, `⇧`, `⌥`, `⌃`, `⏎`, `⌫`, `✓`, `✕` | Weight-matched native UI & macOS keycap symbols | Zero system-font fallback in command palettes and status pills |
| `Italic` (400–700) | Built on Geist's drawn italic, with Atkinson Italic look-alikes | Real italics, not a slanted upright |

### How to rebuild or customize it

Everything in this repo is generated reproducibly by [`scripts/build.py`](scripts/build.py). Want sharper corners, rounder corners, or a different set of swapped letters? Edit the constants in `scripts/build.py` and run:

```bash
pip install fonttools brotli
python3 scripts/build.py
python3 scripts/build_display.py
python3 scripts/audit.py --render   # verifies all 22 font files (Spears Sans + Spears Display)
```

The script automatically downloads the official open-source Geist Sans and Atkinson Hyperlegible Next variable fonts from Google Fonts, solves the optical weight match, rounds exterior corners via de Casteljau Bézier subdivision and G1 fillets, subsets to Basic Latin + Latin-1 + UI punctuation/arrows/math, and outputs both `.woff2` and `.ttf` files.

---

## License

Spears Sans is open source under the **SIL Open Font License, Version 1.1** ([`OFL.txt`](OFL.txt)). You can use it, change it, and ship it in personal or commercial work.

It's built on three open-source typefaces, which use the same license:
- **[Geist and Geist Italic](https://vercel.com/font)** - Copyright 2023 Vercel Inc. and 2024 The Geist Project Authors (SIL OFL 1.1)
- **[Atkinson Hyperlegible Next](https://www.brailleinstitute.org/freefont)** - Copyright 2024 Braille Institute of America, Inc. (SIL OFL 1.1)
- **[Bowlby One](https://fonts.google.com/specimen/Bowlby+One)** - Copyright 2011 Vernon Adams (SIL OFL 1.1, base for Spears Display)
