<div align="center">

<h1><img src="docs/assets/trackr.svg" alt="trackr." width="360"></h1>

**A self-hosted news reader for the subjects you follow.**<br>
Any language, as long as it matters. Translated by the AI provider you choose.

[![License](https://img.shields.io/badge/license-GPL--3.0-555555?labelColor=222222)](LICENSE)
![Python](https://img.shields.io/badge/backend-Python-555555?labelColor=222222&logo=python&logoColor=white)
![Go](https://img.shields.io/badge/ui-Go-555555?labelColor=222222&logo=go&logoColor=white)
![GTK](https://img.shields.io/badge/toolkit-GTK4-555555?labelColor=222222&logo=gtk&logoColor=white)
![Docker](https://img.shields.io/badge/self--host-Docker-555555?labelColor=222222&logo=docker&logoColor=white)
[![Release](https://img.shields.io/github/v/release/kristyancarvalho/trackr?color=555555&labelColor=222222)](https://github.com/kristyancarvalho/trackr/releases)
[![Website](https://img.shields.io/badge/website-trackr.kristyan.dev-555555?labelColor=222222)](https://trackr.kristyan.dev)
[![AUR](https://img.shields.io/aur/version/trackr?color=555555&labelColor=222222&logo=archlinux&logoColor=white)](https://aur.archlinux.org/packages/trackr)

</div>

## Table of contents

- [Overview](#overview)
- [Features](#features)
- [Profiles](#profiles)
- [Architecture](#architecture)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [Sources](#sources)
- [AI providers](#ai-providers)
- [Data and retention](#data-and-retention)
- [Development](#development)
- [Brand](#brand)
- [License](#license)

## Overview

trackr collects news on the subjects you follow, ranks it by relevance and shows it in a GTK desktop app. It starts with a Linux and open source profile, and you can add others. It runs on your own machine: your reading list, notes and API keys stay with you.

![trackr showing the news list and the article reader](docs/assets/screenshot.png)

> [!NOTE]
> trackr is young software. Expect rough edges and report them in the issues.

## Features

- The server runs natively on your computer, or self-hosted with Docker
- The app connects to a local or a remote server
- Profiles for different subjects, each with its own sources and tags
- A catalog of Linux and open source sources in several languages, plus your own feeds and OPML import
- Relevance ranking by rules, optionally refined by AI
- Tracking tags that follow the topics you care about
- Article translation with your own API key
- Article images
- Saved articles, kept forever
- Highlights and notes
- A single declarative configuration file

## Profiles

A profile is a subject you follow: its sources and tags. trackr comes with a Technology profile; create others at the top of the sidebar, then add feeds by address or import them from another reader.

Details: [docs/profiles.md](docs/profiles.md).

## Architecture

A Python server collects, ranks and stores articles. A GTK4 app written in Go runs on your desktop and talks to it over HTTP. Both live in this repository.

Details: [docs/architecture.md](docs/architecture.md).

## Getting started

On Arch Linux, install the app and the server from the AUR with a helper:

```bash
paru -S trackr-bin trackr-server
trackr-server start
trackr
```

With yay, use `yay -S trackr-bin trackr-server`. `trackr-bin` installs the prebuilt app in seconds; install `trackr` instead to compile it yourself, which takes several minutes.

To connect to a server running elsewhere, install only the app with `paru -S trackr-bin` and enter its address and token.

To self-host the server with Docker, follow [docs/self-hosting.md](docs/self-hosting.md).

Details: [docs/installation.md](docs/installation.md).

## Configuration

Behavior is described in `trackr.toml`. API keys are kept apart from it.

Details: [docs/configuration.md](docs/configuration.md).

## Sources

News is accepted in any language when it is relevant. The default catalog, used by the Technology profile, covers news sites, kernel, distributions, desktops, foundations, projects and security.

Details: [docs/sources.md](docs/sources.md).

## AI providers

Bring your own key: OpenRouter, Hugging Face, OpenAI, Anthropic, Google or any OpenAI-compatible endpoint. Without a key, trackr still collects and ranks news.

Details: [docs/ai-providers.md](docs/ai-providers.md).

## Data and retention

Articles stay for one week and accumulate with new ones. Anything you save, highlight or annotate is kept until you delete it.

Details: [docs/data-and-retention.md](docs/data-and-retention.md).

## Development

Work branches start from `dev` and return to it through pull requests.

Details: [docs/development.md](docs/development.md) and [CONTRIBUTING.md](CONTRIBUTING.md). To report a vulnerability, see [SECURITY.md](SECURITY.md).

## Brand

The logo is typographic: the name followed by a colored period.

Details: [docs/branding.md](docs/branding.md).

## License

[GPL-3.0](LICENSE).
