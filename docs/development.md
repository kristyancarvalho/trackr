# Development

## Workflow

1. Create a branch from `dev`.
2. Commit as `type(scope): summary`, in English, imperative and lowercase.
3. Open a pull request to `dev`. A person merges it.
4. `main` only receives changes from `dev`. Releases are tagged `v<version>`.

Scopes: `repo`, `config`, `api`, `feeds`, `ranking`, `tags`, `ai`, `articles`, `media`, `notes`, `db`, `ui`, `docker`, `docs`, `brand`, `ci`.

## Code

- No comments, including YAML, TOML, SQL, SVG, Makefile and Dockerfile. Express intent through names and structure.
- Code and documentation in English. The interface ships in English and Brazilian Portuguese.

## Checks

| Part | Tools |
|---|---|
| Backend | ruff, mypy, Python `unittest` |
| Interface | gofmt, go vet, go test |
| Website | astro check, vitest |

`make check` runs backend lint and strict type checks plus interface lint and vet. `make test` runs backend and Go tests. `make ui-build` compiles the native app in a container with GTK and libadwaita.

Tests use fixtures and temporary storage. They do not touch your data or reach the network or AI providers.

## Website

The site in `site/` is built with Astro and TypeScript. Every target runs in a Node container, so only Docker is needed.

| Target | Does |
|---|---|
| `make site-dev` | Serve with live reload |
| `make site-check` | Type check and test |
| `make site-build` | Build into `site/dist` |
| `make site-preview` | Serve the built site |

`SITE_PORT`, `SITE_HOST` and `SITE_IMAGE` change the port (4321), the address (127.0.0.1) and the image (`node:24`).

The releases page is generated from `CHANGELOG.md` at build time. The documentation pages are in `site/src/content/docs/`, one folder per language. The screenshots are in `site/src/assets/shots/`; take them from a demo instance on a virtual display, so nothing personal appears.

## Publishing the website

The site is hosted on Vercel at `trackr.kristyan.dev`. `site/vercel.json` holds the build settings and security headers.

1. In Vercel, import the repository. Set **Root Directory** to `site` and the production branch to `main`.
2. Keep **Include source files outside of the Root Directory** enabled, because the build reads `../CHANGELOG.md`.
3. In the project settings, add the domain `trackr.kristyan.dev`.
4. In Cloudflare, create a `CNAME` record named `trackr` with the value Vercel shows, with proxy status **DNS only**.
