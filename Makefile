.PHONY: help setup dev test deploy-cloud-run logs

VENV_DIR := $(HOME)/.venvs/invlens

help:
	@echo "invlens deployment commands"
	@echo ""
	@echo "  make setup            - Create venv (outside iCloud Drive) and install deps"
	@echo "  make dev              - Run locally (http://localhost:8000)"
	@echo "  make deploy-cloud-run - Deploy to GCP Cloud Run (copy/paste ready)"
	@echo "  make logs             - View Cloud Run logs"
	@echo "  make stop             - Kill local server"

setup:
	@if [ ! -e .venv ]; then \
		echo "Creando venv en $(VENV_DIR) (el proyecto vive en iCloud Drive, un venv ahi adentro se cuelga por la sincronizacion)..."; \
		mkdir -p $(HOME)/.venvs; \
		python3 -m venv $(VENV_DIR); \
		ln -s $(VENV_DIR) .venv; \
	fi
	.venv/bin/pip install -q -r requirements.txt
	@echo "Listo. Activa con: source .venv/bin/activate"

dev:
	@echo "Starting invlens locally..."
	python3 scripts/serve.py

deploy-cloud-run:
	@echo "Deploying to GCP Cloud Run..."
	@echo ""
	@echo "⚠️  Before deploying, you MUST:"
	@echo "   1. Install gcloud CLI: https://cloud.google.com/sdk/install"
	@echo "   2. Authenticate: gcloud auth login"
	@echo "   3. Set project: gcloud config set project YOUR-PROJECT-ID"
	@echo "   4. Set API key in environment or pass as argument"
	@echo ""
	@echo "Then run:"
	@echo "   gcloud run deploy invlens --source . --platform managed --region us-central1 --allow-unauthenticated --set-env-vars ANTHROPIC_API_KEY=sk-... --memory 512Mi"
	@echo ""
	@echo "📖 Full guide: See DEPLOY.md"

logs:
	gcloud run logs read invlens --limit 50 --follow

stop:
	@pkill -f "python3 scripts/serve.py" || true
	@echo "Server stopped"

test-local:
	@echo "Testing local endpoints..."
	curl -s http://localhost:8000/ | head -20
	curl -s http://localhost:8000/api/data | head -20
