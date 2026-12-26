---
title: Installation
description: Get the app and the server running on one computer.
order: 1
---

trackr has two parts: the **server**, which collects, ranks and translates news, and the **app**, where you read them.

| Package | What it is |
|---|---|
| `trackr-bin` | The app, prebuilt for x86_64 |
| `trackr` | The same app, compiled on your machine |
| `trackr-server` | The server |

## Arch Linux

```bash
paru -S trackr-bin trackr-server
trackr-server start
trackr
```

`yay -S` works the same way. No Docker is needed. The server runs as a systemd user service.

The service stops when you log out. To keep it collecting, run `loginctl enable-linger`.

## Other distributions

Run the server [with Docker](/docs/self-hosting/) and build the app from source:

```bash
git clone https://github.com/kristyancarvalho/trackr.git
cd trackr
make ui-install
```

Building needs Docker. Running needs the GTK 4 and libadwaita libraries.

## Fonts

For Chinese, Japanese and Korean, install `noto-fonts-cjk` on Arch or `fonts-noto-cjk` on Debian.
