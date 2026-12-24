# Configuration

> Status: planned. Nothing described here is implemented yet.

## Files

| File | Content | Versioned |
|---|---|---|
| `config/trackr.toml` | Behavior: sources, tags, ranking, retention, translation, interface | example only |
| `.env` | API keys and the API token | never |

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

[providers.openrouter]
api_key_env = "OPENROUTER_API_KEY"

[[tags]]
name = "kernel"
keywords = ["linux kernel", "linus torvalds"]

[[sources]]
name = "My blog"
url = "https://example.org/feed.xml"
language = "en"
category = "news"
weight = 1.0
```

## Rules

- Changes made in the interface are written back to `trackr.toml`.
- An invalid file is rejected with the reason, and the last valid configuration stays in use.
- Keys are referenced by environment variable name and never written to `trackr.toml`.
