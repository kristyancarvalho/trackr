---
title: AI providers
description: Translation and summaries with your own account and key.
order: 4
---

No key is needed to collect, rank, read or annotate. A key is only used for translation, TL;DR and optional re-ranking, and is billed to your account.

| Provider | Variable |
|---|---|
| OpenRouter | `OPENROUTER_API_KEY` |
| Hugging Face | `HF_TOKEN` |
| OpenAI | `OPENAI_API_KEY` |
| Anthropic | `ANTHROPIC_API_KEY` |
| Google | `GEMINI_API_KEY` |
| OpenAI-compatible, such as Ollama | Your choice |

## Set it up

Open Preferences, then AI. Choose a provider, paste the key, pick a model and use **Test connection**.

## What is sent

Translation sends the title and the prose of the article; images and code stay out. TL;DR sends the title and up to 20,000 characters. Notes and highlights are never sent. Results are saved, so the same request is not paid twice.

A key saved in the app is stored in a file readable only by your user. It is not encrypted, is not part of backups and is never written to logs.
