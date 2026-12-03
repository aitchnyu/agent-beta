# Golden Bootstrap theme

Applied to the app frontend: **option A** (v2 colorblind-safe ladder). Dark mode follows the OS
`prefers-color-scheme` setting (`$color-mode-type: media-query`).

A worked example for building a Bootstrap color theme: six golden primary options (table below).
Only A ships: the palette sheet, [`ribbeans-theme.svg`](./ribbeans-theme.svg), shows A alone — the
mark, its light + dark tokens, and the wordmark in light and dark. B–F keep their gold and deep
tone in the table; their token sets and leaf sketches left with the earlier sheet.

The table and the sheet name each option's gold `$primary`. In `_bootstrap.scss`, `$primary` is
the deep tone (`#6e5708`, white text); the gold is the dark-mode emphasis and link color.

## Wheel alignment

Each option fixes a hue `h` (its gold) and derives most of the set from `h` — the rule defines each
option's own secondary/success/info base, but the shipped palettes then converged on shared
deutan-safe status colors (see the ladder below), so not every option keeps a unique hue for
warning/danger.

| Role                                  | Rule                              | Rationale                                          |
|---------------------------------------|-----------------------------------|----------------------------------------------------|
| `$secondary`                          | complement, h+185°                | maximal wheel separation from the gold             |
| `$success`                            | h+65°                             | analogous step toward green                        |
| `$info`                               | moved onto the blue axis          | rides the blue axis deutan vision preserves        |
| `$warning`                            | toward orange, then lightened     | deutan ladder: must stay light with dark ink       |
| `$danger`                             | toward red, then darkened         | deutan ladder: must stay dark with white ink       |
| `$light`, `$dark`, tints, dark tokens | hue `h`, lightness only           | keeps the option's temperature                     |

## Options

| Opt | Name           | `$primary`     | Primary text | btn deep (white text) |
|-----|----------------|----------------|--------------|-----------------------|
| A   | Accent yellow  | `#f5c211` h47  | dark ink     | `#6e5708`             |
| B   | Gold leaf      | `#d2bd4b` h51  | dark ink     | `#715e14`             |
| C   | Goldenrod      | `#cc9900` h45  | dark ink     | `#8a6d00`             |
| D   | Marigold pop   | `#f5b800` h45  | dark ink     | `#8a6600`             |
| E   | Citrus flash   | `#ffe500` h54  | dark ink     | `#756800`             |
| F   | Pale gold      | `#e8c547` h47  | dark ink     | `#715b14`             |

A is the GNOME accent yellow (the shipped mark's leaflet fill), B soft, D/E full-saturation, F the palest.

## Contrast rules (WCAG AA)

As applied in the app (`frontend/src/system/styles/_bootstrap.scss`):

- Gold primaries take **dark ink**; buttons/badges use the deepened same-hue tone for white text.
- Status trio separates by **lightness, not hue** (deutan-safe): `$danger` dark red — `#861c0b`
  family (rel-lum ≈ 0.06, white text) → `$success` mid green — `#248727` (rel-lum ≈ 0.18, white
  text; soft variant `#36ba36` with dark ink) → `$warning` light salmon — `#f9ae9c` (rel-lum ≈ 0.53,
  dark ink). Pairwise ΔL: warning sits ≥ 0.35 from both; danger↔success ≈ 0.12 apart, split by the
  white/ink text swap.
- `$info` sits on the blue axis — `#3d7a72` (white text) — preserved by deutan vision; soft accent
  variant `#549c9c` takes dark ink.
- Never signal state by color alone — pair with icons/labels (WCAG 1.4.1).

## Dark mode

Hue-kept tokens for option A (the dark strip in its card): body ~L8%, raised surface ~L13%,
text ~L90%, and a lit gold for primaries. Bootstrap mapping: `$body-bg-dark`, `$body-color-dark`,
`$border-color-dark`, `$body-secondary-bg-dark`, `$body-tertiary-bg-dark` + the same
`$theme-colors` map.

## Leaf icon styles

B–F are the earlier exploration styles, no longer drawn anywhere. They shared one trifoliate
layout: **short stalk** (8px round-cap petiole), **three leaflets** (center upright, two mirrored
at ±52°, scale 0.82; F fans at 0.9), same size across options — only the illustration style
differed. A is the shipped mark.

| Opt | Style             | Spec                                                                                                     |
|-----|-------------------|----------------------------------------------------------------------------------------------------------|
| A   | Desmodium mark    | stalk on a 45° diagonal from the top left; two side leaflets fanning from one node at ±60°, and a terminal leaflet about 1.4× their size continuing along the stalk (drawn under the top leaflet). Flat `#f5c211` fill, `#6e5708` outline, midribs `#6e5708` at 50%, side veins `#ddb33a` staggered half a spacing (each vein on one side sits between two on the other), stalk core `#d19c0a`. Each side is two cubic Béziers fitted to a traced leaf ([`demodium-trace.svg`](./demodium-trace.svg)) |
| B   | Serrated margin   | toothed (zigzag) leaflet edges, fill = primary, darker-gold outline + midrib                              |
| C   | Gradient-shaded   | smooth ovate blade, vertical light→deep gold gradient (`#e6b84d`→`#a87d0c`), thin dark outline, light midrib |
| D   | Line-art          | pale fill `#fdf3cf`, 1.4px goldenrod outline, single faint goldenrod midrib                               |
| E   | Faceted two-tone  | straight-segment polygon split along the midrib — dark half `#e0cf00`, light half `#fff763`, `#b3a600` outline |
| F   | Needle strips     | narrow crescent blades fanning wide (±48°, 0.9 scale), fill = primary, thin outline                       |

## Neutrals (shared)

Body `#ffffff`, border `#d8d2c0`, muted `#6b6656`, focus ring `#8f7a1e` (≥ 3:1 on both surfaces).

## Assets

Derived from this theme, one geometry in two stroke weights. Every copy below carries a
`MAINTAIN-CONSISTENCY brand-assets` marker: grep it and change them together (INSTRUCTIONS.md
§ MAINTAIN-CONSISTENCY markers).

Shipped with the app:

- favicon — `djangoapp/static/favicon.svg`, the bold small render (no side veins, heavy strokes),
  linked from every shell template
- home-button icon — `frontend/src/system/icons/leaf.svg`, same geometry as the favicon, on the
  navbar home link
- wordmark — `frontend/src/system/icons/wordmark.svg`: the mark beside **ribbeans** in lower case
  (Cantarell Bold, converted to outlines), shown at the top of the home page and the README.
  Its own `prefers-color-scheme` rules swap the ink to `#edeadd` and the outlines to `#9c7f0a` in
  dark mode, so the one file works on both surfaces

Docs only (not loaded by the app):

- logo — [`ribbeans-logo.svg`](./ribbeans-logo.svg), the detailed render
- palette sheet — [`ribbeans-theme.svg`](./ribbeans-theme.svg): the shipped mark, option A's light
  + dark tokens, and the wordmark in light and dark
- reference — [`demodium-trace.svg`](./demodium-trace.svg): the source photo (embedded) with the
  traced blades, stalk and veins the logo shapes were fitted to. The file name keeps the old
  spelling.
