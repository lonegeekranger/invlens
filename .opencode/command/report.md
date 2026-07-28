---
description: Genera el reporte de riesgo de portafolio como HTML autocontenido siguiendo la spec de CLAUDE.md
agent: report-generator
---

Genera el reporte de riesgo del portafolio siguiendo exactamente la especificación de CLAUDE.md (estructura de secciones en orden, lógica de cálculo, diseño, reglas). Lee las tenencias desde `data/portfolio.yaml` y el análisis desde `data/market-data.yaml`; nunca hardcodees activos ni montos.

Parámetros adicionales del usuario: $ARGUMENTS

Si $ARGUMENTS está vacío, usa los defaults de CLAUDE.md (español, horizonte 12 meses) y pregunta solo por el color de acento si no se ha definido antes.

Al terminar, delega al agente validator para verificar que los montos suman el total y que no hay nada hardcodeado.
