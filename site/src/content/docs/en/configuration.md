---
title: Configuration
description: One declarative file describes how trackr behaves.
order: 2
---

With the `trackr-server` package the files live in `~/.config/trackr/`.

| File | Content |
|---|---|
| `trackr.toml` | Profiles, sources, ranking, retention, translation and interface |
| `server.env` | API token, listen address and optional AI keys |
| `ui.env` | Server address and token used by the app |

Edits made by hand are picked up without restarting. An invalid file is rejected with the reason, and the last valid one stays in use.

## Example

```toml
[collection]
interval_minutes = 30

[retention]
days = 7

[translation]
target_language = "pt-BR"
provider = "openrouter"
model = "vendor/model-name"

[[profiles]]
id = "technology"
name = "Technology"
catalog = true

[[profiles.tags]]
name = "kernel"
keywords = ["linux kernel", "linus torvalds"]
```

## Interface

| Key | Default | Effect |
|---|---|---|
| `ui.language` | `system` | `system`, `en` or `pt-BR` |
| `ui.notifications` | `true` | Notify when a collection brings new articles |
| `ui.background` | `false` | Keep running when the window is closed; quit with Ctrl+Q |
| `ui.hidden_sidebar` | `[]` | Sidebar items to hide |

Theme, font, size, spacing and text width are set from the reader itself.
