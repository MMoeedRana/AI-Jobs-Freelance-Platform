# "Dawnlight" design system

One visual language for every surface: marketing, auth and the app. Tokens live in
`apps/web/src/app/globals.css` (`@theme`). JSX never uses raw hex values.

## Colour
| Token | Value | Use |
|---|---|---|
| `canvas` | `#f3ede4` | page background (warm sand) |
| `surface` / `surface-2` / `surface-3` | `#fffdf9` / `#f8f3ec` / `#f1eae0` | cards, fields, insets |
| `ink` / `ink-2` / `ink-3` / `ink-4` | `#15120f` → `#b5aba0` | text hierarchy, primary buttons, dark panels |
| `ember` | `#ff5f2e` | the single brand accent: focus, highlights, CTAs on dark |
| `peach`, `dusk` | `#ffc49a`, `#a8a2da` | atmosphere only (gradients, shader, glows) |
| `success` / `warning` / `danger` | green / amber / red + `-soft` | status |

## Type
Geist (UI), **Instrument Serif italic** for one accent word per headline, Geist Mono for eyebrows and data labels.
Display headings use `text-display` (−0.045em tracking, 0.96 line height).

## Shape and depth
Radii are 12 / 16 / 22 / 28 / 36 px, and every button is a pill. Shadows are warm and low-contrast: `soft`, `lift`, `ink`, `ember`.

## Motion signatures
| Name | Where | Notes |
|---|---|---|
| **Silk Cursor** | global | A tapered ember→dusk ribbon trail on a canvas. A spring lens squashes and stretches with velocity, wraps the exact shape of buttons, blooms into labels (`data-cursor-label`) and becomes a caret in inputs. |
| **Silk Horizon** | hero, auth | A hand-written WebGL shader: layered silk dunes over still water with a reflection. The pointer lifts the silk and scrolling warms the light. |
| **Directional ink fill** | all buttons | The fill grows from the exact point the pointer entered and leaves toward the exit point. Labels roll over to a fresh copy. |
| **Focus-pull headlines** | headings | Words rise out of blur with a stagger. `*word*` renders as the serif ember accent. |
| **Spotlight tilt** | cards | A warm light follows the pointer and the card tilts in 3D, driven by CSS variables only. |
| **Velocity marquee** | landing | Accelerates, skews and reverses with scroll velocity. |
| Magnetic, shared-layout pills, stacked sticky steps, orbit, live pipeline | various | Built on Motion springs |

Accessibility:
- `prefers-reduced-motion` disables the cursor, smooth scroll and loops; the shader renders a single static frame.
- Touch devices keep native pointers.
- A visible ember focus ring, a skip link, labelled forms, `aria-live` status and a WCAG-minded contrast palette.

## Breakpoints
| Name | Min width | Target |
|---|---|---|
| base | 320 | small mobile: single column, no horizontal scroll |
| `xs` | 376 | standard mobile: side-by-side CTAs, touch targets ≥ 44px |
| `sm` | 481 | tablet portrait: 2-column grids, drawer navigation |
| `md` | 769 | laptop: full nav bar, icon-rail sidebar |
| `xl` | 1281 | large desktop: expanded, collapsible sidebar, hero preview cards |

Containers cap at 1440px.

## Honesty rules (from the blueprint)
No fake metrics, testimonials, logos or verification badges. Illustrative UI is labelled *Demo*, *Sample data* or *Sample listings*. Every company name is fictional.
