#!/bin/bash
# Deployment script for invlens on GCP Cloud Run
# Usage: ./deploy.sh YOUR-API-KEY [region] [project-id] [bucket-name]
#
# Cloud Run es stateless: cada instancia tiene su propio filesystem efímero
# y no compartido. market-data.yaml (escrito por /api/update) se persiste en
# un bucket de GCS en vez del disco local del contenedor.

set -e

API_KEY="${1}"
REGION="${2:-us-central1}"
PROJECT_ID="${3}"
BUCKET="${4:-invlens-market-data}"

if [ -z "$API_KEY" ]; then
    echo "❌ Usage: ./deploy.sh YOUR-ANTHROPIC-API-KEY [region] [project-id] [bucket-name]"
    echo ""
    echo "Example:"
    echo "  ./deploy.sh sk-... us-central1 my-gcp-project invlens-market-data"
    exit 1
fi

echo "🔐 Validando API key contra la API de Anthropic..."
HTTP_CODE=$(curl -s -o /tmp/anthropic_check.json -w "%{http_code}" \
    -H "x-api-key: $API_KEY" \
    -H "anthropic-version: 2023-06-01" \
    https://api.anthropic.com/v1/models)
if [ "$HTTP_CODE" != "200" ]; then
    echo "❌ API key inválida o sin acceso (HTTP $HTTP_CODE):"
    cat /tmp/anthropic_check.json
    rm -f /tmp/anthropic_check.json
    exit 1
fi
rm -f /tmp/anthropic_check.json
echo "   ✅ API key válida"

echo "🚀 Deploying invlens to Cloud Run..."
echo "   Region: $REGION"
if [ -n "$PROJECT_ID" ]; then
    echo "   Project: $PROJECT_ID"
    gcloud config set project "$PROJECT_ID"
fi

echo ""
echo "🪣 Asegurando bucket de persistencia ($BUCKET)..."
gcloud storage buckets describe "gs://$BUCKET" >/dev/null 2>&1 || \
    gcloud storage buckets create "gs://$BUCKET" --location="$REGION" --uniform-bucket-level-access

echo ""
echo "🔑 Actualizando secreto invlens-api-key..."
gcloud secrets describe invlens-api-key >/dev/null 2>&1 || \
    gcloud secrets create invlens-api-key --replication-policy=automatic
printf '%s' "$API_KEY" | gcloud secrets versions add invlens-api-key --data-file=-

echo ""
echo "📦 Building and deploying..."
gcloud run deploy invlens \
    --source . \
    --platform managed \
    --region "$REGION" \
    --allow-unauthenticated \
    --update-env-vars "MARKET_DATA_BUCKET=$BUCKET" \
    --update-secrets "ANTHROPIC_API_KEY=invlens-api-key:latest" \
    --memory 512Mi \
    --timeout 3600 \
    --max-instances 4 \
    --quiet

echo ""
echo "🔑 Dando permisos de lectura/escritura del bucket a la service account de Cloud Run..."
RUN_SA=$(gcloud run services describe invlens --region="$REGION" --format="value(spec.template.spec.serviceAccountName)")
if [ -z "$RUN_SA" ]; then
    PROJECT_NUMBER=$(gcloud projects describe "$(gcloud config get-value project)" --format="value(projectNumber)")
    RUN_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
fi
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" \
    --member="serviceAccount:${RUN_SA}" \
    --role="roles/storage.objectAdmin"
gcloud secrets add-iam-policy-binding invlens-api-key \
    --member="serviceAccount:${RUN_SA}" \
    --role="roles/secretmanager.secretAccessor" >/dev/null

echo ""
echo "✅ Deployment successful!"
echo ""
gcloud run services describe invlens --region="$REGION" --format="value(status.url)"
