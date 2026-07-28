# CLAUDE.md

## Propósito del proyecto

Generar reportes de riesgo de portafolio de inversión como HTML autocontenido, optimizado para móvil.

## Fuente de datos

Los activos viven en `data/portfolio.yaml` (`country`, `symbol`, `shares`, `asset_class`) y es la **única fuente de tenencias**. Nunca hardcodear activos ni montos en el HTML — siempre leer el portafolio desde ese archivo. Si el usuario pide actualizar tenencias, edita el YAML, no el reporte.

`data/market-data.yaml` (precios, betas, escenarios, veredicto) es **generado por el LLM**, no editado a mano: el backend `scripts/serve.py` lo reescribe en `POST /api/update` llamando a la Claude API con `web_search`. El prompt de ese análisis vive en `config/analysis_prompt.md` y la config (key, modelo, effort, horizonte) en `config/config.yaml` (gitignored).

## Arquitectura

Ya no es una página estática `file://`. Se corre con `python3 scripts/serve.py` y se abre `http://localhost:8000`:
- `GET /api/data` → sirve el texto de `portfolio.yaml` + `market-data.yaml`; el navegador los parsea (js-yaml) y computa/renderiza todo client-side.
- `POST /api/update` → lee portfolio → Claude (`web_search`) → valida → escribe `market-data.yaml`.
- El header tiene toggle de tema (claro/oscuro, persistido en `localStorage`) y el botón "Actualizar análisis".

La API key solo se usa server-side; nunca se envía al cliente.

## Al generar un reporte de riesgo de portafolio

Actúa como Analista Financiero experto y Diseñador UI/UX. El output es un único archivo HTML autocontenido (sin frameworks externos salvo Google Fonts), guardado en `html/`.

### Diseño

- Tema oscuro, fondo `#08090d`
- Fuentes: `DM Sans` (texto) y `JetBrains Mono` (números/código)
- Layout responsivo con Flexbox y Grid, max-width 430px
- Acentos y símbolos como entidades HTML (`&aacute;`, `&ndash;`, etc.)
- Color de acento default: a definir por el usuario si no se especifica

### Estructura requerida (en orden)

**Sección 1 — Métricas**

1. Header: valor total del portafolio + score de robustez (1–10)
2. Gauge circular SVG (0–100): índice de riesgo calculado según diversificación y beta ponderado
3. Gráfico SVG de proyección con 3 líneas (bajista / base / alcista) y badges flotantes con % de retorno
4. KPI Strip — 4 tarjetas: Beta del portafolio (promedio ponderado), % Oro/Refugio, % Núcleo indexado, % Exposición a activos volátiles
5. Grid de 3 tarjetas: Valuación / Salud Financiera / Crecimiento, con puntos de color (verde/ámbar/rojo)

**Sección 2 — Análisis Profundo**

6. Tabla de distribución — columnas: Ticker, Nombre, Monto, Expectativa (pill de color), Pesimista %, Conservador %, Optimista %, fila TOTAL al final sumando exactamente el monto total del portafolio
7. Catalizadores vs Riesgos — 2 columnas con borde lateral de color (verde/rojo), incluyendo contexto macro global actual (guerras, tasas, aranceles, IA)
8. Cisnes Negros — card con 6 escenarios extremos y su impacto estimado en el portafolio
9. Veredicto Final — barra de rating visual + texto de análisis técnico + 3 métricas clave

### Lógica de cálculo

- Beta ponderado = Σ(beta_i × peso_i), usando betas referenciales estándar por activo
- Índice de riesgo (0–100) basado en: concentración en un activo, exposición tech efectiva, % defensivos y diversificación geográfica (usar `country` del YAML)
- Score de robustez (1–10) = inverso del índice de riesgo ajustado por calidad de activos
- Las proyecciones deben reflejar el contexto de mercado actual a la fecha de generación

### Reglas

- Todo en un solo bloque HTML
- Los montos de la tabla DEBEN sumar exactamente el total del portafolio calculado desde el YAML
- Disclaimer al final: no es asesoría financiera

### Parámetros configurables (preguntar si no se especifican)

| Parámetro | Default |
| --- | --- |
| Idioma del reporte | Español |
| Horizonte de proyección | 12 meses |
| Color de acento | A definir |
| Secciones adicionales | Ninguna salvo que se describan explícitamente |
