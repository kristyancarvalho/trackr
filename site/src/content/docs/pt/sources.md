---
title: Fontes e etiquetas
description: Escolha o que o trackr acompanha.
order: 3
---

O trackr vem com um catálogo de 67 feeds em 12 idiomas: sites de notícias, kernel, distribuições, ambientes gráficos, fundações, projetos e segurança. Você pode desativar qualquer um e adicionar os seus.

## Adicionar um feed

Use Preferências, Fontes, ou escreva no `trackr.toml`:

```toml
[[sources]]
name = "Meu blog"
url = "https://example.org/feed.xml"
language = "pt"
category = "news"
weight = 1.0
```

## Acompanhar um assunto

As etiquetas casam palavras inteiras, sem diferenciar maiúsculas:

```toml
[[tags]]
name = "wayland"
keywords = ["wayland", "compositor"]
```

## Relevância

A pontuação combina o peso da fonte, as etiquetas encontradas, quantas fontes noticiam a mesma história e quão recente ela é. Um provedor de IA pode refiná-la quando você liga `ranking.ai_rerank`.
