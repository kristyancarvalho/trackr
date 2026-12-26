---
title: Profiles, sources and tags
description: Choose what trackr follows.
order: 3
---

A **profile** is a subject you follow, with its own sources and tags. trackr starts with a Linux profile that follows a catalog of 67 feeds in 12 languages. Create other profiles at the top of the sidebar; the Linux one can be deleted once you have another.

## Add a feed

Use Preferences, Sources: add an address, turn on a source you already have or import the OPML file exported by another reader. In `trackr.toml`, name the source in the profile:

```toml
[[profiles]]
id = "science"
name = "Science"
sources = ["Space feed"]

[[sources]]
name = "Space feed"
url = "https://example.org/feed.xml"
language = "en"
```

## Track a topic

Tags belong to a profile and match whole words, without regard to case:

```toml
[[profiles.tags]]
name = "mars"
keywords = ["mars", "rover"]
```

## Relevance

The score combines the weight of the source, matching tags, how many sources report the same story and how recent it is. An AI provider can refine it when you turn `ranking.ai_rerank` on.
