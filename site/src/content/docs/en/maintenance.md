---
title: Maintenance
description: Updates, backups and rebuilding articles.
order: 6
---

| Command | Effect |
|---|---|
| `trackr-server status` | Show whether the server is running |
| `trackr-server logs` | Follow the server log |
| `trackr-server backup` | Archive the database and images |
| `trackr-server reprocess` | Rebuild the content of stored articles |

With Docker, use `make logs`, `make backup` and `make reprocess`.

## After an update

Update the app and the server together, then restart the service:

```bash
paru -Syu
systemctl --user restart trackr-server
```

## Rebuilding articles

`reprocess` downloads each page again and replaces text, images and code. Articles with highlights or translations are left alone, and so is any article whose page fails or comes back much shorter.
