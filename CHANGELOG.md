# Changelog

## 0.1.3 - 2026-12-24

- Add the `trackr` package for the Arch User Repository, with the `trackr-server` command to run the backend.
- Publish releases to the AUR from GitHub Actions.
- Add issue forms and a pull request template.

## 0.1.2 - 2026-12-24

- Add a TL;DR button to the reader that summarizes the article with the configured AI, in the translation language. Summaries are saved.

## 0.1.1 - 2026-12-24

- Keep the app responsive while news is being collected: collection runs on its own thread and ranking holds the database for less time.
- Store thumbnails and reader-sized images on disk and decode them off the interface thread.
- Translate in parallel, show the text as it arrives, retry only the part that failed, and ask OpenRouter to skip reasoning.
- Make the reading progress bar thinner.

## 0.1.0 - 2026-12-24

- Add a self-hosted Python backend with SQLite, full-text search, feed collection, ranking, image cache, and retention.
- Add the GTK4 and libadwaita desktop app in Go with article filters, reading, translation, highlights, notes, and source preferences.
- Add optional bring-your-own-key translation and AI re-ranking providers.
- Add Docker and Make targets, tests, documentation, and CI.
- Redesign the interface with icons, a few help buttons, an app icon, collapsible panels, a clear selected state, unread markers, and article covers.
- Improve the reader with appearance settings, a selection menu, and a side panel that keeps notes attached to their highlights.
- Add guided AI setup in the app, with saved keys, model search, and a connection test.
- Reuse saved translations, with a translating indicator and a button to show the original.
- Add a reading progress bar, a History view, and a choice of which sidebar items are shown.
- Add new-article notifications and an optional background mode.
