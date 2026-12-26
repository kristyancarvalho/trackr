---
title: Self-hosting
description: Run the server on another computer with Docker.
order: 5
---

Docker runs only the server. The app is installed on each computer you read from.

## Start the server

```bash
git clone https://github.com/kristyancarvalho/trackr.git
cd trackr
make setup
make up
```

`make setup` creates `.env` with the API token and `config/trackr.toml`. The server listens on `http://127.0.0.1:8000`.

## Accept other computers

Add this to `.env` and run `make up` again:

```bash
TRACKR_BIND=0.0.0.0
```

The server speaks plain HTTP, and the token gives full access to your reading list and AI credits. Reach it through a VPN such as WireGuard or Tailscale, or a reverse proxy with TLS. **Do not expose port 8000 to the internet.**

## Connect the app

Install only the app, open Preferences, Server, enter the address and the value of `TRACKR_TOKEN`, then choose **Test and connect**.
