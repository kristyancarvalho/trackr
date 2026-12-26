TARGETS := help setup up down logs check test server-test ui-check ui-test ui-build ui-install backup reprocess site-deps site-dev site-check site-build site-preview

SITE_PORT ?= 4321
SITE_HOST ?= 127.0.0.1
SITE_IMAGE ?= node:24
SITE_RUN = docker run --rm --init --user "$$(id -u):$$(id -g)" --env HOME=/tmp --env ASTRO_TELEMETRY_DISABLED=1 --volume "$(CURDIR):/repo" --workdir /repo/site
SITE_SERVE = $(SITE_RUN) --publish "$(SITE_HOST):$(SITE_PORT):4321" $(SITE_IMAGE)

.DEFAULT_GOAL := help
.PHONY: $(TARGETS)

help:
	@printf '%s\n' 'trackr targets:' '  setup       Create local configuration and credentials' '  up          Build and start the backend' '  down        Stop the backend' '  logs        Follow backend logs' '  check       Run static checks' '  test        Run backend, server command and interface tests' '  ui-check    Run interface static checks' '  ui-test     Run interface tests' '  ui-build    Build the desktop app' '  ui-install  Install the desktop app for this user' '  backup      Copy backend data and media' '  reprocess   Rebuild the content of stored articles' '  site-dev    Run the website with live reload' '  site-check  Type check and test the website' '  site-build  Build the website into site/dist' '  site-preview  Serve the built website' '' 'website flags: SITE_PORT=4321 SITE_HOST=127.0.0.1 SITE_IMAGE=node:24'

setup:
	@mkdir -p config "$${XDG_CONFIG_HOME:-$$HOME/.config}/trackr"
	@test -f .env || { umask 077; token="$$(openssl rand -hex 32)"; printf 'TRACKR_TOKEN=%s\n' "$$token" > .env; }
	@test -f config/trackr.toml || cp config/trackr.example.toml config/trackr.toml
	@if [ ! -f "$${XDG_CONFIG_HOME:-$$HOME/.config}/trackr/ui.env" ]; then token="$$(sed -n 's/^TRACKR_TOKEN=//p' .env)"; umask 077; printf 'TRACKR_API_URL=http://127.0.0.1:8000\nTRACKR_TOKEN=%s\n' "$$token" > "$${XDG_CONFIG_HOME:-$$HOME/.config}/trackr/ui.env"; fi
	@grep -q '^TRACKR_GID=' .env || printf 'TRACKR_GID=%s\n' "$$(id -g)" >> .env
	@chmod g+w config config/trackr.toml
	@chmod 600 .env "$${XDG_CONFIG_HOME:-$$HOME/.config}/trackr/ui.env"
	@printf '%s\n' 'Configuration is ready.'

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs --follow backend

check: ui-check
	docker compose run --build --rm backend sh -c 'ruff check src tests && mypy --strict src tests'

test: server-test
	docker compose run --build --rm backend python -m unittest discover -s /app/tests
	$(MAKE) ui-test

server-test:
	sh packaging/aur/trackr-server/test.sh

ui-check:
	docker build --target build -f ui/Dockerfile -t trackr-ui-check ./ui

ui-test:
	docker build --target build -f ui/Dockerfile -t trackr-ui-test ./ui

ui-build:
	@mkdir -p build
	docker buildx build --target export --output type=local,dest=build -f ui/Dockerfile ./ui

ui-install: ui-build
	@install -D -m 755 build/trackr "$${HOME}/.local/bin/trackr"
	@install -D -m 644 ui/data/io.github.kristyancarvalho.trackr.desktop "$${HOME}/.local/share/applications/io.github.kristyancarvalho.trackr.desktop"
	@sed -i "s|^Exec=.*|Exec=$${HOME}/.local/bin/trackr|" "$${HOME}/.local/share/applications/io.github.kristyancarvalho.trackr.desktop"
	@install -D -m 644 ui/data/io.github.kristyancarvalho.trackr.svg "$${HOME}/.local/share/icons/hicolor/scalable/apps/io.github.kristyancarvalho.trackr.svg"
	@printf '%s\n' 'Installed trackr for the current user.' 'If the icon is missing, restart your desktop shell or log in again.'

backup:
	@mkdir -p backups && chmod 770 backups
	docker compose run --rm --build --volume "$(CURDIR)/backups:/backup" backend python -m trackr.db.backup

reprocess:
	docker compose run --rm --build backend python -m trackr.articles.reprocess

site-deps:
	$(SITE_RUN) $(SITE_IMAGE) npm ci --no-fund --no-audit

site-dev: site-deps
	$(SITE_SERVE) npm run dev -- --host 0.0.0.0

site-check: site-deps
	$(SITE_RUN) $(SITE_IMAGE) npm run check

site-build: site-deps
	$(SITE_RUN) $(SITE_IMAGE) npm run build

site-preview: site-build
	$(SITE_SERVE) npm run preview -- --host 0.0.0.0
