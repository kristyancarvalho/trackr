# AI providers

trackr uses your provider account and key. No key is required for collection, local ranking, reading, or annotations.

| Provider | Environment variable | API |
|---|---|---|
| OpenRouter | `OPENROUTER_API_KEY` | OpenAI-compatible chat completions at `/api/v1/chat/completions` |
| Hugging Face | `HF_TOKEN` | OpenAI-compatible chat completions at `/v1/chat/completions` |
| OpenAI | `OPENAI_API_KEY` | Chat completions at `/v1/chat/completions` |
| Anthropic | `ANTHROPIC_API_KEY` | Messages at `/v1/messages` |
| Google | `GEMINI_API_KEY` | Gemini `generateContent` |
| OpenAI-compatible | Chosen in configuration | Configurable base URL and environment variable |

The selected model is required and has no built-in default. OpenAI-compatible services such as Ollama can use a local base URL.

## Set up in the app

Open Preferences, then AI. Choose a provider, paste the key, pick a model from the searchable list, and use Test connection. The test sends a very small request to the provider, which may be billed to your account. Translate opens this page when AI is not configured yet.

## Translation

Use Translate from an article. The article is translated in parts, up to three requests at a time, and the text appears as each part arrives. A part that fails is retried, waiting when the provider rate limits. On OpenRouter, trackr asks reasoning models to skip reasoning when they allow it. A bar shows that the translation is in progress and then offers Show original. trackr caches the result by article and target language: a saved translation is shown again without contacting the provider, even after a restart. Paragraphs and the title are translated separately; article images remain available in the reader. Notes and highlights are never included in provider requests. The original text is unchanged.

The app uses OpenAI-compatible chat completions for OpenRouter, Hugging Face, OpenAI, and custom providers. Anthropic and Google use their native messages APIs. Refer to the provider documentation for supported model names and account limits: [OpenRouter](https://openrouter.ai/docs/quickstart), [Hugging Face Inference Providers](https://huggingface.co/docs/inference-providers/index), [OpenAI](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create), [Anthropic](https://platform.claude.com/docs/en/api/messages), and [Gemini](https://ai.google.dev/api/generate-content).

## TL;DR

The TL;DR button above an article asks the configured provider for three to five points in the translation language. Only the title and up to 20,000 characters of the article are sent; notes and highlights are not. The summary is saved and shown again without a new request. It may be wrong: check the article.

## AI re-ranking

Rule-based ranking always runs first. AI re-ranking is off by default. When enabled, trackr sends article titles and short summaries to the selected provider, stores returned scores, and limits requests to 100 articles per day. Usage is tracked in SQLite.

## Keys and privacy

A key can be saved in the app or set in `.env`; pass custom variable names through `providers.<name>.api_key_env`. A key in the environment takes precedence over a saved one.

Keys saved in the app are stored in `secrets.json` in the backend data volume, readable only by the service user (mode 0600). The file is not encrypted and is not part of `make backup`. Keys are never written to the database, configuration file, or logs, and the API never returns them: `GET /providers` only reports whether a key exists and where it comes from.
