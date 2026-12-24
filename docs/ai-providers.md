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

## Translation

Use Translate from an article. trackr caches the result by article and target language. Paragraphs and the title are translated separately; article images remain available in the reader. Notes and highlights are never included in provider requests. The original text is unchanged.

The app uses OpenAI-compatible chat completions for OpenRouter, Hugging Face, OpenAI, and custom providers. Anthropic and Google use their native messages APIs. Refer to the provider documentation for supported model names and account limits: [OpenRouter](https://openrouter.ai/docs/quickstart), [Hugging Face Inference Providers](https://huggingface.co/docs/inference-providers/index), [OpenAI](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create), [Anthropic](https://platform.claude.com/docs/en/api/messages), and [Gemini](https://ai.google.dev/api/generate-content).

## AI re-ranking

Rule-based ranking always runs first. AI re-ranking is off by default. When enabled, trackr sends article titles and short summaries to the selected provider, stores returned scores, and limits requests to 100 articles per day. Usage is tracked in SQLite.

## Keys and privacy

Put keys in `.env` and pass their variable names through `providers.<name>.api_key_env` when needed. The backend reads keys from its environment. `GET /providers` reports whether a key is present without returning its value. Keys are not written to the database, configuration file, or logs.
