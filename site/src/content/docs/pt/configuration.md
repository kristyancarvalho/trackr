---
title: Configuração
description: Um arquivo declarativo descreve como o trackr se comporta.
order: 2
---

Com o pacote `trackr-server`, os arquivos ficam em `~/.config/trackr/`.

| Arquivo | Conteúdo |
|---|---|
| `trackr.toml` | Perfis, fontes, ordenação, retenção, tradução e interface |
| `server.env` | Token da API, endereço de escuta e chaves de IA opcionais |
| `ui.env` | Endereço do servidor e token usados pelo app |

Edições feitas à mão são lidas sem reiniciar. Um arquivo inválido é recusado com o motivo, e o último válido continua em uso.

## Exemplo

```toml
[collection]
interval_minutes = 30

[retention]
days = 7

[translation]
target_language = "pt-BR"
provider = "openrouter"
model = "fornecedor/nome-do-modelo"

[[profiles]]
id = "technology"
name = "Technology"
catalog = true

[[profiles.tags]]
name = "kernel"
keywords = ["linux kernel", "linus torvalds"]
```

## Interface

| Chave | Padrão | Efeito |
|---|---|---|
| `ui.language` | `system` | `system`, `en` ou `pt-BR` |
| `ui.notifications` | `true` | Avisa quando a coleta traz artigos novos |
| `ui.background` | `false` | Continua rodando com a janela fechada; saia com Ctrl+Q |
| `ui.hidden_sidebar` | `[]` | Itens da barra lateral a esconder |

Tema, fonte, tamanho, espaçamento e largura do texto são ajustados no próprio leitor.
