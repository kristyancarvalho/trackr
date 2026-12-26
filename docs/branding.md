# Branding

## Logo

The logo is the wordmark `trackr.`: the name followed by a period in a different color. There is no mascot or banner. The app icon is the `t` and the period on a black rounded square, used where the desktop needs a square image.

| File | Use |
|---|---|
| [`assets/trackr.svg`](assets/trackr.svg) | README and any brand material |
| [`../ui/data/io.github.kristyancarvalho.trackr.svg`](../ui/data/io.github.kristyancarvalho.trackr.svg) | Application menu and notifications |

The text is stored as outlines, so no font needs to be installed. The word turns white when the reader prefers a dark color scheme.

## Colors

Only the period has color. Everything else is black, white and gray.

| Name | Hex | Use |
|---|---|---|
| Ember | `#E4733A` | The period |
| Black | `#111111` | Word on light backgrounds |
| White | `#FFFFFF` | Word on dark backgrounds |
| Light gray | `#C9C9C9` | Secondary text on black |
| Gray | `#808080` | Details |

## Typography

The wordmark is set in Space Grotesk Bold, under the SIL Open Font License.

## Voice

Curious, direct and light. Short sentences, no hype.

Tagline: "A self-hosted news reader for the subjects you follow." The Technology profile, mostly Linux and open source, is the starting point, not the limit.

## Usage

- Write the name in lowercase.
- Do not stretch, rotate or recolor the wordmark.
- Leave clear space of at least the height of the letter `r` around it.

## Website design system

The site is named "night reader": the app's dark layered panels, read at night.

| Token | Value | Use |
|---|---|---|
| `--night` | `#141416` | Page background |
| `--surface`, `--raised` | `#1C1C1F`, `#252529` | Cards and selected items |
| `--ink`, `--ink-soft`, `--ink-muted` | `#F4F4F5`, `#C9C9CD`, `#9B9BA3` | Text |
| `--ember` | `#E4733A` | The logo period, highlighted phrases, primary buttons |

On the site, ember is kept for what deserves attention: the headline phrase, primary actions and the newest release. Sections are not marked with dots.

| Font | Use |
|---|---|
| Space Grotesk | Titles |
| Source Serif 4 | Reading text |
| Inter | Interface |
| JetBrains Mono | Code, and nothing else |

Fonts are served by the site itself. Corners are rounded, shadows are soft, text meets AA contrast and animation follows the reduced motion preference. The tokens are in [`../site/src/styles/tokens.css`](../site/src/styles/tokens.css).
