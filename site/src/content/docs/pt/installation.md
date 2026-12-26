---
title: Instalação
description: Coloque o app e o servidor para rodar em um computador.
order: 1
---

O trackr tem duas partes: o **servidor**, que coleta, ordena e traduz as notícias, e o **app**, onde você as lê.

| Pacote | O que é |
|---|---|
| `trackr-bin` | O app, já compilado para x86_64 |
| `trackr` | O mesmo app, compilado na sua máquina |
| `trackr-server` | O servidor |

## Arch Linux

```bash
paru -S trackr-bin trackr-server
trackr-server start
trackr
```

`yay -S` funciona da mesma forma. Não é preciso Docker. O servidor roda como serviço de usuário do systemd.

O serviço para quando você encerra a sessão. Para que continue coletando, rode `loginctl enable-linger`.

## Outras distribuições

Rode o servidor [com Docker](/pt/docs/self-hosting/) e compile o app a partir do código:

```bash
git clone https://github.com/kristyancarvalho/trackr.git
cd trackr
make ui-install
```

Para compilar é preciso Docker. Para rodar, as bibliotecas GTK 4 e libadwaita.

## Fontes tipográficas

Para chinês, japonês e coreano, instale `noto-fonts-cjk` no Arch ou `fonts-noto-cjk` no Debian.
