---
title: Manutenção
description: Atualizações, backups e reprocessamento de artigos.
order: 6
---

| Comando | Efeito |
|---|---|
| `trackr-server status` | Mostra se o servidor está rodando |
| `trackr-server logs` | Acompanha o registro do servidor |
| `trackr-server backup` | Gera um arquivo com o banco e as imagens |
| `trackr-server reprocess` | Refaz o conteúdo dos artigos salvos |

Com Docker, use `make logs`, `make backup` e `make reprocess`.

## Depois de atualizar

Atualize o app e o servidor juntos e reinicie o serviço:

```bash
paru -Syu
systemctl --user restart trackr-server
```

## Reprocessar artigos

O `reprocess` baixa cada página de novo e substitui texto, imagens e código. Artigos com destaques ou traduções não são alterados, assim como os artigos cuja página falha ou volta muito menor.
