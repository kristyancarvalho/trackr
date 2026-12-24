# Architecture

> Status: planned. Nothing described here is implemented yet.

## Components

```mermaid
---
config:
  theme: neutral
---
flowchart LR
  feeds([RSS and Atom sources]) --> collector
  subgraph docker [Docker]
    collector[Collector] --> ranking[Ranking and tags]
    ranking --> db[(SQLite)]
    collector --> media[(Image cache)]
    api[HTTP API] --> db
    api --> media
  end
  api <--> ui[GTK4 app on the host]
  api --> ai[AI provider, your key]
```

## Repository layout

| Path | Content |
|---|---|
| `backend/` | Python service: collection, ranking, storage, translation and API |
| `ui/` | Go application using GTK4 and libadwaita |
| `config/` | Default configuration and source catalog |
| `docs/` | Project documentation |
| `compose.yaml` | Backend services |
| `Makefile` | Command interface |

## Stack

| Part | Technology |
|---|---|
| Backend | Python 3.13, FastAPI, SQLAlchemy, Alembic, APScheduler |
| Storage | SQLite with full-text search |
| Collection | httpx, feedparser, trafilatura, nh3 |
| Interface | Go, gotk4, gotk4-adwaita |

## Boundaries

- The interface holds no data of its own. It reads and writes through the API.
- The API listens on `127.0.0.1` by default and requires a token.
- Only the backend talks to news sources and AI providers.
