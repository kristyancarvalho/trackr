---
title: Sources and tags
description: Choose what trackr follows.
order: 3
---

trackr ships with a catalog of 67 feeds in 12 languages: news sites, kernel, distributions, desktops, foundations, projects and security. You can turn any of them off and add your own.

## Add a feed

Use Preferences, Sources, or write it in `trackr.toml`:

```toml
[[sources]]
name = "My blog"
url = "https://example.org/feed.xml"
language = "en"
category = "news"
weight = 1.0
```

## Track a topic

Tags match whole words, without regard to case:

```toml
[[tags]]
name = "wayland"
keywords = ["wayland", "compositor"]
```

## Relevance

The score combines the weight of the source, matching tags, how many sources report the same story and how recent it is. An AI provider can refine it when you turn `ranking.ai_rerank` on.
