# AI providers

> Status: planned. Nothing described here is implemented yet.

trackr follows the bring-your-own-key model: you supply the key and pay the provider directly.

| Provider | Key variable |
|---|---|
| OpenRouter | `OPENROUTER_API_KEY` |
| Hugging Face | `HF_TOKEN` |
| OpenAI | `OPENAI_API_KEY` |
| Anthropic | `ANTHROPIC_API_KEY` |
| Google | `GEMINI_API_KEY` |
| OpenAI-compatible, such as Ollama | configurable |

## What AI is used for

- Translating an article when you ask for it. Translations are cached.
- Optionally refining the relevance score.

Without a key, both are disabled and everything else works.

## Privacy and cost

Translating or re-ranking sends article text to the provider you chose. Notes and highlights are never sent. Re-ranking is off by default and has a daily limit.
