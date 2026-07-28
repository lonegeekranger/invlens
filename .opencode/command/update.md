---
description: Regenera data/market-data.yaml llamando a POST /api/update (Claude + web_search, tarda 1-2 min)
---

Primero verifica que el server local está corriendo (`curl -s http://localhost:8000/api/data`). Si no corre, inícialo con `python3 scripts/serve.py` en background.

Luego dispara la regeneración: `curl -s -X POST http://localhost:8000/api/update` con timeout generoso (puede tardar 1-2 minutos). Si el server requiere challenge (campo `challenge_required` en /api/data), pídele el valor al usuario y envíalo en el header `X-Update-Challenge`.

Al terminar, resume: ok/error devuelto, `generated_at` nuevo, y qué símbolos quedaron en `data/market-data.yaml`. Si falló la validación, muestra el error exacto.

$ARGUMENTS
