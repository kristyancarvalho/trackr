<div align="center">

<img src="docs/assets/banner.png" alt="trackr: sniffing out Linux and open source news" width="100%">

# trackr

**A self-hosted reader for Linux and open source news.**<br>
Any language, as long as it matters. Translated by the AI provider you choose.

[![License](https://img.shields.io/badge/license-GPL--3.0-555555?labelColor=222222)](LICENSE)
![Python](https://img.shields.io/badge/backend-Python-555555?labelColor=222222&logo=python&logoColor=white)
![Go](https://img.shields.io/badge/ui-Go-555555?labelColor=222222&logo=go&logoColor=white)
![GTK](https://img.shields.io/badge/toolkit-GTK4-555555?labelColor=222222&logo=gtk&logoColor=white)
![Docker](https://img.shields.io/badge/runs%20on-Docker-555555?labelColor=222222&logo=docker&logoColor=white)
![Status](https://img.shields.io/badge/status-planning-555555?labelColor=222222)

</div>

## Table of contents

- [Overview](#overview)
- [Features](#features)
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

trackr collects news about Linux and open source software, ranks it by relevance and shows it in a GTK desktop app. It runs on your own machine: your reading list, notes and API keys stay with you.

> [!NOTE]
> trackr is in the planning stage. There is no runnable code yet. This README and [`docs/`](docs/) describe the intended design.

## Features

Everything below is planned.

- A broad default catalog of sources in several languages, plus your own feeds
- Relevance ranking by rules, optionally refined by AI
- Tracking tags that follow the topics you care about
- Article translation with your own API key
- Article images
- Saved and favorite articles, kept forever
- Highlights and notes
- A single declarative configuration file

## Architecture

A Python backend runs in Docker and collects, ranks and stores articles. A GTK4 app written in Go runs natively on your desktop and talks to it over HTTP. Both live in this repository.

Details: [docs/architecture.md](docs/architecture.md).

## Getting started

The planned requirements are Docker, `make` and a Linux desktop with GTK4 and libadwaita. A `Makefile` will be the single command interface.

Details: [docs/installation.md](docs/installation.md).

## Configuration

Behavior is described in `trackr.toml`. API keys are kept apart, in `.env`.

Details: [docs/configuration.md](docs/configuration.md).

## Sources

News is accepted in any language when it is relevant. The default catalog covers news sites, kernel, distributions, desktops, foundations, projects and security.

Details: [docs/sources.md](docs/sources.md).

## AI providers

Bring your own key: OpenRouter, Hugging Face, OpenAI, Anthropic, Google or any OpenAI-compatible endpoint. Without a key, trackr still collects and ranks news.

Details: [docs/ai-providers.md](docs/ai-providers.md).

## Data and retention

Articles stay for one week and accumulate with new ones. Anything you save, favorite, highlight or annotate is kept until you delete it.

Details: [docs/data-and-retention.md](docs/data-and-retention.md).

## Development

Work branches start from `dev` and return to it through pull requests.

Details: [docs/development.md](docs/development.md) and [CONTRIBUTING.md](CONTRIBUTING.md). To report a vulnerability, see [SECURITY.md](SECURITY.md).

## Brand

Meet Faro, the fennec fox that listens for news with those oversized ears.

Details: [docs/branding.md](docs/branding.md).

## License

[GPL-3.0](LICENSE).
