# Deploy a Cloud Run (GCP)

## Statelessness: por qué hay un bucket de por medio

Cloud Run es stateless: cada instancia tiene su propio filesystem efímero,
no compartido entre instancias, y se descarta en cada cold start / nueva
revisión. `data/market-data.yaml` es el único archivo que el backend
**escribe** en runtime (`POST /api/update`), así que no puede vivir en disco
local si vas a correr más de una instancia o vas a redeployar.

`scripts/serve.py` soporta esto vía la env var `MARKET_DATA_BUCKET`:
- Si está seteada, lee/escribe `market-data.yaml` en ese bucket de GCS.
- Si no está seteada (uso local), usa `data/market-data.yaml` en disco como siempre.

`data/portfolio.yaml` no tiene este problema: es solo lectura en runtime, se
edita a mano y se re-deploya, así que puede seguir baked en la imagen.

La API key de Anthropic se lee de la env var `ANTHROPIC_API_KEY` si está
seteada; si no, cae a `config/config.yaml` (uso local).

El challenge anti-abuso del botón "Actualizar análisis" se lee de la env var
`UPDATE_CHALLENGE` (Cloud Run, vía Secret Manager) o de `update_challenge` en
`config/config.yaml` (local). Si tiene valor, el frontend exige ese texto en un
modal y lo envía en el header `X-Update-Challenge`; si está vacío, no hay
restricción. Igual que la API key, nunca se serializa al navegador.

---

## Opción 1: Deploy Ultra-Rápido (Copy/Paste/Done)

Si tienes `gcloud` CLI instalado y estás autenticado en tu GCP:

```bash
cd invlens

# 1. Crea el bucket para persistir market-data.yaml (una sola vez)
gcloud storage buckets create gs://invlens-market-data --location=us-central1

# 2. Deploy a Cloud Run (one command)
gcloud run deploy invlens \
  --source . \
  --platform managed \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars ANTHROPIC_API_KEY=sk-...,MARKET_DATA_BUCKET=invlens-market-data \
  --memory 512Mi \
  --timeout 3600

# 3. Dale a la service account de Cloud Run permiso de lectura/escritura del bucket
#    (ver `deploy.sh`, que hace esto automáticamente)

# ✅ Listo. GCP te da una URL pública
```

O simplemente corre `./deploy.sh sk-... us-central1 my-gcp-project`, que hace
los 3 pasos de arriba (crea bucket, deploya, asigna IAM).

---

## Opción 2: Deploy Seguro (Recomendado)

Usa **Secret Manager** en lugar de pasar la API key en texto plano en el
comando de deploy. Cloud Run puede montar un secret directamente como env
var (`--set-secrets`), sin código adicional: `serve.py` ya lee
`ANTHROPIC_API_KEY` de la env var tal cual.

```bash
# 0. Fija el proyecto y habilita las APIs necesarias (primer deploy)
PROJECT_ID=lonegeekranger
REGION=us-central1
gcloud config set project "$PROJECT_ID"
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  secretmanager.googleapis.com \
  storage.googleapis.com

# 1. Crea los secrets (una sola vez): API key y challenge anti-abuso
printf 'sk-...' | gcloud secrets create invlens-api-key --data-file=-
printf 'mi-challenge-secreto' | gcloud secrets create invlens-challenge --data-file=-

# 2. Crea el bucket de persistencia (una sola vez)
gcloud storage buckets create gs://invlens-market-data \
  --location="$REGION" --uniform-bucket-level-access

# 3. Crea una service account (si no tienes)
gcloud iam service-accounts create invlens-runner

# 4. Dale acceso a los secrets y al bucket
SA="invlens-runner@${PROJECT_ID}.iam.gserviceaccount.com"
for SECRET in invlens-api-key invlens-challenge; do
  gcloud secrets add-iam-policy-binding "$SECRET" \
    --member="serviceAccount:${SA}" \
    --role=roles/secretmanager.secretAccessor
done
gcloud storage buckets add-iam-policy-binding gs://invlens-market-data \
  --member="serviceAccount:${SA}" \
  --role=roles/storage.objectAdmin

# 5. Deploy: los secrets se montan como env vars ANTHROPIC_API_KEY y UPDATE_CHALLENGE
#    --max-instances acota el fan-out de escrituras concurrentes al mismo blob.
gcloud run deploy invlens \
  --source . \
  --platform managed \
  --region "$REGION" \
  --allow-unauthenticated \
  --service-account="$SA" \
  --set-secrets ANTHROPIC_API_KEY=invlens-api-key:latest,UPDATE_CHALLENGE=invlens-challenge:latest \
  --set-env-vars MARKET_DATA_BUCKET=invlens-market-data \
  --memory 512Mi \
  --timeout 3600 \
  --max-instances 4
```

> Para rotar el challenge después: `printf 'nuevo' | gcloud secrets versions add
> invlens-challenge --data-file=-` y redeploya (o `gcloud run services update
> invlens --region "$REGION" --set-secrets ...:latest`).

> El upload de `--source .` respeta `.gcloudignore` (incluido en el repo), que
> excluye `config/config.yaml` y `.venv` para que el secreto **nunca** se hornee
> en la imagen. La API key entra solo vía Secret Manager.

---

## Opción 3: Deploy Automático con GitHub Actions

Crea `.github/workflows/deploy.yml`:

```yaml
name: Deploy to Cloud Run

on:
  push:
    branches: [main]

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: google-github-actions/auth@v1
        with:
          credentials_json: ${{ secrets.GCP_SA_KEY }}
      - uses: google-github-actions/setup-gcloud@v1
      - name: Deploy to Cloud Run
        run: |
          gcloud run deploy invlens \
            --source . \
            --platform managed \
            --region us-central1 \
            --allow-unauthenticated \
            --set-env-vars ANTHROPIC_API_KEY=${{ secrets.ANTHROPIC_API_KEY }} \
            --memory 512Mi
```

---

## Verificar Deploy

```bash
# Ver logs
gcloud run logs read invlens --limit 50

# Ver status
gcloud run services describe invlens

# Test
curl https://invlens-XXXXX.run.app/
```

---

## Estructura de Archivos Necesarios

```
invlens/
├── Dockerfile              ← Cloud Run lo usa para buildear
├── requirements.txt        ← Dependencias Python
├── scripts/serve.py        ← Tu app
├── data/                   ← YAML files (portfolio + market-data)
├── html/                   ← Frontend HTML/CSS
├── config/                 ← config.yaml (gitignored) + templates
└── .github/workflows/      ← (Opcional) CI/CD automático
```

---

## Costos Estimados (GCP Cloud Run)

| Escenario | Costo/mes |
|-----------|-----------|
| 10 updates/mes, 100 requests/mes | ~$0.50 |
| 100 updates/mes, 1K requests/mes | ~$3–5 |
| 1K updates/mes, 10K requests/mes | ~$20–30 |

*Cloud Run cobra por CPU-segundos. Muy barato para uso casual.*

---

## Troubleshooting

### "Permission denied" al deploy
```bash
gcloud auth login
gcloud config set project PROJECT-ID
```

### "API key not found"
- Verifica que la variable de entorno está seteada en Cloud Run
- Revisa los logs: `gcloud run logs read invlens`

### "Port already in use"
- Cloud Run automáticamente usa la variable `PORT`
- Tu código ya soporta esto (ver `scripts/serve.py`)

### "504 Timeout" al actualizar análisis
- Aumenta `--timeout 3600` en el comando deploy
- O reduce la complejidad del análisis

---

## Alternativas Ultra-Simples (Si No Quieres CLI)

**Render.com** (Copy/Paste sin GCP):
```bash
# 1. Push a GitHub
git push origin main

# 2. Conecta Render.com a tu repo
# 3. Crea nuevo "Web Service"
# 4. Selecciona tu repo
# 5. Render detecta Dockerfile y deploya automáticamente
# ✅ Listo (sin CLI, todo visual)

# Costo: ~$7/mes (mínimo)
```

---

## Siguientes Pasos

1. **Local testing**: `python3 scripts/serve.py` (debe funcionar)
2. **Elige opción de deploy** (1 = rápido, 2 = seguro, 3 = automático)
3. **Deploy**: uno de los comandos arriba
4. **Test**: `curl https://invlens-XXXXX.run.app/`
5. **Dominio custom** (opcional): Agrega tu dominio en Cloud Run console

---

**¿Preguntas?** Revisa `README.md` o `.github/DEVELOPMENT.md`.
