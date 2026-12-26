# Configuration

`trackr-server setup` and, for Docker, `make setup` create the configuration and credentials without replacing existing files. With the `trackr-server` package the files live in `~/.config/trackr/`, and `server.env` takes the place of `.env`.

## Files

| File | Content | Versioned |
|---|---|---|
| `config/trackr.toml` | Behavior: profiles, sources, ranking, retention, translation, interface | local |
| `.env` | API keys and the API token | never |
| `~/.config/trackr/ui.env` | Backend address and API token for the desktop app | local |

`make setup` creates both local files without replacing existing values. The backend validates the TOML document before using or saving it. Invalid updates return an error and leave the last valid configuration in place. Default feeds live in the versioned `config/default-sources.toml`; entries in `[[sources]]` add your own feeds and `disabled_sources` removes catalog entries. A source is collected when at least one [profile](profiles.md) follows it.

The authenticated `GET /config` route returns configuration without secret values. `PATCH /config` accepts partial nested updates and writes the result atomically.

## Example

```toml
[collection]
interval_minutes = 30
concurrent_requests = 8

[retention]
days = 7

[translation]
target_language = "pt-BR"
provider = "openrouter"
model = "vendor/model-name"

[providers.openrouter]
api_key_env = "OPENROUTER_API_KEY"

[[profiles]]
id = "technology"
name = "Technology"
catalog = true
sources = ["My blog"]

[[profiles.tags]]
name = "kernel"
keywords = ["linux kernel", "linus torvalds"]

[[sources]]
name = "My blog"
url = "https://example.org/feed.xml"
language = "en"
category = "news"
weight = 1.0
```

## Interface

- `ui.notifications` (default `true`): in-app and desktop notification when a collection brings new articles. Turn it off under Preferences, General, Notifications.
- `ui.hidden_sidebar` (default `[]`): sidebar items to hide, any of `new`, `saved`, `annotated`, `all`, `history`, `tags`, `sources`, `languages`. Set under Preferences, General, Sidebar.
- `ui.background` (default `false`): keep the app running when the window is closed, so notifications continue. Quit with Ctrl+Q. Notifications are only sent while the app is running.

Reading appearance (theme, font, size, line spacing, text width) is set from the reader and saved in `~/.config/trackr/reader.json`.

## Rules

- Changes made in the interface are written back to `trackr.toml`. Edits you make by hand are picked up without restarting.
- The interface language is `system`, `en` or `pt-BR`.
- Tag keywords match whole words, without regard to case.
- An invalid file is rejected with the reason, and the last valid configuration stays in use.
- Keys are referenced by environment variable name and never written to `trackr.toml`.
- Provider base URLs are optional for the built-in services and required for custom OpenAI-compatible providers.
- `make setup` writes the backend address and token to the desktop configuration with mode `0600`.
