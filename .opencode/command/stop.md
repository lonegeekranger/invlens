---
description: Detiene el servidor local de invlens si está corriendo
---

Busca el proceso de `scripts/serve.py` (por ejemplo con `pgrep -f "scripts/serve.py"`) y, si existe, deténlo con `kill`. Confirma que ya no responde (`curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/api/data` debe fallar) e informa al usuario. Si no había proceso corriendo, dilo.

$ARGUMENTS
