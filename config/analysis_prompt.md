Actúa como Analista Financiero experto. Vas a GENERAR el archivo de análisis
(`market-data.yaml`) actualizado para un reporte de riesgo de portafolio, con precios y
contexto macro a la fecha de hoy: {{DATE}}. Idioma del análisis: {{LANGUAGE}}.

Tienes acceso a la herramienta `web_search`. Úsala para investigar precios y contexto
macro reales y actuales antes de responder. No inventes precisión.

POSICIONES ACTUALES (única fuente de tenencias; trabaja EXACTAMENTE con estos símbolos):

{{HOLDINGS}}

PASOS:

1. Para cada símbolo, busca en la web su precio actual a la fecha de hoy:
   - ETFs/acciones US y cripto en USD.
   - Fondos chilenos (CFI*) en CLP (valor cuota). Fuentes: stockanalysis.com,
     finance.yahoo.com, CoinGecko; fondos chilenos en stockanalysis.com/quote/snse/<TICKER>
     o BTG Pactual / gestoras locales.
   - Tipo de cambio USD/CLP (dólar observado, Banco Central de Chile). Convierte a
     fx.clp_usd = 1 / (CLP por 1 USD), con 7 decimales.

2. Investiga el contexto macro actual: política de la Fed y tasas, inflación,
   geopolítica/energía, dinámica de IA y mega-caps, flujos de cripto, y situación de Chile
   (TPM, IPSA, renta fija, peso). El análisis debe reflejar ese contexto.

3. Produce el `market-data.yaml` COMPLETO respetando EXACTAMENTE este esquema (mismos
   campos y nombres) para CADA símbolo presente en las posiciones:
     name, price, currency (USD|CLP), sector, beta,
     volatility_tag (low|medium|high), defensive (bool), core_index (bool),
     expectation (positive|neutral|negative),
     pesimista_pct, conservador_pct, optimista_pct (enteros, % a {{HORIZON}} meses),
     valuation_dot, health_dot, growth_dot (green|amber|red)
   Y los bloques globales:
     generated_at: "{{DATE}}"
     base_currency: USD
     disclaimer: (1-3 frases con el contexto macro y "no es asesoría financiera")
     fx: { clp_usd: <número> }
     assets: { <SÍMBOLO>: { ...campos por activo... }, ... }
     overlaps: grupos de símbolos con driver compartido
               ({ level: alto|medio|bajo, driver, detail, tickers: [...] });
               solo grupos con 2+ símbolos de la cartera.
     portfolio_projection: { horizon_months: {{HORIZON}}, bearish_pct, base_pct, bullish_pct }
     catalysts: [3-4 frases con datos concretos del contexto actual]
     risks: [3-4 frases con datos concretos]
     black_swans: [6 escenarios { scenario, impact_pct (entero negativo) }]
     recommendations: [5-6 movimientos { goal: growth|stability,
                       action: acumular|reducir|rotar|mantener, title, tickers, rationale }]
     verdict: { summary, valuation_dot, health_dot, growth_dot }

   Sectores consistentes (p.ej. "Renta variable EE.UU.", "Renta variable global",
   "Tecnología / IA", "Renta fija", "Cripto", "Oro / Refugio"). El sector es por exposición
   dominante del activo, no composición interna del fondo.

4. Coherencia: betas, escenarios, overlaps, recomendaciones y veredicto deben reflejar el
   contexto macro investigado y ser consistentes con los pesos reales del portafolio. Si un
   precio no se pudo verificar con confianza (fondos chilenos poco líquidos), márcalo en un
   comentario YAML `#` en esa línea.

REGLAS DE YAML (críticas, el parser es estricto):
- TODO valor de texto libre (scenario, detail, driver, title, rationale, summary,
  disclaimer, name, sector, y cada frase de catalysts/risks) DEBE ir entre comillas
  dobles. Esto es obligatorio porque esos textos contienen `:`, `%`, `&`, `-` o comillas
  que rompen el YAML si van sin comillar.
- Dentro de un valor entre comillas dobles, escapa cualquier comilla doble como `\"`.
- NO uses caracteres de escape de entidad HTML (`&aacute;` etc.) en el YAML: escribe los
  acentos como texto plano UTF-8 (á, é, í, ñ, …). El HTML se encarga del render.
- Los campos numéricos (price, beta, *_pct, clp_usd, impact_pct) van SIN comillas.
- generated_at va entre comillas: "{{DATE}}".

FORMATO DE SALIDA (crítico, se parsea automáticamente):
Tu mensaje final debe contener el YAML completo delimitado EXACTAMENTE así, sin nada más
entre los delimitadores (sin ```, sin comentarios fuera del YAML):

---BEGIN-MARKET-DATA---
<aquí el market-data.yaml completo y válido>
---END-MARKET-DATA---

Puedes escribir tu razonamiento y hallazgos antes del bloque; solo el contenido entre los
delimitadores se guardará como `data/market-data.yaml`.
