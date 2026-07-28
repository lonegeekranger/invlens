# Reporte de Riesgo de Portafolio (invlens)

App local que renderiza un reporte de riesgo de portafolio (valor total, índice de riesgo,
beta, proyección a 12 meses, distribución, catalizadores/riesgos, cisnes negros y veredicto).
Tema claro/oscuro, optimizada para móvil y escalable a monitor wide.

La única fuente de tus tenencias es `data/portfolio.yaml`. El análisis (`data/market-data.yaml`)
lo genera un servidor Python local que llama a la Claude API con búsqueda web al pulsar
**"Actualizar análisis"**.

## Estructura

```
.
├── CLAUDE.md                 # Instrucciones para Claude al generar/editar el reporte
├── README.md                 # Este archivo
├── requirements.txt          # anthropic + PyYAML
├── config/
│   ├── config.example.yaml   # Plantilla (copiar a config.yaml)
│   ├── config.yaml           # Tu config real con la API key (GITIGNORED)
│   └── analysis_prompt.md    # Prompt del análisis (editable, con placeholders)
├── data/
│   ├── portfolio.yaml        # Portafolio de EJEMPLO (ficticio, trackeado en git)
│   ├── portfolio.local.yaml  # Tus tenencias REALES (GITIGNORED, tiene prioridad si existe)
│   └── market-data.yaml      # Análisis generado por el LLM (GITIGNORED, se regenera vía API)
├── html/
│   ├── index.html            # Página: hace fetch a /api/data y renderiza
│   └── styles.css            # Estilos (tema claro/oscuro, responsive)
└── scripts/
    └── serve.py              # Servidor local + backend (/api/data, /api/update)
```

## Puesta en marcha

### Setup inicial (ambas IDEs)

```sh
# 1. Clonar y entrar al proyecto
git clone <repo>
cd invlens

# 2. Crear entorno virtual e instalar dependencias
# El proyecto vive en iCloud Drive: un venv creado DENTRO de esta carpeta se
# cuelga (pip/import quedan esperando la sincronización de iCloud). `make setup`
# crea el venv real en ~/.venvs/invlens y deja un symlink .venv aquí.
make setup
source .venv/bin/activate  # macOS/Linux
# o .\.venv\Scripts\activate  # Windows (crea el venv manualmente fuera de OneDrive/iCloud si aplica)

# 3. Configurar API key
cp config/config.example.yaml config/config.yaml
# Abre config/config.yaml y completa tu anthropic_api_key

# 4. Ejecutar servidor
python3 scripts/serve.py
# Abre http://localhost:8000
```

### Desplegar en Línea (GCP Cloud Run)

**Opción ultra-rápida** (si tienes GCP + gcloud CLI):

```bash
./deploy.sh sk-your-api-key us-central1 your-project-id
# ✅ Listo. Tu app está online en ~3 minutos
```

**Opciones más detalladas** → Ver [DEPLOY.md](DEPLOY.md):
- Deploy seguro con Secrets Manager
- Deploy automático con GitHub Actions
- Alternativas (Render, Railway, etc.)

**Costos**: ~$0.50/mes con Cloud Run (pay-per-use).

---

### Con Claude Code (VS Code + Copilot Chat)

```sh
# Las instrucciones viven en CLAUDE.md
# Usadas automáticamente por Claude Code para:
# - Generar reportes HTML
# - Entender estructura de datos
# - Calcular métricas financieras
```

### Con GitHub Copilot (VS Code + Copilot Chat)

```sh
# Las instrucciones viven en .copilot-instructions.md
# Usadas automáticamente por GitHub Copilot para:
# - Completar código
# - Sugerencias de refactoring
# - Debugging y análisis
```

**Nota**: La API key vive solo en `config/config.yaml` (gitignored) y se usa server-side; nunca llega al navegador.

## Uso

- **Actualizar análisis** (botón en el header): lee `data/portfolio.yaml`, llama a Claude
  (`claude-opus-4-8`) con la herramienta `web_search` para conseguir precios actuales y
  contexto macro, regenera `data/market-data.yaml` para exactamente los símbolos de tu
  portafolio, valida el resultado y re-renderiza. Si algo falla, el YAML previo **no** se
  toca. Puede tardar 1–2 min.
- **Tema claro/oscuro** (toggle en el header): se persiste en `localStorage`.

### Cambiar tus posiciones

El repo trackea un `data/portfolio.yaml` **de ejemplo con datos ficticios**. Para tus
tenencias reales, cópialo a `data/portfolio.local.yaml` (gitignored) y edita ese archivo;
`serve.py` le da prioridad automáticamente:

```yaml
- country: US        # US, CL, o null para cripto
  symbol: VOO
  shares: 6.6915     # cantidad de acciones/cuotas/tokens
  asset_class: equity_etf
```

Luego pulsa "Actualizar análisis": el reporte se regenera contra esos símbolos.

### Ajustar el prompt

`config/analysis_prompt.md` define el prompt del análisis (esquema de salida + placeholders
`{{HOLDINGS}}`, `{{DATE}}`, `{{HORIZON}}`, `{{LANGUAGE}}`). Editable sin tocar código.
Otros parámetros (`model`, `effort`, `horizon_months`, `language`, `port`) están en
`config/config.yaml`.

## Desarrollo con Copilot

### Archivos de Instrucciones

El proyecto incluye dos archivos de instrucciones para IA:

| Archivo | Usado por | Contenido |
|---------|-----------|----------|
| **CLAUDE.md** | Claude Code | Estructura detallada del reporte HTML, cálculos financieros, diseño UI/UX |
| **.copilot-instructions.md** | GitHub Copilot | Arquitectura del proyecto, reglas de código, flujo de desarrollo |

### VS Code Configuration

- **`.vscode/settings.json`**: Configuración compartida para ambas IDEs (formatter, linting, Copilot).
- **`.vscode/extensions.json`**: Extensiones recomendadas (GitHub Copilot, Pylance, Ruff, etc.).
- **`.vscode/launch.json`**: Configuraciones de debug para Python.

### Recomendaciones

- **Para cambios en HTML/CSS/JS**: usa Claude Code (CLAUDE.md tiene más detalle sobre diseño).
- **Para cambios en Python/backend**: usa GitHub Copilot o Claude Code indistintamente.
- **Ambos tienen acceso al contexto del proyecto** vía las instrucciones custom.

Todo se computa en el navegador a partir de los YAML servidos por `/api/data`:

- **Valor por activo** = `shares × precio_en_USD` (CLP convertido vía `fx.clp_usd`).
- **Beta ponderado** = Σ(beta · peso).
- **Índice de riesgo (0–100)**: heurística auditable (concentración del mayor activo,
  exposición volátil, % defensivos, diversificación geográfica vía HHI por país; cripto como
  bucket propio). No es un modelo financiero riguroso.
- **Score de robustez (1–10)** = inverso del índice de riesgo.
- **Proyección a 12 meses**: trayectoria mensual con un _Brownian bridge_ determinístico
  (seed fija) anclado en 0% al inicio y en el objetivo de cada escenario al final, con
  volatilidad escalada por la beta del portafolio.

## Notas

- Dependencias externas del front: `js-yaml` (CDN) y Google Fonts.
- Es un marco analítico informativo, **no asesoría financiera**.
