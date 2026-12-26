# Architecture

The first local implementation includes the Python backend, GTK desktop app, configuration, feed collection, local ranking, optional AI, and annotation APIs.

## Components

```mermaid
---
config:
  theme: neutral
---
flowchart LR
  feeds([RSS and Atom sources]) --> collector
  subgraph docker [Server]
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
| `backend/` | Python service: authenticated HTTP API, collection, ranking, AI, storage and retention |
| `ui/` | Go application using GTK4 and libadwaita |
| `config/` | Default configuration and source catalog |
| `docs/` | Project documentation |
| `compose.yaml` | Local backend service, bound to loopback |
| `Makefile` | Setup, backend, interface, checks and backup commands |

## Stack

| Part | Technology |
|---|---|
| Backend | Python 3.13, FastAPI, SQLAlchemy, Alembic, APScheduler |
| Storage | SQLite with full-text search |
| Collection | httpx, feedparser, trafilatura, nh3 |
| Interface | Go, gotk4, gotk4-adwaita |

## Boundaries

- Profiles group sources and tags. The app remembers which one is open; the server collects for all of them.
- The interface holds no data of its own. It reads and writes through the API.
- The API listens on `127.0.0.1` by default and requires a token.
- Only the backend talks to news sources and AI providers.
- The desktop app shows an article in a GTK text widget, with cached images above it; it does not embed a web view. The backend turns the sanitized HTML into readable text plus formatting ranges for headings, emphasis, quotes, code and links. Highlights are anchored to that same text. Translations are shown as plain paragraphs.
- Provider keys come from the backend environment or from a private file in the data volume, and are never returned by the API.
