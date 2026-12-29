# Changelog

## 0.5.2 - 2026-12-28

- Fix editing or deleting a tag being undone when another change or a collection was still ranking the articles.
- Adding, editing and deleting tags now answers right away: articles are ranked again in the background and the app refreshes when it finishes.
- The app confirms a saved tag, and the article list follows a renamed tag or leaves a deleted one.

## 0.5.1 - 2026-12-26

- Fix `trackr-server backup` failing with "disk I/O error" when `/tmp` is nearly full: the backup is now built inside the backups directory.
- New screenshots on the site and in the README.

## 0.5.0 - 2026-12-26

- The server uses much less memory. Features, sources, images and retention are unchanged.

| Server memory (benchmark, average of two runs) | 0.4.2 | 0.5.0 | Change |
|---|---|---|---|
| Peak while collecting | 437 MB | 337 MB | -23% |
| After a collection | 375 MB | 191 MB | -49% |
| Peak while ranking | 398 MB | 200 MB | -50% |
| Peak opening large images in the reader | 1367 MB | 392 MB | -71% |
| At rest after all of the above | 412 MB | 195 MB | -53% |
| Ranking time | 12.5 s | 4.9 s | -61% |

- At startup the server still takes about 200 MB, and the benchmark collects in the same time as before.
- Fewer sources are processed at once, so a collection limited by a slow network can take longer.
- Measure it with `python backend/benchmarks/memory.py`: 90 local sources, 2400 articles and 1800 images, no internet needed.

## 0.4.2 - 2026-12-26

- Rename the starting profile from Linux to Technology; the app shows it as Tecnologia in Portuguese. A profile you renamed keeps your name.

## 0.4.1 - 2026-12-26

- Fix a crash when switching profiles in the sidebar.

## 0.4.0 - 2026-12-26

- Add profiles: each one follows its own sources and tags. Switch them at the top of the sidebar; Saved, Annotated and History are kept per profile.
- Import feeds from another reader with an OPML file.
- trackr is now presented as a reader for any subject. The Linux catalog is the starting profile, and can be deleted once you have another.
- Remove favorites. Favorite articles become saved ones.
- The first start turns your `trackr.toml` into the Linux profile and keeps a copy in `trackr.toml.bak`.
- Update the app and the server together: they no longer work with older versions. Back up first with `trackr-server backup`.

## 0.3.0 - 2026-12-25

- Show article images inside the text, in the order the page has them, at a moderate size. Click one to see it large.
- Keep code blocks intact and keep inline commands inside their sentence.
- Highlight code by language, with colors for every reading theme.
- Leave images and code out of what is sent for translation, and keep them in the translated article.
- Add `trackr-server reprocess` and `make reprocess` to rebuild stored articles. Articles with highlights or translations are not changed.
- Update the app and the server together: an older app shows a placeholder where each image goes.

## 0.2.0 - 2026-12-25

- Split the AUR packages into `trackr`, the app, and `trackr-server`, the server.
- Add `trackr-bin`, the app prebuilt for x86_64.
- `trackr-server` runs natively as a systemd user service, without Docker.
- Choose a local or remote server in Preferences; the app starts a stopped local server.
- Docker is now only for self-hosting, with `TRACKR_BIND` to accept other computers.
- Fix the 0.1.3 package, which was installed without the default source catalog.
- Fix the menu icon of source installs when `~/.local/bin` is not in the desktop's PATH.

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
