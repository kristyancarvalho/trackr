---
title: Provedores de IA
description: Tradução e resumos com a sua conta e a sua chave.
order: 4
---

Não é preciso chave para coletar, ordenar, ler ou anotar. A chave só é usada para tradução, TL;DR e a reordenação opcional, com cobrança na sua conta.

| Provedor | Variável |
|---|---|
| OpenRouter | `OPENROUTER_API_KEY` |
| Hugging Face | `HF_TOKEN` |
| OpenAI | `OPENAI_API_KEY` |
| Anthropic | `ANTHROPIC_API_KEY` |
| Google | `GEMINI_API_KEY` |
| Compatível com OpenAI, como o Ollama | Você escolhe |

## Como configurar

Abra Preferências e depois IA. Escolha o provedor, cole a chave, selecione um modelo e use **Testar conexão**.

## O que é enviado

A tradução envia o título e o texto corrido do artigo; imagens e código ficam de fora. O TL;DR envia o título e até 20.000 caracteres. Notas e destaques nunca são enviados. Os resultados são salvos, então o mesmo pedido não é pago duas vezes.

Uma chave salva no app fica em um arquivo legível apenas pelo seu usuário. Ela não é criptografada, não entra nos backups e nunca é escrita nos registros.
