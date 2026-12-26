---
title: Perfis, fontes e etiquetas
description: Escolha o que o trackr acompanha.
order: 3
---

Um **perfil** é um assunto que você acompanha, com suas próprias fontes e etiquetas. O trackr começa com o perfil Linux, que segue um catálogo de 67 feeds em 12 idiomas. Crie outros perfis no topo da barra lateral; o de Linux pode ser apagado quando houver outro.

## Adicionar um feed

Use Preferências, Fontes: adicione um endereço, ligue uma fonte que você já tem ou importe o arquivo OPML exportado por outro leitor. No `trackr.toml`, cite a fonte no perfil:

```toml
[[profiles]]
id = "ciencia"
name = "Ciência"
sources = ["Feed espacial"]

[[sources]]
name = "Feed espacial"
url = "https://example.org/feed.xml"
language = "pt"
```

## Acompanhar um assunto

As etiquetas pertencem a um perfil e casam palavras inteiras, sem diferenciar maiúsculas:

```toml
[[profiles.tags]]
name = "marte"
keywords = ["marte", "rover"]
```

## Relevância

A pontuação combina o peso da fonte, as etiquetas encontradas, quantas fontes noticiam a mesma história e quão recente ela é. Um provedor de IA pode refiná-la quando você liga `ranking.ai_rerank`.
