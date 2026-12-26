---
title: Servidor próprio
description: Rode o servidor em outro computador com Docker.
order: 5
---

O Docker roda apenas o servidor. O app é instalado em cada computador em que você lê.

## Subir o servidor

```bash
git clone https://github.com/kristyancarvalho/trackr.git
cd trackr
make setup
make up
```

`make setup` cria o `.env` com o token da API e o `config/trackr.toml`. O servidor escuta em `http://127.0.0.1:8000`.

## Aceitar outros computadores

Adicione ao `.env` e rode `make up` de novo:

```bash
TRACKR_BIND=0.0.0.0
```

O servidor usa HTTP sem criptografia, e o token dá acesso total à sua lista de leitura e aos seus créditos de IA. Acesse por uma VPN como WireGuard ou Tailscale, ou por um proxy reverso com TLS. **Não exponha a porta 8000 à internet.**

## Conectar o app

Instale apenas o app, abra Preferências, Servidor, informe o endereço e o valor de `TRACKR_TOKEN` e escolha **Testar e conectar**.
