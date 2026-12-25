# Self-hosting with Docker

Docker runs only the server. The desktop app is installed on each computer you read from and points to the server.

## Start the server

You need Docker with Compose, and `make`.

```bash
git clone https://github.com/kristyancarvalho/trackr.git
cd trackr
make setup
make up
```

`make setup` creates `.env` with the API token and `config/trackr.toml`, without overwriting existing files. It records your group id as `TRACKR_GID` and makes `config/` group-writable, so preferences saved from the app can be written back.

The server listens on `http://127.0.0.1:8000`. `make logs` follows its log, `make down` stops it and `make backup` archives the database and images into `backups/`.

## Accept other computers

By default only the server machine can connect. To listen on the network, add the address to `.env` and start again:

```bash
TRACKR_BIND=0.0.0.0
```

The server speaks plain HTTP. Anyone who can watch the traffic can read the token, which gives full access to your reading list and lets them spend your AI credits. Reach it through a VPN such as WireGuard or Tailscale, or put a reverse proxy with TLS in front of it. Do not expose port 8000 to the internet.

## Point the app at the server

In the app, open Preferences, Server, enter the address, such as `https://news.example.org`, and the value of `TRACKR_TOKEN` from the server's `.env`, then choose Test and connect.
