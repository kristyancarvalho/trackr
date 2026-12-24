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

`make check` runs backend lint and strict type checks plus interface lint and vet. `make test` runs backend and Go tests. `make ui-build` compiles the native app in a container with GTK and libadwaita.

Tests use fixtures and temporary storage. They do not touch your data or reach the network or AI providers.
